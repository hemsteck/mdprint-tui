"""Prepare measured column bands for the Vivliostyle renderer."""
import re
from html import escape
from math import ceil

import pymupdf as fitz

from .dense_content import (
    HEADING,
    PADDING,
    VOID,
    DocumentParser,
    Element,
    Settings,
    Table,
    elements,
)
from .mdrender import code_cells

MAIN = re.compile(r"<main\b[^>]*>.*?</main>", re.S)
SPAN = re.compile(r"<!--\s*mdprint:span\s*=\s*(\d{1,2})\s*-->")
DETAILS = re.compile(r"<details><summary>([^<>]+)</summary>")
FLOAT_LINK = "https://mdprint.invalid/layout-float/"
CSS = """
main.mdp-fluid { column-count: 1; column-width: auto; }
.mdp-fluid-flow {
  column-count: var(--mdp-columns); column-gap: var(--mdp-column-gap);
  column-fill: var(--mdp-column-fill, balance);
  column-rule: var(--mdp-column-rule-width, 0pt)
               var(--mdp-column-rule-style, solid) var(--mdp-column-rule-color, currentColor);
}
.mdp-fluid-band {
  display: grid;
  grid-template-columns: repeat(var(--mdp-columns), minmax(0, 1fr));
  column-gap: var(--mdp-column-gap);
  align-items: start;
}
.mdp-fluid-band > div { grid-column: span var(--mdp-fluid-span); min-width: 0; }
.mdp-fluid-band > div > table { width: 100%; }
.mdp-fluid-band pre.mdp-wrap { white-space: pre-wrap; overflow-wrap: anywhere; }
.mdp-fluid-companion {
  column-count: var(--mdp-fluid-span);
  column-gap: var(--mdp-column-gap);
  column-fill: balance;
}
.mdp-fluid-section { break-inside: avoid; }
.mdp-fluid-keep { break-inside: avoid; }
.mdp-fluid-float {
  float-reference: page;
  float: block-end inline-start;
  break-inside: avoid;
}
.mdp-fluid-float table { width: 100%; }
.mdp-fluid-marker {
  color: transparent !important; font-size: 1pt !important; text-decoration: none !important;
}
"""


def markup(node):
    if isinstance(node, str):
        return escape(node)
    attrs = "".join(f' {name}="{escape(value, quote=True)}"' for name, value in node.attrs.items())
    body = "" if node.tag in VOID else "".join(map(markup, node.children)) + f"</{node.tag}>"
    return f"<{node.tag}{attrs}>{body}"


def mark_float(anchor, table, number):
    """Track the original paragraph and both ends of a compact table in the PDF."""
    caption = next(elements(table, {"caption"}))
    last_cell = list(elements(table, {"th", "td"}))[-1]
    for role, node in (("anchor", anchor), ("table", caption), ("end", last_cell)):
        node.children.append(Element("a", {
            "class": "mdp-fluid-marker", "href": f"{FLOAT_LINK}{number}/{role}", "aria-hidden": "true",
        }, ["\u00a0"]))


def adjacent_blocks(children, index):
    """Keep a following section heading with its lead when using free tracks."""
    following = children[index:index + 2]
    if not following or not isinstance(following[0], Element):
        return []
    count = 2 if HEADING.fullmatch(following[0].tag) else 1
    lead = following[count - 1:count]
    if lead and isinstance(lead[0], Element) and lead[0].tag in {"p", "ol", "ul"}:
        if not SPAN.fullmatch(lead[0].text().strip()):
            return following[:count]
    return []


def measure_table_height(rows, widths, font, size):
    return sum(4 + size * 1.15 * max(
        max(1, ceil(font.text_length(value.text(), fontsize=size) / max(1, width - 2 * PADDING)))
        for value, width in zip(row, widths))
        for row in rows)


def measure_prose_height(block, settings, font):
    heading = HEADING.fullmatch(block.tag)
    size = settings.heading_size(block.tag) if heading else settings.body
    gap = settings.heading_gap if heading else settings.paragraph_gap
    lines = [item.text() for item in elements(block, {"li"})] if block.tag in {"ol", "ul"} else [block.text()]
    width = max(1, settings.column_width - (12 if block.tag in {"ol", "ul"} else 0))
    count = sum(max(1, ceil(font.text_length(line, fontsize=size) / width)) for line in lines)
    return gap + size * settings.leading * count


def adjacent_flow(children, index, slots, height, settings, font):
    """Reserve consecutive prose groups up to the estimated free column area."""
    contents, used = [], 0
    available = min(height, settings.height - settings.margins[0] - settings.margins[2]) * slots
    while following := adjacent_blocks(children, index + used):
        occupied = sum(measure_prose_height(block, settings, font) for block in following)
        if occupied > available:
            break
        fragment = "".join(map(markup, following))
        if len(following) > 1:
            fragment = f'<div class="mdp-fluid-section">{fragment}</div>'
        contents.append(fragment)
        used += len(following)
        available -= occupied
    return "".join(contents), used


