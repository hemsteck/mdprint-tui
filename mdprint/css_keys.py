"""Compatibility facade for CSS-variable token metadata.

The data now lives in :mod:`mdprint.tokens` beside the canonical registry; this module
keeps the old import names working for callers and tests.
"""
from __future__ import annotations

from .tokens import CSS_FIELD_VARS, CSS_VARIABLE_FIELDS

__all__ = ["CSS_FIELD_VARS", "CSS_VARIABLE_FIELDS"]
