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
        self._collect()
        if not self.job.inputs:
            messagebox.showinfo("mdprint", "Add a Markdown file first.")
            return
        if self._busy:
            return
        self._busy = True
        self.progress.configure(value=0, maximum=len(self.job.inputs))
        self.var_status.set("building…")
        self.log.write(f"Starting build: {self.job.mode} · style {self.job.css.style_id} · "
                       f"{len(self.job.inputs)} file(s)")
        threading.Thread(target=self._build_worker, daemon=True).start()

    def _build_worker(self) -> None:
        # a full copy, not presets.capture(): the capture drops the session fields
        # (inputs, output_dir), and this worker needs them
        job = copy.deepcopy(self.job)
        results: list[pipeline.BuildResult] = []
        errors: list[str] = []
        for index, md in enumerate(list(job.inputs), 1):
            try:
                res = pipeline.build_file(job, md, progress=lambda s, d="":
                                          self._queue.put(("log", f"{s:9} {d}", "dim")))
                results.append(res)
                self._queue.put(("log", f"done: {res.summary()}", "ok"))
                for warning in res.warnings:
                    self._queue.put(("log", f"! {warning}", "warn"))
            except Exception as exc:
                errors.append(f"{md}: {exc}")
                self._queue.put(("log", f"Error in {Path(md).name}: {exc}", "err"))
            self._queue.put(("progress", index))
        self._queue.put(("done", (results, errors)))

    def action_proof(self) -> None:
        """Write a proof sheet for the current settings and open it.

        No build needed: the sheet reports the inks, the ruler, the trim and the settings —
        it reads the built PDF for its font list only when there is one.
        """
        from .. import proof as proof_mod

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
        threading.Thread(target=self._check_worker, args=(level,), daemon=True).start()

    def _check_level(self) -> str | None:
        """The overlay level for `mdprint check`: None lets the job/check decide."""
        raw = (self.var_check_level.get() or "").strip()
        if not raw or raw.lower().startswith("as in the job"):
            return None
        return LEVEL_TOKEN.get(raw, overlay.level(raw))

    def _check_worker(self, level: str | None = None) -> None:
        reports = []
        sources = list(self.job.inputs)
        if self.job.combine and len(sources) > 1:
            sources = [sources[0]]          # one control sheet for the merged document
        for index, md in enumerate(sources, start=1):
            try:
                one = copy.deepcopy(self.job)
                one.inputs = list(self.job.inputs) if self.job.combine else [md]
                report = check.run(one, md, level=level, report=True, style=self.style,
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
                    self.log.write(f"Page count not obtainable: {payload}", "warn")
        except queue.Empty:
            pass                          # nothing arrived in the queue this tick
        try:
            if self.winfo_exists():
                self._pump_timer = self.after(POLL_MS, self._pump)
        except Exception:
            self._pump_timer = None

    def _build_done(self, results, errors) -> None:
        # the build this one supersedes must be read *before* `last_results` is overwritten:
        # what was in force a moment ago is what the changed-page comparison is about
        previous_pdf = self._recent_pdf()
        self._busy = False
        self.last_results = results
        self.var_status.set("done" if not errors else f"{len(errors)} errors")
        if results:
            last = results[-1]
            # the build just proved the real length: use it (and skip the count render)
            self.session.preview_pages = max(1, last.logical_pages)
            self.session.pages_source = "from the build"
            self.session.pages_fingerprint = self._pages_fingerprint()
            self.log.write(f"created: {', '.join(Path(r.print_pdf).name for r in results)}",
                           "ok")
            # the build settled the geometry: re-plan with the length it proved, then adopt
            # that plan as the baseline a later edit is diffed against.  Neither renders —
            # planning is geometry only (the preview below is the render).
            self.refresh_plan()
            self.accept_plan()
            self.action_render_preview(auto=True)
            # say which pages moved since the previous build of the same input
            self._report_build_changes(previous_pdf, last.print_pdf)
        if errors:
            messagebox.showerror("mdprint", "\n".join(errors[:6]))
        if self.var_auto.get():
            self._auto_fingerprint = None
            self._maybe_auto_preview()

    def action_render_preview(self, auto: bool = False) -> None:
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

