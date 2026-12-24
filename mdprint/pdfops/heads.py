"""Running heads, page numbers, metadata and outlines."""
from __future__ import annotations

from .common import GRAY, META_MAP, PT_PER_MM, Path, fitz, re, time
from .inspect import stamp_dates
from .labels import _boundary, _label_for, apply_page_labels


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
