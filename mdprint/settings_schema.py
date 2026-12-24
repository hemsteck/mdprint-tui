"""Generated JSON Schema, registry hashes and constraint packs for M01.

Everything here derives from ``tokens.REGISTRY`` (plus the dataclass fallback for
job-level fields that are not settings rows), so docs, shells and editors can use
one machine-readable description of a job.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
from typing import Any

from . import fields
from .job_migrations import JOB_SCHEMA_VERSION
from .tokens import TOKEN_VERSION
from .validation import ValidationIssue

_JSON_BASE = "https://json-schema.org/draft/2020-12/schema"


def registry_hash() -> str:
    """Stable SHA-256 over every token's metadata (labels, kinds, ranges, variables)."""
    rows = []
    for token in sorted(fields.REGISTRY.all(), key=lambda item: item.key):
        rows.append({
            "key": token.key,
            "label": token.label,
            "kind": token.kind,
            "choices": list(token.choices),
            "lo": token.lo,
            "hi": token.hi,
            "step": token.step,
            "default": token.default,
            "spec_default": token.spec_default,
            "unit": token.unit,
            "integral": bool(token.integral),
            "variables": list(token.variables),
            "tab": token.tab,
            "group": token.group,
            "style_group": token.style_group,
            "role": token.style_role,
            "help": token.help,
        })
    payload = {"token_version": TOKEN_VERSION, "schema_version": JOB_SCHEMA_VERSION, "tokens": rows}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def registry_metadata() -> dict:
    """Small machine-readable summary used by cache/provenance and `mdprint schema`."""
    return {
        "registry_hash": registry_hash(),
        "token_version": TOKEN_VERSION,
        "schema_version": JOB_SCHEMA_VERSION,
        "token_count": len(fields.REGISTRY.all()),
        "job_schema": f"{_JSON_BASE}#",
    }


def _json_type_for(token) -> str:
    kind = str(token.kind)
    if kind == "bool":
        return "boolean"
    if kind == "int" or (kind == "slider" and bool(token.integral)):
        return "integer"
    if kind in ("float", "slider"):
        return "number"
    return "string"


def _default_value(token):
    raw = str(token.spec_default or "").strip()
    if raw == "":
        return None
    kind = str(token.kind)
    try:
        if kind == "bool":
            return raw.lower() in ("true", "1", "yes", "on")
        if kind == "int" or (kind == "slider" and bool(token.integral)):
            return int(float(raw))
        if kind in ("float", "slider"):
            return float(raw)
    except ValueError:
        return None
    return raw


def _token_schema(token) -> dict:
    schema: dict[str, Any] = {
        "title": token.label,
        "type": _json_type_for(token),
        "x-mdprint-kind": token.kind,
        "x-mdprint-section": token.tab,
        "x-mdprint-group": token.group,
    }
    if getattr(token, "style_group", ""):
        schema["x-mdprint-style-group"] = token.style_group
    if getattr(token, "style_role", ""):
        schema["x-mdprint-role"] = token.style_role
    if token.help:
        schema["description"] = token.help
    if token.unit:
        schema["x-mdprint-unit"] = token.unit
    if token.variables:
        schema["x-mdprint-css-variables"] = list(token.variables)
    if token.choices:
        schema["enum"] = list(token.choices)
    if token.kind == "slider":
        schema["minimum"] = float(token.lo)
        schema["maximum"] = float(token.hi)
        schema["x-mdprint-step"] = float(token.step)
    default = _default_value(token)
    if default is None and token.kind not in ("bool",):
        schema["type"] = [schema["type"], "null"]
    elif default is not None:
        schema["default"] = default
    if token.kind == "bool":
        schema["default"] = bool(default) if default is not None else False
    return schema


def _fallback_schema(value) -> dict:
    if isinstance(value, bool):
        return {"type": "boolean", "default": value}
    if isinstance(value, int):
        return {"type": "integer", "default": value}
    if isinstance(value, float):
        return {"type": "number", "default": value}
    if isinstance(value, list):
        return {"type": "array", "default": value}
    if isinstance(value, dict):
        return {"type": "object", "default": value}
    if value is None:
        return {"type": ["string", "null"]}
    return {"type": "string", "default": value}


def _section_schema(section: str, spec_type) -> dict:
    properties: dict[str, Any] = {}
    for dataclass_field in dataclasses.fields(spec_type):
        if dataclass_field.name in ("field_provenance",):
            continue
        key = f"{section}.{dataclass_field.name}"
        token = fields.FIELDS_BY_KEY.get(key)
        if token is not None:
            properties[dataclass_field.name] = _token_schema(token)
        else:
            default = dataclass_field.default
            if default is dataclasses.MISSING:
                default = None
            properties[dataclass_field.name] = _fallback_schema(default)
    # Settings tokens declared in this section but not dataclass fields (virtual rows or css.var rows)
    for token in fields.FIELDS:
        if not token.key.startswith(section + "."):
            continue
        attr = token.key.split(".", 1)[1]
        if attr not in properties and not attr.startswith("var."):
            properties[attr] = _token_schema(token)
    return {"type": "object", "properties": properties, "additionalProperties": True}


