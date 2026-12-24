"""Shared imports and constants for the imposition package."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import pymupdf as fitz

from .. import marks, overlay, pdfops
from ..geometry import Geometry
from ..paper import PT_PER_MM

PAGE = int | None
FaceGrid = list[list[PAGE]]
STYLE_CUT_MODES = ("zine", "pocketfold", "labels")
FACE_NAMES = ("Front", "Back")

__all__ = ['FACE_NAMES', 'FaceGrid', 'Geometry', 'PAGE', 'PT_PER_MM', 'Path', 'STYLE_CUT_MODES', 'annotations', 'cached_property', 'dataclass', 'field', 'fitz', 'marks', 'math', 'overlay', 'pdfops', 're']  # re-exported shared names
