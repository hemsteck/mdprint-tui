"""A verso/recto spread: two logical pages side by side, the way they sit in the bound book.

Built as a *PDF* rather than a bitmap so the existing preview pane can show it unchanged: the
composed page is `2 x page + gutter` wide, and each source page keeps its own margins — so with
a binding margin set, the two inner margins face each other at the spine and you can see whether
the spread actually reads.
"""
from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

from .paper import PT_PER_MM

#: the gutter drawn between the two pages (a fold is not a gap, but a hairline reads better)
DEFAULT_GAP_MM = 2.0


def spread_pages(total: int, *, first: int = 2, cover: bool = True) -> tuple[int, int] | None:
    """Which two logical pages form a spread, or None when the document has no spread.

    A book's first spread is pages 2 and 3 — page 1 is a recto (the cover or the first page of
    text) and its verso is blank, so a "1 | 2" pair would show the wrong facing.  Without a
    cover page the honest first spread is 1 | 2.
    """
    left = max(1, first) if cover else 1
    if total < left + 1:
        return None
    return (left, left + 1)


def build_spread_pdf(src_pdf: str | Path, out_pdf: str | Path, *,
                     first: int = 2, gap_mm: float = DEFAULT_GAP_MM,
                     spine: bool = True) -> Path | None:
    """Write a one-page PDF holding pages `first` and `first + 1` of `src_pdf`.

    Returns None when the source has no such pair (a one-page document has no spread) — the
    caller then keeps showing the single page rather than an empty half.
    """
    src = fitz.open(src_pdf)
    try:
        pair = spread_pages(src.page_count, first=first)
        if pair is None:
            return None
        left, right = pair
        page_l, page_r = src[left - 1], src[right - 1]
        width = page_l.rect.width + page_r.rect.width + gap_mm * PT_PER_MM
        height = max(page_l.rect.height, page_r.rect.height)
        out = fitz.open()
        page = out.new_page(width=width, height=height)
        left_rect = fitz.Rect(0, 0, page_l.rect.width, page_l.rect.height)
        page.show_pdf_page(left_rect, src, left - 1)
        right_rect = fitz.Rect(left_rect.x1 + gap_mm * PT_PER_MM, 0,
                               width, page_r.rect.height)
        page.show_pdf_page(right_rect, src, right - 1)
        if spine:
            # the fold: a hairline so the eye reads two pages and not one wide one
            fold = fitz.Point(left_rect.x1 + gap_mm * PT_PER_MM / 2, 0)
            page.draw_line(fold, fitz.Point(fold.x, height),
                           color=(0.72, 0.72, 0.76), width=0.4, dashes="[2 3] 0")
        out.set_metadata({"title": f"spread {left}|{right}",
                          "subject": f"mdprint spread of {Path(src_pdf).name}"})
        target = Path(out_pdf)
        target.parent.mkdir(parents=True, exist_ok=True)
        out.save(str(target), garbage=4, deflate=True)
        out.close()
        return target
    finally:
        src.close()


def spread_note(left: int, right: int, *, binding_mm: float = 0.0) -> str:
    """The one-line caption under the pane: what the pair is, and what to look at."""
    inner = ("inner margins face the spine"
             + (f" ({binding_mm:.1f} mm of binding)" if binding_mm else ""))
    return f"spread {left} | {right} — {inner}"
