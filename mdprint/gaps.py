"""Rank whitespace bands in a reading proof and suggest layout causes.

The analysis works from the rendered PDF and the planned column grid.  It does not
change the job: it classifies empty bands by likely cause (keep rule, hard break,
oversized block, short continuation, empty/balanced column) and ranks them by the
print area they waste so the largest opportunities appear first.
"""
from __future__ import annotations

from dataclasses import dataclass

import pymupdf as fitz

from .units import PT_PER_MM


@dataclass(frozen=True)
class GapFinding:
    page: int                 # 1-based reading page
    column: int               # 1-based column
    box: fitz.Rect
    area_mm2: float
    reason: str
    explanation: str
    suggestion: str

    @property
    def width_mm(self) -> float:
        return self.box.width / PT_PER_MM

    @property
    def height_mm(self) -> float:
        return self.box.height / PT_PER_MM

    def summary(self) -> str:
        return (f"{self.area_mm2:.1f} mm² · page {self.page} · column {self.column} · "
                f"{self.width_mm:.1f} × {self.height_mm:.1f} mm · {self.reason}")

    def detail(self) -> str:
        return f"{self.summary()}\n{self.explanation}\nSuggestion: {self.suggestion}"


def planned_columns(page, geometry):
    if geometry is None or page.rotation:
        return []
    width, height = geometry.page_w_mm * PT_PER_MM, geometry.page_h_mm * PT_PER_MM
    if abs(page.rect.width - width) > 2 or abs(page.rect.height - height) > 2:
        return []
    top, _, bottom, left = (margin * PT_PER_MM for margin in geometry.margins)
    column = geometry.column_w_mm * PT_PER_MM
    pitch = column + geometry.column_gap_mm * PT_PER_MM
    return [fitz.Rect(x, top, x + column, height - bottom)
            for x in (left + pitch * i for i in range(geometry.content_columns))]


def occupied_boxes(page):
    """Text line boxes and image boxes on a reading page (in page coordinates)."""
    boxes = []
    flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    rotation = page.rotation_matrix
    for block in page.get_text("dict", flags=flags)["blocks"]:
        for line in block.get("lines", ()):
            if not any(span["text"].strip() for span in line["spans"]):
                continue
            box = fitz.Rect(line["bbox"]) * rotation & page.rect
            if not box.is_empty:
                boxes.append(box)
    for image in page.get_image_info():
        box = fitz.Rect(image["bbox"]) * rotation & page.rect
        if not box.is_empty:
            boxes.append(box)
    return boxes


def empty_bands(columns, occupied, minimum_pt: float = 14.0):
    gaps = []
    for column in columns:
        bottom = column.y0
        bands = sorted((rect.y0, rect.y1) for box in occupied if not (rect := column & box).is_empty)
        for start, end in [*bands, (column.y1, column.y1)]:
            if start - bottom >= minimum_pt:
                gaps.append(fitz.Rect(column.x0, bottom, column.x1, start))
            bottom = max(bottom, end)
    return gaps


def classify_gap(gap: fitz.Rect, column: fitz.Rect, occupied, *, has_content_in_column: bool,
                 page_has_text: bool) -> tuple[str, str, str]:
    """Return (reason, explanation, suggestion) for one empty band."""
    inside = [box for box in occupied if not (column & box).is_empty]
    previous = [box for box in inside if box.y1 <= gap.y0 + 1]
    following = [box for box in inside if box.y0 >= gap.y1 - 1]
    if not has_content_in_column and page_has_text:
        return ("empty column",
                "This text column has no rendered content on the page.",
                "Check column balancing, explicit column breaks, or whether the block spans all columns.")
    if following and gap.y0 <= column.y0 + 2:
        height = gap.height / PT_PER_MM
        return ("keep rule",
                f"A block is kept whole or with its next element, leaving {height:.1f} mm at the top of the column.",
                "Allow that block to split, relax keep-with-next/together rules, or widen the following block.")
    if gap.y0 <= column.y0 + 2 and not previous:
        return ("hard break",
                "The column starts with empty space before the first block.",
                "Check explicit page/column breaks, chapter divider pages, or a forced recto start.")
    if previous:
        last = max(previous, key=lambda box: box.y1)
        if last.height > gap.height * 1.4 and last.height > 40:
            return ("oversized block",
                    f"A large block ({last.height / PT_PER_MM:.1f} mm tall) leaves {gap.height / PT_PER_MM:.1f} mm unused below it.",
                    "Try a wider span, smaller type floor, wrapping, or enabling table/code splitting.")
    if not following:
        return ("short continuation / balance",
                f"The column ends {gap.height / PT_PER_MM:.1f} mm before its bottom; content moved to the next column or page.",
                "Review column balance, explicit breaks, and keep rules near the end of this column.")
    return ("keep rule / fragmentation",
            "A block was pushed to the next column or page instead of filling this band.",
            "Relax keep-together rules, allow row/code splitting, or adjust the block span.")


def analyze_pdf(pdf, geometry, *, minimum_pt: float = 14.0) -> list[GapFinding]:
    """Rank empty bands across all reading pages by wasted area (largest first)."""
    findings: list[GapFinding] = []
    for page_number, page in enumerate(pdf, start=1):
        columns = planned_columns(page, geometry)
        if not columns:
            continue
        occupied = occupied_boxes(page)
        page_has_text = bool(occupied)
        for index, column in enumerate(columns, start=1):
            has_content = any(not (column & box).is_empty for box in occupied)
            for gap in empty_bands([column], occupied, minimum_pt=minimum_pt):
                reason, explanation, suggestion = classify_gap(
                    gap, column, occupied, has_content_in_column=has_content,
                    page_has_text=page_has_text)
                findings.append(GapFinding(
                    page=page_number, column=index, box=gap,
                    area_mm2=(gap.width / PT_PER_MM) * (gap.height / PT_PER_MM),
                    reason=reason, explanation=explanation, suggestion=suggestion))
    findings.sort(key=lambda finding: (-finding.area_mm2, finding.page, finding.column))
    return findings
