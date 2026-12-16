"""Validate and apply setting overrides from command arguments and HTTP queries."""
from __future__ import annotations

import math

from . import fields


def parse_value(field, raw: str, item: str):
    """One `--set` value, coerced by the field's own declared kind.

    The field table is the single source of truth for what a setting accepts, so the CLI
    cannot drift away from the GUI: an enum is checked against its choices, a number is
    parsed as a number, and an empty value clears a nullable numeric field (which is how
    "let the stylesheet decide" is spelled).
    """
    kind = str(field.kind)
    text = raw.strip()
    if kind == "bool":
        return text.lower() not in ("0", "false", "no", "off", "")
    if text == "" and kind in ("int", "float", "slider"):
        return None
    if kind in ("int", "float", "slider"):
        integral = kind == "int" or field.integral
        try:
            value = float(text)
            if not math.isfinite(value):
                raise ValueError
        except ValueError:
            expected = "a whole number" if integral else "a number"
            raise ValueError(f"--set {item}: {expected} was expected, got '{raw}'") from None
        return int(value) if integral else value
    if field.key == "content.margins_explicit" and text:
        parts = text.replace(";", ",").split(",")
        try:
            if len(parts) not in (1, 4) or not all(math.isfinite(float(p)) for p in parts):
                raise ValueError
        except ValueError:
            raise ValueError(f"--set {item}: expected one or four numeric margins") from None
    if kind == "enum" and field.choices and text not in field.choices:
        raise ValueError(f"--set {item}: '{raw}' is not one of {' | '.join(field.choices)}")
    return raw


def apply_sets(job, pairs, session=None) -> None:
    """Validate the requested settings before updating the job and preview session."""
    updates = []
    for item in pairs or []:
        if "=" not in str(item):
            raise ValueError(f"--set {item}: expected KEY=VALUE, e.g. content.columns=2")
        key, raw = str(item).split("=", 1)
        key = key.strip()
        field = fields.FIELDS_BY_KEY.get(key)
        if field is None:
            near = [name for name in fields.FIELDS_BY_KEY if key.lower() in name.lower()][:4]
            if not near:
                # a substring match misses a transposed typo ("table_rulez"), which is exactly
                # the kind that a suggestion is worth having for
                import difflib
                near = difflib.get_close_matches(key, list(fields.FIELDS_BY_KEY), n=4, cutoff=0.65)
            hint = f" — did you mean {', '.join(near)}?" if near else \
                " (mdprint settings lists every setting)"
            raise ValueError(f"--set {item}: no such setting{hint}")
        updates.append((key, parse_value(field, raw.strip(), item)))
    for key, value in updates:
        fields.set_value(job, key, value, session)
