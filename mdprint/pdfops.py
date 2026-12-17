"""PDF post-processing: size normalisation, stamps, guides and marks."""
from __future__ import annotations

import hashlib
import os
import re
import time
from pathlib import Path

import pymupdf as fitz

from .paper import PT_PER_MM

#: the fixed stamp used when reproducibility is requested without a SOURCE_DATE_EPOCH
REPRO_DATE = "D:20000101000000Z"
#: trailer file-identifier pairs, as MuPDF writes them
_ID_RE = re.compile(rb"/ID\s*\[\s*<([0-9A-Fa-f]*)>\s*<([0-9A-Fa-f]*)>\s*\]")


def reproducible() -> bool:
    """Is this build asked to be byte-identical for equal input?

    ``MDPRINT_REPRODUCIBLE=1`` (or the standard ``SOURCE_DATE_EPOCH``) makes the PDF
    timestamps constant — MuPDF otherwise writes the current time into ``creationDate``
    and ``modDate``, which is the *only* thing that differs between two identical builds
    (measured), so hashing or diffing output needs this switch.
    """
    if os.environ.get("SOURCE_DATE_EPOCH", "").strip().isdigit():
        return True
    return os.environ.get("MDPRINT_REPRODUCIBLE", "").strip().lower() in (
        "1", "true", "yes", "on")


def fixed_dates() -> dict[str, str]:
    """``{creationDate, modDate}`` for a reproducible build, else an empty dict."""
    if not reproducible():
        return {}
    epoch = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    stamp = (time.strftime("D:%Y%m%d%H%M%S", time.gmtime(int(epoch))) + "Z"
             if epoch.isdigit() else REPRO_DATE)
    return {"creationDate": stamp, "modDate": stamp}


def stamp_dates(doc: fitz.Document) -> None:
    """Apply the reproducible timestamps to an open document (no-op when off)."""
    dates = fixed_dates()
    if not dates or doc is None:
        return
    current = {k: v for k, v in (doc.metadata or {}).items() if v}
    current.update(dates)
    try:
        doc.set_metadata(current)
    except (ValueError, RuntimeError):      # a save must never fail for a timestamp
        pass


def normalise_ids(path: str | Path) -> bool:
    """Rewrite a saved PDF's trailer /ID pair to a content-derived constant.

    MuPDF derives the /ID from the time, and it is the *last* thing that differs between
    two otherwise identical builds (measured: 118 differing bytes, all inside the two
    trailer ``/ID`` entries).  The replacement is written **in place and at the same
    length**, so every xref offset stays valid and the file cannot be corrupted — the
    only thing that changes is which hex string the trailer names.

    No-op unless the build is reproducible.  Returns True when it rewrote something.
    """
    if not reproducible():
        return False
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError:
        return False
    matches = list(_ID_RE.finditer(data))
    if not matches:
        return False
    out = bytearray(data)
    # the basis must not contain any /ID — otherwise the digest depends on the very value
    # it is meant to replace (which is random per run) and two builds still differ
    basis = _ID_RE.sub(b"/ID[<> <>]", data)
    changed = False
    for index, match in enumerate(matches):
        first, second = match.group(1), match.group(2)
        digest = hashlib.blake2b(basis + b"|%d" % index,
                                 digest_size=16).hexdigest().upper()
        pattern = digest * 3                      # long enough for either width
        new_first, new_second = pattern[:len(first)], pattern[:len(second)]
        if new_first.encode() != first or new_second.encode() != second:
            changed = True
        out[match.start(1):match.end(1)] = new_first.encode()
        out[match.start(2):match.end(2)] = new_second.encode()
    if changed:
        path.write_bytes(bytes(out))
    return changed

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
        out: list[tuple[float, float]] = []
        for i in range(doc.page_count):
            page = doc[i]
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
    for i in range(source.page_count):
        page = source[i]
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
    stamp_dates(target)
    target.save(str(out), garbage=4, deflate=True)
    target.close()
    source.close()
    return n


