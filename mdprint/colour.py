"""Colour parsing and arithmetic in one place: print styles, GUI editors and validators.

`mdprint/units.py` exists so a length means the same thing everywhere; colours had
several partial parsers (hex-only helpers, QColor in Qt, a small name table).
``parse_colour`` / ``normalise_colour`` are the single shared route for hex, rgb(),
hsl() and named colours.
"""
from __future__ import annotations

import re

#: #rgb, #rrggbb (and the 8-digit form), with or without the hash
_HEX = re.compile(r"^#?([0-9a-fA-F]{3,8})$")
_RGB = re.compile(r"^rgba?\((.+)\)$", re.I)
_HSL = re.compile(r"^hsla?\((.+)\)$", re.I)
_NUMBER = re.compile(r"^[-+]?\d*\.?\d+%?$")

#: Common CSS colour names (enough for settings, styles and tests; unknown names are
#: rejected rather than guessed).
_NAMED = {
    "white": "#ffffff", "black": "#000000", "transparent": "#ffffff",
    "silver": "#c0c0c0", "gray": "#808080", "grey": "#808080",
    "whitesmoke": "#f5f5f5", "ivory": "#fffff0", "beige": "#f5f5dc",
    "navy": "#000080", "maroon": "#800000", "darkblue": "#00008b",
    "red": "#ff0000", "green": "#008000", "blue": "#0000ff", "teal": "#008080",
    "orange": "#ffa500", "purple": "#800080", "yellow": "#ffff00", "cyan": "#00ffff",
    "aqua": "#00ffff", "magenta": "#ff00ff", "fuchsia": "#ff00ff", "lime": "#00ff00",
    "olive": "#808000", "pink": "#ffc0cb", "brown": "#a52a2a", "gold": "#ffd700",
    "indigo": "#4b0082", "violet": "#ee82ee", "tomato": "#ff6347", "salmon": "#fa8072",
    "coral": "#ff7f50", "crimson": "#dc143c", "khaki": "#f0e68c", "tan": "#d2b48c",
    "darkgray": "#a9a9a9", "darkgrey": "#a9a9a9", "lightgray": "#d3d3d3",
    "lightgrey": "#d3d3d3", "dimgray": "#696969", "dimgrey": "#696969",
    "darkred": "#8b0000", "darkgreen": "#006400",
    "royalblue": "#4169e1", "steelblue": "#4682b4", "lightblue": "#add8e6",
    "darkorange": "#ff8c00", "darkviolet": "#9400d3", "seagreen": "#2e8b57",
    "forestgreen": "#228b22", "slategray": "#708090", "slategrey": "#708090",
}


def _clamp(value: float, low: float = 0.0, high: float = 255.0) -> int:
    return int(round(max(low, min(high, value))))


def _hsl_to_rgb(hue: float, saturation: float, lightness: float) -> tuple[int, int, int]:
    h = (hue % 360) / 360.0
    s = max(0.0, min(1.0, saturation))
    light = max(0.0, min(1.0, lightness))
    if s == 0:
        value = _clamp(light * 255)
        return value, value, value

    def hue_to_rgb(p: float, q: float, t: float) -> float:
        t = t % 1.0
        if t < 1 / 6:
            return p + (q - p) * 6 * t
        if t < 1 / 2:
            return q
        if t < 2 / 3:
            return p + (q - p) * (2 / 3 - t) * 6
        return p

    q = light * (1 + s) if light < 0.5 else light + s - light * s
    p = 2 * light - q
    return (_clamp(hue_to_rgb(p, q, h + 1 / 3) * 255),
            _clamp(hue_to_rgb(p, q, h) * 255),
            _clamp(hue_to_rgb(p, q, h - 1 / 3) * 255))


def _channel(text: str) -> int:
    raw = text.strip()
    if raw.endswith("%"):
        return _clamp(float(raw[:-1]) * 2.55)
    return _clamp(float(raw))


def _parse_rgb_arguments(body: str) -> tuple[int, int, int] | None:
    pieces = [part for part in re.split(r"[,\s/]+", body.strip()) if part]
    if len(pieces) not in (3, 4) or not all(_NUMBER.match(part) for part in pieces):
        return None
    try:
        return tuple(_channel(part) for part in pieces[:3])      # type: ignore[return-value]
    except ValueError:
        return None


def _parse_hsl_arguments(body: str) -> tuple[int, int, int] | None:
    pieces = [part for part in re.split(r"[,\s/]+", body.strip()) if part]
    if len(pieces) not in (3, 4):
        return None
    try:
        hue_text = pieces[0].lower()
        if hue_text.endswith("turn"):
            hue = float(hue_text[:-4]) * 360
        elif hue_text.endswith("deg"):
            hue = float(hue_text[:-3])
        else:
            hue = float(hue_text)
        sat = float(pieces[1].rstrip("%")) / 100.0
        light = float(pieces[2].rstrip("%")) / 100.0
    except ValueError:
        return None
    return _hsl_to_rgb(hue, sat, light)


def parse_colour(colour: str | None) -> tuple[int, int, int] | None:
    """Parse ``#rgb``, ``#rrggbb`` (with/without #), ``rgb()``, ``hsl()`` or a named colour."""
    text = str(colour or "").strip()
    if not text:
        return None
    low = text.lower()
    if low in _NAMED:
        text = _NAMED[low]
    elif (match := _RGB.match(low)):
        return _parse_rgb_arguments(match.group(1))
    elif (match := _HSL.match(low)):
        return _parse_hsl_arguments(match.group(1))
    match = _HEX.match(text)
    if not match:
        return None
    digits = match.group(1)
    if len(digits) in (3, 4):
        digits = "".join(c * 2 for c in digits[:3])
    elif len(digits) in (6, 8):
        digits = digits[:6]
    else:
        return None
    return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))     # type: ignore[return-value]


def to_rgb(colour: str | None) -> tuple[int, int, int] | None:
    """``#rgb`` / ``#rrggbb`` / rgb() / hsl() / a known colour name → (r, g, b), else None."""
    return parse_colour(colour)


def format_colour(rgb: tuple[int, int, int]) -> str:
    """Format an RGB tuple as lowercase ``#rrggbb``."""
    return "#{:02x}{:02x}{:02x}".format(*(_clamp(channel) for channel in rgb[:3]))


def normalise_colour(text: str | None) -> str:
    """Return lowercase ``#rrggbb`` for a valid colour, or ``""`` when unreadable."""
    rgb = parse_colour(text)
    return format_colour(rgb) if rgb is not None else ""


def is_valid_colour(text: str | None) -> bool:
    return parse_colour(text) is not None


def validate_colour(text: str | None, *, label: str = "Colour") -> str | None:
    """Human-readable inline validation message, or None when valid/empty."""
    raw = str(text or "").strip()
    if not raw:
        return None
    if parse_colour(raw) is None:
        return (f"{label}: enter a colour such as #1f3a5f, rgb(31, 58, 95), "
                "hsl(210, 51%, 25%) or a colour name")
    return None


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
