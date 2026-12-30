"""Item 107: configurable preflight rule packs with plain explanations, fixes and SARIF."""

from __future__ import annotations

import json
from pathlib import Path

from . import preflight

BUILTIN_PACKS = {
    "office": {
        "name": "office",
        "label": "Office / in-house",
        "base_profile": "office",
        "rules": {},
    },
    "print-shop": {
        "name": "print-shop",
        "label": "Print shop handoff",
        "base_profile": "print-shop",
        "rules": {},
    },
    "proof": {"name": "proof", "label": "Proof only", "base_profile": "proof", "rules": {}},
}

RULE_EXPLANATIONS = {
    "font.not-embedded": "A font used in the PDF is not embedded, so a print shop may substitute a different typeface.",
    "font.standard-14": "A PDF base-14 font is not embedded; many print shops reject files without embedded fonts.",
    "image.low-dpi": "An image is placed larger than its pixel data supports, so it can look soft in print.",
    "image.below-floor": "An image is far below the minimum print resolution and should be replaced or scaled down.",
    "stock.page-size": "Pages use inconsistent or invalid paper sizes, which complicates imposition and cutting.",
    "bleed.minimum": "The page has less bleed than the selected print profile requires.",
    "marks.missing": "Printer crop or fold marks are missing from the finished PDF.",
    "content.issue": "A content check reported an issue that should be reviewed before printing.",
    "pdf.unreadable": "The PDF cannot be opened or parsed for preflight.",
}

SAFE_FIXES = {
    "bleed.minimum": {
        "label": "Increase bleed to profile minimum",
        "settings": [("sheet.bleed_mm", "required")],
    },
    "marks.missing": {"label": "Enable crop and fold marks", "settings": [("sheet.marks", True)]},
    "stock.page-size": {
        "label": "Use the job sheet paper for all pages",
        "settings": [("sheet.paper", "job")],
    },
    "image.low-dpi": {
        "label": "Reduce image scale to improve effective dpi",
        "settings": [("content.image_scale", 0.85)],
        "manual": True,
    },
    "font.not-embedded": {
        "label": "Choose an installed/embeddable font",
        "settings": [("content.body_font", "")],
        "manual": True,
    },
    "font.standard-14": {
        "label": "Embed a non-base-14 font",
        "settings": [("content.body_font", "")],
        "manual": True,
    },
}


def validate_pack(data):
    if not isinstance(data, dict):
        raise ValueError("Rule pack must be a JSON object")
    name = str(data.get("name", "")).strip()
    if not name:
        raise ValueError("Rule pack needs a name")
    base = str(data.get("base_profile", "office"))
    preflight.profile(base)
    rules = data.get("rules", {})
    if not isinstance(rules, dict):
        raise ValueError("Rule pack rules must be an object keyed by finding code")
    normalized = {}
    for code, rule in rules.items():
        if not isinstance(rule, dict):
            raise ValueError(f"Rule {code!r} must be an object")
        severity = str(rule.get("severity", "warn")).lower()
        if severity not in {"allow", "warn", "block", "error", "note"}:
            raise ValueError(f"Unknown severity {severity!r} for {code!r}")
        normalized[str(code)] = {
            "severity": severity,
            "explanation": str(rule.get("explanation") or RULE_EXPLANATIONS.get(str(code), "")),
            "fix": rule.get("fix") if isinstance(rule.get("fix"), dict) else None,
        }
    return {
        "name": name,
        "label": str(data.get("label", name)),
        "base_profile": base,
        "rules": normalized,
    }


