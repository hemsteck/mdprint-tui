"""Canonical token registry: setting metadata, CSS ownership, units and validation.

Rows in ``fields.py`` register :class:`Field` tokens here; CSS-variable ownership and
generated CSS-variable rows live beside this module's registry instead of in
``css_keys.py``.  Front ends, docs, the CSS inspector and validation all read the
resulting registry rather than rebuilding labels or defaults themselves.
"""
from __future__ import annotations

from dataclasses import dataclass

CSS_FIELD_VARS: dict[str, tuple[str, ...]] = {'content.accent_color': ('--mdp-accent',),
 'content.block_gap_mm': ('--mdp-block-gap',),
 'content.body_font': ('--mdp-body-font',),
 'content.body_size_pt': ('--mdp-body-size',),
 'content.cell_pad_mm': ('--mdp-cell-pad',),
 'content.code_bg': ('--mdp-code-bg',),
 'content.code_block_font': ('--mdp-code-block-font',),
 'content.code_border': ('--mdp-code-border', '--mdp-code-border-left'),
 'content.code_ink': ('--mdp-code-ink',),
 'content.code_pad_mm': ('--mdp-code-pad',),
 'content.column_gap_mm': ('--mdp-column-gap',),
 'content.column_rule': ('--mdp-column-rule-width',
                         '--mdp-column-rule-style',
                         '--mdp-column-rule-color'),
 'content.columns': ('--mdp-columns',),
 'content.dl_style': ('--mdp-dl-display', '--mdp-dl-item-display'),
 'content.first_line_indent_mm': ('--mdp-first-indent',),
 'content.font_features': ('--mdp-font-features',),
 'content.footnote_numbers': ('--mdp-footnote-numbers',),
 'content.footnote_separator': ('--mdp-footnote-sep',),
 'content.head_bg': ('--mdp-head-bg',),
 'content.heading_color': ('--mdp-heading-color',),
 'content.heading_font': ('--mdp-heading-font',),
 'content.heading_gap_below_mm': ('--mdp-heading-gap-below',),
 'content.heading_gap_mm': ('--mdp-heading-gap-above',),
 'content.heading_leading': ('--mdp-heading-leading',),
 'content.heading_transform': ('--mdp-heading-transform',),
 'content.heading_weight': ('--mdp-heading-weight',),
 'content.hr_color': ('--mdp-hr-color',),
 'content.hyphenate': ('--mdp-hyphens',),
 'content.image_scale': ('--mdp-img-scale',),
 'content.ink_color': ('--mdp-ink',),
 'content.justify': ('--mdp-text-align',),
 'content.keep_figures_together': ('--mdp-keep-figure',),
 'content.keep_headings_with_next': ('--mdp-keep-heading',),
 'content.keep_lists_together': ('--mdp-keep-list',),
 'content.keep_quotes_together': ('--mdp-keep-quote',),
 'content.keep_tables_together': ('--mdp-table-break',),
 'content.table_repeat_headers': ('--mdp-table-heading',),
 'content.table_row_break': ('--mdp-table-row-break',),
 'content.leading': ('--mdp-leading',),
 'content.letter_spacing': ('--mdp-letter-spacing',),
 'content.link_color': ('--mdp-link-color',),
 'content.list_indent_mm': ('--mdp-list-indent',),
 'content.list_item_gap_mm': ('--mdp-item-gap',),
 'content.list_marker': ('--mdp-marker-char',),
 'content.list_scale': ('--mdp-list-size',),
 'content.list_step_mm': ('--mdp-list-step',),
 'content.margin_mm': ('--mdp-margin-t', '--mdp-margin-r', '--mdp-margin-b', '--mdp-margin-l'),
 'content.marker_color': ('--mdp-marker-color',),
 'content.measure': ('--mdp-measure',),
 'content.mono_font': ('--mdp-mono-font',),
 'content.muted_color': ('--mdp-ink-2',),
 'content.orphans': ('--mdp-orphans',),
 'content.para_gap_mm': ('--mdp-para-gap',),
 'content.quote_bg': ('--mdp-quote-bg',),
 'content.quote_pad_mm': ('--mdp-quote-pad',),
 'content.rule_color': ('--mdp-rule',),
 'content.small_caps': ('--mdp-small-caps',),
 'content.tab_size': ('--mdp-tab-size',),
 'content.table_banding': ('--mdp-row-stripe',),
 'content.table_layout': ('--mdp-table-layout',),
 'content.table_rules': ('--mdp-table-rule-h', '--mdp-table-rule-v'),
 'content.table_spacing': ('--mdp-table-spacing',),
 'content.text_direction': ('--mdp-text-align',),
 'content.weight': ('--mdp-body-weight',),
 'content.widows': ('--mdp-widows',),
 'css.var.mdp-callout-bg': ('--mdp-callout-kind-bg',),
 'css.var.mdp-callout-ink': ('--mdp-callout-kind-ink',)}

