"""PDF post-processing: size normalisation, stamps, guides and marks."""
from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

from .paper import PT_PER_MM

GRAY = (0.45, 0.45, 0.45)
LIGHT = (0.78, 0.78, 0.78)
VERY_LIGHT = (0.88, 0.88, 0.88)


def open_pdf(path: str | Path) -> fitz.Document:
    return fitz.open(str(path))


def count_pages(path: str | Path) -> int:
    doc = fitz.open(str(path))
    try:
        return doc.page_count
    finally:
        doc.close()


def page_sizes_mm(path: str | Path, limit: int | None = None) -> list[tuple[float, float]]:
    doc = fitz.open(str(path))
    try:
        out = []
        for i, page in enumerate(doc):
            if limit is not None and i >= limit:
                break
            out.append((page.rect.width / PT_PER_MM, page.rect.height / PT_PER_MM))
        return out
    finally:
        doc.close()


def size_matches(path: str | Path, w_mm: float, h_mm: float, tol_mm: float = 0.6) -> bool:
    sizes = page_sizes_mm(path, limit=3)
    return all(abs(w - w_mm) <= tol_mm and abs(h - h_mm) <= tol_mm for w, h in sizes)


def normalize_to(src: str | Path, out: str | Path, w_mm: float, h_mm: float,
                 *, tol_mm: float = 3.0) -> int:
    """Copy a PDF onto exact-size pages (used only when the renderer deviated)."""
    source = fitz.open(str(src))
    if not source.page_count:
        source.close()
        raise RuntimeError("renderer produced a PDF without pages")
    target = fitz.open()
    width, height = w_mm * PT_PER_MM, h_mm * PT_PER_MM
    for page in source:
        rect = page.rect
        if abs(rect.width - width) > tol_mm * PT_PER_MM or abs(rect.height - height) > tol_mm * PT_PER_MM:
            source.close()
            target.close()
            raise RuntimeError(
                f"page size mismatch: got {rect.width / PT_PER_MM:.2f}x"
                f"{rect.height / PT_PER_MM:.2f}mm, expected {w_mm:.2f}x{h_mm:.2f}mm")
        dst = target.new_page(width=width, height=height)
        dst.show_pdf_page(dst.rect, source, page.number, keep_proportion=False)
    n = target.page_count
    target.save(str(out), garbage=4, deflate=True)
    target.close()
    source.close()
    return n


# --------------------------------------------------------------------------- stamps
def _number_geometry(geom, spec, index: int, total: int) -> tuple[str, tuple[float, float], float]:
    """Return (text, (x, y) in points, font size) for a logical page number."""
    body_pt = geom.scale * 5.0
    size = max(2.0, min(4.2, body_pt * 0.5))
    label = str(index + spec.page_offset)
    page_w, page_h = geom.page_w_mm * PT_PER_MM, geom.page_h_mm * PT_PER_MM
    t, r, b, l = (x * PT_PER_MM for x in geom.margins)
    place = spec.page_numbers
    tw = fitz.get_text_length(label, fontname="helv", fontsize=size)
    if place == "footer-outer":
        outer_right = index % 2 == 0
        x = page_w - r * 0.5 - tw if outer_right else l * 0.5
        y = page_h - max(0.8 * PT_PER_MM, b * 0.4)
    elif place == "header-outer":
        outer_right = index % 2 == 0
        x = page_w - r * 0.5 - tw if outer_right else l * 0.5
        y = max(1.2 * PT_PER_MM, t * 0.6) + size * 0.6
    else:  # footer-center
        x = (page_w - tw) / 2
        y = page_h - max(0.8 * PT_PER_MM, b * 0.4)
    return label, (x, y), size


def stamp_page_numbers(src: str | Path, out: str | Path, geom, spec) -> int:
    """Add sequential page numbers to logical pages (before imposition)."""
    doc = fitz.open(str(src))
    total = doc.page_count
    if spec.page_numbers != "off":
        for i, page in enumerate(doc):
            label, (x, y), size = _number_geometry(geom, spec, i, total)
            page.insert_text((x, y), label, fontsize=size, fontname="helv",
                             color=GRAY, overlay=True)
    doc.set_metadata({"title": Path(out).stem,
                      "subject": f"mdprint {geom.mode}: {total} logical pages"})
    doc.save(str(out), garbage=4, deflate=True)
    doc.close()
    return total


# --------------------------------------------------------------- outline + metadata
#: front-matter keys that map onto PDF metadata (checked in order, DE and EN)
META_MAP: dict[str, tuple[str, ...]] = {
    "title": ("title", "titel"),
    "author": ("author", "autor", "verfasser"),
    "subject": ("subject", "description", "untertitel", "subtitle", "betreff"),
    "keywords": ("keywords", "tags", "stichworte"),
}


