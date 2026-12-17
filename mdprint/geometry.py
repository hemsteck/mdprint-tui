"""Resolve a job + style into concrete page/sheet geometry (millimetres).

One rule everywhere: the *logical page* is the page the Markdown is typeset on,
the *sheet* is the paper that comes out of the printer, and the grid is the
cols x rows arrangement of logical pages on one face of that sheet.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .paper import Paper
from .paper import paper as get_paper
from .styles import Style
from .units import length_var_mm

A_ASPECT = 1.0 / math.sqrt(2.0)          # portrait ISO page aspect (w/h)


class LayoutError(ValueError):
    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _length_var(value: str | None, default: float) -> float:
    """Read a simple length from a style variable ('1mm', '0.5pt', '2').

    One implementation for the whole program lives in ``mdprint.units``; this keeps the
    private name the module (and its tests) have always used.
    """
    return length_var_mm(value, default)


@dataclass
class Geometry:
    mode: str
    page_w_mm: float
    page_h_mm: float
    sheet_w_mm: float
    sheet_h_mm: float
    orientation: str
    cols: int = 1
    rows: int = 1
    margins: tuple[float, float, float, float] = (2.0, 2.0, 2.0, 2.0)
    #: extra inner margin for a bound document (mirrored by @page :left/:right); `margins`
    #: stays the type block's margin, so no layout maths has to know about binding
    binding_mm: float = 0.0
    content_columns: int = 1
    column_gap_mm: float = 1.0
    column_rule: str = "style"
    pages_per_face: int = 1
    pages_per_sheet: int = 1
    duplex: bool = True
    rotate_page: bool = False
    scale: float = 1.0                   # typographic auto-scale factor
    margin_ratio: float = 0.028
    notes: list[str] = field(default_factory=list)
    sheet_paper: str = "A4"
    page_paper_name: str = ""

    # ------------------------------------------------------------------ derived
    @property
    def cell_w_mm(self) -> float:
        return self.sheet_w_mm / self.cols

    @property
    def cell_h_mm(self) -> float:
        return self.sheet_h_mm / self.rows

    @property
    def usable_w_mm(self) -> float:
        return self.page_w_mm - self.margins[1] - self.margins[3]

    @property
    def usable_h_mm(self) -> float:
        return self.page_h_mm - self.margins[0] - self.margins[2]

    @property
    def column_w_mm(self) -> float:
        n = max(1, self.content_columns)
        return (self.usable_w_mm - (n - 1) * self.column_gap_mm) / n

    def nearest_paper_name(self) -> str:
        """Nearest ISO/US paper name for the logical page (for reports/instructions)."""
        from .paper import PAPERS
        best, bestd = None, 1e9
        for p in PAPERS.values():
            for w, h in (p.portrait, p.landscape):
                d = abs(w - self.page_w_mm) + abs(h - self.page_h_mm)
                if d < bestd:
                    best, bestd = p, d
        if best is None:
            return f"{self.page_w_mm:.2f}×{self.page_h_mm:.2f}mm"
        landscape = self.page_w_mm > self.page_h_mm
        name = best.name + (" (landscape)" if landscape else "")
        if bestd <= 0.5:
            return name
        return f"~{name} ({self.page_w_mm:.2f}×{self.page_h_mm:.2f}mm)"

    def describe(self) -> str:
        duplex = "duplex" if self.duplex else "single-sided"
        return (f"{self.mode}: {self.page_w_mm:.2f}x{self.page_h_mm:.2f}mm logical "
                f"({self.content_columns} columns) on {self.sheet_paper} "
                f"{self.sheet_w_mm:.0f}x{self.sheet_h_mm:.0f}mm {self.orientation}, "
                f"{self.cols}x{self.rows} per side, {duplex}"
                f"{', typo scaling x%.2f' % self.scale if self.scale != 1 else ''}")


def template_grid(mode: str) -> tuple[int, int]:
    """cols, rows of a fold template (imported lazily so folds.py stays optional)."""
    from . import folds
    tpl = {"zine": folds.zine_template,
           "pocketfold": folds.pocketfold_template}[mode]()
    return max(s.col for s in tpl) + 1, max(s.row for s in tpl) + 1


def grid_score(cols: int, rows: int, sheet_w: float, sheet_h: float,
               target_aspect: float = A_ASPECT) -> float:
    """How close a cols x rows grid comes to portrait ISO page cells (lower better)."""
    ar = (sheet_w / cols) / (sheet_h / rows)
    score = abs(math.log(ar / target_aspect)) + 0.02 * abs(rows - 1)
    if ar > 1.1:                      # landscape cells: fine for nup, poor for booklets
        score += 0.1
    return score


def split_grid(pages_per_face: int, sheet_w: float, sheet_h: float,
               target_aspect: float = A_ASPECT,
               prefer_landscape: bool = False,
               even_cols: bool = False) -> tuple[int, int, bool]:
    """Pick cols x rows for `pages_per_face` pages on a sheet of the given size.

    Cells should end up as close to a portrait ISO page as possible; if the
    best cell is wider than tall the logical page is used rotated.
    ``even_cols`` restricts to even column counts (required for booklet
    signatures, where one leaf spans two page cells).
    """
    best = None
    for cols in range(1, pages_per_face + 1):
        if pages_per_face % cols:
            continue
        if even_cols and cols % 2:
            continue
        rows = pages_per_face // cols
        cell_w, cell_h = sheet_w / cols, sheet_h / rows
        ar = cell_w / cell_h
        # cells should look like a portrait ISO page; landscape cells are worse
        score = abs(math.log(ar / target_aspect))
        # prefer fewer horizontal creases
        score += 0.02 * abs(rows - 1)
        if prefer_landscape:
            score += 0.001
        if best is None or score < best[0]:
            best = (score, cols, rows, ar > 1.0)
    if best is None:
        # every column count was rejected (e.g. a booklet holding a single leaf per sheet,
        # where one leaf spans two cells).  Say so here: the caller cannot fix a None.
        raise ValueError(
            f"no grid for {pages_per_face} page(s) per printed side"
            + (" with an even column count — a booklet needs at least two leaves, "
               "i.e. four pages per sheet (duplex) or two (single-sided)"
               if even_cols else ""))
    _, cols, rows, rotated = best
    return cols, rows, rotated


def canonical_orientation(mode: str) -> str | None:
    if mode in ("zine", "pocketfold"):
        # both single-sheet 8-panel folds are stated on the landscape face
        return "landscape"
    return None


def sheet_duplex(job) -> bool:
    """Whether the imposed layout uses both sides of each physical sheet."""
    if job.mode in ("zine", "pocketfold"):
        from . import folds

        template = folds.zine_template if job.mode == "zine" else folds.pocketfold_template
        return any(slot.side == 1 for slot in template())
    return bool(job.sheet.duplex)


def default_pages_per_sheet(job) -> int | None:
    """Resolve the same default grid for planning, drafts and finished PDFs."""
    if job.sheet.pages_per_sheet:
        return int(job.sheet.pages_per_sheet)
    large_stock = str(job.sheet.paper).upper() in ("A4", "A3", "LETTER")
    if job.mode == "booklet":
        return 16 if large_stock else 8
    if job.mode == "nup":
        return 4
    if job.mode == "labels":
        return 21 if large_stock else 12
    return None


def resolve(job, style: Style) -> Geometry:
    """Build the Geometry for a job."""
    sheet = job.sheet
    content = job.content
    p: Paper = get_paper(sheet.paper)
    mode = job.mode
    notes: list[str] = []
    duplex = sheet_duplex(job)
    if duplex != bool(sheet.duplex):
        notes.append(f"{mode} needs both sheet sides – duplex forced" if duplex else
                     f"{mode} uses only one sheet side – printed single-sided")

    wanted = canonical_orientation(mode)
    orientation = sheet.orientation
    if orientation != "auto" and wanted and orientation != wanted:
        notes.append(f"{mode} is designed for {wanted}; printing {orientation}")

    def dims(ori: str) -> tuple[float, float]:
        return p.landscape if ori == "landscape" else p.portrait

    # ------------------------------------------------------------- grid + sheet
    cols = rows = 1
    if mode == "pages":
        ori = "portrait" if orientation == "auto" else orientation
        sheet_w, sheet_h = dims(ori)
    elif mode in ("zine", "pocketfold"):
        cols, rows = template_grid(mode)
        ori = (wanted or "portrait") if orientation == "auto" else orientation
        sheet_w, sheet_h = dims(ori)
    else:
        per_sheet = default_pages_per_sheet(job) or 4
        per_face = max(1, per_sheet // (2 if duplex else 1))
        even_cols = mode == "booklet"
        if any(value is not None and value < 1 for value in (sheet.cols, sheet.rows)):
            field = "sheet.cols" if sheet.cols is not None and sheet.cols < 1 else "sheet.rows"
            raise LayoutError(field, "Grid dimensions must be at least one.")
        ori_list = ("portrait", "landscape") if orientation == "auto" else (orientation,)
        candidates = []
        for ori_c in ori_list:
            w, h = dims(ori_c)
            if sheet.cols or sheet.rows:
                c = int(sheet.cols or max(1, per_face // sheet.rows))
                if even_cols and not sheet.cols:
                    c = max(2, c - c % 2)
                r = int(sheet.rows or max(1, per_face // c))
                if c * r != per_face:
                    notes.append(f"grid {c}x{r} does not match {per_sheet} pages "
                                 f"per sheet ({per_face} per printed side)")
            else:
                c, r, _ = split_grid(per_face, w, h, even_cols=even_cols)
            score = (round(grid_score(c, r, w, h), 6), 0 if ori_c == "portrait" else 1)
            candidates.append((score, ori_c, w, h, c, r))
        candidates.sort(key=lambda t: t[0])
        _, ori, sheet_w, sheet_h, cols, rows = candidates[0]
        if even_cols and cols % 2:
            raise LayoutError("sheet.cols", "A booklet needs an even number of grid columns.")
    orientation = ori
    pages_per_face = cols * rows
    pages_per_sheet = pages_per_face * (2 if duplex else 1)
    gap = float(sheet.gap_mm or 0)
    inset = float(sheet.sheet_margin_mm or 0)
    cell_width, cell_height = sheet_w / cols, sheet_h / rows
    cell_limit = min(cell_width, cell_height)
    if not math.isfinite(gap) or not 0 <= gap < cell_limit:
        raise LayoutError("sheet.gap_mm", f"Gap must be non-negative and smaller than {cell_limit:.2f} mm.")
    if not math.isfinite(inset) or not 0 <= 2 * inset < cell_limit - gap:
        raise LayoutError("sheet.sheet_margin_mm",
                          f"Printer inset must be non-negative and smaller than {(cell_limit - gap) / 2:.2f} mm.")
    if mode in ("nup", "labels", "booklet") and sheet.pages_per_sheet and sheet.pages_per_sheet != pages_per_sheet:
        notes.append(f"Requested {sheet.pages_per_sheet} pages per sheet; the grid places {pages_per_sheet}.")
    if mode == "labels":
        if not 1 <= (sheet.label_start_slot or 1) <= pages_per_face:
            raise LayoutError("sheet.label_start_slot", f"Choose a position from 1 to {pages_per_face}.")
        if sheet.label_count is not None and sheet.label_count < 1:
            raise LayoutError("sheet.label_count", "Label count must be at least one.")
        if sheet.label_fill not in ("sequential", "repeat"):
            raise LayoutError("sheet.label_fill", "Choose repeat or sequential label contents.")

    # ------------------------------------------------------- logical page size
    rotate_page = False
    if mode == "pages":
        page_w, page_h = sheet_w, sheet_h
    else:
        page_w, page_h = sheet_w / cols, sheet_h / rows
        cell_landscape = (sheet_w / cols) > (sheet_h / rows)
        if mode == "nup" and getattr(sheet, "auto_rotate", False) and cell_landscape:
            # keep the logical page portrait and turn it on the cell: the page shape
            # changes and `impose` rotates each placed page 90° to match the cell
            page_w, page_h = page_h, page_w
            rotate_page = True
    trim_w = float(sheet.trim_width_mm or 0)
    trim_h = float(sheet.trim_height_mm or 0)
    for field, part in (("sheet.trim_width_mm", trim_w), ("sheet.trim_height_mm", trim_h)):
        if not math.isfinite(part) or part < 0:
            raise LayoutError(field, "Finished panel dimensions must be finite and non-negative.")
    if bool(trim_w) != bool(trim_h):
        raise LayoutError("sheet.trim_height_mm" if trim_w else "sheet.trim_width_mm",
                          "Enter both finished panel dimensions.")
    if trim_w:
        page_w, page_h = trim_w, trim_h
    if sheet.fit not in ("auto", "actual-size", "fit"):
        raise LayoutError("sheet.fit", "Choose automatic, actual-size, or fit placement.")
    inset_space = gap + 2 * inset
    available = cell_width - inset_space, cell_height - inset_space
    oriented = (page_h, page_w) if rotate_page else (page_w, page_h)
    if sheet.fit == "actual-size" and any(w - a > 1e-6 for w, a in zip(oriented, available)):
        raise LayoutError("sheet.fit", f"The panel cannot fit at actual size inside the "
                          f"{available[0]:.1f} × {available[1]:.1f} mm printable cell.")
    if sheet.fit == "fit" or trim_w and sheet.fit == "auto":
        scale = min(a / w for w, a in zip(oriented, available))
        if abs(scale - 1) > 0.001:
            notes.append(f"Panel fit scales artwork to {scale:.1%} of its finished size.")

    # ------------------------------------------------------------------ margins
    ratio = _length_var(style.var("--mdp-margin-ratio"), 0.028)
    if content.margins_mm:
        m = [float(x) for x in content.margins_mm]
        if len(m) == 1:
            m = m * 4
        if len(m) != 4:
            raise ValueError("margins_mm must have 1 or 4 values [top,right,bottom,left]")
        margins = (m[0], m[1], m[2], m[3])
    else:
        base = _clamp(ratio * min(page_w, page_h), 1.0, 14.0)
        if content.bleed_mm:
            base = max(0.0, base - float(content.bleed_mm))
        margins = (base, base, base, base)
    usable = page_w - margins[1] - margins[3]
    if usable <= 0 or page_h - margins[0] - margins[2] <= 0:
        raise LayoutError("content.margins_explicit", "Page margins leave no space for text in this layout.")
    if usable < 12:
        notes.append("margins leave less than 12 mm of type width")

    # ------------------------------------------------------------ content columns
    col_gap = content.column_gap_mm
    if col_gap is None:
        col_gap = _length_var(style.var("--mdp-column-gap"), 1.0)
    col_gap = max(0.0, float(col_gap))

    columns = content.columns or style.default_columns or 1
    max_cols = max(1, int((usable + col_gap) // (12 + col_gap)))
    if columns > max_cols:
        notes.append(f"{columns} columns are too narrow for {page_w:.1f}mm; "
                     f"limited to {max_cols}")
        columns = max_cols
    if columns > 1 and (usable - (columns - 1) * col_gap) / columns < 12:
        notes.append("column width under 12 mm")

    # ------------------------------------------------------------ typographic scale
    if job.renderer == "dense":
        scale = 1.0
    elif content.scale_override:
        scale = float(content.scale_override)
    elif content.auto_scale:
        ref = get_paper(style.ref or "A7")
        ref_area = ref.w_mm * ref.h_mm
        area = page_w * page_h
        scale = (area / ref_area) ** float(content.scale_exponent)
    else:
        scale = 1.0
    scale = _clamp(scale, 0.45, 2.6)
    # keep the resulting body size inside a printable window unless asked otherwise
    if job.renderer != "dense" and content.body_size_pt is None and not content.scale_override:
        base_pt = style.base_pt() or 5.0
        if base_pt * scale > 16.0:
            scale = 16.0 / base_pt
            notes.append(f"scaling limited to x{scale:.2f} (otherwise "
                         f"{base_pt * scale:.1f} pt body size)")
        elif base_pt * scale < 2.2:
            scale = 2.2 / base_pt
            notes.append(f"scaling raised to x{scale:.2f} (otherwise "
                         f"{base_pt * scale:.2f} pt body size)")
        scaled = base_pt * scale
        if scaled < 3.4:
            notes.append(f"body size {scaled:.2f} pt is very small for a booklet – "
                         f"set --body-size or choose a style meant for A7")

    geom = Geometry(
        mode=mode, page_w_mm=page_w, page_h_mm=page_h, sheet_w_mm=sheet_w,
        sheet_h_mm=sheet_h, orientation=orientation, cols=cols, rows=rows,
        margins=margins, content_columns=int(columns), column_gap_mm=col_gap,
        column_rule=content.column_rule, pages_per_face=pages_per_face,
        pages_per_sheet=pages_per_sheet, duplex=duplex, rotate_page=rotate_page,
        scale=scale, margin_ratio=ratio, notes=notes, sheet_paper=sheet.paper.upper(),
        page_paper_name="",
        # the @page :left/:right rules need it; the type width stays what `margins` says
        binding_mm=float(getattr(content, "binding_mm", 0.0) or 0.0),
    )
    geom.page_paper_name = geom.nearest_paper_name()
    return geom
