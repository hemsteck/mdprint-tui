"""Job-local sizing choices for the Vivliostyle column planner."""
from __future__ import annotations

import hashlib
import re
import subprocess
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pymupdf as fitz

from .mdrender import code_cells
from .measure import Element, elements
from .proof_inspection import role_for_node
from .units import PT_PER_MM, css_len, css_relative, length_var_mm

ANNOTATION = re.compile(r"<!--\s*mdprint:\s*((?:[a-z_]+\s*=\s*[^\s>]+\s*)+)-->")
LIMITS = {"span": 12, "min_span": 12, "max_span": 12, "panel_columns": 1000}
SIZES = ("size_pt", "min_pt", "max_pt")
WIDTHS = ("width_mm", "min_mm", "max_mm")
MODES = {"overflow": ("wrap", "shrink", "stop"), "panels": ("auto", "off"),
         "rows": ("keep", "split"), "notes": ("inline", "float")}


def check_options(options):
    if not isinstance(options, dict):
        raise ValueError("Block layout must be a set of options.")
    for key, value in options.items():
        if key in LIMITS:
            valid = type(value) is int and 1 <= value <= LIMITS[key]
        elif key in SIZES:
            valid = type(value) in (float, int) and 1 <= value <= 144
        elif key in WIDTHS:
            valid = type(value) in (float, int) and 0 < value <= 3000
        elif key in MODES:
            valid = value in MODES[key]
        elif key == "repeat":
            valid = isinstance(value, list) and all(type(i) is int and i > 0 for i in value)
        elif key == "decimal":
            valid = isinstance(value, str)
        else:
            raise ValueError(f"Unknown block layout option {key!r}.")
        if not valid:
            raise ValueError(f"Invalid block layout value for {key} · {value!r}.")
    for key, name, low, high in (("pt", "size_pt", 1, 144), ("mm", "width_mm", 0, 3000), ("span", "span", 1, 12)):
        minimum, maximum = options.get("min_" + key, low), options.get("max_" + key, high)
        preferred = options.get(name, minimum)
        if not minimum <= preferred <= maximum:
            raise ValueError(f"Choose a preferred {key} within the minimum and maximum.")


def annotation(text):
    match = ANNOTATION.fullmatch(text)
    if not match:
        return None
    options = {}
    for pair in re.sub(r"\s*=\s*", "=", match[1]).split():
        key, value = pair.split("=", 1)
        if key in LIMITS:
            value = int(value)
        elif key in SIZES + WIDTHS:
            value = float(value)
        elif key == "repeat":
            value = [] if value == "none" else [int(i) for i in value.split(",")]
        options[key] = value
    check_options(options)
    return options


def block_kind(node):
    if node.tag == "table":
        return "table"
    if node.tag == "pre" or "mdp-code-figure" in node.attrs.get("class", "").split():
        return "code"
    if node.tag == "figure" or (node.tag == "p" and len(node.children) == 1
                                and isinstance(node.children[0], Element) and node.children[0].tag == "img"):
        return "figure"
    if node.tag in ("ul", "ol", "dl"):
        return "list"
    if node.tag in ("blockquote", "aside") or "callout" in node.attrs.get("class", ""):
        return "callout"
    if node.tag == "p":
        return "paragraph"
    if node.tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
        return "heading"
    return ""


@dataclass
class Block:
    key: str
    kind: str
    title: str
    source: dict
    columns: int = 0
    role: str = ""


class Blocks:
    def __init__(self):
        self.counts = Counter()
        self.items = []

    def collect(self, children):
        pending = {}
        for node in children:
            if not isinstance(node, Element):
                yield node, None
                continue
            if node.tag == "p":
                options = annotation(node.text().strip())
                if options is not None:
                    pending = options
                    continue
            kind = block_kind(node)
            if not kind:
                pending = {}
                yield node, None
                continue
            text = node.text()
            if kind == "table":
                text = "\x1f".join(cell.text() for cell in elements(node, {"th", "td"}))
            elif kind == "figure":
                text += " ".join(img.attrs.get("src", "") for img in elements(node, {"img"}))
            digest = hashlib.sha256(text.encode()).hexdigest()[:16]
            base = f"{kind}-{digest}"
            self.counts[base] += 1
            key = f"{base}-{self.counts[base]}"
            title = " ".join(text.split())[:85]
            columns = 0
            if kind == "table":
                row = next(elements(node, {"tr"}), None)
                if row:
                    columns = sum(1 for _ in elements(row, {"th", "td"}))
            block = Block(key, kind, title, pending, columns, role_for_node(node, kind))
            self.items.append(block)
            node.attrs["data-mdp-block"] = key
            if block.role:
                node.attrs["data-mdp-role"] = block.role
            yield node, block
            pending = {}


def track_width(settings, span):
    return span * settings.column_width + (span - 1) * settings.gap


def span_bounds(options, columns):
    minimum = options.get("span", options.get("min_span", 1))
    maximum = min(columns, options.get("max_span", options.get("span", columns)))
    if minimum > maximum:
        raise ValueError(f"Needs {minimum} columns but only {maximum} are available.")
    return minimum, maximum


def type_size(options, default):
    return min(options.get("max_pt", 144), max(options.get("min_pt", 1), options.get("size_pt", default)))


def resolved_size(value, fallback, body):
    if absolute := css_len(value):
        return length_var_mm(f"{absolute[0]}{absolute[1]}", fallback / PT_PER_MM) * PT_PER_MM
    if relative := css_relative(value):
        if relative[1] in ("em", "%"):
            return relative[0] * body / (100 if relative[1] == "%" else 1)
    return fallback


