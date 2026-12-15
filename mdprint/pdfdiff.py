"""Compare two finished PDFs — the answer to \"did the change do what I meant?\".

Opening both PDFs and reading them is the only way to know: a settings digest or a page
count can be identical while a caption doubled, a guide line vanished or the text reflowed
onto a different page.  This module reads each PDF once into a small summary and compares the
summaries — never the bytes, which differ on every render — so the report names the first page
that actually changed and shows a line-based diff of it.

The four things compared are the four that a wrong change moves: the page count, the page
size(s), the extracted text (runs of whitespace collapsed) and the fonts embedded in each
document; plus a count of the vector drawings on page 1, a cheap canary for a guide, rule or
crop mark that was added or dropped without touching any text.

Nothing here writes a file or raises for a normal answer: a file that cannot be read comes back
as a summary with ``ok=False`` and a reason, and the CLI turns that into exit code 2.
"""
from __future__ import annotations

import difflib
import re
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

from .paper import PT_PER_MM

__all__ = ["PdfInfo", "read_pdf", "compare", "size_summary"]

WS = re.compile(r"\s+")
_SUBSET = re.compile(r"^[A-Z]{6}\+")            # the subset tag a font program carries
DIFF_WIDTH = 100


def collapse(text: str) -> str:
    """Every run of whitespace becomes one space, then the result is trimmed."""
    return WS.sub(" ", text or "").strip()


@dataclass
class PdfInfo:
    """The four facts a comparison needs, read from one PDF."""

    path: str
    ok: bool = True
    error: str = ""
    pages: int = 0
    page_sizes: list[list[float]] = field(default_factory=list)   # per page [w_mm, h_mm]
    texts: list[str] = field(default_factory=list)                # collapsed, per page
    fonts: list[str] = field(default_factory=list)                # sorted unique base names
    drawings_page1: int = 0

    def as_dict(self) -> dict:
        return {
            "path": self.path, "ok": self.ok, "error": self.error,
            "pages": self.pages,
            "page_sizes": [size_summary(self.page_sizes)] if self.ok else [],
            "fonts": list(self.fonts), "drawings_page1": self.drawings_page1,
        }


def _font_name(raw: str) -> str:
    """A base font name without its per-document subset tag (`ABCDEF+Arial` → `Arial`)."""
    return _SUBSET.sub("", (raw or "").strip()) or (raw or "").strip()


def read_pdf(path: str | Path) -> PdfInfo:
    """Read one PDF into a :class:`PdfInfo`.  A file that cannot be read has ``ok=False``."""
    target = Path(path).expanduser()
    info = PdfInfo(path=str(target))
    try:
        import pymupdf as fitz
    except ImportError as exc:                       # pymupdf is a hard dependency; still, say so
        info.ok, info.error = False, f"PyMuPDF is not available ({exc})"
        return info
    if not target.is_file():
        info.ok, info.error = False, "file not found"
        return info
    try:
        doc = fitz.open(str(target))
    except (fitz.FileDataError, fitz.EmptyFileError, RuntimeError, ValueError, OSError) as exc:
        info.ok, info.error = False, f"cannot read PDF ({exc})"
        return info
    try:
        info.pages = doc.page_count
        fonts: set[str] = set()
        for index in range(info.pages):
            page = doc[index]
            rect = page.rect
            info.page_sizes.append([round(rect.width / PT_PER_MM, 2),
                                    round(rect.height / PT_PER_MM, 2)])
            info.texts.append(collapse(page.get_text()))
            for entry in page.get_fonts():
                # (xref, ext, type, basefont, name, encoding, …) — basefont is at index 3
                if len(entry) > 3 and entry[3]:
                    fonts.add(_font_name(str(entry[3])))
        info.fonts = sorted(fonts)
        info.drawings_page1 = len(doc[0].get_drawings()) if info.pages else 0
    finally:
        doc.close()
    return info


