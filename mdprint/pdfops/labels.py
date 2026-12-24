"""PDF page labels and frontmatter numbering."""
from __future__ import annotations

from .common import _ROMAN_TABLE, Path, fitz
from .inspect import stamp_dates


def roman_numeral(number: int) -> str:
    """Lowercase roman numeral (1 → i), for a front-matter page label."""
    number = max(1, int(number))
    out: list[str] = []
    for value, letters in _ROMAN_TABLE:
        while number >= value:
            out.append(letters)
            number -= value
    return "".join(out)


def frontmatter_body_start(outline_pages) -> int | None:
    """The 1-based logical page where the *body* starts, from the resolved outline.

    The body begins at the first chapter heading — the very heading the table of contents
    and the running head are built from, so this reuses that notion of "where the book
    starts" rather than inventing a second one.  A document whose first chapter is already
    on page 1 has no front matter, and one with no headings at all has no boundary to
    trust: both return ``None``, and the caller labels nothing (and says so).
    """
    rows: list[tuple[int, int]] = []
    for entry in outline_pages or []:
        level = page = None
        if isinstance(entry, dict):
            level, page = entry.get("level"), entry.get("page")
        elif isinstance(entry, (list, tuple)) and len(entry) >= 3:
            level, page = entry[0], entry[2]
        elif isinstance(entry, (list, tuple)) and len(entry) == 2:
            page = entry[1]
        else:
            level, page = getattr(entry, "level", None), getattr(entry, "page", None)
        if page is None:
            continue
        try:
            rows.append((int(level or 1), int(page)))
        except (TypeError, ValueError):
            continue
    if not rows:
        return None
    # the body's first chapter (h1) is the boundary; a document without one falls back to
    # its first heading of any level, so a book written entirely in h2 still gets a bound
    chapters = [page for level, page in rows if level == 1]
    first = min(chapters) if chapters else min(page for _level, page in rows)
    return first if first > 1 else None


def _boundary(spec, outline_pages) -> int | None:
    """The body's start page when page labels are on, else None (the setting is off)."""
    if str(getattr(spec, "page_labels", "off") or "off") != "frontmatter":
        return None
    return frontmatter_body_start(outline_pages)


def _label_for(index: int, body_start: int | None) -> str | None:
    """The reader-facing label of 0-based logical page ``index``, or None when unlabelled.

    Front matter reads i, ii, iii; the body restarts at 1 — so the label is the page number
    a reader would cite, not the physical page count.
    """
    if not body_start:
        return None
    page = index + 1
    return roman_numeral(page) if page < body_start else str(page - body_start + 1)


def apply_page_labels(doc, body_start: int, *, cover_pages: int = 0) -> int:
    """Write the ``/PageLabels`` tree: front matter i…, then the body restarting at 1.

    Uses PyMuPDF's own page-label writer, which builds a correct number tree — hand-rolling
    the tree is the alternative and is not worth the risk.  ``cover_pages`` leaves that many
    leading pages unnumbered (a blank cover carries no number), the way a bound book does.
    Returns the number of ranges written (0 when there is no front matter to label).
    """
    if not body_start or body_start <= 1:
        return 0
    body_index = body_start - 1 + cover_pages
    if body_index >= doc.page_count:
        return 0
    ranges: list[dict] = []
    front_start = 0
    if cover_pages > 0:
        # an empty style with no prefix numbers nothing: the cover is left blank
        ranges.append({"startpage": 0, "prefix": "", "style": "", "firstpagenum": 1})
        front_start = cover_pages
    ranges.append({"startpage": front_start, "prefix": "", "style": "r", "firstpagenum": 1})
    ranges.append({"startpage": body_index, "prefix": "", "style": "D", "firstpagenum": 1})
    doc.set_page_labels(ranges)
    return len(ranges)


def stamp_page_labels(path: str | Path, body_start: int, *, cover_pages: int = 0) -> int:
    """(Re)write the ``/PageLabels`` tree of a PDF already on disk, in place.

    The stamping pass writes the tree on the logical document; a blank cover is inserted at
    the front *after* that, which shifts every page by one (and would otherwise leave the
    cover numbered), so the tree is re-applied here with the cover left unnumbered.
    """
    doc = fitz.open(str(path))
    tmp = Path(path).with_name(Path(path).name + ".labels.tmp")
    try:
        count = apply_page_labels(doc, body_start, cover_pages=cover_pages)
        if not count:
            return 0
        stamp_dates(doc)
        doc.save(str(tmp), garbage=4, deflate=True)
    finally:
        doc.close()
    Path(tmp).replace(path)
    return count