# --------------------------------------------------------------------------- stamps

# ----------------------------------------------------------------- PDF page labels
#: front-matter roman numerals are lowercase, so the label reads i, ii, iii.  Only forward
#: numerals appear — front matter longer than 3999 pages is not a book.
_ROMAN_TABLE = ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"),
                (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i"))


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


def _number_geometry(geom, spec, index: int, total: int,
                     *, text: str | None = None) -> tuple[str, tuple[float, float], float]:
    """Return (text, (x, y) in points, font size) for a logical page number.

    ``text`` overrides the printed number with a page *label* (i, ii, 1, 2 …); when it is
    None the physical number (``index + page_offset``) is used, exactly as before.
    """
    body_pt = geom.scale * 5.0
    size = max(2.0, min(4.2, body_pt * 0.5))
    label = str(index + spec.page_offset) if text is None else str(text)
    page_w, page_h = geom.page_w_mm * PT_PER_MM, geom.page_h_mm * PT_PER_MM
    top, right, bottom, left = (x * PT_PER_MM for x in geom.margins)
    place = spec.page_numbers
    tw = fitz.get_text_length(label, fontname="helv", fontsize=size)
    if place == "footer-outer":
        outer_right = index % 2 == 0
        x = page_w - right * 0.5 - tw if outer_right else left * 0.5
        y = page_h - max(0.8 * PT_PER_MM, bottom * 0.4)
    elif place == "header-outer":
        outer_right = index % 2 == 0
        x = page_w - right * 0.5 - tw if outer_right else left * 0.5
        y = max(1.2 * PT_PER_MM, top * 0.6) + size * 0.6
    else:  # footer-center
        x = (page_w - tw) / 2
        y = page_h - max(0.8 * PT_PER_MM, bottom * 0.4)
    return label, (x, y), size


#: Tokens a running head may use.  An unknown one is left as written: a visible `{typo}` in the
#: margin is a better outcome than a silently empty head.
HEAD_TOKENS = ("title", "chapter", "page", "pages", "mode", "style", "date")


def format_running_head(pattern: str, *, title: str = "", chapter: str = "", page: int = 0,
                        pages: int = 0, mode: str = "", style: str = "", date: str = "") -> str:
    """Fill a running head's tokens.  Unknown ones survive, on purpose."""
    values = {"title": title, "chapter": chapter, "page": str(page), "pages": str(pages),
              "mode": mode, "style": style, "date": date}
    return re.sub(r"\{([^{}]*)\}",
                  lambda match: values.get(match.group(1).strip().lower(), match.group(0)),
                  str(pattern or ""))


def chapters_by_page(entries, pages: int | None = None) -> dict[int, str]:
    """Which chapter is current on each page: the last h1/h2 starting at or before it.

    This is the whole reason a running head is stamped at the PDF stage rather than asked of
    CSS: only the finished document knows which page a heading landed on.  Entries come from
    `resolve_outline_pages` in whatever shape it produced (dict, tuple or object), and `pages`
    says how far to carry the answer — a chapter runs to the end of the document, not to the
    last heading in it.
    """
    chapters: dict[int, str] = {}
    current = ""
    rows = []
    for entry in entries or []:
        level = page = None
        label = ""
        if isinstance(entry, dict):
            level, page = entry.get("level"), entry.get("page")
            label = str(entry.get("title") or entry.get("label") or "")
        elif isinstance(entry, (list, tuple)):
            if len(entry) >= 3:
                level, label, page = entry[0], str(entry[1]), entry[2]
            elif len(entry) == 2:
                page, label = entry[1], str(entry[0])
        else:
            level = getattr(entry, "level", None)
            page = getattr(entry, "page", None)
            label = str(getattr(entry, "title", "") or getattr(entry, "label", ""))
        if page is None:
            continue
        rows.append((int(level or 1), int(page), label))
    for level, page, label in sorted(rows, key=lambda row: (row[1], row[0])):
        if level <= 2 and label:
            current = label
        chapters.setdefault(page, current)
    # fill the gaps: a page with no heading carries the chapter that was running, to the end
    filled: dict[int, str] = {}
    running = ""
    last = max(max(chapters) if chapters else 0, int(pages or 0))
    for page in range(1, last + 1):
        running = chapters.get(page, running)
        filled[page] = running
    return filled


def _head_geometry(geom, spec, index: int, text: str) -> tuple[tuple[float, float], float, bool]:
    """(x, y), size and whether this is a head (rule below) or a foot, for a running head."""
    body_pt = geom.scale * 5.0
    size = max(2.0, min(4.2, body_pt * 0.5))
    page_w, page_h = geom.page_w_mm * PT_PER_MM, geom.page_h_mm * PT_PER_MM
    top, right, bottom, left = (value * PT_PER_MM for value in geom.margins)
    width = fitz.get_text_length(text, fontname="helv", fontsize=size)
    place = str(getattr(spec, "running_head_position", "header-outer"))
    outer_right = index % 2 == 0
    head = "header" in place
    if "center" in place:
        x = (page_w - width) / 2
    else:
        x = page_w - right * 0.5 - width if outer_right else left * 0.5
    y = (max(1.2 * PT_PER_MM, top * 0.6) + size * 0.6 if head
         else page_h - max(0.8 * PT_PER_MM, bottom * 0.4))
    return (x, y), size, head


def stamp_running_heads(doc, geom, spec, *, title: str = "", style: str = "",
                        outline_pages=None, total: int | None = None) -> int:
    """Draw the running head on every logical page of an open document.  Returns how many.

    A head is stamped, not styled, for the same reason the page numbers are: a head that names
    the current chapter needs to know which page the chapter started on, and that is only true
    once the document has been typeset.
    """
    pattern = str(getattr(spec, "running_head", "") or "")
    if not pattern.strip() or str(getattr(spec, "running_head_position", "")) == "off":
        return 0
    chapters = chapters_by_page(outline_pages or [], pages=int(total or doc.page_count))
    pages = int(total or doc.page_count)
    # when page labels are on, `{page}` prints the reader's label (iii, then 1, 2 …) so the
    # head agrees with the PDF's own /PageLabels; when off it is the physical number exactly
    # as before
    body_start = _boundary(spec, outline_pages)
    today = time.strftime("%Y-%m-%d")
    drawn = 0
    for index, page in enumerate(doc):
        page_number: str | int = (index + int(getattr(spec, "page_offset", 1) or 0)
                                  if body_start is None else _label_for(index, body_start))
        text = format_running_head(pattern, title=title, chapter=chapters.get(index + 1, ""),
                                   # `page_offset` *is* the number on the first page, so it
                                   # replaces the 1 rather than adding to it
                                   page=page_number,
                                   pages=pages, mode=geom.mode, style=style, date=today)
        if not text.strip():
            continue
        (x, y), size, head = _head_geometry(geom, spec, index, text)
        page.insert_text((x, y), text, fontsize=size, fontname="helv", color=GRAY,
                         overlay=True)
        if head and getattr(spec, "running_head_rule", True):
            width = geom.page_w_mm * PT_PER_MM
            margin = geom.margins[3] * PT_PER_MM
            line_y = y + size * 0.8
            page.draw_line((margin, line_y), (width - geom.margins[1] * PT_PER_MM, line_y),
                           color=GRAY, width=0.25)
        drawn += 1
    return drawn


def stamp_page_numbers(src: str | Path, out: str | Path, geom, spec, *, title: str = "",
                       style: str = "", outline_pages=None) -> int:
    """Add sequential page numbers to logical pages (before imposition).

    Also the running head, in the same pass and the same save: both need the finished page
    geometry, and a second open/save cycle per document buys nothing.
    """
    doc = fitz.open(str(src))
    total = doc.page_count
    body_start = _boundary(spec, outline_pages)
    if spec.page_numbers != "off":
        for i in range(doc.page_count):
            page = doc[i]
            label, (x, y), size = _number_geometry(geom, spec, i, total,
                                                   text=_label_for(i, body_start))
            page.insert_text((x, y), label, fontsize=size, fontname="helv",
                             color=GRAY, overlay=True)
    stamp_running_heads(doc, geom, spec, title=title, style=style, outline_pages=outline_pages,
                        total=total)
    # the /PageLabels tree, so a reader who jumps to "page 12" lands on the twelfth printed
    # body page; a document with no front matter writes none (the caller reports why)
    if body_start:
        apply_page_labels(doc, body_start)
    doc.set_metadata({"title": title or Path(out).stem,
                      "subject": f"mdprint {geom.mode}: {total} logical pages"})
    stamp_dates(doc)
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
                             *, mode: str = "", style: str = "", engine: str = "") -> dict:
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
    out["producer"] = f"mdprint ({engine} + PyMuPDF)" if engine else "mdprint (PyMuPDF)"
    return out


