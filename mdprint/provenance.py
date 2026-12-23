"""Runtime provenance: did a setting come from a default, a preset or an explicit write?

Job JSON stays exactly as before because ``field_provenance`` is excluded from
``Job.to_dict``.  Values loaded from old jobs or set directly with ``setattr`` fall
back to a value-vs-spec-default check, so callers outside ``set_value`` keep working.
"""
from __future__ import annotations

DEFAULT = "default"
PRESET = "preset"
EXPLICIT = "explicit"

#: Virtual form keys map to the real spec path(s) they write.
ALIASES: dict[str, tuple[str, ...]] = {
    "content.margin_mm": ("content.margins_mm",),
    "content.margins_explicit": ("content.margins_mm",),
    "content.scale_mode": ("content.auto_scale", "content.scale_override"),
}


def _table(job, create: bool = False) -> dict[str, str]:
    table = getattr(job, "field_provenance", None)
    if not isinstance(table, dict):
        table = {}
        if create:
            try:
                job.field_provenance = table
            except Exception:
                return {}
    return table


def mark(job, key: str, source: str = EXPLICIT) -> None:
    """Record that *key* was supplied by an explicit write or a preset."""
    if source not in (PRESET, EXPLICIT):
        source = EXPLICIT
    _table(job, create=True)[key] = source


def clear(job, key: str) -> None:
    """Forget *key*’s origin (an empty field means the style/default decides)."""
    _table(job).pop(key, None)


def record_write(job, key: str, raw) -> None:
    """Mark a value written through ``fields.set_value`` as explicit, or clear it."""
    targets = ALIASES.get(key, (key,))
    empty = raw is None or (isinstance(raw, str) and not raw.strip())
    for target in targets:
        if empty:
            clear(job, target)
        else:
            mark(job, target, EXPLICIT)


def copy_from(target, source_job) -> None:
    """Copy provenance when a job is cloned for a worker or capture."""
    table = _table(source_job)
    if table:
        target.field_provenance = dict(table)


def source(job, key: str) -> str:
    """Return ``explicit`` / ``preset`` / ``default`` for *key*.

    The runtime map wins.  A job loaded from JSON or mutated with ``setattr`` has no
    map; there, a value different from the spec default is treated as explicit.
    """
    table = _table(job)
    if key in table:
        return table[key]
    for alias in ALIASES.get(key, ()):          # accept the real key for a virtual form row
        if alias in table:
            return table[alias]
    try:
        from . import fields
        token = fields.FIELDS_BY_KEY.get(key)
        if token is None:
            return DEFAULT
        value = fields.get_value(job, key)
        default = fields.spec_default(key)
    except Exception:
        return DEFAULT
    if value not in (None, "") and str(value) != str(default):
        return EXPLICIT
    return DEFAULT


def is_default(job, key: str) -> bool:
    return source(job, key) == DEFAULT
