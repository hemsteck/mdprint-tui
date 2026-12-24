"""Semantic style groups shared by tokens, CSS assembly, docs and Qt views."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StyleGroup:
    key: str
    label: str
    help: str


GROUPS: tuple[StyleGroup, ...] = (
    StyleGroup("page", "Page & columns", "Page size, margins, columns and page furniture."),
    StyleGroup("ink", "Ink & paper", "Text, accent, rules and surface colours."),
    StyleGroup("type", "Type", "Font families, sizing, spacing and text flow."),
    StyleGroup("rhythm", "Rhythm", "Vertical spacing, keeps and page-break rhythm."),
    StyleGroup("headings", "Headings", "Heading hierarchy, title and display type."),
    StyleGroup("lists", "Lists & quotes", "Lists, quotes, figures and horizontal rules."),
    StyleGroup("tables", "Tables", "Table sizing, rules, head and cell styling."),
    StyleGroup("code", "Code", "Code blocks, inline code and highlights."),
)
GROUP_ORDER: tuple[str, ...] = tuple(group.key for group in GROUPS)
GROUPS_BY_KEY: dict[str, StyleGroup] = {group.key: group for group in GROUPS}
GROUP_LABELS: dict[str, str] = {group.key: group.label for group in GROUPS}
CUSTOM_GROUP = StyleGroup("custom", "Custom overrides", "User-defined custom properties outside the registry.")


def group_label(key: str) -> str:
    """Human label for a semantic group key (or a custom bucket)."""
    if key == CUSTOM_GROUP.key:
        return CUSTOM_GROUP.label
    group = GROUPS_BY_KEY.get(key)
    return group.label if group is not None else ""


def group_help(key: str) -> str:
    group = GROUPS_BY_KEY.get(key)
    return group.help if group is not None else ""
