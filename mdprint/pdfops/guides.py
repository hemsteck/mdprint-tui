"""PDF guides, cut marks and helper lines."""
from __future__ import annotations

from .common import GRAY, LIGHT, PT_PER_MM, VERY_LIGHT, fitz


def _dashed_line(page, p1, p2, *, color=LIGHT, width=0.25, dash="[2 2] 0"):
    shape = page.new_shape()
    shape.draw_line(fitz.Point(*p1), fitz.Point(*p2))
    shape.finish(color=color, width=width, dashes=dash, lineCap=0)
    shape.commit()


def _solid_line(page, p1, p2, *, color=VERY_LIGHT, width=0.3):
    shape = page.new_shape()
    shape.draw_line(fitz.Point(*p1), fitz.Point(*p2))
    shape.finish(color=color, width=width)
    shape.commit()


def draw_grid_guides(page, geom, kind: str, *, tick_mm: float = 4.0,
                     cut_lines: list[dict] | None = None):
    """Draw fold ticks/lines, cell frames, corner marks and cut lines.

    kind: none | style | fold | fold+cut | crop | frame
    """
    if kind == "none":
        return
    w = geom.sheet_w_mm * PT_PER_MM
    h = geom.sheet_h_mm * PT_PER_MM
    tick = tick_mm * PT_PER_MM
    cx = [geom.sheet_w_mm * PT_PER_MM * i / geom.cols for i in range(1, geom.cols)]
    ry = [geom.sheet_h_mm * PT_PER_MM * i / geom.rows for i in range(1, geom.rows)]

    if kind in ("style", "fold", "fold+cut"):
        full = kind in ("fold", "fold+cut")
        for x in cx:
            if full:
                _dashed_line(page, (x, 0), (x, h))
            else:
                _dashed_line(page, (x, 0), (x, tick))
                _dashed_line(page, (x, h - tick), (x, h))
        for y in ry:
            if full:
                _dashed_line(page, (0, y), (w, y))
            else:
                _dashed_line(page, (0, y), (tick, y))
                _dashed_line(page, (w - tick, y), (w, y))
    if kind == "frame":
        for i in range(geom.cols):
            for j in range(geom.rows):
                rect = fitz.Rect(i * w / geom.cols, j * h / geom.rows,
                                 (i + 1) * w / geom.cols, (j + 1) * h / geom.rows)
                _solid_line(page, (rect.x0, rect.y0), (rect.x1, rect.y0))
                _solid_line(page, (rect.x0, rect.y1), (rect.x1, rect.y1))
                _solid_line(page, (rect.x0, rect.y0), (rect.x0, rect.y1))
                _solid_line(page, (rect.x1, rect.y0), (rect.x1, rect.y1))
    if kind == "crop":
        arm = 2.2 * PT_PER_MM
        for i in range(geom.cols + 1):
            for j in range(geom.rows + 1):
                x = i * w / geom.cols
                y = j * h / geom.rows
                x0, x1 = max(0, x - arm), min(w, x + arm)
                y0, y1 = max(0, y - arm), min(h, y + arm)
                _solid_line(page, (x0, y), (x1, y), color=LIGHT)
                _solid_line(page, (x, y0), (x, y1), color=LIGHT)
    if cut_lines:
        for cut in cut_lines:
            orientation = cut.get("orientation", "h")
            at = float(cut.get("at", 0.5))
            start = float(cut.get("start", 0.0))
            end = float(cut.get("end", 1.0))
            if orientation == "h":
                y = at * h
                _dashed_line(page, (start * w, y), (end * w, y), color=GRAY,
                             width=0.4, dash="[3 2] 0")
            else:
                x = at * w
                _dashed_line(page, (x, start * h), (x, end * h), color=GRAY,
                             width=0.4, dash="[3 2] 0")


def draw_cell_marks(page, rects, style: str = "corners", arm_mm: float = 3.0):
    """Registration marks at every cell corner: 'corners' (L) or 'crosses' (+)."""
    if style == "none":
        return
    arm = arm_mm * PT_PER_MM
    for rect in rects:
        for (x, y, sx, sy) in ((rect.x0, rect.y0, 1, 1), (rect.x1, rect.y0, -1, 1),
                               (rect.x0, rect.y1, 1, -1), (rect.x1, rect.y1, -1, -1)):
            if style == "crosses":
                _solid_line(page, (x - arm, y), (x + arm, y), color=LIGHT)
                _solid_line(page, (x, y - arm), (x, y + arm), color=LIGHT)
            else:
                _solid_line(page, (x, y), (x + sx * arm, y), color=LIGHT)
                _solid_line(page, (x, y), (x, y + sy * arm), color=LIGHT)
