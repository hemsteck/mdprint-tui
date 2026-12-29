"""Field definitions: every option, its widget type and where it lives in the UI.

The GUI, command line and HTTP service share these settings and their conversions.

Every field also declares its **group**, which is what a preset carries:

* ``output`` — the print set-up: paper, imposition, marks, files (notebook tabs)
* ``format`` — the look: columns, type, margins, CSS (the GUI's format sidebar)

so an output preset and a format preset can be picked independently.

Sections are grouped by **what you are adjusting**, not by where the value ends up: every
element (headings, lists, code, tables, quotes) owns its own scale multiplier, so the knob
to make code bigger sits with code.  The *global* scaling controls stay in "Scaling", and
the ink/accent colours live together in "Colour".

A ``slider`` field is a numeric box with a range widget: the entry stays the source of truth
(and may be empty = "the style decides"), the slider moves within ``lo``…``hi`` and rests at
``default`` while the field is empty, and ``var`` names the CSS variable the value feeds —
which is how the GUI can show the value actually in force.
"""
from __future__ import annotations

from dataclasses import fields

from .paper import PAPERS
from .spec import ContentSpec, CssSpec, SheetSpec
from .tokens import CSS_FIELD_VARS, REGISTRY, Field

GROUPS = ("output", "format")
#: sections shown as notebook tabs (output) and as sidebar blocks (format), in order
SECTIONS_OUTPUT = ("Sheet", "Output")
SECTIONS_FORMAT = ("Style", "Layout", "Body text", "Headings", "Paragraphs", "Lists",
                   "Code", "Tables", "Quotes & figures", "Colour", "Scaling",
                   "Document", "CSS")
SECTIONS = SECTIONS_OUTPUT + SECTIONS_FORMAT

#: Group the format sections into five notebook tabs.
SECTION_TABS = (
    ("Type", ("Body text", "Headings", "Paragraphs")),
    ("Page", ("Layout", "Scaling")),
    ("Blocks", ("Lists", "Code", "Tables", "Quotes & figures")),
    ("Style", ("Style", "Colour")),
    ("Document", ("Document", "CSS")),
)


PAPER_CHOICES = tuple(sorted(PAPERS))
GUIDE_CHOICES = ("style", "fold", "fold+cut", "frame", "crop", "none")
MARK_CHOICES = ("none", "corners", "crosses")
NUMBER_CHOICES = ("footer-center", "footer-outer", "header-outer", "off")
PAGE_LABEL_CHOICES = ("off", "frontmatter")
CROP_MARK_CHOICES = ("off", "corner", "full")
RULE_CHOICES = ("style", "none", "hairline", "solid", "dashed")
TRANSFORM_CHOICES = ("style", "none", "uppercase", "small-caps")
MARKER_CHOICES = ("style", "disc", "square", "dash", "dot", "none")
BORDER_CHOICES = ("style", "none", "left", "full")
TABLE_LAYOUT_CHOICES = ("style", "fixed", "auto")
HIGHLIGHT_CHOICES = ("auto", "tango", "friendly", "bw", "github-dark", "monokai", "native")

def _register(field):
    """Register a row as a canonical token and return it for the field tuple."""
    return REGISTRY.register(field)


def _sheet(key, label, kind="text", choices=(), help="", width=22):
    return _register(Field(key, label, kind, choices, help, "Sheet", width))


def _out(key, label, kind="text", choices=(), help="", width=22):
    return _register(Field(key, label, kind, choices, help, "Output", width))


def _fmt(key, label, section, kind="text", choices=(), help="", width=22):
    return _register(Field(key, label, kind, choices, help, section, width))


def _sheet_slider(key, label, lo, hi, step, default, help="", var="", integral=False):
    return _register(Field(key, label, "slider", (), help, "Sheet", 22,
                           lo, hi, step, default, var, integral))


def _slider(key, label, section, lo, hi, step, default, help="", var="", integral=False):
    return _register(Field(key, label, "slider", (), help, section, 22,
                           lo, hi, step, default, var, integral))