#: (key, label, help, section, variable) rows for every stylesheet variable not
#: already owned by a hand-written field.  Stored in job.css.variables.
CSS_VARIABLE_FIELDS: tuple[tuple[str, str, str, str, str], ...] = (
    ('css.var.mdp-accent-2', 'Second accent', 'Raw CSS value for --mdp-accent-2; empty = the style or base stylesheet decides.', 'Colour', '--mdp-accent-2'),
    ('css.var.mdp-callout-bg', 'Callout background', 'Raw CSS value for --mdp-callout-bg; empty = the style or base stylesheet decides.', 'Colour', '--mdp-callout-bg'),
    ('css.var.mdp-callout-ink', 'Callout text', 'Raw CSS value for --mdp-callout-ink; empty = the style or base stylesheet decides.', 'Colour', '--mdp-callout-ink'),
    ('css.var.mdp-cell-rule', 'Cell rules', 'Raw CSS value for --mdp-cell-rule; empty = the style or base stylesheet decides.', 'Tables', '--mdp-cell-rule'),
    ('css.var.mdp-code-leading', 'Code line height', 'Raw CSS value for --mdp-code-leading; empty = the style or base stylesheet decides.', 'Code', '--mdp-code-leading'),
    ('css.var.mdp-code-margin', 'Code margin', 'Raw CSS value for --mdp-code-margin; empty = the style or base stylesheet decides.', 'Code', '--mdp-code-margin'),
    ('css.var.mdp-code-radius', 'Code corner radius', 'Raw CSS value for --mdp-code-radius; empty = the style or base stylesheet decides.', 'Code', '--mdp-code-radius'),
    ('css.var.mdp-code-size', 'Code size', 'Raw CSS value for --mdp-code-size; empty = the style or base stylesheet decides.', 'Code', '--mdp-code-size'),
    ('css.var.mdp-code-wide-bg', 'Wide code background', 'Raw CSS value for --mdp-code-wide-bg; empty = the style or base stylesheet decides.', 'Code', '--mdp-code-wide-bg'),
    ('css.var.mdp-code-wide-border-left', 'Wide code left border', 'Raw CSS value for --mdp-code-wide-border-left; empty = the style or base stylesheet decides.', 'Code', '--mdp-code-wide-border-left'),
    ('css.var.mdp-column-fill', 'Column fill', 'Raw CSS value for --mdp-column-fill; empty = the style or base stylesheet decides.', 'Layout', '--mdp-column-fill'),
    ('css.var.mdp-column-width', 'Column width', 'Advanced raw override for --mdp-column-width. The geometry/imposition still controls the physical page; leave empty to use the computed value.', 'Layout', '--mdp-column-width'),
    ('css.var.mdp-dropcap-color', 'Drop cap colour', 'Raw CSS value for --mdp-dropcap-color; empty = the style or base stylesheet decides.', 'Paragraphs', '--mdp-dropcap-color'),
    ('css.var.mdp-dropcap-font', 'Drop cap font', 'Raw CSS value for --mdp-dropcap-font; empty = the style or base stylesheet decides.', 'Paragraphs', '--mdp-dropcap-font'),
    ('css.var.mdp-dropcap-leading', 'Drop cap line height', 'Raw CSS value for --mdp-dropcap-leading; empty = the style or base stylesheet decides.', 'Paragraphs', '--mdp-dropcap-leading'),
    ('css.var.mdp-dropcap-size', 'Drop cap size', 'Raw CSS value for --mdp-dropcap-size; empty = the style or base stylesheet decides.', 'Paragraphs', '--mdp-dropcap-size'),
    ('css.var.mdp-dropcap-weight', 'Drop cap weight', 'Raw CSS value for --mdp-dropcap-weight; empty = the style or base stylesheet decides.', 'Paragraphs', '--mdp-dropcap-weight'),
    ('css.var.mdp-figure-color', 'Figure caption colour', 'Raw CSS value for --mdp-figure-color; empty = the style or base stylesheet decides.', 'Quotes & figures', '--mdp-figure-color'),
    ('css.var.mdp-figure-size', 'Figure caption size', 'Raw CSS value for --mdp-figure-size; empty = the style or base stylesheet decides.', 'Quotes & figures', '--mdp-figure-size'),
    ('css.var.mdp-figure-style', 'Figure caption style', 'Raw CSS value for --mdp-figure-style; empty = the style or base stylesheet decides.', 'Quotes & figures', '--mdp-figure-style'),
    ('css.var.mdp-font-stretch', 'Font stretch', 'Raw CSS value for --mdp-font-stretch; empty = the style or base stylesheet decides.', 'Body text', '--mdp-font-stretch'),
    ('css.var.mdp-h1-bg', 'H1 background', 'Raw CSS value for --mdp-h1-bg; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h1-bg'),
    ('css.var.mdp-h1-border-bottom', 'H1 bottom border', 'Raw CSS value for --mdp-h1-border-bottom; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h1-border-bottom'),
    ('css.var.mdp-h1-border-left', 'H1 left border', 'Raw CSS value for --mdp-h1-border-left; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h1-border-left'),
    ('css.var.mdp-h1-fg', 'H1 text', 'Raw CSS value for --mdp-h1-fg; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h1-fg'),
    ('css.var.mdp-h1-pad', 'H1 padding', 'Raw CSS value for --mdp-h1-pad; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h1-pad'),
    ('css.var.mdp-h1-scale', 'H1 scale', 'Raw CSS value for --mdp-h1-scale; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h1-scale'),
    ('css.var.mdp-h2-bg', 'H2 background', 'Raw CSS value for --mdp-h2-bg; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h2-bg'),
    ('css.var.mdp-h2-border-bottom', 'H2 bottom border', 'Raw CSS value for --mdp-h2-border-bottom; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h2-border-bottom'),
    ('css.var.mdp-h2-border-left', 'H2 left border', 'Raw CSS value for --mdp-h2-border-left; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h2-border-left'),
    ('css.var.mdp-h2-fg', 'H2 text', 'Raw CSS value for --mdp-h2-fg; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h2-fg'),
    ('css.var.mdp-h2-pad', 'H2 padding', 'Raw CSS value for --mdp-h2-pad; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h2-pad'),
    ('css.var.mdp-h2-scale', 'H2 scale', 'Raw CSS value for --mdp-h2-scale; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h2-scale'),
    ('css.var.mdp-h3-border-left', 'H3 left border', 'Raw CSS value for --mdp-h3-border-left; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h3-border-left'),
    ('css.var.mdp-h3-pad', 'H3 padding', 'Raw CSS value for --mdp-h3-pad; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h3-pad'),
    ('css.var.mdp-h3-scale', 'H3 scale', 'Raw CSS value for --mdp-h3-scale; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h3-scale'),
    ('css.var.mdp-h4-scale', 'H4 scale', 'Raw CSS value for --mdp-h4-scale; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h4-scale'),
    ('css.var.mdp-h4-weight', 'H4 weight', 'Raw CSS value for --mdp-h4-weight; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h4-weight'),
    ('css.var.mdp-h5-scale', 'H5 scale', 'Raw CSS value for --mdp-h5-scale; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h5-scale'),
    ('css.var.mdp-h6-scale', 'H6 scale', 'Raw CSS value for --mdp-h6-scale; empty = the style or base stylesheet decides.', 'Headings', '--mdp-h6-scale'),
    ('css.var.mdp-head-rule', 'Header rule', 'Raw CSS value for --mdp-head-rule; empty = the style or base stylesheet decides.', 'Tables', '--mdp-head-rule'),
    ('css.var.mdp-head-rule-top', 'Header top rule', 'Raw CSS value for --mdp-head-rule-top; empty = the style or base stylesheet decides.', 'Tables', '--mdp-head-rule-top'),
    ('css.var.mdp-head-weight', 'Header weight', 'Raw CSS value for --mdp-head-weight; empty = the style or base stylesheet decides.', 'Tables', '--mdp-head-weight'),
    ('css.var.mdp-highlight-bg', 'Highlight background', 'Raw CSS value for --mdp-highlight-bg; empty = the style or base stylesheet decides.', 'Code', '--mdp-highlight-bg'),
    ('css.var.mdp-hr-gap', 'Rule spacing', 'Raw CSS value for --mdp-hr-gap; empty = the style or base stylesheet decides.', 'Paragraphs', '--mdp-hr-gap'),
    ('css.var.mdp-hr-style', 'Rule style', 'Raw CSS value for --mdp-hr-style; empty = the style or base stylesheet decides.', 'Paragraphs', '--mdp-hr-style'),
    ('css.var.mdp-hr-width', 'Rule width', 'Raw CSS value for --mdp-hr-width; empty = the style or base stylesheet decides.', 'Paragraphs', '--mdp-hr-width'),
    ('css.var.mdp-img-border', 'Image border', 'Raw CSS value for --mdp-img-border; empty = the style or base stylesheet decides.', 'Quotes & figures', '--mdp-img-border'),
    ('css.var.mdp-img-radius', 'Image corner radius', 'Raw CSS value for --mdp-img-radius; empty = the style or base stylesheet decides.', 'Quotes & figures', '--mdp-img-radius'),
    ('css.var.mdp-ink-3', 'Tertiary text', 'Raw CSS value for --mdp-ink-3; empty = the style or base stylesheet decides.', 'Colour', '--mdp-ink-3'),
    ('css.var.mdp-inline-code-bg', 'Inline code background', 'Raw CSS value for --mdp-inline-code-bg; empty = the style or base stylesheet decides.', 'Code', '--mdp-inline-code-bg'),
    ('css.var.mdp-inline-code-pad', 'Inline code padding', 'Raw CSS value for --mdp-inline-code-pad; empty = the style or base stylesheet decides.', 'Code', '--mdp-inline-code-pad'),
    ('css.var.mdp-inline-code-size', 'Inline code size', 'Raw CSS value for --mdp-inline-code-size; empty = the style or base stylesheet decides.', 'Code', '--mdp-inline-code-size'),
    ('css.var.mdp-link-decoration', 'Link decoration', 'Raw CSS value for --mdp-link-decoration; empty = the style or base stylesheet decides.', 'Body text', '--mdp-link-decoration'),
    ('css.var.mdp-link-thickness', 'Link underline thickness', 'Raw CSS value for --mdp-link-thickness; empty = the style or base stylesheet decides.', 'Body text', '--mdp-link-thickness'),
    ('css.var.mdp-list-gap', 'List item gap', 'Raw CSS value for --mdp-list-gap; empty = the style or base stylesheet decides.', 'Lists', '--mdp-list-gap'),
    ('css.var.mdp-list-rule', 'List rule', 'Raw CSS value for --mdp-list-rule; empty = the style or base stylesheet decides.', 'Lists', '--mdp-list-rule'),
    ('css.var.mdp-margin-ratio', 'Margin ratio', 'Advanced raw override for --mdp-margin-ratio. The geometry/imposition still controls the physical page; leave empty to use the computed value.', 'Layout', '--mdp-margin-ratio'),
    ('css.var.mdp-marker-size', 'Marker size', 'Raw CSS value for --mdp-marker-size; empty = the style or base stylesheet decides.', 'Lists', '--mdp-marker-size'),
    ('css.var.mdp-ol-marker', 'Ordered marker', 'Raw CSS value for --mdp-ol-marker; empty = the style or base stylesheet decides.', 'Lists', '--mdp-ol-marker'),
    ('css.var.mdp-page-h', 'Page height', 'Advanced raw override for --mdp-page-h. The geometry/imposition still controls the physical page; leave empty to use the computed value.', 'Layout', '--mdp-page-h'),
    ('css.var.mdp-page-w', 'Page width', 'Advanced raw override for --mdp-page-w. The geometry/imposition still controls the physical page; leave empty to use the computed value.', 'Layout', '--mdp-page-w'),
    ('css.var.mdp-paper', 'Page paper', 'Advanced raw override for --mdp-paper. The geometry/imposition still controls the physical page; leave empty to use the computed value.', 'Layout', '--mdp-paper'),
    ('css.var.mdp-quote-border', 'Quote border', 'Raw CSS value for --mdp-quote-border; empty = the style or base stylesheet decides.', 'Quotes & figures', '--mdp-quote-border'),
    ('css.var.mdp-quote-indent', 'Quote indent', 'Raw CSS value for --mdp-quote-indent; empty = the style or base stylesheet decides.', 'Quotes & figures', '--mdp-quote-indent'),
    ('css.var.mdp-quote-ink', 'Quote text colour', 'Raw CSS value for --mdp-quote-ink; empty = the style or base stylesheet decides.', 'Quotes & figures', '--mdp-quote-ink'),
    ('css.var.mdp-quote-size', 'Quote size', 'Raw CSS value for --mdp-quote-size; empty = the style or base stylesheet decides.', 'Quotes & figures', '--mdp-quote-size'),
    ('css.var.mdp-shade', 'Shade', 'Raw CSS value for --mdp-shade; empty = the style or base stylesheet decides.', 'Colour', '--mdp-shade'),
    ('css.var.mdp-shade-2', 'Shade 2', 'Raw CSS value for --mdp-shade-2; empty = the style or base stylesheet decides.', 'Colour', '--mdp-shade-2'),
    ('css.var.mdp-table-rule-outer', 'Outer table rule', 'Raw CSS value for --mdp-table-rule-outer; empty = the style or base stylesheet decides.', 'Tables', '--mdp-table-rule-outer'),
    ('css.var.mdp-table-size', 'Table size', 'Raw CSS value for --mdp-table-size; empty = the style or base stylesheet decides.', 'Tables', '--mdp-table-size'),
    ('css.var.mdp-title-rule', 'Title rule', 'Raw CSS value for --mdp-title-rule; empty = the style or base stylesheet decides.', 'Headings', '--mdp-title-rule'),
    ('css.var.mdp-title-size', 'Title size', 'Raw CSS value for --mdp-title-size; empty = the style or base stylesheet decides.', 'Headings', '--mdp-title-size'),
)


