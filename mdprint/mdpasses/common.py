"""Shared imports and vocabulary for the markup pass package."""
from __future__ import annotations

import html as _html
import re
import unicodedata

from .. import dialects
from ..geometry import Geometry
from ..renderstats import RenderStats
from ..spec import Job

_BREAK = '<div class="mdp-break"></div>'
_NUMERIC = re.compile(r"^[-+\u2212]?\s?\d[\d\s.,]*(?:\s?(?:%|mm|cm|pt|\u20ac|\$|kg|g|h|min|s|ms|dB|kHz))?$")
_SLUG = re.compile(r"[^a-z0-9]+")
_LINK_TAG = re.compile(r'<a\b[^>]*\bhref="([^"]+)"[^>]*>(.*?)</a>', re.S | re.I)
_CAPTION_LINE = re.compile(r"^\s*(Table|Figure)\s*:\s*(\S.*)$")
NAMED_BLOCKS = ("lead", "aside", "note", "warning", "tip", "smallprint", "media")
_REFERENCE = re.compile(r"@(fig|figure|tbl|table|sec|section):([A-Za-z0-9_-]+)")
_SIDENOTE_OPEN = "^^["
_CAPTION_LABEL = re.compile(r"\s*\{#(?P<label>[A-Za-z0-9_:-]+)\}\s*$")
TAGS = {"figure": "figcaption", "table": "caption"}
_FIGURE_LINE = re.compile(r"^\s*Figure\s*:\s*(\S.*)$")
QUOTE_PAIRS = {
    "de": {"double": ("\u201e", "\u201c"), "single": ("\u201a", "\u2018")},   # „…“  ‚…‘
    "en": {"double": ("\u201c", "\u201d"), "single": ("\u2018", "\u2019")},   # “…”  ‘…’
}
_APOSTROPHE = "\u2019"
_STRUCTURAL_LINE = re.compile(r"^[\s|:+\-]*$")
_PROTECTED = re.compile(
    r"(`+)[^`]*?\1"                          # inline code span (same run length opens and closes)
    r"|\]\([^()\n]*(?:\([^()\n]*\)[^()\n]*)*\)"    # link/image destination and title
    r"|<[A-Za-z][A-Za-z0-9+.\-]*:[^<>\s]+>"  # `<scheme:…>` autolink
    r"|<[^\s<>@]+@[^\s<>@]+>"                # `<name@host>` autolink
)

__all__ = ['Geometry', 'Job', 'NAMED_BLOCKS', 'QUOTE_PAIRS', 'RenderStats', 'TAGS', '_APOSTROPHE', '_BREAK', '_CAPTION_LABEL', '_CAPTION_LINE', '_FIGURE_LINE', '_LINK_TAG', '_NUMERIC', '_PROTECTED', '_REFERENCE', '_SIDENOTE_OPEN', '_SLUG', '_STRUCTURAL_LINE', '_html', 'annotations', 'dialects', 're', 'unicodedata']  # re-exported shared names
