"""Prepare measured column bands for the Vivliostyle renderer."""
import re
from dataclasses import replace
from html import escape
from math import ceil

import pymupdf as fitz

from .block_layout import (
    SIZES,
    WIDTHS,
    Blocks,
    check_options,
    code_face,
    fit_code,
    fit_figure,
    fit_text,
    resolved_size,
    span_bounds,
    style,
    track_width,
    type_size,
)
from .measure import (
    HEADING,
    PADDING,
    VOID,
    DocumentParser,
    Element,
    Settings,
    Table,
    elements,
)
from .table_layout import table_panels

MAIN = re.compile(r"<main\b[^>]*>.*?</main>", re.S)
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
.mdp-decimal { white-space: pre; font-variant-numeric: tabular-nums; }
.mdp-decimal > span { white-space: pre; font-family: var(--mdp-mono-font); }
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


def _hard_break(node):
    """An explicit page/chapter break or rule: companion prose must stop here.

    ``adjacent_flow`` fills the free columns beside a wide table with following
    prose while the table still runs on the same reading page.  A forced page
    break (```pagebreak fence → ``div.mdp-break``), a chapter divider (the h1
    that starts a new chapter with ``mdp-chapter-divider``) or a thematic break
    (``<hr>``) ends that page: pulling text that follows it into the free columns
    would place a later page's prose beside a table it must never share a page
    with.
    """
    if not isinstance(node, Element):
        return False
    if node.tag == "hr":
        return True
    classes = node.attrs.get("class", "").split()
    if "mdp-break" in classes:
        return True
    return node.tag == "h1" and "mdp-chapter-divider" in classes


def adjacent_blocks(children, index):
    """Keep a following section heading with its lead when using free tracks."""
    following = children[index:index + 2]
    if not following or not isinstance(following[0], Element):
        return []
    if _hard_break(following[0]):
        return []
    count = 2 if HEADING.fullmatch(following[0].tag) else 1
    lead = following[count - 1:count]
    if lead and isinstance(lead[0], Element) and lead[0].tag in {"p", "ol", "ul"}:
        if not any("data-mdp-sized" in node.attrs for node in following):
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


def _plain_paragraph(block):
    """A paragraph with only text children can be split safely for a companion cell."""
    return (isinstance(block, Element) and block.tag == "p"
            and all(isinstance(child, str) for child in block.children))


