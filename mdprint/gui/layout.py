"""Layout cluster for the main window: the sidebar, the panes and the widgets
they are made of.

Part of `MdprintGui`, split out because it is a coherent cluster (see the class
docstring in `app.py`).  The methods use `self.*` exactly as they did inside the
one class, so this is a move, not a rewrite.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .. import fields as F
from .. import overlay, pipeline, presets
from ..spec import MODES
from . import theme
from ._state import GuiState
from .const import DEFAULT_AUTO_DELAY_MS, TEST_MODE
from .widgets import (
    LEVEL_TEXT,
    FormGrid,
    LogPane,
    PdfPreview,
    PresetStrip,
    ScrollFrame,
    SheetMap,
    StyleSwatch,
    Tooltip,
)

#: What each sidebar pane *requests*, in px — its own content's need, not one shared number.
#:
#: A ttk.PanedWindow hands a pane its requested width plus its weight's share of whatever is
#: left over, and when the row is over-subscribed it takes the shortfall back *in proportion
#: to the weights*.  So the pane that asks for too little is exactly the pane that gets
#: squeezed.  The look sidebar holds a slider row — a fixed label column, the box and ↺ button
#: and readout (119 px of chrome), a scale you can actually drag, the pin column and the grey
#: "value in force" note — while the print-set-up sidebar holds the sheet map; they never
#: needed the same number.  A canvas narrower than LOOK_PANE_MIN_W clamps every scale to its
#: 60 px floor (see the slider layout test).  Measured on the widest form (Layout): label
#: column 163, chrome 119, pin 14, "value in force" note 51 — 347 px before the slider, so
#: the old 460 left it 109 px, under the 120 px floor.  512 keeps a 160 px slider there.
LOOK_PANE_MIN_W = 512
OUTPUT_PANE_MIN_W = 300        # the sheet map plus its one-line plan summary

#: The main row's three panes and their stretch weights, centre : look : output.  A resize
#: shares the space in these proportions; so does `_place_sashes` — except that the look pane
#: is never squeezed below the width it asks for (LOOK_PANE_MIN_W plus the notebook's own
#: border and scrollbar), because its slider rows stop being controls below that.
PANE_WEIGHTS = (5, 4, 3)

#: A hand-picked split hands the whole row to the user; the look pane still may not take more
#: than this share of a narrow row, so the preview and the map stay on screen.
LOOK_MAX_SHARE = 0.45


class LayoutMixin(GuiState):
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

        self.log.write("mdprint ready — default: DIN A4, four columns.", "dim")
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

    # ------------------------------------------------------------- the main row's split
    def _sash_taken(self, _event=None) -> None:
        """The user pressed a sash: the split is theirs from now on.

        ttk draws the sashes itself (they are not child widgets), so a press on one is
        delivered to the paned window — which is exactly where this is bound.  After this,
        `_place_sashes` never runs again, so a resize cannot undo a hand-picked split.
        """
        self._sash_user_moved = True

    def _split_row(self, _event=None) -> None:
        """Coalesce the row's `<Configure>` events into a single sash placement.

        Placing them straight from the handler would re-enter Tk's own geometry pass; an
        idle job does it once the dust has settled.  A resize is not a drag: only a press on
        a sash (`_sash_taken`) stops this for good.
        """
        if getattr(self, "_sash_user_moved", True):
            return
        if getattr(self, "main_split", None) is None:
            return
        job = getattr(self, "_split_job", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass                     # the idle job already ran
        self._split_job = self.after_idle(self._place_sashes)

    def _place_sashes(self) -> None:
        """Size the panes: weighted share, but the look pane keeps what it asked for.

        Three panes (centre 5 : look 4 : output 3), or four when the live-type sidebar is
        shown (live 2 : centre 5 : look 4 : output 3).  The look sidebar keeps
        ``max(weight share, its own request)`` so a slider row never collapses to 60 px;
        the centre and output share the rest in their weight ratio.  A very narrow row caps
        the look pane so the preview and the map stay on screen.
        """
        self._split_job = None
        book = getattr(self, "main_split", None)
        if book is None or self._sash_user_moved:
            return
        panes = book.panes()
        if len(panes) not in (3, 4):
            return                       # the panes are still being added
        try:
            available = book.winfo_width()
        except tk.TclError:
            return
        if available <= 1:
            return                       # not realised yet: the next Configure places them
        live = len(panes) == 4
        weights = (2, 5, 4, 3) if live else (5, 4, 3)
        centre_index, look_index, out_index = (1, 2, 3) if live else (0, 1, 2)
        box = getattr(self, "sidebar_box", None)
        want = box.winfo_reqwidth() if box is not None else 0
        total = sum(weights)
        look = min(max(available * weights[look_index] / total, want),
                   available * LOOK_MAX_SHARE)
        live_w = available * weights[0] / total if live else 0.0
        rest = max(1.0, available - look - live_w)
        centre = rest * weights[centre_index] / (weights[centre_index] + weights[out_index])
        output = rest - centre
        widths = ([live_w, centre, look, output] if live
                  else [centre, look, output])
        try:
            pos = 0.0
            for index, width in enumerate(widths[:-1]):
                pos += width
                if book.sashpos(index) != round(pos):
                    book.sashpos(index, round(pos))
        except tk.TclError:
            return                       # teardown: the panes are already gone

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
        self.preset_lists = {}
        self.preset_names_by_kind = {}
        self.preset_tabs = ttk.Notebook(preset_pane)
        self.preset_tabs.pack(fill="both", expand=True, pady=(4, 0))
        for kind, title in (("output", "Imposition"), ("format", "Style preset")):
            sub = ttk.Frame(self.preset_tabs)
            self.preset_tabs.add(sub, text=title)
            listing = tk.Listbox(sub, height=4, selectmode="browse", exportselection=False)
            scroll = ttk.Scrollbar(sub, command=listing.yview)
            listing.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
            listing.pack(fill="both", expand=True)
            listing.bind("<<ListboxSelect>>", lambda _e, k=kind: self._on_preset_select(k))
            listing.bind("<Double-Button-1>", lambda _e: self.preset_apply())
            self.preset_lists[kind] = listing
        self.preset_tabs.bind("<<NotebookTabChanged>>", self._preset_tab_changed)
        self.list_presets = self.preset_lists["output"]     # the set-up list (compat)
        summary = ttk.Frame(preset_pane)
        summary.pack(fill="x")
        ttk.Button(summary, text="Details…", command=self.preset_details).pack(side="right")
        self.label_preset = ttk.Label(summary, text="Select a preset", wraplength=248, justify="left",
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
        # The style list has its own filter, deliberately *not* `var_filter`: that name is the
        # look-settings filter below, and the two used to collide — `_build_right` ran last and
        # overwrote `self.var_filter`, so the style list was filtered by the settings search and,
        # worse, `destroy`/`_restore_sidebar_state` persisted and replayed that text as the style
        # filter.  A settings search left in the box ("caption_numbers") then greeted the next
        # window with an empty style list.  The style filter is its own variable.
        self.var_style_filter = tk.StringVar(value="")
        entry = ttk.Entry(box, textvariable=self.var_style_filter)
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
        ttk.Button(bar, text="Build + preview", style="Accent.TButton",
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
        # Tk sizes these panes from their requests and only then distributes the leftover by
        # weight; when the row is over-subscribed it takes the shortfall back by weight, which
        # squeezes the look sidebar to a 60 px slider.  The panes are added below, once their
        # widths are known, by `_place_sashes`.  A press on a sash hands the split to the user.
        self._sash_user_moved = False
        self._split_job = None
        main_split.bind("<ButtonPress-1>", self._sash_taken, add="+")
        main_split.bind("<Configure>", self._split_row, add="+")

        # ---- left sidebar: a live 1:1 render of the logical page
        # Its own pane, so the type you are setting stays in view while the CSS sidebar
        # scrolls; the imposed sheet keeps the centre pane.  It rides the same debounce as
        # the auto-preview but only renders while it is on screen and ticked — a second
        # browser render per edit is worth watching (≈+0.35 s), not paying for blind.
        settings = theme.load_settings()
        self._live_shown = bool(settings.get("live_pane", True))

        # ---- centre: page preview on top, geometry readout beneath it
        centre = ttk.Frame(main_split)
        centre_col = ttk.PanedWindow(centre, orient="vertical")
        centre_col.pack(fill="both", expand=True)

        prevbox = ttk.LabelFrame(centre_col, text="Print sheet preview (all inputs combined)",
                                 padding=4)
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
        self.var_freshness = tk.StringVar(value="Add a document to start")
        ttk.Label(prevbox, textvariable=self.var_freshness,
                  style="PlanWarn.TLabel").pack(fill="x")
        self.preview = PdfPreview(prevbox, self.scratch,
                                 on_pdf_guides=self._pdf_guides_changed,
                                 on_print=self.action_print_preview)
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
        # ---- the filter over the look settings
        # They are spread over five tabs; finding one means knowing which tab it is in.  The box
        # matches key, label and help text, filters every tab at once and switches to the first
        # tab that has a match — so "columns" gets you to a row without a tour of the tabs.
        fbox = ttk.Frame(css_box)
        fbox.pack(fill="x")
        ttk.Label(fbox, text="Filter", style="Hint.TLabel").pack(side="left", padx=(4, 3))
        self.var_filter = tk.StringVar()
        self._filter_job = None
        filter_entry = ttk.Entry(fbox, textvariable=self.var_filter, width=16)
        filter_entry.pack(side="left", fill="x", expand=True, pady=(2, 1))
        filter_entry.bind("<KeyRelease>", lambda _e: self._filter_typed())
        filter_entry.bind("<Escape>", lambda _e: self.clear_settings_filter())
        Tooltip(filter_entry,
                "show only the settings matching — a key (table_rules), a label or a word from "
                "the help text; several words must all match; Escape clears")
        self.filter_status = ttk.Label(fbox, style="Hint.TLabel")
        self.filter_status.pack(side="left", padx=(4, 4))
        book = ttk.Notebook(css_box)
        book.pack(fill="both", expand=True)
        self.notebook_format = book
        self.sidebars: dict[str, ScrollFrame] = {}
        #: tabs whose rows have not been built yet (see `_build_tab`)
        self.pending_tabs: dict[str, tuple[str, ...]] = {}
        # Each look tab requests the width of a full slider row (see LOOK_PANE_MIN_W) — Tk
        # sizes a pane from what it *asks for*, so a sidebar that must hold a draggable scale
        # has to ask for the room.  The weight (look 4 of 5 : 4 : 3) only decides the leftover,
        # and a shared 240 px request left every scale at its 60 px floor.
        for tab_name, sections in F.SECTION_TABS:
            scroll = ScrollFrame(book, width=LOOK_PANE_MIN_W)
            book.add(scroll, text=tab_name)
            self.sidebars[tab_name] = scroll
            self.pending_tabs[tab_name] = tuple(sections)
        book.bind("<<NotebookTabChanged>>", lambda _e: self._build_visible_tab())
        self._build_tab(F.SECTION_TABS[0][0])       # the tab you land on
        # the CSS variables get a tab of their own rather than a seat below 118 rows
        vars_scroll = ScrollFrame(book, width=LOOK_PANE_MIN_W)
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
        self.tree_vars = ttk.Treeview(
            side, columns=("name", "setting", "value", "source"), show="headings",
            height=18, selectmode="browse")
        self.tree_vars.heading("name", text="Name")
        self.tree_vars.heading("setting", text="Setting")
        self.tree_vars.heading("value", text="Value")
        self.tree_vars.heading("source", text="From")
        self.tree_vars.column("name", width=128, minwidth=90, anchor="w", stretch=True)
        self.tree_vars.column("setting", width=92, minwidth=60, anchor="w", stretch=True)
        self.tree_vars.column("value", width=82, minwidth=50, anchor="w")
        self.tree_vars.column("source", width=52, minwidth=40, anchor="w")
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

        # ---- live type: its OWN sidebar pane (strictly separate from imposition and
        # from the output settings).  A 1:1 logical page with the document's text columns,
        # at real size, cached and refreshed when any setting changes; the centre pane
        # keeps showing the imposed print sheets of the full combined document.
        live_side = ttk.LabelFrame(main_split, text="Live type (1:1)", padding=2)
        self.live_pane = live_side
        live_head = ttk.Frame(live_side)
        live_head.pack(fill="x")
        # on by default: one full preview render feeds both panes now, the logical page is
        # extracted from the reader PDF for a few ms, so there is no second browser render.
        self.var_live = tk.BooleanVar(value=bool(settings.get("live_pane", True)))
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
        # A one-line plan summary under the map: what the current settings do to the sheet
        # (sheets, pages, blanks, warnings) without paying for a render.  The warnings
        # themselves sit beneath it — click the line for the full text.
        ttk.Style(mapbox).configure("PlanWarn.TLabel", foreground="#b45309")
        self.var_plan_summary = tk.StringVar(value="")
        self.lbl_plan_summary = ttk.Label(mapbox, textvariable=self.var_plan_summary,
                                          style="Hint.TLabel", anchor="w")
        self.lbl_plan_summary.pack(fill="x", pady=(2, 0))
        self.lbl_plan_summary.bind("<Button-1>", lambda _e: self._show_plan_warnings())
        self.frm_plan_warnings = ttk.Frame(mapbox)
        self.frm_plan_warnings.pack(fill="x")
        self._plan_warnings: list[str] = []

        out_scroll = ScrollFrame(out_side, width=OUTPUT_PANE_MIN_W)
        out_scroll.pack(fill="both", expand=True)
        notebook = out_scroll.inner
        self.notebook = notebook
        # the print set-up only — every look setting is in the CSS sidebar
        self.preset_strips: dict[str, PresetStrip] = {}
        self._output_snapshot: dict[str, dict[str, str]] = {}
        self._applying_preset = False
        for tab in F.SECTIONS_OUTPUT:
            frame = ttk.Frame(notebook)
            frame.pack(fill="both", expand=True)
            if tab == "Sheet":
                strip = PresetStrip(frame, on_pick=lambda name: self._choose_preset("output", name))
                strip.pack(fill="x", pady=(2, 4))
                self.preset_strips[tab] = strip
            else:
                ttk.Label(frame, text="Job files and renderer").pack(anchor="w", pady=4)
            form = FormGrid(frame, tab, self.job, session=self.session, on_change=self._output_changed,
                            locks=self.locks, on_lock=self._on_lock_changed)
            form.pack(fill="both", expand=True)
            if tab in self.preset_strips:
                self.preset_strips[tab].form = form
            self.forms[tab] = form

        # a launched app shows the default job, which IS the default preset: seed
        # the badge baseline so the first real edit against it reads as 'modified'
        for tab, strip in self.preset_strips.items():
            form = self.forms[tab]
            self._output_snapshot[tab] = {k: str(v.get()) for k, v in form.vars.items()}

        main_split.add(centre, weight=5)
        main_split.add(css_box, weight=4)
        main_split.add(out_side, weight=3)
        if self._live_shown:
            main_split.insert(0, live_side, weight=2)     # its own left sidebar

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

    # ---- the settings filter -----------------------------------------------------------
    def _filter_typed(self) -> None:
        """Debounce the filter — re-gridding a hundred-odd rows per keystroke is visible jank."""
        job = getattr(self, "_filter_job", None)
        if job:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass                     # the debounce already fired
        self._filter_job = self.after(120, self.filter_settings)

    def clear_settings_filter(self) -> None:
        self.var_filter.set("")
        self.filter_settings()

    def filter_settings(self) -> str:
        """Filter the look sidebar's rows by the box's text; returns the status line.

        Every tab is filtered at once, and a tab whose rows are all filtered out switches to the
        first tab that has something to show.  The look tabs build their rows lazily, so a search
        builds them: a filter that quietly ignored three tabs out of six would be worse than no
        filter.  The output sidebar is left alone — those rows are few, always visible, and tied
        to their preset strips.
        """
        self._filter_job = None
        needle = self.var_filter.get().strip()
        if needle:
            built = self.__dict__.setdefault("_filter_built", set())
            for tab_name in list(self.pending_tabs):
                if tab_name not in built:        # build each tab once, whatever _build_tab pops
                    built.add(tab_name)
                    self._build_tab(tab_name)
        shown = total = 0
        per_tab: dict[str, tuple[int, int]] = {}
        for tab_name, sections in F.SECTION_TABS:
            rows = tot = 0
            for section in sections:
                form = self.forms.get(section)
                if form is None:
                    continue
                in_form, in_total = form.filter_rows(needle)
                rows += in_form
                tot += in_total
            per_tab[tab_name] = (rows, tot)
            shown += rows
            total += tot
        if needle:
            book = getattr(self, "notebook_format", None)
            current = book.tab(book.select(), "text") if book is not None else ""
            if per_tab.get(current, (0, 0))[0] == 0:
                for tab_name, _sections in F.SECTION_TABS:
                    if per_tab.get(tab_name, (0, 0))[0] and book is not None:
                        scroll = self.sidebars.get(tab_name)
                        if scroll is not None:
                            book.select(scroll)
                        break
        status = f"{shown} of {total}" if needle else ""
        if needle and not shown:
            status = "nothing matches — Escape clears"
        if getattr(self, "filter_status", None) is not None:
            self.filter_status.configure(text=status)
        return status

    def _build_visible_tab(self) -> None:
        """Build the settings tab the user just opened (see `_build_tab`)."""
        book = getattr(self, "notebook_format", None)
        if book is None:
            return
        try:
            self._build_tab(book.tab(book.select(), "text"))
        except tk.TclError:
            pass                     # the tab is gone; nothing to build

    # ---- the forms mapping -------------------------------------------------------------
    def has_form_section(self, section: str) -> bool:
        """Is `section` a settings section this window has (or can build) a form for?"""
        return section in F.SECTIONS

    def build_form_section(self, section: str) -> None:
        """Build the look tab that owns `section`, if that tab is still pending.

        `FormMap.__getitem__` calls this when a lookup arrives for a section whose tab was
        never opened — a style picked from the tree, a font chosen in the picker, a preset,
        a test.  Building the tab is the same work opening it does, and `_build_tab` pops
        `pending_tabs` first, so a second call (or a lookup of another section in the same
        tab) builds nothing.  Output sections have no pending tab: they are built with the
        window.

        A lookup is not an edit, so the build does not replan: a caller that is halfway
        through changing the job (a style picked from the tree) must not have the *old*
        widget values collected back over its change.  The new rows still get the values
        in force.
        """
        if not getattr(self, "pending_tabs", None):
            return                   # the layout is not built yet, or every tab already is
        for tab_name, sections in F.SECTION_TABS:
            if section in sections:
                self._build_tab(tab_name, replan=False)
                return

    def _build_tab(self, tab_name: str, *, replan: bool = True) -> None:
        """Build one settings tab, the first time it is opened.

        The sidebar is 118 rows of label + control; building every one of them at launch
        cost a third of the start path, for tabs most sessions never open.  A form reads the
        *current* job when it is built, so a lazily built tab is correct by construction —
        and anything that walks every tab (the layout test, a theme change) still sees every
        field, because opening it builds it.

        `replan=False` is the lookup path (`build_form_section`): a lookup must not collect
        the widgets back into the job, because its caller may be halfway through a change.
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
            if replan:
                self.refresh_plan()
            # `refresh_plan`'s variable pass is fingerprint-guarded, and a new tab does not
            # move the fingerprint, so the rows just built would stay blank: force the pass
            # so the sliders rest at (and the hints name) the values actually in force.
            self._refresh_vars(force=True)

