"""Bleed and crop marks: the margin a printed sheet carries outside the trimmed page.

A print-ready sheet has three nested rectangles:

* the **MediaBox** — the sheet the printer actually handles,
* the **BleedBox** — where the ink may go, the trim plus the bleed,
* the **TrimBox** — the finished page, where the sheet is cut.

Nothing else in the program has to know about them.  `impose` builds every sheet at *paper*
size and draws in trim coordinates — cells, guides, overlays, cell marks — which is what keeps
those features independent of the bleed.  `grow()` then puts the margin around that drawing:
it enlarges the boxes in the PDF and prepends one translation to the page's content stream, so
the printed area moves with the box and still lands exactly on the trim.

Crop marks are drawn in trim coordinates as well, at *negative* positions.  That is the whole
trick: a mark cannot print inside the trim area because it is placed outside it by
construction, not by a check that could be forgotten.  `mark_segments()` is the pure geometry
(the tests assert on it), `draw_crop_marks()` puts it on the page.
"""

from __future__ import annotations

import pymupdf as fitz

from .spec import CROP_MARKS

#: The room a crop mark needs outside the trim edge, gap plus arm, in millimetres.  A bleed
#: smaller than this still gets this margin: a mark that cannot sit outside the trim is not a
#: crop mark, it is a scratch in the artwork.
MARK_MIN_MM = 3.0
#: How the available margin is spent: a gap from the trim edge, then the arm that is drawn.
#: The two shares add up to 0.9, so at the 3 mm minimum the outermost point sits 0.3 mm inside
#: the media edge and is never clipped by rounding.
MARK_GAP_SHARE = 0.34
MARK_ARM_SHARE = 0.56
#: Crop marks are functional marks, not guides: they print in solid black so the bindery can
#: see them on a laser proof as well as on the plate.
MARK_COLOR = (0.0, 0.0, 0.0)
MARK_WIDTH = 0.3


def _style(value: str) -> str:
    """The validated crop-mark style — an unknown name is an error, not a silent 'off'."""
    style = (value or "off").strip().lower()
    if style not in CROP_MARKS:
        raise ValueError(f"crop_marks must be one of {CROP_MARKS}, not {value!r}")
    return style


def margin_mm(bleed_mm: float, crop_marks: str) -> float:
    """How far the media box grows beyond the trim, in mm (0 means: leave the sheet alone).

    The bleed alone decides it, except that the crop marks need somewhere to live: when the
    bleed is smaller than a mark needs (or there is none), the margin is `MARK_MIN_MM`
    instead, because a mark outside the trim cannot overlap it and a page cannot grow inwards.
    """
    style = _style(crop_marks)
    bleed = max(0.0, float(bleed_mm or 0.0))
    if style == "off":
        return bleed
    return max(bleed, MARK_MIN_MM)


def gap_arm_pt(margin_pt: float) -> tuple[float, float]:
    """(gap from the trim edge, arm length) in points, inside a margin of ``margin_pt``."""
    margin = max(0.0, float(margin_pt or 0.0))
    return margin * MARK_GAP_SHARE, margin * MARK_ARM_SHARE


