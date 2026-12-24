"""Serialisable, dry-run checked CSS doctor fixes."""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import replace

from .. import fields, geometry
from ..cssbuild import effective_vars
from ..styles import get_style

FIX_ACTIONS = ("set", "remove")


def proof_digest(job, style=None, geom=None) -> str:
    """Stable digest of the styling inputs a doctor fix would change.

    Includes the job JSON, the selected style definition and the effective CSS
    variable table. It is the cheap proof-level comparison the doctor uses before
    offering a fix (no renderer is started).
    """
    if style is None:
        style = get_style(job.css.style_id or None)
    if geom is None:
        geom = geometry.resolve(job, style)
    try:
        variables = effective_vars(job, style, geom)
    except (OSError, ValueError):
        variables = {}
    payload = {
        "job": json.loads(job.to_json()),
        "style": {"id": style.id, "text": style.text},
        "variables": dict(sorted(variables.items())),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def validate_fix(fix: dict | None) -> dict | None:
    """Return a normalised copy of a serialisable fix or None when malformed."""
    if not isinstance(fix, dict):
        return None
    action = str(fix.get("action", "") or "")
    key = str(fix.get("key", "") or "")
    if action not in FIX_ACTIONS or not key:
        return None
    result = {"action": action, "key": key}
    if action == "set":
        result["value"] = str(fix.get("value", "") or "")
    if fix.get("layer"):
        result["layer"] = str(fix["layer"])
    if fix.get("label"):
        result["label"] = str(fix["label"])
    return result


def _normalise_var(name: str) -> str:
    if name.startswith("css.var."):
        return "--" + name.split(".", 2)[2]
    return name if name.startswith("--") else f"--{name}"


def apply_fix(job, fix: dict, *, style=None, geom=None):
    """Apply a doctor fix to a copy of *job* and return the copy.

    ``set`` writes through ``fields.set_value`` (so CSS override/virtual keys behave
    like every other writer). ``remove`` either clears a CSS override or removes a
    variable from ``content.variables``/``css.variables`` when a layer is supplied.
    """
    fix = validate_fix(fix)
    if fix is None:
        raise ValueError("invalid fix action")
    updated = copy.deepcopy(job)
    key = fix["key"]
    if fix["action"] == "set":
        fields.set_value(updated, key, fix.get("value", ""))
        return updated
    layer = fix.get("layer", "")
    if layer == "content.variables":
        updated.content.variables.pop(_normalise_var(key), None)
    elif layer == "css.variables":
        updated.css.variables.pop(_normalise_var(key), None)
    else:
        fields.set_value(updated, key, "")
    return updated


def dry_run_fix(job, fix: dict, *, style=None, geom=None) -> dict:
    """Compare the proof digest before and after a fix without mutating *job*."""
    before = proof_digest(job, style, geom)
    updated = apply_fix(job, fix, style=style, geom=geom)
    after = proof_digest(updated, style, geom)
    return {"changed": before != after, "digest_before": before, "digest_after": after}


def checked_fix(job, finding, *, style=None, geom=None):
    """Drop a fix that is malformed or produces no proof change."""
    fix = validate_fix(getattr(finding, "fix", None))
    if fix is None:
        return replace(finding, fix=None) if getattr(finding, "fix", None) else finding
    try:
        result = dry_run_fix(job, fix, style=style, geom=geom)
    except (KeyError, TypeError, ValueError):
        return replace(finding, fix=None)
    if not result["changed"]:
        return replace(finding, fix=None)
    return replace(finding, fix=fix)

__all__ = [
    "FIX_ACTIONS", "apply_fix", "checked_fix", "dry_run_fix", "proof_digest",
    "validate_fix",
]