def size_summary(sizes: list[list[float]]) -> str:
    """Ordered distinct page sizes, with a count when one size appears more than once."""
    if not sizes:
        return "(no pages)"
    seen: list[list[float]] = []
    counts: dict[tuple, int] = {}
    for size in sizes:
        key = (size[0], size[1])
        if key not in counts:
            seen.append(size)
        counts[key] = counts.get(key, 0) + 1
    parts = []
    for size in seen:
        label = f"{size[0]:.1f}\u00d7{size[1]:.1f} mm"
        count = counts[(size[0], size[1])]
        parts.append(label if count == 1 else f"{label} \u00d7{count}")
    return ", ".join(parts)


def _wrapped(text: str) -> list[str]:
    return textwrap.wrap(text, width=DIFF_WIDTH) or [""]


def _text_diff(a_text: str, b_text: str) -> tuple[int, str]:
    """(first differing wrapped line number, a short unified diff) for one page."""
    left, right = _wrapped(a_text), _wrapped(b_text)
    line_no = 0
    for index, (a_line, b_line) in enumerate(zip(left, right)):
        if a_line != b_line:
            line_no = index + 1
            break
    diff = difflib.unified_diff(left, right, fromfile="a", tofile="b", lineterm="", n=1)
    return line_no, "\n".join(list(diff)[:24])


def _first_differing_page(a: PdfInfo, b: PdfInfo) -> int:
    """1-based index of the first page whose text differs (or the shorter document's end)."""
    for index in range(max(a.pages, b.pages)):
        a_text = a.texts[index] if index < len(a.texts) else None
        b_text = b.texts[index] if index < len(b.texts) else None
        if a_text != b_text:
            return index + 1
    return 0


#: What the structural comparison actually looks at — and what it therefore cannot promise.
SCOPE_CHECKED = ("page count", "page sizes", "embedded fonts",
                 "page-1 vector drawing count", "extracted text")
SCOPE_NOT_CHECKED = ("vector colours/shapes beyond the page-1 drawing count",
                     "image content", "element positions")


def compare(a: PdfInfo, b: PdfInfo) -> dict:
    """Compare two summaries into a report a human or a script can read.

    ``identical`` keeps its legacy meaning for exit codes: *no differences in the checked
    properties*.  It is not a visual comparison — a red rectangle replaced by a blue one on
    page 2 is "identical" here — so ``scope`` names what was and was not looked at.
    """
    differences: list[str] = []
    if a.pages != b.pages:
        differences.append(f"page count: {a.pages} vs {b.pages}")
    if [tuple(s) for s in a.page_sizes] != [tuple(s) for s in b.page_sizes]:
        differences.append("page size(s) differ")
    if a.fonts != b.fonts:
        differences.append("embedded fonts differ")
    if a.drawings_page1 != b.drawings_page1:
        differences.append(f"page-1 vector drawings: {a.drawings_page1} vs {b.drawings_page1}")
    if a.texts != b.texts:
        page = _first_differing_page(a, b)
        differences.append(f"text differs (first on page {page})")

    page = _first_differing_page(a, b)
    diff_text = ""
    first_line = 0
    if page:
        a_text = a.texts[page - 1] if page - 1 < len(a.texts) else ""
        b_text = b.texts[page - 1] if page - 1 < len(b.texts) else ""
        first_line, diff_text = _text_diff(a_text, b_text)

    return {
        "a": a.as_dict(),
        "b": b.as_dict(),
        "identical": not differences,
        "differences": differences,
        "pages": [a.pages, b.pages],
        "page_size": [size_summary(a.page_sizes), size_summary(b.page_sizes)],
        "fonts": [list(a.fonts), list(b.fonts)],
        "drawings_page1": [a.drawings_page1, b.drawings_page1],
        "first_differing_page": page,
        "first_differing_line": first_line,
        "diff": diff_text,
        "scope": {"checked": list(SCOPE_CHECKED), "not_checked": list(SCOPE_NOT_CHECKED),
                  "raster": False},
    }