#: Units inferred from common key suffixes when a declaration leaves ``unit`` empty.
def default_unit(key: str, kind: str) -> str:
    if kind == "color":
        return "colour"
    if kind == "bool":
        return "boolean"
    if kind == "enum":
        return "enum"
    if kind == "slider":
        if key.endswith("_mm"):
            return "mm"
        if key.endswith("_pt"):
            return "pt"
        return "ratio"
    if key.endswith("_mm"):
        return "mm"
    if key.endswith("_pt"):
        return "pt"
    if key.endswith("_dpi"):
        return "dpi"
    if key.endswith("_scale") or key.endswith("_exponent") or key.endswith("_override"):
        return "ratio"
    if key.endswith("_font"):
        return "font stack"
    if key.endswith(("_columns", "columns", "_count", "_pages", "_rows", "_cols", "_size_pt")):
        return "count"
    if key.endswith("_colour") or key.endswith("_color") or "color" in key:
        return "colour"
    if key.startswith("css."):
        return "css"
    return ""


@dataclass
class Field:
    key: str                    # dotted path into Job, e.g. "content.columns"
    label: str
    kind: str = "text"          # text|int|float|bool|enum|multiline|path|slider|color
    choices: tuple = ()
    help: str = ""
    tab: str = "Sheet"
    width: int = 22
    lo: float = 0.0             # slider range (kind == "slider")
    hi: float = 1.0
    step: float = 0.05
    default: float = 0.0        # where the slider rests while the field is empty
    var: str = ""               # the CSS variable the value feeds, when there is one
    integral: bool = False      # a slider that writes an int (columns, widows…)
    css_vars: tuple[str, ...] = ()
    unit: str = ""              # unit/kind label shown in docs and the registry
    spec_default: str = ""      # scalar spec default (derived at finalisation)

    @property
    def group(self) -> str:
        from .preset_scope import owner
        return owner(self.key)

    @property
    def style_group(self) -> str:
        """Semantic style group key (ink, type, tables, …); empty if not a style token."""
        from .style_registry import group_for_key
        return group_for_key(self.key)

    @property
    def style_group_label(self) -> str:
        from .style_registry import group_label
        return group_label(self.style_group)

    @property
    def style_role(self) -> str:
        """Human role name for a variable-owning token; empty for non-style tokens."""
        from .style_registry import role_for_key
        return role_for_key(self.key)

    @property
    def role_aliases(self) -> tuple[str, ...]:
        """Every CSS variable the role moves (alias for ``variables``)."""
        return self.variables

    @property
    def variables(self) -> tuple[str, ...]:
        """All CSS variables this token feeds, in declaration order."""
        values = ([self.var] if self.var else []) + list(self.css_vars)
        return tuple(dict.fromkeys(value for value in values if value))

    @property
    def doc(self) -> str:
        return self.help

    def validate(self, value) -> str | None:
        return validate_value(self, value)


