"""Semantic blocks and width measurements shared by the flow planner."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from html import escape
from html.parser import HTMLParser

from .paper import PT_PER_MM
from .table_columns import DEFAULT_MAX_COLUMN_PT, measure_column_bounds, solve_widths

PADDING = 3
VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
HEADING = re.compile(r"h[1-6]")


@dataclass(frozen=True)
class Settings:
    width: float
    height: float
    margins: tuple[float, float, float, float]
    columns: int
    gap: float
    body: float
    table: float
    leading: float
    heading_scale: float
    paragraph_gap: float
    heading_gap: float
    table_col_min: float = 0.0
    table_col_max: float = DEFAULT_MAX_COLUMN_PT

    @classmethod
    def from_job(cls, job, geom):
        content = job.content
        body = float(content.body_size_pt or 7.5)
        paragraph_gap = content.para_gap_mm
        heading_gap = content.heading_gap_mm
        return cls(geom.page_w_mm * PT_PER_MM, geom.page_h_mm * PT_PER_MM,
                   tuple(margin * PT_PER_MM for margin in geom.margins),
                   geom.content_columns, geom.column_gap_mm * PT_PER_MM, body,
                   max(2.0, body * 0.92 * content.table_scale), float(content.leading or 1.14),
                   content.headings_scale, paragraph_gap * PT_PER_MM if paragraph_gap is not None else 2,
                   heading_gap * PT_PER_MM if heading_gap is not None else 2.8,
                   max(0.0, float(getattr(content, "table_column_min_mm", 0.0) or 0.0)) * PT_PER_MM,
                   max(0.0, float(getattr(content, "table_column_max_mm", 31.75) or 31.75)) * PT_PER_MM)

    @property
    def column_width(self):
        _, right, _, left = self.margins
        return (self.width - right - left - self.gap * (self.columns - 1)) / self.columns

    def heading_size(self, tag):
        return self.body * self.heading_scale * {"h1": 1.65, "h2": 1.25}.get(tag, 1.05)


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

    def handle_starttag(self, tag, attrs):
        attrs = {key: value or "" for key, value in attrs}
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
                            raise ValueError("Table measurement requires rectangular rows without merged cells.")
                        (headers if child.tag == "thead" else rows).append(cells)
        caption = next((child.text() for child in element.children
                        if isinstance(child, Element) and child.tag == "caption"), "")
        return cls(caption, headers, rows)

    def column_rows(self):
        return [[" ".join(cell.text().split()) for cell in row]
                for row in self.headers + self.rows]

    def _bounds(self, settings, font, rows):
        return measure_column_bounds(
            rows, font, settings.table, padding=PADDING,
            max_column_pt=settings.table_col_max or DEFAULT_MAX_COLUMN_PT,
            column_min_pt=settings.table_col_min,
            column_max_pt=settings.table_col_max or DEFAULT_MAX_COLUMN_PT)

    def solve_widths(self, settings, font, available, *, dash_weights=None):
        """Measured widths for an explicit track width (used when a span changes)."""
        rows = self.column_rows()
        bounds = self._bounds(settings, font, rows)
        return solve_widths(
            rows, font, settings.table, available, padding=PADDING,
            max_column_pt=settings.table_col_max or DEFAULT_MAX_COLUMN_PT,
            column_min_pt=settings.table_col_min,
            column_max_pt=settings.table_col_max or DEFAULT_MAX_COLUMN_PT,
            dash_weights=dash_weights, bounds=bounds, strict=True)

    def choose_widths(self, settings, font, dash_weights=None):
        rows = self.column_rows()
        count = max((len(row) for row in rows), default=0)
        if not count:
            return 1, []
        bounds = self._bounds(settings, font, rows)
        minimum = list(bounds.minimum)
        preferred = list(bounds.preferred)
        candidates = range(1, settings.columns + 1)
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
        solution = solve_widths(
            rows, font, settings.table, width, padding=PADDING,
            max_column_pt=settings.table_col_max or DEFAULT_MAX_COLUMN_PT,
            column_min_pt=settings.table_col_min,
            column_max_pt=settings.table_col_max or DEFAULT_MAX_COLUMN_PT,
            dash_weights=dash_weights, bounds=bounds, strict=True)
        return span, list(solution.widths)
