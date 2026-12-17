"""Semantic blocks and width measurements shared by the flow planner."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from html import escape
from html.parser import HTMLParser

import pymupdf as fitz

from .paper import PT_PER_MM

PADDING = 3
VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
HEADING = re.compile(r"h[1-6]")
WORD = re.compile(r"\S+")


@dataclass(frozen=True)
class Settings:
    width: float
    height: float
    margins: tuple[float, float, float, float]
    columns: int
    gap: float
    body: float
    table: float
    code: float
    leading: float
    heading_scale: float
    paragraph_gap: float
    heading_gap: float
    wide_table_flow: str = "compact"

    @classmethod
    def from_job(cls, job, geom):
        content = job.content
        body = float(content.body_size_pt or 7.5)
        code = max(float(content.code_min_pt or 3.0), body * 0.9 * content.code_scale)
        paragraph_gap = content.para_gap_mm
        heading_gap = content.heading_gap_mm
        return cls(geom.page_w_mm * PT_PER_MM, geom.page_h_mm * PT_PER_MM,
                   tuple(margin * PT_PER_MM for margin in geom.margins),
                   geom.content_columns, geom.column_gap_mm * PT_PER_MM, body,
                   max(2.0, body * 0.92 * content.table_scale), code, float(content.leading or 1.14),
                   content.headings_scale, paragraph_gap * PT_PER_MM if paragraph_gap is not None else 2,
                   heading_gap * PT_PER_MM if heading_gap is not None else 2.8,
                   content.wide_table_flow)

    def metadata(self):
        return f'<meta name="mdprint-flow" content="{escape(json.dumps(asdict(self)), quote=True)}">'

    @property
    def column_width(self):
        _, right, _, left = self.margins
        return (self.width - right - left - self.gap * (self.columns - 1)) / self.columns

    def heading_size(self, tag):
        return self.body * self.heading_scale * {"h1": 1.65, "h2": 1.25}.get(tag, 1.05)

    def stylesheet(self):
        return f"""
        html, body {{ margin: 0; padding: 0; font-family: sans-serif; font-size: {self.body}pt;
                     line-height: {self.leading}; color: #141d23; }}
        p, div, section, article {{ margin: 0; padding: 0; }}
        h1, h2, h3, h4, h5, h6 {{ margin: 0; padding: 0; line-height: 1.08; color: #123647; }}
        h1 {{ font-size: {self.heading_size("h1")}pt; }}
        h2 {{ font-size: {self.heading_size("h2")}pt; }}
        h3, h4, h5, h6 {{ font-size: {self.heading_size("h3")}pt; }}
        ul, ol {{ margin: 0 0 0 10pt; padding: 0; }}
        li {{ margin: 0; padding: 0; }}
        dt {{ font-weight: bold; }}
        dd {{ margin: 0 0 0 7pt; }}
        pre {{ margin: 0; padding: 0; font-family: monospace; font-size: {self.code}pt; line-height: 1.1; }}
        code {{ font-family: monospace; }}
        blockquote {{ margin: 0 0 0 6pt; color: #425563; }}
        figure, figcaption {{ margin: 0; padding: 0; }}
        figcaption {{ font-size: {self.table}pt; color: #425563; }}
        a {{ color: #185675; }}
        """


@dataclass
class Element:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    children: list[Element | str] = field(default_factory=list)

    def text(self):
        return "".join(child if isinstance(child, str) else child.text() for child in self.children)

    def markup(self, image_source, text_markup=escape):
        attrs = {key: value for key, value in self.attrs.items()
                 if key in {"href", "id", "alt", "src", "dir", "lang", "start", "type", "title"}}
        if self.tag == "img":
            attrs["src"] = image_source(attrs.get("src", ""))
        options = "".join(f' {key}="{escape(value, quote=True)}"' for key, value in attrs.items())
        if self.tag in VOID:
            return f"<{self.tag}{options}>"
        contents = "".join(text_markup(child) if isinstance(child, str)
                           else child.markup(image_source, text_markup)
                           for child in self.children)
        return f"<{self.tag}{options}>{contents}</{self.tag}>"


class DocumentParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Element("")
        self.stack = [self.root]
        self.settings = None
        self.base = ""
        self.lang = "en"
        self.direction = ""

    def handle_starttag(self, tag, attrs):
        attrs = {key: value or "" for key, value in attrs}
        if tag == "meta" and attrs.get("name") == "mdprint-flow":
            self.settings = Settings(**json.loads(attrs["content"]))
        elif tag == "base":
            self.base = attrs.get("href", "")
        elif tag == "html":
            self.lang = attrs.get("lang", "en")
            self.direction = attrs.get("dir", "")
        element = Element(tag, attrs)
        self.stack[-1].children.append(element)
        if tag not in VOID:
            self.stack.append(element)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if data:
            self.stack[-1].children.append(data)


def elements(node, tags):
    for child in node.children:
        if isinstance(child, Element):
            if child.tag in tags:
                yield child
            else:
                yield from elements(child, tags)


def blocks(node):
    """Keep structural Markdown blocks and flatten containers that group the page flow."""
    for child in node.children:
        if isinstance(child, str):
            if child.strip():
                yield Element("p", children=[child])
        elif child.tag in {"main", "body", "article", "section"}:
            yield from blocks(child)
        elif child.tag not in {"script", "style"}:
            yield child


def wrap_code(text, width, font, size):
    """Wrap without losing indentation or clipping long identifiers."""
    result = []
    limit = max(1, int(width / font.glyph_advance(ord("m")) / size))
    for line in text.rstrip("\n").expandtabs(4).split("\n"):
        carry = min(len(line) - len(line.lstrip()), limit // 3)
        indent = " " * carry
        while len(line) > limit:
            cut = line.rfind(" ", carry + 1, limit + 1)
            if cut < 1:
                cut = limit
            result.append(line[:cut])
            line = indent + line[cut:].lstrip(" ")
        result.append(line)
    return "\n".join(result)


def wrap_words(text, width, font, size):
    """Provide optional break points for long identifiers and URLs."""
    def split(match):
        word = match.group()
        if len(word) * size <= width or font.text_length(word, fontsize=size) <= width:
            return word
        parts, actual, used = [], "", 0.0
        for character, advance in zip(word, font.char_lengths(word, fontsize=size)):
            if actual and advance + used > width:
                parts.append(actual)
                actual, used = "", 0.0
            actual += character
            used += advance
        return "\u200b".join([*parts, actual])

    return escape(WORD.sub(split, text))


@dataclass
class Table:
    caption: str
    headers: list[list[Element]]
    rows: list[list[Element]]

    @classmethod
    def read(cls, element):
        headers, rows = [], []
        for child in element.children:
            if not isinstance(child, Element):
                continue
            if child.tag in {"thead", "tbody", "tfoot", "tr"}:
                group = [child] if child.tag == "tr" else list(elements(child, {"tr"}))
                for row in group:
                    cells = list(elements(row, {"th", "td"}))
                    if cells:
                        if any(cell.attrs.get(key, "1") != "1" for cell in cells for key in ("colspan", "rowspan")):
                            raise ValueError("Dense tables support rectangular Markdown tables without merged cells.")
                        (headers if child.tag == "thead" else rows).append(cells)
        caption = next((child.text() for child in element.children
                        if isinstance(child, Element) and child.tag == "caption"), "")
        return cls(caption, headers, rows)

    def choose_widths(self, settings, font):
        rows = self.headers + self.rows
        count = max(map(len, rows))
        minimum = [PADDING * 2 + settings.table] * count
        preferred = minimum.copy()
        for row in rows:
            for index, cell in enumerate(row):
                text = " ".join(cell.text().split())
                longest = max((font.text_length(word, fontsize=settings.table)
                               for word in text.split()), default=settings.table)
                natural = font.text_length(text, fontsize=settings.table)
                minimum[index] = max(minimum[index], min(longest * 1.03, 90) + 2 * PADDING)
                preferred[index] = max(preferred[index], min(natural, 90) + 2 * PADDING, minimum[index])
        candidates = sorted({*range(1, min(3, settings.columns) + 1), settings.columns})
        span = candidates[-1]
        column_width = settings.column_width
        width = span * column_width + (span - 1) * settings.gap
        for candidate in candidates:
            available = candidate * column_width + (candidate - 1) * settings.gap
            if sum(preferred) <= available:
                span, width = candidate, available
                break
        if sum(minimum) > width:
            # Emergency breaks in long tokens are allowed only after trying the full measure.
            minimum = [PADDING * 2 + settings.table] * count
            if sum(minimum) > width:
                raise ValueError("The table has too many fields for this paper and text size.")
        spare = width - sum(minimum)
        demand = [max(p - m, 1) for p, m in zip(preferred, minimum)]
        total_demand = sum(demand)
        return span, [m + spare * d / total_demand for m, d in zip(minimum, demand)]


def parse(html):
    parser = DocumentParser()
    parser.feed(html)
    parser.close()
    if parser.settings is None:
        raise ValueError("Dense rendering requires page and type settings from a Markdown job.")
    return parser


def table_spans(markup, settings):
    parser = DocumentParser()
    parser.feed(markup)
    parser.close()
    font = fitz.Font("hebo")
    tables = (Table.read(item) for item in blocks(parser.root) if item.tag == "table")
    return [table.choose_widths(settings, font)[0] for table in tables if table.headers or table.rows]
