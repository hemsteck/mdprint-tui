"""Partition wide Markdown tables by column while retaining their row structure."""
import re
from copy import deepcopy

from .block_layout import horizontal_padding, style
from .measure import PADDING, Element, Table, elements

# A sign, currency, grouped number, optional uncertainty and a unit stay one value.
NUMBER = re.compile(
    r"(?P<prefix>[(+±−–-]?\s*(?:[$€£¥₹]|[A-Z]{3})?\s*[+−-]?)"
    r"(?P<value>\d(?:[\d.,'’\u202f\u00a0 ]*\d)?|[.,]\d+)"
    r"(?P<suffix>(?:[eE][+−-]?\d+)?(?:\(\d+\)|\s*±\s*[\d.,]+)?"
    r"(?:\s*[%‰°µμΩ$€£¥₹a-zA-Z][\w%/°²³·⁻−-]*)?\)?)"
)


def numeric_parts(text, separator):
    match = NUMBER.fullmatch(text)
    if not match:
        return None
    value = match["value"]
    mark = {"comma": ",", "dot": "."}.get(separator)
    if mark is None:
        mark = "," if value.rfind(",") > value.rfind(".") else "."
        if value.count(mark) > 1:
            mark = ""
    pos = value.rfind(mark) if mark else -1
    if pos < 0:
        pos = len(value)
    return match["prefix"] + value[:pos], value[pos:] + match["suffix"]


def decimal_modes(setting, count):
    if setting in ("auto", "comma", "dot", "off"):
        return [setting] * count
    modes = ["off"] * count
    for part in setting.split(","):
        column, _, mode = part.strip().partition(":")
        if not column.isdecimal() or not 1 <= int(column) <= count or mode not in ("auto", "comma", "dot", "off"):
            raise ValueError(f"Choose decimal columns from 1 to {count}, e.g. 2:dot,3:comma.")
        modes[int(column) - 1] = mode
    return modes


def align_numbers(table, modes):
    """Align the decimal boundary without inserting characters into the data."""
    required = [0] * len(modes)
    for column, mode in enumerate(modes):
        if mode == "off":
            continue
        values = []
        for row in table.rows:
            cell = row[column]
            if not cell.text().strip():
                continue
            # Keep rich markup, links, and formulas intact. Source markers are empty.
            if any(isinstance(child, Element) and child.attrs.get("class") != "mdp-table-source"
                   for child in cell.children):
                continue
            parts = numeric_parts(cell.text(), mode)
            if parts:
                values.append((cell, *parts))
        if not values:
            continue
        if mode == "auto" and not any(right.startswith((".", ",")) for _, _, right in values):
            continue
        # Reserve a common suffix width, so signs and varying integer lengths align
        # against the same position in every right-aligned cell.
        width = max(len(right) for _, _, right in values)
        for cell, left, right in values:
            markers = [child for child in cell.children if isinstance(child, Element)]
            required[column] = max(required[column], len(left) + width)
            style(cell, "text-align:right")
            tail = Element("span", {"style": f"display:inline-block;text-align:left;width:{width}ch"}, [right])
            cell.children = markers + [Element("span", {"class": "mdp-decimal"}, [left, tail])]

    return required


def partition(widths, available, repeat, limit):
    """Pack consecutive fields with the selected identifiers at the left of each panel."""
    if len(set(repeat)) != len(repeat) or any(i < 0 or i >= len(widths) for i in repeat):
        raise ValueError("Repeated columns must be distinct column numbers in this table.")
    data = [i for i in range(len(widths)) if i not in repeat]
    if not data:
        if sum(widths) <= available:
            return [list(range(len(widths)))]
        raise ValueError("Leave a data column beside the repeated identifiers.")
    reserved = sum(widths[i] for i in repeat)
    groups, current = [], []
    used = reserved
    for i in data:
        if current and (used + widths[i] > available or limit and len(current) >= limit):
            groups.append(repeat + current)
            current = []
            used = reserved
        if used + widths[i] > available + 1e-6:
            raise ValueError(f"Column {i + 1} and the repeated identifiers need a wider span or fewer identifiers.")
        current.append(i)
        used += widths[i]
    groups.append(repeat + current)
    return groups if len(groups) > 1 else [list(range(len(widths)))]


