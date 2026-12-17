"""Paginate measured Markdown blocks into explicit PDF column regions."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass
from html import escape
from itertools import chain
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import url2pathname

import pymupdf as fitz

from .dense_content import HEADING, Element, Table, blocks, elements, parse, wrap_code, wrap_words

ENGINE = "mdprint Dense"
ALIGNMENT = re.compile(r"\btext-align:\s*(left|right|center)\b")


@dataclass
class Row:
    stories: list
    height: float


@dataclass
class TableLayout:
    span: int
    widths: list[float]
    headers: list[Row]
    rows: list[list[Element]]
    first: Row | None
    caption: Row | None

    @property
    def first_segment_height(self):
        return (sum(row.height for row in self.headers)
                + (self.first.height if self.first else 0)
                + (self.caption.height if self.caption else 0))


class Composer:
    """Place source-order blocks into one column or a multi-column table band."""

    def __init__(self, parser):
        self.settings = parser.settings
        self.css = self.settings.stylesheet()
        self.base = parser.base
        self.direction = parser.direction
        self.lang = parser.lang
        self.font = fitz.Font("hebo")
        self.mono = fitz.Font("cour")
        self.archive = fitz.Archive()
        self.images = {}
        self.stream = io.BytesIO()
        self.writer = fitz.DocumentWriter(self.stream)
        self.positions = []
        self.outline = []
        self.decorations = []
        self.device = None
        top, _, bottom, self.left = self.settings.margins
        self.top, self.bottom = top, self.settings.height - bottom
        self.width = self.settings.column_width
        if self.width <= 8 or self.bottom - self.top <= self.settings.body * 3:
            raise ValueError("The page margins and column gaps leave too little room for dense text.")
        self.col = 0
        self.column_count = self.settings.columns
        self.y, self.limit = self.top, self.bottom
        self.band = None
        self.floors = []

    def image_source(self, source):
        if source in self.images:
            return self.images[source]
        url = urlsplit(urljoin(self.base, source))
        if url.scheme == "data":
            return source
        if url.scheme != "file" or url.netloc:
            raise ValueError("Dense layout can include local images. Save remote images beside the Markdown first.")
        path = Path(url2pathname(url.path))
        name = f"image{len(self.images)}{path.suffix.lower()}"
        self.archive.add(path.read_bytes(), name)
        self.images[source] = name
        return name

    def story(self, html, css=""):
        attrs = f' lang="{escape(self.lang, quote=True)}"'
        if self.direction:
            attrs += f' dir="{escape(self.direction, quote=True)}"'
        return fitz.Story(f"<html{attrs}><body>{html}</body></html>", user_css=self.css + css,
                          archive=self.archive)

    def x(self, span=1):
        col = (self.column_count - self.col - span) if self.direction == "rtl" else self.col
        return self.left + col * (self.width + self.settings.gap)

    def start_page(self):
        if self.device is not None:
            self.writer.end_page()
        self.device = self.writer.begin_page(fitz.Rect(0, 0, self.settings.width, self.settings.height))
        self.decorations.append([])
        self.col, self.y, self.limit = 0, self.top, self.bottom
        self.band = None
        self.floors = [self.top] * self.column_count

    def next_column(self):
        self.col += 1
        if self.band:
            first, bottom = self.band
            if self.col < self.column_count:
                self.y = self.floors[self.col]
                return
            self.col, self.y, self.limit = first, bottom, self.bottom
            self.band = None
        elif self.col < self.column_count:
            self.y = self.floors[self.col]
        else:
            self.start_page()

    def draw(self, story):
        def collect(position):
            if position.href or position.id:
                position.page_num = len(self.decorations)
                self.positions.append(position)
        story.element_positions(collect)
        story.draw(self.device)

    def paragraph_story(self, block):
        if block.tag == "pre":
            text = wrap_code(block.text(), self.width, self.mono, self.settings.code)
            return self.story(f"<pre>{escape(text)}</pre>")
        width = self.width - (15 if block.tag in {"ol", "ul"} else 4)
        size = self.settings.heading_size(block.tag) if HEADING.fullmatch(block.tag) else self.settings.body
        markup = block.markup(self.image_source, lambda text: wrap_words(text, width, self.font, size))
        return self.story(markup)

    def balance_before_table(self, items, layout, heading):
        """Fit consecutive whole paragraphs above a wide table on this page."""
        span = layout.span
        start = self.col
        if span < 2 or self.band or start + span > self.column_count or len(items) < 2:
            return False
        floors = self.floors[start:start + span]
        floors[0] = max(floors[0], self.y)
        room = self.bottom - layout.first_segment_height
        if heading:
            story = self.paragraph_story(heading)
            more, used = story.place(fitz.Rect(0, 0, self.width, self.bottom - self.top))
            if more:
                return False
            room -= used[3] + self.settings.heading_gap
        if room <= max(floors):
            return False
        measured = []
        for item in items:
            story = self.paragraph_story(item)
            more, used = story.place(fitz.Rect(0, 0, self.width, room - self.top))
            if more:
                return False
            measured.append((story, used[3] + self.settings.paragraph_gap))
        height = sum(height for _, height in measured)
        goal = max(floors) + height / span
        column, positions = 0, []
        for index, (story, height) in enumerate(measured):
            low = floors[column]
            if index and column + 1 < span and low + height / 2 > goal:
                column += 1
                low = floors[column]
            positions.append((column, low, story))
            floors[column] = low + height
        if not column or max(floors) > room:
            return False
        for column, low, story in positions:
            self.col = start + column
            x = self.x()
            story.reset()
            story.place(fitz.Rect(x, low, x + self.width, room))
            self.draw(story)
        self.floors[start:start + span] = floors
        self.col, self.y = start, max(floors)
        return True

    def paragraph(self, block, next_block, following_table=None):
        if block.tag == "hr":
            if self.y + 4 < self.limit:
                self.y += 4
                self.floors[self.col] = self.y + 1
                x = self.x()
                self.decorations[-1].append((fitz.Rect(x, self.y, x + self.width, self.y), False))
                self.y += 1
            return
        is_heading = HEADING.fullmatch(block.tag)
        story = self.paragraph_story(block)
        previous_column = None
        heading_recorded = False
        reserve = self.settings.body * self.settings.leading * 1.6
        if following_table and following_table.first_segment_height < (self.bottom - self.top) * 0.8:
            reserve = max(reserve, following_table.first_segment_height + self.settings.heading_gap)
        while True:
            x = self.x()
            end = self.limit
            if is_heading and next_block is not None:
                end -= reserve
            if end > self.y:
                more, used = story.place(fitz.Rect(x, self.y, x + self.width, end))
                if used[3] > self.y + 0.01:
                    if is_heading and int(block.tag[1]) <= 3 and not heading_recorded:
                        self.outline.append((int(block.tag[1]), block.text(), len(self.decorations)))
                        heading_recorded = True
                    self.draw(story)
                    self.y = used[3] + (self.settings.heading_gap if is_heading
                                        else self.settings.paragraph_gap)
                    self.floors[self.col] = self.y
                    previous_column = None
                    if not more:
                        return
                elif not more:
                    return
            if self.band is None and self.y == self.top:
                # A non-splittable object can only wait for the full book page once.
                if previous_column:
                    raise ValueError(f"A {block.tag} block is taller than a dense column.")
                previous_column = True
            if following_table and following_table.span > 1:
                self.start_page()
            else:
                self.next_column()

    def measure_row(self, row, widths, header):
        css = (f"body{{font-size:{self.settings.table}pt;line-height:1.13;"
               f"font-weight:{'bold' if header else 'normal'};}}")
        stories = []
        height = 0
        for cell, width in zip(row, widths):
            def text_markup(text):
                return wrap_words(text, width - 7, self.font, self.settings.table)

            markup = "".join(text_markup(child) if isinstance(child, str)
                             else child.markup(self.image_source, text_markup)
                             for child in cell.children)
            align = ALIGNMENT.search(cell.attrs.get("style", ""))
            if align:
                markup = f'<p style="text-align:{align[1]}">{markup}</p>'
            story = self.story(markup, css)
            more, used = story.place(fitz.Rect(0, 0, width - 6, 100000))
            if more:
                raise ValueError("A table cell is too tall for dense layout.")
            height = max(height, used[3])
            stories.append(story)
        return Row(stories, height + 4)

    def draw_row(self, row, widths, x, width, y, header=False):
        height = row.height
        if header:
            self.decorations[-1].append((fitz.Rect(x, y, x + width, y + height), True))
        left = x
        for story, cell_width in zip(row.stories, widths):
            story.reset()
            story.place(fitz.Rect(left + 3, y + 2, left + cell_width - 3, y + height + 1))
            self.draw(story)
            left += cell_width
        self.decorations[-1].append((fitz.Rect(x, y + height, x + width, y + height), False))
        return y + height

    def measure_table(self, block):
        table = Table.read(block)
        if not (table.headers or table.rows):
            return None
        span, widths = table.choose_widths(self.settings, self.font)
        headers = [self.measure_row(row, widths, True) for row in table.headers]
        first = self.measure_row(table.rows[0], widths, False) if table.rows else None
        caption = None
        if table.caption:
            story = self.story(f"<p><b>{escape(table.caption)}</b></p>",
                               f"body{{font-size:{self.settings.table}pt;}}")
            more, used = story.place(fitz.Rect(0, 0, sum(widths) - 6, self.bottom - self.top))
            if more:
                raise ValueError("A table caption is taller than one page.")
            caption = Row([story], used[3] + 4)
        return TableLayout(span, widths, headers, table.rows, first, caption)

    def align_table(self, span):
        if self.band:
            self.col, self.y = self.band
            self.limit = self.bottom
            self.band = None
        if self.col + span > self.column_count:
            self.start_page()
        self.y = max(self.y, *self.floors[self.col:self.col + span])

    def table(self, layout):
        if layout is None:
            return
        span, widths = layout.span, layout.widths
        self.align_table(span)
        header_height = sum(row.height for row in layout.headers)
        width = sum(widths)
        rest = (self.measure_row(row, widths, False) for row in layout.rows[1:])
        rows = iter(chain((layout.first,), rest))
        row = next(rows)
        caption = layout.caption
        while True:
            minimum = header_height + (caption.height if caption else 0) + (row.height if row else 0)
            if minimum > self.bottom - self.top:
                raise ValueError("A table row and its header are taller than one page.")
            if self.y + minimum > self.bottom:
                if span == 1:
                    self.next_column()
                else:
                    self.start_page()
                continue
            x = self.x(span)
            if caption:
                self.y = self.draw_row(caption, [width], x, width, self.y)
                caption = None
            for header in layout.headers:
                self.y = self.draw_row(header, widths, x, width, self.y, header=True)
            while row and self.y + row.height <= self.bottom:
                self.y = self.draw_row(row, widths, x, width, self.y)
                row = next(rows, None)
            self.y += 4
            self.floors[self.col:self.col + span] = [self.y] * span
            if row:
                if span == 1:
                    self.next_column()
                else:
                    self.start_page()
                continue
            if span > 1:
                if self.settings.wide_table_flow == "prose-below":
                    self.floors = [max(floor, self.y) for floor in self.floors]
                elif self.col + span < self.column_count:
                    self.band = self.col, self.y
                    self.col += span
                    self.y, self.limit = self.floors[self.col], self.band[1]
            return

    def render(self, items, target):
        self.start_page()
        prepared = None
        index = prose_end = 0
        try:
            while index < len(items):
                item = items[index]
                if index >= prose_end and item.tag == "p":
                    prose_end = index + 1
                    while prose_end < len(items) and items[prose_end].tag == "p":
                        prose_end += 1
                    heading = (items[prose_end] if prose_end < len(items)
                               and HEADING.fullmatch(items[prose_end].tag) else None)
                    table_index = prose_end + bool(heading)
                    if (not self.band and 2 <= prose_end - index <= 64
                            and table_index < len(items) and items[table_index].tag == "table"):
                        layout = self.measure_table(items[table_index])
                        if layout and self.balance_before_table(items[index:prose_end], layout, heading):
                            prepared, index = layout, prose_end
                            continue
                following = items[index + 1] if index + 1 < len(items) else None
                if "mdp-break" in item.attrs.get("class", "").split():
                    if self.y != self.top or self.col:
                        self.start_page()
                elif item.tag == "table":
                    self.table(prepared or self.measure_table(item))
                    prepared = None
                else:
                    if HEADING.fullmatch(item.tag) and following and following.tag == "table":
                        prepared = prepared or self.measure_table(following)
                        if prepared:
                            self.align_table(prepared.span)
                    self.paragraph(item, following, prepared)
                index += 1
        finally:
            self.writer.end_page()
            self.writer.close()
        self.stream.seek(0)
        anchors = {position.id for position in self.positions if position.id}
        positions = [position for position in self.positions
                     if not (position.href or "").startswith("#") or position.href[1:] in anchors]
        with fitz.Story.add_pdf_links(self.stream, positions) as pdf:
            outline = []
            for level, title, page in self.outline:
                outline.append([1 if not outline else min(outline[-1][0] + 1, level), title, page])
            if outline:
                pdf.set_toc(outline)
            for page, decorations in zip(pdf, self.decorations):
                for rect, shaded in decorations:
                    if shaded:
                        page.draw_rect(rect, color=None, fill=(0.89, 0.93, 0.95), overlay=False)
                    else:
                        page.draw_line(rect.bl, rect.br, color=(0.62, 0.68, 0.71), width=0.25)
            pdf.save(str(target), garbage=4, deflate=True)


def render_document(html, target):
    parser = parse(html)
    body = next(elements(parser.root, {"body"}), Element("body"))
    Composer(parser).render(list(blocks(body)), target)
