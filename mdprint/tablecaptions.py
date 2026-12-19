"""Optional "(continued)" captions on table continuation pages.

Paged-media engines repeat a table's header on every page a table continues onto, but no
CSS feature can label only the repeated instances.  This pass reads the captioned tables
from the rendered HTML, locates the repeated header row in the finished logical PDF and
stamps ``Table N. Caption (continued)`` just above each continuation header.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from html import unescape
from pathlib import Path

import pymupdf as fitz

_TABLE = re.compile(r"<table\b[^>]*>(.*?)</table>", re.S)
_CAPTION = re.compile(r"<caption[^>]*>(.*?)</caption>", re.S)
_THEAD = re.compile(r"<thead[^>]*>(.*?)</thead>", re.S)
_TR = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
_CELL = re.compile(r"<t[hd][^>]*>(.*?)</t[hd]>", re.S)
_TAG = re.compile(r"<[^>]+>")
_TOKEN = re.compile(r"[0-9A-Za-z\u00C0-\u024F]+")
_GRAY = (0.35, 0.35, 0.35)


@dataclass(frozen=True)
class TableCaptionInfo:
    caption: str
    header_cells: tuple[str, ...]
    header_tokens: tuple[str, ...]
    caption_tokens: tuple[str, ...]


def _plain(fragment: str) -> str:
    return " ".join(unescape(_TAG.sub(" ", fragment or "")).split())


def _tokens(text: str) -> tuple[str, ...]:
    return tuple(token.casefold() for token in _TOKEN.findall(text or ""))


def tables_from_html(html_text: str) -> list[TableCaptionInfo]:
    """Captioned tables in document order, with their header text for PDF matching."""
    found = []
    for table in _TABLE.finditer(html_text or ""):
        body = table.group(1)
        caption_match = _CAPTION.search(body)
        if caption_match is None:
            continue
        caption = _plain(caption_match.group(1))
        if not caption:
            continue
        head = _THEAD.search(body)
        if head is None:
            continue
        cells: list[str] = []
        for row in _TR.finditer(head.group(1)):
            for cell in _CELL.finditer(row.group(1)):
                text = _plain(cell.group(1))
                if text:
                    cells.append(text)
        if not cells:
            continue
        tokens = _tokens(" ".join(cells))
        caption_tokens = _tokens(caption)
        if not tokens or not caption_tokens:
            continue
        found.append(TableCaptionInfo(caption=caption, header_cells=tuple(cells),
                                      header_tokens=tokens,
                                      caption_tokens=caption_tokens))
    return found


def _page_tokens(page) -> list[tuple[str, tuple[float, float, float, float]]]:
    """(normalised token, bbox) in reading order (top-to-bottom, left-to-right)."""
    words = page.get_text("words")
    ordered = sorted(words, key=lambda item: (round(item[1], 1), item[0]))
    result = []
    for word in ordered:
        x0, y0, x1, y1 = word[:4]
        for token in _tokens(str(word[4])):
            result.append((token, (x0, y0, x1, y1)))
    return result


def _find_sequence(tokens, needle: tuple[str, ...]):
    """Every contiguous occurrence of *needle*: yields the combined bbox."""
    if not needle:
        return []
    length = len(needle)
    matches = []
    for start in range(0, len(tokens) - length + 1):
        if any(tokens[start + offset][0] != needle[offset] for offset in range(length)):
            continue
        boxes = [tokens[start + offset][1] for offset in range(length)]
        matches.append((min(box[0] for box in boxes), min(box[1] for box in boxes),
                        max(box[2] for box in boxes), max(box[3] for box in boxes)))
    return matches


def _stamp_caption(page, box, info: TableCaptionInfo) -> bool:
    text = info.caption
    if "(continued)" not in text.casefold():
        text = f"{text} (continued)"
    rect = page.rect
    x0, y0, x1, y1 = box
    size = max(4.2, min(7.0, (y1 - y0) * 0.62))
    available = max(24.0, rect.width - x0 - 6.0)
    while size > 3.2 and fitz.get_text_length(text, fontname="helv", fontsize=size) > available:
        size -= 0.25
    if fitz.get_text_length(text, fontname="helv", fontsize=size) > available:
        return False
    baseline = y0 - 1.5
    if baseline - size * 0.8 < 1.0:
        baseline = max(size + 1.0, y0 + (y1 - y0) + size * 0.9)
    page.insert_text((max(2.0, x0), min(rect.height - 2.0, baseline)), text,
                     fontsize=size, fontname="helv", color=_GRAY, overlay=True)
    return True


def stamp_table_continuations(src: str | Path, out: str | Path,
                              tables: list[TableCaptionInfo]) -> int:
    """Stamp a continuation caption on every repeated captionless continuation header."""
    if not tables:
        return 0
    doc = fitz.open(str(src))
    try:
        pages = [_page_tokens(page) for page in doc]
        stamped = 0
        for info in tables:
            caption_pages = []
            for index, tokens in enumerate(pages):
                if _find_sequence(tokens, info.caption_tokens):
                    caption_pages.append(index)
            first_page = caption_pages[0] if caption_pages else None
            header_pages = []
            for index, tokens in enumerate(pages):
                occurrences = _find_sequence(tokens, info.header_tokens)
                if occurrences:
                    header_pages.append((index, occurrences))
            if first_page is None:
                if not header_pages:
                    continue
                first_page = header_pages[0][0]
            for index, occurrences in header_pages:
                if index <= first_page:
                    continue
                page = doc[index]
                for box in occurrences:
                    if _stamp_caption(page, box, info):
                        stamped += 1
        if stamped:
            doc.save(str(out), garbage=4, deflate=True)
        doc.close()
        return stamped
    except Exception:
        doc.close()
        raise
