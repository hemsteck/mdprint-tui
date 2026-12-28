"""Source locations for rendered Markdown table cells."""
import re
from dataclasses import dataclass
from hashlib import sha256

from .pdfops import open_pdf

TABLE_SOURCE_PREFIX = "https://mdprint.invalid/table-source/"
TABLE_SOURCE_CSS = """
th:has(> .mdp-table-source), td:has(> .mdp-table-source) { position: relative; }
a.mdp-table-source {
  all: unset !important;
  display: block !important;
  position: absolute !important;
  inset: 0 !important;
}
a.mdp-table-source::before, a.mdp-table-source::after { content: none !important; }
"""


def marker_prefix(source):
    return TABLE_SOURCE_PREFIX + sha256(source.encode()).hexdigest()[:16] + "/"


@dataclass(frozen=True)
class TableCell:
    path: str
    line: int
    column: int
    table: int = 0


@dataclass(frozen=True)
class TableHit:
    page: int
    box: tuple[float, float, float, float]
    cell: TableCell
    key: int = 0


def register_table_sources(parser, origins, prefix, cells):
    """Track cells using the block parser's row map, including empty cells."""
    def mark(state):
        source = None
        column = 0
        table_index = 0
        for token in state.tokens:
            if token.type == "table_open":
                table_index += 1
            if token.type == "tr_open":
                index = token.map[0] if token.map else len(origins)
                source = origins[index] if index < len(origins) else None
                column = 0
            elif token.type == "tr_close":
                source = None
            elif token.type in {"td_open", "th_open"}:
                column += 1
                if source:
                    cells.append(TableCell(*source, column, table_index))
                    token.meta["table_source"] = len(cells)

    def render_cell(renderer, tokens, index, options, env):
        opening = renderer.renderToken(tokens, index, options, env)
        key = tokens[index].meta.get("table_source")
        if key is None:
            return opening
        return (f'{opening}<a class="mdp-table-source" href="{prefix}{key}" '
                'aria-hidden="true"></a>')

    parser.core.ruler.after("block", "mdprint_table_sources", mark)
    for tag in ("td_open", "th_open"):
        parser.add_render_rule(tag, render_cell)


def clean_html(html, prefix):
    return re.sub(r'<a class="mdp-table-source" href="' + re.escape(prefix) + r'\d+" aria-hidden="true"></a>',
                  "", html).replace(TABLE_SOURCE_CSS, "")


def _read_table_hits(document, prefix, cells, *, cover=False, remove=True):
    hits = []
    changed = False
    for page in document:
        for link in page.get_links():
            uri = link.get("uri") or ""
            if not uri.startswith(prefix):
                continue
            value = uri.removeprefix(prefix)
            if value.isascii() and value.isdecimal() and len(value) <= len(str(len(cells))):
                key = int(value)
                box = link["from"] & page.rect
                if 1 <= key <= len(cells) and not box.is_empty:
                    hits.append(TableHit(page.number + int(cover), tuple(box), cells[key - 1], key))
            if remove:
                page.delete_link(link)
                changed = True
    if changed:
        document.saveIncr()
    return tuple(hits)


def take_table_hits(pdf_path, prefix, cells, *, cover=False):
    """Read renderer annotation boxes and remove tracking links from the output."""
    with open_pdf(pdf_path) as document:
        return _read_table_hits(document, prefix, cells, cover=cover, remove=True)


def peek_table_hits(pdf_path, prefix, cells, *, cover=False):
    """Read renderer annotation boxes without removing/rewriting the PDF."""
    with open_pdf(pdf_path) as document:
        return _read_table_hits(document, prefix, cells, cover=cover, remove=False)
