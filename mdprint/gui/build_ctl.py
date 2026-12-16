"""The build/proof/check worker, the queue pump and the report.

Part of `MdprintGui` (see `app.py`), split out whole: it is one coherent
cluster — everything that renders the current job off-thread, drains the
worker queue back on the Tk thread and reports what changed.  The methods
use `self.*` exactly as they did inside the one class, so this is a move.
"""
from __future__ import annotations

import copy
import queue
import threading
from pathlib import Path
from tkinter import messagebox

from .. import check, geometry, overlay, pipeline, render
from ._state import GuiState
from .const import POLL_MS
from .widgets import LEVEL_TOKEN
from .workflow import revision


def compare_builds(previous_pdf, current_pdf) -> tuple[int, list[int]]:
    """(total pages, changed 0-based pages) between two builds of the same input.

    Reuses `mdprint.pdfdiff` — the reader `mdprint diff` uses — and compares the per-page
    text and page size that reader already extracts, so there is no second PDF comparator
    in the project.  A change in the page count shows up as the pages past the old end.
    """
    from .. import pdfdiff
    previous = pdfdiff.read_pdf(previous_pdf)
    current = pdfdiff.read_pdf(current_pdf)
    if not (previous.ok and current.ok):
        return 0, []
    changed: list[int] = []
    for index in range(current.pages):
        if index >= len(previous.texts):
            changed.append(index)                      # the document grew: this page is new
            continue
        if current.texts[index] != previous.texts[index]:
            changed.append(index)
            continue
        if (index < len(previous.page_sizes)
                and current.page_sizes[index] != previous.page_sizes[index]):
            changed.append(index)
    return current.pages, changed