def validate_value(token: Field, value) -> str | None:
    """Validate *value* against the token's kind/range/choices.

    Returns an error message or ``None`` when valid.  Empty values stay valid because
    they mean "the style/default decides" (except for enums, whose choice widget cannot
    be emptied).
    """
    kind = str(token.kind)
    text = "" if value is None else str(value).strip()
    if kind == "bool":
        if isinstance(value, bool) or text.lower() in {"", "0", "1", "true", "false",
                                                        "yes", "no", "on", "off"}:
            return None
        return f"{token.key}: expected true or false"
    if text == "" and kind not in ("enum",):
        return None
    if kind == "enum":
        if token.choices and text not in token.choices:
            return f"{token.key}: expected one of {' | '.join(token.choices)}"
        return None
    if kind in ("int", "float", "slider"):
        integral = kind == "int" or (kind == "slider" and token.integral)
        try:
            number = float(text.replace(",", "."))
        except ValueError:
            expected = "a whole number" if integral else "a number"
            return f"{token.key}: expected {expected}"
        if number != number or number in (float("inf"), float("-inf")):
            return f"{token.key}: expected a finite number"
        if integral and not number.is_integer():
            return f"{token.key}: expected a whole number"
        if kind == "slider" and not (float(token.lo) <= number <= float(token.hi)):
            return f"{token.key}: expected between {token.lo:g} and {token.hi:g}"
        return None
    if kind == "color":
        if any(bad in text for bad in (";", "{", "}")):
            return f"{token.key}: expected a colour value without ; or braces"
        return None
    return None


