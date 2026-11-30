"""Length parsing: one unit table, one parser, shared by spec, geometry and CSS.

Three near-identical parsers had grown apart — ``paper.parse_mm``, ``geometry._length_var``
and ``cssbuild.parse_len`` — and they disagreed in ways that matter:

* a bare number means **millimetres** in a style variable (``--mdp-column-gap: 1`` is 1 mm)
  but **points** in CSS (``font-size: 3`` is 3 pt);
* ``paper``/``geometry`` raise or fall back on garbage; ``cssbuild`` returns ``None``;
* only ``cssbuild`` understands relative CSS units (``em``/``rem``/``ch``/``%``).

Keeping those differences explicit *here* is the point: the semantics are preserved, they
are just stated once instead of three times.
"""
from __future__ import annotations

import re

__all__ = ["PT_PER_MM", "MM_PER_IN", "TO_MM", "TO_PT", "parse_mm", "length_var_mm",
           "css_len", "css_relative"]

PT_PER_MM = 72.0 / 25.4
MM_PER_IN = 25.4

#: unit -> factor to millimetres (a bare number is a millimetre)
TO_MM = {"mm": 1.0, "cm": 10.0, "in": MM_PER_IN, "pt": 25.4 / 72.0,
         "pc": 25.4 / 6.0, "px": 25.4 / 96.0, "": 1.0}
#: unit -> factor to points (a bare number is a point)
TO_PT = {"mm": 72 / 25.4, "cm": 72 / 2.54, "in": 72.0, "pt": 1.0, "": 1.0}

#: absolute lengths, accepting a comma as the decimal mark ("1,5cm")
_ABS = re.compile(r"^\s*(-?\d+(?:[.,]\d+)?)\s*(mm|cm|in|pt|px|pc)?\s*$", re.I)
#: the subset geometry reads out of a style variable
_VAR = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*(mm|cm|in|pt)?\s*$")
#: CSS absolute lengths (em/rem/ch are rejected: they are not absolute)
_CSS_ABS = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*(mm|cm|in|pt|em|rem|ch)?\s*$")
#: CSS relative values
_CSS_REL = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*(em|rem|ch|%)?\s*$")


def parse_mm(text, default: float | None = None) -> float:
    """Parse '5', '5mm', '0.2in', '4pt' → millimetres (raises on an unreadable value)."""
    if text is None or text == "":
        if default is None:
            raise ValueError("missing length")
        return float(default)
    if isinstance(text, (int, float)):
        return float(text)
    match = _ABS.match(str(text))
    if not match:
        raise ValueError(f"Cannot read length {text!r} (try 5mm, 0.2in, 4pt)")
    return float(match.group(1).replace(",", ".")) * TO_MM[(match.group(2) or "").lower()]


def length_var_mm(value: str | None, default: float) -> float:
    """Read a simple length out of a style variable ('1mm', '0.5pt', '2' → mm).

    Unlike :func:`parse_mm` a value that cannot be read is not an error — a style's
    typo must not take the build down — so the caller's default is returned instead.
    """
    if not value:
        return default
    match = _VAR.match(str(value))
    if not match:
        return default
    number, unit = float(match.group(1)), (match.group(2) or "mm").lower()
    return number * TO_MM[unit]


def css_len(value: str | None) -> tuple[float, str] | None:
    """Return (number, unit) for a simple absolute CSS length, else None.

    ``em``/``rem``/``ch`` are relative, so they return None (the caller scales those
    differently); a bare number keeps the CSS reading of points.
    """
    if not value:
        return None
    match = _CSS_ABS.match(str(value))
    if not match or match.group(2) in ("em", "rem", "ch"):
        return None
    return float(match.group(1)), (match.group(2) or "pt")


def css_relative(value: str | None) -> tuple[float, str] | None:
    """Return (number, unit) for a relative value ('0.88em', '1.2', '84%')."""
    if not value:
        return None
    match = _CSS_REL.match(str(value))
    if not match:
        return None
    return float(match.group(1)), (match.group(2) or "")
