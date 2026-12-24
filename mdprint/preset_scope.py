"""One ownership rule for serialization, composition, pins and change previews."""
from __future__ import annotations

from dataclasses import dataclass

from . import provenance
from .spec import PRESET_KINDS, Job

# Storage paths are deliberately independent of the GUI's tab arrangement.
_LAYOUT = frozenset("""
paper orientation duplex flip sheet_margin_mm rows cols pages_per_sheet label_count label_start_slot label_fill
trim_width_mm trim_height_mm fit
gap_mm paper_thickness_mm creep_mm bleed_mm crop_marks signature_pages equal_signatures pad_to_even
guides marks cover_page auto_rotate guides_overlay
""".split())
_DECORATION = frozenset("""
page_numbers page_labels page_offset watermark running_head running_head_position
running_head_rule
""".split())
_JOB_PATHS = {"content.vault_dir", "css.style_dir", "css.font_dir", "css.extra_css_file"}
_ALIASES = {
    "content.margin_mm": ("content.margins_mm",),
    "content.margins_explicit": ("content.margins_mm",),
    "content.scale_mode": ("content.auto_scale", "content.scale_override"),
}
STYLE_MODULES = {
    "tables": ("Tables", ("Tables",)),
    "code": ("Code", ("Code",)),
    "blocks": ("Blocks and figures", ("Paragraphs", "Lists", "Quotes & figures")),
    "type": ("Typography", ("Body text", "Headings", "Colour")),
    "page": ("Reading layout", ("Layout", "Scaling")),
}
_BLOCK_KEEPS = frozenset({"content.keep_figures_together", "content.keep_quotes_together",
                          "content.keep_lists_together"})
#: CSS recipe fields: the CSS preset kind owns overrides, variable maps and inline rules.
CSS_PRESET_KEYS = frozenset({
    "css.extra_css", "css.extra_css_file", "css.variables",
    "css.disable_base_css", "css.disable_style_css",
})

#: Variable-group presets ("varsets"): five semantic groups that save/apply only
#: their own CSS variables through the CSS preset kind.
VARIABLE_GROUPS = {
    "ink": ("Ink & paper", ("ink",)),
    "type": ("Type", ("type",)),
    "rhythm": ("Rhythm", ("rhythm",)),
    "tables": ("Tables", ("tables",)),
    "code": ("Code", ("code",)),
}


def group_keys(group: str) -> frozenset[str]:
    """CSS variable names owned by one variable group."""
    from .style_registry import TOKEN_ROLES

    if group not in VARIABLE_GROUPS:
        raise ValueError(f"Unknown variable group {group!r}")
    semantic = set(VARIABLE_GROUPS[group][1])
    return frozenset(name for meta in TOKEN_ROLES.values()
                     if meta.group in semantic for name in meta.variables)


def group_label(group: str) -> str:
    return VARIABLE_GROUPS.get(group, ("", ()))[0]


def module_keys(module: str) -> frozenset[str]:
    from .fields import FIELDS

    if module not in STYLE_MODULES:
        raise ValueError(f"Unknown style module {module!r}")
    tabs = STYLE_MODULES[module][1]
    keys = frozenset(
        key for field in FIELDS if field.tab in tabs and field.group == "format"
        for key in _ALIASES.get(field.key, (field.key,))
    )
    keys = keys | {"css.module_css"}
    if module == "blocks":
        return keys | _BLOCK_KEEPS
    return keys - _BLOCK_KEEPS


def owner(key: str) -> str:
    if key in _JOB_PATHS:
        return "job"
    if key == "mode":
        return "output"
    if key == "style_id" or key.startswith(("content.", "css.")):
        return "format"
    if key.startswith("sheet."):
        attr = key.split(".", 1)[1]
        if attr in _LAYOUT:
            return "output"
        if attr in _DECORATION:
            return "format"
    return "job"


def entries(data: dict):
    for name, value in data.items():
        if name in ("sheet", "content", "css"):
            for attr, item in (value or {}).items():
                yield f"{name}.{attr}", item
        else:
            yield name, value


