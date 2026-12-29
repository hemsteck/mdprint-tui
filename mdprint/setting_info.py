"""Effective settings and provenance for both interactive and scripted explanations."""
from . import cssbuild
from . import fields as F
from . import presets as store
from .geometry import resolve as resolve_geometry
from .styles import get_style


def renderer_note(renderer, key):
    """Describe the engine-dependent behavior of controls with known differences."""
    if key == "content.wide_table_flow" and renderer != "vivliostyle":
        return "Choose Vivliostyle to control the flow around wide tables."
    if key == "content.table_page_floats":
        return "Vivliostyle can float a compact, captioned table that spans multiple columns."
    if renderer == "vivliostyle" and key == "content.column_rule":
        return "Vivliostyle draws rules between prose columns. Table bands use their own layout."
    if key in {"content.table_span", "content.span_wide_tables",
               "content.span_min_table_cols", "content.table_wrap"}:
        if renderer != "vivliostyle":
            return ("Multi-column table spans and wrap flow use the Vivliostyle planner; "
                    "choose Vivliostyle in the Vivliostyle panel for full span control.")
        return "Vivliostyle plans table width, spans and wrap flow across columns."
    return ""


def _explain_layer(*, css_source: str, job_value, spec_default: str, preset_name: str,
                   preset_sets_it: bool, style_id: str, virtual: bool) -> str:
    """Which layer decided a setting: a preset, the style, the job, or the base default.

    The CSS-variable table answers ``setting`` / ``style`` / ``default``; ``setting`` is split
    into *preset* (a named preset set this value and the job still matches it) and *the job*
    (a flag, ``--set``, the job JSON, or a value the geometry computes, like the scaled body
    size).  A virtual row has no single attribute behind it, and says so.
    """
    if virtual:
        return "no single source — a virtual row (a view over more than one field)"
    if preset_name and preset_sets_it:
        return f"preset {preset_name}"
    if css_source == "style":
        return f"the style ({style_id})"
    if css_source == "default":
        return "the base default (00_base.css)"
    if css_source == "setting":
        return "the job (a flag, --set, or a value the geometry computes)"
    if str(job_value) not in ("", "None") and str(job_value) != str(spec_default):
        return "the job (a flag, --set, or the job JSON)"
    return "the spec default"


def _explain_value(value) -> str:
    return "(unset — the style decides)" if value in (None, "") else str(value)


def explain(job, key, preset_name="", session=None):
    field = F.FIELDS_BY_KEY[key]
    style = get_style(job.css.style_id or job.style_id, job.css.style_dir or None)
    geom = resolve_geometry(job, style)
    virtual = key in F.VIRTUAL_KEYS
    var = field.var or ""
    table = {name: (value, source)
             for name, value, source in cssbuild.css_variables(job, style, geom)}

    try:
        job_value = F.get_value(job, key, session)
    except (AttributeError, KeyError, TypeError, ValueError):
        job_value = None

    preset_sets_it = False
    if preset_name:
        try:
            preset_job = store.get_preset(preset_name)
            pv = F.get_value(preset_job, key)
            default = F.spec_default(key)
            preset_sets_it = (str(pv) not in ("", "None")
                              and str(pv) != str(default)
                              and str(pv) == str(job_value))
        except (KeyError, AttributeError, TypeError, ValueError):
            preset_sets_it = False

    css_value, css_source = table.get(var, (None, "")) if var else (None, "")
    if virtual:
        value_text = _explain_value(job_value)
    elif var and css_source and css_value is not None:
        value_text = css_value
    else:
        value_text = _explain_value(job_value)
        css_source = css_source or ""

    layer = _explain_layer(css_source=css_source, job_value=job_value,
                           spec_default=F.spec_default(key), preset_name=preset_name,
                           preset_sets_it=preset_sets_it, style_id=style.id, virtual=virtual)

    return value_text, layer, style.id


def support_level(renderer, field):
    """Distinguish observed output from portable intent and font-dependent effects."""
    key = field.key
    if key in {"content.table_page_floats", "content.wide_table_flow"}:
        return "PDF tested" if renderer == "vivliostyle" else "Requires Vivliostyle"
    if key in {"content.optical_sizing", "content.font_axes", "content.figure_spacing",
               "content.discretionary_ligatures", "content.font_features"}:
        return "Requires font support · use style default if unavailable"
    if key in {"content.hyphenate", "content.hyphen_languages"}:
        return "Language dictionary required · manual breaks available"
    if renderer in {"vivliostyle", "weasyprint"} and key in {"content.h2_spacing", "css.module_css"}:
        return "PDF tested"
    if renderer == "vivliostyle" and key in {"content.column_rule", "content.code_block_pt",
                                            "content.table_caption", "content.keep_headings_with_next"}:
        return "PDF tested"
    if field.group == "output":
        return "Imposition"
    return "Verify in proof"