def project_table(node, columns, number, total):
    """Copy the selected cells, with links, source markers, and original alignment."""
    panel = Element("table", node.attrs.copy())
    caption = next(elements(node, {"caption"}), None)
    label = deepcopy(caption) if caption else Element("caption", {"class": "mdp-table-caption"})
    label.children.append(f"{' · ' if caption else ''}Panel {number} of {total}")
    panel.children.append(label)
    for group in node.children:
        if not isinstance(group, Element) or group.tag not in ("thead", "tbody", "tfoot", "tr", "colgroup"):
            continue
        if group.tag == "colgroup":
            cols = list(elements(group, {"col"}))
            if len(cols) > max(columns):
                selected = [deepcopy(cols[i]) for i in columns]
                weights = [float(col.attrs["style"].removeprefix("width:").removesuffix("%")) for col in selected]
                for col, weight in zip(selected, weights):
                    col.attrs["style"] = f"width:{100 * weight / sum(weights):.3f}%"
                panel.children.append(Element("colgroup", group.attrs.copy(), selected))
            continue
        target = Element(group.tag, group.attrs.copy())
        panel.children.append(target)
        for row in ([group] if group.tag == "tr" else elements(group, {"tr"})):
            cells = list(elements(row, {"th", "td"}))
            chosen = [deepcopy(cells[i]) for i in columns]
            if group.tag == "tr":
                target.children = chosen
            else:
                target.children.append(Element("tr", row.attrs.copy(), chosen))
    panel.attrs["data-mdp-panel"] = str(number)
    return panel


def validate_columns(options, count):
    modes = decimal_modes(options.get("decimal", "off"), count)
    repeat = [i - 1 for i in options.get("repeat", [1])]
    if len(set(repeat)) != len(repeat) or any(i < 0 or i >= count for i in repeat):
        raise ValueError(f"Choose distinct identifying columns from 1 to {count}.")
    if options.get("panels") == "off" and options.get("panel_columns"):
        raise ValueError("Enable panels or clear the data column limit.")
    return modes, repeat


def table_panels(node, options, settings, font, available, padding_css=""):
    """Return each table with the minimum width needed to protect its numbers."""
    table = Table.read(node)
    rows = table.headers + table.rows
    if not rows:
        return [(node, 0)], settings.table
    count = len(rows[0])
    if not count or any(len(row) != count for row in rows):
        raise ValueError("Table panels require rectangular rows.")
    modes, repeat = validate_columns(options, count)
    digits = align_numbers(table, modes)
    if options.get("rows"):
        for row in elements(node, {"tr"}):
            style(row, "break-inside:" + ("auto" if options["rows"] == "split" else "avoid"))
    limit = options.get("panel_columns", 0)
    size = settings.table
    mode = options.get("overflow", "wrap")
    # Text can break within a long token. Aligned values must fit as a unit.
    inset = max(2 * PADDING, horizontal_padding(padding_css, size, 2 * PADDING) + 1)
    floors = [max(size, n * size * 0.72) + inset for n in digits]
    widths = floors.copy()
    for i, column in enumerate(zip(*rows)):
        for cell in column:
            for word in cell.text().split():
                width = font.text_length(word, fontsize=size) * 1.05
                if mode == "wrap":
                    width = min(width, 90)
                widths[i] = max(widths[i], width + inset)
    if mode != "wrap":
        # Try the widest allowed span and panel layout before reducing type.
        fixed = sum(widths[i] for i in repeat)
        widest = max((w for i, w in enumerate(widths) if i not in repeat), default=0)
        required = sum(widths) if options.get("panels") == "off" else fixed + widest
        if required > available:
            padding = inset * (count if options.get("panels") == "off" else len(repeat) + bool(widest))
            ratio = (available - padding) / (required - padding)
            if mode == "stop" or ratio * size < options.get("min_pt", 1):
                raise ValueError("The table cannot fit without wrapping or reducing type below its limit.")
            size *= ratio
            widths = [(w - inset) * ratio + inset for w in widths]
            style(node, f"font-size:{size:g}pt")
        floors = widths.copy()
    groups = [list(range(count))]
    if options.get("panels") != "off" and (sum(widths) > available or limit):
        # If the identifiers and one field cannot fit, break words in those
        # columns only. Never split the text of an aligned measurement.
        if sum(widths[i] for i in repeat) + max((w for i, w in enumerate(widths)
                                                  if i not in repeat), default=0) > available:
            for i in repeat:
                widths[i] = floors[i]
            remaining = available - sum(widths[i] for i in repeat)
            for i in range(count):
                if i not in repeat:
                    widths[i] = max(floors[i], min(remaining, widths[i]))
        groups = partition(widths, available, repeat, limit)
    if any(digits) or len(groups) > 1 or mode != "wrap":
        style(node, "table-layout:auto;overflow-wrap:anywhere")
    panels = []
    identifiers = set()

    def preserve_targets(element):
        identifier = element.attrs.get("id")
        if identifier in identifiers:
            element.attrs.pop("id")
        elif identifier:
            identifiers.add(identifier)
        for child in element.children:
            if isinstance(child, Element):
                preserve_targets(child)

    for number, columns in enumerate(groups, 1):
        need = sum(floors[i] for i in columns)
        if need > available + 1e-6:
            raise ValueError("These columns cannot fit. Allow panels, increase the span or reduce the type size.")
        panel = node if len(groups) == 1 else project_table(node, columns, number, len(groups))
        if len(groups) > 1:
            preserve_targets(panel)
        panels.append((panel, need))
    return panels, size