class TokenRegistry:
    """Ordered registry of every setting token and its CSS-variable ownership."""

    def __init__(self) -> None:
        self._tokens: list[Field] = []
        self._by_key: dict[str, Field] = {}
        self._by_var: dict[str, Field] = {}
        self._finalized = False

    def register(self, field: Field) -> Field:
        if field.key in self._by_key:
            raise ValueError(f"duplicate token key: {field.key}")
        self._tokens.append(field)
        self._by_key[field.key] = field
        return field

    def finalize(self, *, defaults: dict, css_vars: dict[str, tuple[str, ...]]) -> None:
        """Attach spec defaults and CSS-variable ownership to the registered rows."""
        for token in self._tokens:
            mapped = tuple(css_vars.get(token.key, ()))
            token.css_vars = tuple(dict.fromkeys(mapped))
            token.spec_default = str(defaults.get(token.key, ""))
            if not token.unit:
                token.unit = default_unit(token.key, token.kind)
        self._by_var = {}
        for token in self._tokens:
            for name in token.variables:
                self._by_var.setdefault(name, token)
        self._finalized = True

    def all(self) -> tuple[Field, ...]:
        return tuple(self._tokens)

    def by_key(self) -> dict[str, Field]:
        return dict(self._by_key)

    def get(self, key: str) -> Field | None:
        return self._by_key.get(key)

    def by_section(self, section: str) -> list[Field]:
        return [token for token in self._tokens if token.tab == section]

    def variable_fields(self) -> dict[str, Field]:
        return dict(self._by_var)

    def field_for_var(self, name: str) -> Field | None:
        return self._by_var.get(name)

    def label_for_var(self, name: str) -> str:
        token = self._by_var.get(name)
        return token.label if token is not None else ""

    def by_style_group(self, group: str) -> list[Field]:
        """Variable-owning tokens in semantic group *group* (registry order)."""
        return [token for token in self._tokens
                if token.style_group == group and token.variables]

    def style_groups(self) -> dict[str, list[Field]]:
        """Ordered semantic groups -> variable-owning tokens."""
        from .style_registry import GROUP_ORDER
        buckets = {key: [] for key in GROUP_ORDER}
        for token in self._tokens:
            group = token.style_group
            if group and group in buckets and token.variables:
                buckets[group].append(token)
        return {key: items for key, items in buckets.items() if items}

    def role_rows(self) -> list[Field]:
        """One row per variable-owning role, ordered by semantic group then registry."""
        from .style_registry import group_rank
        owners = [token for token in self._tokens if token.variables and token.style_role]
        return sorted(owners, key=lambda token: group_rank(token.style_group))

    def default(self, key: str) -> str:
        token = self._by_key.get(key)
        return token.spec_default if token is not None else ""

    def validate(self, key: str, value) -> str | None:
        token = self._by_key.get(key)
        if token is None:
            return f"{key}: unknown setting"
        return validate_value(token, value)

    def docs_rows(self) -> list[dict[str, str]]:
        return [
            {
                "key": token.key,
                "label": token.label,
                "kind": token.kind,
                "default": token.spec_default,
                "help": token.help,
                "unit": token.unit,
                "variables": ", ".join(token.variables),
                "section": token.tab,
                "group": token.style_group,
                "group_label": token.style_group_label,
                "role": token.style_role,
            }
            for token in self._tokens
        ]


#: Vocabulary version for token/CSS-variable migrations (see ``token_migrations``).
TOKEN_VERSION = 1

REGISTRY = TokenRegistry()