class BuildMixin(GuiState):

    """BuildMixin — see docs; part of `MdprintGui`.

    The methods use `self.*` exactly as they did inside the one
    class, so behaviour is unchanged by the move.
    """

    # ------------------------------------------------------------------ build
    def action_build(self) -> None:
        if not self._valid():
            return
        self._collect()
        if not self.job.inputs:
            messagebox.showinfo("mdprint", "Add a Markdown file first.")
            return
        if self._busy:
            return
        self._cancel_auto_timer()
        self.workflow.building = revision(self.job)
        self._busy = True
        self.progress.configure(value=0, maximum=len(self.job.inputs))
        self.var_status.set("building…")
        self.log.write(f"Starting build: {self.job.mode} · style {self.job.css.style_id} · "
                       f"{len(self.job.inputs)} file(s)")
        # Freeze the job on the Tk thread, before the next edit can arrive.
        threading.Thread(target=self._build_worker, args=(copy.deepcopy(self.job),),
                         daemon=True).start()

    def _build_worker(self, job) -> None:
        """Use the same merge, naming and per-file error rules as scripted builds."""
        results: list[pipeline.BuildResult] = []
        errors: list[str] = []

        written = 0

        def progress(stage: str, detail: str = "") -> None:
            nonlocal written
            if stage == "files":
                written += 1
                self._queue.put(("progress", written))
            self._queue.put(("log", f"{stage:9} {detail}", "dim"))

        try:
            for result in pipeline.build_job(job, progress=progress):
                if result.print_pdf:
                    results.append(result)
                    self._queue.put(("log", f"done: {result.summary()}", "ok"))
                else:
                    errors.append(f"{result.source}: {'; '.join(result.warnings)}")
                for warning in result.warnings:
                    self._queue.put(("log", f"! {warning}", "warn" if result.print_pdf else "err"))
        except Exception as exc:
            errors.append(str(exc))
            self._queue.put(("log", f"Build failed: {exc}", "err"))
        finally:
            self._queue.put(("progress", len(job.inputs)))
            self._queue.put(("done", (results, errors)))

    def action_proof(self) -> None:
        """Write a proof sheet for the current settings and open it.

        No build needed: the sheet reports the inks, the ruler, the trim and the settings —
        it reads the built PDF for its font list only when there is one.
        """
        from .. import proof as proof_mod

        if not self._valid():
            return
        self._collect()
        try:
            geom = geometry.resolve(self.job, self.style)
        except Exception as exc:
            self.log.write(f"Proof sheet: {exc}", "err")
            return
        built = self._recent_pdf()
        if built is not None:
            out = Path(built).with_name(Path(built).stem + "_proof.pdf")
        else:
            where = Path(self.job.output_dir) if self.job.output_dir else (
                Path(self.job.inputs[0]).parent if self.job.inputs else Path.cwd())
            out = where / "mdprint_proof.pdf"
        try:
            path = proof_mod.build_proof_sheet(
                self.job, self.style, geom, out_pdf=out, print_pdf=built,
                logical_pages=int(self.session.preview_pages or 0))
        except Exception as exc:
            self.log.write(f"Proof sheet failed: {exc}", "err")
            return
        self.log.write(f"Proof sheet: {path.name} (inks, ruler, trim, settings)", "ok")
        self.var_status.set(f"Proof sheet: {path.name}")
        try:
            render.open_with_default_app(str(path))
        except Exception as exc:
            self.log.write(f"Could not open {path.name}: {exc}", "warn")

    def action_check(self) -> None:
        """Run `mdprint check`: build a control sheet, report PASS/FAIL, open the report."""
        if not self._valid():
            return
        self._collect()
        if not self.job.inputs:
            messagebox.showinfo("mdprint", "Add a Markdown file first.")
            return
        if self._busy:
            return
        self._busy = True
        self.progress.configure(value=0, maximum=len(self.job.inputs))
        self.var_status.set("Control sheet…")
        self.log.write("Control sheet: guides, imposition check, report")
        # Tk variables may only be touched on the main thread, so resolve the level here
        level = self._check_level()
        threading.Thread(target=self._check_worker, args=(copy.deepcopy(self.job), self.style, level),
                         daemon=True).start()

    def _check_level(self) -> str | None:
        """The overlay level for `mdprint check`: None lets the job/check decide."""
        raw = (self.var_check_level.get() or "").strip()
        if not raw or raw.lower().startswith("as in the job"):
            return None
        return LEVEL_TOKEN.get(raw, overlay.level(raw))

    def _check_worker(self, job, style, level: str | None = None) -> None:
        reports = []
        sources = list(job.inputs)
        if job.combine and len(sources) > 1:
            sources = [sources[0]]          # one control sheet for the merged document
        for index, md in enumerate(sources, start=1):
            try:
                one = copy.deepcopy(job)
                if not job.combine:
                    one.inputs = [md]
                report = check.run(one, md, level=level, report=True, style=style,
                                   progress=lambda stage, detail="": self._queue.put(
                                       ("log", f"  [{stage}] {detail}")))
                reports.append(report)
                verdict = "ok" if report.passed else "err"
                self._queue.put(("log", f"Control sheet {Path(md).name}: {report.verdict}",
                                 verdict))
                for warning in report.warnings[:4]:
                    self._queue.put(("log", f"! {warning}", "warn"))
                cells = (f"{report.ok} cells correct, {report.empty} planned blank, "
                         f"{report.bad} deviating") if report.cells else \
                        "no imposition (1 page per sheet)"
                self._queue.put(("log", f"  {cells}", verdict))
            except Exception as exc:
                self._queue.put(("log", f"Control sheet failed: {exc}", "err"))
            self._queue.put(("progress", index))
        self._queue.put(("check_done", (reports,)))

    def _check_done(self, reports) -> None:
        self._busy = False
        failed = [r for r in reports if not r.passed]
        self.var_status.set("Control sheet: " + ("FAIL" if failed else "PASS")
                            if reports else "Control sheet failed")
        if reports and self.var_check_open.get():
            report_pdf = reports[-1].files.get("report (pdf)")
            if report_pdf and Path(report_pdf).is_file():
                try:
                    render.open_with_default_app(report_pdf)
                except Exception as exc:
                    self.log.write(f"Report could not be opened: {exc}", "warn")
        if failed:
            messagebox.showwarning("mdprint",
                                   "Control sheet reports deviations — see log "
                                   "and report.")

    def _pump(self) -> None:
        """Drain worker messages on the Tk main loop."""
        if self._pump_timer is not None:
            self.after_cancel(self._pump_timer)
            self._pump_timer = None
        try:
            while True:
                kind, payload, *rest = self._queue.get_nowait()
                if kind == "log":
                    self.log.write(payload, rest[0] if rest else "")
                elif kind == "progress":
                    self.progress.configure(value=payload)
                elif kind == "done":
                    self._build_done(*payload)
                elif kind == "check_done":
                    self._check_done(*payload)
                elif kind == "auto":
                    self._auto_preview_done(*payload)
                elif kind == "auto_skip":        # test mode: a window without a browser render
                    self._auto_running = False
                    self.live.label_info.configure(text="test mode · not rendered")
                elif kind == "auto_error":
                    self._auto_running = False
                    self.log.write(f"Auto-preview failed: {payload}", "err")
                elif kind == "auto_sample":
                    if self._valid() and rest and rest[0] == revision(self._collect()):
                        self._live_pdf(*payload)
                elif kind == "auto_sample_error":
                    self.log.write(f"Live pane render failed: {payload}", "warn")
                elif kind == "swatch_img":
                    self._swatch_img(*payload)
                elif kind == "swatch_idle":
                    if self._swatch_want is not None and self.swatch._path is None:
                        self._refresh_swatch(self._swatch_want[0])
                elif kind == "swatch_error":
                    self._swatch_thread = None
                    self.swatch.set_status(f"Style sample failed: {payload}")
                    self.log.write(f"Style sample failed: {payload}", "err")
                elif kind == "sample":
                    self._sample_running = False
                    window = self.sample_window()
                    if window is not None:
                        pdf, seconds = payload
                        window.show_pdf(pdf, seconds)
                        self.var_status.set(f"Type sample in {seconds * 1000:.0f} ms")
                    if self._sample_pending:
                        # settings kept changing while it rendered: one follow-up, latest wins
                        self._sample_pending = False
                        self._maybe_sample_refresh(None)
                elif kind == "sample_error":
                    self._sample_running = False
                    self._sample_fp = None
                    window = self.sample_window()
                    if window is not None:
                        window.var_state.set(f"failed: {payload}")
                    self.log.write(f"Type sample failed: {payload}", "warn")
                elif kind == "cache_pruned":
                    self.log.write(payload, "dim")
                elif kind == "pages_counted":
                    self._pages_counted(*payload)
                elif kind == "pages_error":
                    self._counting = False
                    self.session.pages_fingerprint = None
                    self.log.write(f"Page count not obtainable: {payload}", "warn")
        except queue.Empty:
            self._watch_sources()
        try:
            if self.winfo_exists():
                self._pump_timer = self.after(POLL_MS, self._pump)
        except Exception:
            self._pump_timer = None

    def _build_done(self, results, errors) -> None:
        # the build this one supersedes must be read *before* `last_results` is overwritten:
        # what was in force a moment ago is what the changed-page comparison is about
        previous_pdf = Path(self.last_results[-1].print_pdf) if self.last_results else None
        self._busy = False
        flow = self.workflow
        pending, flow.print_after = flow.print_after, False
        started, flow.building = flow.building, None
        if errors:
            messagebox.showerror("mdprint", "\n".join(errors[:6]))
        if errors or not results:
            self.var_status.set("Build failed")
            self._update_freshness()
            return
        if not self._valid() or (started and started != revision(self._collect())):
            self.var_status.set("Build finished for an earlier revision")
            self.log.write(f"Earlier revision saved to {results[-1].print_pdf}", "warn")
            self._maybe_auto_preview()
            return
        self.last_results = results
        flow.complete(self.job, results[-1].print_pdf)
        self._auto_fingerprint = flow.finished
        self._auto_pending = False
        last = results[-1]
        # the build just proved the real length: use it (and skip the count render)
        self._show_page_count(last.logical_pages, "from the build")
        self.session.pages_fingerprint = self._pages_fingerprint()
        self.log.write(f"created: {', '.join(Path(r.print_pdf).name for r in results)}",
                       "ok")
        # the build settled the geometry: re-plan with the length it proved, then adopt
        # that plan as the baseline a later edit is diffed against.  Neither renders —
        # planning is geometry only (the preview below is the render).
        self.action_render_preview(auto=True)
        self.refresh_plan()
        self.accept_plan()
        # say which pages moved since the previous build of the same input
        self._report_build_changes(previous_pdf, last.print_pdf)
        if pending:
            self.action_print_preview()

    def action_render_preview(self, auto: bool = False) -> None:
        if not self._valid():
            return
        if not auto and self.job.inputs and not self.workflow.current(self._collect()):
            self.action_build()
            return
        target = self._recent_pdf()
        if target is None or not Path(target).is_file():
            if self.var_auto.get() and self.job.inputs:
                self._auto_fingerprint = None
                self._maybe_auto_preview()
                return
            if auto:
                return
            messagebox.showinfo("mdprint", "No PDF yet — build first "
                                           "(Ctrl+B) or switch on auto-preview.")
            return
        self.var_status.set("Rendering preview…")
        self.update_idletasks()
        try:
            self.preview.set_sources(target, self._reader_sibling(target))
            count = self.preview.page_count
            self.log.write(f"Preview: {Path(target).name} ({count} pages, "
                           f"source: "
                           f"{'Reading pages' if self.preview.var_source.get() == 'reader' else 'Sheet'})")
            self._update_freshness()
            self.var_status.set("Preview ready")
        except Exception as exc:
            self.log.write(f"Preview failed: {exc}", "err")
            self.var_status.set("Preview failed")

    def _report_build_changes(self, previous_pdf, current_pdf) -> None:
        """Say which pages differ from the previous build of the same input.

        The comparison is `compare_builds` (which reuses `mdprint.pdfdiff`); the changed
        pages are marked in the preview.  A first build — nothing to compare against — says
        nothing at all, rather than pretending the whole document is unchanged.
        """
        current = Path(current_pdf)
        if previous_pdf is None or not Path(previous_pdf).is_file():
            self.preview.set_changed_pages(set(), current)
            return
        if Path(previous_pdf).resolve() == current.resolve():
            self.preview.set_changed_pages(set(), current)     # the same file: not a build
            return
        try:
            total, changed = compare_builds(previous_pdf, current)
        except Exception as exc:                 # a comparison must never fail a build
            self.log.write(f"Build comparison skipped: {exc}", "warn")
            return
        if not changed:
            self.var_status.set(f"no page differs from the last build ({total} pages)")
            self.preview.set_changed_pages(set(), current)
            return
        self.var_status.set(f"{len(changed)} of {total} pages differ from the last build")
        self.log.write(f"{len(changed)} of {total} pages differ from the last build "
                       f"({Path(previous_pdf).name} → {current.name})", "warn")
        self.preview.set_changed_pages(set(changed), current)

