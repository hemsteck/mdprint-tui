"""Reusable Tk widgets for the mdprint GUI: scroll frames, form grid, sheet map, PDF preview."""
from __future__ import annotations

import re
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from ..spec import MODE_PRESETS
from . import theme

# `FormGrid` (formgrid.py) and `PdfPreview` (preview.py) were split out whole; they are
# re-imported below where they were defined, so `from .widgets import FormGrid, PdfPreview`
# keeps working for every caller and test.  `__all__` names the toolkit's public surface —
# including those two re-exports, which nothing *here* references by name.
__all__ = [
    "FormGrid",
    "LEVEL_TEXT",
    "LEVEL_TOKEN",
    "LogPane",
    "PdfPreview",
    "PresetStrip",
    "ScrollFrame",
    "SheetMap",
    "StyleGrid",
    "StylePicker",
    "StyleSwatch",
    "Tooltip",
    "TypeSampleWindow",
    "canvas_ink",
    "contrast_ratio",
    "preset_choices",
]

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


from .formgrid import FormGrid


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


from .preview import PdfPreview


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
