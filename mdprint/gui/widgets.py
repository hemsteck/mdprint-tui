"""Reusable Tk widgets for the mdprint GUI: scroll frames, form grid, sheet map, PDF preview."""
from __future__ import annotations

import re
import tkinter as tk
from collections import OrderedDict
from pathlib import Path
from tkinter import ttk

from .. import impose, overlay
from ..spec import MODE_PRESETS
from ..tui import fields as F
from . import theme

#: Canvas *items* keep the colours they were drawn with — the theme walk reaches widget
#: options, not `create_text` fills.  So the few canvas surfaces pick their ink from the
#: window's theme themselves, the way SheetMap.COLORS does.  The old literals
#: (#bbbbbb / #cfcfcf / #dddddd) measured 1.0–1.4:1 against the light canvas, i.e. invisible
#: text: that is the "style presets are not readable" report.  9pt text wants 4.5:1.
CANVAS_INK = {"light": "#3a3f47", "dark": "#c9d1d9"}
CANVAS_INK_DIM = {"light": "#5a5768", "dark": "#8b93a0"}
#: the note printed *over* a rendered sample sits on paper, which is light in both themes
CARD_NOTE_INK = "#3a3f47"


def canvas_ink(widget, dim: bool = False) -> str:
    """A readable canvas text colour for the widget's current theme."""
    try:
        dark = str(getattr(widget.winfo_toplevel(), "_mdp_theme", "light")) == "dark"
    except tk.TclError:
        dark = False
    return (CANVAS_INK_DIM if dim else CANVAS_INK)["dark" if dark else "light"]


def contrast_ratio(fg: str, bg: str) -> float:
    """WCAG contrast between two #rrggbb colours (used by the readability test).

    The arithmetic lives in `mdprint.colour`, where the highlighter and the styles can use
    the same answer; this is the GUI's name for it.
    """
    from ..colour import contrast_ratio as ratio
    return ratio(fg, bg)

#: labels for the overlay levels; the token is what the job/PDF carries
LEVEL_TEXT = {
    "off": "off",
    "area": "Margins",
    "area+columns": "Margins + columns",
    "area+columns+cells": "Margins + columns + cells",
    "all": "everything + mm rulers",
}
LEVEL_TOKEN = {label: token for token, label in LEVEL_TEXT.items()}


def _pad_values(value) -> list[int]:
    """The pixel numbers in a Tk padx/pady option ('0 4', '(3, 0)', (4, 5)) as ints."""
    try:
        return [int(part) for part in re.findall(r"-?\d+", str(value))]
    except ValueError:
        return []


def _scroll_ancestor(widget: tk.Misc) -> "ScrollFrame | None":
    """The nearest `ScrollFrame` above `widget`, if this form lives in one.

    A slider row must size itself from the pane's width, and inside a ScrollFrame that is the
    canvas's width.  The row's own width is the sum of its children, so reading it back is a
    feedback loop (docs/TK-IDLE-LOOP.md); the canvas does not move when a row's content does.
    """
    node = getattr(widget, "master", None)
    while node is not None:
        if isinstance(node, ScrollFrame):
            return node
        node = getattr(node, "master", None)
    return None


class ScrollFrame(ttk.Frame):
    """A vertically scrollable frame that sizes itself to its content.

    The wheel works anywhere over the pane (Enter/Leave route the binding), scrolls a
    fixed-sized step and Shift+wheel scrolls sideways, so a sidebar full of option rows
    is usable without hunting for the scrollbar.  `width` is the pane's *initial* width
    request — a PanedWindow sizes panes from what they ask for, so a sidebar that must
    hold a slider row (label + range + box + buttons) has to ask for the room.
    """

    WHEEL_STEP = 18            # px per wheel unit

    def __init__(self, master, width: int | None = None, **kw):
        super().__init__(master, **kw)
        self._scroll_job = None
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0,
                                yscrollincrement=self.WHEEL_STEP,
                                xscrollincrement=self.WHEEL_STEP,
                                **({"width": int(width)} if width else {}))
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="right", fill="y", padx=(1, 1))
        self.inner.bind("<Configure>", self._on_inner)
        self.canvas.bind("<Configure>", self._on_canvas)
        for widget in (self.canvas, self.inner):
            widget.bind("<MouseWheel>", self._on_wheel)
        self.bind("<Enter>", self._grab_wheel)
        self.bind("<Leave>", self._release_wheel)

    def _grab_wheel(self, _event=None):
        self.canvas.bind_all("<MouseWheel>", self._on_wheel)
        self.canvas.bind_all("<Shift-MouseWheel>", self._on_wheel_h)

    def _release_wheel(self, _event=None):
        for seq in ("<MouseWheel>", "<Shift-MouseWheel>"):
            try:
                self.canvas.unbind_all(seq)
            except tk.TclError:
                pass        # Tk teardown: the widget is already gone

    def _on_inner(self, _event=None):
        """Coalesce the scrollregion update — on a short timer, not on `after_idle`.

        `after_idle` puts the sync in the same idle cycle as the `<Configure>` events that cause
        it, so any widget that resizes as a side effect of its own layout (a wrapping label, a
        slider row) re-arms it forever: measured 2103 re-arms, the window at 100% of one core and
        `update()`/`update_idletasks()` never returning — which is what stalled this project's GUI
        tests.  A few milliseconds later the geometry has settled, the sync runs once, and the
        idle cycle is never starved.  (The original measurement still holds: one update per edit
        instead of one per row, ~0.81 s against ~1.16 s on the 112-row option table.)
        """
        if self._scroll_job is None:
            self._scroll_job = self.after(30, self._sync_scrollregion)

    def _sync_scrollregion(self):
        """Apply the scrollregion, but only when it actually changed.

        Setting it unconditionally makes the geometry pass it triggers re-arm this same idle
        callback — and an idle callback that always re-arms never lets `update()` return, so the
        window spun at 100% of a core and any in-process `update()` (a test, a script) hung
        forever.  The last applied value is the guard that ends the cascade.
        """
        self._scroll_job = None
        if self.canvas.winfo_exists():
            bbox = self.canvas.bbox("all")
            if bbox != getattr(self, "_last_scrollregion", "unset"):
                self._last_scrollregion = bbox
                self.canvas.configure(scrollregion=bbox)

    def destroy(self):
        if self._scroll_job is not None:
            try:
                self.after_cancel(self._scroll_job)
            except tk.TclError:
                pass        # Tk teardown: the widget is already gone
            self._scroll_job = None
        super().destroy()

    def _on_canvas(self, event):
        """Give the inner frame the canvas's width — but only when it really differs.

        Setting it unconditionally *is* the feedback loop: the width change re-lays the rows out,
        the row layout fires `<Configure>` again, `_on_inner` re-arms, and round it goes.  Measured
        under the tests' environment: 1696 idle re-arms before the probe gave up, the window at
        100% of a core, and `update()`/`update_idletasks()` never returning.  Comparing first ends
        the cascade after one pass.
        """
        if event.width != getattr(self, "_inner_width", None):
            self._inner_width = event.width
            self.canvas.itemconfigure(self._window, width=event.width)

    def _on_wheel(self, event):
        self.canvas.yview_scroll(int(-event.delta / 40), "units")
        return "break"

    def _on_wheel_h(self, event):
        self.canvas.xview_scroll(int(-event.delta / 40), "units")
        return "break"


class Tooltip:
    """A small help bubble for a widget — Tk has no built-in one.

    Hints used to be a permanent grey line under every option row, which doubled the
    height of a 112-field sidebar; they are now shown on hover only.  Attach one to the
    row's label *and* its control, and keep the text on the form (`FormGrid.hints`) so a
    tooltip that opens later shows the current value-in-force note, not a stale one.
    """

    DELAY_MS = 420

    def __init__(self, widget, text_source, wraplength: int = 300):
        self.widget = widget
        self.text_source = text_source        # str or callable
        self.wraplength = wraplength
        self.window: tk.Toplevel | None = None
        self._job = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    # ------------------------------------------------------------------ plumbing
    def text(self) -> str:
        source = self.text_source
        return str(source() if callable(source) else source or "")

    def _schedule(self, _event=None):
        self._cancel()
        if self.text():
            self._job = self.widget.after(self.DELAY_MS, self._show)

    def _cancel(self):
        if self._job is not None:
            try:
                self.widget.after_cancel(self._job)
            except tk.TclError:
                pass        # Tk teardown: the widget is already gone
            self._job = None

    def _hide(self, _event=None):
        self._cancel()
        if self.window is not None:
            window, self.window = self.window, None
            try:
                window.destroy()
            except tk.TclError:
                pass        # Tk teardown: the widget is already gone

    def _show(self):
        self._job = None
        text = self.text()
        if not text or self.window is not None:
            return
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        except tk.TclError:
            return
        window = tk.Toplevel(self.widget)
        window.wm_overrideredirect(True)
        window.attributes("-topmost", True)
        label = tk.Label(window, text=text, justify="left", wraplength=self.wraplength,
                         background="#ffffe0", foreground="#1a1a1a",
                         relief="solid", borderwidth=1, font=(theme.FONT_UI, theme.FONT_SIZE),
                         padx=5, pady=3)
        label.pack()
        # keep it on screen: a tooltip that opens off the right edge is not a tooltip
        window.update_idletasks()
        width, height = window.winfo_reqwidth(), window.winfo_reqheight()
        screen_w = window.winfo_screenwidth()
        if x + width > screen_w - 8:
            x = max(8, screen_w - width - 8)
        if y + height > window.winfo_screenheight() - 8:
            y = max(8, y - height - self.widget.winfo_height() - 8)
        window.wm_geometry(f"+{int(x)}+{int(y)}")
        self.window = window


