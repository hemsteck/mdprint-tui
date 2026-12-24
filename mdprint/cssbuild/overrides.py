"""Effective :root custom-property overrides derived from the job spec."""
from __future__ import annotations

import math

from .. import provenance
from ..geometry import Geometry
from ..spec import Job
from ..style_registry import CUSTOM_GROUP, GROUP_ORDER, group_for_variable, group_label
from ..styles import Style, base_vars
from ..token_migrations import migrate_variables
from ..units import PT_PER_MM, parse_mm
from .values import (
    SCALED_PAD_VARS,
    _css_value,
    _fmt,
    _scale_list,
    _scale_single,
    box_value,
    parse_len,
    parse_relative,
)


def _rule_from_spec(kind: str, style: Style) -> str | None:
    """Column rule declaration derived from the spec choice."""
    if kind == "style":
        return None
    if kind == "none":
        return "0"
    return {"hairline": "0.18pt", "solid": "0.4pt", "dashed": "0.3pt"}.get(kind, "0.18pt")


def _rule_style(kind: str, style: Style) -> str | None:
    if kind == "dashed":
        return "dashed"
    if kind in ("hairline", "solid"):
        return "solid"
    return None


def override_vars(job: Job, style: Style, geom: Geometry, *, include_raw: bool = True) -> dict[str, str]:
    """The effective :root override map for a job."""
    c = job.content
    out: dict[str, str] = {}
    f = geom.scale if c.scale_spacing else 1.0
    # One knob for the vertical rhythm, multiplied into the same factor "scale spacing too"
    # uses: the spacing preset (a shape the eye reads as tighter or airier) and the
    # everything-bigger knob both scale the gaps, and an explicit gap field still wins.
    knob = {"tight": 0.85, "airy": 1.35, "normal": 1.0,
            "style": 1.0}.get(str(getattr(c, "spacing_preset", "style")), 1.0)
    if getattr(c, "scale_all", None):
        knob *= float(c.scale_all)
    f *= knob
    fs = geom.scale
    base = base_vars()

    def val(name: str, default: str | None = None) -> str | None:
        """Style value, else the 00_base.css default."""
        return style.var(name) or base.get(name) or default

    out["--mdp-page-w"] = f"{_fmt(geom.page_w_mm)}mm"
    out["--mdp-page-h"] = f"{_fmt(geom.page_h_mm)}mm"
    out["--mdp-margin-t"] = f"{_fmt(geom.margins[0])}mm"
    out["--mdp-margin-r"] = f"{_fmt(geom.margins[1])}mm"
    out["--mdp-margin-b"] = f"{_fmt(geom.margins[2])}mm"
    out["--mdp-margin-l"] = f"{_fmt(geom.margins[3])}mm"
    out["--mdp-columns"] = str(geom.content_columns)
    out["--mdp-column-gap"] = f"{_fmt(geom.column_gap_mm)}mm"
    #: one column's width: lets CSS size a widened table to N columns (`--mdp-span-N`)
    out["--mdp-column-width"] = f"{_fmt(geom.column_w_mm)}mm"
    out["--mdp-column-fill"] = "balance" if c.balance_columns else "auto"

    rule_w = _rule_from_spec(c.column_rule, style)
    if rule_w is not None:
        out["--mdp-column-rule-width"] = rule_w
    rule_s = _rule_style(c.column_rule, style)
    if rule_s:
        out["--mdp-column-rule-style"] = rule_s
    if c.column_rule != "style":
        out["--mdp-column-rule-color"] = val("--mdp-ink-3", "#999999")

    # ---- body
    body_pt = c.body_size_pt if c.body_size_pt else style.base_pt() * fs
    if getattr(c, "scale_all", None):
        # "everything bigger": the em-based sizes (code, tables, quotes) and the heading
        # ratios follow the body size by themselves, which is why this is one line
        body_pt *= float(c.scale_all)
    out["--mdp-body-size"] = f"{_fmt(body_pt)}pt"
    if c.leading:
        out["--mdp-leading"] = _fmt(c.leading)
    if c.weight:
        out["--mdp-body-weight"] = str(int(c.weight))
    if c.body_font:
        out["--mdp-body-font"] = c.body_font
    if c.mono_font:
        out["--mdp-mono-font"] = c.mono_font
    out["--mdp-text-align"] = "justify" if c.justify else "left"
    if str(getattr(c, "text_direction", "ltr") or "ltr").lower().startswith("r"):
        # RTL: `text-align: left` would still push the text to the physical left, so the
        # engine's own default flips with the writing direction (only the default does — an
        # explicit choice is an explicit choice).  The base stylesheet uses logical sides
        # (padding-inline-start, border-inline-start), so lists, quotes, TOC and rules flip
        # by themselves once dir="rtl" is on the document.
        if not c.justify:
            out["--mdp-text-align"] = "right"
    out["--mdp-hyphens"] = "auto" if c.hyphenate else "none"
    out["--mdp-tab-size"] = str(int(c.tab_size))
    out["--mdp-img-scale"] = _fmt(c.image_scale)

    # ---- typography refinements (item: top styling features) — emitted only when
    # they differ from the base 00_base.css defaults, so the variable table keeps
    # showing unchanged values as "the base default"
    if c.widows is not None:
        # None = "the stylesheet decides": the base says 3, a style may say 2.  Comparing
        # against a hard-coded 2 here meant a job silently overrode every style that chose
        # its own value — and changing the base default broke it without a word.
        out["--mdp-widows"] = str(int(c.widows))
    if c.orphans is not None:
        out["--mdp-orphans"] = str(int(c.orphans))
    if c.small_caps:
        out["--mdp-small-caps"] = "small-caps"
    if c.letter_spacing:
        out["--mdp-letter-spacing"] = str(c.letter_spacing)
    banding = {"shade": "var(--mdp-shade-2)",
               "accent": "color-mix(in srgb, var(--mdp-accent) 12%, transparent)"}
    if c.table_banding in banding:
        out["--mdp-row-stripe"] = banding[c.table_banding]
    if c.table_spacing:
        out["--mdp-table-spacing"] = str(c.table_spacing)

    # ---- finishing: rules, numbering, keeps, footnotes, list/definition styling ----------
    rule = "var(--mdp-table-line, currentColor)"
    # `style` keeps whatever the stylesheet decides; anything else states it outright
    rules = {"none": ("0", "0"), "rows": (f"1px solid {rule}", "0"),
             "cols": ("0", f"1px solid {rule}"),
             "all": (f"1px solid {rule}", f"1px solid {rule}")}
    if str(c.table_rules) in rules:
        horizontal, vertical = rules[str(c.table_rules)]
        out["--mdp-table-rule-h"] = horizontal
        out["--mdp-table-rule-v"] = vertical
    number_style = {"arabic": "decimal", "alpha": "lower-alpha", "roman": "lower-roman"}
    out["--mdp-list-numbers"] = number_style.get(str(c.list_numbers), "decimal")
    if c.list_item_gap_mm:
        # a length field is written as value+unit by hand: `css_len()` parses "(1.5, 'pt')",
        # it does not format one (the tuple reached the stylesheet as a tuple, once)
        out["--mdp-item-gap"] = f"{_fmt(float(c.list_item_gap_mm))}mm"
    if str(c.dl_style) in ("inline", "none"):
        out["--mdp-dl-display"] = str(c.dl_style)
    if str(c.dl_style) == "inline":
        # `display:inline` on the list alone changes nothing on paper: dt/dd are block boxes
        # and each still starts a line (measured — identical baselines before this was added)
        out["--mdp-dl-item-display"] = "inline"
    # keeps: `avoid` is what a printed page wants; the switch is there to turn it off
    out["--mdp-keep-heading"] = "avoid" if c.keep_headings_with_next else "auto"
    out["--mdp-keep-figure"] = "avoid" if c.keep_figures_together else "auto"
    out["--mdp-keep-quote"] = "avoid" if c.keep_quotes_together else "auto"
    out["--mdp-keep-list"] = "avoid" if c.keep_lists_together else "auto"
    out["--mdp-footnote-numbers"] = number_style.get(str(c.footnote_numbers), "decimal")
    out["--mdp-footnote-sep"] = "block" if c.footnote_separator else "none"

    # ---- relative content scaling (heading ladder, code, tables, lists, quotes)
    for name in ("--mdp-h1-scale", "--mdp-h2-scale", "--mdp-h3-scale", "--mdp-h4-scale",
                 "--mdp-h5-scale", "--mdp-h6-scale"):
        parsed = parse_relative(val(name, "1"))
        b = parsed[0] if parsed else 1.0
        out[name] = _fmt(b * c.headings_scale)

    code_parsed = parse_len(val("--mdp-code-size"))
    code_base = (code_parsed[0] if code_parsed else style.base_pt() * 0.7) * fs * c.code_scale
    out["--mdp-code-size"] = f"{_fmt(c.code_block_pt or code_base)}pt"
    if c.code_block_font:
        out["--mdp-code-block-font"] = c.code_block_font
    out["--mdp-code-leading"] = val("--mdp-code-leading", "1.06")
    inline = parse_relative(val("--mdp-inline-code-size"))
    if inline:
        out["--mdp-inline-code-size"] = f"{_fmt(inline[0] * c.inline_code_scale)}{inline[1]}"

    table = parse_relative(val("--mdp-table-size"))
    if table:
        out["--mdp-table-size"] = f"{_fmt(table[0] * c.table_scale)}{table[1]}"
    quote = parse_relative(val("--mdp-quote-size"))
    if quote:
        out["--mdp-quote-size"] = f"{_fmt(quote[0] * c.quote_scale)}{quote[1]}"

    # ---- rhythm
    gap = c.para_gap_mm
    if gap is not None:
        # An explicit/preset value wins even when it happens to equal the spec default;
        # only an untouched default rides the rhythm knob.
        if provenance.is_default(job, "content.para_gap_mm"):
            gap = float(gap) * knob
        out["--mdp-para-gap"] = f"{_fmt(gap)}mm"
    elif f != 1.0:
        v = _scale_single(val("--mdp-para-gap"), f)
        if v:
            out["--mdp-para-gap"] = v
    hgap = c.heading_gap_mm if c.heading_gap_mm is not None else None
    if hgap is not None:
        out["--mdp-heading-gap-above"] = f"{_fmt(hgap)}mm"
        out["--mdp-heading-gap-below"] = f"{_fmt(hgap * 0.55)}mm"
    elif f != 1.0:
        for name in ("--mdp-heading-gap-above", "--mdp-heading-gap-below",
                     "--mdp-block-gap", "--mdp-hr-gap"):
            v = _scale_single(val(name), f)
            if v:
                out[name] = v
    if c.list_indent_mm is not None:
        out["--mdp-list-indent"] = f"{_fmt(c.list_indent_mm)}mm"
    if c.list_step_mm is not None:
        out["--mdp-list-step"] = f"{_fmt(c.list_step_mm)}mm"
    if c.list_scale != 1.0 or f != 1.0:
        # the list's *text* too — scaling only the indent and the 0.07mm gap made the
        # control look dead next to the code/table/quote multipliers
        if c.list_scale != 1.0:
            out["--mdp-list-size"] = f"{_fmt(c.list_scale)}em"
        for name in ("--mdp-list-indent", "--mdp-list-step", "--mdp-list-gap"):
            if name in out:
                continue
            v = _scale_single(val(name), f * c.list_scale)
            if v:
                out[name] = v
    if c.first_line_indent_mm:
        out["--mdp-first-indent"] = f"{_fmt(c.first_line_indent_mm)}mm"
    if f != 1.0:
        for name in SCALED_PAD_VARS:
            if name in out:
                continue
            v = _scale_list(val(name), f)
            if v:
                out[name] = v

    # ---- ink, accent and the rest of the exposed style variables -------------
    # Every one of these is a variable the styles already tune (styles/CONTRACT.md), so a
    # value here recolours the whole document at once instead of style by style.
    for name, raw in (
            ("--mdp-ink", c.ink_color),
            ("--mdp-ink-2", c.muted_color),
            ("--mdp-accent", c.accent_color),
            ("--mdp-rule", c.rule_color),
            ("--mdp-heading-color", c.heading_color),
            ("--mdp-marker-color", c.marker_color),
            ("--mdp-code-bg", c.code_bg),
            ("--mdp-code-ink", c.code_ink),
            ("--mdp-link-color", c.link_color),
            ("--mdp-hr-color", c.hr_color),
            ("--mdp-quote-bg", c.quote_bg),
            ("--mdp-head-bg", c.head_bg),
    ):
        value = _css_value(raw)
        if value:
            out[name] = value
    if c.heading_font:
        out["--mdp-heading-font"] = _css_value(c.heading_font)
    if c.heading_weight:
        out["--mdp-heading-weight"] = str(int(c.heading_weight))
    if c.heading_leading:
        out["--mdp-heading-leading"] = _fmt(c.heading_leading)
    if c.heading_transform in ("none", "uppercase", "small-caps"):
        out["--mdp-heading-transform"] = c.heading_transform
    if c.heading_gap_below_mm is not None:
        out["--mdp-heading-gap-below"] = f"{_fmt(c.heading_gap_below_mm)}mm"
    if c.measure:
        out["--mdp-measure"] = _css_value(c.measure)
    if c.font_features:
        out["--mdp-font-features"] = _css_value(c.font_features)

    markers = {"disc": "disc", "square": "square", "dash": '"–"', "dot": '"·"',
               "none": "none"}
    if c.list_marker in markers:
        out["--mdp-marker-char"] = markers[c.list_marker]

    code_borders = {
        "none": {"--mdp-code-border-left": "0"},
        "left": {"--mdp-code-border-left": "0.48pt solid var(--mdp-ink-3)",
                 "--mdp-code-border": "0"},
        "full": {"--mdp-code-border": "0.4pt solid var(--mdp-ink-3)",
                 "--mdp-code-border-left": "0"},
    }
    for name, value in code_borders.get(str(c.code_border), {}).items():
        out[name] = value

    if c.cell_pad or c.cell_pad_mm is not None:
        out["--mdp-cell-pad"] = box_value(c.cell_pad, c.cell_pad_mm)
    if c.code_pad or c.code_pad_mm is not None:
        out["--mdp-code-pad"] = box_value(c.code_pad, c.code_pad_mm)
    if c.quote_pad or c.quote_pad_mm is not None:
        out["--mdp-quote-pad"] = box_value(c.quote_pad, c.quote_pad_mm)
    if c.block_gap_mm is not None:
        value = float(c.block_gap_mm)
        if provenance.is_default(job, "content.block_gap_mm"):
            value *= knob
        out["--mdp-block-gap"] = f"{_fmt(value)}mm"
    if c.table_layout in ("fixed", "auto"):
        out["--mdp-table-layout"] = c.table_layout
    if c.keep_tables_together:
        out["--mdp-table-break"] = "avoid"
    out["--mdp-table-heading"] = (
        "table-header-group" if getattr(c, "table_repeat_headers", True) else "table-row-group")
    row_break = str(getattr(c, "table_row_break", "avoid") or "avoid")
    if row_break == "auto":
        out["--mdp-table-row-break"] = "auto"

    # ---- raw user variables win over everything derived above
    # A baseline grid snaps body leading to whole grid lines and rounds the main
    # vertical gaps to the same grid.  Zero leaves every value untouched.
    grid_mm = float(getattr(c, "baseline_grid_mm", 0) or 0)
    if grid_mm > 0:
        grid_pt = grid_mm * PT_PER_MM
        factor = out.get("--mdp-leading") or val("--mdp-leading", "1.13")
        try:
            factor = float(factor)
        except (TypeError, ValueError):
            factor = 1.13
        lines = max(1, math.ceil(body_pt * factor / grid_pt - 1e-9))
        out["--mdp-leading"] = _fmt(lines * grid_pt / body_pt)
        gaps = [("--mdp-para-gap", "0.8mm")]
        if bool(getattr(c, "baseline_snap_floats", True)):
            gaps.append(("--mdp-block-gap", "0.9mm"))
        if bool(getattr(c, "baseline_snap_headings", True)):
            gaps.extend((("--mdp-heading-gap-above", "1.2mm"),
                         ("--mdp-heading-gap-below", "0.6mm")))
        for name, fallback in gaps:
            raw = out.get(name) or val(name, fallback)
            try:
                gap_mm = float(parse_mm(str(raw)))
            except (ValueError, TypeError):
                continue
            steps = max(0 if gap_mm <= 0 else 1, round(gap_mm / grid_mm))
            out[name] = f"{_fmt(steps * grid_mm)}mm"
    if include_raw:
        for variables in (c.variables, job.css.variables):
            out.update((custom_property_name(key), str(value))
                       for key, value in migrate_variables(variables).items())
    return out


def custom_property_name(key: str) -> str:
    return key if key.startswith("--") else f"--mdp-{key}"


def _vars_block(variables: dict[str, str]) -> str:
    """Emit the job's :root map in semantic group order with one comment per group.

    Declaration order inside a group stays the order the job derived it; the comment
    makes the assembled stylesheet readable and diffable without changing values.
    """
    if not variables:
        return ""
    buckets: dict[str, list[tuple[str, str]]] = {}
    for name, value in variables.items():
        group = group_for_variable(name) or CUSTOM_GROUP.key
        buckets.setdefault(group, []).append((name, str(value)))
    ordered = [group for group in GROUP_ORDER if group in buckets]
    if CUSTOM_GROUP.key in buckets:
        ordered.append(CUSTOM_GROUP.key)
    lines: list[str] = []
    for group in ordered:
        lines.append(f"  /* {group_label(group)} */")
        for name, value in buckets[group]:
            lines.append(f"  {name}: {value};")
    return ":root {\n" + "\n".join(lines) + "\n}"
