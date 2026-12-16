"""The live PDF preview pane: rendered pages, zoom, spread and guides.

Part of the GUI widget toolkit in `widgets.py`, split out whole: `PdfPreview` is
an 870-line class on its own.  It reads the overlay-level labels from `widgets.py`;
`widgets.py` re-imports `PdfPreview`, so `from .widgets import PdfPreview` keeps
working.
"""
from __future__ import annotations

import tkinter as tk
from collections import OrderedDict
from pathlib import Path
from tkinter import ttk

from .. import impose, overlay
from . import raster_cache, theme
from .widgets import LEVEL_TEXT, LEVEL_TOKEN

# Badge text sits on the solid corner marker. Search matches use translucent shading.
CHANGE_MARKER = "#92400e"
CHANGE_INK = "#ffffff"
SEARCH_SHADE = "#fde68a"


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
    #: and Tk does not re-decode a raster it has already drawn
    IMAGE_CACHE = 6
    #: …and how large those decoded photos may be in total.  A 300-dpi A4 page is ~35 MB as
    #: a Tk photo, so the count alone allowed >200 MB; the byte budget keeps only a couple
    #: of large pages (never fewer than the one on screen) while small rasters keep all six.
    IMAGE_CACHE_BYTES = 96 * 1024 * 1024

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

    def _cancel_pending(self, name: str) -> None:
        """A direct redraw or prefetch supersedes any queued call to the same method."""
        ident = getattr(self, name, None)
        if ident is not None:
            setattr(self, name, None)
            try:
                self.after_cancel(ident)
            except tk.TclError:
                pass  # The Tcl interpreter is already shutting down.

    def destroy(self) -> None:
        self._cancel_pending("_prefetch_job")
        self._cancel_pending("_resize_job")
        self.drop_cache()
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
        self._cancel_pending("_resize_job")
        self._resize_job = self.after(180, self._render_current)

    def _quantise_dpi(self, dpi: int) -> int:
        """Snap a pane-derived dpi down to the DPI_STEP grid (used by *Fit*).

        Without this, dragging a sash produces a new raster (and a new cache file) for every
        pixel of width and no view is ever reused.  It rounds *down*, so a Fit still fits, and
        it is deliberately not applied to Width — that mode promises to fill the pane exactly.
        """
        step = max(1, int(self.DPI_STEP))
        return max(step, (max(1, int(dpi)) // step) * step)

    def _remember_image(self, key: str, image: tk.PhotoImage) -> None:
        """Insert into the decoded-image LRU, bounded by count AND by bytes."""
        raster_cache.remember(self._images, key, image,
                              max_items=self.IMAGE_CACHE,
                              max_bytes=self.IMAGE_CACHE_BYTES)

    def _page_photo(self, doc, index: int, dpi: int) -> tuple[tk.PhotoImage, int, int]:
        """The page as a Tk photo, rasterised in memory as PPM — no PNG file round trip."""
        return raster_cache.page_photo(self._images, self.pdf, doc, index, dpi,
                                       max_items=self.IMAGE_CACHE,
                                       max_bytes=self.IMAGE_CACHE_BYTES)

    def _image_for(self, path: Path) -> tk.PhotoImage:
        """A decoded image from a file, reused while the file is unchanged."""
        return raster_cache.image_from_file(self._images, path,
                                            max_items=self.IMAGE_CACHE,
                                            max_bytes=self.IMAGE_CACHE_BYTES)

    def _prefetch_neighbour(self) -> None:
        """Raster the next page in idle time so paging only has to blit it."""
        self._cancel_pending("_prefetch_job")
        total = self.page_total()
        if not self.pdf or total < 2 or not self._last_dpi:
            return
        target = min(self.index + 1, total - 1)
        if target == self.index:
            return
        doc = None
        try:
            doc = self._open_document()
            self._page_photo(doc, target, self._last_dpi)
        except Exception:
            pass                                  # a prefetch must never surface as an error
        finally:
            if doc is not None:
                doc.close()

    def _render_current(self) -> None:
        self._cancel_pending("_resize_job")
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
            rasters = [self._page_photo(doc, i, dpi) for i in indices]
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
            for n, (image, w, h) in enumerate(rasters):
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
            for n, (image, w, h) in enumerate(rasters):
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
        colour = CHANGE_MARKER
        self.canvas.create_rectangle(x0, y0, x0 + img_w, y0 + img_h,
                                     outline=colour, width=2, dash=(5, 3),
                                     tags=("changed_hit",))
        self.canvas.create_polygon(x0 + img_w - 30, y0, x0 + img_w, y0,
                                   x0 + img_w, y0 + 16, fill=colour, outline=colour,
                                   tags=("changed_hit",))
        self.canvas.create_text(x0 + img_w - 16, y0 + 8, text="≠", fill=CHANGE_INK,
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
                                         fill=SEARCH_SHADE, stipple="gray50",
                                         tags=("search_hit",))
