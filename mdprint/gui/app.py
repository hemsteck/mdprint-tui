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
from tkinter import filedialog, messagebox, simpledialog, ttk

from .. import cache as cachelib
from .. import check, cssbuild, geometry, impose, overlay, pipeline, presets, printout, render
from .. import spread as spreadlib
from .. import swatch as swatchlib
from ..planview import geometry_lines
from ..session import Session
from ..spec import MODES, Job
from ..styles import get_style, load_styles
from ..tui import fields as F
from . import theme
from .fontpicker import FontPicker

_PREWARMED: dict = {}

from .widgets import (
    LEVEL_TEXT,
    LEVEL_TOKEN,
    FormGrid,
    LogPane,
    PdfPreview,
    PresetStrip,
    ScrollFrame,
    SheetMap,
    StylePicker,
    StyleSwatch,
    Tooltip,
    TypeSampleWindow,
)

DEBOUNCE_MS = 150
POLL_MS = 80
#: auto-preview: the browser re-renders the full first sheet this long after the last edit.
#: 500 ms is the point where the pane still feels live while a typist is between keystrokes.
DEFAULT_AUTO_DELAY_MS = 500
COUNT_DELAY_MS = 900            # wait for the settings to settle before counting pages
COUNT_MAX_KB = 80               # GUI auto-count limit: above this keep the estimate
SAMPLE_CHARS = 3000             # the 1:1 "type sample" preview typesets only this much
#: how much of the document the auto-preview typesets.  More characters = a fuller first
#: sheet; a 4 200-character slice often left it half empty, so the preview lied about how
#: full the real page is.  The cost is in the browser's layout, not in us.
AUTO_PREVIEW_CHARS = 9000
#: the spread tick needs enough source to *reach* page 3.  Measured on this machine: the live
#: sample (3000 chars) is always one page, 15 000 characters make two, 24 000 make three — so
#: the spread asks for 24 000.  The preview truncates at the last blank line before the limit.
SPREAD_CHARS = 24000
FILTER_DEBOUNCE_MS = 220        # the style list rebuilds the whole tree — debounce it
#: the code `pipeline.count_logical_pages` returns, in words (the codes stay stable:
#: jobs, tests and the CLI compare them)
HOW_TEXT = {"gezaehlt": "counted", "cache": "from the cache",
            "zu_gross": "estimated (file too large)"}
#: the width each sidebar *asks* for: a floor for a narrow window, not a size.  The panes
#: take their share by weight (centre 5 : look 4 : output 3), so the old fixed 320/290 px
#: requests only made the initial split fight the weights.
PANE_MIN_W = 240


#: Set by `tests/__init__.py`.  A GUI test wants a window and nothing else: no warm-browser
#: probe, no debounced plan, no page count, no style prewarm, no 1:1 type sample.  Those are
#: exactly the things that made a suite of Tk windows in one process stall for two minutes in
#: `GuiTestCase.setUp` — the harness waiting on work that was never about the code under test.
TEST_MODE = bool(os.environ.get("MDPRINT_TEST_MODE"))
if TEST_MODE:                     # a widget test must never start a browser
    os.environ.setdefault("MDPRINT_WARM_BROWSER", "0")