def _split_paragraph(block, available, settings, font):
    """Split a plain paragraph so the head fits ``available`` measured height.

    Returns ``(head, tail)`` with all words preserved in order, or ``None`` when no
    complete line fits.  The remainder stays in the normal flow, so prose never
    overruns the columns beside a wide table.
    """
    words = block.text().split()
    if len(words) < 2 or available <= settings.paragraph_gap:
        return None
    size = settings.body
    line = size * settings.leading
    max_lines = int((available - settings.paragraph_gap) // max(line, 0.1))
    if max_lines < 1:
        return None
    width = max(1, settings.column_width)
    used = 0
    for count in range(1, len(words)):
        trial = " ".join(words[:count])
        lines = max(1, ceil(font.text_length(trial, fontsize=size) / width))
        if lines > max_lines:
            break
        used = count
    if not used:
        return None
    head_attrs = {key: value for key, value in block.attrs.items()
                  if key != "data-mdp-block"}
    head = Element(block.tag, head_attrs, [" ".join(words[:used])])
    tail = Element(block.tag, dict(block.attrs), [" ".join(words[used:])])
    return head, tail


def adjacent_flow(children, index, slots, height, settings, font):
    """Reserve consecutive prose groups up to the measured free column area.

    Headings are kept with their lead paragraph.  A plain paragraph that is too
    tall for the remaining space is split at a measured line boundary: its head
    fills the companion columns and its tail remains in ``children`` for the
    full-width flow.
    """
    contents, used = [], 0
    available = min(height, settings.height - settings.margins[0] - settings.margins[2]) * slots
    while following := adjacent_blocks(children, index + used):
        occupied = sum(measure_prose_height(block, settings, font) for block in following)
        if occupied > available:
            if len(following) == 1 and _plain_paragraph(following[0]):
                split = _split_paragraph(following[0], available, settings, font)
                if split is not None:
                    head, tail = split
                    children[index + used] = tail
                    contents.append(markup(head))
                    available -= measure_prose_height(head, settings, font)
            break
        fragment = "".join(map(markup, following))
        if len(following) > 1:
            fragment = f'<div class="mdp-fluid-section">{fragment}</div>'
        contents.append(fragment)
        used += len(following)
        available -= occupied
    return "".join(contents), used


def main_children(match):
    parser = DocumentParser()
    parser.feed(match[0])
    parser.close()
    main = next(elements(parser.root, {"main"}))
    return main, [child for child in main.children if isinstance(child, Element) or child.strip()]


def block_catalog(html):
    blocks = Blocks()
    for match in MAIN.finditer(html):
        _, children = main_children(match)
        for _ in blocks.collect(children):
            pass
    return blocks.items


def measure_table_tails(hits) -> dict[int, dict]:
    """Measure the last rendered fragment of each tracked table from cell boxes.

    Returns ``{table_index_1based: {page, pages, rows, top, bottom, height}}`` in points.
    """
    by_table: dict[int, list] = {}
    for hit in hits:
        table = int(getattr(hit.cell, "table", 0) or 0)
        by_table.setdefault(table, []).append(hit)
    result: dict[int, dict] = {}
    for table, items in by_table.items():
        pages = sorted({int(item.page) for item in items})
        last_page = pages[-1]
        tail = [item for item in items if int(item.page) == last_page]
        if not tail:
            continue
        row_lines = sorted({item.cell.line for item in tail})
        top = min(item.box[1] for item in tail)
        bottom = max(item.box[3] for item in tail)
        result[table] = {"page": last_page, "pages": pages, "rows": len(row_lines),
                         "top": float(top), "bottom": float(bottom),
                         "height": max(0.0, float(bottom - top))}
    return result


def plan_markup(html, job, geom, *, code_pt, mono="monospace", variables=None, stats=None):
    settings = Settings.from_job(job, geom)
    variables = variables or {}
    body_pt = resolved_size(variables.get("--mdp-body-size"), settings.body, settings.body)
    table_pt = resolved_size(variables.get("--mdp-table-size"), settings.table, body_pt)
    compact = job.content.wide_table_flow == "compact"
    font = fitz.Font("hebo")
    face = None
    if "mdp-code" in html:
        face = code_face(job.content.code_block_font or job.content.mono_font or mono, job.css.font_dir)
    chosen = []
    blocks = Blocks()
    decisions = []

    def note_placement(key, placement, columns=None):
        for decision in decisions:
            if decision["key"] == key:
                decision["placement"] = placement
                if columns is not None:
                    decision["placement_columns"] = columns

    def prepare(children):
        prepared = []
        plans = {}
        for node, block in blocks.collect(children):
            if not block:
                prepared.append(node)
                continue
            options = {**block.source, **job.block_layouts.get(block.key, {})}
            dash_weights = None
            raw_weights = str(node.attrs.get("data-mdp-col-weights", "") or "")
            if raw_weights:
                try:
                    dash_weights = [int(part) for part in raw_weights.split(",") if part.strip()]
                except ValueError:
                    dash_weights = None
            floated = block.kind == "table" and job.content.table_wrap in ("left", "right")
            forced_span = None
            if block.kind == "table" and not options and not floated:
                width_mode = str(getattr(job.content, "table_span", "auto") or "auto")
                if width_mode == "full":
                    forced_span = settings.columns
                elif width_mode == "half":
                    forced_span = max(1, ceil(settings.columns / 2))
                elif width_mode == "column":
                    forced_span = 1
            try:
                check_options(options)
                minimum, maximum = span_bounds(options, settings.columns)
                if options:
                    node.attrs["data-mdp-sized"] = "true"
                if options.get("notes") == "inline":
                    for note in elements(node, {"span"}):
                        if "mdp-sidenote" in note.attrs.get("class", "").split():
                            style(note, "float:none;display:inline;margin:0;width:auto")
                span = minimum
                default = table_pt if block.kind == "table" else body_pt
                if block.kind == "heading":
                    default = settings.heading_size(node.tag)
                size = type_size(options, default)
                if block.kind == "code":
                    span, size = fit_code(node, options, settings, job, code_pt, face, variables.get("--mdp-code-pad", ""))
                    if stats is not None and size < type_size(options, code_pt):
                        stats["shrunk_code_blocks"] += 1
                    if stats is not None and span > 1:
                        stats["wide_code_blocks"] += 1
                else:
                    if block.kind == "figure" and any(key in options for key in WIDTHS):
                        span = fit_figure(node, options, settings)
                    elif block.kind != "table":
                        span, size = fit_text(node, options, settings, font, size)
                    if any(key in options for key in SIZES) or size != default:
                        style(node, f"font-size:{size:g}pt")
                if options.get("overflow") == "wrap":
                    style(node, "overflow-wrap:anywhere")
                if block.kind == "table":
                    if floated:
                        # Float wrap wins over global and per-block spans: it is 48% of one column.
                        span = maximum = 1
                    elif forced_span is not None:
                        span = maximum = forced_span
                    elif not options and not job.content.span_wide_tables:
                        maximum = 1
                    local = replace(settings, table=size)
                    panels, size = table_panels(node, options, local, font, track_width(settings, maximum),
                                                variables.get("--mdp-cell-pad", ""))
                    local = replace(local, table=size)
                else:
                    panels = [(node, 0)]
                for panel, need in panels:
                    height, short, tall_rows = 0, False, []
                    if block.kind == "code" and span > 1:
                        pre = node if node.tag == "pre" else next(elements(node, {"pre"}))
                        height = len(pre.text().splitlines()) * size
                    if block.kind == "table":
                        table = Table.read(panel)
                        rows = table.headers + table.rows
                        if rows:
                            natural, widths = table.choose_widths(local, font,
                                                                 dash_weights=dash_weights)
                            count = max(map(len, rows))
                            if forced_span is not None:
                                span = forced_span
                            elif floated:
                                span = 1
                            elif count >= job.content.span_min_table_cols:
                                span = max(minimum, min(natural, maximum))
                            while span < maximum and track_width(settings, span) < need:
                                span += 1
                            if span != natural:
                                solution = table.solve_widths(
                                    local, font, track_width(settings, span),
                                    dash_weights=dash_weights)
                                widths = list(solution.widths)
                            height = measure_table_height(rows, widths, font, size)
                            printable_height = (settings.height - settings.margins[0]
                                                - settings.margins[2])
                            row_elements = list(elements(panel, {"tr"}))
                            for row_index, (row, row_element) in enumerate(
                                    zip(rows, row_elements), start=1):
                                row_height = measure_table_height([row], widths, font, size)
                                if row_height > printable_height:
                                    tall_rows.append(row_index)
                                    classes = row_element.attrs.get("class", "").split()
                                    if "mdp-row-split" not in classes:
                                        classes.append("mdp-row-split")
                                    row_element.attrs["class"] = " ".join(filter(None, classes))
                                    if stats is not None:
                                        stats["markdown_warnings"].append(
                                            f"Table “{block.title[:40]}” row {row_index} needs "
                                            f"{row_height:.0f} pt, taller than the "
                                            f"{printable_height:.0f} pt printable area; row split allowed.")
                            short = (len(panels) == 1 and not options and
                                     height < printable_height / 3)
                            if options or len(panels) > 1:
                                style(panel, "float:none;width:100%")
                    plans[id(panel)] = span, height, short
                    prepared.append(panel)
                    if options or block.kind in ("table", "code"):
                        constraints = {key: options[key] for key in (
                            "span", "min_span", "max_span", "size_pt", "min_pt", "max_pt",
                            "width_mm", "min_mm", "max_mm", "overflow", "rows", "panels") if key in options}
                        if block.kind == "code" and size < type_size(options, code_pt):
                            reason = f"code shrunk from {type_size(options, code_pt):g} pt to {size:g} pt to fit {span} column(s)"
                        elif block.kind == "table":
                            reason = (f"table placed in {span} column(s); measured height {height:.1f} pt"
                                      + ("; short-table float candidate" if short else "")
                                      + (f"; split allowed for tall row(s) {tall_rows}" if tall_rows else ""))
                        elif block.kind == "figure" and any(key in options for key in WIDTHS):
                            reason = f"figure fitted into {span} column(s) by requested width limits"
                        elif options:
                            reason = f"{block.kind} placed in {span} column(s) by requested constraints"
                        else:
                            reason = f"{block.kind} automatically uses {span} column(s)"
                        decisions.append({
                            "key": block.key, "kind": block.kind, "label": block.title[:85],
                            "span": span, "size_pt": round(size, 3), "requested": options,
                            "width_pt": round(track_width(settings, span), 2),
                            "measured_height_pt": round(float(height), 2),
                            "short_table": bool(short), "panels": len(panels),
                            "source": ("annotation" if block.source else
                                       "job" if block.key in job.block_layouts else "automatic"),
                            "constraints": constraints, "reason": reason,
                            "tall_rows": tall_rows, "placement": "column"})
            except ValueError as error:
                raise ValueError(f"{block.kind.title()} “{block.title}” · {error}") from error
        return prepared, plans

    def arrange(match):
        main, children = main_children(match)
        children, plans = prepare(children)
        main.attrs["class"] = f'{main.attrs.get("class", "")} mdp-fluid'.strip()
        groups, flow = [], []
        index = 0
        table_index = 0
        measured_tails = getattr(job, "_flow_measured_tails", None) or {}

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
                details = DETAILS.fullmatch(text)
                if details:
                    item = Element("p", children=[Element("strong", children=[details[1]])])
                elif text == "</details>":
                    continue

            span, height, short_table = plans.get(id(item), (1, 0, False))
            captioned = tag == "table" and any(elements(item, {"caption"}))
            if tag == "table":
                table_index += 1
                chosen.append(span)
            if span == 1:
                flow.append(item)
                continue
            follows_heading = bool(flow and isinstance(flow[-1], Element) and HEADING.fullmatch(flow[-1].tag)
                                   and "data-mdp-sized" not in flow[-1].attrs)
            has_anchor = bool(flow and isinstance(flow[-1], Element) and flow[-1].tag == "p")
            if compact and short_table and captioned and has_anchor and job.content.table_page_floats:
                width = span * settings.column_width + (span - 1) * settings.gap
                mark_float(flow[-1], item, len(chosen))
                flush()
                note_placement(item.attrs.get("data-mdp-block", ""), "foot-float", span)
                groups.append(f'<div class="mdp-fluid-float" style="width:{width:.4f}pt">{markup(item)}</div>')
                continue
            heading = []
            if follows_heading:
                heading.append(flow.pop())
            flush()
            band = ""
            if heading and "data-mdp-panel" in item.attrs:
                band = cell(settings.columns, markup(heading.pop()))
            note_placement(item.attrs.get("data-mdp-block", "") if isinstance(item, Element) else "",
                           "band", span)
            band += cell(span, "".join(map(markup, heading + [item])), "mdp-fluid-keep" if short_table else "")
            slots = settings.columns - span
            if compact and tag == "table" and "data-mdp-panel" in item.attrs:
                limit = (settings.height - settings.margins[0] - settings.margins[2]) / 3
                while slots and height < limit and index < len(children):
                    following = children[index]
                    if (not isinstance(following, Element) or
                            following.attrs.get("data-mdp-block") != item.attrs["data-mdp-block"]):
                        break
                    width, next_height, _ = plans[id(following)]
                    if width > slots or next_height >= limit:
                        break
                    band += cell(width, markup(following), "mdp-fluid-keep")
                    chosen.append(width)
                    slots -= width
                    index += 1
            if compact and height and slots:
                # A listing can share its spare tracks with short following
                # prose under the same reading-order rules as a wide table.
                if heading:
                    height += measure_prose_height(heading[0], settings, font)
                tail_height = measured_tails.get(table_index) or measured_tails.get(str(table_index))
                effective_height = float(tail_height) if tail_height else height
                companion, consumed = adjacent_flow(children, index, slots, effective_height,
                                                     settings, font)
                if consumed:
                    note_placement(item.attrs.get("data-mdp-block", "") if isinstance(item, Element) else "",
                                   "companion", slots)
                    band += cell(slots, companion, "mdp-fluid-companion")
                    index += consumed
            groups.append(f'<div class="mdp-fluid-band">{band}</div>')
        flush()
        attrs = "".join(f' {name}="{escape(value, quote=True)}"' for name, value in main.attrs.items())
        return f"<main{attrs}>" + "".join(groups) + "</main>"

    result = MAIN.sub(arrange, html)
    if stats is not None:
        stats["block_layouts"] = decisions
        missing = job.block_layouts.keys() - {block.key for block in blocks.items}
        for key in sorted(missing):
            stats["markdown_warnings"].append(f"Block layout {key} has no matching content in this document.")
    return result, chosen
