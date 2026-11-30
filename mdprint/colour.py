"""Colour arithmetic in one place: print styles, the GUI and the highlighter all need it.

`mdprint/units.py` exists so a length means the same thing everywhere; colours had three
answers to "is this dark?" (a GUI contrast helper, a Pygments theme picker and a hand-checked
literal).  This is that one place.
"""
from __future__ import annotations

import re

#: #rgb, #rrggbb (and the 8-digit form), with or without the hash
_HEX = re.compile(r"^#?([0-9a-fA-F]{3,8})$")

#: a few names that turn up in styles and settings (a full CSS colour table is not needed:
#: anything else with a `var()`/`rgb()`/name form is treated as "unknown, assume light")
_NAMED = {
    "white": "#ffffff", "black": "#000000", "transparent": "#ffffff",
    "silver": "#c0c0c0", "gray": "#808080", "grey": "#808080",
    "whitesmoke": "#f5f5f5", "ivory": "#fffff0", "beige": "#f5f5dc",
    "navy": "#000080", "maroon": "#800000", "darkblue": "#00008b",
}


def to_rgb(colour: str | None) -> tuple[int, int, int] | None:
    """`#rgb` / `#rrggbb` / a known name → (r, g, b), else None."""
    text = str(colour or "").strip().lower()
    if text in _NAMED:
        text = _NAMED[text]
    match = _HEX.match(text)
    if not match:
        return None
    digits = match.group(1)
    if len(digits) in (3, 4):                    # #abc → #aabbcc
        digits = "".join(c * 2 for c in digits[:3])
    elif len(digits) in (6, 8):
        digits = digits[:6]
    else:
        return None
    return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))     # type: ignore[return-value]


def luminance(colour: str | None) -> float:
    """Relative luminance (WCAG 2.1), 0 = black, 1 = white.  Unknown → 1.0 (paper)."""
    rgb = to_rgb(colour)
    if rgb is None:
        return 1.0
    channels = []
    for value in rgb:
        channel = value / 255
        channels.append(channel / 12.92 if channel <= 0.03928
                        else ((channel + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def is_dark(colour: str | None, threshold: float = 0.45) -> bool:
    """Is this a dark background?  A code block on a dark tint needs dark-theme tokens."""
    return luminance(colour) < threshold


def contrast_ratio(fg: str, bg: str) -> float:
    """WCAG contrast between two colours (1.0 = identical, 21.0 = black on white)."""
    bright, dark = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (bright + 0.05) / (dark + 0.05)