def job_json_schema() -> dict:
    """JSON Schema (draft 2020-12) describing a saved mdprint job JSON document."""
    from .spec import MODES, ContentSpec, CssSpec, Job, SheetSpec

    properties: dict[str, Any] = {}
    tokens_by_top = {}
    for token in fields.FIELDS:
        if "." not in token.key:
            tokens_by_top[token.key] = token
    for item in dataclasses.fields(Job):
        if item.name in ("field_provenance",):
            continue
        if item.name in ("content", "sheet", "css"):
            continue
        if item.name in tokens_by_top:
            properties[item.name] = _token_schema(tokens_by_top[item.name])
        elif item.name == "schema_version":
            properties[item.name] = {"type": "integer", "const": JOB_SCHEMA_VERSION,
                                     "default": JOB_SCHEMA_VERSION}
        elif item.name == "mode":
            properties[item.name] = {"type": "string", "enum": list(MODES), "default": "booklet"}
        elif item.name == "renderer":
            properties[item.name] = {"type": "string", "enum": ["auto", "vivliostyle", "chromium",
                                                                "weasyprint"], "default": "auto"}
        elif item.name == "style_id":
            properties[item.name] = {"type": "string", "default": ""}
        elif item.name == "inputs":
            properties[item.name] = {"type": "array", "items": {"type": "string"}, "default": []}
        elif item.name == "setting_sources":
            properties[item.name] = {"type": "object", "additionalProperties": {
                "type": "array", "items": {"type": "string"}}, "default": {}}
        elif item.name == "block_layouts":
            properties[item.name] = {"type": "object", "additionalProperties": {"type": "object"},
                                     "default": {}}
        else:
            default = item.default if item.default is not dataclasses.MISSING else None
            properties[item.name] = _fallback_schema(default)
    properties["content"] = _section_schema("content", ContentSpec)
    properties["sheet"] = _section_schema("sheet", SheetSpec)
    properties["css"] = _section_schema("css", CssSpec)
    return {
        "$schema": _JSON_BASE,
        "title": "mdprint job",
        "description": "A saved mdprint-tui job document (JSON). Generated from the token registry.",
        "type": "object",
        "properties": properties,
        "additionalProperties": True,
        "x-mdprint-schema-version": JOB_SCHEMA_VERSION,
        "x-mdprint-token-version": TOKEN_VERSION,
        "x-mdprint-registry-hash": registry_hash(),
    }


def settings_schema() -> dict:
    """Flat schema map keyed by setting key (for shells/editors)."""
    return {token.key: _token_schema(token) for token in fields.FIELDS}


# Constraint packs: small, data-driven cross-field policies beyond the hard invariants.
CONSTRAINT_PACKS: dict[str, dict] = {
    "a7-card": {
        "description": "A7 card-sized print set with a legible type floor.",
        "rules": [
            {"code": "pack.a7-card.paper", "key": "sheet.paper", "allowed": ["A7"],
             "message": "The a7-card pack expects A7 paper."},
            {"code": "pack.a7-card.body",
             "key": "content.body_size_pt", "min": 6.0,
             "message": "The a7-card pack needs a body type size of at least 6 pt."},
            {"code": "pack.a7-card.columns", "key": "content.columns", "max": 4,
             "message": "The a7-card pack allows at most 4 text columns."},
        ],
    },
    "a4-dense": {
        "description": "Dense A4 packet: up to 4 columns, a 6.5 pt floor and bounded bleed.",
        "rules": [
            {"code": "pack.a4-dense.paper", "key": "sheet.paper", "allowed": ["A4"],
             "message": "The a4-dense pack expects A4 paper."},
            {"code": "pack.a4-dense.body",
             "key": "content.body_size_pt", "min": 6.5,
             "message": "The a4-dense pack needs a body type size of at least 6.5 pt."},
            {"code": "pack.a4-dense.columns", "key": "content.columns", "max": 4,
             "message": "The a4-dense pack allows at most 4 text columns."},
            {"code": "pack.a4-dense.bleed", "key": "sheet.bleed_mm", "max": 5.0,
             "message": "The a4-dense pack allows at most 5 mm bleed."},
        ],
    },
    "print-safe": {
        "description": "Conservative floor for general print jobs.",
        "rules": [
            {"code": "pack.print-safe.body",
             "key": "content.body_size_pt", "min": 6.5,
             "message": "The print-safe pack needs a body type size of at least 6.5 pt."},
            {"code": "pack.print-safe.bleed", "key": "sheet.bleed_mm", "max": 5.0,
             "message": "The print-safe pack allows at most 5 mm bleed."},
        ],
    },
}


def constraint_pack_issues(job, pack: str = "print-safe") -> list[ValidationIssue]:
    """Evaluate a named constraint pack against a job; warnings, not hard errors."""
    if pack not in CONSTRAINT_PACKS:
        raise KeyError(f"unknown constraint pack {pack!r}: {', '.join(sorted(CONSTRAINT_PACKS))}")
    from . import settings_access

    issues: list[ValidationIssue] = []
    accessor = settings_access.Settings(job)
    for rule in CONSTRAINT_PACKS[pack]["rules"]:
        key = rule["key"]
        value = accessor.get(key)
        if value in (None, ""):
            continue
        if "allowed" in rule and str(value) not in rule["allowed"]:
            issues.append(ValidationIssue(rule["code"], "warning", rule["message"], key,
                                          f"Allowed: {', '.join(rule['allowed'])}."))
            continue
        numeric = None
        if "min" in rule or "max" in rule:
            try:
                numeric = float(value)
            except (TypeError, ValueError):
                continue
        if "min" in rule and numeric is not None and numeric < float(rule["min"]):
            issues.append(ValidationIssue(rule["code"], "warning", rule["message"], key,
                                          f"Minimum: {rule['min']}."))
        elif "max" in rule and numeric is not None and numeric > float(rule["max"]):
            issues.append(ValidationIssue(rule["code"], "warning", rule["message"], key,
                                          f"Maximum: {rule['max']}."))
    return issues


def check_constraint_pack(job, pack: str = "print-safe") -> list[ValidationIssue]:
    """Compatibility alias for :func:`constraint_pack_issues`."""
    return constraint_pack_issues(job, pack)
