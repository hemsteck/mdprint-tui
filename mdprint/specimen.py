"""Canonical specimen fixture, per-group slices and cache-key composition."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

SPECIMEN_PATH = Path(__file__).resolve().parent / "styles" / "specimen.md"
MARKER = "<!-- specimen:"
GROUPS = (
    ("typography", "Typography"),
    ("paragraphs", "Paragraphs"),
    ("lists", "Lists"),
    ("tables", "Tables"),
    ("code", "Code"),
    ("quotes", "Quotes & figures"),
    ("colour", "Colour"),
    ("page", "Page"),
)
GROUP_BY_KEY = dict(GROUPS)
GROUP_KEYS = tuple(key for key, _label in GROUPS)

#: settings that affect every card
GLOBAL_KEYS = (
    "content.body_font", "content.body_size_pt", "content.leading", "content.weight",
    "content.ink_color", "content.accent_color", "content.muted_color", "content.rule_color",
    "content.margins_mm", "content.margin_mm", "content.columns", "css.style_id",
)
GROUP_SETTING_KEYS = {
    "typography": ("content.heading_font", "content.heading_weight", "content.heading_color",
                   "content.heading_scale", "content.heading_leading", "content.letter_spacing",
                   "content.small_caps", "content.heading_transform", "content.doc_lang"),
    "paragraphs": ("content.para_gap_mm", "content.first_line_indent_mm", "content.justify",
                   "content.hyphenate", "content.measure", "content.text_wrap",
                   "content.text_direction", "content.smart_quotes"),
    "lists": ("content.list_marker", "content.list_scale", "content.list_indent_mm",
              "content.list_item_gap_mm", "content.list_step_mm", "content.list_numbers",
              "content.dl_style", "content.task_style", "content.task_visibility"),
    "tables": ("content.cell_pad", "content.cell_pad_mm", "content.table_rules",
               "content.table_layout", "content.table_banding", "content.head_bg",
               "content.table_spacing", "content.table_width_from_dashes", "content.table_span",
               "content.table_caption", "content.table_repeat_headers"),
    "code": ("content.mono_font", "content.code_bg", "content.code_ink", "content.code_border",
             "content.code_pad", "content.code_pad_mm", "content.code_line_numbers",
             "content.highlight", "content.highlight_theme", "content.code_scale",
             "content.code_caption"),
    "quotes": ("content.quote_bg", "content.quote_pad", "content.quote_pad_mm",
               "content.quote_border", "content.callout_style", "content.boxes",
               "content.image_scale", "content.figure_align", "content.caption_numbers"),
    "colour": ("content.body_font", "content.ink_color", "content.accent_color",
               "content.muted_color", "content.rule_color", "content.head_bg",
               "content.quote_bg", "content.code_bg", "content.link_color", "content.hr_color",
               "css.variables"),
    "page": ("content.margins_mm", "content.margin_mm", "content.columns",
             "content.column_gap_mm", "content.column_rule", "content.binding_mm",
             "content.page_labels", "content.crop_marks", "content.bleed_mm", "mode",
             "sheet.paper", "sheet.orientation", "sheet.pages_per_sheet"),
}


@dataclass(frozen=True)
class SpecimenItem:
    group: str
    label: str
    cache_key: str
    markdown: str
    badge: str = ""


def fixture_text() -> str:
    return SPECIMEN_PATH.read_text(encoding="utf-8")


def fixture_slices(text: str | None = None) -> dict[str, str]:
    """Split the fixture into the eight gallery groups (missing groups stay empty)."""
    source = fixture_text() if text is None else text
    result = {key: [] for key in GROUP_KEYS}
    current = None
    for line in source.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith(MARKER) and stripped.endswith("-->"):
            key = stripped[len(MARKER):-3].strip()
            current = key if key in result else None
            continue
        if current is not None:
            result[current].append(line)
    return {key: "".join(lines).strip() + ("\n" if any(lines) else "") for key, lines in result.items()}


def fixture_group_text(group: str) -> str:
    if group not in GROUP_BY_KEY:
        raise ValueError(f"Unknown specimen group: {group}")
    text = fixture_slices().get(group, "")
    if text.strip():
        return text
    # Groups without an explicit marker borrow shared fixture context.
    if group == "colour":
        return "# Colour specimen\n\n" + fixture_slices()["typography"] + "\n" + fixture_slices()["quotes"]
    return "# Specimen\n\n" + fixture_slices()["typography"]


def setting_value(job, key: str):
    current = job
    for part in key.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        else:
            current = getattr(current, part, None)
        if current is None:
            return None
    return current


def group_settings(job, group: str) -> dict:
    keys = list(GLOBAL_KEYS) + list(GROUP_SETTING_KEYS.get(group, ()))
    return {key: setting_value(job, key) for key in dict.fromkeys(keys)}


def group_cache_key(job, style, group: str) -> str:
    """Cache key for one card: style text + only the settings that group reads."""
    style_id = getattr(style, "id", "") or getattr(job, "style_id", "")
    style_text = getattr(style, "text", "") or ""
    payload = {
        "group": group,
        "style": style_id,
        "style_hash": hashlib.sha256(style_text.encode("utf-8")).hexdigest()[:16],
        "renderer": getattr(job, "renderer", ""),
        "settings": group_settings(job, group),
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def override_badge(job, group: str) -> str:
    """A short badge when the card's group has explicit job overrides."""
    variables = (getattr(getattr(job, "css", None), "variables", {}) or {})
    if not variables:
        return ""
    from . import fields

    group_names = {
        "typography": {"type", "headings"}, "paragraphs": {"type", "rhythm"},
        "lists": {"lists"}, "tables": {"tables"}, "code": {"code"},
        "quotes": {"page", "ink"}, "colour": {"ink"}, "page": {"page"},
    }.get(group, set())
    for name in variables:
        field = fields.field_for_var(name)
        if field is not None and getattr(field, "style_group", "") in group_names:
            return "override"
    return ""


def specimen_items(job, style) -> list[SpecimenItem]:
    items = []
    for key, label in GROUPS:
        items.append(SpecimenItem(
            group=key, label=label, cache_key=group_cache_key(job, style, key),
            markdown=fixture_group_text(key), badge=override_badge(job, key)))
    return items


def dumps_items(items) -> list[dict]:
    return [{"group": item.group, "label": item.label, "cache_key": item.cache_key,
             "badge": item.badge, "markdown": item.markdown} for item in items]


__all__ = ["GLOBAL_KEYS", "GROUP_BY_KEY", "GROUP_KEYS", "GROUP_SETTING_KEYS", "GROUPS",
           "SpecimenItem", "SPECIMEN_PATH", "dumps_items", "fixture_group_text",
           "fixture_slices", "fixture_text", "group_cache_key", "group_settings",
           "override_badge", "specimen_items"]