def plan_markup(html, job, geom, *, code_pt):
    settings = Settings.from_job(job, geom)
    compact = job.content.wide_table_flow == "compact"
    font = fitz.Font("hebo")
    if settings.columns < 2:
        return html, []
    chosen = []

    def arrange(match):
        parser = DocumentParser()
        parser.feed(match[0])
        parser.close()
        main = next(elements(parser.root, {"main"}))
        main.attrs["class"] = f'{main.attrs.get("class", "")} mdp-fluid'.strip()
        children = [child for child in main.children if isinstance(child, Element) or child.strip()]
        groups, flow = [], []
        index, override = 0, None

        def flush():
            if flow:
                groups.append('<div class="mdp-fluid-flow">' + "".join(map(markup, flow)) + "</div>")
                flow.clear()

        def cell(span, contents, kind=""):
            klass = f' class="{kind}"' if kind else ""
            return f'<div{klass} style="--mdp-fluid-span:{span}">{contents}</div>'

        while index < len(children):
            item = children[index]
            index += 1
            tag = item.tag if isinstance(item, Element) else ""
            if tag == "p":
                text = item.text().strip()
                annotation = SPAN.fullmatch(text)
                if annotation:
                    override = max(1, min(settings.columns, int(annotation[1])))
                    continue
                details = DETAILS.fullmatch(text)
                if details:
                    item = Element("p", children=[Element("strong", children=[details[1]])])
                elif text == "</details>":
                    continue

            span = 1
            natural_span, height = 1, 0
            short_table = False
            captioned = False
            if tag == "table":
                table = Table.read(item)
                captioned = bool(table.caption)
                rows = table.headers + table.rows
                if (rows and job.content.span_wide_tables and job.content.table_wrap == "off"
                        and max(map(len, rows)) >= job.content.span_min_table_cols):
                    natural_span, widths = table.choose_widths(settings, font)
                    span = natural_span
                    height = measure_table_height(rows, widths, font, settings.table)
                    short_table = height < (settings.height - settings.margins[0] - settings.margins[2]) / 3
            elif tag == "pre" or tag == "figure" and "mdp-code-figure" in item.attrs.get("class", "").split():
                code = item if tag == "pre" else next(elements(item, {"pre"}), None)
                if code is not None:
                    classes = code.attrs.get("class", "").split()
                    if "mdp-wide" in classes:
                        span = settings.columns
                    elif "mdp-wrap" in classes:
                        line_limit = settings.column_width / (code_pt * job.content.code_font_ratio)
                        if max(map(code_cells, code.text().splitlines()), default=0) > line_limit:
                            span = 2
            image = tag == "p" and len(item.children) == 1 and isinstance(item.children[0], Element)
            image = image and item.children[0].tag == "img"
            if override is not None and (tag in {"table", "pre", "figure"} or image):
                span = override
            override = None
            if tag == "table":
                chosen.append(span)
            if span == 1:
                flow.append(item)
                continue
            follows_heading = bool(flow and isinstance(flow[-1], Element) and HEADING.fullmatch(flow[-1].tag))
            has_anchor = bool(flow and isinstance(flow[-1], Element) and flow[-1].tag == "p")
            if compact and short_table and captioned and has_anchor and job.content.table_page_floats:
                width = span * settings.column_width + (span - 1) * settings.gap
                mark_float(flow[-1], item, len(chosen))
                flush()
                groups.append(f'<div class="mdp-fluid-float" style="width:{width:.4f}pt">{markup(item)}</div>')
                continue
            heading = []
            if follows_heading:
                heading.append(flow.pop())
            flush()
            band = cell(span, "".join(map(markup, heading + [item])), "mdp-fluid-keep" if short_table else "")
            if compact and tag == "table" and span < settings.columns:
                if rows and span != natural_span:
                    track = span * settings.column_width + (span - 1) * settings.gap
                    count = max(map(len, rows))
                    height = measure_table_height(rows, [track / count] * count, font, settings.table)
                slots = settings.columns - span
                companion, consumed = adjacent_flow(children, index, slots, height, settings, font)
                if consumed:
                    band += cell(slots, companion, "mdp-fluid-companion")
                    index += consumed
            groups.append(f'<div class="mdp-fluid-band">{band}</div>')
        flush()
        attrs = "".join(f' {name}="{escape(value, quote=True)}"' for name, value in main.attrs.items())
        return f"<main{attrs}>" + "".join(groups) + "</main>"

    return MAIN.sub(arrange, html), chosen
