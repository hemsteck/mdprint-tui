"""mdprint GUI (Tkinter/ttk) — native widgets, debounced previews, threaded builds.


Layout (every pane border is a draggable sash)
    left    input files · output mode · two preset lists (print set-up / look) · the
            format sidebar: style picker, every look section, CSS variables
    centre  page preview (big, square, optional auto-update) | imposition plan | geometry
    middle  option tabs for the print set-up (Sheet, Output)
    bottom  log, action bar with status


The split is the point: a *print set-up* (mode, paper, imposition, marks, files) and a
*look* (columns, type, margins, CSS) are stored and applied as separate presets, so any
set-up can be combined with any look.  Everything that shapes the look therefore lives
in the one scrolling sidebar, together with the CSS variables — including the ones no
style and no setting fills, which are shown with the base stylesheet's default.


Why this exists next to the Textual TUI: the terminal front end must repaint the
whole screen for every state change (431 widgets), which costs ~200 ms per
keystroke over a terminal/remote link.  This window updates native widgets only,
recomputes the plan at most every 150 ms while typing and renders previews in a
worker thread, so editing stays instant.


Start:  python -m mdprint gui [file.md …]   or   mdprint.cmd  (no arguments)
Keys:   Ctrl+B build · Ctrl+P plan · Ctrl+O open PDF · Ctrl+R refresh preview
        Ctrl+S save job · Ctrl+L load job · Ctrl+Shift+S update preset
        Ctrl+Shift+P print · Ctrl+K control sheet · F5 preview
"""
from __future__ import annotations

import os
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from .. import cache as cachelib
from .. import (
    cssbuild,
    geometry,
    pipeline,
    presets,
    render,
)
from ..session import Session
from ..spec import Job
from ..styles import get_style
from . import theme

#: Timing, sizing and test-mode constants live in `const.py` so the mixins this module is now
#: made of share one source of truth with it (they used to be duplicated the day the window was
#: split).  Imported here too: the GUI's own methods and its tests refer to them by these names.
from .build_ctl import BuildMixin, compare_builds
from .const import (
    _PREWARMED,
    AUTO_PREVIEW_CHARS,
    COUNT_DELAY_MS,
    COUNT_MAX_KB,
    DEBOUNCE_MS,
    DEFAULT_AUTO_DELAY_MS,
    FILTER_DEBOUNCE_MS,
    HOW_TEXT,
    POLL_MS,
    SAMPLE_CHARS,
    SPREAD_CHARS,
    TEST_MODE,
)
from .formmap import FormMap
from .inputs_ctl import InputsMixin
from .layout import LayoutMixin
from .look_ctl import LookMixin
from .plan_ctl import PlanMixin
from .presets_ui import PresetsMixin
from .preview_ctl import PreviewMixin
from .swatch_ctl import SwatchMixin
from .widgets import LEVEL_TOKEN, StylePicker, TypeSampleWindow

__all__ = [
    "MdprintGui",
    "run",
    "compare_builds",
    "_enable_hidpi",
    "LEVEL_TOKEN",
    "StylePicker",
    "TypeSampleWindow",
    "_PREWARMED",
    "AUTO_PREVIEW_CHARS",
    "COUNT_DELAY_MS",
    "COUNT_MAX_KB",
    "DEBOUNCE_MS",
    "DEFAULT_AUTO_DELAY_MS",
    "FILTER_DEBOUNCE_MS",
    "HOW_TEXT",
    "POLL_MS",
    "SAMPLE_CHARS",
    "SPREAD_CHARS",
    "TEST_MODE",
]


# The timing, sizing and test-mode constants this window is tuned with live in `const.py`, so
# that the mixins it is now made of (`layout.py`, `swatch_ctl.py`, `presets_ui.py`) share one
# source of truth with it.  They used to be defined here *and* there for exactly one commit.
# (TEST_MODE's docstring in `const.py` explains what a widget test skips, and why.)


#: Set by `tests/__init__.py`.  A GUI test wants a window and nothing else: no warm-browser
#: probe, no debounced plan, no page count, no style prewarm, no 1:1 type sample.  Those are
#: exactly the things that made a suite of Tk windows in one process stall for two minutes in
#: `GuiTestCase.setUp` — the harness waiting on work that was never about the code under test.
#: (TEST_MODE comes from `const.py` — see its docstring for what a widget test skips.)