def load_pack(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_pack(data)


def save_pack(data, path):
    pack = validate_pack(data)
    Path(path).write_text(json.dumps(pack, indent=2) + "\n", encoding="utf-8")
    return pack


def pack_from_builtin(name):
    if name not in BUILTIN_PACKS:
        raise KeyError(f"Unknown built-in pack {name!r}")
    return validate_pack(BUILTIN_PACKS[name])


def pack_for_profile(profile_name, overrides=None):
    profile = preflight.profile(profile_name)
    rules = {
        "font.not-embedded": {"severity": profile.font_policy},
        "font.standard-14": {"severity": profile.standard_font_policy},
        "image.low-dpi": {"severity": profile.image_warn_policy},
        "image.below-floor": {"severity": profile.image_floor_policy},
        "stock.page-size": {"severity": profile.stock_policy},
        "bleed.minimum": {"severity": profile.bleed_policy},
        "marks.missing": {"severity": profile.marks_policy},
        "content.issue": {"severity": profile.content_policy},
    }
    pack = validate_pack(
        {"name": profile.name, "label": profile.label, "base_profile": profile_name, "rules": rules}
    )
    if overrides:
        pack["rules"].update(validate_pack({"name": profile.name, "rules": overrides})["rules"])
    return pack


def _severity_for(pack, code, original):
    rule = pack.get("rules", {}).get(code)
    if rule is None:
        return original
    severity = rule["severity"]
    if severity == "block":
        return "block"
    if severity in {"warn", "note", "error"}:
        return "warn" if severity != "note" else "note"
    return None


def apply_pack(findings, pack):
    """Apply a rule pack to a list of finding dicts and add explanations/fixes."""
    pack = validate_pack(pack) if "rules" not in pack else pack
    result = []
    for finding in findings or []:
        item = dict(finding)
        code = str(item.get("code", ""))
        severity = _severity_for(pack, code, item.get("severity", "warn"))
        if severity is None:
            continue
        item["original_severity"] = item.get("severity")
        item["severity"] = severity
        rule = pack["rules"].get(code, {})
        item["explanation"] = (
            rule.get("explanation") or RULE_EXPLANATIONS.get(code) or item.get("hint", "")
        )
        fix = rule.get("fix") or SAFE_FIXES.get(code)
        item["fix"] = dict(fix) if isinstance(fix, dict) else None
        result.append(item)
    return result


def evaluate_report(report, pack=None, profile_name="office"):
    """Evaluate a preflight Report with a pack, returning findings and summary."""
    selected = validate_pack(pack) if pack else pack_for_profile(profile_name)
    base = preflight.evaluate(report, selected["base_profile"])
    data = base.as_dict()
    findings = apply_pack(data.get("findings", []), selected)
    blocked = [item for item in findings if item["severity"] == "block"]
    warnings = [item for item in findings if item["severity"] == "warn"]
    return {
        "pack": selected["name"],
        "profile": data.get("profile"),
        "path": data.get("path"),
        "pages": data.get("pages"),
        "ok": not data.get("error") and not blocked,
        "blocked": len(blocked),
        "warnings": len(warnings),
        "findings": findings,
        "error": data.get("error", ""),
    }


def suggested_fixes(evaluation):
    fixes = []
    for item in (evaluation or {}).get("findings", []):
        fix = item.get("fix")
        if isinstance(fix, dict):
            fixes.append(
                {
                    "code": item.get("code"),
                    "label": fix.get("label", ""),
                    "settings": fix.get("settings", []),
                    "manual": bool(fix.get("manual")),
                }
            )
    return fixes


def apply_safe_fixes(job, evaluation):
    """Apply non-manual, safe setting fixes to a job; returns list of changed setting keys."""

    changed = []
    for fix in suggested_fixes(evaluation):
        if fix.get("manual"):
            continue
        for key, value in fix.get("settings", []):
            if key == "sheet.bleed_mm" and value == "required":
                continue
            if key == "sheet.marks" and value is True:
                if hasattr(job, "sheet") and hasattr(job.sheet, "marks"):
                    job.sheet.marks = True
                    changed.append("sheet.marks")
            elif key == "sheet.paper" and value == "job":
                continue
    return sorted(set(changed))


def to_sarif(findings, *, tool_name="mdprint", tool_uri="https://github.com/hemsteck/mdprint-tui"):
    """Export findings as SARIF 2.1.0 JSON."""
    rules = {}
    results = []
    for item in findings or []:
        code = str(item.get("code", "preflight"))
        rules.setdefault(
            code,
            {
                "id": code,
                "name": code,
                "shortDescription": {"text": RULE_EXPLANATIONS.get(code, code)},
            },
        )
        level = {"block": "error", "warn": "warning", "note": "note"}.get(
            item.get("severity", "warn"), "warning"
        )
        results.append(
            {
                "ruleId": code,
                "level": level,
                "message": {"text": str(item.get("message", ""))},
                "properties": {
                    "severity": item.get("severity"),
                    "explanation": item.get("explanation", ""),
                    "fix": item.get("fix"),
                },
            }
        )
    return {
        "version": "2.1.0",
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": tool_name,
                        "informationUri": tool_uri,
                        "rules": list(rules.values()),
                    }
                },
                "results": results,
            }
        ],
    }


__all__ = [
    "BUILTIN_PACKS",
    "RULE_EXPLANATIONS",
    "SAFE_FIXES",
    "apply_pack",
    "apply_safe_fixes",
    "evaluate_report",
    "load_pack",
    "pack_for_profile",
    "pack_from_builtin",
    "save_pack",
    "suggested_fixes",
    "to_sarif",
    "validate_pack",
]
