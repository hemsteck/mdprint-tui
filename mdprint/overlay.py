"""Type-area overlay — one implementation for screen and PDF.

The preview draws it with Tk, the builder stamps it into the PDF; both take their
rectangles from here, so the window and the printed control sheet cannot disagree.
Everything is in millimetres, in the coordinate space of the page being covered.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pymupdf as fitz

from .paper import PT_PER_MM

#: one logical (reading) page: type area + column rules in mm
RectMM = tuple[float, float, float, float]
SegmentMM = tuple[tuple[float, float], tuple[float, float]]

#: colours shared by the preview and the PDF stamp
AREA_COLOUR = (1.0, 0.30, 0.43)          # red: type area and column rules
CELL_COLOUR = (0.29, 0.56, 0.85)         # blue: sheet cells of a multi-page sheet
RULER_COLOUR = (0.45, 0.45, 0.48)        # grey: mm rulers along the edges
AREA_DASH = "[3 3] 0"
RULE_DASH = "[1 3] 0"
CELL_DASH = "[4 4] 0"
RULER_MINOR_MM = 5.0                     # tick spacing
RULER_LABEL_MM = 20.0                    # every second major tick gets a number

#: selectable content of the overlay, in cumulative levels
PARTS = ("area", "columns", "cells", "rulers")
LEVELS: dict[str, tuple[str, ...]] = {
    "off": (),
    "area": ("area",),
    "area+columns": ("area", "columns"),
    "area+columns+cells": ("area", "columns", "cells"),
    "all": ("area", "columns", "cells", "rulers"),
}
OVERLAY_CHOICES = tuple(LEVELS)
DEFAULT_LEVEL = "area+columns+cells"
_ALL_PARTS = LEVELS["all"]


def parts(value) -> tuple[str, ...]:
    """Guide parts from a job field value: level name, legacy bool, or '+'-list.

    Accepts everything a stored job may contain (older jobs used a boolean), so a
    preset written before this option existed keeps working.
    """
    if isinstance(value, bool):
        return LEVELS[DEFAULT_LEVEL] if value else ()
    text = str(value or "").strip().lower()
    if text in ("", "off", "none", "aus", "false", "0", "no", "nein"):
        return ()
    if text in ("true", "1", "on", "an", "yes", "ja"):
        return LEVELS[DEFAULT_LEVEL]
    if text in LEVELS:
        return LEVELS[text]
    wanted = {piece.strip() for piece in text.replace(",", "+").split("+") if piece.strip()}
    return tuple(part for part in PARTS if part in wanted)


def level(value) -> str:
    """Canonical level name for a field value ('off' when nothing is selected)."""
    chosen = parts(value)
    for name, combination in LEVELS.items():
        if combination == chosen:
            return name
    return "+".join(chosen) or "off"


@dataclass
class GuideBox:
    """One page or sheet cell with the type area that belongs inside it."""

    cell: RectMM
    area: RectMM
    rules: list[SegmentMM] = field(default_factory=list)
    rotated: bool = False


def _column_rules(area: RectMM, columns: int, gap_mm: float,
                  rotated: bool) -> list[SegmentMM]:
    if columns <= 1:
        return []
    x0, y0, x1, y1 = area
    span = (y1 - y0) if rotated else (x1 - x0)
    column_w = (span - (columns - 1) * gap_mm) / columns
    rules: list[SegmentMM] = []
    for n in range(1, columns):
        offset = n * (column_w + gap_mm)
        if rotated:
            y = y0 + offset
            rules.append(((x0, y), (x1, y)))
        else:
            x = x0 + offset
            rules.append(((x, y0), (x, y1)))
    return rules


def _insets(geom) -> tuple[float, float, float, float]:
    return geom.margins          # top, right, bottom, left


def sheet_cells(geom, gap_mm: float = 0.0) -> tuple[float, float]:
    cols, rows = (geom.cols or 1), (geom.rows or 1)
    gap = float(gap_mm or 0.0)
    cell_w = (geom.sheet_w_mm - gap * (cols - 1)) / cols
    cell_h = (geom.sheet_h_mm - gap * (rows - 1)) / rows
    return cell_w, cell_h


def page_guides(geom) -> list[GuideBox]:
    """The single logical page: its type area and column rules (exact in mm)."""
    w_mm, h_mm = geom.page_w_mm, geom.page_h_mm
    mt, mr, mb, ml = _insets(geom)
    area = (ml, mt, w_mm - mr, h_mm - mb)
    return [GuideBox(cell=(0.0, 0.0, w_mm, h_mm), area=area,
                     rules=_column_rules(area, geom.content_columns or 1,
                                         float(geom.column_gap_mm or 0.0), False))]


def sheet_guides(geom, gap_mm: float = 0.0, *,
                 rotations: dict | None = None, face_index: int = 0) -> list[GuideBox]:
    """Every cell of one sheet face with the type area inside it.

    `rotations` is the imposition's real per-cell rotation map
    (``{(face, row, col): degrees}``, from ``impose.slot_rotations``).  Only 90/270
    turn the boxes; the fold templates use 0/180, where the type area is unchanged —
    the orientation derived from page vs cell stays the fallback for plain modes.
    """
    cols, rows = (geom.cols or 1), (geom.rows or 1)
    gap = float(gap_mm or 0.0)
    cell_w, cell_h = sheet_cells(geom, gap)
    mt, mr, mb, ml = _insets(geom)
    page_landscape = geom.page_w_mm > geom.page_h_mm
    boxes: list[GuideBox] = []
    for row in range(rows):
        for col in range(cols):
            x0 = col * (cell_w + gap)
            y0 = row * (cell_h + gap)
            cell = (x0, y0, x0 + cell_w, y0 + cell_h)
            # content is rotated within the cell when the cell lies the other way round
            rotated = cols * rows > 1 and (cell_w > cell_h) != page_landscape
            if rotations:
                angle = int(rotations.get((face_index, row, col), 0) or 0) % 360
                rotated = angle in (90, 270)
            insets = (ml, mt, mr, mb) if not rotated else (mt, mr, mb, ml)
            area = (x0 + insets[0], y0 + insets[1],
                    x0 + cell_w - insets[2], y0 + cell_h - insets[3])
            boxes.append(GuideBox(cell=cell, area=area, rotated=rotated,
                                  rules=_column_rules(area, geom.content_columns or 1,
                                                      float(geom.column_gap_mm or 0.0),
                                                      rotated)))
    return boxes


def placed_guides(geom, placements) -> list[GuideBox]:
    """Transform the logical guides into each final artwork rectangle."""
    guide, = page_guides(geom)
    boxes = []
    for cell, rotation in placements:
        x0, y0, x1, y1 = cell

        def place(point):
            u, v = point[0] / geom.page_w_mm, point[1] / geom.page_h_mm
            a, b = ((u, v), (v, 1 - u), (1 - u, 1 - v), (1 - v, u))[(rotation // 90) % 4]
            return x0 + a * (x1 - x0), y0 + b * (y1 - y0)

        left, top, right, bottom = guide.area
        a, b = place((left, top)), place((right, bottom))
        area = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
        boxes.append(GuideBox(cell=cell, area=area,
                              rules=[(place(start), place(end)) for start, end in guide.rules],
                              rotated=bool(rotation % 180)))
    return boxes


def guide_note(geom, *, reader: bool, gap_mm: float = 0.0) -> str:
    """Human-readable summary of what the overlay shows (preview + PDF metadata)."""
    from .presets import columns_text
    mt, mr, mb, ml = _insets(geom)
    text = (f"Margins {mt:g}/{mr:g}/{mb:g}/{ml:g} mm · "
            f"{columns_text(geom.content_columns or 0)}")
    if reader:
        return text + " · reading page (exact)"
    cols, rows = (geom.cols or 1), (geom.rows or 1)
    if cols * rows > 1:
        return text + f" · {cols}×{rows} cells · sheet (cells)"
    return text + " · sheet (exact)"


def ruler_ticks(geom, *, reader: bool,
                minor_mm: float = RULER_MINOR_MM,
                label_mm: float = RULER_LABEL_MM) -> list[tuple[SegmentMM, str]]:
    """mm ticks along the top and left edge: ((segment), label).

    Tick lengths: 2.5 mm, every second tick 4 mm; every `label_mm` carries its value.
    Useful to judge margins without a ruler on the desk.
    """
    width_mm = (geom.page_w_mm if reader else geom.sheet_w_mm) or 1.0
    height_mm = (geom.page_h_mm if reader else geom.sheet_h_mm) or 1.0
    ticks: list[tuple[SegmentMM, str]] = []
    step = max(1.0, float(minor_mm))
    index = 1
    value = step
    while value < width_mm - 1e-6:                      # top edge, downwards
        length = 4.0 if index % 2 == 0 else 2.5
        label = f"{value:g}" if abs(value % label_mm) < 1e-6 else ""
        ticks.append((((value, 0.0), (value, length)), label))
        value += step
        index += 1
    value, index = step, 1
    while value < height_mm - 1e-6:                     # left edge, rightwards
        length = 4.0 if index % 2 == 0 else 2.5
        label = f"{value:g}" if abs(value % label_mm) < 1e-6 else ""
        ticks.append((((0.0, value), (length, value)), label))
        value += step
        index += 1
    return ticks


def hex_colour(rgb: tuple[float, float, float]) -> str:
    """Tk needs a hex string where PyMuPDF takes floats."""
    return "#" + "".join(f"{max(0, min(255, int(round(v * 255)))):02x}" for v in rgb)


# --------------------------------------------------------------------------- PDF
def _pt(value: float) -> float:
    return value * PT_PER_MM


def _rect_mm(rect: RectMM) -> fitz.Rect:
    x0, y0, x1, y1 = rect
    return fitz.Rect(_pt(x0), _pt(y0), _pt(x1), _pt(y1))


def _draw_rulers(page, geom, *, reader: bool, width: float = 0.35,
                 labels: bool = False) -> int:
    """Tick rulers along the top and the left edge.

    `labels=False` (the PDF case) draws ticks only: numbers in the margin would sit
    inside the page's text layer, where they pollute text extraction and any
    text-based proof of the imposition.  The tick rhythm carries the scale instead
    (2.5 mm ticks, one of 4 mm every 10 mm); the preview prints the numbers.
    """
    ticks = ruler_ticks(geom, reader=reader)
    for ((ax, ay), (bx, by)), label in ticks:
        page.draw_line(fitz.Point(_pt(ax), _pt(ay)), fitz.Point(_pt(bx), _pt(by)),
                       color=RULER_COLOUR, width=width)
        if not label or not labels:
            continue
        if ax == bx:                                   # vertical tick = top edge
            page.insert_text(fitz.Point(_pt(ax) - 1.4, _pt(max(by, 4.0)) + 3.2), label,
                             fontsize=3.4, color=RULER_COLOUR)
        else:                                          # horizontal tick = left edge
            page.insert_text(fitz.Point(_pt(max(bx, 4.0)) + 0.8, _pt(ay) + 1.2), label,
                             fontsize=3.4, color=RULER_COLOUR)
    return len(ticks)


def draw_page_overlay(page, geom, *, width: float = 0.45,
                      colour: tuple[float, float, float] = AREA_COLOUR,
                      parts: tuple[str, ...] | str | bool | None = None) -> int:
    """Draw the selected guides of a logical page onto a PDF page."""
    chosen = _ALL_PARTS if parts is None else _parts_of(parts)
    drawn = 0
    if "area" in chosen or "columns" in chosen:
        for box in page_guides(geom):
            if "area" in chosen:
                page.draw_rect(_rect_mm(box.area), color=colour, width=width,
                               dashes=AREA_DASH)
            if "columns" in chosen:
                for (ax, ay), (bx, by) in box.rules:
                    page.draw_line(fitz.Point(_pt(ax), _pt(ay)),
                                   fitz.Point(_pt(bx), _pt(by)),
                                   color=colour, width=width, dashes=RULE_DASH)
            drawn += 1
    if "rulers" in chosen:
        _draw_rulers(page, geom, reader=True)
    return drawn


def draw_sheet_cells(page, geom, gap_mm: float = 0.0, *, width: float = 0.4,
                     colour: tuple[float, float, float] = CELL_COLOUR,
                     parts: tuple[str, ...] | str | bool | None = None,
                     rotations: dict | None = None, face_index: int = 0,
                     area_colour: tuple[float, float, float] = AREA_COLOUR,
                     area_width: float = 0.45, placements=None) -> int:
    """Draw the cell outlines of one imposed sheet face (multi-cell sheets only).

    With `rotations` (the imposition's own map) the per-cell boxes follow the real
    placement, so a template that turns a panel is drawn the way it prints.
    """
    chosen = _ALL_PARTS if parts is None else _parts_of(parts)
    boxes = (placed_guides(geom, placements) if placements is not None
             else sheet_guides(geom, gap_mm, rotations=rotations, face_index=face_index))
    if len(boxes) <= 1:
        return 0
    if "cells" not in chosen and "area" not in chosen and "columns" not in chosen:
        return 0
    for box in boxes:
        if "cells" in chosen:
            page.draw_rect(_rect_mm(box.cell), color=colour, width=width, dashes=CELL_DASH)
        if "area" in chosen:
            page.draw_rect(_rect_mm(box.area), color=area_colour, width=area_width,
                           dashes=AREA_DASH)
        if "columns" in chosen:
            for (ax, ay), (bx, by) in box.rules:
                page.draw_line(fitz.Point(_pt(ax), _pt(ay)),
                               fitz.Point(_pt(bx), _pt(by)),
                               color=area_colour, width=area_width, dashes=RULE_DASH)
    if "rulers" in chosen:
        _draw_rulers(page, geom, reader=False)
    return len(boxes)


def stamp_type_area(src: str, out: str, geom, *, width: float = 0.45,
                    parts: tuple[str, ...] | str | bool | None = None) -> int:
    """Copy `src` to `out`, stamping the selected guides on every logical page."""
    doc = fitz.open(str(src))
    try:
        drawn = sum(draw_page_overlay(page, geom, width=width, parts=parts)
                    for page in doc)
        doc.set_metadata({**doc.metadata,
                          "keywords": "mdprint type-area guides"})
        doc.save(out, garbage=4, deflate=True)
    finally:
        doc.close()
    return drawn


def _parts_of(value) -> tuple[str, ...]:
    return value if isinstance(value, tuple) else parts(value)


def overlay_enabled(job) -> bool:
    return bool(parts(getattr(job.sheet, "guides_overlay", "")))
