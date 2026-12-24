"""Stylesheet assembly, ordered fragments and effective-variable inspection."""
from __future__ import annotations

from pathlib import Path

from ..geometry import Geometry
from ..spec import Job
from ..styles import Style, base_css_text, base_vars, strip_at_page
from .fonts import _face_rules
from .overrides import _vars_block, override_vars
from .rules import ENGINE_BEHAVIOUR, at_page_rule, behaviour_rules


def effective_vars(job: Job, style: Style, geom: Geometry) -> dict[str, str]:
    """The variable table as the renderer will see it: base, style, then the job's overrides.

    `override_vars` answers a different question — what this *job* states — which is why a
    font check built on it stayed silent for every catalogue style: their faces come from the
    style file, not from an override.  Anything asking "what will actually be used?" wants this.
    """
    return {name: value for name, value, _source in css_variables(job, style, geom)}


def build_css(job: Job, style: Style, geom: Geometry, *,
              include_base: bool | None = None) -> str:
    """Full stylesheet text for a job."""
    return assemble_stylesheet(*stylesheet_parts(job, style, geom, include_base=include_base))


def assemble_stylesheet(foundation, engine) -> str:
    parts = [text for _, text in foundation] + ["\n".join(text for _, text in engine)]
    return "\n\n".join(p for p in parts if p.strip()) + "\n"


def stylesheet_parts(job: Job, style: Style, geom: Geometry, *, include_base: bool | None = None):
    """Ordered, labeled stylesheet fragments shared by the renderer and CSS workspace."""
    include_base = (not job.css.disable_base_css) if include_base is None else include_base
    foundation = []
    faces = _face_rules(job.css.font_dir)
    if faces:
        foundation.append(("Font folder", "/* --- locally embedded font files (css.font_dir) --- */\n" + faces))
    if include_base:
        foundation.append(("Base stylesheet", "/* --- 00_base.css --- */\n"
                           + strip_at_page(base_css_text(style.path.parent if style.path else None))))
    if not job.css.disable_style_css:
        foundation.append(("Selected style", f"/* --- style: {style.id} {style.name} --- */\n"
                           + strip_at_page(style.text)))
    from .patterns import pattern_fragment
    pattern_label, pattern_css = pattern_fragment(job)
    if pattern_css:
        foundation.append((pattern_label, "/* --- block patterns --- */\n" + pattern_css))

    engine = [("Generated rules", text) for text in
              (at_page_rule(geom), behaviour_rules(job), ENGINE_BEHAVIOUR.strip())]
    if job.renderer == "vivliostyle":
        from ..flow import CSS

        engine.append(("Generated rules", CSS.strip()))
    overrides = _vars_block(override_vars(job, style, geom))
    if overrides:
        engine.append(("Job settings", "/* --- job overrides (spec) --- */\n" + overrides))
    from ..typography import module_rules, typography_rules
    typography = typography_rules(job.content)
    if typography:
        engine.append(("Typography", typography))
    for scope, text in job.css.module_css.items():
        engine.append((f"Module · {scope}", module_rules(scope, text)))
    if job.css.extra_css_file:
        p = Path(job.css.extra_css_file).expanduser()
        if not p.is_file():
            raise FileNotFoundError(f"extra_css_file not found: {p}")
        engine.append(("CSS file", f"/* --- extra_css_file: {p.name} --- */\n"
                       + p.read_text(encoding="utf-8")))
    if job.css.extra_css.strip():
        engine.append(("Inline CSS", "/* --- extra_css (user) --- */\n" + job.css.extra_css.strip()))
    return foundation, engine


def css_summary(job: Job, style: Style, geom: Geometry) -> list[tuple[str, str]]:
    """(variable, effective value) pairs for the GUI's live CSS inspector."""
    return [(name, value) for name, value, _source in css_variables(job, style, geom)]


def css_variables(job: Job, style: Style, geom: Geometry) -> list[tuple[str, str, str]]:
    """(name, effective value, source) for every CSS variable that can apply.

    ``source`` says where the value comes from, which is what makes a style that is
    *missing* a setting visible:

    ``setting``  the job/geometry computes it (page size, margins, body size, …)
    ``style``    the selected stylesheet declares it
    ``default``  nothing sets it — the shared base stylesheet's default applies

    The last group is the interesting one: those rows show what a style leaves to the
    foundation, so the GUI can print the default and mark it as such.
    """
    defaults = dict(base_vars())
    style_vars = dict(style.variables)
    computed = dict(override_vars(job, style, geom))
    rows: list[tuple[str, str, str]] = []
    for name in sorted(set(defaults) | set(style_vars) | set(computed)):
        if name in computed:
            value, source = computed[name], "setting"
        elif name in style_vars:
            value, source = style_vars[name], "style"
        else:
            value, source = defaults[name], "default"
        rows.append((name, str(value), source))
    return rows