def _color(key, label, section, help=""):
    return _register(Field(key, label, "color", (), help, section, 22))


from .fields_table import _EXTRA_CSS_FIELDS

# Only scalar defaults can be displayed or restored by a single form control.
_DEFAULTS = {
    f"{owner}.{item.name}": item.default
    for owner, spec in (("content", ContentSpec), ("sheet", SheetSpec), ("css", CssSpec))
    for item in fields(spec)
    if isinstance(item.default, (str, bool, int, float))
}

# The registry owns labels, defaults, CSS ownership, units and validation from here on.
REGISTRY.finalize(defaults=_DEFAULTS, css_vars=CSS_FIELD_VARS)
FIELDS = REGISTRY.all()
FIELD_VARS: dict[str, tuple[str, ...]] = CSS_FIELD_VARS

#: Reverse index: CSS variable → the field label shown in the variables inspector.
VARIABLE_FIELDS: dict[str, Field] = REGISTRY.variable_fields()


def label_for_var(name: str) -> str:
    """Human setting label for a CSS variable; empty for computed variables."""
    return REGISTRY.label_for_var(name)


def field_for_var(name: str) -> Field | None:
    """The control that owns a CSS variable, or None for derived/base-only vars."""
    return REGISTRY.field_for_var(name)


FIELDS_BY_KEY = REGISTRY.by_key()
SECTION_GROUP = {name: "output" for name in SECTIONS_OUTPUT}
SECTION_GROUP.update({name: "format" for name in SECTIONS_FORMAT})
SECTION_GROUP["Output"] = "job"


def fields_of_section(section: str) -> list[Field]:
    return [f for f in FIELDS if f.tab == section]


def slider_fields(var_only: bool = False) -> list[Field]:
    """Every slider field — and, with `var_only`, those that feed a CSS variable."""
    return [f for f in FIELDS if f.kind == "slider" and (f.var or not var_only)]


def effective_values(job, style, geom, rows=None) -> dict[str, str]:
    """Resolve CSS values and spec defaults for the GUI’s unset-field hints."""
    from . import cssbuild  # here, so cssbuild never needs the UI table
    reported = {name: value for name, value, _source in
                (rows if rows is not None else cssbuild.css_variables(job, style, geom))}
    out: dict[str, str] = {}
    for field in FIELDS:
        if field.var and field.var in reported:
            out[field.key] = str(reported[field.var])      # a CSS variable: what is in force
        elif not field.var:
            # No variable to ask: the default is the spec's own.  Every unset row needs one,
            # because an empty box means "the style decides" and that is invisible — the same
            # empty box is 18mm in one style and 24mm in another.
            default = spec_default(field.key)
            if default not in ("", None):
                out[field.key] = str(default)
    return out


#: Keys that are a *view* over more than one spec field or over the sitting: there is no such
#: attribute to write, so every writer — the GUI, CLI and HTTP service — must go through
#: `set_value`/`get_value` for these.  (`content.scale_mode` is `auto_scale` +
#: `scale_override`; the two margin rows are one list; the preview page count is the session's,
#: and the CLI bypassing this list is how `--set content.scale_mode=auto` came to raise
#: AttributeError.)
VIRTUAL_KEYS = (
    "content.margin_mm",
    "content.margins_explicit",
    "content.scale_mode",
    "sheet.pages_per_sheet_preview",
    *(f.key for f in _EXTRA_CSS_FIELDS),
)


NON_NULLABLE = {
    row.key: _DEFAULTS[row.key]
    for row in FIELDS
    if row.kind in ("int", "float", "slider") and row.key in _DEFAULTS
}


from .fields_access import (
    get_locked_values as get_locked_values,
)
from .fields_access import (
    get_value as get_value,
)
from .fields_access import (
    set_locked_values as set_locked_values,
)
from .fields_access import (
    set_value as set_value,
)
from .fields_access import (
    spec_default as spec_default,
)
