"""The auto preview, the live pane, the spread and the type sample.

Part of `MdprintGui` (see `app.py`), split out whole: everything about
showing the document as you edit — the debounced auto render, the live
pane, verso/recto spread and the detached 1:1 type sample.  The methods
use `self.*` exactly as they did inside the one class (a move, not a
rewrite).
"""
from __future__ import annotations

import copy
import threading
import time
import tkinter as tk
from pathlib import Path

from .. import geometry, pipeline
from .. import spread as spreadlib
from ..spec import Job
from ..styles import get_style
from . import theme
from ._state import GuiState
from .const import (
    DEFAULT_AUTO_DELAY_MS,
    SAMPLE_CHARS,
    SPREAD_CHARS,
    TEST_MODE,
)
from .widgets import TypeSampleWindow
from .workflow import revision


class PreviewMixin(GuiState):

    """PreviewMixin — see docs; part of `MdprintGui`.

    The methods use `self.*` exactly as they did inside the one
    class, so behaviour is unchanged by the move.
    """

    # ------------------------------------------------------------------ auto preview
    def _auto_toggled(self) -> None:
        if self.var_auto.get():
            self.log.write("Auto-preview on: after every change the full "
                           "print sheet is re-built and drawn into the preview pane.")
            self._auto_fingerprint = None
            self._maybe_auto_preview()
        else:
            self._cancel_auto_timer()
            self.log.write("Auto-preview off.")

    def _cancel_auto_timer(self) -> None:
        if self._auto_timer is not None:
            try:
                self.after_cancel(self._auto_timer)
            except tk.TclError:
                pass                      # the timer already fired
            self._auto_timer = None

    @staticmethod
    def _fingerprint(job: Job, geom) -> tuple:
        return revision(job)

    def _maybe_auto_preview(self, geom=None) -> None:
        """Queue a first-page render if auto-update is on and something changed."""
        if not self.var_auto.get() or self._busy or not self.job.inputs:
            return
        if not self._valid() or (self.workflow.current(self.job) and not self._live_active()):
            return
        if self.state() == "iconic":
            # nobody is looking at the pane: skip the render, and re-check when the window
            # comes back (the fingerprint is left unset, so the next call still wants one)
            return
        try:
            geom = geom or geometry.resolve(self.job, self.style)
            fingerprint = self._fingerprint(self.job, geom)
        except Exception as exc:                # never silently skip the preview
            self.log.write(f"Auto-preview not scheduled: {exc}", "warn")
            return
        if fingerprint == self._auto_fingerprint:
            return
        if self._auto_running:
            self._auto_pending = True
            return
        delay = max(200, int(self.var_auto_delay.get() or DEFAULT_AUTO_DELAY_MS))
        self._cancel_auto_timer()
        self._auto_timer = self.after(delay, self._auto_preview_now)

    def _auto_preview_now(self) -> None:
        self._auto_timer = None
        if not self.var_auto.get() or self._busy or self._auto_running:
            return
        if not self.job.inputs:
            return
        if not self._valid():
            return
        self.workflow.drafting = revision(self._collect())
        self._auto_running = True
        self.var_status.set("Auto-preview…")
        job = copy.deepcopy(self.job)              # snapshot for the worker thread
        source = job.inputs[0 if job.combine else -1]
        style_dir = self.job.css.style_dir
        live = self._live_active()                   # read the tick on the main thread
        spread = live and bool(self.var_spread.get())  # … and the spread tick with it
        threading.Thread(target=self._auto_preview_worker,
                         args=(job, source, style_dir, live, spread, self.workflow.drafting),
                         daemon=True).start()

    def _auto_preview_worker(self, job: Job, source: str, style_dir: str,
                             live: bool = False, spread: bool = False,
                             requested: tuple | None = None) -> None:
        if TEST_MODE:
            # A widget test must not wait on a browser render: it is what made a suite of Tk
            # windows in one process hang past 240 s.  The pane's own tests assert widget
            # state (mapped, above the plan, 1:1 zoom), which needs no rendered page.
            self._queue.put(("auto_skip", "test mode"))
            return
        started = time.perf_counter()
        from .. import preview_build
        try:
            style = get_style(job.css.style_id or None, style_dir or None)
            # The main preview is the FULL PRINT SHEET of all inputs combined: the real
            # build path, cached by content + settings, never a truncated first-file sheet.
            info = preview_build.render_full_preview(job, style=style)
            pdf = info.print_pdf
            self._queue.put(("auto", (str(pdf), time.perf_counter() - started,
                                      info.logical_pages, info.reader_pdf)))
        except Exception as exc:
            self._queue.put(("auto_error", str(exc)))
            return
        if not live:
            return
        # The live 1:1 pane is strictly the LOGICAL page (columns applied, no imposition):
        # page 1 comes from the reader PDF this full preview already produced.
        try:
            page = None
            if info.reader_pdf is not None:
                # the full preview already has every logical page
                page = preview_build.first_pages_pdf(info.reader_pdf, 3 if spread else 1)
            if page is None and not spread:
                page = pipeline.sheet_first_pages(pdf, 1)
            if page is None:
                # a spread needing pages the full preview lacks, or a preview without a
                # reader PDF: that path keeps its own small truncated render
                page = pipeline.render_first_page(
                    job, source, style=style,
                    char_limit=SPREAD_CHARS if spread else SAMPLE_CHARS,
                    pages=3 if spread else 1)
            shown, note = str(page), "logical page 1"
            if spread:
                composed = spreadlib.build_spread_pdf(
                    page, Path(page).with_name(Path(page).stem + "_spread.pdf"), first=2)
                if composed is not None:
                    shown = str(composed)
                    note = spreadlib.spread_note(
                        2, 3, binding_mm=float(getattr(job.content, "binding_mm", 0.0) or 0.0))
                else:
                    # not a failure, but it must not be silent: a short document has no page 3
                    note = "logical page 1 — no spread (needs at least 3 pages)"
            info = (shown, time.perf_counter() - started, note)
            self._queue.put(("auto_sample", info, requested))
        except Exception as exc:
            self._queue.put(("auto_sample_error", str(exc)))

    def _auto_preview_done(self, pdf: str, seconds: float, pages: int = 0,
                           reader: Path | None = None) -> None:
        self._auto_running = False
        try:
            if (self._busy or not self._valid() or self.workflow.current(self.job)
                    or self.workflow.drafting != revision(self._collect()) or not self.var_auto.get()):
                self._auto_pending = False
                if not self.workflow.current(self.job):
                    self._maybe_auto_preview()
                return
            self.preview.var_source.set("print")
            self.preview.set_sources(pdf, reader)
            self._auto_fingerprint = self.workflow.drafting
            if pages and self.session.pages_source != "typed by hand":
                self._show_page_count(pages, "from the draft")
                self.session.pages_fingerprint = self._pages_fingerprint()
                self.refresh_plan()
            self.var_freshness.set("Draft · final PDF out of date · build to print")
            self.preview.label_info.configure(
                text=f"Auto-preview · {self.preview.page_count} sheet(s) · "
                     f"{seconds * 1000:.0f} ms · full sheet")
            self.var_status.set(f"Auto-preview in {seconds * 1000:.0f} ms")
        except Exception as exc:
            self.log.write(f"Auto-preview failed: {exc}", "err")
        if self._auto_pending:
            self._auto_pending = False
            self._maybe_auto_preview()

    # ------------------------------------------------------------------ live pane
    def _live_active(self) -> bool:
        """Render the live pane only while it is on screen and ticked."""
        return bool(self._live_shown) and bool(self.var_live.get())

    def set_live_pane(self, shown: bool | None = None) -> None:
        """Show or hide the live pane (the tick and the View menu both land here).

        It sits at the top of the output column, above the imposition plan — the sheet you
        fold and the sheet at real size belong together.
        """
        shown = bool(self.var_live.get()) if shown is None else bool(shown)
        was = self._live_shown
        self._live_shown = shown
        self.var_live.set(shown)
        pane = getattr(self, "live_pane", None)
        split = getattr(self, "main_split", None)
        if pane is not None and split is not None:
            try:
                managed = str(pane) in set(split.panes())
                if shown and not managed:
                    split.insert(0, pane, weight=2)      # own sidebar, left of the preview
                elif not shown and managed:
                    split.forget(pane)
            except tk.TclError as exc:
                self.log.write(f"Live pane: {exc}", "warn")
        theme.save_settings({"live_pane": shown})
        if getattr(self, "var_live_menu", None) is not None:
            self.var_live_menu.set(shown)
        self.live.label_info.configure(text="live · logical page 1" if shown else "paused")
        if shown and not was:
            self._auto_fingerprint = None      # it has never rendered: ask for one now
            self._maybe_auto_preview()

    def set_spread(self) -> None:
        """The facing-pairs tick: remember it and ask for a fresh render of the other thing."""
        shown = bool(self.var_spread.get())
        theme.save_settings({"spread": shown})
        if self._live_active():
            self._auto_fingerprint = None      # the pane shows a different thing now
            self._maybe_auto_preview()

    def _live_pdf(self, pdf: str, seconds: float, note: str = "logical page 1") -> None:
        """The worker finished a logical-page (or spread) render: show it, unless it went away."""
        if not self._live_active():
            return
        try:
            self.live.load_pdf(pdf)
            self.live.label_info.configure(text=f"live · {seconds * 1000:.0f} ms · {note}")
        except Exception as exc:
            self.log.write(f"Live pane render failed: {exc}", "warn")

    # ------------------------------------------------------------------ type sample
    def sample_window(self):
        """The detached 1:1 type-sample window, or None while it is closed."""
        window = self._sample_window
        if window is None:
            return None
        try:
            if not window.winfo_exists():
                self._sample_window = None
                return None
        except Exception:
            self._sample_window = None
            return None
        return window

    def action_show_sample(self) -> None:
        """Open (or raise) the detached type sample window; it keeps itself up to date."""
        if not self.job.inputs:
            self.log.write("Add a Markdown file to render a 1:1 type sample.", "warn")
            return
        window = self.sample_window()
        if window is None:
            window = TypeSampleWindow(self, self.scratch,
                                      on_sample=self._request_sample)
            window.protocol("WM_DELETE_WINDOW", self._close_sample_window)
            self._sample_window = window
            self.log.write("Type sample 1:1 open — live while you edit "
                           "(Ctrl+Shift+T, Esc closes).")
        try:
            window.deiconify()
            window.lift()
            window.focus_set()
        except tk.TclError:
            pass                          # the sample window was closed again before it showed
        self._sample_fp = None                  # a fresh window always wants a render
        self._request_sample()

    def _close_sample_window(self) -> None:
        window = self.sample_window()
        self._sample_window = None
        self._sample_fp = None
        if window is not None:
            try:
                window.destroy()
            except tk.TclError:
                pass                      # the sample window is already gone

    def _request_sample(self) -> None:
        """Render the first SAMPLE_CHARS characters with the current CSS, at 1:1.

        The "does my type look right" view: the real document's opening, its real stylesheet,
        at 100 % so a 7.5 pt body is 7.5 pt on screen.  Same truncated-source path as the live
        preview — and cached, so re-asking after an unrelated edit costs nothing.
        """
        if TEST_MODE:
            return
        window = self.sample_window()
        if window is None or not window.live():
            return
        if not self.job.inputs:
            self.log.write("Add a Markdown file to render a 1:1 type sample.", "warn")
            return
        if self._sample_running or self._busy:
            self._sample_pending = True          # coalesce: one render, the latest settings
            return
        self._sample_running = True
        window.mark_dirty()
        job = copy.deepcopy(self.job)          # snapshot for the worker thread
        source, style_dir = job.inputs[0 if job.combine else -1], job.css.style_dir
        threading.Thread(target=self._sample_worker,
                         args=(job, source, style_dir), daemon=True).start()

    def _sample_worker(self, job: Job, source: str, style_dir: str) -> None:
        started = time.perf_counter()
        try:
            style = get_style(job.css.style_id or None, style_dir or None)
            pdf = pipeline.render_first_page(job, source, style=style,
                                             char_limit=SAMPLE_CHARS, pages=1)
            self._queue.put(("sample", (str(pdf), time.perf_counter() - started)))
        except Exception as exc:
            self._queue.put(("sample_error", str(exc)))

    def _maybe_sample_refresh(self, geom) -> None:
        """Ask the live sample window for a fresh render when the look changed."""
        window = self.sample_window()
        if window is None or not window.live():
            self._sample_fp = None
            return
        try:
            geom = geom or geometry.resolve(self.job, self.style)
            window.set_geometry(geom, self.job.sheet.gap_mm or 0.0)
            fingerprint = self._fingerprint(self.job, geom)
        except Exception:
            return
        if fingerprint == self._sample_fp:
            return
        self._sample_fp = fingerprint
        self._request_sample()