def project(job: Job, kind: str, *, module: str = "", group: str = "") -> dict:
    """Return a sparse recipe. A working Job always has defaults for both groups."""
    if kind not in PRESET_KINDS:
        raise ValueError("Choose imposition or style")
    supplied = getattr(job, "_preset_fields", None)
    module = module or getattr(job, "_style_module", "")
    group = group or getattr(job, "_preset_group", "")
    if group and kind != "css":
        raise ValueError("A variable group preset must be a CSS preset.")
    data: dict = {}
    if kind == "css":
        if group:
            if group not in VARIABLE_GROUPS:
                raise ValueError(f"Unknown variable group {group!r}")
            keys = group_keys(group)
            from . import cssbuild, geometry
            from .styles import get_style

            style = get_style(job.effective_style_id(), job.css.style_dir or None)
            geom = geometry.resolve(job, style)
            values = cssbuild.effective_vars(job, style, geom)
            selected = {name: str(values[name]) for name in values if name in keys}
            if not selected:
                raise ValueError(f"The {group_label(group)} variable group contains no settings.")
            return {"css": {"variables": selected}}
        for key, value in entries(job.to_dict()):
            if key in CSS_PRESET_KEYS and (supplied is None or key in supplied):
                section, dot, attr = key.partition(".")
                if dot:
                    data.setdefault(section, {})[attr] = value
                else:
                    data[key] = value
        return data
    if module:
        if kind != "format":
            raise ValueError("A style module must be a format preset.")
        allowed = module_keys(module)
        supplied = allowed if supplied is None else supplied & allowed
    for key, value in entries(job.to_dict()):
        if owner(key) == kind and (supplied is None or key in supplied):
            if module and key == "css.module_css":
                if module not in value:
                    continue
                value = {module: value[module]}
            section, dot, attr = key.partition(".")
            if dot:
                data.setdefault(section, {})[attr] = value
            else:
                data[key] = value
    return data


@dataclass(frozen=True)
class Change:
    key: str
    before: object
    after: object
    pinned: bool


def _pinned_variables(locks) -> set[str]:
    from . import fields as F

    pinned: set[str] = set()
    for key in locks or ():
        text = str(key)
        if text.startswith("css.var."):
            pinned.add("--" + text.split(".", 2)[2])
            continue
        field = F.FIELDS_BY_KEY.get(text)
        if field is not None:
            pinned.update(field.variables)
        elif text.startswith("--"):
            pinned.add(text)
    return pinned


def _compose_variables(job: Job, source: Job, group: str, locks=(), trace=None):
    """Apply only one variable group's sparse CSS map, preserving explicit/pinned values."""
    import copy

    from . import fields as F
    from . import provenance

    sparse = project(source, "css", group=group).get("css", {}).get("variables", {})
    pinned = _pinned_variables(locks)
    updated = copy.deepcopy(job)
    current = dict(updated.css.variables or {})
    before_provenance = dict(getattr(updated, "field_provenance", {}) or {})
    changes: list[Change] = []
    applied_keys: set[str] = set()
    for name, value in sparse.items():
        name = str(name)
        owner_field = F.field_for_var(name)
        owner_key = owner_field.key if owner_field is not None else ""
        explicit = bool(owner_key and provenance.source(updated, owner_key) == provenance.EXPLICIT)
        pinned_key = name in pinned or (owner_key in set(locks or ()))
        before = current.get(name, "")
        change = Change(f"css.var.{name.lstrip('-')}", before, value, bool(pinned_key))
        if trace is not None:
            trace.append(change)
        if explicit or pinned_key:
            continue
        if before != value:
            changes.append(change)
            current[name] = str(value)
            if owner_key:
                applied_keys.add(owner_key)
    updated.css.variables = current
    new_provenance = {key: origin for key, origin in before_provenance.items()
                      if key not in applied_keys}
    for key in applied_keys:
        new_provenance[key] = provenance.PRESET
    updated.field_provenance = new_provenance
    return updated, changes


def compose(job: Job, source: Job, kind: str, locks=(), *, trace=None) -> tuple[Job, list[Change]]:
    """Preview and Apply use exactly the same transaction, including unopened tabs."""
    group = getattr(source, "_preset_group", "")
    if kind == "css" and group:
        return _compose_variables(job, source, group, locks, trace)
    pinned = {path for k in locks for path in _ALIASES.get(k, (k,))}
    data = job.to_dict()
    before_provenance = dict(getattr(job, "field_provenance", {}) or {})
    applied: set[str] = set()
    changes = []
    for key, value in entries(project(source, kind)):
        section, dot, attr = key.partition(".")
        target = data[section] if dot else data
        field = attr or section
        if key == "css.module_css" and getattr(source, "_style_module", ""):
            value = {**target[field], **value}
        assignment = Change(key, target[field], value, key in pinned)
        if trace is not None:
            trace.append(assignment)
        if target[field] != value:
            changes.append(assignment)
            if key not in pinned:
                target[field] = value
                applied.add(key)
    new_job = Job.from_dict(data)
    new_provenance = {key: origin for key, origin in before_provenance.items()
                      if key not in applied}
    for key in applied:
        new_provenance[key] = provenance.PRESET
    new_job.field_provenance = new_provenance
    return new_job, changes
