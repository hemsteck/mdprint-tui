"""Public façade for the CSS builder package.

Resolution order (later wins, no !important needed):
  1. @font-face rules for locally dropped-in font files (css.font_dir)
  2. 00_base.css
  3. the selected style file
  4. the engine block: literal @page rule, behaviour rules, decoration switches,
     every :root override derived from the job spec
  5. css.extra_css_file, then css.extra_css (raw text)

The implementation is split by concern behind this module: ``values`` (formatting
and units), ``fonts``, ``rules`` (@page/behaviour/engine rules), ``overrides``
(:root map from the job), ``assembly`` (ordered stylesheet parts) and
``diagnostics`` (structured CSS findings for the CLI, Qt inspector and tests).
"""
from __future__ import annotations

from .assembly import (
    assemble_stylesheet,
    build_css,
    css_summary,
    css_variables,
    effective_vars,
    stylesheet_parts,
)
from .diagnostics import Diagnostic, diagnose_css, diagnose_css_file, diagnose_job
from .fonts import _face_rules
from .overrides import (
    _rule_from_spec,
    _rule_style,
    _vars_block,
    custom_property_name,
    override_vars,
)
from .rules import ENGINE_BEHAVIOUR, at_page_rule, behaviour_rules
from .values import (
    _NUMBER,
    BARE_HEX,
    FONT_EXT,
    SCALED_LENGTH_VARS,
    SCALED_PAD_VARS,
    _css_value,
    _fmt,
    _scale_list,
    _scale_single,
    box_value,
    parse_len,
    parse_relative,
)

__all__ = [
    "BARE_HEX",
    "Diagnostic",
    "ENGINE_BEHAVIOUR",
    "FONT_EXT",
    "SCALED_LENGTH_VARS",
    "SCALED_PAD_VARS",
    "_NUMBER",
    "_css_value",
    "_face_rules",
    "_fmt",
    "_rule_from_spec",
    "_rule_style",
    "_scale_list",
    "_scale_single",
    "_vars_block",
    "assemble_stylesheet",
    "at_page_rule",
    "behaviour_rules",
    "box_value",
    "build_css",
    "css_summary",
    "css_variables",
    "custom_property_name",
    "diagnose_css",
    "diagnose_css_file",
    "diagnose_job",
    "effective_vars",
    "override_vars",
    "parse_len",
    "parse_relative",
    "stylesheet_parts",
]
