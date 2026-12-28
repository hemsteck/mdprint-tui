"""Built-in and user-saved AI prompt presets for style and module generation."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from . import presets

PROMPT_PRESETS = (
    {"id": "warm-academic", "name": "Warm academic handout",
     "description": "Warm academic handout: elegant serif body, generous leading, restrained "
                    "navy or burgundy accents, compact tables, narrow margins and quiet rules."},
    {"id": "modern-report", "name": "Modern report",
     "description": "Modern technical report: clean sans-serif body, clear heading hierarchy, "
                    "cool neutral accents, aligned numeric tables, tight but readable leading."},
    {"id": "compact-reference", "name": "Compact reference",
     "description": "Compact reference sheet: small but legible body type, dense grids, "
                    "repeating table headers, compact lists, minimal block spacing, strong "
                    "heading separation."},
    {"id": "elegant-book", "name": "Elegant book page",
     "description": "Elegant book page: old-style serif, generous margins and leading, "
                    "understated headings, hyphenated justified text, simple quote and figure "
                    "styling."},
    {"id": "technical-manual", "name": "Technical manual",
     "description": "Technical manual: readable body, monospace code with clear padding and "
                    "line separation, practical tables, numbered headings and callout-friendly "
                    "quotes."},
    {"id": "screen-friendly", "name": "Screen-friendly reader",
     "description": "Screen-friendly reader proof: slightly larger type, comfortable leading, "
                    "high-contrast headings, loose line spacing and minimal hyphenation."},
    {"id": "care-handout", "name": "Care / social report handout",
     "description": "Calm, readable care documentation handout: clear sans-serif body, generous "
                    "leading, friendly accent colour, strong section headings, accessible tables "
                    "and gentle callout boxes; avoid cramped type or decorative clutter."},
    {"id": "data-appendix", "name": "Data appendix / table-heavy",
     "description": "Data appendix: compact tables with aligned numeric columns, repeated table "
                    "headers, crisp rules, small but legible body type, restrained accents and "
                    "tabular figures; optimise density without losing clarity."},
    {"id": "newsletter-zine", "name": "Newsletter / zine",
     "description": "Friendly newsletter or zine: expressive heading type, a bright but "
                    "print-safe accent palette, comfortable body text, pull-quote styling, "
                    "lively figure captions and clear section rhythm."},
    {"id": "minimal-memo", "name": "Minimal memo",
     "description": "Minimal one-page memo: clean neutral typography, restrained black/grey "
                    "palette, tight heading hierarchy, simple tables, generous margins and no "
                    "ornament; prioritise fast scanning and print clarity."},
)



def prompt_presets() -> list[dict]:
    """Built-in plus saved custom style-brief presets for dialogs and CLI."""
    builtins = [dict(item) for item in PROMPT_PRESETS]
    known = {item["id"] for item in builtins}
    custom = [item for item in load_custom_presets() if item["id"] not in known]
    return builtins + custom


def prompt_preset(key: str) -> dict | None:
    """Find a prompt preset by id or case-insensitive name."""
    wanted = str(key or "").strip().lower()
    for item in prompt_presets():
        if wanted in {item["id"].lower(), item["name"].lower()}:
            return dict(item)
    return None


PROMPTS_ENV = "MDPRINT_AI_PROMPTS"


def custom_presets_path() -> Path:
    """Where user-saved AI prompt presets live (never secrets)."""
    env = os.environ.get(PROMPTS_ENV)
    if env:
        return Path(env).expanduser()
    return presets.store_path().parent / "ai-prompt-presets.json"


def load_custom_presets(path: str | Path | None = None) -> list[dict]:
    target = Path(path).expanduser() if path else custom_presets_path()
    if not target.is_file():
        return []
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    items = raw.get("presets") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        return []
    rows = []
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        key = str(item.get("id") or "").strip()
        name = str(item.get("name") or "").strip()
        description = str(item.get("description") or "").strip()
        if not key or not name or not description or key in seen:
            continue
        seen.add(key)
        rows.append({"id": key, "name": name, "description": description, "custom": True})
    return rows


def _prompt_id(name: str, existing: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", str(name or "").strip().lower()).strip("-") or "custom"
    candidate = base[:48]
    suffix = 2
    while candidate in existing:
        candidate = f"{base[:44]}-{suffix}"
        suffix += 1
    return candidate


def save_custom_preset(name: str, description: str, path: str | Path | None = None) -> dict:
    """Save or replace a user prompt preset; returns the stored preset with ``custom``."""
    name = " ".join(str(name or "").split()).strip()
    description = " ".join(str(description or "").split()).strip()
    if not name:
        raise ValueError("Prompt preset name cannot be empty.")
    if len(name) > 60:
        raise ValueError("Prompt preset name must be at most 60 characters.")
    if len(description) < 8:
        raise ValueError("Describe the prompt preset in a few words (at least 8 characters).")
    target = Path(path).expanduser() if path else custom_presets_path()
    existing = load_custom_presets(target)
    same = next((item for item in existing if item["name"].casefold() == name.casefold()), None)
    if same is not None:
        key = same["id"]
        rows = [dict(item, name=name, description=description) if item["id"] == key else item
                for item in existing]
    else:
        key = _prompt_id(name, {item["id"] for item in existing})
        rows = [*existing, {"id": key, "name": name, "description": description}]
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": 1, "presets": [
        {"id": item["id"], "name": item["name"], "description": item["description"]}
        for item in rows]}
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    return {"id": key, "name": name, "description": description, "custom": True}


def delete_custom_preset(key: str, path: str | Path | None = None) -> bool:
    target = Path(path).expanduser() if path else custom_presets_path()
    existing = load_custom_presets(target)
    wanted = str(key or "").strip().lower()
    rows = [item for item in existing
            if wanted not in {item["id"].lower(), item["name"].lower()}]
    if len(rows) == len(existing):
        return False
    target.write_text(json.dumps({"version": 1, "presets": [
        {"id": item["id"], "name": item["name"], "description": item["description"]}
        for item in rows]}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True


