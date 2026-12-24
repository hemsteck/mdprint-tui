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


def project(job: Job, kind: str, *, module: str = "") -> dict:
    """Return a sparse recipe. A working Job always has defaults for both groups."""
    if kind not in PRESET_KINDS:
        raise ValueError("Choose imposition or style")
    supplied = getattr(job, "_preset_fields", None)
    module = module or getattr(job, "_style_module", "")
    data: dict = {}
    if kind == "css":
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


def compose(job: Job, source: Job, kind: str, locks=(), *, trace=None) -> tuple[Job, list[Change]]:
    """Preview and Apply use exactly the same transaction, including unopened tabs."""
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
