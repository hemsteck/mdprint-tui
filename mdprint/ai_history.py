"""AI style history and candidate/report helpers extracted from ai_styles.py."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from . import fields, preset_scope, presets
from .spec import Job

HISTORY_LIMIT = 20


def history_path() -> Path:
    """Where AI style generation history is stored (never contains API keys)."""
    env = os.environ.get("MDPRINT_AI_HISTORY")
    if env:
        return Path(env).expanduser()
    return presets.store_path().parent / "ai-style-history.json"


def _history_entry(result: dict) -> dict:
    return {
        "timestamp": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "name": str(result.get("name") or "AI style"),
        "description": str(result.get("description") or ""),
        "rationale": str(result.get("rationale") or ""),
        "request": str(result.get("request") or ""),
        "settings": dict(result.get("settings") or {}),
        "module": str(result.get("module") or ""),
        "warnings": list(result.get("warnings") or []),
        "model": str(result.get("model") or ""),
        "base_url": str(result.get("base_url") or ""),
        "candidate": result.get("candidate"),
        "feedback": str(result.get("feedback") or ""),
        "revision": int(result.get("revision", 0) or 0),
    }


def load_history(path: str | Path | None = None) -> list[dict]:
    """Saved generations, newest first.  Unreadable files read as empty."""
    target = Path(path).expanduser() if path else history_path()
    if not target.is_file():
        return []
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    items = raw.get("entries") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        return []
    return [dict(item) for item in items if isinstance(item, dict)][:HISTORY_LIMIT]


def record_history(result: dict, path: str | Path | None = None) -> dict:
    """Prepend a generated result to the bounded history file and return the entry."""
    target = Path(path).expanduser() if path else history_path()
    entry = _history_entry(result)
    entries = [entry, *load_history(target)][:HISTORY_LIMIT]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"version": 1, "entries": entries}, indent=2,
                                 ensure_ascii=False) + "\n", encoding="utf-8")
    return entry


def restore_history_entry(entry: dict) -> dict:
    """Turn a history entry back into a generation result with a Job to save/refine."""
    from . import ai_styles as _ai

    settings = dict(entry.get("settings") or {})
    module = str(entry.get("module") or "")
    if module:
        job, applied, warnings = _ai.apply_ai_module_settings(presets.default_job(), module, settings)
    else:
        job, applied, warnings = _ai.apply_ai_settings(presets.default_job(), settings)
    return {
        "name": str(entry.get("name") or "AI style"),
        "description": str(entry.get("description") or ""),
        "rationale": str(entry.get("rationale") or ""),
        "request": str(entry.get("request") or ""),
        "feedback": str(entry.get("feedback") or ""),
        "revision": int(entry.get("revision", 0) or 0),
        "settings": applied,
        "warnings": [*(entry.get("warnings") or []), *warnings],
        "job": job,
        "module": module,
        "model": str(entry.get("model") or ""),
        "base_url": str(entry.get("base_url") or ""),
    }


MAX_CANDIDATES = 4


CANDIDATE_COUNT = 3


def generate_style_candidates(description: str, count: int = CANDIDATE_COUNT, *,
                              base_job: Job | None = None, base_url: str = "",
                              model: str = "", api_key: str = "",
                              opener=None, timeout: int = 90) -> list[dict]:
    """Generate distinct style proposals for one look brief (three by default)."""
    from . import ai_styles as _ai

    count = max(CANDIDATE_COUNT, min(int(count), MAX_CANDIDATES))
    original = str(description or "").strip()
    candidates = []
    for index in range(count):
        brief = original
        if index > 0:
            brief = (f"{original}\nFor this alternative #{index + 1}, choose a clearly "
                     "different typographic and layout direction while still matching the brief.")
        result = _ai.generate_style_preset(
            brief, base_job=base_job, base_url=base_url, model=model,
            api_key=api_key, opener=opener, timeout=timeout)
        result["request"] = original
        result["candidate"] = index + 1
        candidates.append(result)
    return candidates


def comparison_rows(candidates: list[dict]) -> list[dict]:
    """Setting-by-setting comparison table for two or more generated candidates."""
    keys = sorted({key for candidate in candidates
                   for key in (candidate.get("settings") or {})})
    rows = []
    for key in keys:
        field = fields.FIELDS_BY_KEY.get(key)
        label = field.label if field else key
        values = []
        for candidate in candidates:
            value = (candidate.get("settings") or {}).get(key)
            values.append(str(value) if value is not None else "—")
        rows.append({"key": key, "label": label, "values": values,
                     "differs": len(set(values)) > 1})
    return rows


def describe_candidates(candidates: list[dict]) -> str:
    """Side-by-side text comparison of candidate proposals."""
    lines = []
    for index, candidate in enumerate(candidates, start=1):
        lines.append(f"Candidate {index}: {candidate.get('name', 'AI style')} — "
                     f"{candidate.get('description', '')}".rstrip(" —"))
        if candidate.get("rationale"):
            lines.append(f"  Why: {candidate['rationale']}")
    rows = comparison_rows(candidates)
    if rows:
        lines.append("")
        lines.append("Comparison (values marked * differ):")
        for row in rows:
            marker = "*" if row["differs"] else " "
            values = " | ".join(f"{index + 1}: {value}"
                                for index, value in enumerate(row["values"]))
            lines.append(f"  {marker} {row['label']} ({row['key']}): {values}")
    return "\n".join(lines)


def describe_result(result: dict) -> str:
    """Human-readable preview of an AI-generated style before saving."""
    lines = [f"Name: {result.get('name', '')}", f"Description: {result.get('description', '')}"]
    if result.get("module"):
        label = preset_scope.STYLE_MODULES.get(result["module"], (result["module"], ()))[0]
        lines.append(f"Module: {label} ({result['module']})")
    if result.get("feedback"):
        lines.append(f"Refinement {result.get('revision', 1)}: {result['feedback']}")
    if result.get("rationale"):
        lines.append(f"Why: {result['rationale']}")
    settings = result.get("settings", {})
    lines.append(f"\n{len(settings)} style settings:")
    for key in sorted(settings):
        field = fields.FIELDS_BY_KEY.get(key)
        label = field.label if field else key
        lines.append(f"  {label} ({key}) = {settings[key]}")
    warnings = result.get("warnings") or []
    if warnings:
        lines.append("\nNotes:")
        lines.extend(f"  - {warning}" for warning in warnings)
    if result.get("model"):
        lines.append(f"\nModel: {result['model']}")
    return "\n".join(lines)
