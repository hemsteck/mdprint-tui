"""Formatting helpers for preset labels."""
from __future__ import annotations


def columns_text(columns: int) -> str:
    if not columns:
        return "style default"
    return "1 column" if columns == 1 else f"{columns} columns"


def kind_text(kind: str) -> str:
    return {"output": "print set-up", "format": "look", "both": "combined"}.get(kind, kind)
