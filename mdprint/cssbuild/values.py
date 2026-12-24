"""CSS value helpers: formatting, unit scaling and safe custom-property values."""
from __future__ import annotations

import re

from ..units import css_len, css_relative

FONT_EXT = (".ttf", ".otf", ".woff2", ".woff")

# Style variables holding a single length that follow the typographic scale.
SCALED_LENGTH_VARS = (
    "--mdp-para-gap", "--mdp-block-gap", "--mdp-heading-gap-above",
    "--mdp-heading-gap-below", "--mdp-list-indent", "--mdp-list-step",
    "--mdp-list-gap", "--mdp-hr-gap",
)
# Style variables holding a whitespace list of lengths only.
SCALED_PAD_VARS = (
    "--mdp-cell-pad", "--mdp-code-pad", "--mdp-code-margin",
    "--mdp-inline-code-pad", "--mdp-h1-pad", "--mdp-h2-pad", "--mdp-h3-pad",
    "--mdp-quote-pad",
)

#: Length parsing lives in ``mdprint.units`` — one unit table for the whole program, so a
#: style variable and a CSS override cannot disagree about what "3" means.  The old names
#: stay as aliases because ``cssbuild.parse_len``/``parse_relative`` are used throughout
#: this module and may be imported by callers.
parse_len = css_len
parse_relative = css_relative


def _fmt(n: float) -> str:
    return f"{n:.4f}".rstrip("0").rstrip(".") or "0"


#: a bare hex colour as a human types it: "333", "1f3a5f", "3338"
BARE_HEX = re.compile(r"[0-9a-fA-F]{3,8}")


_NUMBER = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


def box_value(text: str = "", uniform_mm: float | None = None) -> str:
    """A CSS box value (padding/margin) from "all the same" or "T,R,B,L".

    ``"1"`` → ``1mm`` (all sides) · ``"1,2,3,4"`` or ``"1 2 3 4"`` →
    ``1mm 2mm 3mm 4mm`` (top, right, bottom, left) · ``"1 2"`` → ``1mm 2mm``
    (vertical, horizontal — CSS's own two-value form).  Anything else is passed
    through verbatim, so a hand-written ``"0.12mm 0.2mm"``, ``"0.4em"`` or
    ``inherit`` keeps working.  No text and no uniform value → ``""`` (the style decides).
    """
    raw = str(text or "").strip()
    if raw:
        parts = [p for p in re.split(r"[,\s]+", raw) if p]
        if 1 <= len(parts) <= 4 and all(_NUMBER.fullmatch(p) for p in parts):
            return " ".join(f"{p}mm" for p in parts)
        return raw
    if uniform_mm is not None:
        return f"{_fmt(float(uniform_mm))}mm"
    return ""


def _css_value(raw) -> str:
    """A safe CSS value from something a human typed.

    A bare hex colour gets its ``#`` (typing ``1f3a5f`` should work), anything else passes
    through — a named colour, ``color-mix(…)``, ``var(--x)``, ``38em``.  A value that would
    escape the declaration it lands in (a stray ``;`` or ``}``) is dropped entirely:
    ``override_vars`` output is injected into a ``:root`` block, so it must not be able to
    close it.
    """
    text = str(raw or "").strip()
    if not text:
        return ""
    if any(bad in text for bad in (";", "{", "}")):
        return ""
    if BARE_HEX.fullmatch(text):
        return f"#{text}"
    return text


def _scale_single(value: str | None, factor: float) -> str | None:
    parsed = parse_len(value)
    if not parsed or factor == 1.0:
        return value if parsed or value is None else None
    n, unit = parsed
    return f"{_fmt(n * factor)}{unit}"


def _scale_list(value: str | None, factor: float) -> str | None:
    if not value or factor == 1.0:
        return value
    tokens = str(value).split()
    out: list[str] = []
    for tok in tokens:
        parsed = parse_len(tok)
        if not parsed:
            return None            # colours, var(), keywords: leave untouched
        n, unit = parsed
        out.append(f"{_fmt(n * factor)}{unit}")
    return " ".join(out)
