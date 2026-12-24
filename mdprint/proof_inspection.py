"""Core (Qt-free) proof-element inspection helpers for Inspector 2.0.

Renderer blocks carry ``data-mdp-role`` beside ``data-mdp-block`` so a proof
selection can prefer a stable role selector over positional paths. The Qt dock in
``qt_gui/inspector_dock.py`` is a thin view over these helpers.
"""
from __future__ import annotations

import re

from . import cssbuild, geometry
from .cssbuild import effective_vars
from .style_registry import group_for_variable, group_label, role_for_variable
from .styles import get_style

ROLE_BY_TAG = {
    "h1": "heading", "h2": "heading", "h3": "heading", "h4": "heading",
    "h5": "heading", "h6": "heading", "p": "paragraph", "ul": "list",
    "ol": "list", "dl": "list", "blockquote": "quote", "aside": "callout",
    "pre": "code", "table": "table", "figure": "figure", "td": "table-cell",
    "th": "table-cell", "img": "image",
}
_TAG_RE = re.compile(r"<(h[1-6]|p|ul|ol|dl|blockquote|aside|pre|table|figure|td|th|img)"
                     r"(?=[\s>/])[^>]*>", re.I)


def role_for_tag(tag: str) -> str:
    return ROLE_BY_TAG.get(str(tag or "").lower(), "")


def role_for_node(node, block_kind: str = "") -> str:
    """Role name for a Markdown/renderer block node."""
    tag = str(getattr(node, "tag", "") or "").lower()
    attrs = getattr(node, "attrs", {}) or {}
    classes = str(attrs.get("class", "") or "")
    existing = attrs.get("data-mdp-role", "")
    if existing:
        return str(existing)
    if block_kind:
        if block_kind == "callout":
            return "quote" if tag == "blockquote" else "callout"
        return {
            "paragraph": "paragraph", "heading": "heading", "list": "list",
            "code": "code", "table": "table", "figure": "figure",
        }.get(block_kind, block_kind)
    if "callout" in classes.split():
        return "callout"
    return role_for_tag(tag)


def annotate_roles(markup: str) -> str:
    """Add ``data-mdp-role`` to renderer blocks without touching existing roles."""
    if not markup:
        return markup

    def replace(match: re.Match) -> str:
        opening = match.group(0)
        if "data-mdp-role=" in opening:
            return opening
        tag = match.group(1)
        role = role_for_tag(tag)
        if not role:
            return opening
        return re.sub(rf"^<{tag}\b", f'<{tag} data-mdp-role="{role}"', opening,
                      count=1, flags=re.I)

    return _TAG_RE.sub(replace, markup)


def element_role(element) -> str:
    """Role of a PDF/PageElement selection (text, image or mapped table cell)."""
    if getattr(element, "table_cell", None) is not None:
        return "table-cell"
    description = str(getattr(element, "description", "") or "")
    if description.startswith("PDF image"):
        return "image"
    if description.startswith("Table cell"):
        return "table-cell"
    if description.startswith("PDF text"):
        return "text"
    return ""


def element_details(element) -> dict:
    box = getattr(element, "box", None)
    data = {
        "description": str(getattr(element, "description", "") or ""),
        "role": element_role(element),
        "block_key": "",
        "selector": "",
        "box": "",
        "has_table_cell": getattr(element, "table_cell", None) is not None,
    }
    if box is not None:
        try:
            data["box"] = (f"x {box.x0:.1f} pt · y {box.y0:.1f} pt · "
                           f"{box.width:.1f} × {box.height:.1f} pt")
        except AttributeError:
            data["box"] = str(box)
    return data


def effective_token_rows(job, style=None, geom=None) -> list[dict]:
    """Effective variables with role/group metadata for the Tokens card."""
    if style is None:
        style = get_style(job.css.style_id or None)
    if geom is None:
        geom = geometry.resolve(job, style)
    rows: list[dict] = []
    try:
        values = effective_vars(job, style, geom)
    except (OSError, KeyError, ValueError):
        values = {}
    # Also keep source information from cssbuild.css_variables when available.
    sources: dict[str, str] = {}
    try:
        for name, _value, source in cssbuild.css_variables(job, style, geom):
            sources[name] = source
    except (OSError, KeyError, ValueError):
        pass
    for name in sorted(values):
        rows.append({
            "variable": name,
            "role": role_for_variable(name) or name,
            "group": group_for_variable(name),
            "group_label": group_label(group_for_variable(name)),
            "value": str(values[name]),
            "source": sources.get(name, "setting"),
        })
    return rows


def element_payload(job, element, *, style=None, geom=None, selector: str = "",
                    block_key: str = "", rules: list[str] | None = None) -> dict:
    """Build the Inspector dock payload for one element selection."""
    payload = element_details(element)
    payload["selector"] = selector
    if block_key:
        payload["block_key"] = block_key
    payload["tokens"] = effective_token_rows(job, style=style, geom=geom)
    payload["rules"] = list(rules or [])
    return payload

__all__ = [
    "ROLE_BY_TAG", "annotate_roles", "effective_token_rows", "element_details",
    "element_payload", "element_role", "role_for_node", "role_for_tag",
]