def fit_figure(node, options, settings):
    minimum, maximum = span_bounds(options, settings.columns)
    floor = options.get("min_mm", 0)
    preferred = options.get("width_mm", floor)
    span = next((i for i in range(minimum, maximum + 1)
                 if preferred * PT_PER_MM <= track_width(settings, i)), maximum)
    available = track_width(settings, span) / PT_PER_MM
    if floor > available or (preferred > available and options.get("overflow") == "stop"):
        raise ValueError(f"Image width exceeds the available {available:.1f} mm.")
    cap = min(available, options.get("max_mm", available))
    for image in elements(node, {"img"}):
        width = f"{min(preferred, cap):g}mm" if "width_mm" in options else "auto"
        style(image, f"width:{width};min-width:{floor:g}mm;max-width:{cap:g}mm;height:auto;object-fit:contain")
    return span


def fit_text(node, options, settings, font, size):
    minimum, maximum = span_bounds(options, settings.columns)
    if options.get("overflow") not in ("stop", "shrink"):
        return minimum, size
    needed = max((font.text_length(word, fontsize=1) for word in node.text().split()), default=0)
    inset = 16 if node.tag in {"ul", "ol", "dl", "blockquote", "aside"} else 0
    span = next((i for i in range(minimum, maximum + 1)
                 if needed * size + inset <= track_width(settings, i)), maximum)
    available = track_width(settings, span) - inset
    if needed and needed * size > available:
        if options["overflow"] == "stop" or needed * options.get("min_pt", 1) > available:
            raise ValueError("The longest word cannot fit. Allow wrapping or widen the block.")
        size = available / needed
    return span, size


def style(node, css):
    node.attrs["style"] = ";".join(filter(None, (node.attrs.get("style", "").rstrip(";"), css)))


@lru_cache(maxsize=24)
def system_font(stack):
    try:
        # Match the entire fallback chain, including the final generic family.
        result = subprocess.run(["fc-match", "-f", "%{file}", "--", stack], capture_output=True,
                                text=True, timeout=2, check=True)
        return result.stdout.strip()
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return ""


def code_face(stack, folder):
    names = [name.strip().strip("'\"") for name in stack.split(",")]
    path = None
    if folder:
        for item in Path(folder).expanduser().iterdir():
            family = re.sub("[-_]regular$", "", item.stem, flags=re.I).replace("_", " ")
            if item.suffix.lower() in (".ttf", ".otf") and family.casefold() == names[0].casefold():
                path = item
                break
    path = path or system_font(",".join(names))
    if path:
        try:
            return fitz.Font(fontfile=str(path))
        except (RuntimeError, ValueError, OSError):
            pass
    return None


def code_measure(lines, face, ratio):
    if not face:
        return max((code_cells(line) * ratio for line in lines), default=0)
    widths = {}
    def advance(char):
        if char not in widths:
            if not code_cells(char):
                widths[char] = 0
            elif face.has_glyph(ord(char)):
                widths[char] = face.glyph_advance(ord(char))
            else:
                widths[char] = code_cells(char) * ratio
        return widths[char]

    return max((sum(map(advance, line)) for line in lines), default=0)


def horizontal_padding(css, size, fallback):
    pads = css.split()
    if not 1 <= len(pads) <= 4:
        return fallback
    right = pads[min(1, len(pads) - 1)]
    left = pads[3] if len(pads) == 4 else right
    return sum(resolved_size(side, fallback / 2, size) for side in (left, right))


def fit_code(node, options, settings, job, code_pt, face, padding_css=""):
    pre = node if node.tag == "pre" else next(elements(node, {"pre"}))
    classes = pre.attrs.get("class", "").split()
    if "mdp-code" not in classes:
        return span_bounds(options, settings.columns)[0], code_pt
    minimum, maximum = span_bounds(options, settings.columns)
    size = type_size(options, code_pt)
    floor = options.get("min_pt", min(size, job.content.code_min_pt))
    lines = pre.text().splitlines()
    measure = code_measure(lines, face, job.content.code_font_ratio)
    # Leave room for the border, padding, and rounding of browser glyph advances.
    needed = measure * 1.035
    padding = max(10, horizontal_padding(padding_css, size, 8) + 2)
    if "mdp-numbered-code" in classes:
        padding += 10
    span = next((i for i in range(minimum, maximum + 1)
                 if needed * size + padding <= track_width(settings, i)), maximum)
    available = track_width(settings, span) - padding
    mode = options.get("overflow", "wrap" if "mdp-wrap" in classes else
                       "shrink" if job.content.code_autofit else "stop")
    if mode == "shrink" and needed * size > available:
        size = max(floor, available / needed)
    if mode != "wrap" and needed * size > available + 0.01:
        raise ValueError(f"Code needs {needed * size + padding:.1f} pt at {size:.2f} pt. "
                         f"Only {available + padding:.1f} pt available. Allow wrapping or widen the block.")
    classes = [name for name in classes if name not in ("mdp-wrap", "mdp-wide", "mdp-narrow")]
    if mode == "wrap":
        classes.append("mdp-wrap")
    pre.attrs["class"] = " ".join(classes)
    if size != code_pt or any(key in options for key in SIZES):
        style(pre, f"font-size:{size:.4f}pt")
    if node is not pre and "mdp-long" in classes:
        style(node, "break-inside:auto")
    return span, size