class FormGrid(ttk.Frame):
    """Builds one option tab from the shared field table.

    Widget type per field kind; every change calls `on_change(key)` once (the
    caller debounces).  Values are read/written through the same
    ``fields.get_value``/``set_value`` helpers the TUI uses, so both front ends
    expose exactly the same option surface.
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
                 on_lock=None, on_font_pick=None, **kw):
        super().__init__(master, **kw)
        self.on_font_pick = on_font_pick
        self.job = job
        self.on_change = on_change or (lambda key: None)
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
        row = 0
        for field in F.fields_of_tab(tab):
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
            self._make_lock(field.key, row)
            self._add_tooltips(field.key, label, widget)
            row += 1
        self.locks = {key for key in self.locks if key in self.lock_vars}
        if self.locks:                 # nothing pinned? skip 112 configure calls
            for key in self.labels:
                self._paint_lock(key)
        self._bind_slider_fit()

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
        value = F.get_value(self.job, field.key)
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
        self._set_scale(key, self._rest_value(field, "" if var is None else var.get()))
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
        for field in F.FIELDS:
            key = field.key
            if key not in self.widgets:
                continue
            widget = self.widgets[key]
            if field.kind == "multiline":
                raw = widget.get("1.0", "end-1c")
            else:
                raw = self.vars[key].get()
            F.set_value(self.job, key, raw)

    def bind_job(self, job) -> None:
        """Follow the app when it swaps in a new Job (preset load, job load, mode change).

        Without this a form keeps writing into the *old* job object, so a loaded
        preset appears to be applied while the widgets still hold the old values.
        """
        self.job = job
        self.refresh()

    def refresh(self) -> None:
        """Push job values back into the widgets (used after loading a job)."""
        for field in F.FIELDS:
            if field.key not in self.widgets:
                continue
            value = F.get_value(self.job, field.key)
            if field.kind == "multiline":
                widget = self.widgets[field.key]
                widget.delete("1.0", "end")
                widget.insert("1.0", "" if value is None else str(value))
            else:
                self.vars[field.key].set("" if value is None else str(value))


class PresetStrip(ttk.Frame):
    """A 'From preset:' picker at the top of a print-set-up tab.

    Selecting a name applies it (the caller does the work); `mark()` shows the applied
    preset and a '· modified' hint once the fields drift from it.
    """

    def __init__(self, master, on_pick=None, **kw):
        super().__init__(master, **kw)
        self.on_pick = on_pick
        self.names: list[str] = []
        ttk.Label(self, text="From preset:").pack(side="left")
        self.cmb = ttk.Combobox(self, state="readonly", width=30)
        self.cmb.pack(side="left", padx=(6, 4))
        self.cmb.bind("<<ComboboxSelected>>", lambda _e: self._picked())
        self.lbl = ttk.Label(self, text="", style="Hint.TLabel")
        self.lbl.pack(side="left")

    def set_presets(self, names: list[str]) -> None:
        self.names = list(names)
        self.cmb.configure(values=self.names)
        if self.cmb.get() not in self.names:
            self.cmb.set(self.names[0] if self.names else "")

    def mark(self, name: str | None, modified: bool = False) -> None:
        if name and name in self.names:
            self.cmb.set(name)
        self.lbl.configure(text="· modified" if modified else "")

    def mark_modified(self) -> None:
        if self.cmb.get():                      # no badge until a preset is actually shown
            self.lbl.configure(text="· modified")

    def _picked(self) -> None:
        if self.on_pick and self.cmb.get():
            self.on_pick(self.cmb.get())


class SheetMap(tk.Canvas):
    """Draws the imposition: one box per page slot, fold and cut lines included.

    The paper itself stays light in both themes — it stands for a printed sheet — but the
    chrome around it (sheet captions, edges, the tint of an unused slot) follows the window
    theme: dark grey captions on a dark canvas were unreadable.
    """

    COLORS = {"cell": "#ffffff", "blank": "#f2f2f2", "blank_edge": "#dddddd",
              "edge": "#555555", "fold": "#999999", "cut": "#cc4444",
              "text": "#111111", "label": "#444444", "sheet": "#222222"}
    #: the same map for a dark window: paper is muted a little so it does not glare
    DARK_COLORS = {"cell": "#f4f4f6", "blank": "#d9d9de", "blank_edge": "#b9bcc2",
                   "edge": "#7f858e", "fold": "#6c727b", "cut": "#e2667a",
                   "text": "#16181c", "label": "#c9ced6", "sheet": "#b9bec7"}

    def colors(self) -> dict:
        """The palette for the theme the window is in right now."""
        dark = theme.current(self.winfo_toplevel()) == theme.DARK
        return self.DARK_COLORS if dark else self.COLORS

    def __init__(self, master, *, max_sheets: int = 1, **kw):
        kw.setdefault("background", theme.MAP_BG)
        kw.setdefault("highlightthickness", 0)
        super().__init__(master, **kw)
        self.max_sheets = max_sheets
        self.plan = None
        self.bind("<Configure>", lambda _e: self.draw())
        # canvas *items* are not widget options, so a theme switch has to repaint them
        self._mdp_redraw = self.draw

    def set_plan(self, plan) -> None:
        self.plan = plan
        self.draw()

    def draw(self) -> None:
        self.delete("all")
        plan = self.plan
        if plan is None:
            return
        colours = self.colors()
        width = max(80, self.winfo_width())
        height = max(60, self.winfo_height())
        geom = plan.geom
        sheet_ratio = geom.sheet_h_mm / geom.sheet_w_mm
        names = ["Front", "Back", "Page 3", "Page 4"]
        y = 6
        shown = plan.sheets[:max(1, self.max_sheets)]
        for sheet in shown:
            faces = sheet.faces
            per_face = width / max(1, len(faces))
            box_w = max(40, per_face - 14)
            box_h = min(box_w * sheet_ratio, (height - 30) / max(1, len(shown)))
            if box_h < 24:
                box_h = 24
            x = 7
            self.create_text(8, y, anchor="nw", fill=colours["label"],
                             text=f"Sheet {sheet.index + 1}   "
                                  f"{geom.cols}x{geom.rows} per printed page",
                             font=(theme.FONT_UI, theme.FONT_SIZE, "bold"))
            y += 16
            for fi, face in enumerate(faces):
                self.create_rectangle(x, y, x + box_w, y + box_h,
                                      outline=colours["sheet"])
                cw, ch = box_w / max(1, geom.cols), box_h / max(1, geom.rows)
                for r, line in enumerate(face):
                    for c, page in enumerate(line):
                        x0, y0 = x + c * cw, y + r * ch
                        blank = page is None
                        self.create_rectangle(
                            x0, y0, x0 + cw, y0 + ch,
                            fill=colours["blank"] if blank else colours["cell"],
                            outline=colours["edge"] if not blank else colours["blank_edge"])
                        if not blank:
                            size = max(7, min(13, int(ch * 0.4)))
                            self.create_text(x0 + cw / 2, y0 + ch / 2, text=str(page),
                                             fill=colours["text"],
                                             font=(theme.FONT_UI, size, "bold"))
                # guides in sheet fractions
                for item in plan.fold_lines:
                    colour = colours["fold"]
                    if item["orientation"] == "v":
                        gx = x + box_w * float(item["at"])
                        self.create_line(gx, y, gx, y + box_h, fill=colour, dash=(3, 2))
                    else:
                        gy = y + box_h * float(item["at"])
                        self.create_line(x, gy, x + box_w, gy, fill=colour, dash=(3, 2))
                for item in plan.cut_lines:
                    if item["orientation"] == "h":
                        gy = y + box_h * float(item["at"])
                        self.create_line(x + box_w * float(item.get("start", 0.0)), gy,
                                         x + box_w * float(item.get("end", 1.0)), gy,
                                         fill=colours["cut"], width=2)
                    else:
                        gx = x + box_w * float(item["at"])
                        self.create_line(gx, y + box_h * float(item.get("start", 0.0)),
                                         gx, y + box_h * float(item.get("end", 1.0)),
                                         fill=colours["cut"], width=2)
                self.create_text(x + 4, y + box_h + 9, anchor="w",
                                 text=names[fi] if fi < len(names) else f"Page {fi + 1}",
                                 fill=colours["label"], font=(theme.FONT_UI, theme.FONT_SIZE))
                x += per_face
            y += box_h + 30
        if len(plan.sheets) > len(shown):
            self.create_text(8, y, anchor="nw", fill=colours["label"],
                             text=f"… {len(plan.sheets) - len(shown)} more sheets",
                             font=(theme.FONT_UI, theme.FONT_SIZE))


class PdfPreview(ttk.Frame):
    """Shows rendered pages (PyMuPDF → PNG → Tk): fitted, zoomed, spread, with guides.

    Modes: `Anpassen` (page inside a centred square), `Breite` (fills the pane's width,
    scrolls vertically) and fixed magnifications (96 × factor dpi, real size on screen).
    Zoomed or width-fitted the canvas scrolls and can be dragged (wheel scrolls,
    Shift+wheel sideways, Ctrl+wheel zooms, left/middle-drag pans).  `2 Seiten
    nebeneinander` draws consecutive pages side by side; `Hilfslinien` overlays the type
    area (margins) and the column rules so text blocks can be judged precisely.
    """

    ZOOM_CHOICES = ("Fit", "Width", "50 %", "75 %", "100 %", "125 %", "150 %",
                    "200 %", "300 %", "Real (4K 27″)")

    #: raster dpi is quantised to this step: without it a resize drag produces a fresh raster
    #: (and a fresh cache file) for every pixel of width, and nothing is ever reused
    DPI_STEP = 12
    #: decoded page images kept in memory — zooming and paging back and forth stays instant,
    #: and Tk does not re-read the PNG from disk for a view it has already drawn
    IMAGE_CACHE = 6

    def __init__(self, master, scratch: Path, on_pdf_guides=None, on_sample=None,
                 on_print=None, sample_mode: bool = False, **kw):
        super().__init__(master, **kw)
        self.scratch = scratch
        self.on_pdf_guides = on_pdf_guides
        self.on_sample = on_sample
        self.on_print = on_print
        # a type sample has exactly one source and no imposition, so it hides the source
        # radio and the "into PDF" level — it is a detached window of its own
        self.sample_mode = sample_mode
        self.pages: list[Path] = []
        self.index = 0
        self.pdf: Path | None = None
        self.print_pdf: Path | None = None
        self.reader_pdf: Path | None = None
        self.page_count = 0
        self.geom = None
        self.gap_mm = 0.0
        self.rotations: dict = {}
        self.plan = None
        self._photos: list[tk.PhotoImage] = []
        self._photo = None
        self._last_size = (0, 0)
        self._resize_job = None
        self._drag_from = None
        self._view = (0.5, 0.5)                 # preserved across re-renders
        self._images: "OrderedDict[str, tk.PhotoImage]" = OrderedDict()
        self._last_dpi = 0
        self._prefetch_job = None
        #: the real document length, independent of the loaded scope: the navigator's total
        #: (the pane shows one page at a time, but the number must reach the whole document)
        self.doc_pages = 0
        #: search: the hits of the current query (page index, rect in PDF points), which one
        #: is current, and whether the bar is up — drawn on the canvas by `_render_current`
        self._hits: list[tuple[int, tuple[float, float, float, float]]] = []
        self._hit_index = -1
        #: 0-based pages that differ from the previous build of the same input (see
        #: `set_changed_pages`), and the PDF they belong to
        self._changed_pages: set[int] = set()
        self._changed_source: Path | None = None

        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Button(bar, text="◀", width=3,
                   command=self.page_back).pack(side="left")
        # ---- page navigator: `page / total`, with an entry that jumps on Enter.  It pages
        # the whole document even while the pane holds one page in view.
        self.var_page = tk.StringVar(value="")
        self.nav_entry = ttk.Entry(bar, textvariable=self.var_page, width=4, justify="center")
        self.nav_entry.pack(side="left", padx=(4, 1))
        self.nav_entry.bind("<Return>", self._nav_jump)
        self.nav_entry.configure(state="disabled")
        self.label_pages = ttk.Label(bar, text="/ –")
        self.label_pages.pack(side="left")
        self.label_info = ttk.Label(bar, text="no preview")
        self.label_info.pack(side="left", padx=6)
        ttk.Button(bar, text="▶", width=3,
                   command=self.page_forward).pack(side="left")
        ttk.Button(bar, text="1:1", width=4,
                   command=lambda: self.set_zoom("100 %")).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="−", width=2, command=self.zoom_out).pack(side="left")
        self.var_zoom = tk.StringVar(value="Fit")
        combo = ttk.Combobox(bar, textvariable=self.var_zoom, state="readonly", width=9,
                             values=self.ZOOM_CHOICES)
        combo.pack(side="left", padx=2)
        combo.bind("<<ComboboxSelected>>", lambda _e: self.set_zoom(self.var_zoom.get()))
        ttk.Button(bar, text="+", width=2, command=self.zoom_in).pack(side="left")
        ttk.Button(bar, text="Fit",
                   command=lambda: self.set_zoom("Fit")).pack(side="left", padx=2)
        ttk.Button(bar, text="Width",
                   command=lambda: self.set_zoom("Width")).pack(side="left", padx=(0, 8))
        self.var_source = tk.StringVar(value="print")
        # Sheet is the default and the first choice: it is what goes on paper, and it is the
        # PDF a build always leaves behind.  Reading pages only exists after a build wrote it,
        # and the 1:1 type sample lives in its own window now.  A sample pane has a single
        # source, so it shows no switch at all.
        if not self.sample_mode:
            ttk.Radiobutton(bar, text="Sheet", value="print", variable=self.var_source,
                            command=self._source_changed).pack(side="right", padx=(0, 2))
            ttk.Radiobutton(bar, text="Reading pages", value="reader", variable=self.var_source,
                            command=self._source_changed).pack(side="right", padx=2)
            # print straight from the preview — always the imposed sheet, never the reading copy
            self.btn_print = ttk.Button(bar, text="Print", width=7,
                                        command=self._request_print)
            self.btn_print.pack(side="right", padx=(0, 8))

        bar2 = ttk.Frame(self)
        bar2.pack(fill="x")
        self.var_spread = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar2, text="two pages side by side", variable=self.var_spread,
                        command=self._render_current).pack(side="left")
        # the pane shows the page in view; the whole document is opt-in (each further
        # page is another raster, and the reading-order PDF can run to hundreds)
        self.var_all_pages = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar2, text="all pages", variable=self.var_all_pages,
                        command=self._pages_scope_changed).pack(side="left", padx=8)
        self.var_guides = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar2, text="Guides (type area)",
                        variable=self.var_guides,
                        command=self._render_current).pack(side="left", padx=8)
        if not self.sample_mode:
            ttk.Label(bar2, text="into PDF:", style="Hint.TLabel").pack(side="left", padx=(8, 2))
            self.var_pdf_guides = tk.StringVar(value=LEVEL_TEXT["off"])
            self.cmb_pdf_guides = ttk.Combobox(bar2, textvariable=self.var_pdf_guides,
                                               state="readonly", width=27,
                                               values=[LEVEL_TEXT[name]
                                                       for name in overlay.OVERLAY_CHOICES])
            self.cmb_pdf_guides.pack(side="left")
            self.cmb_pdf_guides.bind("<<ComboboxSelected>>",
                                     lambda _e: self._pdf_guides_toggled())
            self.label_guides = ttk.Label(bar2, text="", style="Hint.TLabel")
            self.label_guides.pack(side="left")

        # ---- what is really on screen.  A type sample is not a proof of the imposed sheet,
        # and trusting one as a proof prints the wrong thing, so this is a visible label.
        self.var_source_label = tk.StringVar(value="")
        self.label_source = ttk.Label(self, textvariable=self.var_source_label,
                                      anchor="w", padding=(6, 2))
        self.label_source.configure(font=(theme.FONT_UI, theme.FONT_SIZE, "bold"))
        self.label_source.pack(fill="x")

        # ---- search inside the rendered pages (Ctrl+F).  It hides until asked for; Enter
        # steps to the next hit, Escape clears the highlight and puts the bar away.
        self.search_bar = ttk.Frame(self)
        ttk.Label(self.search_bar, text="Find", style="Hint.TLabel").pack(side="left",
                                                                          padx=(4, 3))
        self.var_search = tk.StringVar(value="")
        self.entry_search = ttk.Entry(self.search_bar, textvariable=self.var_search, width=24)
        self.entry_search.pack(side="left")
        self.entry_search.bind("<Return>", lambda _e: self.search_next(1))
        self.entry_search.bind("<Shift-Return>", lambda _e: self.search_next(-1))
        self.entry_search.bind("<Escape>", lambda _e: self.close_search())
        ttk.Button(self.search_bar, text="Next", width=5,
                   command=lambda: self.search_next(1)).pack(side="left", padx=(4, 0))
        ttk.Button(self.search_bar, text="Prev", width=5,
                   command=lambda: self.search_next(-1)).pack(side="left", padx=(2, 0))
        ttk.Button(self.search_bar, text="✕", width=3,
                   command=self.close_search).pack(side="left", padx=(4, 0))
        self.label_search = ttk.Label(self.search_bar, text="", style="Hint.TLabel")
        self.label_search.pack(side="left", padx=6)

        self.canvas = tk.Canvas(self, background=theme.WELL_BG, highlightthickness=0,
                                height=430, width=430)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.focus_set()
        for seq, handler in (("<MouseWheel>", self._on_wheel),
                             ("<Shift-MouseWheel>", self._on_wheel),
                             ("<Control-MouseWheel>", self._on_ctrl_wheel),
                             ("<ButtonPress-1>", self._on_press),
                             ("<B1-Motion>", self._on_drag),
                             ("<ButtonRelease-1>", lambda _e: self._end_drag()),
                             ("<ButtonPress-2>", self._on_press),
                             ("<B2-Motion>", self._on_drag),
                             ("<ButtonRelease-2>", lambda _e: self._end_drag()),
                             ("<Left>", lambda _e: (self.step(-1), "break")),
                             ("<Right>", lambda _e: (self.step(1), "break")),
                             ("<Prior>", lambda _e: (self.page_back(), "break")),
                             ("<Next>", lambda _e: (self.page_forward(), "break")),
                             ("<Home>", lambda _e: (self.page_first(), "break")),
                             ("<End>", lambda _e: (self.page_last(), "break")),
                             ("<Control-f>", lambda _e: (self.open_search(), "break")),
                             ("<Control-F>", lambda _e: (self.open_search(), "break")),
                             ("<Escape>", lambda _e: (self.close_search(), "break"))):
            self.canvas.bind(seq, handler)

    def set_geometry(self, geom, gap_mm: float = 0.0, *, rotations: dict | None = None,
                     plan=None) -> None:
        """Geometry, fold rotations and plan for the guides overlay (one call per plan)."""
        self.geom = geom
        self.gap_mm = float(gap_mm or 0.0)
        self.rotations = dict(rotations or {})
        self.plan = plan

    def set_rotations(self, rotations: dict | None, plan=None) -> None:
        self.rotations = dict(rotations or {})
        if plan is not None:
            self.plan = plan

    def pdf_guides_level(self) -> str:
        """The level behind the shown label (the value the PDF will get)."""
        return LEVEL_TOKEN.get(self.var_pdf_guides.get(), "off") \
            if getattr(self, "var_pdf_guides", None) is not None else "off"

    def set_pdf_guides(self, level) -> None:
        """Reflect the job's `sheet.guides_overlay` (the app owns the job)."""
        if getattr(self, "var_pdf_guides", None) is None:
            return                       # a type-sample pane has no "into PDF" level
        token = overlay.level(level)
        self.var_pdf_guides.set(LEVEL_TEXT.get(token, LEVEL_TEXT["off"]))

    def _pdf_guides_toggled(self) -> None:
        """The dropdown is only a view of the job field; the app writes it back."""
        if self.on_pdf_guides is not None:
            self.on_pdf_guides(self.pdf_guides_level())
        self._render_current()

    # ------------------------------------------------------------------ zoom
    def zoom_mode(self) -> str:
        """'fit' (Fit), 'width' (Width) or 'zoom' (fixed factor).

        The old German labels are still understood, so a job or test written before the
        interface was translated keeps working.
        """
        raw = (self.var_zoom.get() or "Fit").strip().lower()
        if raw.startswith("width") or raw.startswith("breite"):
            return "width"
        if raw.startswith("fit") or raw.startswith("anpassen") or not raw:
            return "fit"
        return "zoom"

    def zoom_factor(self) -> float | None:
        """None = fit to the pane or fit to width, else the factor (1.0 = 100 %)."""
        if self.zoom_mode() != "zoom":
            return None
        raw = (self.var_zoom.get() or "").strip()
        if raw.lower().startswith("real"):
            # a 27″ 4K panel is ~163 DPI — 1.70 screen pixels per printer point
            return 163.0 / 96.0
        raw = raw.replace("%", "").replace(",", ".").strip()
        try:
            return max(0.1, float(raw) / 100.0)
        except ValueError:
            return None

    def set_zoom(self, value: str | float) -> None:
        if isinstance(value, (int, float)):
            value = f"{float(value) * 100:.0f} %"
        self.var_zoom.set(value)
        self._render_current()

    def zoom_in(self) -> None:
        self._step_zoom(+1)

    def zoom_out(self) -> None:
        self._step_zoom(-1)

    def _step_zoom(self, delta: int) -> None:
        choices = list(self.ZOOM_CHOICES)
        current = self.var_zoom.get() if self.var_zoom.get() in choices else choices[0]
        index = min(len(choices) - 1, max(0, choices.index(current) + delta))
        self.set_zoom(choices[index])

    def _on_ctrl_wheel(self, event) -> str:
        self.zoom_in() if event.delta > 0 else self.zoom_out()
        return "break"

    # ------------------------------------------------------------------ panning
    def scrollable(self) -> bool:
        return self.zoom_mode() != "fit"

    def _on_wheel(self, event) -> str:
        if not self.scrollable():
            return "break"
        if event.state & 0x0001:                     # Shift
            self.canvas.xview_scroll(int(-event.delta / 120), "units")
        else:
            self.canvas.yview_scroll(int(-event.delta / 120), "units")
        self._remember_view()
        return "break"

    def _on_press(self, event) -> None:
        self._drag_from = (event.x, event.y,
                           self.canvas.canvasx(0), self.canvas.canvasy(0))

    def _on_drag(self, event) -> None:
        if self._drag_from is None or not self.scrollable():
            return
        x0, y0, vx, vy = self._drag_from
        box = self.canvas.bbox("all") or (0, 0, 1, 1)
        self.canvas.xview_moveto((vx - (event.x - x0)) / max(1, box[2]))
        self.canvas.yview_moveto((vy - (event.y - y0)) / max(1, box[3]))
        self._remember_view()

    def _end_drag(self) -> None:
        self._drag_from = None

    def _remember_view(self) -> None:
        self._view = (self.canvas.xview()[0] if self.scrollable() else 0.5,
                      self.canvas.yview()[0] if self.scrollable() else 0.5)

    # ------------------------------------------------------------------ sources
    def set_sources(self, print_pdf: Path | str | None,
                    reader_pdf: Path | str | None = None) -> None:
        """Remember both PDFs; the radio buttons decide which one is shown."""
        self.print_pdf = Path(print_pdf) if print_pdf else None
        self.reader_pdf = Path(reader_pdf) if reader_pdf and Path(reader_pdf).is_file() else None
        # a different build invalidates the old comparison and the old search: the marks and
        # the hit rectangles were about the document that just went away
        self._changed_pages = set()
        self._changed_source = None
        self.clear_search()
        if self.reader_pdf is None and self.var_source.get() == "reader":
            self.var_source.set("print")          # Sheet is the default, and the fallback
        self._source_changed()

    def _source_changed(self) -> None:
        if self.var_source.get() == "reader" and self.reader_pdf is None:
            self.var_source.set("print")          # nothing to show: Sheet is the default
        target = self.reader_pdf if self.var_source.get() == "reader" else self.print_pdf
        if target is None:
            target = self.print_pdf or self.reader_pdf
        if target is not None:
            self.load_pdf(target)

    def showing_reader(self) -> bool:
        return self.var_source.get() == "reader" and self.reader_pdf is not None

    # ------------------------------------------------------------------ loading
    PAGE_VIEW, PAGE_ALL = 1, 200

    def _open_document(self):
        """A fresh handle on the shown PDF — closed again by the caller.

        Deliberately *not* kept open between paints: on Windows an open handle **locks** the
        file, so the pane would block a rebuild that overwrites it or the user deleting it
        (WinError 32), and re-opening a one-sheet preview costs a couple of milliseconds
        against the ~40 ms a raster takes.  The expensive parts — the raster and the decoded
        image — are cached below instead.
        """
        import pymupdf as fitz
        return fitz.open(str(self.pdf))

    def drop_cache(self) -> None:
        """Forget the decoded images (a different document is being shown)."""
        self._images.clear()
        self._photos = []

    def destroy(self) -> None:
        self.drop_cache()
        # pending after() jobs must not fire on a widget that is going away: Tk reports them
        # as `invalid command name "..._render_current" ("after" script)`
        for name in ("_prefetch_job", "_resize_job"):
            ident = getattr(self, name, None)
            setattr(self, name, None)
            if ident is None:
                continue
            try:
                self.after_cancel(ident)
            except tk.TclError:
                pass        # Tk teardown: the widget is already gone
        super().destroy()

    def load_pdf(self, pdf: Path | str, max_pages: int | None = None) -> int:
        """Show `pdf`, holding only the page in view unless "all pages" is ticked."""
        pdf = Path(pdf)
        limit = (max_pages if max_pages is not None
                 else (self.PAGE_ALL if self.var_all_pages.get() else self.PAGE_VIEW))
        same = self.pdf == pdf and self.page_count and getattr(self, "_limit", None) == limit
        self.pdf = pdf
        self._limit = limit
        if not same:
            try:
                doc = self._open_document()
            except Exception as exc:             # a vanished file must not take the app down
                self.page_count = 0
                self.doc_pages = 0
                self.canvas.delete("all")
                self.label_info.configure(text=f"preview unavailable: {exc}")
                return 0
            try:
                self.doc_pages = doc.page_count      # the real length, for the label
            finally:
                doc.close()
            self.page_count = min(self.doc_pages, limit)
            self.index = 0
            self._view = (0.5, 0.5)
            self.drop_cache()
        self._render_current()
        return self.page_count

    def _pages_scope_changed(self) -> None:
        """"all pages" toggled: reload the shown source with the new page scope."""
        if self.pdf is not None:
            self.load_pdf(self.pdf)
        else:
            self._source_changed()

    def spread_indices(self) -> list[int]:
        """Pages drawn side by side: the current one, or an aligned pair in spread mode."""
        if not self.page_count:
            return []
        if not self.var_spread.get() or self.page_count < 2:
            return [self.index]
        first = self.index - (self.index % 2)
        return [first] if first + 1 >= self.page_count else [first, first + 1]

    def step(self, delta: int) -> None:
        if not self.page_count:
            return
        step = 2 if self.var_spread.get() and self.page_count > 1 else 1
        self.index = (self.index + delta * step) % self.page_count
        self._render_current()

    def _go_to(self, index: int) -> str:
        """Jump to a page (keyboard: Home/End); clamp instead of wrapping."""
        if not self.page_count:
            return "break"
        self.index = max(0, min(self.page_count - 1, index))
        self._render_current()
        return "break"

    # ------------------------------------------------------------------ navigator
    def page_total(self) -> int:
        """The real document length — the navigator's total, 0 when nothing is loaded."""
        return max(0, int(getattr(self, "doc_pages", 0) or 0))

    def goto_page(self, number, *, render: bool = True) -> int:
        """Jump to a 1-based page number, clamped to the whole document.

        The pane rasters one page at a time, so this reaches pages the loaded scope does
        not hold; `_render_current` draws whatever `self.index` names.
        """
        total = self.page_total()
        if total <= 0:
            return 0
        page = max(1, min(total, int(number)))
        self.index = page - 1
        if render:
            self._render_current()
        return page

    def page_forward(self, count: int = 1) -> None:
        self.goto_page((self.index + 1) + int(count))

    def page_back(self, count: int = 1) -> None:
        self.goto_page((self.index + 1) - int(count))

    def page_first(self) -> None:
        self.goto_page(1)

    def page_last(self) -> None:
        self.goto_page(self.page_total())

    def _nav_jump(self, *_event) -> str:
        """The entry was submitted: go to the typed page, or put the real one back."""
        raw = (self.var_page.get() or "").strip()
        try:
            number = int(raw)
        except (TypeError, ValueError):
            self._set_nav_state(self.index + 1 if self.page_count else None)
            return "break"
        self.goto_page(number)
        return "break"

    def _set_nav_state(self, page_number) -> None:
        """Reflect the page in view over the total, or degrade honestly with no document."""
        total = self.page_total()
        if page_number is None or total <= 0:
            self.nav_entry.configure(state="disabled")
            self.var_page.set("")
            self.label_pages.configure(text="/ –")
            return
        self.nav_entry.configure(state="normal")
        self.var_page.set(str(int(page_number)))
        self.label_pages.configure(text=f"/ {total}")

    # ------------------------------------------------------------------ search
    def open_search(self) -> None:
        """Show the search bar and put the caret in it (Ctrl+F)."""
        self.search_bar.pack(fill="x", before=self.canvas)
        self.entry_search.focus_set()
        self.entry_search.select_range(0, "end")

    def close_search(self, *_event) -> str:
        """Hide the search bar and clear every hit (Escape, the ✕)."""
        self.clear_search()
        self.search_bar.pack_forget()
        return "break"

    def clear_search(self) -> None:
        """Forget the query and take the hit rectangles off the canvas (Escape)."""
        self._hits = []
        self._hit_index = -1
        if getattr(self, "var_search", None) is not None:
            self.var_search.set("")
        self.canvas.delete("search_hit")
        self._update_search_label()

    def _search_hits(self, term: str):
        """Every occurrence of `term` in the shown PDF as ``(page_index, rect_in_points)``."""
        hits: list = []
        term = (term or "").strip()
        if not term or not self.pdf:
            return hits
        try:
            doc = self._open_document()
        except Exception as exc:        # a vanished file must not take search down
            self.label_search.configure(text=f"search unavailable: {exc}")
            return hits
        try:
            for index in range(doc.page_count):
                for rect in doc[index].search_for(term):
                    hits.append((index, (rect.x0, rect.y0, rect.x1, rect.y1)))
        finally:
            doc.close()
        return hits

    def run_search(self, term: str | None = None, *, render: bool = True) -> int:
        """Search the shown source; returns the hit count and jumps to the first hit."""
        if term is not None:
            self.var_search.set(term)
        self._hits = self._search_hits(self.var_search.get())
        self._hit_index = 0 if self._hits else -1
        self._update_search_label()
        if self._hits and render:
            self.index = self._hits[0][0]
            self._render_current()
        elif render and self.pdf and self.page_count:
            self._render_current()          # no hits: repaint without the old rectangles
        return len(self._hits)

    def search_next(self, delta: int = 1) -> None:
        """Move to the next (delta > 0) or previous hit, wrapping, and show its page."""
        if not self._hits:
            return
        self._hit_index = (self._hit_index + int(delta)) % len(self._hits)
        self._update_search_label()
        self.index = self._hits[self._hit_index][0]
        self._render_current()

    def _update_search_label(self) -> None:
        if getattr(self, "label_search", None) is None:
            return
        if not (self.var_search.get() or "").strip():
            self.label_search.configure(text="")
        elif not self._hits:
            self.label_search.configure(text="no matches")
        else:
            self.label_search.configure(
                text=f"{self._hit_index + 1} of {len(self._hits)}")

    # ------------------------------------------------------------------ what is shown
    def source_kind(self) -> str:
        """Which of the three things is on screen: a type sample, the sheet, or the copy."""
        if self.sample_mode:
            return "sample"
        if self.showing_reader():
            return "reader"
        return "print"

    def source_label_text(self) -> str:
        kind = self.source_kind()
        if not self.pdf:
            return "Preview · nothing loaded"
        if kind == "sample":
            return ("Type sample · NO imposition — one logical page at 1:1, "
                    "not the imposed sheet that prints")
        if kind == "reader":
            return "Reading copy · not imposed — reading order, not the sheet that prints"
        return "Print sheet · imposed — this is the sheet that prints"

    def _update_source_label(self) -> None:
        if getattr(self, "var_source_label", None) is not None:
            self.var_source_label.set(self.source_label_text())

    # ------------------------------------------------------------------ changed pages
    def set_changed_pages(self, indices, source=None) -> None:
        """Mark 0-based pages that differ from the last build of the same input.

        `source` is the PDF the marks belong to, so switching to the reading copy (a
        different document) does not inherit the sheet's marks.
        """
        self._changed_pages = {int(i) for i in (indices or ())}
        self._changed_source = Path(source) if source else None
        if self.pdf is not None and (self._changed_source is None
                                     or self.pdf == self._changed_source):
            self._render_current()

    def _request_print(self) -> None:
        """The preview's Print button — the app decides what a print means."""
        if self.on_print is not None:
            self.on_print()

    # ------------------------------------------------------------------ drawing
    def _on_resize(self, event=None) -> None:
        size = (self.canvas.winfo_width(), self.canvas.winfo_height())
        if size == self._last_size:
            return
        self._last_size = size
        if self._resize_job is not None:
            try:
                self.after_cancel(self._resize_job)
            except tk.TclError:
                pass        # Tk teardown: the widget is already gone
        self._resize_job = self.after(180, self._render_current)

    def _quantise_dpi(self, dpi: int) -> int:
        """Snap a pane-derived dpi down to the DPI_STEP grid (used by *Fit*).

        Without this, dragging a sash produces a new raster (and a new cache file) for every
        pixel of width and no view is ever reused.  It rounds *down*, so a Fit still fits, and
        it is deliberately not applied to Width — that mode promises to fill the pane exactly.
        """
        step = max(1, int(self.DPI_STEP))
        return max(step, (max(1, int(dpi)) // step) * step)

    def _raster(self, doc, index: int, dpi: int) -> tuple[Path, int, int]:
        page = doc[index]
        out = self.scratch / f"preview_{self.pdf.stem}_{index}_{dpi}.png"
        if not out.exists() or out.stat().st_mtime < self.pdf.stat().st_mtime:
            page.get_pixmap(dpi=dpi).save(out)
        return out, int(page.rect.width / 72 * dpi + 0.5), int(page.rect.height / 72 * dpi + 0.5)

    def _image_for(self, path: Path) -> tk.PhotoImage:
        """A decoded page image, reused while the raster file is unchanged.

        Tk re-reads and re-decodes the PNG for every paint; keeping the last few images makes
        zooming and paging back and forth instant.  The key carries the file's mtime, so a
        re-rendered page can never be served stale.
        """
        try:
            key = f"{path}|{path.stat().st_mtime_ns}"
        except OSError:
            key = str(path)
        cached = self._images.get(key)
        if cached is not None:
            self._images.move_to_end(key)
            return cached
        image = tk.PhotoImage(file=str(path))
        self._images[key] = image
        while len(self._images) > self.IMAGE_CACHE:
            self._images.popitem(last=False)      # the oldest is never in the current paint
        return image

    def _prefetch_neighbour(self) -> None:
        """Raster the next page in idle time so paging only has to blit it."""
        self._prefetch_job = None
        total = self.page_total()
        if not self.pdf or total < 2 or not self._last_dpi:
            return
        target = min(self.index + 1, total - 1)
        if target == self.index:
            return
        doc = None
        try:
            doc = self._open_document()
            self._raster(doc, target, self._last_dpi)
        except Exception:
            pass                                  # a prefetch must never surface as an error
        finally:
            if doc is not None:
                doc.close()

    def _render_current(self) -> None:
        self._resize_job = None
        self._update_source_label()
        self.canvas.delete("all")
        self._photos = []
        if not self.pdf or not self.page_count:
            self.label_info.configure(text="no preview")
            self._set_nav_state(None)
            return
        width = max(80, self.canvas.winfo_width())
        height = max(80, self.canvas.winfo_height())
        mode = self.zoom_mode()
        factor = self.zoom_factor()
        indices = self.spread_indices()
        try:
            doc = self._open_document()
        except Exception as exc:                 # a vanished or broken file must not throw
            self.label_info.configure(text=f"preview unavailable: {exc}")
            return
        try:
            page_w_pt = doc[indices[0]].rect.width
            page_h_pt = doc[indices[0]].rect.height
            pt_widths = [doc[i].rect.width for i in indices]   # for the search rectangles
            gap = 8                               # px between two pages
            if mode == "fit":                     # fit the block into a square
                side = max(80, min(width, height) - 10)
                # only *fit* snaps: a few dpi smaller is invisible inside the frame, and it
                # makes a sash drag reuse one raster instead of one per pixel of width
                dpi = max(40, min(400, self._quantise_dpi(
                    int(min(side / page_w_pt, side / page_h_pt) * 72 * 0.96))))
            elif mode == "width":                 # fill the pane's width — exact, no snapping
                total_pt = page_w_pt * len(indices) + (gap / 96 * 72 if len(indices) > 1 else 0)
                dpi = max(24, min(400, int(round((width - 12) / total_pt * 72))))
            else:                                 # real size on screen — exact, no snapping
                dpi = max(20, min(400, int(96 * factor)))
            self._last_dpi = dpi
            rasters = [self._raster(doc, i, dpi) for i in indices]
            page_w, page_h = rasters[0][1], rasters[0][2]
        finally:
            doc.close()

        block_w = page_w * len(rasters) + gap * (len(rasters) - 1)
        block_h = page_h
        if mode == "fit":
            if len(rasters) == 1:
                # a single page sits centred in a square frame (the fit affordance)
                side = max(80, min(width, height) - 10)
                left = (width - side) / 2
                top = (height - side) / 2
                self.canvas.create_rectangle(left, top, left + side, top + side,
                                             outline="#6a6a6a", dash=(2, 3))
                left = (width - page_w) / 2
                top = (height - page_h) / 2
            else:                                     # a spread gets framed as a block
                left = (width - block_w) / 2
                top = (height - block_h) / 2
                self.canvas.create_rectangle(left - 5, top - 5, left + block_w + 5,
                                             top + block_h + 5,
                                             outline="#6a6a6a", dash=(2, 3))
            for n, (path, w, h) in enumerate(rasters):
                image = self._image_for(path)
                self._photos.append(image)
                x = left + n * (page_w + gap)
                self.canvas.create_image(x, top, image=image, anchor="nw")
                self._draw_changed(x, top, w, h, indices[n])
                self._draw_search(x, top, w, pt_widths[n], indices[n])
                if self.var_guides.get():
                    self._draw_guides(x, top, w, h, reader=self.showing_reader(),
                                      page_index=indices[n])
            self.canvas.configure(scrollregion=(0, 0, width, height))
        else:
            for n, (path, w, h) in enumerate(rasters):
                image = self._image_for(path)
                self._photos.append(image)
                x = n * (page_w + gap)
                self.canvas.create_image(x, 0, image=image, anchor="nw")
                self._draw_changed(x, 0, w, h, indices[n])
                self._draw_search(x, 0, w, pt_widths[n], indices[n])
                if self.var_guides.get():
                    self._draw_guides(x, 0, w, h, reader=self.showing_reader(),
                                      page_index=indices[n])
            self.canvas.configure(scrollregion=(0, 0, block_w, block_h))
            self.canvas.xview_moveto(max(0.0, min(1.0, self._view[0])))
            self.canvas.yview_moveto(max(0.0, min(1.0, self._view[1])))
        if self.page_total() > 1 and self._prefetch_job is None:
            # warm the neighbour page's raster while nothing else is happening, so ◀ ▶
            # only has to blit an image that is already on disk
            self._prefetch_job = self.after_idle(self._prefetch_neighbour)
        zoom_text = {"fit": "Fit", "width": "Width"}.get(mode)
        if zoom_text is None:
            zoom_text = ("Real (4K 27″)" if (self.var_zoom.get() or "").strip().lower()
                         .startswith("real") else f"{factor * 100:.0f} %")
        pages = ("Page " + ", ".join(str(i + 1) for i in indices)) if len(indices) > 1 \
            else f"Page {self.index + 1}"
        scope = ""
        if self.page_count == 1 and getattr(self, "doc_pages", 1) > 1:
            scope = f"  ·  of {self.doc_pages} – “all pages” to page through"
        name = "type sample 1:1" if self.sample_mode else Path(self.pdf).name[:24]
        self.label_info.configure(text=f"{pages} / {self.page_count}"
                                       f"  ·  {zoom_text} ({dpi} dpi)"
                                       f"  ·  {name}{scope}")
        self._set_nav_state(self.index + 1)

    # ------------------------------------------------------------------ guides
    def _guide_parts(self) -> tuple[str, ...]:
        """What to draw: the PDF level when one is chosen, else the eye-check set."""
        chosen = overlay.parts(self.pdf_guides_level())
        return chosen or overlay.LEVELS[overlay.DEFAULT_LEVEL]

    def _face_index(self, page_index: int) -> int:
        if self.plan is None:
            return 0
        try:
            return impose.face_index_for_page(self.plan, int(page_index))[1]
        except Exception:
            return 0

    def _draw_guides(self, x0: float, y0: float, img_w: float, img_h: float, *,
                     reader: bool, page_index: int = 0) -> None:
        """Guides over the drawn page, exactly as `mdprint` would stamp them.

        The rectangles come from `mdprint.overlay` and the per-cell rotation from the
        imposition itself, so the window cannot promise something the PDF omits, and the
        drawn extent follows the "ins PDF" level (plus the plain eye-check set when that
        is off).
        """
        geom = self.geom
        if geom is None:
            return
        chosen = self._guide_parts()
        face = self._face_index(page_index)
        if reader:
            boxes = overlay.page_guides(geom)
            size_mm = (geom.page_w_mm or 1.0, geom.page_h_mm or 1.0)
        else:
            boxes = overlay.sheet_guides(geom, self.gap_mm, rotations=self.rotations,
                                        face_index=face)
            size_mm = (geom.sheet_w_mm or 1.0, geom.sheet_h_mm or 1.0)
        scale_x = img_w / size_mm[0]
        scale_y = img_h / size_mm[1]
        area_colour = overlay.hex_colour(overlay.AREA_COLOUR)
        cell_colour = overlay.hex_colour(overlay.CELL_COLOUR)
        ruler_colour = overlay.hex_colour(overlay.RULER_COLOUR)
        multi = len(boxes) > 1
        for box in boxes:
            if multi and "cells" in chosen:            # outline the cell itself
                cx0, cy0, cx1, cy1 = box.cell
                self.canvas.create_rectangle(x0 + cx0 * scale_x, y0 + cy0 * scale_y,
                                             x0 + cx1 * scale_x, y0 + cy1 * scale_y,
                                             outline=cell_colour, dash=(4, 4))
            if "area" in chosen:
                ax0, ay0, ax1, ay1 = box.area
                self.canvas.create_rectangle(x0 + ax0 * scale_x, y0 + ay0 * scale_y,
                                             x0 + ax1 * scale_x, y0 + ay1 * scale_y,
                                             outline=area_colour, dash=(3, 3), width=1)
            if "columns" in chosen:
                for (rx0, ry0), (rx1, ry1) in box.rules:
                    self.canvas.create_line(x0 + rx0 * scale_x, y0 + ry0 * scale_y,
                                            x0 + rx1 * scale_x, y0 + ry1 * scale_y,
                                            fill=area_colour, dash=(1, 3))
        if "rulers" in chosen:                          # mm ticks, numbers only on screen
            for ((tx0, ty0), (tx1, ty1)), label in overlay.ruler_ticks(geom, reader=reader):
                self.canvas.create_line(x0 + tx0 * scale_x, y0 + ty0 * scale_y,
                                        x0 + tx1 * scale_x, y0 + ty1 * scale_y,
                                        fill=ruler_colour)
                if label:
                    self.canvas.create_text(x0 + max(tx0, tx1) * scale_x + 9,
                                            y0 + max(ty0, ty1) * scale_y + 5,
                                            text=label, fill=ruler_colour, font=(theme.FONT_UI, 6),
                                            anchor="n")
        note = overlay.guide_note(geom, reader=reader, gap_mm=self.gap_mm)
        self.label_guides.configure(text=f"{note} · PDF: {overlay.level(self.pdf_guides_level())}"
                                         f"{'' if self.pdf_guides_level() != 'off' else ' (view only)'}")

    # ------------------------------------------------------------------ overlays
    def _draw_changed(self, x0: float, y0: float, img_w: float, img_h: float,
                      page_index: int) -> None:
        """Ring a page that differs from the previous build of the same input."""
        if page_index not in self._changed_pages:
            return
        colour = "#b45309"
        self.canvas.create_rectangle(x0, y0, x0 + img_w, y0 + img_h,
                                     outline=colour, width=2, dash=(5, 3),
                                     tags=("changed_hit",))
        self.canvas.create_polygon(x0 + img_w - 30, y0, x0 + img_w, y0,
                                   x0 + img_w, y0 + 16, fill=colour, outline=colour,
                                   tags=("changed_hit",))
        self.canvas.create_text(x0 + img_w - 16, y0 + 8, text="≠", fill="#ffffff",
                                font=(theme.FONT_UI, 9, "bold"), tags=("changed_hit",))

    def _draw_search(self, x0: float, y0: float, img_w: float, page_pt_w: float,
                     page_index: int) -> None:
        """Draw every search hit on `page_index`; the current one is emphasised."""
        if not self._hits or page_pt_w <= 0:
            return
        scale = img_w / page_pt_w
        for number, (page, rect) in enumerate(self._hits):
            if page != page_index:
                continue
            current = number == self._hit_index
            self.canvas.create_rectangle(x0 + rect[0] * scale, y0 + rect[1] * scale,
                                         x0 + rect[2] * scale, y0 + rect[3] * scale,
                                         outline="#b45309" if current else "#f59e0b",
                                         width=2 if current else 1,
                                         fill="#fde68a", stipple="gray50",
                                         tags=("search_hit",))


class TypeSampleWindow(tk.Toplevel):
    """A detached, live 1:1 type sample.

    The document's opening, typeset with the current stylesheet at 100 % — the "is my type
    right" view.  It used to be one of the main pane's three sources, which meant selecting it
    *replaced* the sheet you were looking at and nothing re-rendered while you kept editing.
    As its own window it can sit beside the pane, and *live* means it asks for a fresh render
    whenever the look or the document changes while it is open.
    """

    def __init__(self, master, scratch: Path, *, on_sample=None, **kw):
        super().__init__(master, **kw)
        self.title("mdprint — type sample 1:1")
        self.geometry("470x720")
        self.minsize(300, 340)
        self.on_sample = on_sample              # ← the app renders; this window only asks
        self.var_live = tk.BooleanVar(value=True)
        head = ttk.Frame(self, padding=(6, 4))
        head.pack(fill="x")
        ttk.Checkbutton(head, text="live", variable=self.var_live).pack(side="left")
        ttk.Button(head, text="Redraw", command=self.request).pack(side="left", padx=6)
        self.var_state = tk.StringVar(value="waiting for a render …")
        ttk.Label(head, textvariable=self.var_state, style="Hint.TLabel").pack(
            side="left", padx=6)
        self.preview = PdfPreview(self, scratch, sample_mode=True)
        self.preview.pack(fill="both", expand=True)
        self.preview.var_zoom.set("100 %")      # a type sample is only useful at 1:1
        self.bind("<Escape>", lambda _e: self.destroy())

    def live(self) -> bool:
        """Should the app re-render the sample when the look changes?"""
        try:
            return bool(self.winfo_exists() and self.var_live.get())
        except tk.TclError:
            return False

    def request(self) -> None:
        """Ask the app for a sample; it answers from its cache when nothing changed."""
        if self.on_sample is not None:
            self.on_sample()

    def show_pdf(self, pdf: Path | str, seconds: float | None = None) -> None:
        """Display a rendered sample and say how long it took."""
        self.preview.set_geometry(getattr(self, "geom", None))
        self.preview.load_pdf(pdf)
        self.preview.set_zoom("100 %")
        self.var_state.set("rendered" + (f" in {seconds * 1000:.0f} ms" if seconds else ""))

    def set_geometry(self, geom, gap_mm: float = 0.0) -> None:
        """Carry the logical page geometry, so the type-area guides mean something here."""
        self.geom = geom
        self.preview.set_geometry(geom, gap_mm)

    def mark_dirty(self) -> None:
        self.var_state.set("settings changed — redrawing …")


class StyleSwatch(ttk.Frame):
    """Small rendered sample of the selected style (filled from outside)."""

    def __init__(self, master, **kw):
        super().__init__(master, **kw)
        self._photo = None
        self.label = ttk.Label(self, text="Style sample", style="Hint.TLabel")
        self.label.pack(fill="x")
        self.canvas = tk.Canvas(self, background=theme.WELL_BG, highlightthickness=0,
                                height=300, width=300)
        self.canvas.pack(fill="both", expand=True)
        self._mdp_redraw = self._draw          # theme.apply repaints the canvas items
        self._path: Path | None = None
        self._note = ""
        self.canvas.bind("<Configure>", lambda _e: self._draw())

    def show(self, png: Path | str, note: str = "") -> None:
        self._path = Path(png)
        self._note = note
        self._draw()

    def set_status(self, text: str) -> None:
        self._note = text
        self._path = None
        self._draw()

    def _draw(self) -> None:
        self.canvas.delete("all")
        width = max(60, self.canvas.winfo_width())
        height = max(60, self.canvas.winfo_height())
        if self._path is None or not Path(self._path).is_file():
            self.canvas.create_text(8, 8, anchor="nw", fill=canvas_ink(self.canvas),
                                    text=self._note or "no style sample", width=width - 16,
                                    font=(theme.FONT_UI, theme.FONT_SIZE))
            return
        image = tk.PhotoImage(file=str(self._path))
        self._photo = image
        scale = min(1.0, (width - 8) / image.width(), (height - 24) / image.height())
        if scale < 0.995:
            keep = int(1 / scale)
            image = image.subsample(keep, keep)
            self._photo = image
        self.canvas.create_rectangle(2, 2, width - 2, height - 2, outline="#5a5a5a")
        self.canvas.create_image(width / 2, (height - 18) / 2 + 2, image=image)
        if self._note:
            self.canvas.create_text(width / 2, height - 6, anchor="s",
                                    fill=canvas_ink(self.canvas, dim=True),
                                    text=self._note[:64], font=(theme.FONT_UI, theme.FONT_SIZE))


class StyleGrid(ttk.Frame):
    """A reflowing grid of style cards (swatch image + metadata), click to select."""

    CELL_W = 212
    CELL_H = 302
    IMG_W = 190
    IMG_H = 230

    def __init__(self, master, on_pick=None, on_activate=None, **kw):
        super().__init__(master, **kw)
        self.on_pick = on_pick or (lambda style_id: None)
        self.on_activate = on_activate or (lambda style_id: None)
        self.styles: list = []
        self.cells: dict[str, dict] = {}
        self.choice: str | None = None
        self._columns = 0
        self._photos: dict[str, tk.PhotoImage] = {}
        self.scroller = ScrollFrame(self)
        self.scroller.pack(fill="both", expand=True)
        self.inner = self.scroller.inner
        self.inner.bind("<Configure>", self._reflow)
        self._mdp_redraw = self.redraw      # theme.apply repaints the card canvases

    # ------------------------------------------------------------------ build
    def set_styles(self, styles) -> None:
        """Rebuild the cards; already fetched images stay in the cache."""
        for child in list(self.inner.winfo_children()):
            child.destroy()
        self.cells.clear()
        self.styles = list(styles)
        for style in self.styles:
            card = tk.Frame(self.inner, background=theme.CARD_BG, highlightthickness=1,
                            highlightbackground=theme.CARD_EDGE, highlightcolor=theme.CARD_EDGE)
            canvas = tk.Canvas(card, width=self.IMG_W, height=self.IMG_H,
                               background=theme.WELL_BG, highlightthickness=0)
            canvas.pack(padx=6, pady=(6, 2))
            title = ttk.Label(card, text=f"{style.name}  ({style.family})",
                              font=(theme.FONT_UI, theme.FONT_SIZE, "bold"), wraplength=self.CELL_W - 18)
            title.pack(fill="x", padx=6)
            meta = ttk.Label(card, text=f"{style.id} · {style.base_pt():.2f} pt · "
                                        f"Density {style.density}/5 · {style.usage}",
                             style="Hint.TLabel", wraplength=self.CELL_W - 18,
                             justify="left")
            meta.pack(fill="x", padx=6, pady=(0, 6))
            for widget in (card, canvas, title, meta):
                widget.bind("<Button-1>", lambda _e, sid=style.id: self.pick(sid))
                widget.bind("<Double-Button-1>",
                            lambda _e, sid=style.id: self.activate(sid))
            self.cells[style.id] = {"card": card, "canvas": canvas, "label": meta,
                                    "note": "rendering …", "shown": False}
            self._photos.pop(style.id, None)
        self._columns = 0
        self._reflow()

    def _reflow(self, event=None) -> None:
        width = max(self.CELL_W, self.inner.winfo_width() or self.winfo_width())
        columns = max(1, int(width // self.CELL_W))
        if columns == self._columns:
            return
        self._columns = columns
        for index, style in enumerate(self.styles):
            cell = self.cells.get(style.id)
            if cell is None:
                continue
            cell["card"].grid(row=index // columns, column=index % columns,
                              padx=3, pady=3, sticky="n")
        self.inner.update_idletasks()

    def visible_columns(self) -> int:
        return self._columns

    # ------------------------------------------------------------------ content
    def set_image(self, style_id: str, png, note: str = "") -> None:
        cell = self.cells.get(style_id)
        if cell is None:
            return
        image = tk.PhotoImage(file=str(png))
        factor = max(1, int(max(image.width() / self.IMG_W,
                                image.height() / self.IMG_H, 1.0)))
        if factor > 1:
            image = image.subsample(factor, factor)
        self._photos[style_id] = image
        cell["note"] = note
        cell["pending"] = ""
        self._paint(style_id)

    def set_pending(self, style_id: str, text: str = "rendering …") -> None:
        cell = self.cells.get(style_id)
        if cell is None:
            return
        cell["pending"] = text
        self._paint(style_id)

    def _paint(self, style_id: str) -> None:
        """Draw one card from its state (an image, or the placeholder).

        Split out so a theme switch can repaint every card: the text colour of a canvas
        item depends on the theme, and the theme walk cannot reach canvas items.
        """
        cell = self.cells.get(style_id)
        if cell is None:
            return
        canvas = cell["canvas"]
        canvas.delete("all")
        canvas.create_rectangle(1, 1, self.IMG_W - 1, self.IMG_H - 1, outline="#5a5a5a")
        photo = self._photos.get(style_id)
        if photo is None:
            canvas.create_text(8, 8, anchor="nw", fill=canvas_ink(canvas),
                               width=self.IMG_W - 16,
                               text=f"{style_id}\n{cell.get('pending') or 'rendering …'}",
                               font=(theme.FONT_UI, theme.FONT_SIZE))
            cell["shown"] = False
            return
        canvas.create_image(self.IMG_W / 2, self.IMG_H / 2, image=photo)
        cell["shown"] = True
        if cell.get("note"):
            # printed over the rendered page, which is paper: light in both themes
            canvas.create_text(self.IMG_W / 2, self.IMG_H - 8, anchor="s",
                               fill=CARD_NOTE_INK, text=cell["note"][:40],
                               font=(theme.FONT_UI, theme.FONT_SIZE))

    def redraw(self) -> None:
        """Repaint every card (called by `theme.apply`)."""
        for style_id in list(self.cells):
            self._paint(style_id)

    # ------------------------------------------------------------------ selection
    def pick(self, style_id: str) -> None:
        if style_id not in self.cells:
            return
        self.choice = style_id
        for sid, cell in self.cells.items():
            chosen = sid == style_id
            cell["card"].configure(highlightbackground="#0a6fd4" if chosen else theme.CARD_EDGE,
                                   highlightthickness=3 if chosen else 1,
                                   background="#dce9f8" if chosen else theme.CARD_BG)
        self.on_pick(style_id)

    def activate(self, style_id: str) -> None:
        self.pick(style_id)
        self.on_activate(style_id)

    def scroll_to(self, style_id: str) -> None:
        cell = self.cells.get(style_id)
        if cell is not None:
            self.scroller.canvas.yview_moveto(
                max(0.0, cell["card"].winfo_y() / max(1, self.inner.winfo_height())))


class StylePicker(tk.Toplevel):
    """Gallery dialog: every style as a rendered card, side by side (4–6 per row)."""

    def __init__(self, master, styles, *, cached, request=None, current: str = "",
                 on_apply=None):
        super().__init__(master)
        self.title("Style picker — compare samples")
        self.geometry("1180x860")
        self.transient(master)
        self.on_apply = on_apply or (lambda style_id: None)
        self._cached = cached                    # style_id -> Path | None
        self._request = request                  # (style_id, callback) -> None
        self._all = list(styles)
        self._shown: set[str] = set()

        head = ttk.Frame(self, padding=6)
        head.pack(fill="x")
        ttk.Label(head, text="Filter").pack(side="left")
        self.var_filter = tk.StringVar(value="")
        entry = ttk.Entry(head, textvariable=self.var_filter, width=24)
        entry.pack(side="left", padx=4)
        self.var_family = tk.StringVar(value="all")
        families = ["all"] + sorted({s.family for s in self._all if s.family})
        combo = ttk.Combobox(head, textvariable=self.var_family, state="readonly",
                             values=families, width=14)
        combo.pack(side="left", padx=4)
        ttk.Button(head, text="Render all style samples",
                   command=self.render_missing).pack(side="left", padx=6)
        self.var_status = tk.StringVar(value="")
        ttk.Label(head, textvariable=self.var_status, style="Hint.TLabel").pack(
            side="left", padx=6)
        for var in (self.var_filter, self.var_family):
            var.trace_add("write", lambda *_: self._refresh())

        self.grid_view = StyleGrid(self, on_pick=self._picked,
                                   on_activate=self._apply_and_close)
        self.grid_view.pack(fill="both", expand=True)

        foot = ttk.Frame(self, padding=6)
        foot.pack(fill="x")
        self.var_choice = tk.StringVar(value="no style chosen")
        ttk.Label(foot, textvariable=self.var_choice).pack(side="left")
        ttk.Button(foot, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(foot, text="Apply", style="Accent.TButton",
                   command=self._apply_and_close).pack(side="right", padx=6)

        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self._apply_and_close())
        self._refresh()
        if current:
            self.grid_view.pick(current)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        try:
            if master.winfo_viewable():
                self.grab_set()
        except tk.TclError:
            pass        # Tk teardown: the widget is already gone

    # ------------------------------------------------------------------ content
    def _matches(self, style) -> bool:
        family = self.var_family.get()
        if family not in ("", "all") and style.family != family:
            return False
        needle = (self.var_filter.get() or "").strip().lower()
        if not needle:
            return True
        return needle in f"{style.id} {style.name} {style.family} {' '.join(style.tags)}".lower()

    def shown_styles(self) -> list:
        return [s for s in self._all if self._matches(s)]

    def _refresh(self) -> None:
        styles = self.shown_styles()
        self.grid_view.set_styles(styles)
        self._shown = {s.id for s in styles}
        cached = 0
        for style in styles:
            png = self._cached(style.id)
            if png is not None:
                self.grid_view.set_image(style.id, png, self._note(style))
                cached += 1
            else:
                self.grid_view.set_pending(style.id)
        self.var_status.set(f"{len(styles)} styles · {cached} with samples ready")
        if self.grid_view.choice in self._shown:
            self.grid_view.pick(self.grid_view.choice)

    def _note(self, style) -> str:
        return f"{style.base_pt():.2f} pt"

    def render_missing(self) -> None:
        """Ask the app to render every visible swatch that is not cached yet."""
        if self._request is None:
            return
        for style in self.shown_styles():
            if self._cached(style.id) is None:
                self._request(style.id, self._arrived)

    def _arrived(self, style_id: str, png) -> None:
        if style_id not in self._shown:
            return
        style = next((s for s in self._all if s.id == style_id), None)
        self.grid_view.set_image(style_id, png, self._note(style) if style else "")
        ready = sum(1 for sid in self._shown if self._cached(sid) is not None)
        self.var_status.set(f"{len(self._shown)} styles · {ready} style samples ready")

    def _picked(self, style_id: str) -> None:
        style = next((s for s in self._all if s.id == style_id), None)
        if style is not None:
            self.var_choice.set(f"{style.name} ({style.id}) · {style.family} · "
                                f"{style.base_pt():.2f} pt · Use: {style.usage}")

    def _apply_and_close(self) -> None:
        choice = self.grid_view.choice
        if choice:
            self.on_apply(choice)
        self.destroy()


class LogPane(ttk.Frame):
    """Append-only log with a coloured tag per level."""

    def __init__(self, master, height: int = 8, **kw):
        super().__init__(master, **kw)
        self.text = tk.Text(self, height=height, wrap="word", state="disabled",
                            background=theme.LOG_BG, foreground=theme.LOG_FG,
                            insertbackground=theme.LOG_FG, font=(theme.FONT_MONO, theme.FONT_SIZE))
        sb = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        self.text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.text.tag_configure("err", foreground="#a4271c")   # 6.6:1 on the light log
        self.text.tag_configure("warn", foreground="#8a5a00")  # 5.4:1
        self.text.tag_configure("ok", foreground="#1a7f37")    # 4.6:1
        self.text.tag_configure("dim", foreground="#5a5f6a")   # 5.8:1

    def write(self, message: str, level: str = "") -> None:
        self.text.configure(state="normal")
        self.text.insert("end", message + "\n", level)
        self.text.see("end")
        self.text.configure(state="disabled")

    def clear(self) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")


def preset_choices() -> list[str]:
    return sorted(MODE_PRESETS)