def mark_segments(trim: fitz.Rect, style: str,
                  gap_pt: float, arm_pt: float) -> list[tuple[fitz.Point, fitz.Point]]:
    """The mark lines for a style, in the page's trim coordinates.

    ``corner`` is the four L-shaped corner marks (two arms each); ``full`` adds one register
    tick at each edge midpoint.  Every coordinate lies outside ``trim``: the gap pushes the
    first point away from the edge, so no segment can touch the trimmed page.
    """
    style = _style(style)
    if style == "off":
        return []
    gap, arm = max(0.0, gap_pt), max(0.0, arm_pt)
    segments: list[tuple[fitz.Point, fitz.Point]] = []
    for corner_x, sx in ((trim.x0, -1.0), (trim.x1, 1.0)):
        for corner_y, sy in ((trim.y0, -1.0), (trim.y1, 1.0)):
            # the L: both arms start at the same point, one gap out on both axes
            segments.append((fitz.Point(corner_x + sx * gap, corner_y + sy * gap),
                             fitz.Point(corner_x + sx * (gap + arm), corner_y + sy * gap)))
            segments.append((fitz.Point(corner_x + sx * gap, corner_y + sy * gap),
                             fitz.Point(corner_x + sx * gap, corner_y + sy * (gap + arm))))
    if style == "full":
        mid_x = (trim.x0 + trim.x1) / 2
        mid_y = (trim.y0 + trim.y1) / 2
        segments += [
            (fitz.Point(mid_x, trim.y0 - gap), fitz.Point(mid_x, trim.y0 - gap - arm)),
            (fitz.Point(mid_x, trim.y1 + gap), fitz.Point(mid_x, trim.y1 + gap + arm)),
            (fitz.Point(trim.x0 - gap, mid_y), fitz.Point(trim.x0 - gap - arm, mid_y)),
            (fitz.Point(trim.x1 + gap, mid_y), fitz.Point(trim.x1 + gap + arm, mid_y)),
        ]
    return segments


def draw_crop_marks(page, trim: fitz.Rect, style: str, *,
                    gap_pt: float, arm_pt: float) -> int:
    """Draw the marks on ``page`` and return how many paths were added.

    One shape per segment, so the drawing count a caller reads back with
    ``page.get_drawings()`` rises by exactly the number of marks — the test asserts that
    number rather than trusting that something was drawn.
    """
    segments = mark_segments(trim, style, gap_pt, arm_pt)
    for start, end in segments:
        shape = page.new_shape()
        shape.draw_line(start, end)
        shape.finish(color=MARK_COLOR, width=MARK_WIDTH)
        shape.commit()
    return len(segments)


def _box(x0: float, y0: float, x1: float, y1: float) -> str:
    return f"[{x0:.4f} {y0:.4f} {x1:.4f} {y1:.4f}]"


def translate(doc, page, dx: float, dy: float) -> None:
    """Translate the page content in PDF coordinates without changing its boxes."""
    for xref in page.get_contents()[:1]:
        stream = doc.xref_stream(xref) or b""
        doc.update_stream(xref, b"1 0 0 1 %.4f %.4f cm\n" % (dx, dy) + stream)


def grow(doc, page, *, margin_pt: float, bleed_pt: float = 0.0) -> None:
    """Grow the page's boxes by ``margin_pt`` and move its content out with them.

    ``page`` is a sheet built at paper size: its MediaBox *is* the trim area and all of its
    content lives in trim coordinates.  After this call

    * the MediaBox and CropBox are ``paper + 2 × margin`` and start at (0, 0),
    * the TrimBox is the paper, inset by ``margin`` on every side,
    * the BleedBox is the trim grown by the actual bleed (``bleed_pt``, which may be smaller
      than the margin when crop marks needed the extra room),

    and the content stream carries one translation of ``margin``, so the printed area is still
    the TrimBox.  All box values are written in PDF coordinates, where the origin is the
    bottom-left corner; the inset is symmetric, so the y values read the same.

    The shift goes in front of the *first* content stream only: PDF concatenates the streams of
    ``/Contents`` in order, and a ``cm`` stays in force until a ``Q`` restores the state it ran
    against, so one operator moves everything — the placed pages, the guides, the marks.
    """
    margin = max(0.0, float(margin_pt or 0.0))
    if margin <= 0:
        return
    width, height = page.rect.width, page.rect.height
    media_w, media_h = width + 2 * margin, height + 2 * margin
    translate(doc, page, margin, margin)
    doc.xref_set_key(page.xref, "MediaBox", _box(0, 0, media_w, media_h))
    doc.xref_set_key(page.xref, "CropBox", _box(0, 0, media_w, media_h))
    doc.xref_set_key(page.xref, "TrimBox", _box(margin, margin, margin + width, margin + height))
    bleed = max(0.0, min(float(bleed_pt or 0.0), margin))
    doc.xref_set_key(page.xref, "BleedBox",
                     _box(margin - bleed, margin - bleed,
                          margin + width + bleed, margin + height + bleed))
