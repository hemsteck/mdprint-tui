"""Semantic role metadata for the variable-owning tokens.

The role layer is deliberately metadata-only: the canonical ``--mdp-*`` names and
the job JSON stay unchanged.  Each variable-owning token has one semantic group
(see :mod:`mdprint.style_registry.groups`) and a human role name; the token's
CSS-variable aliases are recorded here so grouped ``:root`` emission and the Qt
Role view can find the semantic home of any variable without importing fields or
Qt code.
"""
from __future__ import annotations

from dataclasses import dataclass

from .groups import GROUP_ORDER


@dataclass(frozen=True)
class RoleMeta:
    key: str
    group: str
    role: str
    variables: tuple[str, ...] = ()


#: One row per variable-owning token: (setting key, semantic group, human role, variables).
#: Order here is documentation order; views sort by GROUP_ORDER then registry order.
ROLE_ROWS: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    # ---- Page & columns
    ("content.columns", "page", "page text columns", ("--mdp-columns",)),
    ("content.column_gap_mm", "page", "column gap", ("--mdp-column-gap",)),
    ("content.column_rule", "page", "column divider rule",
     ("--mdp-column-rule-width", "--mdp-column-rule-style", "--mdp-column-rule-color")),
    ("content.margin_mm", "page", "page margins",
     ("--mdp-margin-t", "--mdp-margin-r", "--mdp-margin-b", "--mdp-margin-l")),
    ("content.measure", "page", "text measure", ("--mdp-measure",)),
    ("content.footnote_numbers", "page", "footnote numbering", ("--mdp-footnote-numbers",)),
    ("content.footnote_separator", "page", "footnote rule", ("--mdp-footnote-sep",)),
    ("css.var.mdp-column-fill", "page", "column balance", ("--mdp-column-fill",)),
    ("css.var.mdp-column-width", "page", "column width", ("--mdp-column-width",)),
    ("css.var.mdp-margin-ratio", "page", "margin ratio", ("--mdp-margin-ratio",)),
    ("css.var.mdp-page-h", "page", "page height", ("--mdp-page-h",)),
    ("css.var.mdp-page-w", "page", "page width", ("--mdp-page-w",)),
    ("css.var.mdp-paper", "page", "paper colour", ("--mdp-paper",)),
    # ---- Ink & paper
    ("content.accent_color", "ink", "primary accent colour", ("--mdp-accent",)),
    ("content.ink_color", "ink", "body text colour", ("--mdp-ink",)),
    ("content.muted_color", "ink", "secondary text colour", ("--mdp-ink-2",)),
    ("content.rule_color", "ink", "rule and hairline colour", ("--mdp-rule",)),
    ("content.link_color", "ink", "link colour", ("--mdp-link-color",)),
    ("content.hr_color", "ink", "horizontal rule colour", ("--mdp-hr-color",)),
    ("content.marker_color", "ink", "list marker colour", ("--mdp-marker-color",)),
    ("css.var.mdp-accent-2", "ink", "secondary accent colour", ("--mdp-accent-2",)),
    ("css.var.mdp-callout-bg", "ink", "callout fill", ("--mdp-callout-bg", "--mdp-callout-kind-bg")),
    ("css.var.mdp-callout-ink", "ink", "callout text colour",
     ("--mdp-callout-ink", "--mdp-callout-kind-ink")),
    ("css.var.mdp-ink-3", "ink", "tertiary text colour", ("--mdp-ink-3",)),
    ("css.var.mdp-shade", "ink", "light neutral shade", ("--mdp-shade",)),
    ("css.var.mdp-shade-2", "ink", "subtle banding shade", ("--mdp-shade-2",)),
    # ---- Type
    ("content.body_size_pt", "type", "body text size", ("--mdp-body-size",)),
    ("content.leading", "type", "body line height", ("--mdp-leading",)),
    ("content.weight", "type", "body text weight", ("--mdp-body-weight",)),
    ("content.body_font", "type", "body font family", ("--mdp-body-font",)),
    ("content.mono_font", "type", "monospace font family", ("--mdp-mono-font",)),
    ("content.font_features", "type", "font feature settings", ("--mdp-font-features",)),
    ("content.letter_spacing", "type", "letter spacing", ("--mdp-letter-spacing",)),
    ("content.small_caps", "type", "small caps", ("--mdp-small-caps",)),
    ("content.text_direction", "type", "text direction", ("--mdp-text-align",)),
    ("content.justify", "type", "text alignment", ("--mdp-text-align",)),
    ("content.hyphenate", "type", "hyphenation", ("--mdp-hyphens",)),
    ("css.var.mdp-font-stretch", "type", "font stretch", ("--mdp-font-stretch",)),
    ("css.var.mdp-link-decoration", "type", "link decoration", ("--mdp-link-decoration",)),
    ("css.var.mdp-link-thickness", "type", "link underline thickness", ("--mdp-link-thickness",)),
    ("css.var.mdp-dropcap-color", "type", "drop cap colour", ("--mdp-dropcap-color",)),
    ("css.var.mdp-dropcap-font", "type", "drop cap font", ("--mdp-dropcap-font",)),
    ("css.var.mdp-dropcap-leading", "type", "drop cap line height", ("--mdp-dropcap-leading",)),
    ("css.var.mdp-dropcap-size", "type", "drop cap size", ("--mdp-dropcap-size",)),
    ("css.var.mdp-dropcap-weight", "type", "drop cap weight", ("--mdp-dropcap-weight",)),
    # ---- Rhythm
    ("content.para_gap_mm", "rhythm", "paragraph spacing", ("--mdp-para-gap",)),
    ("content.first_line_indent_mm", "rhythm", "first-line indent", ("--mdp-first-indent",)),
    ("content.widows", "rhythm", "widow lines", ("--mdp-widows",)),
    ("content.orphans", "rhythm", "orphan lines", ("--mdp-orphans",)),
    ("content.block_gap_mm", "rhythm", "block spacing", ("--mdp-block-gap",)),
    ("content.keep_headings_with_next", "rhythm", "keep heading with next",
     ("--mdp-keep-heading",)),
    ("content.keep_figures_together", "rhythm", "keep figure with caption",
     ("--mdp-keep-figure",)),
    ("content.keep_quotes_together", "rhythm", "keep quote whole", ("--mdp-keep-quote",)),
    ("content.keep_lists_together", "rhythm", "keep list whole", ("--mdp-keep-list",)),
    ("content.keep_tables_together", "rhythm", "keep table on one page", ("--mdp-table-break",)),
    ("css.var.mdp-hr-gap", "rhythm", "horizontal rule spacing", ("--mdp-hr-gap",)),
    # ---- Headings
    ("content.heading_font", "headings", "heading font family", ("--mdp-heading-font",)),
    ("content.heading_weight", "headings", "heading weight", ("--mdp-heading-weight",)),
    ("content.heading_leading", "headings", "heading line height", ("--mdp-heading-leading",)),
    ("content.heading_transform", "headings", "heading case", ("--mdp-heading-transform",)),
    ("content.heading_color", "headings", "heading text colour", ("--mdp-heading-color",)),
    ("content.heading_gap_mm", "headings", "space above headings",
     ("--mdp-heading-gap-above",)),
    ("content.heading_gap_below_mm", "headings", "space below headings",
     ("--mdp-heading-gap-below",)),
    ("css.var.mdp-h1-bg", "headings", "H1 fill", ("--mdp-h1-bg",)),
    ("css.var.mdp-h1-border-bottom", "headings", "H1 bottom border", ("--mdp-h1-border-bottom",)),
    ("css.var.mdp-h1-border-left", "headings", "H1 left border", ("--mdp-h1-border-left",)),
    ("css.var.mdp-h1-fg", "headings", "H1 text colour", ("--mdp-h1-fg",)),
    ("css.var.mdp-h1-pad", "headings", "H1 padding", ("--mdp-h1-pad",)),
    ("css.var.mdp-h1-scale", "headings", "H1 size scale", ("--mdp-h1-scale",)),
    ("css.var.mdp-h2-bg", "headings", "H2 fill", ("--mdp-h2-bg",)),
    ("css.var.mdp-h2-border-bottom", "headings", "H2 bottom border", ("--mdp-h2-border-bottom",)),
    ("css.var.mdp-h2-border-left", "headings", "H2 left border", ("--mdp-h2-border-left",)),
    ("css.var.mdp-h2-fg", "headings", "H2 text colour", ("--mdp-h2-fg",)),
    ("css.var.mdp-h2-pad", "headings", "H2 padding", ("--mdp-h2-pad",)),
    ("css.var.mdp-h2-scale", "headings", "H2 size scale", ("--mdp-h2-scale",)),
    ("css.var.mdp-h3-border-left", "headings", "H3 left border", ("--mdp-h3-border-left",)),
    ("css.var.mdp-h3-pad", "headings", "H3 padding", ("--mdp-h3-pad",)),
    ("css.var.mdp-h3-scale", "headings", "H3 size scale", ("--mdp-h3-scale",)),
    ("css.var.mdp-h4-scale", "headings", "H4 size scale", ("--mdp-h4-scale",)),
    ("css.var.mdp-h4-weight", "headings", "H4 weight", ("--mdp-h4-weight",)),
    ("css.var.mdp-h5-scale", "headings", "H5 size scale", ("--mdp-h5-scale",)),
    ("css.var.mdp-h6-scale", "headings", "H6 size scale", ("--mdp-h6-scale",)),
    ("css.var.mdp-title-rule", "headings", "title rule", ("--mdp-title-rule",)),
    ("css.var.mdp-title-size", "headings", "title size", ("--mdp-title-size",)),
    # ---- Lists & quotes
    ("content.list_scale", "lists", "list text scale", ("--mdp-list-size",)),
    ("content.list_indent_mm", "lists", "list indent", ("--mdp-list-indent",)),
    ("content.list_step_mm", "lists", "list step", ("--mdp-list-step",)),
    ("content.list_marker", "lists", "list marker character", ("--mdp-marker-char",)),
    ("content.list_item_gap_mm", "lists", "list item gap", ("--mdp-item-gap",)),
    ("content.dl_style", "lists", "definition list layout",
     ("--mdp-dl-display", "--mdp-dl-item-display")),
    ("content.image_scale", "lists", "image width scale", ("--mdp-img-scale",)),
    ("content.quote_pad_mm", "lists", "quote padding", ("--mdp-quote-pad",)),
    ("content.quote_bg", "lists", "quote background", ("--mdp-quote-bg",)),
    ("css.var.mdp-hr-style", "lists", "horizontal rule style", ("--mdp-hr-style",)),
    ("css.var.mdp-hr-width", "lists", "horizontal rule width", ("--mdp-hr-width",)),
    ("css.var.mdp-figure-color", "lists", "figure caption colour", ("--mdp-figure-color",)),
    ("css.var.mdp-figure-size", "lists", "figure caption size", ("--mdp-figure-size",)),
    ("css.var.mdp-figure-style", "lists", "figure caption style", ("--mdp-figure-style",)),
    ("css.var.mdp-img-border", "lists", "image border", ("--mdp-img-border",)),
    ("css.var.mdp-img-radius", "lists", "image corner radius", ("--mdp-img-radius",)),
    ("css.var.mdp-list-gap", "lists", "list item spacing", ("--mdp-list-gap",)),
    ("css.var.mdp-list-rule", "lists", "list divider rule", ("--mdp-list-rule",)),
    ("css.var.mdp-marker-size", "lists", "list marker size", ("--mdp-marker-size",)),
    ("css.var.mdp-ol-marker", "lists", "ordered list marker", ("--mdp-ol-marker",)),
    ("css.var.mdp-quote-border", "lists", "quote border", ("--mdp-quote-border",)),
    ("css.var.mdp-quote-indent", "lists", "quote indent", ("--mdp-quote-indent",)),
    ("css.var.mdp-quote-ink", "lists", "quote text colour", ("--mdp-quote-ink",)),
    ("css.var.mdp-quote-size", "lists", "quote text scale", ("--mdp-quote-size",)),
    # ---- Tables
    ("content.table_banding", "tables", "table row banding", ("--mdp-row-stripe",)),
    ("content.cell_pad_mm", "tables", "table cell padding", ("--mdp-cell-pad",)),
    ("content.head_bg", "tables", "table head fill", ("--mdp-head-bg",)),
    ("content.table_layout", "tables", "table column sizing", ("--mdp-table-layout",)),
    ("content.table_spacing", "tables", "table spacing", ("--mdp-table-spacing",)),
    ("content.table_rules", "tables", "table rules",
     ("--mdp-table-rule-h", "--mdp-table-rule-v")),
    ("content.table_repeat_headers", "tables", "repeat table headers", ("--mdp-table-heading",)),
    ("content.table_row_break", "tables", "table row splitting", ("--mdp-table-row-break",)),
    ("css.var.mdp-cell-rule", "tables", "table cell rules", ("--mdp-cell-rule",)),
    ("css.var.mdp-head-rule", "tables", "table header rule", ("--mdp-head-rule",)),
    ("css.var.mdp-head-rule-top", "tables", "table header top rule", ("--mdp-head-rule-top",)),
    ("css.var.mdp-head-weight", "tables", "table header weight", ("--mdp-head-weight",)),
    ("css.var.mdp-table-rule-outer", "tables", "table outer rule", ("--mdp-table-rule-outer",)),
    ("css.var.mdp-table-size", "tables", "table text scale", ("--mdp-table-size",)),
    # ---- Code
    ("content.code_block_font", "code", "code block font family", ("--mdp-code-block-font",)),
    ("content.tab_size", "code", "code tab width", ("--mdp-tab-size",)),
    ("content.code_bg", "code", "code block background", ("--mdp-code-bg",)),
    ("content.code_ink", "code", "code block text colour", ("--mdp-code-ink",)),
    ("content.code_border", "code", "code block border",
     ("--mdp-code-border", "--mdp-code-border-left")),
    ("content.code_pad_mm", "code", "code block padding", ("--mdp-code-pad",)),
    ("css.var.mdp-code-leading", "code", "code line height", ("--mdp-code-leading",)),
    ("css.var.mdp-code-margin", "code", "code block margin", ("--mdp-code-margin",)),
    ("css.var.mdp-code-radius", "code", "code corner radius", ("--mdp-code-radius",)),
    ("css.var.mdp-code-size", "code", "code text size", ("--mdp-code-size",)),
    ("css.var.mdp-code-wide-bg", "code", "wide code background", ("--mdp-code-wide-bg",)),
    ("css.var.mdp-code-wide-border-left", "code", "wide code left border",
     ("--mdp-code-wide-border-left",)),
    ("css.var.mdp-highlight-bg", "code", "highlight background", ("--mdp-highlight-bg",)),
    ("css.var.mdp-inline-code-bg", "code", "inline code background", ("--mdp-inline-code-bg",)),
    ("css.var.mdp-inline-code-pad", "code", "inline code padding", ("--mdp-inline-code-pad",)),
    ("css.var.mdp-inline-code-size", "code", "inline code size", ("--mdp-inline-code-size",)),
)

