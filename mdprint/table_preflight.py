"""Verify source-mapped table rows against the final renderer output."""
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from unicodedata import normalize

import pymupdf as fitz

from .measure import DocumentParser, Table, elements
from .pdfops import open_pdf
from .source_map import TableCell


@dataclass(frozen=True)
class TableFinding:
    cell: TableCell
    page: int | None
    reason: str

    def message(self):
        location = f"{Path(self.cell.path).name} · line {self.cell.line}"
        if self.reason != "row-unlocated":
            location += f" · column {self.cell.column}"
        return f"{location} · " + {
            "row-unlocated": "No rendered cell positions found for this table row. Review for missing content.",
            "cell-unlocated": "No rendered position found for this cell. Review for missing content.",
            "text-unverified": "Cell text could not be fully verified in the PDF. Review for clipping or extraction differences.",
            "outside-page": "Text in this cell extends outside the reading page box.",
        }[self.reason]


def letters(text):
    return Counter(letter for letter in normalize("NFKC", text).casefold() if letter.isalnum())


def _row_markers(row, prefix, limit):
    markers = {}
    for cell in row:
        uri = next((node.attrs.get("href", "") for node in elements(cell, {"a"})
                    if node.attrs.get("href", "").startswith(prefix)), "")
        number = uri.removeprefix(prefix)
        if (number.isascii() and number.isdecimal() and len(number) <= len(str(limit))
                and 1 <= int(number) <= limit):
            # Equivalent extraction of figures, formulae and ruby text is not
            # portable. Their positions remain useful for row coverage.
            markers[int(number)] = Counter() if any(elements(cell, {"img", "math", "svg", "ruby"})) else letters(cell.text())
    return markers


def inspect_tables(html, pdf_path, prefix, cells, hits, *, cover=False):
    """Localize absent markers and text discrepancies without guessing the missing page."""
    if not hits:
        return ()
    parser = DocumentParser()
    parser.feed(html)
    parser.close()
    pages = defaultdict(set)
    for hit in hits:
        pages[hit.key].add(hit.page)
    text = defaultdict(dict)
    outside = {}
    with open_pdf(pdf_path) as pdf:
        by_page = defaultdict(list)
        for hit in hits:
            by_page[hit.page].append(hit)
        for page_number, fragments in by_page.items():
            page = pdf[page_number - int(cover)]
            rotation = page.rotation_matrix
            words = [(fitz.Rect(word[:4]) * rotation, word[4])
                     for word in page.get_text("words", clip=fitz.INFINITE_RECT())]
            centers = sorted(((rect.y0 + rect.y1) / 2, i) for i, (rect, _) in enumerate(words))
            y_positions = [y for y, _ in centers]
            bounds = page.rect + (-1, -1, 1, 1)
            for hit in fragments:
                box = fitz.Rect(hit.box)
                start = bisect_left(y_positions, box.y0)
                end = bisect_left(y_positions, box.y1)
                for _, index in centers[start:end]:
                    rect, value = words[index]
                    if box.x0 <= (rect.x0 + rect.x1) / 2 < box.x1:
                        text[hit.key][(page_number, index)] = value
                        if not bounds.contains(rect):
                            outside.setdefault(hit.key, page_number)

    findings = []
    for node in elements(parser.root, {"table"}):
        table = Table.read(node)
        rows = [_row_markers(row, prefix, len(cells)) for row in table.headers + table.rows]
        if not any(key in pages for row in rows for key in row):
            continue
        for row in rows:
            if row and not any(key in pages for key in row):
                findings.append(TableFinding(cells[next(iter(row)) - 1], None, "row-unlocated"))
                continue
            for key, expected in row.items():
                if key in outside:
                    findings.append(TableFinding(cells[key - 1], outside[key], "outside-page"))
                elif expected and key not in pages:
                    findings.append(TableFinding(cells[key - 1], None, "cell-unlocated"))
                elif expected - letters(" ".join(text[key].values())):
                    page = next(iter(pages[key])) if len(pages[key]) == 1 else None
                    findings.append(TableFinding(cells[key - 1], page, "text-unverified"))
    return tuple(findings)