def metadata_from_frontmatter(source: str | Path, frontmatter: dict | None,
                             *, mode: str = "", style: str = "") -> dict:
    """PDF metadata: the document's own front matter first, mdprint facts as fallback."""
    stem = Path(source).stem
    meta = dict(frontmatter or {})
    lower = {str(k).strip().lower(): str(v).strip() for k, v in meta.items()}
    out: dict[str, str] = {}
    for target, keys in META_MAP.items():
        for key in keys:
            value = lower.get(key)
            if value:
                out[target] = value
                break
    out.setdefault("title", stem)
    out.setdefault("subject", f"mdprint {mode} ({style})" if mode else "mdprint")
    out["creator"] = f"mdprint · {out.get('creator', '')}".strip(" ·")
    out["producer"] = "mdprint (Chromium + PyMuPDF)"
    return out


def resolve_outline_pages(pdf: str | Path, outline: list,
                          *, min_prefix: int = 8) -> list[list]:
    """Find the page of every heading in a logical PDF: [[level, title, page], …].

    Headings are located by searching their text in document order (the cursor only ever
    moves forward, so repeated headings resolve to successive pages).  Titles that wrap
    across lines are retried with shorter prefixes; unfindable ones are dropped rather
    than pointed at a wrong page.
    """
    entries: list[list] = []
    doc = fitz.open(str(pdf))
    try:
        cursor_page, cursor_y = -1, -1.0        # inside the page, so repeats advance
        for item in outline or []:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                level, title = int(item[0]), str(item[1])
            else:
                continue
            title = title.strip()
            if not title:
                continue
            found: tuple[int, float] | None = None
            for prefix in _prefixes(title, min_prefix):
                for index in range(max(cursor_page, 0), doc.page_count):
                    for rect in doc[index].search_for(prefix, quads=False):
                        if index == cursor_page and rect.y0 <= cursor_y + 1.0:
                            continue                # already used this occurrence
                        found = (index, rect.y0)
                        break
                    if found:
                        break
                if found:
                    break
            if found is None:
                continue
            cursor_page, cursor_y = found
            entries.append([max(1, min(6, level)), title, cursor_page + 1])
    finally:
        doc.close()
    return entries


def _prefixes(title: str, min_prefix: int) -> list[str]:
    """The title, then progressively shorter prefixes (wrapped headings)."""
    out = [title]
    for fraction in (0.75, 0.6, 0.45):
        cut = int(len(title) * fraction)
        if cut >= max(min_prefix, 4):
            out.append(title[:cut].rstrip())
    return list(dict.fromkeys(out))


def apply_outline(path: str | Path, entries: list, *, page_map=None,
                  metadata: dict | None = None) -> int:
    """Write PDF bookmarks (and metadata) into an existing PDF; returns the count.

    `page_map` turns a logical page number into the printed page (used for imposed
    sheets); entries whose page is not on the sheet are skipped.
    """
    doc = fitz.open(str(path))
    try:
        toc: list[list] = []
        previous = 0
        for entry in entries or []:
            level, title, page = int(entry[0]), str(entry[1]), int(entry[2])
            target = page_map(page) if page_map else page
            if target is None:
                continue
            target = max(1, min(doc.page_count, int(target)))
            level = max(1, min(6, level))
            # a PDF outline may not skip a level: an h1 followed by an h3 has to read as
            # 1, 2 — jumping straight to 3 is rejected by the reader (and by MuPDF)
            level = 1 if not toc else min(level, previous + 1)
            toc.append([level, title, target])
            previous = level
        if toc:
            doc.set_toc(toc)
        if metadata:
            current = {k: v for k, v in doc.metadata.items() if v}
            current.update({k: v for k, v in metadata.items() if v})
            doc.set_metadata(current)
        doc.saveIncr()
    finally:
        doc.close()
    return len(toc)


def add_blank_first(src: str | Path, out: str | Path, geom=None) -> int:
    """Copy `src` to `out` with one blank page inserted at the very front.

    Used by ``sheet.cover_page``: the cover is a real logical page (so imposition and
    the reading PDF both carry it) but must stay unnumbered, which is why the blank is
    inserted *before* the page numbers are stamped.  Returns the new page count.
    """
    doc = fitz.open(str(src))
    try:
        if geom is not None:
            w, h = geom.page_w_mm * PT_PER_MM, geom.page_h_mm * PT_PER_MM
        elif doc.page_count:
            w, h = doc[0].rect.width, doc[0].rect.height
        else:
            w, h = 595.0, 842.0
        doc.new_page(0, width=w, height=h)
        n = doc.page_count
        doc.save(str(out), garbage=4, deflate=True)
    finally:
        doc.close()
    return n


def add_watermark(src: str | Path, out: str | Path, text: str, geom=None) -> None:
    """Diagonal grey watermark across every page of a PDF (text stays selectable)."""
    doc = fitz.open(str(src))
    for page in doc:
        w, h = page.rect.width, page.rect.height
        size = max(8.0, min(w, h) * 0.16)
        width = fitz.get_text_length(text, fontname="hebo", fontsize=size)
        point = fitz.Point((w - width) / 2, h / 2 + size * 0.35)
        morph = (fitz.Point(w / 2, h / 2), fitz.Matrix(45))
        page.insert_text(point, text, fontsize=size, fontname="hebo",
                         color=(0.86, 0.86, 0.86), morph=morph, overlay=True)
    doc.save(str(out), garbage=4, deflate=True)
    doc.close()


# --------------------------------------------------------------------------- guides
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