class MdprintGui(tk.Tk):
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
        except Exception:
            pass
        saved_settings = theme.load_settings()
        saved_geom = saved_settings.get("geometry")
        if saved_geom and saved_settings.get("win_state") != "zoomed":
            try:                          # an un-zoomed window comes back the same size
                self.state("normal")
                self.geometry(saved_geom)
            except tk.TclError:
                pass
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

    def _restore_sidebar_state(self) -> None:
        """Bring back the style filter and the active print-set-up tab."""
        saved = theme.load_settings()
        try:
            self.var_filter.set(saved.get("style_filter", ""))
            self._load_styles(self.var_filter.get())
        except Exception as exc:
            self._startup_warnings.append(f"style filter not restored: {exc}")
        tab = saved.get("pane_tab")
        if tab is not None and getattr(self.notebook, "select", None) is not None:
            try:
                self.notebook.select(tab)
            except (tk.TclError, AttributeError):
                pass

    def destroy(self) -> None:
        """Cancel pending timers so Tk does not fire callbacks on a dead window."""
        self._closing = True
        try:                                   # save the window layout for next time
            window_state = {"geometry": self.geometry()}
            if self.state() != "normal":
                window_state["win_state"] = self.state()
            window_state["style_filter"] = self.var_filter.get()
            try:
                window_state["vars_sort"] = ("Source" if getattr(self, "var_varsort", None)
                                             and self.var_varsort.get() == "Source"
                                             else "Name")
            except tk.TclError:
                pass
            try:
                window_state["pane_tab"] = self.notebook.index(self.notebook.select())
            except (tk.TclError, AttributeError):
                pass
            theme.save_settings(window_state)
        except Exception:
            pass
        for timer in (self._plan_timer, self._pump_timer, self._auto_timer,
                      self._count_timer, self._filter_timer,
                      getattr(self, "_prewarm_timer", None)):
            if timer:
                try:
                    self.after_cancel(timer)
                except Exception:
                    pass
        self._plan_timer = self._pump_timer = self._auto_timer = None
        self._count_timer = None
        try:
            render.stop_warm()               # the shared renderer is per app process
        except Exception:
            pass
        try:
            super().destroy()
        except Exception:
            pass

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

    def _build_menu(self) -> None:
        menu = tk.Menu(self)
        file_menu = tk.Menu(menu, tearoff=False)
        file_menu.add_command(label="Add Markdown…", accelerator="Ctrl+A",
                              command=self.browse_input)
        menu_open_recent = tk.Menu(file_menu, tearoff=False)
        file_menu.add_cascade(label="Open recent", menu=menu_open_recent)
        self._recent_menu = menu_open_recent
        file_menu.add_command(label="Load job…", accelerator="Ctrl+L",
                              command=self.action_load_job)
        file_menu.add_command(label="Save job…", accelerator="Ctrl+S",
                              command=self.action_save_job)
        file_menu.add_separator()
        file_menu.add_command(label="Write CSS file", command=self.action_show_css)
        file_menu.add_separator()
        file_menu.add_command(label="Prune cache…", command=self.action_cache_prune)
        file_menu.add_command(label="Clear cache…", command=self.action_cache_clear)
        file_menu.add_separator()
        file_menu.add_command(label="Print…", accelerator="Ctrl+Shift+P",
                              command=self.action_print)
        file_menu.add_command(label="Warm renderer now", command=self.action_warm_now)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.destroy)
        menu.add_cascade(label="File", menu=file_menu)

        build_menu = tk.Menu(menu, tearoff=False)
        build_menu.add_command(label="Show plan", accelerator="Ctrl+P",
                               command=self.refresh_plan)
        build_menu.add_command(label="Build", accelerator="Ctrl+B",
                               command=self.action_build)
        build_menu.add_command(label="Refresh preview", accelerator="Ctrl+R",
                               command=self.action_render_preview)
        build_menu.add_command(label="Type sample 1:1 (live window)",
                               accelerator="Ctrl+Shift+T",
                               command=self.action_show_sample)
        build_menu.add_command(label="Open PDF", accelerator="Ctrl+O",
                               command=self.action_open_pdf)
        build_menu.add_separator()
        build_menu.add_command(label="Make control sheet…", accelerator="Ctrl+K",
                               command=self.action_check)
        menu.add_cascade(label="Build", menu=build_menu)

        preset_menu = tk.Menu(menu, tearoff=False)
        preset_menu.add_command(label="Apply selection", command=self.preset_apply)
        preset_menu.add_command(label="Update preset",
                                accelerator="Ctrl+Shift+S", command=self.preset_update)
        preset_menu.add_command(label="Save as…", command=self.preset_save_as)
        preset_menu.add_separator()
        preset_menu.add_command(label="Rename…", command=self.preset_rename)
        preset_menu.add_command(label="Delete", command=self.preset_delete)
        preset_menu.add_separator()
        preset_menu.add_command(label="Import…", command=self.preset_import)
        preset_menu.add_command(label="Export…", command=self.preset_export)
        preset_menu.add_command(label="Open folder", command=self.preset_open_folder)
        preset_menu.add_separator()
        preset_menu.add_command(label="Release all locks", command=self.unlock_all)
        preset_menu.add_command(label="Prepare all style samples",
                                command=self._maybe_prewarm)
        menu.add_cascade(label="Presets", menu=preset_menu)

        style_menu = tk.Menu(menu, tearoff=False)
        style_menu.add_command(label="Pick style (gallery)…", accelerator="Ctrl+G",
                               command=self.open_style_picker)
        style_menu.add_command(label="Fonts… (search, installed, favourites)",
                               accelerator="Ctrl+T", command=self.open_font_picker)
        style_menu.add_command(label="Redraw style sample",
                               command=lambda: self._refresh_swatch(
                                   self.current_style_id(), force=True))
        style_menu.add_command(label="Prepare all style samples",
                               command=self._maybe_prewarm)
        menu.add_cascade(label="Styles", menu=style_menu)

        view_menu = tk.Menu(menu, tearoff=False)
        self.var_live_menu = tk.BooleanVar(value=bool(self._live_shown))
        view_menu.add_checkbutton(label="Live type pane (left)", variable=self.var_live_menu,
                                  command=lambda: self.set_live_pane(self.var_live_menu.get()))
        view_menu.add_separator()
        for theme_id, label in theme.THEMES.items():
            view_menu.add_radiobutton(label=label, value=theme_id, variable=self.var_theme,
                                      command=lambda t=theme_id: self.set_theme(t))
        menu.add_cascade(label="Theme", menu=view_menu)

        help_menu = tk.Menu(menu, tearoff=False)
        help_menu.add_command(label="Style overview", command=self.action_style_table)
        help_menu.add_command(label="Copy diagnostics", command=self.action_copy_diagnostics)
        help_menu.add_command(label="About mdprint", command=self._about)
        menu.add_cascade(label="Help", menu=help_menu)
        self.configure(menu=menu)

        self.bind_all("<Control-b>", lambda _e: self.action_build())
        self.bind_all("<Control-p>", lambda _e: self.refresh_plan())
        self.bind_all("<Control-o>", lambda _e: self.action_open_pdf())
        self.bind_all("<Control-s>", lambda _e: self.action_save_job())
        self.bind_all("<Control-l>", lambda _e: self.action_load_job())
        self.bind_all("<Control-r>", lambda _e: self.action_render_preview())
        self.bind_all("<Control-a>", lambda _e: self.browse_input())
        self.bind_all("<Control-Shift-S>", lambda _e: self.preset_update())
        self.bind_all("<Control-g>", lambda _e: self.open_style_picker())
        self.bind_all("<Control-t>", lambda _e: self.open_font_picker())
        self.bind_all("<Control-z>", lambda _e: self.undo_settings())
        self.bind_all("<Control-y>", lambda _e: self.redo_settings())
        self.bind_all("<Control-Shift-Z>", lambda _e: self.redo_settings())
        self.bind_all("<Control-k>", lambda _e: self.action_check())
        self.bind_all("<Control-Shift-P>", lambda _e: self.action_print())
        self.bind_all("<Control-Shift-p>", lambda _e: self.action_print())
        self.bind_all("<Control-Shift-T>", lambda _e: self.action_show_sample())
        self.bind_all("<Control-Shift-t>", lambda _e: self.action_show_sample())
        self.bind_all("<F5>", lambda _e: self.action_render_preview())
        # a minimised window skipped its auto-preview; catch up when it comes back
        self.bind("<Map>", lambda _e: self._maybe_auto_preview())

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
        except Exception:
            pass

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
    def _build_layout(self) -> None:
        # no outer padding, and every border a draggable sash: left column | right side
        outer = ttk.PanedWindow(self, orient="horizontal")
        outer.pack(fill="both", expand=True)
        left = ttk.Frame(outer, width=340)
        left.pack_propagate(False)                 # keeps the initial width, still draggable
        right = ttk.Frame(outer)
        outer.add(left, weight=1)
        outer.add(right, weight=4)
        self.outer_split = outer

        self._build_left(left)
        self._build_right(right)

        self.log.write("mdprint ready — default: DIN A4, two columns.", "dim")
        # A window probes the renderer on construction.  In test mode that probe is what makes
        # a suite of Tk windows hang (a cold browser start per window, for a fact no widget
        # test asserts), so the log says so instead of waiting for it.
        info = {} if TEST_MODE else pipeline.doctor(with_cache=False)
        if TEST_MODE:
            self.log.write("Renderer: not probed (test mode)", "dim")
        else:
            self.log.write(f"Renderer: {info.get('browser') or 'Edge/Chrome missing!'}")
        self.log.write(f"Styles: {info.get('styles')} · Python {info.get('python')}")
        self.log.write(f"Presets: {presets.store_path()}", "dim")

    def _build_left(self, left: ttk.Frame) -> None:
        # three draggable panes: inputs+mode · presets · styles with swatch
        panes = ttk.PanedWindow(left, orient="vertical")
        panes.pack(fill="both", expand=True)

        top_pane = ttk.Frame(panes)
        top_pane.pack_propagate(False)
        top_pane.configure(height=210)
        preset_pane = ttk.Frame(panes)
        preset_pane.pack_propagate(False)
        preset_pane.configure(height=380)
        style_pane = ttk.Frame(panes)
        style_pane.pack_propagate(False)
        style_pane.configure(height=560)
        panes.add(top_pane, weight=1)
        panes.add(preset_pane, weight=2)
        panes.add(style_pane, weight=3)

        # ---------------------------------------------------------- inputs
        box = ttk.LabelFrame(top_pane, text="Input files", padding=4)
        box.pack(fill="x")
        self.list_inputs = tk.Listbox(box, height=4, selectmode="extended",
                                      exportselection=False)
        self.list_inputs.pack(fill="x", padx=4, pady=2)
        row = ttk.Frame(box)
        row.pack(fill="x")
        ttk.Button(row, text="File…", command=self.browse_input).pack(side="left")
        ttk.Button(row, text="Folder…", command=self.scan_folder).pack(side="left", padx=2)
        ttk.Button(row, text="Remove", command=self.remove_inputs).pack(side="left")

        # ---------------------------------------------------------- mode
        box = ttk.LabelFrame(top_pane, text="Output mode", padding=4)
        box.pack(fill="x", pady=(6, 0))
        self.var_mode = tk.StringVar(value=self.job.mode)
        combo = ttk.Combobox(box, textvariable=self.var_mode, state="readonly",
                             values=list(MODES))
        combo.pack(fill="x")
        combo.bind("<<ComboboxSelected>>", lambda _e: self.on_mode_change())

        # ---------------------------------------------------------- presets
        # Two lists, because a preset is either a *print set-up* (paper, imposition,
        # marks, files) or a *look* (columns, type, CSS) — picking one does not touch
        # the other, so any set-up can be combined with any look.
        self.preset_lists: dict[str, tk.Listbox] = {}
        self.preset_names_by_kind: dict[str, list[str]] = {}
        for kind, title in (("output", "Presets · print set-up"),
                            ("format", "Presets · look")):
            sub = ttk.LabelFrame(preset_pane, text=title, padding=4)
            sub.pack(fill="both", expand=True, pady=(6, 0))
            listing = tk.Listbox(sub, height=6, selectmode="browse", exportselection=False)
            listing.pack(fill="both", expand=True, padx=4)
            listing.bind("<<ListboxSelect>>", lambda _e, k=kind: self._on_preset_select(k))
            listing.bind("<Double-Button-1>", lambda _e: self.preset_apply())
            self.preset_lists[kind] = listing
        self.list_presets = self.preset_lists["output"]     # the set-up list (compat)
        self.label_preset = ttk.Label(preset_pane, text="", wraplength=248, justify="left",
                                      style="Hint.TLabel")
        self.label_preset.pack(fill="x", pady=(4, 2))
        # wrap to whatever the column is: a fixed 330 px wrap in a 267 px column clipped the
        # right end of every long line
        self.label_preset.bind(
            "<Configure>",
            lambda e: e.widget.configure(wraplength=max(120, e.width - 8)))
        box = ttk.Frame(preset_pane)
        box.pack(fill="x")
        row = ttk.Frame(box)
        row.pack(fill="x")
        ttk.Button(row, text="Apply", command=self.preset_apply).pack(side="left")
        ttk.Button(row, text="Update", command=self.preset_update).pack(side="left", padx=2)
        ttk.Button(row, text="Save as…", command=self.preset_save_as).pack(side="left")
        row = ttk.Frame(box)
        row.pack(fill="x", pady=(2, 0))
        ttk.Button(row, text="Rename…", command=self.preset_rename).pack(side="left")
        ttk.Button(row, text="Delete", command=self.preset_delete).pack(side="left", padx=2)
        ttk.Button(row, text="Import…", command=self.preset_import).pack(side="left")
        ttk.Button(row, text="Export…", command=self.preset_export).pack(side="left", padx=2)
        row = ttk.Frame(box)
        row.pack(fill="x", pady=(4, 0))
        ttk.Button(row, text="Release all locks",
                   command=self.unlock_all).pack(side="left")
        self.var_locks = tk.StringVar(value="no values pinned")
        ttk.Label(row, textvariable=self.var_locks, style="Hint.TLabel").pack(
            side="left", padx=6)

        # ------------------------------------------------- style gallery
        # The style picker only — the look sections and CSS variables now live in
        # the right-hand CSS sidebar (`_build_right`), so this pane is just the
        # filter, the tree and the swatch.
        box = ttk.LabelFrame(style_pane, text="Style", padding=4)
        box.pack(fill="both", expand=True)
        self.var_filter = tk.StringVar(value="")
        entry = ttk.Entry(box, textvariable=self.var_filter)
        entry.pack(fill="x")
        entry.bind("<KeyRelease>", lambda _e: self._schedule_style_filter())
        Tooltip(entry, "Filter styles by name, id, family or tag — “zine”, “swiss”, “serif”.\n"
                       "The list below is what the document is set in; click a name to "
                       "apply it, or double-click for the gallery.")
        # One column that stretches: the name is what you choose by.  The id, the family and
        # the base size sit in the note under the list — as two extra fixed columns they
        # added up to 305 px in a 247 px tree, hid "pt" and clipped the long ids behind a
        # scrollbar nobody finds.  Each row's *iid* is the style id, so a selection is a
        # style, not a tuple of hidden cells.
        self.tree_styles = ttk.Treeview(box, columns=(), show="tree", height=10,
                                        selectmode="browse")
        self.tree_styles.column("#0", width=190, stretch=True)
        self.tree_styles.pack(fill="both", expand=True, pady=(4, 0))
        self.tree_styles.bind("<<TreeviewSelect>>", lambda _e: self.on_style_select())
        head = ttk.Frame(box)
        head.pack(fill="x", pady=(4, 0))
        ttk.Label(head, text="Style sample", style="Hint.TLabel").pack(side="left")
        # off by default: a style sample is a browser render, and the preview of the
        # page in view must not queue behind 16 of them
        self.var_swatch_auto = tk.BooleanVar(value=False)
        ttk.Checkbutton(head, text="automatic", variable=self.var_swatch_auto,
                        command=lambda: self._maybe_refresh_swatch(
                            self.current_style_id())).pack(side="left", padx=6)
        self.var_swatch_prewarm = tk.BooleanVar(value=False)
        ttk.Checkbutton(head, text="prepare all", variable=self.var_swatch_prewarm,
                        command=self._maybe_prewarm).pack(side="left", padx=6)
        ttk.Button(head, text="New", width=4,
                   command=lambda: self._refresh_swatch(self.job.css.style_id,
                                                        force=True)).pack(side="right")
        ttk.Button(head, text="Pick style…", style="Accent.TButton",
                   command=self.open_style_picker).pack(side="right", padx=4)
        self.swatch = StyleSwatch(box)
        self.swatch.pack(fill="both", expand=True, pady=(2, 0))
        self.label_style = ttk.Label(box, text="", wraplength=248,
                                     style="Hint.TLabel", justify="left")
        self.label_style.pack(fill="x", pady=(4, 0))
        self.label_style.bind(
            "<Configure>",
            lambda e: e.widget.configure(wraplength=max(120, e.width - 8)))

    def _build_right(self, right: ttk.Frame) -> None:
        # the action bar is packed first so Tk can never clip it
        bar = ttk.Frame(right, padding=(0, 2, 0, 0))
        bar.pack(side="bottom", fill="x")
        ttk.Button(bar, text="Plan (Ctrl+P)", command=self.refresh_plan).pack(side="left")
        ttk.Button(bar, text="Preview (Ctrl+R)",
                   command=self.action_render_preview).pack(side="left", padx=4)
        ttk.Button(bar, text="Type sample…", command=self.action_show_sample).pack(
            side="left", padx=(0, 4))
        ttk.Button(bar, text="Build (Ctrl+B)", style="Accent.TButton",
                   command=self.action_build).pack(side="left", padx=4)
        ttk.Button(bar, text="Open PDF", command=self.action_open_pdf).pack(side="left")
        ttk.Button(bar, text="Print…", command=self.action_print).pack(side="left", padx=4)
        ttk.Button(bar, text="Control sheet",
                   command=self.action_check).pack(side="left", padx=4)
        ttk.Button(bar, text="Proof sheet",
                   command=self.action_proof).pack(side="left", padx=4)
        ttk.Button(bar, text="Save job",
                   command=self.action_save_job).pack(side="left", padx=4)
        ttk.Button(bar, text="Load job", command=self.action_load_job).pack(side="left")
        self.progress = ttk.Progressbar(bar, mode="determinate", length=130)
        self.progress.pack(side="right")
        self.var_status = tk.StringVar(value="ready")
        ttk.Label(bar, textvariable=self.var_status, style="Status.TLabel").pack(
            side="right", padx=8)

        # ------------------------------------------------------ control sheet row
        # `mdprint check` from the window: level, whether to open the report, and the
        # verdict — the button lives in the action bar above this row
        checkbar = ttk.Frame(right, padding=(0, 2, 0, 0))
        checkbar.pack(side="bottom", fill="x")
        ttk.Label(checkbar, text="Control sheet:", style="Hint.TLabel").pack(side="left")
        self.var_check_level = tk.StringVar(value="as in the job")
        self.cmb_check_level = ttk.Combobox(
            checkbar, textvariable=self.var_check_level, state="readonly", width=27,
            values=["as in the job"] + [LEVEL_TEXT[name] for name in overlay.OVERLAY_CHOICES])
        self.cmb_check_level.pack(side="left", padx=(4, 0))
        self.var_check_open = tk.BooleanVar(value=True)
        ttk.Checkbutton(checkbar, text="Open report",
                        variable=self.var_check_open).pack(side="left", padx=8)
        ttk.Label(checkbar, text="guides, imposition check, one-sided report",
                  style="Hint.TLabel").pack(side="left")

        split = ttk.PanedWindow(right, orient="vertical")
        split.pack(side="top", fill="both", expand=True)

        # ---------------------------------------------------------- main row
        # Three full-height panes: the preview sits wide in the middle, the CSS
        # options and the output options are resizable sidebars to its right.
        main = ttk.Frame(split)
        main_split = ttk.PanedWindow(main, orient="horizontal")
        main_split.pack(fill="both", expand=True)
        self.main_split = main_split

        # ---- left sidebar: a live 1:1 render of the logical page
        # Its own pane, so the type you are setting stays in view while the CSS sidebar
        # scrolls; the imposed sheet keeps the centre pane.  It rides the same debounce as
        # the auto-preview but only renders while it is on screen and ticked — a second
        # browser render per edit is worth watching (≈+0.35 s), not paying for blind.
        settings = theme.load_settings()
        self._live_shown = bool(settings.get("live_pane", False))

        # ---- centre: page preview on top, geometry readout beneath it
        centre = ttk.Frame(main_split)
        centre_col = ttk.PanedWindow(centre, orient="vertical")
        centre_col.pack(fill="both", expand=True)

        prevbox = ttk.LabelFrame(centre_col, text="Page preview", padding=4)
        head = ttk.Frame(prevbox)
        head.pack(fill="x")
        self.var_auto = tk.BooleanVar(value=True)
        ttk.Checkbutton(head, text="Auto-update", variable=self.var_auto,
                        command=self._auto_toggled).pack(side="left")
        ttk.Label(head, text="Delay", style="Hint.TLabel").pack(side="left",
                                                                     padx=(8, 2))
        self.var_auto_delay = tk.IntVar(value=DEFAULT_AUTO_DELAY_MS)
        ttk.Spinbox(head, from_=300, to=10000, increment=100, width=6,
                    textvariable=self.var_auto_delay).pack(side="left")
        ttk.Label(head, text="ms", style="Hint.TLabel").pack(side="left", padx=(2, 0))
        self.preview = PdfPreview(prevbox, self.scratch,
                                 on_pdf_guides=self._pdf_guides_changed)
        self.preview.pack(fill="both", expand=True)

        infobox = ttk.LabelFrame(centre_col, text="Geometry", padding=4)
        self.text_info = tk.Text(infobox, height=10, width=34, wrap="none",
                                 font=(theme.FONT_MONO, theme.FONT_SIZE), background=theme.TEXT_BG)
        self.text_info.pack(fill="both", expand=True)
        centre_col.add(prevbox, weight=5)
        centre_col.add(infobox, weight=1)

        # ---- right sidebar 1: the look settings, in tabs (full height)
        # 15 stacked sections made a 3.8-metre scroll; grouped into a handful of tabs they
        # are reachable, and a tab is a place you can find a group in.
        css_box = ttk.Frame(main_split)
        self.sidebar_box = css_box
        book = ttk.Notebook(css_box)
        book.pack(fill="both", expand=True)
        self.notebook_format = book
        self.sidebars: dict[str, ScrollFrame] = {}
        #: tabs whose rows have not been built yet (see `_build_tab`)
        self.pending_tabs: dict[str, tuple[str, ...]] = {}
        # A *minimum* width request, not a size: the PanedWindow hands out space by weight
        # (centre 5 : look 4 : output 3), so a fixed 320 px request from the older fixed-sidebar
        # layout only made the panes fight over the initial split.
        for tab_name, sections in F.SECTION_TABS:
            scroll = ScrollFrame(book, width=PANE_MIN_W)
            book.add(scroll, text=tab_name)
            self.sidebars[tab_name] = scroll
            self.pending_tabs[tab_name] = tuple(sections)
        book.bind("<<NotebookTabChanged>>", lambda _e: self._build_visible_tab())
        self._build_tab(F.SECTION_TABS[0][0])       # the tab you land on
        # the CSS variables get a tab of their own rather than a seat below 118 rows
        vars_scroll = ScrollFrame(book, width=PANE_MIN_W)
        book.add(vars_scroll, text="Variables")
        self.sidebars["Variables"] = vars_scroll
        side = vars_scroll.inner
        # tools/tests scroll a sidebar: the first format tab is the one the vars table used
        # to sit under, so the name keeps pointing at a real pane
        self.sidebar = self.sidebars[F.SECTION_TABS[0][0]]
        head = ttk.Frame(side)
        head.pack(fill="x", pady=(6, 0))
        ttk.Label(head, text="CSS variables", style="Section.TLabel").pack(side="left")
        self.var_varsort = tk.StringVar(value=self._saved_vars_sort())
        ttk.Combobox(head, state="readonly", width=11, textvariable=self.var_varsort,
                     values=("Name", "Source"),
                     style="TCombobox").pack(side="right")
        ttk.Button(head, text="Reload", width=7,
                   command=lambda: self._refresh_vars(force=True)).pack(side="right")
        self.tree_vars = ttk.Treeview(side, columns=("value", "source"), show="headings",
                                      height=18, selectmode="browse")
        self.tree_vars.heading("value", text="Value")
        self.tree_vars.heading("source", text="From")
        self.tree_vars.column("value", width=140, anchor="w")
        self.tree_vars.column("source", width=64, anchor="w")
        self.tree_vars.tag_configure("setting", foreground="#134e8e")
        self.tree_vars.tag_configure("font-missing", foreground="#8a5a00")
        self.tree_vars.tag_configure("style", foreground="#111111")
        self.tree_vars.tag_configure("default", foreground="#6b6f78")   # was 3.1:1
        self.tree_vars.pack(fill="x", padx=4, pady=(2, 0))
        self.label_vars = ttk.Label(side, text="", wraplength=300, justify="left",
                                    style="Hint.TLabel")
        self.label_vars.pack(fill="x", pady=(4, 0))

        # ---- right sidebar 2: output options (full height)
        # The imposition plan (first output sheet only — pages 1 and 2) sits on
        # top; the print set-up tabs fill the rest.
        out_side = ttk.Frame(main_split)

        # ---- live type, on top of the imposition plan (an output pane, not a fifth column)
        # A 1:1 square of the logical page: the same sheet you will fold, at real size, so
        # the type can be judged while the centre pane keeps showing the imposed sheet.
        live_side = ttk.LabelFrame(out_side, text="Live type (1:1)", padding=2)
        self.live_pane = live_side
        live_head = ttk.Frame(live_side)
        live_head.pack(fill="x")
        # off by default: it is a second browser render per edit (~+0.35 s) and should be a
        # decision.  Switch it on once (the tick, or View > Live type pane) and it stays on.
        self.var_live = tk.BooleanVar(value=bool(settings.get("live_pane", False)))
        ttk.Checkbutton(live_head, text="Live", variable=self.var_live,
                        command=self.set_live_pane).pack(side="left")
        Tooltip(live_head.winfo_children()[-1],
                "render the logical page at 1:1 while you edit; unticking hides this pane "
                "(a second browser render per edit, so it is switched separately)")
        ttk.Button(live_head, text="Pop out", width=8,
                   command=self.action_show_sample).pack(side="right")
        self.var_spread = tk.BooleanVar(value=bool(settings.get("spread", False)))
        spread_tick = ttk.Checkbutton(live_head, text="Spread", variable=self.var_spread,
                                      command=self.set_spread)
        spread_tick.pack(side="left", padx=(6, 0))
        Tooltip(spread_tick,
                "show the facing pair (2 | 3) instead of one page, with the inner margins at "
                "the spine — the way the bound book reads")
        self.live = PdfPreview(live_side, self.scratch, sample_mode=True,
                               on_pdf_guides=self._pdf_guides_changed)
        self.live.pack(fill="both", expand=True)
        # 1:1 by default, measured at the pixel density of a 27" 4K screen: that is the
        # "would this actually read at the size it prints?" view, which is what the pane is
        # for.  The zoom combo can still go to Fit or a percentage.
        self.live.set_zoom("Real (4K 27″)")
        live_side.configure(height=250)
        live_side.pack_propagate(False)

        mapbox = ttk.LabelFrame(out_side, text="Imposition plan", padding=4)
        self.mapbox = mapbox
        mapbox.pack(fill="x", pady=(0, 4))
        self.map = SheetMap(mapbox, height=120, max_sheets=1)
        self.map.pack(fill="both", expand=True)

        out_scroll = ScrollFrame(out_side, width=PANE_MIN_W)
        out_scroll.pack(fill="both", expand=True)
        notebook = out_scroll.inner
        self.notebook = notebook
        from ..tui.fields import SECTIONS_OUTPUT
        # the print set-up only — every look setting is in the CSS sidebar
        self.preset_strips: dict[str, PresetStrip] = {}
        self._output_snapshot: dict[str, dict[str, str]] = {}
        self._applying_preset = False
        for tab in SECTIONS_OUTPUT:
            frame = ttk.Frame(notebook)
            frame.pack(fill="both", expand=True)
            strip = PresetStrip(frame, on_pick=self.preset_apply)
            strip.pack(fill="x", pady=(2, 4))
            self.preset_strips[tab] = strip
            form = FormGrid(frame, tab, self.job, on_change=self._output_changed,
                            locks=self.locks, on_lock=self._on_lock_changed)
            form.pack(fill="both", expand=True)
            strip.form = form
            self.forms[tab] = form
        self._sync_preset_strips()
        # a launched app shows the default job, which IS the default preset: seed
        # the badge baseline so the first real edit against it reads as 'modified'
        for tab, strip in self.preset_strips.items():
            form = self.forms[tab]
            self._output_snapshot[tab] = {k: str(v.get()) for k, v in form.vars.items()}

        main_split.add(centre, weight=5)
        main_split.add(css_box, weight=4)
        main_split.add(out_side, weight=3)
        if self._live_shown:
            live_side.pack(fill="both", expand=False, before=mapbox)

        # ---------------------------------------------------------- log
        bottom = ttk.Frame(split)
        bottom.pack_propagate(False)
        bottom.configure(height=150)
        logbox = ttk.LabelFrame(bottom, text="Log", padding=4)
        logbox.pack(fill="both", expand=True)
        self.log = LogPane(logbox, height=6)
        self.log.pack(fill="both", expand=True)

        split.add(main, weight=6)
        split.add(bottom, weight=1)

    # ------------------------------------------------------------------ presets
    def _refresh_presets(self, select: str | None = None) -> None:
        """Rebuild the preset list (built-ins and user presets, sorted by name)."""
        presets.LAST_SKIPPED.clear()          # reported below, so a bad preset is not a mystery
        store = presets.all_presets()
        if presets.LAST_SKIPPED:
            names = ", ".join(name for name, _why in presets.LAST_SKIPPED[:3])
            more = "" if len(presets.LAST_SKIPPED) <= 3 else f" (+{len(presets.LAST_SKIPPED) - 3})"
            self.log.write(f"Presets skipped, could not be read: {names}{more} — "
                           f"{presets.LAST_SKIPPED[0][1]}", "warn")
        self.preset_names = list(store)
        self.list_presets.delete(0, "end")
        for name in self.preset_names:
            mark = "" if presets.is_builtin(name) else "  *"
            self.list_presets.insert("end", f"{name}{mark}")
        target = select or self._last_preset
        if target in self.preset_names:
            index = self.preset_names.index(target)
            self.list_presets.selection_clear(0, "end")
            self.list_presets.selection_set(index)
            self.list_presets.see(index)
            self._show_preset(target)

    def _show_preset(self, name: str) -> None:
        try:
            preset = presets.get_preset(name)
        except KeyError:
            return
        kind = ("built-in (read-only — changes are saved as your own preset "
                "with the same name)" if presets.is_builtin(name)
                else "your own preset")
        self.label_preset.configure(
            text=f"{name} — {kind}\n{presets.describe(name, preset)}\n"
                 f"style {preset.css.style_id or 'catalogue default'}")

    def _selected_preset(self) -> str | None:
        selection = self.list_presets.curselection()
        if not selection:
            return None
        index = selection[0]
        return self.preset_names[index] if index < len(self.preset_names) else None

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

    def _sync_preset_strips(self, applied: str | None = None) -> None:
        """List the print set-up presets on each tab; `applied` clears '· modified'."""
        names = presets.all_presets()          # includes custom and built-ins
        for strip in self.preset_strips.values():
            strip.set_presets(names)
            strip.mark(applied)

    def preset_apply(self, name: str | None = None) -> None:
        """Load *every* value of a preset into the form (inputs and folder stay)."""
        name = name or self._selected_preset()
        if not name:
            return
        try:
            chosen = presets.get_preset(name)
        except KeyError:
            return
        self._collect()
        locked = self._locked_text()
        self.job = self._bind_job(presets.apply_to_job(self.job, chosen))
        self._last_preset = name
        self.var_mode.set(self.job.mode)
        self._load_styles(self.var_filter.get())      # style_dir/font_dir may differ
        self.forms_refresh()
        kept = self._apply_locks(locked)
        # a tab picker (or the sidebar list) applied the preset: clear the badges
        self._applying_preset = True
        try:
            for tab, strip in self.preset_strips.items():
                form = self.forms[tab]
                self._output_snapshot[tab] = {
                    k: str(v.get()) for k, v in form.vars.items()}
                strip.mark(name)
        finally:
            self._applying_preset = False
        self._select_current_style()
        self._maybe_refresh_swatch(self.current_style_id())
        self._show_preset(name)
        self.log.write(f"Preset loaded: {name} ({presets.describe(name, chosen)})")
        if kept:
            self.log.write(f"kept pinned: {', '.join(kept)}", "warn")
        self._schedule_plan(immediate=True)

    def preset_update(self, name: str | None = None) -> None:
        """Write the current form values back into the selected preset."""
        name = name or self._selected_preset()
        if not name:
            messagebox.showinfo("mdprint",
                                "Pick a preset on the left first.")
            return
        self._collect()
        if presets.is_builtin(name) and not messagebox.askyesno(
                "mdprint",
                f"„{name}” is a built-in preset.\n\nYour values are saved as your own "
                f"preset with the same name and shadow the "
                f"built-in preset. Continue?"):
            return
        path = presets.save_preset(name, self.job)
        self._last_preset = name
        self._refresh_presets(select=name)
        self.log.write(f"Preset updated: {name} → {path}", "ok")
        self.var_status.set(f"Preset saved: {name}")

    def preset_save_as(self) -> None:
        self._collect()
        name = simpledialog.askstring(
            "Save preset", "Preset name:",
            initialvalue=f"{self.job.mode}-{self.job.sheet.paper.lower()}")
        if not name or not name.strip():
            return
        path = presets.save_preset(name.strip(), self.job)
        self._last_preset = name.strip()
        self._refresh_presets(select=self._last_preset)
        self.log.write(f"Preset saved: {self._last_preset} → {path}", "ok")

    def preset_rename(self) -> None:
        name = self._selected_preset()
        if not name:
            return
        if presets.is_builtin(name) and name not in presets.user_presets():
            messagebox.showinfo("mdprint", "Built-in presets cannot be renamed — "
                                           "use “Save as…”.")
            return
        new = simpledialog.askstring("Rename", "New name:", initialvalue=name)
        if not new or not new.strip() or new.strip() == name:
            return
        try:
            presets.rename_preset(name, new.strip())
        except Exception as exc:
            messagebox.showerror("mdprint", str(exc))
            return
        self._refresh_presets(select=new.strip())
        self.log.write(f"Preset renamed: {name} → {new.strip()}", "ok")

    def preset_delete(self) -> None:
        name = self._selected_preset()
        if not name:
            return
        if not messagebox.askyesno("mdprint", f"Delete preset “{name}”?"):
            return
        if presets.delete_preset(name):
            self.log.write(f"Preset deleted: {name}", "ok")
        else:
            self.log.write(f"„{name}” is a built-in preset and stays.", "warn")
        self._refresh_presets()

    def preset_import(self) -> None:
        path = filedialog.askopenfilename(title="Import presets",
                                          filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            touched = presets.import_presets(path)
        except Exception as exc:
            messagebox.showerror("mdprint", f"Import failed: {exc}")
            return
        self._refresh_presets(select=touched[0] if touched else None)
        self.log.write(f"{len(touched)} preset(s) imported: "
                       f"{', '.join(touched) or '—'}", "ok")

    def preset_export(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Export presets", defaultextension=".json",
            initialfile="mdprint-presets.json", filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            out = presets.export_presets(path)
        except Exception as exc:
            messagebox.showerror("mdprint", f"Export failed: {exc}")
            return
        self.log.write(f"Presets exported: {out}", "ok")

    def preset_open_folder(self) -> None:
        path = presets.store_path().parent
        path.mkdir(parents=True, exist_ok=True)
        try:
            render.open_with_default_app(path)
        except Exception as exc:
            self.log.write(f"Folder not opened: {exc}", "warn")

    # ------------------------------------------------------------------ styles
    def _schedule_style_filter(self) -> None:
        """Debounce the style-list rebuild (it rebuilds the whole tree, per keystroke)."""
        if self._filter_timer is not None:
            try:
                self.after_cancel(self._filter_timer)
            except Exception:
                pass
        self._filter_timer = self.after(
            FILTER_DEBOUNCE_MS, lambda: self._load_styles(self.var_filter.get()))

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

    def _build_visible_tab(self) -> None:
        """Build the settings tab the user just opened (see `_build_tab`)."""
        book = getattr(self, "notebook_format", None)
        if book is None:
            return
        try:
            self._build_tab(book.tab(book.select(), "text"))
        except tk.TclError:
            pass

    def _build_tab(self, tab_name: str) -> None:
        """Build one settings tab, the first time it is opened.

        The sidebar is 118 rows of label + control; building every one of them at launch
        cost a third of the start path, for tabs most sessions never open.  A form reads the
        *current* job when it is built, so a lazily built tab is correct by construction —
        and anything that walks every tab (the layout test, a theme change) still sees every
        field, because opening it builds it.
        """
        sections = self.pending_tabs.pop(tab_name, None)
        if not sections:
            return
        inner = self.sidebars[tab_name].inner
        for section in sections:
            head = ttk.Frame(inner)
            head.pack(fill="x", pady=(2, 0))
            ttk.Label(head, text=section, style="Section.TLabel").pack(side="left")
            form = FormGrid(inner, section, self.job, on_change=self._schedule_plan,
                            locks=self.locks, on_lock=self._on_lock_changed,
                            on_font_pick=self.open_font_picker)
            form.pack(fill="x")
            self.forms[section] = form
        if getattr(self, "_ready", False):
            # a tab opened after launch: show the real values in force.  During construction
            # the start path has its own refresh, and half the window does not exist yet.
            self.refresh_plan()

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

    def _note_recent(self, path: str) -> None:
        """Remember up to 8 recently opened Markdown files (newest first)."""
        try:
            recent = theme.load_settings().get("recent", [])
            recent = [r for r in recent if r != path and Path(r).is_file()][:7]
            theme.save_settings({"recent": [path, *recent]})
            self._rebuild_recent()
        except Exception:
            pass

    def _rebuild_recent(self) -> None:
        recent = [r for r in theme.load_settings().get("recent", []) if Path(r).is_file()]
        menu = getattr(self, "_recent_menu", None)
        if menu is None:
            return
        menu.delete(0, "end")
        if not recent:
            menu.add_command(label="(none yet)", state="disabled")
        for path in recent:
            menu.add_command(label=Path(path).name, command=lambda p=path: self.add_input(p))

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
            except Exception:
                pass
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

    def _swatch_note(self, style, job: Job) -> str:
        columns = job.content.columns
        return (f"{style.id} · {str(job.sheet.paper).upper()}"
                f" · {presets.columns_text(columns)}")

    def _show_cached_swatch(self) -> None:
        """Startup: display an already rendered swatch, never start a render.

        Rendering at startup made the window slow to open and fought with the first
        plan; a sample is one browser run each, so the pane fills itself only on
        request („Neu“, the gallery, „alle vorbereiten“, or „automatisch“).
        """
        style_id = self.current_style_id()
        if not style_id:
            return
        cached = self.swatch_path_for(style_id)
        if cached is not None:
            try:
                style = get_style(style_id, self.job.css.style_dir or None)
                self.swatch.show(cached, self._swatch_note(style, self.job))
                return
            except Exception:
                pass
        self.swatch.set_status(f"Style sample “{style_id}” not drawn — “New” renders it.")

    def swatch_path_for(self, style_id: str, *, tier: str = "exact") -> Path | None:
        """Cached swatch PNG for a style at the current settings, or None."""
        if not style_id:
            return None
        try:
            style = get_style(style_id, self.job.css.style_dir or None)
            job = presets.capture(self.job)
            _, png = swatchlib.swatch_paths(job, style, self._swatch_dir, style_id,
                                            tier=tier)
        except Exception:
            return None
        return png if png.is_file() else None

    def request_swatch(self, style_id: str, listener=None, *,
                       tier: str = "exact") -> Path | None:
        """The cached PNG, or queue a render and call `listener(id, png)` when done.

        One worker renders one swatch at a time, so the pane, the style gallery and the
        background pre-warm all share a single line instead of launching Edge in parallel.
        ``tier`` picks the cache family: exact samples for the pane, cheaper catalogue
        cards for the gallery.
        """
        cached = self.swatch_path_for(style_id, tier=tier)
        if cached is not None:
            if listener is not None:
                listener(style_id, cached)
            return cached
        if listener is not None:
            self._swatch_listeners.append((style_id, listener))
        try:
            job = presets.capture(self.job)
            key = swatchlib.swatch_key(job, style_id, tier=tier)
        except Exception as exc:
            self.log.write(f"Style sample not possible: {exc}", "warn")
            return None
        if not any(style_id == sid and tier == t
                   for sid, _key, _job, t in self._swatch_pending):
            self._swatch_pending.append((style_id, key, job, tier))
        self._start_swatch_worker()
        return None

    def _start_swatch_worker(self) -> None:
        if self._swatch_thread is not None and self._swatch_thread.is_alive():
            return
        if not self._swatch_pending:
            return
        self._swatch_thread = threading.Thread(target=self._swatch_worker, daemon=True)
        self._swatch_thread.start()

    def _swatch_worker(self) -> None:
        while self._swatch_pending:
            style_id, key, job, tier = self._swatch_pending.pop(0)
            started = time.perf_counter()
            try:
                style = get_style(style_id, job.css.style_dir or None)
                png = swatchlib.swatch_png(job, style, self._swatch_dir,
                                           style_id=style_id, tier=tier)
                self._queue.put(("swatch_img", (style_id, key, str(png),
                                                time.perf_counter() - started)))
            except Exception as exc:
                self._queue.put(("swatch_error", f"{style_id}: {exc}"))
        self._swatch_thread = None
        self._queue.put(("swatch_idle", None))

    def _swatch_img(self, style_id: str, key: str, png: str, seconds: float) -> None:
        want = self._swatch_want
        if want is not None and want[0] == style_id:
            try:
                style = get_style(style_id, self.job.css.style_dir or None)
                self.swatch.show(png, self._swatch_note(style, self.job))
                self.var_status.set(f"Style sample in {seconds * 1000:.0f} ms")
            except Exception as exc:
                self.log.write(f"Style sample not displayable: {exc}", "warn")
        elif want is not None and self._swatch_thread is None:
            self._refresh_swatch(want[0])       # a newer request was waiting
        self._notify_swatch_listeners(style_id, png)
        if self._prewarm_batch > 0:
            self._prewarm_batch -= 1
            if self._prewarm_batch == 0:
                self.log.write(f"Style samples ready ({len(self.style_list)} styles) — "
                               f"compare styles visually now.", "ok")

    def _notify_swatch_listeners(self, style_id: str, png) -> None:
        keep: list = []
        for sid, listener in self._swatch_listeners:
            if sid != style_id:
                keep.append((sid, listener))
                continue
            try:
                listener(style_id, png)
            except Exception as exc:
                self.log.write(f"Style sample display failed: {exc}", "warn")
        self._swatch_listeners = keep

    def _maybe_refresh_swatch(self, style_id: str, force: bool = False) -> None:
        """Follow-the-style path: show a cached sample, render only when opted in.

        Every style sample is a separate browser render, so nothing renders by itself
        unless „automatisch" is ticked (default off).  With it off the pane shows a
        cached sample if there is one and otherwise a hint pointing at „Neu".
        """
        if not style_id:
            return
        if force or self.var_swatch_auto.get():
            self._refresh_swatch(style_id, force=force)
            return
        try:
            style = get_style(style_id, self.job.css.style_dir or None)
            cached = self.swatch_path_for(style_id)
        except Exception as exc:
            self.swatch.set_status(f"Style sample not possible: {exc}")
            return
        if cached:
            self.swatch.show(cached, self._swatch_note(style, presets.capture(self.job)))
        else:
            self.swatch.set_status(f"Style sample “{style_id}” off — “New” renders it.")

    def _refresh_swatch(self, style_id: str, force: bool = False) -> None:
        """Show the rendered style sample, rendering it off-thread if needed."""
        if not style_id:
            return
        try:
            style = get_style(style_id, self.job.css.style_dir or None)
            job = presets.capture(self.job)
            _, png = swatchlib.swatch_paths(job, style, self._swatch_dir, style_id)
        except Exception as exc:
            self.swatch.set_status(f"Style sample not possible: {exc}")
            return
        if self._swatch_thread is not None and not self._swatch_thread.is_alive():
            self._swatch_thread = None
        note = self._swatch_note(style, job)
        if png.is_file() and not force:
            self.swatch.show(png, note)
            return
        if force:
            try:
                png.unlink(missing_ok=True)
            except OSError:
                pass
        self.swatch.set_status(f"Style sample “{style_id}” is being rendered …")
        self._swatch_want = (style_id, swatchlib.swatch_key(job, style_id))
        self.request_swatch(style_id)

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
            pass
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
        except Exception:
            pass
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
                        pass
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
            except Exception:
                pass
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
            except Exception:
                pass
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
        except Exception:
            pass
        self._sample_fp = None                  # a fresh window always wants a render
        self._request_sample()

    def _close_sample_window(self) -> None:
        window = self.sample_window()
        self._sample_window = None
        self._sample_fp = None
        if window is not None:
            try:
                window.destroy()
            except Exception:
                pass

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
        except Exception:
            pass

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
            pass
        try:
            if self.winfo_exists():
                self._pump_timer = self.after(POLL_MS, self._pump)
        except Exception:
            self._pump_timer = None

    def _build_done(self, results, errors) -> None:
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
            self.action_render_preview(auto=True)
        if errors:
            messagebox.showerror("mdprint", "\n".join(errors[:6]))
        if self.var_auto.get():
            self._auto_fingerprint = None
            self._maybe_auto_preview()

    # ------------------------------------------------------------------ preview
    def _recent_pdf(self) -> Path | None:
        """Newest print PDF belonging to the current inputs (fallback: last build)."""
        if self.last_results and Path(self.last_results[-1].print_pdf).is_file():
            return Path(self.last_results[-1].print_pdf)
        candidates: list[Path] = []
        for src in self.job.inputs:
            folder = Path(self.job.output_dir) if self.job.output_dir else Path(src).parent
            if folder.is_dir():
                # the reading copy (_Leseseiten.pdf, historically "Reading pages") is
                # written *after* the imposed sheet, so without this it would win the
                # mtime race and Ctrl+O/the preview would open the reading copy
                candidates += [p for p in folder.glob(f"{Path(src).stem}*.pdf")
                               if not p.stem.endswith("_Leseseiten")
                               and not p.stem.endswith("Reading pages")]
        if not candidates:
            return None
        return max(candidates, key=lambda p: p.stat().st_mtime)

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

    # ------------------------------------------------------------------ files
    def action_print(self) -> None:
        """Send the print PDF to a printer at 100 % on the job's paper.

        The PDF is already imposed and already sized, so nothing may scale it and the
        driver must not add its own booklet mode.  SumatraPDF (if present) fixes both
        settings on the command line; otherwise the shell print verb is used and the
        log states what could not be guaranteed.
        """
        self._collect()
        target = self._recent_pdf()
        if target is None or not Path(target).is_file():
            messagebox.showinfo("mdprint", "No PDF yet — build first (Ctrl+B).")
            return
        try:
            info = printout.print_pdf(target, paper=self.job.sheet.paper)
        except Exception as exc:
            messagebox.showerror("mdprint", f"Printing failed:\n{exc}")
            self.log.write(f"Printing failed: {exc}", "err")
            return
        self.var_status.set("sent to the printer")
        if info["tool"] == "sumatrapdf":
            self.log.write(f"Printing {Path(target).name} — 100 %, {info['paper']}, "
                           f"no booklet mode.", "ok")
        else:
            self.log.write(f"Sent {Path(target).name} to the default printer. Set the "
                           f"printer to actual size (100 %) and DIN A4 with no booklet "
                           f"mode — install SumatraPDF to have this set automatically.",
                           "warn")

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
        self._load_styles(self.var_filter.get())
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
            pass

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

    def _prewarm_now(self, force: bool = False) -> None:
        """Amortise the cold renderer start: print one blank page in the background.

        The first real build/preview then rides the already-running warm browser
        (≈0.6 s instead of 3.5–5 s).  Runs at most once per process, only once
        the window has been idle long enough not to disturb the startup budget, is
        skipped once a build has already warmed the browser, and is off in the test
        harness (MDPRINT_PREWARM=0).
        """
        if _PREWARMED.get("done") or (self._busy or self.last_results):
            return
        if not force and time.time() - self._created < 1.5:
            self._prewarm_timer = self.after(200, self._prewarm_now)   # re-arm: gate
            return
        env = os.environ.get("MDPRINT_PREWARM", "1").lower()
        if env in ("0", "off", "false", "no", ""):
            _PREWARMED["done"] = True
            return
        _PREWARMED["done"] = True
        threading.Thread(target=self._prewarm_thread, daemon=True).start()

    def _prewarm_thread(self) -> None:
        # importing render is the point: it starts the shared warm browser, and the first
        # real build then finds it already running (this used to `del render` and then call
        # it, so the NameError was swallowed and nothing was ever pre-warmed)
        from .. import render
        try:
            probe = Path(self.scratch) / "prewarm.html"
            probe.write_text(
                "<html><head><style>@page{size:105mm 148mm;margin:0}"
                "body{font:1px sans-serif}</style></head><body>.</body></html>",
                encoding="utf-8")
            render.render_html_to_pdf(probe, probe.with_suffix(".pdf"))
            probe.unlink(missing_ok=True)
            probe.with_suffix(".pdf").unlink(missing_ok=True)
        except Exception:
            pass            # best effort: the cold path remains the fallback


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
