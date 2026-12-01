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

import copy
import os
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .. import cache as cachelib
from .. import (
    check,
    cssbuild,
    geometry,
    impose,
    overlay,
    pipeline,
    planinfo,
    presets,
    render,
)
from .. import spread as spreadlib
from .. import swatch as swatchlib
from ..planview import geometry_lines
from ..session import Session
from ..spec import Job
from ..styles import get_style, load_styles
from ..tui import fields as F
from . import theme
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

#: Timing, sizing and test-mode constants live in `const.py` so the mixins this module is now
#: made of share one source of truth with it (they used to be duplicated the day the window was
#: split).  Imported here too: the GUI's own methods and its tests refer to them by these names.
from .fontpicker import FontPicker
from .layout import LayoutMixin
from .presets_ui import PresetsMixin
from .swatch_ctl import SwatchMixin
from .widgets import (
    LEVEL_TOKEN,
    StylePicker,
    TypeSampleWindow,
)

# The timing, sizing and test-mode constants this window is tuned with live in `const.py`, so
# that the mixins it is now made of (`layout.py`, `swatch_ctl.py`, `presets_ui.py`) share one
# source of truth with it.  They used to be defined here *and* there for exactly one commit.
# (TEST_MODE's docstring in `const.py` explains what a widget test skips, and why.)


#: Set by `tests/__init__.py`.  A GUI test wants a window and nothing else: no warm-browser
#: probe, no debounced plan, no page count, no style prewarm, no 1:1 type sample.  Those are
#: exactly the things that made a suite of Tk windows in one process stall for two minutes in
#: `GuiTestCase.setUp` — the harness waiting on work that was never about the code under test.
#: (TEST_MODE comes from `const.py` — see its docstring for what a widget test skips.)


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