class MdprintGui(BuildMixin, PreviewMixin, PlanMixin, LookMixin, InputsMixin, LayoutMixin, SwatchMixin, PresetsMixin, tk.Tk):
    """Main window."""

    def __init__(self, inputs: list[str] | None = None,
                 job_path: str | None = None, style_dir: str | None = None,
                 theme_name: str | None = None):
        super().__init__()
        self._start_theme = theme.normalise(theme_name) if theme_name else None
        self._initializing = True
        #: things that went wrong *before* the log pane existed (a saved setting that would not
        #: restore, a job field that would not load).  They used to be swallowed, which is the
        #: worst failure mode: a partial load that looks complete.  Flushed at the end of
        #: __init__, when there is somewhere to say it.
        self._startup_warnings: list[str] = []
        # set BEFORE any widget is built: building a form fires var write-traces that
        # run _capture_state(), which reads these flags — an unset attribute would make
        # Tk re-raise it through __getattr__ as `'_tkinter.tkapp' has no attribute`.
        self._undo_stack: list[dict] = []
        self._redo_stack: list[dict] = []
        self._restoring = False
        self._applying_preset = False
        self._committed: dict | None = None
        self.title("mdprint — Markdown → A4 · Booklet · Zine")
        self._tune_scaling()
        self._set_icon()
        self.geometry("1500x950")
        self.minsize(1000, 640)
        try:                              # a print job wants the whole screen
            self.state("zoomed")
        except tk.TclError:
            pass                          # the window manager may not know "zoomed"
        saved_settings = theme.load_settings()
        saved_geom = saved_settings.get("geometry")
        if saved_geom and saved_settings.get("win_state") != "zoomed":
            try:                          # an un-zoomed window comes back the same size
                self.state("normal")
                self.geometry(saved_geom)
            except tk.TclError:
                pass                      # the remembered geometry is unusable; the default stands
        self.job: Job = presets.default_job()      # DIN A4, four columns
        #: derived state lives here, not on the job: a page count the window guessed
        #: or counted is a property of this sitting, and a preset must never carry it
        self.session: Session = Session()
        self._created = time.time()
        if style_dir:
            self.job.css.style_dir = style_dir
        self.style = None
        self.style_list: list = []
        self.plan = None
        #: the plan the summary is diffed against — the plan as of the last build, or of
        #: startup when nothing has been built yet (seeded on the first plan refresh)
        self._plan_baseline: dict | None = None
        #: the plan dict built by the last refresh, kept so a build can settle to it
        self._plan_info: dict | None = None
        self.last_results: list[pipeline.BuildResult] = []
        self.preset_names: list[str] = []
        #: section -> `FormMap` field; the live tabs build on demand, so this is the
        #: mapping that builds a section's tab when it is looked up (see formmap.py)
        self.forms: FormMap = FormMap(self)       # output tabs now, look tabs on demand
        self._vars_fingerprint = None
        self._last_preset: str | None = None
        self._plan_timer: str | None = None
        self._pump_timer: str | None = None
        self._auto_timer: str | None = None
        self._queue: queue.Queue = queue.Queue()
        self._busy = False
        self._closing = False
        self._auto_running = False
        self._auto_pending = False
        self._auto_fingerprint = None
        self.locks: set[str] = presets.load_locks()
        self._swatch_thread: threading.Thread | None = None
        self._swatch_want: tuple[str, str] | None = None     # (style_id, cache key)
        self._swatch_pending: list[tuple[str, str, Job]] = []
        self._swatch_listeners: list[tuple[str, object]] = []
        self._prewarm_batch = 0
        self._prewarm_key: str | None = None
        self._counting = False
        self._count_timer: str | None = None
        self._counted_value: int | None = None   # what the last count concluded
        self._filter_timer: str | None = None    # debounce for the style-list filter
        self._sample_running = False             # a 1:1 type sample is being rendered
        self._sample_pending = False             # a change arrived while it was rendering
        self._sample_fp: tuple | None = None     # settings the shown sample was rendered for
        self._sample_window = None               # detached, live type sample (Toplevel)
        #: the left live pane: shown/ticked state (the menu reads it before the layout
        #: exists, so it is seeded here from the same gui.json the pane reads)
        self._live_shown = bool(theme.load_settings().get("live_pane", True))
        # scratch for preview bitmaps, style samples and the warm browser profile
        self.scratch = cachelib.cache_dir()
        self.scratch.mkdir(parents=True, exist_ok=True)
        self._swatch_dir = self.scratch / "swatches"

        self._setup_style()
        self._build_menu()
        self._build_layout()
        self._load_styles()
        self._refresh_presets()
        self.style = get_style(self.job.css.style_id or None,
                               self.job.css.style_dir or None)
        if not self.job.css.style_id:
            self.job.css.style_id = self.style.id
        self.forms_refresh()
        self._committed = self._field_state()
        for item in inputs or []:
            self.add_input(item)
        if job_path:
            self.load_job_path(job_path)
        self._plan_timer = self.after(50, self.refresh_plan)   # tracked: cancels on destroy
        self._pump_timer = self.after(POLL_MS, self._pump)
        self._refresh_lock_label()
        self._show_cached_swatch()
        # No style sample renders by itself: each one costs a full browser run, and the
        # samples only matter while you compare styles.  The pane shows what is already
        # cached; „Neu", „alle vorbereiten" and the gallery render on request, and
        # „automatisch" brings the old follow-the-style behaviour back.
        self._prewarm_timer = None
        # the cache grows with every preview and sample: trim it in the background
        threading.Thread(target=self._cache_prune_quiet, daemon=True).start()
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self._restore_sidebar_state()
        if theme.current(self) == theme.DARK:
            # the style was set before the widgets existed: re-theme what was built since
            theme.apply(self, theme.current(self))
        self.after_idle(self._schedule_prewarm)   # tracked: cancels on destroy
        self._initializing = False
        self._ready = True                        # a tab opened from here on refreshes itself
        for warning in self._startup_warnings:    # said late, but never not said
            self.log.write(warning, "warn")
        self._startup_warnings.clear()

    def _schedule_prewarm(self) -> None:
        """Start the warm-browser probe once the window has been idle long enough.

        Runs off `after_idle`, so it only ever competes with real user work, and
        re-arms every 200 ms until the age gate (the startup budget the timing
        tests assert) has passed.  A manual *Warm now* action bypasses the gate.
        """
        if TEST_MODE or self._prewarm_timer is not None:
            return
        self._prewarm_timer = self.after(200, self._prewarm_now)

    def _saved_vars_sort(self) -> str:
        saved = theme.load_settings()
        return "Source" if saved.get("vars_sort") == "Source" else "Name"

    def destroy(self) -> None:
        """Cancel pending timers so Tk does not fire callbacks on a dead window."""
        self._closing = True
        try:                                   # save the window layout for next time
            window_state = {"geometry": self.geometry()}
            if self.state() != "normal":
                window_state["win_state"] = self.state()
            window_state["style_filter"] = self.var_style_filter.get()
            try:
                window_state["vars_sort"] = ("Source" if getattr(self, "var_varsort", None)
                                             and self.var_varsort.get() == "Source"
                                             else "Name")
            except tk.TclError:
                pass                      # the widget is gone; remember the default order
            try:
                window_state["pane_tab"] = self.notebook.index(self.notebook.select())
            except (tk.TclError, AttributeError):
                pass                      # no notebook (or no selection) at teardown
            theme.save_settings(window_state)
        except (tk.TclError, OSError, AttributeError):
            pass                          # closing: a failed state save must not block shutdown
        for timer in (self._plan_timer, self._pump_timer, self._auto_timer,
                      self._count_timer, self._filter_timer,
                      getattr(self, "_split_job", None),
                      getattr(self, "_prewarm_timer", None)):
            if timer:
                try:
                    self.after_cancel(timer)
                except tk.TclError:
                    pass                  # the timer already fired
        self._plan_timer = self._pump_timer = self._auto_timer = None
        self._count_timer = None
        self._split_job = None
        try:
            render.stop_warm()               # the shared renderer is per app process
        except Exception:
            pass                          # the renderer may already be down at exit; teardown
        try:
            super().destroy()
        except tk.TclError:
            pass                          # the window is already gone; teardown must not raise

    # ------------------------------------------------------------------ chrome
    def _setup_style(self) -> None:
        """Apply the remembered window theme (light or dark)."""
        self.var_theme = tk.StringVar(value=self._start_theme or theme.saved_theme())
        theme.apply(self, self.var_theme.get())

    def set_theme(self, name: str) -> None:
        """Switch the window theme live and remember the choice."""
        chosen = theme.apply(self, name, persist=True)
        self.var_theme.set(chosen)
        self.log.write(f"Theme: {theme.THEMES[chosen]}", "dim")

    # ------------------------------------------------------------------ appearance
    def _tune_scaling(self) -> None:
        """Match Tk's font scaling to the screen (crisp text on scaled displays).

        With DPI awareness on, Windows no longer scales the window for us, so Tk has to
        scale its fonts itself — otherwise a 150 % display gets tiny type.
        """
        try:
            dpi = float(self.winfo_fpixels("1i"))
            if dpi > 100.0:
                self.tk.call("tk", "scaling", round(dpi / 72.0, 3))
        except (tk.TclError, ValueError):
            pass                          # DPI awareness is best effort; the default scaling stands

    def _set_icon(self) -> None:
        """Window/taskbar icon from the shipped PNG (no binary resource dependency)."""
        for name in ("icon-256.png", "icon.png"):
            path = Path(__file__).with_name(name)
            if not path.is_file():
                continue
            try:
                self._icons = getattr(self, "_icons", [])
                image = tk.PhotoImage(file=str(path))
                self._icons.append(image)          # keep a reference alive
                self.iconphoto(True, image)
                return
            except Exception:
                continue

    # ------------------------------------------------------------------ layout

    # ------------------------------------------------------------------ presets

    def _output_changed(self, key: str) -> None:
        """An edit on a print-set-up tab: replan and settle the 'modified' badge.

        The badge is *value*-driven: a tab shows '· modified' only while its values
        differ from the preset that was last applied, so undoing an edit back to the
        preset clears it on its own.
        """
        self._schedule_plan(key)
        if self._applying_preset or self._initializing:
            return
        for tab, strip in self.preset_strips.items():
            snapshot = self._output_snapshot.get(tab)
            if snapshot is None or not strip.cmb.get():
                continue
            form = self.forms[tab]
            current = {k: str(v.get()) for k, v in form.vars.items() if k in snapshot}
            strip.mark(None, modified=current != snapshot)

    # ------------------------------------------------------------------ plan
    def _field_state(self) -> dict:
        """Every option value, keyed by form-field key — the currency of undo/redo."""
        return {k: str(var.get())
                for form in self.forms.values() for k, var in form.vars.items()
                if var is not None}

    def _capture_state(self) -> None:
        """Record the state *before* an edit so it can be restored.  Idempotent."""
        if self._restoring or self._initializing or self._applying_preset:
            return
        current = self._field_state()
        if not self._committed or current != self._committed:
            self._undo_stack.append(self._committed or current)
            del self._undo_stack[:-60]
            self._redo_stack.clear()
        self._committed = current

    def _apply_state(self, state: dict) -> None:
        self._restoring = True
        try:
            for form in self.forms.values():
                for key, var in form.vars.items():
                    if var is None or key not in state:
                        continue
                    try:
                        var.set(state[key])
                    except (tk.TclError, TypeError, ValueError):
                        pass          # a value the widget cannot hold is skipped
                form.read()
        finally:
            self._restoring = False

    def undo_settings(self) -> None:
        if not self._undo_stack:
            self.log.write("Nothing to undo.", "dim")
            return
        self._redo_stack.append(self._field_state())
        state = self._undo_stack.pop()
        self._committed = state
        self._apply_state(state)

    def redo_settings(self) -> None:
        if not self._redo_stack:
            return
        self._undo_stack.append(self._field_state())
        state = self._redo_stack.pop()
        self._committed = state
        self._apply_state(state)

    # ------------------------------------------------------------------ preview

    @staticmethod
    def _reader_sibling(print_pdf: Path | None) -> Path | None:
        if print_pdf is None:
            return None
        candidate = print_pdf.with_name(print_pdf.stem + "_Leseseiten.pdf")
        return candidate if candidate.is_file() else None

    # ------------------------------------------------------------------ files
    def action_print(self) -> None:
        """Print the built PDF — the same shared path the preview's Print button uses."""
        self.action_print_preview()

    def action_print_preview(self) -> None:
        """Send the on-screen *print* PDF to a printer — through the ONE print path.

        `cli.print_job_results`, which `mdprint print` and `serve`'s ``/print`` also use,
        is the only print path in the project; this builds the sheet's result and hands it
        over.  The reading copy is a reading order, not the imposed sheet, so it is never
        what goes to the printer.  Nothing built means nothing is sent, and the log says so.
        """
        self._collect()
        target = self._recent_pdf()
        if target is None or not Path(target).is_file():
            self.var_status.set("nothing to print")
            self.log.write("Nothing to print — build first (Ctrl+B).", "warn")
            return
        from .. import cli
        result = pipeline.BuildResult(
            source=str(target), mode=self.job.mode,
            style=self.job.css.style_id or "", style_name="", print_pdf=str(target))
        try:
            reports = cli.print_job_results(self.job, [result])
        except Exception as exc:                 # a print must report, never raise
            self.var_status.set("print failed")
            self.log.write(f"Printing failed: {exc}", "err")
            return
        for report in reports or []:
            if report.get("ok"):
                name = report.get("printer") or "the system default printer"
                self.var_status.set(f"sent to {name}")
                self.log.write(f"Printed {report.get('pdf')} to {name} "
                               f"({report.get('status', 'sent')}, "
                               f"paper {report.get('paper')}, 100 %).", "ok")
            else:
                self.var_status.set("print failed")
                self.log.write(report.get("message", "print failed"), "err")

    def action_open_pdf(self) -> None:
        target = self._recent_pdf()
        if target is None:
            messagebox.showinfo("mdprint", "No PDF yet — please build.")
            return
        try:
            render.open_with_default_app(target)
            self.log.write(f"opened: {target}")
        except Exception as exc:
            self.log.write(f"Opening failed: {exc}", "err")

    def action_save_job(self) -> None:
        self._collect()
        path = filedialog.asksaveasfilename(
            title="Save job", defaultextension=".job.json",
            initialfile=f"mdprint-{self.job.mode}.job.json",
            filetypes=[("mdprint Job", "*.json")])
        if not path:
            return
        try:
            self.job.save(path)
            self.log.write(f"Job saved: {path}", "ok")
        except Exception as exc:
            self.log.write(f"Saving failed: {exc}", "err")

    def action_load_job(self) -> None:
        path = filedialog.askopenfilename(title="Load job",
                                          filetypes=[("mdprint Job", "*.json")])
        if path:
            self.load_job_path(path)

    def load_job_path(self, path: str) -> None:
        try:
            loaded = Job.load(path)
        except Exception as exc:
            self.log.write(f"Job could not be loaded: {exc}", "err")
            return
        self._bind_job(loaded)
        self.var_mode.set(self.job.mode)
        self.list_inputs.delete(0, "end")
        for item in self.job.inputs:
            self.list_inputs.insert("end", Path(item).name)
        self.style = get_style(self.job.css.style_id or None,
                               self.job.css.style_dir or None)
        self.forms_refresh()
        self._load_styles(self.var_style_filter.get())
        self._maybe_refresh_swatch(self.current_style_id())
        self.log.write(f"Job loaded: {path}", "ok")
        self._schedule_plan(immediate=True)

    def action_show_css(self) -> None:
        self._collect()
        try:
            self.style = get_style(self.job.css.style_id or None,
                                   self.job.css.style_dir or None)
            geom = geometry.resolve(self.job, self.style)
            css = cssbuild.build_css(self.job, self.style, geom)
            out = Path(self.job.output_dir or ".") / "mdprint-preview.css"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(css, encoding="utf-8")
            self.log.write(f"CSS written: {out}", "ok")
            self.log.write(cssbuild.at_page_rule(geom), "dim")
        except Exception as exc:
            self.log.write(f"CSS failed: {exc}", "err")

    def action_style_table(self) -> None:
        lines = [f"{s.id:22} {s.family:11} {s.name:26} {s.base_pt():5.2f} pt  "
                 f"Density {s.density}/5  {s.usage}" for s in self.style_list]
        self._text_window("Style overview", "\n".join(lines))

    def _about(self) -> None:
        messagebox.showinfo(
            "mdprint",
            "mdprint — Markdown to print-ready PDFs.\n\n"
            "Default: DIN A4, four columns. Modes: pages · booklet · nup · zine · "
            "pocketfold.\n"
            "16 styles with rendered samples and a gallery (Ctrl+G), full CSS control, "
            "imposition included.\n"
            "Presets: pick on the left to load them, “Update” writes the values back.\n"
            "Locks: “pin” next to a field — presets then keep that value.\n"
            "Preview: fit/width/100 %…, the wheel scrolls, dragging moves, "
            "Ctrl+wheel zooms,\ntwo pages side by side and guides "
            "for checking the type area.\n\n"
            "Build: Ctrl+B · Plan: Ctrl+P · Preview: Ctrl+R · "
            "Update preset: Ctrl+Shift+S · Print: Ctrl+Shift+P")

    def log_exception(self, where: str, exc: BaseException | None = None) -> None:
        """Surface an otherwise-swallowed error in the log pane (never throws)."""
        try:
            import traceback
            detail = ("".join(traceback.format_exception_only(type(exc), exc)) if exc
                      else traceback.format_exc(limit=3))
            self.log.write(f"{where} failed: {detail.strip().splitlines()[-1]}", "warn")
        except Exception:
            pass                          # reporting an error must never itself raise

    def action_copy_diagnostics(self) -> None:
        """Copy a support bundle (versions, paths, doctor, recent log) to the clipboard."""
        from .. import __version__, presets, render
        from .. import fonts as fontlib
        lines: list[str] = [
            f"mdprint {__version__}",
            f"OS: {os.name} · Python {sys.version.split()[0]}",
            f"theme: {theme.current(self)}",
            f"style: {self.job.css.style_id}",
            f"presets: {presets.store_path()}",
            f"fonts: {fontlib.store_path()} · installed: {len(fontlib.installed())}",
            f"renderer: {render.find_browser() or 'none (WeasyPrint fallback)'}",
            "",
        ]
        try:
            import contextlib
            import io as _io
            buf = _io.StringIO()
            with contextlib.redirect_stdout(buf):
                pipeline.doctor()
            lines.append(buf.getvalue().strip())
        except Exception as exc:
            lines.append(f"doctor failed: {exc!r}")
        lines += ["", "recent log"]
        lines += self.log.text.get("1.0", "end-1c").splitlines()[-12:]
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self.log.write("Diagnostics copied to the clipboard.", "dim")

    def action_warm_now(self) -> None:
        """Force the warm-browser probe now (bypasses the idle gate)."""
        _PREWARMED["done"] = False
        self._prewarm_now(force=True)
        self.log.write("Warming the renderer… first build will be fast.", "ok")

    def _text_window(self, title: str, content: str) -> None:
        win = tk.Toplevel(self)
        win.title(title)
        text = tk.Text(win, wrap="none", font=("Consolas", 9), width=120, height=30)
        text.insert("1.0", content)
        text.configure(state="disabled")
        text.pack(fill="both", expand=True)


def _enable_hidpi() -> None:
    """Ask Windows for real pixels before Tk starts, so text stays sharp when scaled."""
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)      # system DPI aware
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass                                                    # not Windows: ignore


def run(inputs: list[str] | None = None, job_path: str | None = None,
        style_dir: str | None = None, theme_name: str | None = None) -> int:
    """Open the GUI and block until the window is closed."""
    _enable_hidpi()
    app = MdprintGui(inputs=inputs, job_path=job_path, style_dir=style_dir,
                     theme_name=theme_name)
    app.mainloop()
    return 0

