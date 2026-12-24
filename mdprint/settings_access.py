"""Typed access to job settings with structured validation.

`fields_access` remains the compatibility façade keyed by dotted strings; this
module adds the typed surface used by new code: `job.settings()` returns a
`Settings` accessor with `get`/`set`/typed getters and structured
`validate_setting()` results. Virtual keys (margins, scale mode, CSS variables,
preview page count) stay handled in one place by delegating to `fields_access`.
"""
from __future__ import annotations

from . import fields, provenance
from .validation import ValidationIssue, parse_entry


class SettingValueError(ValueError):
    """A setting write was refused; carries the structured ``ValidationIssue``."""

    def __init__(self, issue: ValidationIssue):
        self.issue = issue
        super().__init__(issue.message)


def validate_setting(key: str, raw) -> list[ValidationIssue]:
    """Validate one raw form value against the registry row without writing it."""
    token = fields.FIELDS_BY_KEY.get(key)
    if token is None:
        return [ValidationIssue(
            "setting.unknown", "error", f"{key}: unknown setting", key,
            "Try `mdprint settings` for the available keys.",
        )]
    hint = token.help or ""
    try:
        parsed = parse_entry(token, raw)
    except ValueError as exc:
        return [ValidationIssue("setting.invalid", "error", str(exc), key, hint)]
    message = token.validate(parsed)
    if message:
        return [ValidationIssue("setting.invalid", "error", message, key, hint)]
    return []


def typed_value(job, key: str, session=None):
    """Read a setting and coerce it according to its token kind."""
    value = fields.get_value(job, key, session)
    token = fields.FIELDS_BY_KEY.get(key)
    if token is None or value is None or value == "":
        return value
    kind = str(token.kind)
    if kind == "bool":
        return bool(value)
    integral = kind == "int" or (kind == "slider" and bool(token.integral))
    try:
        if integral:
            number = float(value)
            return int(number)
        if kind in ("float", "slider"):
            return float(value)
    except (TypeError, ValueError):
        return value
    if kind in ("enum", "path", "text", "color", "multiline"):
        return str(value)
    return value


class Settings:
    """Typed view over one job's settings (plus an optional sitting for preview pages)."""

    def __init__(self, job, session=None):
        self.job = job
        self.session = session

    def get(self, key: str):
        """Effective value as stored on the job (virtual rows handled by the façade)."""
        return fields.get_value(self.job, key, self.session)

    def typed(self, key: str):
        """Effective value converted to the token's Python type."""
        return typed_value(self.job, key, self.session)

    def get_bool(self, key: str) -> bool:
        return bool(self.get(key))

    def get_int(self, key: str) -> int | None:
        value = self.get(key)
        if value is None or value == "":
            return None
        return int(float(value))

    def get_float(self, key: str) -> float | None:
        value = self.get(key)
        if value is None or value == "":
            return None
        return float(value)

    def get_str(self, key: str) -> str:
        value = self.get(key)
        return "" if value is None else str(value)

    def validate(self, key: str, raw) -> list[ValidationIssue]:
        return validate_setting(key, raw)

    def set(self, key: str, raw):
        """Validate and write a value; raises ``SettingValueError`` with the issue."""
        issues = validate_setting(key, raw)
        if issues:
            raise SettingValueError(issues[0])
        token = fields.FIELDS_BY_KEY[key]
        value = parse_entry(token, raw)
        fields.set_value(self.job, key, value, self.session)
        return typed_value(self.job, key, self.session)

    def set_bool(self, key: str, value: bool) -> bool:
        return bool(self.set(key, bool(value)))

    def set_int(self, key: str, value: int) -> int | None:
        result = self.set(key, int(value))
        return None if result in (None, "") else int(result)

    def set_float(self, key: str, value: float) -> float | None:
        result = self.set(key, float(value))
        return None if result in (None, "") else float(result)

    def set_str(self, key: str, value: str) -> str:
        return str(self.set(key, value))

    def source(self, key: str) -> str:
        """``explicit`` / ``preset`` / ``default`` for a setting."""
        return provenance.source(self.job, key)

    def provenance_timeline(self) -> dict[str, list[str]]:
        """Per-setting history from saved jobs (``setting_sources``)."""
        return {key: list(lines) for key, lines in (self.job.setting_sources or {}).items()}
