"""Shared imports and constants for the PDF post-processing package."""
from __future__ import annotations

import hashlib
import os
import re
import time
from pathlib import Path

import pymupdf as fitz

from ..paper import PT_PER_MM

#: the fixed stamp used when reproducibility is requested without a SOURCE_DATE_EPOCH
REPRO_DATE = "D:20000101000000Z"
#: trailer file-identifier pairs, as MuPDF writes them
_ID_RE = re.compile(rb"/ID\s*\[\s*<([0-9A-Fa-f]*)>\s*<([0-9A-Fa-f]*)>\s*\]")
GRAY = (0.45, 0.45, 0.45)
LIGHT = (0.78, 0.78, 0.78)
VERY_LIGHT = (0.88, 0.88, 0.88)
_ROMAN_TABLE = ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"),
                (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i"))
HEAD_TOKENS = ("title", "chapter", "page", "pages", "mode", "style", "date")
META_MAP: dict[str, tuple[str, ...]] = {
    "title": ("title", "titel"),
    "author": ("author", "autor", "verfasser"),
    "subject": ("subject", "description", "untertitel", "subtitle", "betreff"),
    "keywords": ("keywords", "tags", "stichworte"),
}

__all__ = ["GRAY", "HEAD_TOKENS", "LIGHT", "META_MAP", "PT_PER_MM", "Path", "REPRO_DATE",
           "VERY_LIGHT", "_ID_RE", "_ROMAN_TABLE", "fitz", "hashlib", "os", "re", "time"]