def native_outline_pages(pdf: str | Path, outline: list) -> list[list]:
    """Use renderer bookmarks when their ordered titles match the document headings."""
    with fitz.open(str(pdf)) as doc:
        entries = doc.get_toc()
        if (len(entries) == len(outline)
                and all(" ".join(title.split()) == " ".join(entry[1].split())
                        and 0 < page <= doc.page_count
                        for (_, title, page), entry in zip(entries, outline))):
            return [[heading[0], heading[1], item[2]] for heading, item in zip(outline, entries)]
    return []


def resolve_outline_pages(pdf: str | Path, outline: list,
                          *, min_prefix: int = 8, after_contents: bool = False,
                          column_bands: bool = False) -> list[list]:
    """Find the page of every heading in a logical PDF: [[level, title, page], …].

    Headings are located by searching their text in document order (the cursor only ever
    moves forward, so repeated headings resolve to successive pages).  Titles that wrap
    across lines are retried with shorter prefixes; unfindable ones are dropped rather
    than pointed at a wrong page.
    """
    if not outline:
        return []
    native = native_outline_pages(pdf, outline)
    if native:
        return native

    seen = set()

    def search(doc, cursor_page=-1, cursor_y=-1.0):
        entries: list[list] = []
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
                        position = (index, round(rect.x0), round(rect.y0))
                        if position in seen or (
                                not column_bands and index == cursor_page and rect.y0 <= cursor_y + 1.0):
                            continue                # already used this occurrence
                        seen.add(position)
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
        return entries, cursor_page, cursor_y

    with fitz.open(str(pdf)) as doc:
        entries, page, y = search(doc)
        if after_contents and len(entries) == len(outline):
            body, _, _ = search(doc, page, y)
            if len(body) == len(outline):
                return body
        return [] if after_contents else entries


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
            current = {k: v for k, v in (doc.metadata or {}).items() if v}
            current.update({k: v for k, v in metadata.items() if v})
            doc.set_metadata(current)
        stamp_dates(doc)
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
        stamp_dates(doc)
        doc.save(str(out), garbage=4, deflate=True)
    finally:
        doc.close()
    return n


def add_watermark(src: str | Path, out: str | Path, text: str, geom=None) -> None:
    """Diagonal grey watermark across every page of a PDF (text stays selectable)."""
    doc = fitz.open(str(src))
    for i in range(doc.page_count):
        page = doc[i]
        w, h = page.rect.width, page.rect.height
        size = max(8.0, min(w, h) * 0.16)
        width = fitz.get_text_length(text, fontname="hebo", fontsize=size)
        point = fitz.Point((w - width) / 2, h / 2 + size * 0.35)
        morph = (fitz.Point(w / 2, h / 2), fitz.Matrix(45))
        page.insert_text(point, text, fontsize=size, fontname="hebo",
                         color=(0.86, 0.86, 0.86), morph=morph, overlay=True)
    stamp_dates(doc)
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
