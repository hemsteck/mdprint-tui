"""Parse form values without mutating the working job or the user's text."""
import math
import re

from .units import PT_PER_MM, TO_MM, parse_mm


def _length_example(field, text, unit):
    suffix = re.search(r"[a-z]+$", text.strip().lower())
    preferred = suffix.group() if suffix and suffix.group() in TO_MM else unit
    example = field.default if field.kind == "slider" else 2
    if not example and field.kind == "slider":
        example = (field.lo + field.hi) / 2
    as_mm = example / PT_PER_MM if unit == "pt" else example
    return f"{as_mm / TO_MM[preferred]:.4g}{preferred}"


def parse_entry(field, raw):
    if not isinstance(raw, str) or not raw.strip():
        return raw.strip() if isinstance(raw, str) and field.kind in ("int", "float", "slider") else raw
    if field.key == "content.margins_explicit":
        try:
            values = [parse_mm(part) for part in raw.split(";" if ";" in raw else ",")]
            if len(values) not in (1, 4) or any(v < 0 or not math.isfinite(v) for v in values):
                raise ValueError
        except ValueError:
            raise ValueError("Use 1 or 4 lengths, e.g. 8mm,6mm,8mm,6mm") from None
        return ",".join(map(str, values))
    if field.kind not in ("int", "float", "slider"):
        return raw
    unit = "mm" if field.key.endswith("_mm") else "pt" if field.key.endswith("_pt") else ""
    integer = field.kind == "int" or field.integral
    try:
        if unit:
            text = raw.strip()
            if unit == "pt" and text[-1].isdigit():
                text += "pt"
            value = parse_mm(text) * (PT_PER_MM if unit == "pt" else 1)
            value = round(value, 9)
        else:
            value = float(raw.replace(",", "."))
        if not math.isfinite(value) or (integer and not value.is_integer()):
            raise ValueError
    except ValueError:
        if unit:
            example = _length_example(field, raw, unit)
            raise ValueError(f"Use mm, cm, in, pt, px or pc. Try {example}") from None
        raise ValueError("Use a whole number, e.g. 2" if integer else "Use a number, e.g. 1.2") from None
    if field.kind == "slider" and not field.lo <= value <= field.hi:
        example = _length_example(field, raw, unit) if unit else f"{field.default:g}"
        suffix = f" {unit}" if unit else ""
        raise ValueError(f"Use {field.lo:g}–{field.hi:g}{suffix}, e.g. {example}")
    if field.key in {"sheet.pages_per_sheet", "sheet.pages_per_sheet_preview", "sheet.cols",
                     "sheet.rows", "sheet.label_count"} and value < 1:
        raise ValueError("Use a positive count, e.g. 2")
    return int(value) if integer else value