TOKEN_ROLES: dict[str, RoleMeta] = {
    key: RoleMeta(key=key, group=group, role=role, variables=variables)
    for key, group, role, variables in ROLE_ROWS
}
BY_VARIABLE: dict[str, RoleMeta] = {}
for _meta in TOKEN_ROLES.values():
    for _name in _meta.variables:
        BY_VARIABLE.setdefault(_name, _meta)


def role_meta(key: str) -> RoleMeta | None:
    return TOKEN_ROLES.get(key)


def role_for_key(key: str) -> str:
    meta = TOKEN_ROLES.get(key)
    return meta.role if meta is not None else ""


def group_for_key(key: str) -> str:
    meta = TOKEN_ROLES.get(key)
    return meta.group if meta is not None else ""


def role_for_variable(name: str) -> str:
    meta = BY_VARIABLE.get(name)
    return meta.role if meta is not None else ""


def group_for_variable(name: str) -> str:
    meta = BY_VARIABLE.get(name)
    return meta.group if meta is not None else ""


def group_rank(key: str) -> int:
    try:
        return GROUP_ORDER.index(key)
    except ValueError:
        return len(GROUP_ORDER)


__all__ = [
    "RoleMeta", "ROLE_ROWS", "TOKEN_ROLES", "BY_VARIABLE", "role_meta",
    "role_for_key", "group_for_key", "role_for_variable", "group_for_variable",
    "group_rank",
]
