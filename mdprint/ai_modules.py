"""AI style-module prompts and generation helpers extracted from ai_styles.py."""
from __future__ import annotations

from . import fields, preset_scope, presets
from .spec import Job

FORBIDDEN_KEYS = {
    "css.style_id", "css.style_dir", "css.extra_css_file", "css.module_css",
    "css.variables", "content.variables", "name_suffix", "output_dir", "mode",
}


def module_system_prompt(module: str) -> str:
    """System prompt for a scoped style-module proposal (tables/code/blocks/type/page)."""
    label = preset_scope.STYLE_MODULES.get(module, (module, ()))[0]
    return (
        "You are a print typography and CSS art director for mdprint.\n"
        f"Create a reusable **{label} style module** only (scope: {module}).\n"
        "Return ONLY one JSON object, no markdown fence or commentary, with this shape:\n"
        "{\n  \"name\": \"short module preset name (max 48 characters)\",\n"
        "  \"description\": \"one-sentence description\",\n"
        "  \"rationale\": \"brief explanation of the visual decisions\",\n"
        "  \"settings\": {\"field.key\": value}\n}\n"
        "Rules:\n"
        "- Use ONLY keys listed in MODULE SETTINGS; out-of-scope keys are ignored.\n"
        "- Use booleans, numbers without units and exact enum choices from the catalogue.\n"
        "- Choose 4 to 20 settings that make a coherent module other styles can compose.\n"
        "- Do not include full-document identity, page size/imposition or arbitrary CSS."
    )


def module_catalogue_text(module: str) -> str:
    if module not in preset_scope.STYLE_MODULES:
        raise ValueError(f"Unknown style module {module!r}")
    allowed = preset_scope.module_keys(module)
    lines = []
    for field in fields.FIELDS:
        if field.key not in allowed or field.group != "format" or field.key in FORBIDDEN_KEYS:
            continue
        if field.key.startswith("css.var."):
            continue
        detail = f"{field.key} | {field.label} | {field.kind}"
        if field.kind == "enum":
            detail += f" [{', '.join(str(choice) for choice in field.choices)}]"
        elif field.kind == "slider":
            detail += f" [{field.lo:g}..{field.hi:g}, step {field.step:g}]"
        default = fields.spec_default(field.key)
        if default not in ("", "False"):
            detail += f" | default {default}"
        help_text = " ".join(str(field.help or "").split())
        if help_text:
            detail += f" | {help_text[:110]}"
        lines.append(detail)
    return "\n".join(lines)


def build_module_prompt(module: str, description: str, base_job: Job | None = None) -> str:
    if module not in preset_scope.STYLE_MODULES:
        raise ValueError(f"Unknown style module {module!r}")
    base_job = base_job or presets.default_job()
    allowed = preset_scope.module_keys(module)
    from . import ai_styles as _ai
    current = _ai.current_style_settings(base_job)
    current_block = "\n".join(f"{key} = {value}" for key, value in sorted(current.items())
                              if key in allowed)
    label = preset_scope.STYLE_MODULES[module][0]
    return (
        f"Module scope: {module} ({label})\n"
        f"Look description: {description.strip()}\n\n"
        "CURRENT MODULE SETTINGS (preserve unless the brief asks to change them):\n"
        f"{current_block or '(defaults)'}\n\n"
        "MODULE SETTINGS (key | label | kind [choices/range] | default | help):\n"
        f"{module_catalogue_text(module)}\n\n"
        "Return the JSON object now."
    )


def apply_ai_module_settings(base_job: Job, module: str, raw_settings: dict) -> tuple[Job, dict, list[str]]:
    """Apply AI values restricted to one style-module scope."""
    if module not in preset_scope.STYLE_MODULES:
        raise ValueError(f"Unknown style module {module!r}")
    allowed = preset_scope.module_keys(module)
    if not isinstance(raw_settings, dict):
        raise AIResponseError("The AI response has no settings object.")
    from . import ai_styles as _ai
    filtered: dict[str, object] = {}
    warnings: list[str] = []
    for raw_key, raw_value in raw_settings.items():
        key = _ai._normalise_key(raw_key)
        if key not in allowed:
            warnings.append(f"Out-of-scope setting ignored for {module}: {raw_key}")
            continue
        filtered[key] = raw_value
    job, applied, more = _ai.apply_ai_settings(base_job or presets.default_job(), filtered)
    warnings.extend(more)
    if not applied:
        raise AIResponseError(f"The AI reply contained no usable {module} module settings.")
    job.__dict__["_preset_fields"] = frozenset(applied)
    return job, applied, warnings


def generate_module_preset(module: str, description: str, *, base_job: Job | None = None,
                           base_url: str = "", model: str = "", api_key: str = "",
                           opener=None, timeout: int = 90) -> dict:
    """Generate an AI style-module proposal scoped to tables/code/blocks/type/page."""
    if module not in preset_scope.STYLE_MODULES:
        raise ValueError(f"Unknown style module {module!r}")
    description = str(description or "").strip()
    if len(description) < 3:
        raise ValueError("Describe the module look you want in a few words.")
    base_job = base_job or presets.default_job()
    from . import ai_styles as _ai
    config = _ai.ai_config(base_url=base_url, model=model, api_key=api_key)
    payload = {
        "model": config["model"],
        "messages": [
            {"role": "system", "content": module_system_prompt(module)},
            {"role": "user", "content": build_module_prompt(module, description, base_job)},
        ],
        "temperature": 0.4,
        "response_format": {"type": "json_object"},
    }
    data = _ai._post_json(config["endpoint"], payload, config["api_key"], opener=opener, timeout=timeout)
    parsed = _ai._parse_json_object(_ai._message_text(data))
    raw_settings = parsed.get("settings")
    if raw_settings is None and isinstance(parsed.get("values"), dict):
        raw_settings = parsed["values"]
    job, applied, warnings = _ai.apply_ai_module_settings(base_job, module, raw_settings or {})
    name = " ".join(str(parsed.get("name") or f"AI {module} module").split())[:60]
    return {
        "name": name or f"AI {module} module",
        "description": str(parsed.get("description") or description).strip(),
        "rationale": str(parsed.get("rationale") or "").strip(),
        "request": description,
        "module": module,
        "settings": applied,
        "warnings": warnings,
        "job": job,
        "model": config["model"],
        "base_url": config["base_url"],
    }


def generate_module_candidates(module: str, description: str,
                               count: int = 3, *, base_job: Job | None = None,
                               base_url: str = "", model: str = "", api_key: str = "",
                               opener=None, timeout: int = 90) -> list[dict]:
    if module not in preset_scope.STYLE_MODULES:
        raise ValueError(f"Unknown style module {module!r}")
    from . import ai_styles as _ai
    count = max(_ai.CANDIDATE_COUNT, min(int(count), _ai.MAX_CANDIDATES))
    original = str(description or "").strip()
    candidates = []
    for index in range(count):
        brief = original
        if index > 0:
            brief = (f"{original}\nFor this alternative #{index + 1}, choose a clearly "
                     "different direction within this module scope while matching the brief.")
        result = _ai.generate_module_preset(module, brief, base_job=base_job, base_url=base_url,
                                        model=model, api_key=api_key, opener=opener,
                                        timeout=timeout)
        result["request"] = original
        result["candidate"] = index + 1
        candidates.append(result)
    return candidates


class AIUnavailable(RuntimeError):
    """No usable AI endpoint is configured or reachable."""


class AIResponseError(RuntimeError):
    """The AI endpoint replied, but not with usable style settings."""
