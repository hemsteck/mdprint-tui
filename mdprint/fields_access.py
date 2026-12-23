"""Shared field accessors split from fields.py to keep the field table under budget."""
from __future__ import annotations

from . import provenance


def _tables():
    from . import fields
    return fields


def spec_default(key: str) -> str:
    """Return a scalar spec default, leaving virtual and job-level rows blank."""
    return _tables().REGISTRY.default(key)


def get_value(job, key: str, session=None):
    """Read a dotted job attribute, normalising the composite UI-only fields."""
    if key.startswith("css.var."):
        name = "--" + key.split(".", 2)[2]
        return (job.css.variables or {}).get(name, (job.content.variables or {}).get(name, ""))
    if key == "content.margin_mm":
        m = job.content.margins_mm
        return m[0] if m else None
    if key == "content.margins_explicit":
        m = job.content.margins_mm
        return "" if not m or len(set(m)) == 1 else ",".join(str(x) for x in m)
    if key == "content.scale_mode":
        if job.content.scale_override:
            return "manual"
        return "auto" if job.content.auto_scale else "none"
    if key == "sheet.pages_per_sheet_preview":
        if session is not None:
            return session.preview_pages
        return getattr(job, "_preview_pages", 8)     # a one-shot run has no sitting
    obj, attr = _container(job, key)
    return getattr(obj, attr)


def set_value(job, key: str, raw, session=None) -> None:
    """Write a dotted job attribute, parsing the way the field type demands."""
    f = _tables().FIELDS_BY_KEY.get(key)
    if key.startswith("css.var."):
        name = "--" + key.split(".", 2)[2]
        value = str(raw or "").strip()
        if value:
            job.css.variables[name] = value
        else:
            job.css.variables.pop(name, None)
        provenance.record_write(job, key, raw)
        return
    if key == "sheet.pages_per_sheet_preview":
        pages = int(raw or 8)
        if session is not None:
            session.note_pages(pages, "typed by hand")
        else:
            job.__dict__["_preview_pages"] = pages
        return
    if key == "content.scale_mode":
        if raw in ("manual", "manuell"):
            job.content.auto_scale = True
            if job.content.scale_override is None:
                job.content.scale_override = 1.0
        elif raw in ("none", "keine"):
            job.content.auto_scale = False
            job.content.scale_override = None
        else:
            job.content.auto_scale = True
            job.content.scale_override = None
        provenance.record_write(job, key, raw)
        return
    if key == "content.margin_mm":
        # a uniform margin is what the user asked for by moving *this* row: it sets all four,
        # even when the four are currently unequal.  (Guarding on "only if already uniform"
        # made the slider silently dead as soon as the four-value row had been used once.)
        val = _as_float(raw)
        job.content.margins_mm = None if val is None else [_tidy(val)] * 4
        provenance.record_write(job, key, raw)
        return
    if key == "content.margins_explicit":
        text = str(raw or "").strip()
        if not text:
            m = job.content.margins_mm
            if m and len(set(m)) > 1:
                job.content.margins_mm = [m[0]] * 4
            provenance.record_write(job, key, raw)
            return
        parts = [p for p in text.replace(";", ",").split(",") if p.strip()]
        vals = [_as_float(p) for p in parts]
        if all(v is not None for v in vals) and len(vals) in (1, 4):
            job.content.margins_mm = [_tidy(v) for v in vals] * (4 if len(vals) == 1 else 1)
        provenance.record_write(job, key, raw)
        return
    obj, attr = _container(job, key)
    kind = f.kind if f else "text"
    integral = kind == "int" or (kind == "slider" and f is not None and f.integral)
    if kind == "enum":
        text = "" if raw is None else str(raw).strip()
        if not text:
            return                   # a choice widget cannot be emptied: keep what is there
        value = text
    elif kind == "bool":
        value = bool(raw)
    elif integral:
        value = _as_int(raw)
    elif kind in ("float", "slider"):
        value = _as_float(raw)
    elif kind == "path":
        text = "" if raw is None else str(raw).strip()
        value = text
    else:
        value = "" if raw is None else str(raw)
    if value is None and key in _tables().NON_NULLABLE:
        # the field may not hold None (its spec default is a real number): an empty box
        # means "back to the default", not "break the next plan on int(None)"
        value = _tables().NON_NULLABLE[key]
    setattr(obj, attr, value)
    provenance.record_write(job, key, raw)


def get_locked_values(job, keys) -> dict:
    """Effective values of the given field keys.

    Used before a preset is applied: whatever the user pinned with the GUI's lock
    checkboxes (or ``mdprint locks --lock``) is read here and written back afterwards,
    so a preset can never silently overwrite a pinned value.
    """
    out: dict = {}
    for key in keys or ():
        if key in _tables().FIELDS_BY_KEY:
            out[key] = get_value(job, key)
    return out


def set_locked_values(job, values) -> list[str]:
    """Write pinned values back into a job; returns the keys that were restored."""
    restored: list[str] = []
    for key, value in (values or {}).items():
        if key not in _tables().FIELDS_BY_KEY:
            continue
        try:
            set_value(job, key, value)
            restored.append(key)
        except Exception:                    # a broken pin must not stop the load
            continue
    return sorted(restored)


def _container(job, key: str):
    """Resolve 'content.columns' → (job.content, 'columns'); bare keys → the job."""
    if "." not in key:
        return job, key
    head, attr = key.split(".", 1)
    obj = {"content": job.content, "sheet": job.sheet, "css": job.css}.get(head)
    return (obj if obj is not None else job), attr


def _as_int(raw):
    if raw is None or str(raw).strip() == "":
        return None
    return int(float(str(raw).replace(",", ".")))


def _as_float(raw):
    if raw is None or str(raw).strip() == "":
        return None
    return float(str(raw).replace(",", "."))


def _tidy(value: float):
    """A whole number stays an int: `[9, 10, 11, 12]` reads better in a preset than `.0`."""
    return int(value) if float(value).is_integer() else float(value)