class MdprintGui(LayoutMixin, SwatchMixin, PresetsMixin, tk.Tk):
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
        self.job: Job = presets.default_job()      # DIN A4, two columns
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
        self.forms: dict = {}                     # filled by `_build_left`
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
        self._live_shown = bool(theme.load_settings().get("live_pane", False))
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










    # ------------------------------------------------------------------ styles
    def _schedule_style_filter(self) -> None:
        """Debounce the style-list rebuild (it rebuilds the whole tree, per keystroke)."""
        if self._filter_timer is not None:
            try:
                self.after_cancel(self._filter_timer)
            except tk.TclError:
                pass                      # the debounce already fired
        self._filter_timer = self.after(
            FILTER_DEBOUNCE_MS, lambda: self._load_styles(self.var_style_filter.get()))

    def _load_styles(self, needle: str = "") -> None:
        try:
            self.style_list = load_styles(self.job.css.style_dir or None)
        except Exception as exc:
            self.log.write(f"Styles could not be loaded: {exc}", "err")
            self.style_list = []
        self.tree_styles.delete(*self.tree_styles.get_children())
        needle = (needle or "").strip().lower()
        self._style_ids: list[str] = []
        families: dict[str, str] = {}
        for style in self.style_list:
            hay = f"{style.id} {style.name} {style.family} {' '.join(style.tags)}".lower()
            if needle and needle not in hay:
                continue
            parent = families.get(style.family)
            if parent is None:
                parent = self.tree_styles.insert("", "end", text=style.family or "—",
                                                 open=True)
                families[style.family] = parent
            self.tree_styles.insert(parent, "end", iid=style.id, text=style.name)
            self._style_ids.append(style.id)
        self._select_current_style()

    def _select_current_style(self) -> None:
        target = self.job.css.style_id
        for parent in self.tree_styles.get_children(""):
            if target in self.tree_styles.get_children(parent):
                self.tree_styles.selection_set(target)
                self.tree_styles.see(target)
                self._show_style(target)
                return

    def _show_style(self, style_id: str) -> None:
        try:
            style = get_style(style_id, self.job.css.style_dir or None)
        except Exception:
            return
        self.label_style.configure(
            text=f"{style.name} ({style.family})\n{style.description}\n"
                 f"{style.id} · base {style.base_pt():.2f} pt · reference {style.ref} · "
                 f"Use: {style.usage}")

    def on_style_select(self) -> None:
        selection = self.tree_styles.selection()
        if not selection:
            return
        self.apply_style(selection[0], from_tree=True)



    # ------------------------------------------------------------------ inputs
    def browse_input(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Choose Markdown",
            filetypes=[("Markdown", "*.md *.markdown *.mdown *.mkd"), ("All", "*.*")])
        for path in paths:
            self.add_input(path)

    def scan_folder(self) -> None:
        folder = filedialog.askdirectory(title="Scan folder")
        if not folder:
            return
        found = sorted(Path(folder).glob("*.md")) + sorted(Path(folder).glob("*.markdown"))
        for path in found:
            self.add_input(str(path))
        self.log.write(f"found {len(found)} Markdown files in {folder}")

    def add_input(self, path: str) -> None:
        p = Path(str(path).strip().strip('"'))
        if not p.is_file():
            self.log.write(f"File not found: {p}", "err")
            return
        if str(p) not in self.job.inputs:
            self.job.inputs.append(str(p))
            self._note_recent(str(p))
            self.list_inputs.insert("end", p.name)
            self.log.write(f"added: {p.name}")
            self._schedule_plan(immediate=True)



    def remove_inputs(self) -> None:
        for index in sorted(self.list_inputs.curselection(), reverse=True):
            del self.job.inputs[index]
            self.list_inputs.delete(index)

    # ------------------------------------------------------------------ modes
    def on_mode_change(self) -> None:
        self._collect()
        self.job.mode = self.var_mode.get()
        self.apply_mode_defaults()

    def apply_mode_defaults(self) -> None:
        """Switching the mode loads the matching preset completely."""
        preset_name = {
            "pages": "a4-1sheet", "booklet": "a7-booklet-a4", "nup": "nup-4-handout",
            "zine": "zine-a4", "pocketfold": "pocketfold-a4",
        }.get(self.job.mode)
        if not preset_name:
            return
        chosen = presets.get_preset(preset_name)
        locked = self._locked_text()
        self.job = self._bind_job(presets.apply_to_job(self.job, chosen))
        self.job.mode = self.var_mode.get()
        self.job.sheet.pages_per_sheet = pipeline.default_pages_per_sheet(self.job)
        self.forms_refresh()
        kept = self._apply_locks(locked)
        self._last_preset = preset_name
        self._refresh_presets(select=preset_name)
        self._maybe_refresh_swatch(self.current_style_id())
        if kept:
            self.log.write(f"kept pinned: {', '.join(kept)}", "warn")
        self._schedule_plan(immediate=True)

    # ------------------------------------------------------------------ form
    def _collect(self) -> Job:
        for form in self.forms.values():
            form.read()
        self.job.mode = self.var_mode.get()
        self.job.style_id = self.job.css.style_id
        return self.job

    def forms_refresh(self) -> None:
        for form in self.forms.values():
            form.refresh()
        self._sync_pdf_guides()

    def _sync_pdf_guides(self) -> None:
        """Keep the preview dropdown in step with the job field (presets, jobs)."""
        self.preview.set_pdf_guides(self.job.sheet.guides_overlay)

    def _pdf_guides_changed(self, level: str) -> None:
        """Write the dropdown back into the job (one source of truth)."""
        self.job.sheet.guides_overlay = level
        var = self.forms["Sheet"].vars.get("sheet.guides_overlay")
        if var is not None:
            var.set(level)
        if level == "off":
            self.log.write("Guides are not printed into the PDF.")
        else:
            self.log.write(f"Type-area guides go into the PDF ({level}) – for checking, "
                           f"not for the final print", "warn")

    def _bind_job(self, job: Job) -> Job:
        """Make `job` the one object every form reads and writes."""
        self.job = job
        for form in self.forms.values():
            form.job = job
        return job

    # ------------------------------------------------------------------ locks
    def _on_lock_changed(self, key: str, locked: bool) -> None:
        """A field was pinned/released: sync every tab, persist, report."""
        merged: set[str] = set()
        for form in self.forms.values():
            merged |= form.locks
        self.locks = merged
        for form in self.forms.values():
            form.set_locks(self.locks)
        presets.save_locks(self.locks)
        self._refresh_lock_label()
        self.log.write(("[pin] " if locked else "[released] ") + key +
                       (" — presets keep this value" if locked else ""))

    def _refresh_lock_label(self) -> None:
        count = len(self.locks)
        if not count:
            self.var_locks.set("no values pinned")
            return
        names = ", ".join(sorted(self.locks)[:3])
        more = "" if count <= 3 else f" +{count - 3}"
        self.var_locks.set(f"{count} pinned: {names}{more}")

    def set_lock(self, key: str, locked: bool = True) -> None:
        """Pin or release a single field (also used by tests and the menu)."""
        for form in self.forms.values():
            if key in form.lock_vars:
                form.lock_vars[key].set(locked)
                form.locks.add(key) if locked else form.locks.discard(key)
                form._paint_lock(key)
        self._on_lock_changed(key, locked)

    def unlock_all(self) -> None:
        """Release every lock, so presets overwrite all values again."""
        self.locks = set()
        for form in self.forms.values():
            form.set_locks(self.locks)
        presets.save_locks(self.locks)
        self._refresh_lock_label()
        self.log.write("All locks released — presets overwrite every value again.",
                       "warn")

    def _locked_text(self) -> dict[str, str]:
        """Raw text of all pinned fields, taken from the widgets as shown."""
        text: dict[str, str] = {}
        for form in self.forms.values():
            text.update(form.lock_text())
        return text

    def _apply_locks(self, text: dict[str, str]) -> list[str]:
        """Put pinned values back after a preset was applied. Returns the keys."""
        if not text:
            return []
        for form in self.forms.values():
            form.set_text(text)
        self._collect()
        return sorted(text)

    def _pages_fingerprint(self) -> tuple:
        """Everything the logical page count depends on (so it is counted once)."""
        job = self.job
        source = Path(job.inputs[0]) if job.inputs else None
        try:
            stat = source.stat() if source else None
            stamp = (stat.st_size, int(stat.st_mtime)) if stat is not None else None
        except OSError:
            stamp = None
        return (str(source) if source else "", stamp, job.css.style_id,
                job.css.style_dir, job.sheet.paper, job.sheet.orientation,
                job.content.columns, job.content.body_size_pt, job.content.leading,
                job.content.heading_decoration, job.content.auto_scale,
                repr(sorted(job.content.variables.items())))

    def _maybe_count_pages(self) -> None:
        """Schedule a page count once the settings have settled.

        The plan needs the real length (sheets, blanks, "leere Zellen"); guessing 8 is why
        the sheet map could disagree with a build.  A count is a full render, so it waits
        for the debounce to settle, runs in a worker, and only for a changed fingerprint.
        """
        if TEST_MODE or self._closing or not self.job.inputs:
            return
        if self._count_timer is not None:
            try:
                self.after_cancel(self._count_timer)
            except tk.TclError:
                pass                      # the debounce already fired
        self._count_timer = self.after(COUNT_DELAY_MS, self._count_pages_now)

    def _count_pages_now(self) -> None:
        self._count_timer = None
        if (self._closing or self._counting or self._busy or not self.job.inputs):
            return
        current = self.session.preview_pages
        if self._counted_value is not None and current != self._counted_value:
            self.session.pages_source = "typed by hand"        # the user typed a page count by hand
            return
        fingerprint = self._pages_fingerprint()
        if fingerprint == self.session.pages_fingerprint:
            return
        self.session.pages_fingerprint = fingerprint
        job = presets.capture(self.job)
        source, style_dir = self.job.inputs[0], self.job.css.style_dir
        self._counting = True
        threading.Thread(target=self._count_pages_worker,
                         args=(job, source, style_dir, fingerprint), daemon=True).start()

    def _count_pages_worker(self, job: Job, source: str, style_dir: str,
                            fingerprint: tuple) -> None:
        try:
            style = get_style(job.css.style_id or None, style_dir or None)
            page_count = pipeline.count_logical_pages(job, source, style=style,
                                                      max_chars=COUNT_MAX_KB * 1000)
        except Exception as exc:
            self._queue.put(("pages_error", str(exc)))
            return
        self._queue.put(("pages_counted", (*page_count, fingerprint)))

    def _pages_counted(self, pages: int, how: str, fingerprint: tuple) -> None:
        self._counting = False
        if how == "zu_gross":
            self.session.pages_source = f"estimated – over {COUNT_MAX_KB} kB"
            self.log.write(f"Page count: file over {COUNT_MAX_KB} kB – the plan stays "
                           f"estimated (“Build” knows the real number).", "dim")
            return
        if not pages or fingerprint != self._pages_fingerprint():
            return                               # settings moved on; a new count follows
        self.session.preview_pages = pages
        self._counted_value = pages
        self.session.pages_source = ("counted" if how == "gezaehlt"
                              else "counted from cache")
        # the field `sheet.pages_per_sheet_preview` writes the session's page count back, so
        # _collect(), so the widget has to show the counted value too — otherwise the next
        # plan would overwrite the count with the widget's old default
        self.forms_refresh()
        self.log.write(f"Page count: {pages} logical pages "
                       f"({HOW_TEXT.get(how, how)}).", "dim")
        self.refresh_plan()

    # ------------------------------------------------------------------ cache
    def _cache_prune_quiet(self) -> None:
        """Startup housekeeping: shrink the cache to the budget, silently."""
        try:
            report = cachelib.prune(self.scratch)
            if report.get("deleted"):
                self._queue.put(("cache_pruned", cachelib.describe(report)))
        except Exception as exc:
            self.log_exception("Cache prune", exc)

    def action_cache_prune(self) -> None:
        """Show the cache size and delete the oldest entries to fit the budget."""
        info = cachelib.stats(self.scratch)
        lines = [f"{info['mb']:.1f} MB in {info['files']} files", ""]
        for kind, bucket in sorted(info["kinds"].items()):
            lines.append(f"{kind}: {bucket['mb']:.1f} MB ({bucket['files']} files)")
        lines += ["", f"Delete the oldest entries until under "
                      f"{cachelib.DEFAULT_BUDGET_MB:.0f} MB?"]
        if not messagebox.askyesno("mdprint – prune cache", "\n".join(lines)):
            return
        report = cachelib.prune(self.scratch)
        self.log.write(cachelib.describe(report), "ok" if report["deleted"] else "dim")
        self._show_cached_swatch()

    def action_cache_clear(self) -> None:
        """Delete everything in the cache (samples, previews, rasters)."""
        info = cachelib.stats(self.scratch)
        if not messagebox.askyesno(
                "mdprint – Clear cache",
                f"Really delete all {info['mb']:.1f} MB ({info['files']} files)?\n\n"
                f"{self.scratch}\n\n"
                "Style samples and previews are re-rendered on demand."):
            return
        report = cachelib.clear(self.scratch)
        self.log.write(cachelib.describe(report), "ok")
        self.swatch.set_status("Cache cleared — “New” redraws the style sample.")
        self._show_cached_swatch()

    # ------------------------------------------------------------------ swatches
    def current_style_id(self) -> str:
        return self.job.css.style_id or (self.style.id if self.style else "")











    def open_font_picker(self, key: str | None = None) -> None:
        """Open the font browser (one per window); `key` says which field asked."""
        role = "code" if key == "content.mono_font" else "body"
        picker = getattr(self, "_font_picker", None)
        try:
            if picker is not None and picker.winfo_exists():
                picker.var_role.set(role)
                picker.lift()
                picker.entry.focus_set()
                return
        except tk.TclError:
            pass                          # the picker window is gone; a fresh one is opened below
        self._font_picker = FontPicker(self, on_apply=self.apply_font, role=role,
                                       font_dir=self.job.css.font_dir or "")

    def apply_font(self, role: str, stack: str) -> None:
        """Write a picked font stack into the body or monospace field (and replan)."""
        key = "content.mono_font" if role == "code" else "content.body_font"
        # ask the field table which block owns it — the section layout gets re-cut
        field = F.FIELDS_BY_KEY.get(key)
        form = self.forms.get(field.tab if field is not None else "Body text")
        if form is None or key not in form.vars:
            self.log.write(f"Font ({role}): {stack} — no {key} field in the sidebar", "warn")
            return
        form.vars[key].set(stack)              # the field's trace schedules the plan
        self.log.write(f"Font ({'code' if role == 'code' else 'body text'}): {stack}", "dim")

    def open_style_picker(self) -> None:
        """Open the swatch gallery so styles can be compared side by side."""
        picker = getattr(self, "_picker", None)
        try:
            if picker is not None and picker.winfo_exists():
                picker.lift()
                return
        except tk.TclError:
            pass                          # the gallery is gone; a fresh one is opened below
        self._picker = StylePicker(self, self.style_list,
                                   cached=lambda sid: self.swatch_path_for(sid, tier="catalogue"),
                                   request=lambda sid, listener=None: self.request_swatch(
                                       sid, listener, tier="catalogue"),
                                   current=self.current_style_id(),
                                   on_apply=self.apply_style)
        if self.var_swatch_prewarm.get():
            self._picker.render_missing()
        self.log.write("Style picker open — samples are drawn on demand.")

    def apply_style(self, style_id: str, *, from_tree: bool = False) -> None:
        """Make `style_id` the job's style (shared by the tree and the gallery)."""
        if not style_id or style_id == self.job.css.style_id and from_tree:
            return
        self.job.css.style_id = style_id
        self.style = get_style(style_id, self.job.css.style_dir or None)
        self.forms["Style"].vars["css.style_id"].set(style_id)
        self._show_style(style_id)
        if not from_tree:
            self._select_current_style()
        self._maybe_refresh_swatch(style_id)
        self._schedule_plan(immediate=True)

    def _maybe_prewarm(self) -> None:
        """Queue swatch renders for every style — explicit click only.

        Ticking “prepare all” (or the menu item) renders the missing samples once
        through the single swatch worker.  Nothing calls this automatically any more:
        16 browser runs in the background is exactly what made the app feel slow.
        """
        if not self.var_swatch_prewarm.get() or not self.style_list:
            return
        try:
            job = presets.capture(self.job)
            keys = tuple(swatchlib.swatch_key(job, s.id) for s in self.style_list)
            missing = [s for s in self.style_list if self.swatch_path_for(s.id) is None]
        except Exception as exc:
            self.log.write(f"Style samples not started: {exc}", "warn")
            return
        if not missing or self._prewarm_key == repr(keys):
            return
        self._prewarm_key = repr(keys)
        self._prewarm_batch = len(missing)
        for style in missing:
            self.request_swatch(style.id)
        self.log.write(f"Style samples: {len(missing)} of {len(self.style_list)} styles "
                       f"are being rendered in the background …", "dim")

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

    def _schedule_plan(self, key: str = "", immediate: bool = False) -> None:
        """Debounce the expensive path so typing never waits for the preview.
        A non-empty key means an option edit — snapshot the pre-edit state first."""
        if TEST_MODE:
            return
        if key:
            self._capture_state()
        if self._closing:
            return
        if immediate:
            self._cancel_plan_timer()
            self.refresh_plan()
            return
        self._cancel_plan_timer()
        self._plan_timer = self.after(DEBOUNCE_MS, self.refresh_plan)

    def _cancel_plan_timer(self) -> None:
        if self._plan_timer is not None:
            try:
                self.after_cancel(self._plan_timer)
            except tk.TclError:
                pass                      # the debounce already fired
            self._plan_timer = None

    def refresh_plan(self) -> None:
        self._plan_timer = None
        started = time.perf_counter()
        try:
            self._collect()
            self.style = get_style(self.job.css.style_id or None,
                                   self.job.css.style_dir or None)
            if not self.job.css.style_id:
                self.job.css.style_id = self.style.id
            geom = geometry.resolve(self.job, self.style)
            pages = int(self.session.preview_pages or 8)
            if self._counted_value is not None and pages != self._counted_value:
                self.session.pages_source = "typed by hand"   # typed by hand, not counted
            plan = impose.build_plan(pages, geom, self.job)
            self.preview.set_geometry(geom, gap_mm=self.job.sheet.gap_mm or 0.0,
                                      rotations=impose.slot_rotations(plan, self.job),
                                      plan=plan)
            self.plan = plan
            self._sync_pdf_guides()
            self.text_info.configure(state="normal")
            self.text_info.delete("1.0", "end")
            self.text_info.insert("1.0", "\n".join(geometry_lines(geom, self.style))
                                  + f"\n\n{len(self.job.inputs)} input(s) · "
                                    f"Plan with {pages} pages ({self.session.pages_source})")
            self.map.set_plan(plan)
            self._refresh_plan_summary(plan, geom, pages)
            self.var_status.set(f"Plan in {(time.perf_counter() - started) * 1000:.1f} ms")
            for note in plan.notes:
                self.log.write(note, "warn")
            self._refresh_vars()
            self._maybe_auto_preview(geom)
            self._maybe_sample_refresh(geom)
            self._maybe_count_pages()
        except Exception as exc:
            self.var_status.set("Plan failed")
            self.log.write(f"Plan error: {exc}", "err")

    def _refresh_plan_summary(self, plan, geom, pages: int) -> None:
        """One line under the sheet map: sheets · pages · blanks · warnings, no render.

        The numbers and the warnings come from `planinfo` — the same shape `serve`'s
        `/plan.json` and `plan --json` return — so the whole window agrees with the other
        front ends on what a setting does to the sheet.

        The line is a *diff* against the last settled plan (`self._plan_baseline`): an edit
        that moves the sheet shows only the figures that moved (`since last build: sheets
        4 → 2`), and an edit that changes nothing shows the plain summary.  It is geometry
        only — computing it never renders, which is the whole point of showing it live.
        """
        try:
            info = planinfo.plan_dict(self.job, self.style, geom, pages,
                                      pages_source=self.session.pages_source or "estimated",
                                      plan=plan)
            if self._plan_baseline is None:
                # nothing built or settled yet: the plan the window opened with is the
                # reference, so the *first* change already reads as a change (not a wall of
                # arrows on a fresh window that has shown nothing else)
                self._plan_baseline = info
            self._plan_info = info
            self.var_plan_summary.set(
                planinfo.summary_with_diff(info, self._plan_baseline))
            self._set_plan_warnings(info["warnings"])
        except Exception as exc:            # a summary must never break the plan it describes
            self.var_plan_summary.set("")
            self._set_plan_warnings([f"plan summary failed: {exc}"])

    def accept_plan(self) -> None:
        """Settle the baseline to the plan now in force — a build just made it real.

        Called when a build finishes (see `_build_done`).  The figures that were just printed
        become the reference, so the next setting change reads as a change *since that build*
        and the diff clears the moment it settles.  No render: it adopts the plan dict the
        last refresh already built.
        """
        info = self._plan_info
        if not info:
            return
        self._plan_baseline = info
        self.var_plan_summary.set(planinfo.summary_line(info))

    def _set_plan_warnings(self, warnings: list[str]) -> None:
        """Rebuild the short warning list under the summary (capped; click for the rest)."""
        self._plan_warnings = list(warnings)
        for child in self.frm_plan_warnings.winfo_children():
            child.destroy()
        if not self._plan_warnings:
            return
        shown = self._plan_warnings[:4]
        for warning in shown:
            ttk.Label(self.frm_plan_warnings, text="⚠ " + warning,
                      style="PlanWarn.TLabel", wraplength=250, anchor="w",
                      justify="left").pack(fill="x")
        extra = len(self._plan_warnings) - len(shown)
        if extra > 0:
            ttk.Label(self.frm_plan_warnings, text=f"… {extra} more warning(s)",
                      style="Hint.TLabel", anchor="w").pack(fill="x")

    def _show_plan_warnings(self) -> None:
        """Clicking the summary shows every warning in full (the list below is capped)."""
        if not self._plan_warnings:
            return
        messagebox.showinfo("Plan warnings", "\n\n".join(self._plan_warnings), parent=self)

    def _refresh_vars(self, force: bool = False) -> None:
        """Fill the variable table: every value plus where it comes from.

        The table sits in the format sidebar and is always visible, so it is refreshed
        from the plan (debounced) rather than a tab switch.  A cheap fingerprint keeps
        the CSS rebuild out of the way when nothing changed.
        """
        try:
            fingerprint = self._pages_fingerprint()
        except Exception:
            fingerprint = None
        if not force and fingerprint is not None and fingerprint == self._vars_fingerprint:
            return
        self._vars_fingerprint = fingerprint
        try:
            geom_now = geometry.resolve(self.job, self.style)
            rows = cssbuild.css_variables(self.job, self.style, geom_now)
        except Exception:
            geom_now = None
            rows = []
        if geom_now is not None:
            # tell the forms what each slider is *in force* to be: the box stays empty
            # ("the style decides"), the slider and the hint show the real value
            try:
                effective = F.effective_values(self.job, self.style, geom_now)
            except Exception:
                effective = {}
            for form in getattr(self, "forms", {}).values():
                form.set_effective(effective)
        order = {"setting": 0, "style": 1, "default": 2}
        if getattr(self, "var_varsort", None) and self.var_varsort.get() == "Source":
            rows = sorted(rows, key=lambda r: (order.get(r[2], 3), r[0]))
        else:
            rows = sorted(rows, key=lambda r: r[0])
        self.tree_vars.delete(*self.tree_vars.get_children())
        counts = {"setting": 0, "style": 0, "default": 0}
        # font rows whose first choice is not installed are flagged, so a style that
        # would silently fall back (Inter here → Segoe UI) shows the real face
        from .. import fonts as fontlib
        for name, value, source in rows:
            counts[source] = counts.get(source, 0) + 1
            tags = source
            missing = (name in ("--mdp-body-font", "--mdp-heading-font", "--mdp-mono-font")
                       and fontlib.missing_installed(
                           value,
                           label=name.removeprefix("--mdp-").removesuffix("-font")
                           .replace("-", " ")))
            if missing:
                tags = (source, "font-missing")
            self.tree_vars.insert("", "end", text=name, values=(value, source),
                                  tags=(tags,))
        if rows:
            self.label_vars.configure(text=(
                f"{len(rows)} variables — {counts.get('style', 0)} set by the style, "
                f"{counts.get('setting', 0)} from your settings, "
                f"{counts.get('default', 0)} on the base default "
                "(neither the style nor a setting fills them, shown in grey)."))
        else:
            self.label_vars.configure(text="")

    def _notebook(self):
        for child in self.winfo_children():
            found = self._find_notebook(child)
            if found is not None:
                return found
        return None

    def _find_notebook(self, widget):
        if isinstance(widget, ttk.Notebook):
            return widget
        for child in widget.winfo_children():
            found = self._find_notebook(child)
            if found is not None:
                return found
        return None

    # ------------------------------------------------------------------ auto preview
    def _auto_toggled(self) -> None:
        if self.var_auto.get():
            self.log.write("Auto-preview on: after every change the first "
                           "page is re-set and drawn into the preview pane.")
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
        """Everything that changes the typeset page: the whole recipe + geometry.

        Built from the serialised job (minus the session fields) so *every* option
        counts — a hand-picked field list silently misses options and made the
        auto-preview fire when nothing relevant had changed.
        """
        import json
        return (json.dumps(presets.as_blob(job), sort_keys=True, default=str),
                round(geom.scale, 5), geom.content_columns,
                round(geom.column_gap_mm, 4),
                round(geom.page_w_mm, 3), round(geom.page_h_mm, 3))

    def _maybe_auto_preview(self, geom=None) -> None:
        """Queue a first-page render if auto-update is on and something changed."""
        if not self.var_auto.get() or self._busy or not self.job.inputs:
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
        self._auto_running = True
        self.var_status.set("Auto-preview…")
        job = presets.capture(self.job)              # snapshot for the worker thread
        source = self.job.inputs[0]
        style_dir = self.job.css.style_dir
        live = self._live_active()                   # read the tick on the main thread
        spread = live and bool(self.var_spread.get())  # … and the spread tick with it
        threading.Thread(target=self._auto_preview_worker,
                         args=(job, source, style_dir, live, spread), daemon=True).start()

    def _auto_preview_worker(self, job: Job, source: str, style_dir: str,
                             live: bool = False, spread: bool = False) -> None:
        if TEST_MODE:
            # A widget test must not wait on a browser render: it is what made a suite of Tk
            # windows in one process hang past 240 s.  The pane's own tests assert widget
            # state (mapped, above the plan, 1:1 zoom), which needs no rendered page.
            self._queue.put(("auto_skip", "test mode"))
            return
        started = time.perf_counter()
        try:
            style = get_style(job.css.style_id or None, style_dir or None)
            # the auto preview shows the FULL PRINT SHEET (imposed), not a bare
            # logical page — what you see is what goes on paper
            pdf = pipeline.render_first_sheet(job, source, style=style,
                                              char_limit=AUTO_PREVIEW_CHARS)
            self._queue.put(("auto", (str(pdf), time.perf_counter() - started)))
        except Exception as exc:
            self._queue.put(("auto_error", str(exc)))
            return
        if not live:
            return
        # the live pane wants the *logical* page at 1:1 — a second render, which is why
        # it is gated on the pane being visible
        try:
            # a spread needs the facing page too: one more page than it shows, and therefore
            # enough source to *reach* page 3 — a 3000-character sample often cannot, and the
            # spread would quietly fall back to a single page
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
            self._queue.put(("auto_sample", (shown, time.perf_counter() - started, note)))
        except Exception as exc:
            self._queue.put(("auto_sample_error", str(exc)))

    def _auto_preview_done(self, pdf: str, seconds: float) -> None:
        self._auto_running = False
        try:
            self.preview.var_source.set("print")
            self.preview.load_pdf(pdf)
            self.preview.label_info.configure(
                text=f"Auto-preview · {self.preview.page_count} sheet(s) · "
                     f"{seconds * 1000:.0f} ms · full sheet")
            self.var_status.set(f"Auto-preview in {seconds * 1000:.0f} ms")
        except Exception as exc:
            self.log.write(f"Auto-preview failed: {exc}", "err")
        try:
            self._auto_fingerprint = self._fingerprint(
                self.job, geometry.resolve(self.job, self.style))
        except Exception:
            self._auto_fingerprint = None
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
        pane, box = getattr(self, "live_pane", None), getattr(self, "mapbox", None)
        if pane is not None and box is not None:
            try:
                if pane.winfo_manager():
                    pane.pack_forget()
                if shown:
                    pane.pack(fill="both", expand=False, before=box)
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
        job = presets.capture(self.job)          # snapshot for the worker thread
        source, style_dir = self.job.inputs[0], self.job.css.style_dir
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

    # ------------------------------------------------------------------ preview

    @staticmethod
    def _reader_sibling(print_pdf: Path | None) -> Path | None:
        if print_pdf is None:
            return None
        candidate = print_pdf.with_name(print_pdf.stem + "_Leseseiten.pdf")
        return candidate if candidate.is_file() else None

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
            "Default: DIN A4, two columns. Modes: pages · booklet · nup · zine · "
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
