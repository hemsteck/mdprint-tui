"""The option-tab `FormGrid`: one settings tab built from the shared field table.

Part of the GUI widget toolkit in `widgets.py`, split out whole: `FormGrid` is a
700-line class on its own.  It shares the small `Tooltip`/`ScrollFrame` chrome and
the ink/slider helpers with `widgets.py` and imports those from there; `widgets.py`
re-imports `FormGrid`, so `from .widgets import FormGrid` keeps working.
"""
from __future__ import annotations

import re
import tkinter as tk
from functools import partial
from tkinter import ttk

from .. import fields as F
from . import theme
from .validation import parse_entry
from .widgets import Tooltip, _pad_values, _scroll_ancestor


class FormGrid(ttk.Frame):
    """Builds one option tab from the shared field table.

    Widget type per field kind; every change calls `on_change(key)` once (the
    caller debounces). The shared field table converts between widgets and job values.
    """

    #: The row's slider chrome is measured per row (the box, the ↺ button and the readout
    #: are the row's *other* children), never assumed: it depends on the font, so a constant
    #: undercounted it and made the row ratchet (docs/TK-IDLE-LOOP.md).

    #: text fields that get an "Aa…" button opening the font browser
    FONT_KEYS = ("content.body_font", "content.mono_font")
    #: a colour box nobody has filled yet is drawn in this (the style's value)
    EMPTY_SWATCH = "#dcdce0"
    #: the pin mark: quiet while the row is free, amber once it is pinned.  #cfcfcf was
    #: invisible on the light sidebar (1.4:1) — subtle has to still be findable
    PIN_OFF = "#9aa2ac"
    PIN_ON = "#b8770a"

    def __init__(self, master, tab: str, job, on_change=None, locks=None,
                 on_lock=None, on_font_pick=None, session=None, **kw):
        super().__init__(master, **kw)
        self.session = session
        self.on_font_pick = on_font_pick
        self.job = job
        self._changed = on_change or (lambda key: None)
        self.errors: dict[str, str] = {}
        self._refreshing = False
        self.on_lock = on_lock or (lambda key, locked: None)
        self.locks: set[str] = set(locks or ())
        self.widgets: dict[str, tk.Widget] = {}
        self.vars: dict[str, tk.Variable] = {}
        self.labels: dict[str, ttk.Label] = {}
        self.lock_vars: dict[str, tk.BooleanVar] = {}
        # slider/colour extras: the range variable, the parked position and the value in
        # force (the app writes that one in; an empty box still means "the style decides")
        self.scale_vars: dict[str, tk.DoubleVar] = {}
        self.scales: dict[str, ttk.Scale] = {}
        self.resets: dict[str, ttk.Button] = {}
        #: the help text per field — shown in a hover tooltip, never as a permanent row
        self.hints: dict[str, str] = {}
        self.tips: dict[str, list[Tooltip]] = {}
        #: the small grey readout of the value actually in force (slider rows only)
        self.values: dict[str, ttk.Label] = {}
        self.swatches: dict[str, tk.Label] = {}
        self.lock_marks: dict[str, tk.Label] = {}
        self.lock_rows: dict[str, int] = {}
        #: the grey "→ value" notes on rows whose box is empty — built lazily, like the pin marks
        self.effective_labels: dict[str, ttk.Label] = {}
        self.effective: dict[str, str] = {}
        self._syncing = False
        #: the pane's scroller, if this form lives in one: a slider's length comes from its
        #: canvas, whose width is the pane's, not from the row (see docs/TK-IDLE-LOOP.md)
        self._scroll = _scroll_ancestor(self)
        self._fit_bind = None
        self._fit_job = None
        #: the label column is the same width in every tab of the sidebar, so a setting sits
        #: in the same place whichever group it belongs to
        self.columnconfigure(0, minsize=112)
        self.columnconfigure(1, weight=1)
        # the pin column keeps its width even while no mark exists, so a mark appearing on
        # hover cannot shift the row's controls
        self.columnconfigure(3, minsize=14)
        self._fields = F.fields_of_section(tab)
        for row, field in enumerate(self._fields):
            # One line per field: label, control, pin.  A slider or a colour puts its controls
            # beside the label like everything else — the label column is a fixed width, so
            # every scale, box and readout lines up down the whole sidebar.  The help text is
            # a hover tooltip: as a permanent grey line it doubled the height of a 112-field
            # sidebar, and the sidebar is the densest thing in the window.
            label = ttk.Label(self, text=field.label, anchor="w")
            label.grid(row=row, column=0, sticky="w", padx=(4, 4), pady=(1, 0))
            self.labels[field.key] = label
            self.hints[field.key] = field.help or ""
            widget = self._make(field)
            widget.grid(row=row, column=1, columnspan=2, sticky="ew", pady=(1, 0),
                        padx=(0, 4))
            for control in (label, widget, *widget.winfo_children()):
                control.bind("<Button-3>", partial(self._menu, key=field.key))
                control.bind("<Shift-F10>", partial(self._menu, key=field.key))
            self._make_lock(field.key, row)
            self._add_tooltips(field.key, label, widget)
        self.locks = {key for key in self.locks if key in self.lock_vars}
        if self.locks:                 # nothing pinned? skip 112 configure calls
            for key in self.labels:
                self._paint_lock(key)
        self._bind_slider_fit()

    def _menu(self, event, key):
        menu = tk.Menu(self, tearoff=False)
        menu.add_command(label="Explain setting…",
                         command=partial(getattr(self.winfo_toplevel(), "explain_setting"), key))
        menu.tk_popup(event.x_root, event.y_root)
        return "break"

    def on_change(self, key):
        field = F.FIELDS_BY_KEY[key]
        if key in self.vars and self.vars[key] is not None:
            try:
                parse_entry(field, self.vars[key].get())
            except ValueError as exc:
                self.errors[key] = str(exc)
                self.labels[key].configure(text=f"{field.label}\n{exc}", wraplength=135,
                                           style="PlanWarn.TLabel")
            else:
                if self.errors.pop(key, None):
                    self.labels[key].configure(text=field.label, wraplength=0, style="TLabel")
        if not self._refreshing:
            self._changed(key)

    # ------------------------------------------------------------- slider widths
    def _bind_slider_fit(self) -> None:
        """Follow the pane's canvas so a slider fills its row without a feedback loop.

        A `ttk.Scale` keeps the length it was born with and only `length` sizes its trough, so
        the row has to tell it how wide to be.  Sizing it from the row itself is a ratchet —
        the row's width *is* the sum of its children — and `update_idletasks()` never returns
        inside a ScrollFrame (docs/TK-IDLE-LOOP.md).  The canvas's width is the pane's width
        and does not change when a row's content does, so the length is taken from it.
        """
        scroll = self._scroll
        if scroll is None or not self.scales:
            return
        try:
            self._fit_bind = scroll.canvas.bind("<Configure>", self._fit_sliders, add="+")
            # a pane that is already laid out will not fire <Configure> again for this form
            self._fit_job = self.after_idle(self._fit_sliders)
        except tk.TclError:
            self._fit_bind = None
            self._fit_job = None

    def _fit_sliders(self, _event=None) -> None:
        """Give every slider the pane's width minus the fixed parts of its own row."""
        self._fit_job = None
        scroll = self._scroll
        if scroll is None:
            return
        try:
            canvas = scroll.canvas
            if not canvas.winfo_exists():
                return
            pane = _event.width if _event is not None and _event.width > 1 \
                else canvas.winfo_width()
        except tk.TclError:
            return
        room = self._slider_room(pane)
        if room is None:                 # the grid has not been laid out yet: no signal
            return
        for key, scale in list(self.scales.items()):
            holder = self.widgets.get(key)
            if holder is None:
                continue
            try:
                if not scale.winfo_exists() or not holder.winfo_exists():
                    continue
                target = self._slider_length(holder, scale, room)
                if int(float(scale.cget("length"))) != target:
                    scale.configure(length=target)
            except tk.TclError:
                continue        # Tk teardown: the widget is already gone

    def _slider_room(self, pane: int) -> "int | None":
        """The width a slider row may use: the pane, minus the columns beside the control.

        The label column is to its left; the pin column and the grey "→ value" notes are to
        its right.  All three are laid out independently of the slider, so their widths are
        subtracted from the pane's width and nothing the slider does can change the answer —
        which is what keeps this out of the feedback loop of docs/TK-IDLE-LOOP.md.  A column
        with no widget of its own still holds its `minsize`.
        """
        cols, rows = self.grid_size()
        if cols < 2:
            return None
        left_box = self.grid_bbox(0, 0)
        if not left_box or left_box[2] <= 0:
            return None                  # not laid out yet — the next <Configure> will do
        right = 0
        for col in range(3, cols):
            box = self.grid_bbox(col, 0, col, max(1, rows) - 1)
            width = box[2] if box else 0
            if width <= 0:
                width = int(self.columnconfigure(col).get("minsize", 0) or 0)
            right += width
        return pane - left_box[2] - right

    def _slider_length(self, holder, scale, room: int) -> int:
        """The scale's length: the row's room minus the chrome beside it.

        The chrome is the sum of the row's *other* children — the box, the ↺ button and the
        readout — measured rather than assumed, so a wider font or a different theme cannot
        undercount it (a constant did, and made the row ratchet).
        """
        pads = _pad_values(holder.grid_info().get("padx", 0))
        pad_right = pads[1] if len(pads) > 1 else (pads[0] if pads else 0)
        chrome = 0
        for child in holder.pack_slaves():
            if child is scale:
                continue
            gap = _pad_values(child.pack_info().get("padx", 0))
            chrome += sum(gap) + child.winfo_reqwidth()
        return max(60, room - pad_right - chrome)

    def destroy(self) -> None:
        if self._fit_job is not None:
            try:
                self.after_cancel(self._fit_job)
            except tk.TclError:
                pass        # Tk teardown: the widget is already gone
            self._fit_job = None
        if self._fit_bind is not None and self._scroll is not None:
            try:
                self._scroll.canvas.unbind("<Configure>", self._fit_bind)
            except tk.TclError:
                pass        # Tk teardown: the widget is already gone
            self._fit_bind = None
        super().destroy()

    def _make_lock(self, key: str, row: int) -> None:
        """Register a row's pin.  The mark itself is built only when it is needed.

        A `tk.Label` per row cost ~150 ms of the start path (measured: 118 of them), and
        almost every row is unpinned.  The *state* is the `BooleanVar` (cheap); the mark is
        built when the row is hovered, when the row is actually pinned, or when anything
        asks for it (`pin_mark`).  That also keeps the control as unobtrusive as the user
        asked: a quiet mark that shows up when you are looking at the row.
        """
        var = tk.BooleanVar(value=key in self.locks)
        self.lock_vars[key] = var
        self.lock_rows[key] = row
        if key in self.locks:
            self.pin_mark(key)

    def pin_mark(self, key: str) -> tk.Label | None:
        """The pin mark for a row, built on first use (hover, lock, or a caller)."""
        mark = self.lock_marks.get(key)
        if mark is not None:
            return mark
        row = self.lock_rows.get(key)
        if row is None:
            return None
        locked = key in self.locks
        mark = tk.Label(self, text="▪", font=(theme.FONT_UI, theme.FONT_SIZE), cursor="hand2",
                        foreground=self.PIN_ON if locked else self.PIN_OFF)
        mark.grid(row=row, column=3, sticky="e", padx=(4, 5))
        mark.bind("<Button-1>", lambda _e, k=key: self._toggle_lock(k))
        Tooltip(mark, "Pin — a preset must not overwrite this value")
        self.lock_marks[key] = mark
        return mark

    def hover_row(self, key: str) -> None:
        """The pointer is on a row: make its pin mark visible."""
        if self.pin_mark(key) is not None:
            self._paint_lock(key)

    def _add_tooltips(self, key: str, *widgets) -> None:
        """One tooltip per widget of a row, reading the form's live help text.

        The same `<Enter>` also reveals the row's pin mark.
        """
        self.tips[key] = [Tooltip(w, lambda k=key: self.hints.get(k, "")) for w in widgets]
        for widget in widgets:
            widget.bind("<Enter>", lambda _e, k=key: self.hover_row(k), add="+")

    def set_help(self, key: str, text: str) -> None:
        """Replace a field's help text (the slider rows append the value in force)."""
        self.hints[key] = text

    # ---- filtering the sidebar ---------------------------------------------------------
    def row_widgets(self) -> dict[str, list[tuple[tk.Widget, dict]]]:
        """Each field's widgets in its row, with their grid options — captured once.

        Captured *before* the first filter and kept, because `grid_slaves()` lists only the
        widgets Tk is currently managing: once a row has been hidden, its widgets are not in
        that list, so a fresh reading would find an empty layout and could never bring the row
        back.  Read back from Tk rather than recorded while building, because a slider row is
        made by four different helpers (scale, reset, readout, pin) and none of them should have
        to remember to register itself.
        """
        cached = getattr(self, "_row_layout", None)
        if cached is not None:
            return cached
        by_row: dict[int, list[tuple[tk.Widget, dict]]] = {}
        for widget in self.grid_slaves():
            info = widget.grid_info()
            by_row.setdefault(int(info["row"]), []).append((widget, dict(info)))
        layout = {key: by_row.get(row, []) for key, row in self.lock_rows.items()}
        self._row_layout = layout
        return layout

    def filter_rows(self, needle: str) -> tuple[int, int]:
        """Show only the rows matching `needle`; returns (shown, total).

        Terms are ANDed and matched against the setting's key, its label and its help text, so
        `table rules`, `content.table_rules` and `columns` all find the same row.  Matches are
        re-gridded into consecutive rows rather than merely hidden — a search that leaves a
        screenful of gaps is a search you scroll through instead of reading.
        """
        terms = [term for term in str(needle or "").lower().split() if term]
        layout = self.row_widgets()
        target = 0
        shown = 0
        for key, label in self.labels.items():
            if terms:
                haystack = f"{key} {label.cget('text')} {self.hints.get(key, '')}".lower()
                match = all(term in haystack for term in terms)
            else:
                match = True                      # no filter: every row, in its original order
            widgets = layout.get(key, [])
            if not match:
                for widget, _info in widgets:
                    widget.grid_remove()
                continue
            for widget, info in widgets:
                widget.grid(row=target, column=int(info["column"]),
                            columnspan=int(info["columnspan"]), sticky=info["sticky"],
                            padx=info["padx"], pady=info["pady"])
            self.lock_rows[key] = target          # a pin built later lands on the right row
            target += 1
            shown += 1
        return shown, len(self.labels)

    def _toggle_lock(self, key: str) -> None:
        if key in self.locks:
            self.locks.discard(key)
        else:
            self.locks.add(key)
        self._paint_lock(key)
        self.on_lock(key, key in self.locks)

    def _paint_lock(self, key: str, build: bool = True) -> None:
        """Paint a row's pin state; `build=False` never creates a missing mark.

        Lock files are loaded by walking every row, and building 118 marks there would undo
        the point of registering them lazily.
        """
        label = self.labels.get(key)
        if label is None:
            return
        locked = key in self.locks
        label.configure(font=(theme.FONT_UI, theme.FONT_SIZE, "bold") if locked else (theme.FONT_UI, theme.FONT_SIZE),
                        foreground="#8a5a00" if locked else "")
        mark = self.pin_mark(key) if build else self.lock_marks.get(key)
        if mark is not None:
            mark.configure(foreground=self.PIN_ON if locked else self.PIN_OFF)

    def set_locks(self, keys) -> None:
        """Adopt a lock set (e.g. loaded from disk) and repaint.

        Only the keys that belong to *this* tab are kept: every form holding the union
        would re-add the other tabs' keys on the next merge, so a released lock came back.
        """
        self.locks = {str(k) for k in (keys or ()) if str(k) in self.lock_vars}
        for key, var in self.lock_vars.items():
            var.set(key in self.locks)
        # repaint what exists (and build a mark only for a row that is actually locked):
        # walking every row with build=True would create 118 marks on a lock-file load
        for key in self.labels:
            if key in self.locks:
                self._paint_lock(key)
            elif key in self.lock_marks:
                self._paint_lock(key, build=False)

    def lock_text(self) -> dict[str, str]:
        """Raw text of every locked field, exactly as shown in the widgets."""
        out: dict[str, str] = {}
        for key in self.locks:
            widget = self.widgets.get(key)
            if widget is None:
                continue
            field = F.FIELDS_BY_KEY.get(key)
            if field is not None and field.kind == "multiline":
                out[key] = widget.get("1.0", "end-1c")
            else:
                var = self.vars.get(key)
                out[key] = var.get() if var is not None else ""
        return out

    def set_text(self, values: dict[str, str]) -> None:
        """Write raw widget strings back (used to restore locked values)."""
        for key, raw in values.items():
            widget = self.widgets.get(key)
            if widget is None:
                continue
            field = F.FIELDS_BY_KEY.get(key)
            if field is not None and field.kind == "multiline":
                widget.delete("1.0", "end")
                widget.insert("1.0", "" if raw is None else str(raw))
                continue
            var = self.vars.get(key)
            if var is not None:
                var.set("" if raw is None else str(raw))

    def _make(self, field: F.Field) -> tk.Widget:
        value = F.get_value(self.job, field.key, self.session)
        key = field.key
        if field.kind == "bool":
            var = tk.BooleanVar(value=bool(value))
            widget = ttk.Checkbutton(self, variable=var,
                                     command=lambda: self.on_change(key))
        elif field.kind == "enum":
            var = tk.StringVar(value="" if value is None else str(value))
            widget = ttk.Combobox(self, textvariable=var, state="readonly",
                                  values=[str(c) for c in field.choices])
            var.trace_add("write", lambda *_: self.on_change(key))
        elif field.kind == "multiline":
            widget = tk.Text(self, height=9, wrap="none", undo=True)
            widget.insert("1.0", "" if value is None else str(value))
            widget.bind("<KeyRelease>", lambda _e: self.on_change(key))
            self.vars[key] = None            # type: ignore[assignment]
            self.widgets[key] = widget
            return widget
        elif field.kind == "path":
            holder = ttk.Frame(self)
            var = tk.StringVar(value="" if value is None else str(value))
            entry = ttk.Entry(holder, textvariable=var)
            entry.pack(side="left", fill="x", expand=True)
            ttk.Button(holder, text="…", width=3,
                       command=lambda: self._browse(key)).pack(side="left")
            var.trace_add("write", lambda *_: self.on_change(key))
            self.vars[key] = var
            self.widgets[key] = holder
            return holder
        elif field.kind == "slider":
            holder = ttk.Frame(self)
            var = tk.StringVar(value="" if value is None else str(value))
            scale_var = tk.DoubleVar(value=self._rest_value(field, value))
            scale = ttk.Scale(holder, from_=field.lo, to=field.hi, variable=scale_var,
                              orient="horizontal", length=80)
            scale.pack(side="left", fill="x", expand=True)
            ttk.Entry(holder, textvariable=var, width=5).pack(side="left", padx=(3, 0))
            reset = ttk.Button(holder, text="↺", width=2, style="Lock.TButton",
                               command=lambda k=key: self.clear_key(k))
            reset.pack(side="left", padx=(2, 0))
            # the value in force, visible without hovering: the box is empty by design.
            # A fixed 8 characters, and only the first number of a multi-value box —
            # "0.3364mm 0.5886mm" as a natural-width label made the row request more than
            # the pane has, which squeezed the slider down to its 100 px minimum.
            readout = ttk.Label(holder, text="", style="Hint.TLabel", width=6, anchor="e")
            readout.pack(side="left", padx=(4, 0))
            # A ttk.Scale keeps the length it was born with, so the form tells it how wide the
            # row is — from the *pane's* canvas, never from this row (its width is the sum of
            # its children, and sizing the scale from it is a feedback loop that grows 1 px per
            # idle pass and makes update_idletasks() never return).  See _bind_slider_fit and
            # docs/TK-IDLE-LOOP.md.
            self.values[key] = readout
            scale.configure(command=lambda raw, k=key: self._scale_moved(k, raw))

            def slider_changed(*_a, k=key):
                self._entry_changed(k)
                self.on_change(k)

            var.trace_add("write", slider_changed)
            self.scale_vars[key] = scale_var
            self.scales[key] = scale
            self.resets[key] = reset
            self.vars[key] = var
            self.widgets[key] = holder
            return holder
        elif field.kind == "color":
            holder = ttk.Frame(self)
            var = tk.StringVar(value="" if value is None else str(value))
            ttk.Entry(holder, textvariable=var, width=12).pack(
                side="left", fill="x", expand=True)
            swatch = tk.Label(holder, width=2, relief="solid", borderwidth=1,
                              background=self.swatch_colour(str(var.get())))
            swatch.pack(side="left", padx=(3, 0))
            ttk.Button(holder, text="…", width=2,
                       command=lambda k=key, v=var: self.pick_colour(k, v)).pack(
                side="left", padx=(2, 0))
            ttk.Button(holder, text="✕", width=2, style="Lock.TButton",
                       command=lambda k=key: self.clear_key(k)).pack(side="left", padx=(2, 0))

            def colour_changed(*_a, k=key, sw=swatch, v=var):
                sw.configure(background=self.swatch_colour(str(v.get())))
                self.on_change(k)

            var.trace_add("write", colour_changed)
            self.swatches[key] = swatch
            self.vars[key] = var
            self.widgets[key] = holder
            return holder
        elif key in self.FONT_KEYS and self.on_font_pick:
            holder = ttk.Frame(self)
            var = tk.StringVar(value="" if value is None else str(value))
            ttk.Entry(holder, textvariable=var).pack(side="left", fill="x", expand=True)
            ttk.Button(holder, text="Aa…", width=4,
                       command=lambda: self.on_font_pick(key)).pack(side="left", padx=(2, 0))
            var.trace_add("write", lambda *_: self.on_change(key))
            self.vars[key] = var
            self.widgets[key] = holder
            return holder
        else:
            var = tk.StringVar(value="" if value is None else str(value))
            widget = ttk.Entry(self, textvariable=var)
            var.trace_add("write", lambda *_: self.on_change(key))
        self.vars[key] = var
        self.widgets[key] = widget
        return widget

    def _browse(self, key: str) -> None:
        from tkinter import filedialog
        if "font_dir" in key or "style_dir" in key or "output_dir" in key:
            chosen = filedialog.askdirectory(title="Choose folder")
        else:
            chosen = filedialog.askopenfilename(
                title="Choose file",
                filetypes=[("Markdown", "*.md *.markdown"), ("All", "*.*")])
        if chosen:
            self.vars[key].set(chosen)

    # ------------------------------------------------------- sliders & colours
    @staticmethod
    def _first_number(text) -> float | None:
        match = re.search(r"-?\d+(?:[.,]\d+)?", str(text or ""))
        if not match:
            return None
        try:
            return float(match.group(0).replace(",", "."))
        except ValueError:
            return None

    @staticmethod
    def _quantise(field: F.Field, raw) -> float:
        """Snap a slider position to its step and keep it inside the range."""
        value = FormGrid._first_number(raw)
        if value is None:
            value = field.default
        step = field.step or 1.0
        value = field.lo + round((value - field.lo) / step) * step
        return round(max(field.lo, min(field.hi, value)), 6)

    @staticmethod
    def _num_text(value, field: F.Field | None = None) -> str:
        """The number as the box should show it: the step decides the decimals."""
        decimals = 0
        if field is not None and field.step:
            text = f"{float(field.step):.6f}".rstrip("0")
            decimals = len(text.split(".")[1]) if "." in text else 0
        return f"{float(value):.{decimals}f}" if decimals else f"{int(round(float(value)))}"

    def _rest_value(self, field: F.Field, value) -> float:
        """Where the slider sits while the box is empty: the value actually in force."""
        raw = "" if value is None else str(value).strip()
        number = self._first_number(raw) if raw else None
        if number is None:
            number = self._first_number(self.effective.get(field.key, ""))
        if number is None:
            number = field.default
        return max(field.lo, min(field.hi, number))

    def _set_scale(self, key: str, value: float) -> None:
        """Move a slider without echoing back into the entry."""
        scale_var = self.scale_vars.get(key)
        if scale_var is None:
            return
        self._syncing = True
        try:
            scale_var.set(value)
        finally:
            self._syncing = False

    def _scale_moved(self, key: str, raw) -> None:
        """A drag on the range widget: quantise it, then write the number into the box."""
        field = F.FIELDS_BY_KEY.get(key)
        var = self.vars.get(key)
        if field is None or var is None:
            return
        value = self._quantise(field, raw)
        self._set_scale(key, value)              # snap the handle onto the step
        self._syncing = True
        try:
            var.set(self._num_text(value, field))    # the box stays the source of truth
        finally:
            self._syncing = False

    def _entry_changed(self, key: str) -> None:
        """The number box changed: park the slider there (empty → the value in force)."""
        if self._syncing:
            return
        field = F.FIELDS_BY_KEY.get(key)
        if field is None or field.kind != "slider":
            return
        var = self.vars.get(key)
        raw = "" if var is None else var.get()
        try:
            value = parse_entry(field, raw)
        except ValueError:
            return
        self._set_scale(key, self._rest_value(field, value))
        self._repaint_reset(key)

    def show_effective(self, key: str, text: str) -> None:
        """Say what an *unset* row will actually use — the value in force, in grey.

        An empty box means "the style decides", and that is invisible: the same empty box is 18mm
        in one style and 24mm in another.  The note is set off by an arrow so it cannot be read as
        the row's own value, and the note is dropped the moment the row has a value of its own.
        """
        label = self.effective_labels.get(key)
        if not text:
            if label is not None:
                label.grid_remove()
            return
        if label is None:
            row = self.lock_rows.get(key, 0)
            label = ttk.Label(self, style="Hint.TLabel")
            label.grid(row=row, column=4, sticky="e", padx=(4, 5), pady=(1, 0))
            self.effective_labels[key] = label
            # the row layout is captured once, before the first filter, so a note built later has
            # to join it or it would stay behind while its row moves
            cached = getattr(self, "_row_layout", None)
            if cached is not None:
                cached.setdefault(key, []).append((label, {"row": row, "column": 4,
                                                           "columnspan": 1, "sticky": "e",
                                                           "padx": (4, 5), "pady": (1, 0)}))
        label.configure(text=f"→ {text}")

    def _repaint_reset(self, key: str) -> None:
        """Name the value in force: in the tooltip always, in the row while the box is empty.

        The tooltip carries the sentence, because that is where the help text lives now;
        the small grey readout beside the ↺ button carries the number, so "empty means the
        style decides" is visible without hovering.
        """
        field = F.FIELDS_BY_KEY.get(key)
        if field is None or key not in self.vars:
            return
        value = self.effective.get(key, "")
        var = self.vars.get(key)
        overridden = bool(str("" if var is None else var.get() or "").strip())
        if value and overridden:
            self.hints[key] = f"{field.help}  →  overridden (↺ back to {value})"
        elif value:
            self.hints[key] = f"{field.help}  →  in force: {value}"
        else:
            self.hints[key] = field.help
        readout = self.values.get(key)
        if readout is not None:
            # one number, not "0.3364mm 0.5886mm": the tooltip carries the whole value
            short = value.split()[0] if value else ""
            readout.configure(text="" if overridden else short)

    def clear_key(self, key: str) -> None:
        """Back to the style's value — the box goes empty again."""
        var = self.vars.get(key)
        if var is not None:
            var.set("")
        self._entry_changed(key)
        self._repaint_reset(key)

    def set_effective(self, values: dict) -> None:
        """Adopt the values actually in force (the app reads them from the CSS variables).

        The box itself stays empty — writing the number in would silently turn "the style's
        value" into an override.  Instead the slider rests at it, the hint names it and ↺
        goes back to it.
        """
        for key, text in (values or {}).items():
            field = F.FIELDS_BY_KEY.get(key)
            if field is None:
                continue
            if field.kind != "slider":
                # Not a slider, so there is nothing to park: the box keeps its (empty) value and
                # the grey note beside the row is the only place the *unset* value can be read.
                var = self.vars.get(key)
                unset = var is not None and not str(var.get() or "").strip()
                self.show_effective(key, str(text) if unset else "")
                continue
            if key not in self.vars:         # another section owns this field
                continue
            self.effective[key] = str(text)
            self._repaint_reset(key)
            var = self.vars.get(key)
            if not str("" if var is None else var.get() or "").strip():
                self._set_scale(key, self._rest_value(field, None))

    def swatch_colour(self, text: str) -> str:
        """A colour Tk accepts, for the little swatch (empty or unparsable → neutral)."""
        raw = str(text or "").strip()
        if not raw:
            return self.EMPTY_SWATCH
        candidate = f"#{raw}" if re.fullmatch(r"[0-9a-fA-F]{3,8}", raw) else raw
        try:
            self.winfo_rgb(candidate)             # Tk validates the colour for us
        except tk.TclError:
            return self.EMPTY_SWATCH
        return candidate

    def pick_colour(self, key: str, var: tk.StringVar) -> None:
        """Open the system colour chooser for a colour field."""
        from tkinter import colorchooser
        _rgb, chosen = colorchooser.askcolor(color=self.swatch_colour(str(var.get())),
                                             parent=self, title=f"Choose a colour ({key})")
        if chosen:
            var.set(chosen)

    @staticmethod
    def _noop(_event):
        return None

    def read(self) -> None:
        """Copy every widget value into the job."""
        for field in self._fields:
            key = field.key
            widget = self.widgets[key]
            if field.kind == "multiline":
                raw = widget.get("1.0", "end-1c")
            else:
                raw = self.vars[key].get()
            if key == "sheet.pages_per_sheet_preview" and self.session is not None:
                # A plan refresh must preserve the source of a measured page count.
                if str(raw) == str(self.session.preview_pages):
                    continue
                if not raw:
                    self.session.note_pages(8, "estimated")
                    self.session.pages_fingerprint = None
                    continue
            F.set_value(self.job, key, parse_entry(field, raw), self.session)

    def bind_job(self, job) -> None:
        """Follow the app when it swaps in a new Job (preset load, job load, mode change).

        Without this a form keeps writing into the *old* job object, so a loaded
        preset appears to be applied while the widgets still hold the old values.
        """
        self.job = job
        self.refresh()

    def refresh(self) -> None:
        """Refresh controls without generating an undo event for each field."""
        self._refreshing = True
        try:
            self._refresh_fields()
        finally:
            self._refreshing = False

    def _refresh_fields(self):
        for field in self._fields:
            value = F.get_value(self.job, field.key, self.session)
            if field.kind == "multiline":
                widget = self.widgets[field.key]
                widget.delete("1.0", "end")
                widget.insert("1.0", "" if value is None else str(value))
            else:
                self.vars[field.key].set("" if value is None else str(value))
