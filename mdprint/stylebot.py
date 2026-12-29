"""StyleBot core: CSS block edits, preview hit-testing and view mapping.

Qt-free helpers shared by the StyleBot panel, the PDF block picker and tests:
  * grouped style properties and safe CSS value validation;
  * read/upsert/remove marked ``mdprint-stylebot`` CSS blocks in extra CSS;
  * extract PDF text/image blocks and map preview viewport coordinates to page
    points (so the hover outline and the click hit the same printed block).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import cssselect2
import pymupdf as fitz

from . import colour

#: group title -> (property name, label) pairs, in display order
GROUPS: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    ("Spacing", (
        ("margin-top", "Margin top"), ("margin-right", "Margin right"),
        ("margin-bottom", "Margin bottom"), ("margin-left", "Margin left"),
        ("padding-top", "Padding top"), ("padding-right", "Padding right"),
        ("padding-bottom", "Padding bottom"), ("padding-left", "Padding left"),
    )),
    ("Border & background", (
        ("border-width", "Border width"), ("border-style", "Border style"),
        ("border-color", "Border colour"), ("border-radius", "Corner radius"),
        ("background-color", "Background"),
    )),
    ("Size", (
        ("width", "Width"), ("min-width", "Min width"), ("max-width", "Max width"),
        ("height", "Height"), ("min-height", "Min height"),
    )),
    ("Typography", (
        ("font-size", "Font size"), ("line-height", "Line height"),
        ("font-family", "Font family"), ("font-weight", "Font weight"),
        ("color", "Text colour"), ("text-align", "Text align"),
    )),
)

PROPERTY_ORDER: tuple[str, ...] = tuple(name for _title, rows in GROUPS for name, _label in rows)
PROPERTY_LABELS: dict[str, str] = {name: label for _title, rows in GROUPS for name, label in rows}
COLOR_PROPS = frozenset({"border-color", "background-color", "color"})
BORDER_STYLES = ("none", "solid", "dashed", "dotted", "double")
TEXT_ALIGN = ("left", "right", "center", "justify", "start", "end")
AUTO_OK = frozenset({"width", "min-width", "max-width", "height", "min-height",
                     "margin-top", "margin-right", "margin-bottom", "margin-left"})
LENGTH_PROPS = frozenset(name for name in PROPERTY_ORDER
                         if name.startswith(("margin-", "padding-"))
                         or name in {"width", "min-width", "max-width", "height", "min-height",
                                     "border-width", "border-radius", "font-size"})
_LENGTH = re.compile(r"^-?(?:\d+(?:\.\d+)?|\.\d+)(?:mm|cm|in|pt|px|em|rem|ch|%)?$", re.I)
_NONNEG = re.compile(r"^(?:\d+(?:\.\d+)?|\.\d+)(?:mm|cm|in|pt|px|em|rem|ch|%)?$", re.I)
_UNSAFE = re.compile(r"[;{}<>\x00-\x1f]")
_START = "/* mdprint-stylebot: %s */"
_END = "/* /mdprint-stylebot */"


def validate_selector(selector: str) -> str:
    text = str(selector or "").strip()
    if not text or "\n" in text or "*/" in text or re.search(r"[{};]", text):
        raise ValueError("Enter a single CSS selector for the selected block.")
    try:
        compiled = cssselect2.compile_selector_list(text)
    except Exception as error:  # cssselect2.SelectorError and parser variants
        raise ValueError(f"Enter a valid CSS selector · {error}") from error
    if not compiled:
        raise ValueError("Enter a valid CSS selector for the selected block.")
    return text


def validate_value(name: str, value: str) -> str:
    """Return an error message, or empty when *value* is safe for *name*."""
    name = str(name or "").strip()
    if name not in PROPERTY_LABELS:
        return f"Unknown StyleBot property: {name}"
    text = str(value or "").strip()
    if not text:
        return ""
    if _UNSAFE.search(text):
        return f"{PROPERTY_LABELS[name]} cannot contain ; {{ }} < > or control characters."
    lowered = text.lower()
    if name in COLOR_PROPS:
        if not colour.normalise_colour(text):
            return f"{PROPERTY_LABELS[name]} needs a CSS colour such as #1f3a5f or teal."
        return ""
    if name in LENGTH_PROPS:
        if lowered == "auto" and name in AUTO_OK:
            return ""
        if name == "border-width" and lowered in ("thin", "medium", "thick"):
            return ""
        pattern = _NONNEG
        if name.startswith("margin-"):
            pattern = _LENGTH
        if not pattern.match(lowered):
            if name.startswith("margin-"):
                return f"{PROPERTY_LABELS[name]} needs a length such as 2mm, 4pt or auto."
            return f"{PROPERTY_LABELS[name]} needs a nonnegative length such as 2mm or 4pt."
        if name != "line-height" and lowered not in ("0", "auto") and not re.search(r"[a-z%]$", lowered):
            return f"{PROPERTY_LABELS[name]} needs a unit such as mm, pt or %."
        return ""
    if name == "line-height":
        if re.fullmatch(r"-?(?:\d+(?:\.\d+)?|\.\d+)", lowered):
            return "" if float(lowered) > 0 else "Line height must be positive."
        if re.fullmatch(r"(?:\d+(?:\.\d+)?|\.\d+)(?:mm|cm|in|pt|px|em|rem|%)", lowered):
            return ""
        return "Line height needs a number (1.3) or a length such as 4pt."
    if name == "border-style":
        return "" if lowered in BORDER_STYLES else f"Border style must be one of {', '.join(BORDER_STYLES)}."
    if name == "font-weight":
        return ("" if lowered in ("normal", "bold", "bolder", "lighter")
                or re.fullmatch(r"[1-9]00", lowered)
                else "Font weight must be normal, bold or 100–900.")
    if name == "font-family":
        return "" if len(text) <= 160 else "Font family is too long."
    if name == "text-align":
        return "" if lowered in TEXT_ALIGN else f"Text align must be one of {', '.join(TEXT_ALIGN)}."
    return ""


def _block_pattern(selector: str) -> re.Pattern:
    return re.compile(r"\n?/\* mdprint-stylebot: " + re.escape(selector)
                      + r" \*/\n.*?/\* /mdprint-stylebot \*/\n?", re.S)


def read_block(extra_css: str, selector: str) -> dict[str, str]:
    selector = str(selector or "").strip()
    if not selector:
        return {}
    match = _block_pattern(selector).search(str(extra_css or ""))
    if not match:
        return {}
    values: dict[str, str] = {}
    for line in match.group(0).splitlines():
        found = re.match(r"^\s*([a-z-]+):\s*(.*?);\s*$", line)
        if found and found.group(1) in PROPERTY_LABELS:
            values[found.group(1)] = found.group(2).strip()
    return values


def upsert_block(extra_css: str, selector: str, values: dict) -> str:
    """Replace the marked block for *selector*; empty values remove it."""
    selector = validate_selector(selector)
    cleaned: dict[str, str] = {}
    for name, raw in (values or {}).items():
        text = str(raw or "").strip()
        if not text:
            continue
        error = validate_value(name, text)
        if error:
            raise ValueError(error)
        cleaned[name] = text
    existing = _block_pattern(selector).sub("", str(extra_css or "")).strip()
    if not cleaned:
        return existing
    declarations = "\n".join(
        f"  {name}: {cleaned[name]};" for name in PROPERTY_ORDER if name in cleaned)
    block = (_START % selector + "\n" + selector + " {\n" + declarations + "\n}\n" + _END)
    return f"{existing}\n\n{block}" if existing else block


def remove_block(extra_css: str, selector: str) -> str:
    selector = str(selector or "").strip()
    if not selector:
        return str(extra_css or "").strip()
    return _block_pattern(selector).sub("", str(extra_css or "")).strip()


def apply_to_job(job, selector: str, values: dict) -> str:
    """Write the block into ``job.css.extra_css`` and return the new CSS."""
    job.css.extra_css = upsert_block(job.css.extra_css, selector, values)
    return job.css.extra_css


@dataclass(frozen=True)
class PreviewBlock:
    """One rendered PDF block that can be picked in the preview."""
    box: tuple[float, float, float, float]
    description: str
    text: str = ""
    table_cell: object | None = None

    @property
    def width(self) -> float:
        return self.box[2] - self.box[0]

    @property
    def height(self) -> float:
        return self.box[3] - self.box[1]


def page_blocks(page) -> list[PreviewBlock]:
    """Extract clickable text/image blocks from a PyMuPDF page."""
    blocks: list[PreviewBlock] = []
    flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    for block in page.get_text("dict", flags=flags).get("blocks", []):
        if block.get("type") == 0:
            boxes, texts, first = [], [], None
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    text = str(span.get("text", ""))
                    if not text.strip():
                        continue
                    if first is None:
                        first = span
                    boxes.append(fitz.Rect(span["bbox"]))
                    texts.append(text.strip())
            if boxes and first is not None:
                bounds = fitz.Rect(boxes[0])
                for box in boxes[1:]:
                    bounds.include_rect(box)
                text = " ".join(texts)
                description = (f"PDF text · {first.get('font', '')} · "
                               f"{float(first.get('size', 0)):.2f} pt · "
                               f"#{int(first.get('color', 0)):06x}\n{text[:300]}")
                blocks.append(PreviewBlock(tuple(bounds), description, text))
        elif block.get("type") == 1:
            box = tuple(block.get("bbox", (0, 0, 0, 0)))
            width, height = int(block.get("width", 0)), int(block.get("height", 0))
            blocks.append(PreviewBlock(box, f"PDF image · {width} × {height} px\n", ""))
    return blocks


def block_at(blocks: list[PreviewBlock], x: float, y: float) -> PreviewBlock | None:
    """Smallest block containing page point (x, y), or None."""
    hits = [block for block in blocks
            if block.box[0] <= x <= block.box[2] and block.box[1] <= y <= block.box[3]]
    return min(hits, key=lambda block: block.width * block.height) if hits else None


@dataclass(frozen=True)
class ViewTransform:
    """Map a rendered PDF page in a viewport to/from PDF points."""
    scale: float
    origin_x: float
    origin_y: float

    def to_page(self, x: float, y: float) -> tuple[float, float]:
        return ((x - self.origin_x) / self.scale,
                (y - self.origin_y) / self.scale)

    def to_view(self, x: float, y: float) -> tuple[float, float]:
        return (self.origin_x + x * self.scale,
                self.origin_y + y * self.scale)

    def rect_px(self, box: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
        x0, y0 = self.to_view(box[0], box[1])
        x1, y1 = self.to_view(box[2], box[3])
        return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def view_transform(viewport: tuple[float, float], page_pt: tuple[float, float], *,
                   mode: str = "fit", zoom: float = 1.0,
                   scroll: tuple[float, float] = (0.0, 0.0)) -> ViewTransform:
    """Transform for QPdfView's fit/width/custom modes (single-page view)."""
    vw, vh = float(viewport[0]), float(viewport[1])
    pw, ph = max(1.0, float(page_pt[0])), max(1.0, float(page_pt[1]))
    if mode == "fit":
        scale = min(vw / pw, vh / ph)
    elif mode == "width":
        scale = vw / pw
    else:
        scale = max(float(zoom or 1.0), 1e-6)
    rendered_w, rendered_h = pw * scale, ph * scale
    origin_x = (vw - rendered_w) / 2.0 if rendered_w <= vw else -float(scroll[0])
    origin_y = (vh - rendered_h) / 2.0 if rendered_h <= vh else -float(scroll[1])
    return ViewTransform(scale, origin_x, origin_y)


__all__ = ["AUTO_OK", "BORDER_STYLES", "COLOR_PROPS", "GROUPS", "PROPERTY_LABELS",
           "PROPERTY_ORDER", "PreviewBlock", "TEXT_ALIGN", "ViewTransform",
           "apply_to_job", "block_at", "page_blocks", "read_block", "remove_block",
           "upsert_block", "validate_selector", "validate_value", "view_transform"]
