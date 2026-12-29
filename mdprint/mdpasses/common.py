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
_NUMERIC = re.compile('^[-+\\u2212]?\\s?\\d[\\d\\s.,]*(?:\\s?(?:%|mm|cm|pt|\\u20ac|\\$|kg|g|h|min|s|ms|dB|kHz))?$')
_SLUG = re.compile('[^a-z0-9]+')
_LINK_TAG = re.compile('<a\\b[^>]*\\bhref="([^"]+)"[^>]*>(.*?)</a>', re.S | re.I)
_CAPTION_LINE = re.compile('^\\s*(Table|Figure)\\s*:\\s*(\\S.*)$')
NAMED_BLOCKS = ('lead', 'aside', 'note', 'warning', 'tip', 'smallprint', 'media')
_REFERENCE = re.compile('@(fig|figure|tbl|table|sec|section):([A-Za-z0-9_-]+)')
_SIDENOTE_OPEN = '^^['
_CAPTION_LABEL = re.compile('\\s*\\{#(?P<label>[A-Za-z0-9_:-]+)\\}\\s*$')
TAGS = {'figure': 'figcaption', 'table': 'caption'}
_FIGURE_LINE = re.compile('^\\s*Figure\\s*:\\s*(\\S.*)$')
QUOTE_PAIRS = {'de': {'double': ('„', '“'), 'single': ('‚', '‘')}, 'en': {'double': ('“', '”'), 'single': ('‘', '’')}}
_APOSTROPHE = '’'
_STRUCTURAL_LINE = re.compile('^[\\s|:+\\-]*$')
_PROTECTED = re.compile('(`+)[^`]*?\\1|\\]\\([^()\\n]*(?:\\([^()\\n]*\\)[^()\\n]*)*\\)|<[A-Za-z][A-Za-z0-9+.\\-]*:[^<>\\s]+>|<[^\\s<>@]+@[^\\s<>@]+>')
__all__ = ['Geometry', 'Job', 'NAMED_BLOCKS', 'QUOTE_PAIRS', 'RenderStats', 'TAGS', '_APOSTROPHE', '_BREAK', '_CAPTION_LABEL', '_CAPTION_LINE', '_FIGURE_LINE', '_LINK_TAG', '_NUMERIC', '_PROTECTED', '_REFERENCE', '_SIDENOTE_OPEN', '_SLUG', '_STRUCTURAL_LINE', '_html', 'annotations', 'dialects', 're', 'unicodedata']
