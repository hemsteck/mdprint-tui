"""AI-assisted style presets: turn a plain-language look description into settings.

Uses any OpenAI-compatible chat-completions endpoint.  Configure through environment
variables (``MDPRINT_AI_API_KEY``, ``MDPRINT_AI_BASE_URL``, ``MDPRINT_AI_MODEL`` or the
``OPENAI_*`` equivalents) or pass values explicitly.  With no configuration it targets
a local Ollama server at ``http://127.0.0.1:11434/v1``.  API keys are read from the
environment or the dialog and are never written to disk.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from . import ai_providers, fields, preset_scope, presets
from .spec import Job
from .validation import parse_entry

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434/v1"
DEFAULT_OPENAI_URL = "https://api.openai.com/v1"
DEFAULT_OLLAMA_MODEL = "llama3.2"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"

#: Settings the AI must never rewrite: they select files, styles or modules.
FORBIDDEN_KEYS = {
    "css.style_id", "css.style_dir", "css.extra_css_file", "css.module_css",
    "css.variables", "content.variables", "name_suffix", "output_dir", "mode",
}

SYSTEM_PROMPT = """You are a print typography and CSS art director for mdprint.
Turn a plain-language look description into concrete mdprint settings for a reusable
style preset. Prefer real settings from the supplied catalogue over invented values.
Return ONLY one JSON object, with no markdown fence or commentary, using this shape:
{
  "name": "short preset name (max 48 characters)",
  "description": "one-sentence description",
  "rationale": "brief explanation of the visual decisions",
  "settings": {"field.key": value, "...": "..."}
}
Rules:
- Keys must be listed in SETTINGS. Use "css.var.*" keys for stylesheet variables.
- Use booleans true/false, numbers without units for sliders/ints where possible,
  and exact choice text for enum settings.
- Choose 8 to 40 settings that together realise the requested look.
- Do not set page/imposition stock, output paths, style ids, style directories,
  module_css, or arbitrary CSS text.
- Keep text legible for print and respect slider ranges in the catalogue."""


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
    current = current_style_settings(base_job)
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
    filtered: dict[str, object] = {}
    warnings: list[str] = []
    for raw_key, raw_value in raw_settings.items():
        key = _normalise_key(raw_key)
        if key not in allowed:
            warnings.append(f"Out-of-scope setting ignored for {module}: {raw_key}")
            continue
        filtered[key] = raw_value
    job, applied, more = apply_ai_settings(base_job or presets.default_job(), filtered)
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
    config = ai_config(base_url=base_url, model=model, api_key=api_key)
    payload = {
        "model": config["model"],
        "messages": [
            {"role": "system", "content": module_system_prompt(module)},
            {"role": "user", "content": build_module_prompt(module, description, base_job)},
        ],
        "temperature": 0.4,
        "response_format": {"type": "json_object"},
    }
    data = _post_json(config["endpoint"], payload, config["api_key"], opener=opener, timeout=timeout)
    parsed = _parse_json_object(_message_text(data))
    raw_settings = parsed.get("settings")
    if raw_settings is None and isinstance(parsed.get("values"), dict):
        raw_settings = parsed["values"]
    job, applied, warnings = apply_ai_module_settings(base_job, module, raw_settings or {})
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
    count = max(CANDIDATE_COUNT, min(int(count), MAX_CANDIDATES))
    original = str(description or "").strip()
    candidates = []
    for index in range(count):
        brief = original
        if index > 0:
            brief = (f"{original}\nFor this alternative #{index + 1}, choose a clearly "
                     "different direction within this module scope while matching the brief.")
        result = generate_module_preset(module, brief, base_job=base_job, base_url=base_url,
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


def ai_config(base_url: str = "", model: str = "", api_key: str = "") -> dict:
    """Resolve endpoint configuration: explicit > MDPRINT_AI_* > OPENAI_* > Ollama."""
    env = os.environ
    saved = ai_providers.active_config()
    key = (api_key or env.get("MDPRINT_AI_API_KEY") or env.get("OPENAI_API_KEY")
           or saved.get("api_key") or "").strip()
    url = (base_url or env.get("MDPRINT_AI_BASE_URL") or env.get("OPENAI_BASE_URL")
           or saved.get("base_url") or "").strip()
    chosen_model = (model or env.get("MDPRINT_AI_MODEL") or env.get("OPENAI_MODEL")
                    or saved.get("model") or "").strip()
    if not url:
        url = (DEFAULT_OPENAI_URL if (env.get("MDPRINT_AI_API_KEY") or env.get("OPENAI_API_KEY"))
               else DEFAULT_OLLAMA_URL)
    if not chosen_model:
        openai_style = "api.openai.com" in url or (
            "127.0.0.1" not in url and "localhost" not in url and bool(key))
        chosen_model = DEFAULT_OPENAI_MODEL if openai_style else DEFAULT_OLLAMA_MODEL
    endpoint = url.rstrip("/")
    if not endpoint.endswith("/chat/completions"):
        endpoint += "/chat/completions"
    return {"base_url": url.rstrip("/"), "endpoint": endpoint, "model": chosen_model,
            "api_key": key}


@lru_cache(maxsize=1)
def style_catalogue_text() -> str:
    """Compact, cached catalogue of format field keys the AI may choose."""
    lines = []
    for field in fields.FIELDS:
        if field.group != "format" or field.key in FORBIDDEN_KEYS:
            continue
        if not (field.key.startswith("css.") or field.tab in {
                "Style", "Colour", "Body text", "Headings", "Paragraphs", "Layout", "Scaling",
                "Lists", "Code", "Tables", "Quotes & figures", "Document", "CSS"}):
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


def style_variables_text() -> str:
    """Stylesheet variables available as ``css.var.*`` keys, with defaults."""
    from .styles import base_vars

    defaults = base_vars()
    lines = []
    for field in fields.FIELDS:
        if not field.key.startswith("css.var."):
            continue
        var = field.var or ("--" + field.key.split(".", 2)[2])
        default = defaults.get(var, "")
        lines.append(f"{field.key} = {var} | {field.label}"
                     + (f" | base {default}" if default else ""))
    return "\n".join(lines)


def current_style_settings(base_job: Job) -> dict[str, str]:
    """Non-default format settings already present on the base job."""
    default = presets.default_job()
    found: dict[str, str] = {}
    for field in fields.FIELDS:
        key = field.key
        if field.group != "format" or key in FORBIDDEN_KEYS:
            continue
        if not (key.startswith("css.") or field.tab in {
                "Style", "Colour", "Body text", "Headings", "Paragraphs", "Layout",
                "Scaling", "Lists", "Code", "Tables", "Quotes & figures", "Document", "CSS"}):
            continue
        try:
            value = fields.get_value(base_job, key)
            base = fields.get_value(default, key)
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        if str(value) != str(base) and value not in ("", None, False, "False"):
            found[key] = str(value)
    return found


def build_prompt(description: str, base_job: Job | None = None) -> str:
    base_job = base_job or presets.default_job()
    style_id = base_job.effective_style_id() if hasattr(base_job, "effective_style_id") else ""
    current = current_style_settings(base_job)
    current_block = "\n".join(f"{key} = {value}" for key, value in sorted(current.items()))
    return (
        f"Look description: {description.strip()}\n"
        f"Base style id: {style_id}\n\n"
        "CURRENT STYLE SETTINGS (preserve unless the brief asks to change them):\n"
        f"{current_block or '(default style)'}\n\n"
        "SETTINGS (key | label | kind [choices/range] | default | help):\n"
        f"{style_catalogue_text()}\n\n"
        "STYLESHEET VARIABLES (css.var key = variable | label | base default):\n"
        f"{style_variables_text()}\n\n"
        "Return the JSON object now."
    )


def list_models(base_url: str = "", model: str = "", api_key: str = "",
                opener=None, timeout: int = 30) -> list[str]:
    """Fetch the model ids offered by an OpenAI-compatible endpoint (`/models`)."""
    config = ai_config(base_url=base_url, model=model, api_key=api_key)
    url = config["base_url"].rstrip("/") + "/models"
    if opener is not None:
        try:
            raw = opener(url, None)
        except (OSError, TimeoutError) as error:
            raise AIUnavailable(f"Could not fetch models from {url}: {error}") from error
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise AIResponseError(f"Model list from {url} was not valid JSON: {error}") from error
    else:
        headers = {"Accept": "application/json", "User-Agent": "mdprint"}
        if config["api_key"]:
            headers["Authorization"] = f"Bearer {config['api_key']}"
        request = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
            data = json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as error:
            if error.code in {401, 403}:
                raise AIResponseError(
                    "The endpoint refused the API key while fetching models. "
                    "Check the saved provider key or MDPRINT_AI_API_KEY.") from error
            raise AIUnavailable(f"Model list request failed ({error.code}) at {url}.") from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise AIUnavailable(f"Could not fetch models from {url}: {error}") from error
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise AIResponseError(f"Model list from {url} was not valid JSON: {error}") from error
    items = data.get("data", []) if isinstance(data, dict) else data
    if isinstance(items, dict):
        items = list(items.values())
    models = []
    if isinstance(items, list):
        for item in items:
            if isinstance(item, str):
                model_id = item
            elif isinstance(item, dict):
                model_id = item.get("id") or item.get("name") or ""
            else:
                model_id = ""
            if str(model_id).strip():
                models.append(str(model_id).strip())
    models = sorted(set(models), key=str.lower)
    if not models:
        raise AIResponseError("The endpoint returned an empty model list.")
    return models


def _post_json(endpoint: str, payload: dict, api_key: str, opener=None, timeout: int = 90) -> dict:
    headers = {"Content-Type": "application/json", "User-Agent": "mdprint"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    body = json.dumps(payload).encode("utf-8")
    if opener is not None:
        try:
            raw = opener(endpoint, payload)
        except (OSError, TimeoutError) as error:
            raise AIUnavailable(
                f"Could not reach the AI endpoint at {endpoint}: {error}. Start a local Ollama "
                "server or configure MDPRINT_AI_BASE_URL / MDPRINT_AI_API_KEY.") from error
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise AIResponseError(f"AI endpoint returned invalid JSON: {error}") from error

    def send(data: bytes):
        request = urllib.request.Request(endpoint, data=data, headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()

    try:
        return json.loads(send(body).decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = ""
        try:
            detail = error.read().decode("utf-8", "replace")
        except (OSError, AttributeError):
            pass
        # Some local servers reject response_format; retry once without it.
        if error.code == 400 and "response_format" in payload:
            try:
                retry = dict(payload)
                retry.pop("response_format", None)
                return json.loads(send(json.dumps(retry).encode("utf-8")).decode("utf-8"))
            except (urllib.error.HTTPError, urllib.error.URLError, OSError, json.JSONDecodeError):
                pass
        snippet = detail.strip().replace("\n", " ")[:200]
        if error.code == 401:
            raise AIResponseError("AI endpoint rejected the API key (401). Check the key or model.") from error
        if error.code == 404:
            raise AIResponseError(
                f"AI endpoint or model not found (404): {endpoint}. Check the base URL and model name."
            ) from error
        raise AIResponseError(f"AI request failed ({error.code}): {snippet or error.reason}") from error
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        raise AIUnavailable(
            f"Could not reach the AI endpoint at {endpoint}: {error}. Start a local Ollama "
            "server or configure MDPRINT_AI_BASE_URL / MDPRINT_AI_API_KEY.") from error


def _message_text(data: dict) -> str:
    try:
        choice = data["choices"][0]
        content = choice.get("message", {}).get("content", choice.get("text", ""))
    except (KeyError, IndexError, TypeError) as error:
        raise AIResponseError("AI endpoint returned no message choices.") from error
    if isinstance(content, list):
        content = "".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return str(content or "")


def _parse_json_object(text: str) -> dict:
    raw = str(text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[A-Za-z0-9_-]*\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw).strip()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end <= start:
            raise AIResponseError("AI reply was not a JSON object.") from None
        try:
            parsed = json.loads(raw[start:end + 1])
        except json.JSONDecodeError as error:
            raise AIResponseError(f"AI reply was not valid JSON: {error.msg}") from error
    if not isinstance(parsed, dict):
        raise AIResponseError("AI reply must be a JSON object with a settings map.")
    return parsed


def _as_bool(value) -> bool | None:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "on"}:
        return True
    if text in {"false", "0", "no", "off"}:
        return False
    return None


def _normalise_key(raw_key: str) -> str:
    key = str(raw_key or "").strip()
    if key.startswith("--mdp-"):
        return "css.var." + key[2:]
    if key.startswith("css.var."):
        return key
    return key


def apply_ai_settings(base_job: Job, raw_settings: dict) -> tuple[Job, dict, list[str]]:
    """Validate and apply AI-chosen values to a copy of the job (format scope only)."""
    job = Job.from_dict(base_job.to_dict())
    applied: dict[str, object] = {}
    warnings: list[str] = []
    if not isinstance(raw_settings, dict):
        raise AIResponseError("The AI response has no settings object.")
    for raw_key, raw_value in raw_settings.items():
        key = _normalise_key(raw_key)
        field = fields.FIELDS_BY_KEY.get(key)
        if field is None:
            warnings.append(f"Unknown setting ignored: {raw_key}")
            continue
        if field.group != "format" or key in FORBIDDEN_KEYS:
            warnings.append(f"Non-style setting ignored: {key}")
            continue
        if raw_value is None or raw_value == "":
            continue
        try:
            if key.startswith("css.var."):
                value = str(raw_value).strip()
                fields.set_value(job, key, value)
            elif field.kind == "bool":
                value = _as_bool(raw_value)
                if value is None:
                    raise ValueError("expected true or false")
                fields.set_value(job, key, value)
            elif field.kind == "enum":
                value = str(raw_value).strip()
                if value not in [str(choice) for choice in field.choices]:
                    raise ValueError(f"choose one of {', '.join(map(str, field.choices))}")
                fields.set_value(job, key, value)
            elif field.kind in {"int", "float", "slider"}:
                value = parse_entry(field, str(raw_value))
                fields.set_value(job, key, value)
            else:
                value = str(raw_value)
                fields.set_value(job, key, value)
        except (ValueError, TypeError) as error:
            warnings.append(f"Ignored invalid {key}={raw_value!r}: {error}")
            continue
        applied[key] = value
    if not applied:
        raise AIResponseError("The AI reply contained no usable style settings.")
    return job, applied, warnings


def generate_style_preset(description: str, *, base_job: Job | None = None,
                          base_url: str = "", model: str = "", api_key: str = "",
                          opener=None, timeout: int = 90) -> dict:
    """Ask the configured AI endpoint for style settings and return a previewable preset."""
    description = str(description or "").strip()
    if len(description) < 3:
        raise ValueError("Describe the look you want in a few words.")
    base_job = base_job or presets.default_job()
    config = ai_config(base_url=base_url, model=model, api_key=api_key)
    payload = {
        "model": config["model"],
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_prompt(description, base_job)},
        ],
        "temperature": 0.4,
        "response_format": {"type": "json_object"},
    }
    data = _post_json(config["endpoint"], payload, config["api_key"], opener=opener, timeout=timeout)
    parsed = _parse_json_object(_message_text(data))
    raw_settings = parsed.get("settings")
    if raw_settings is None and isinstance(parsed.get("values"), dict):
        raw_settings = parsed["values"]
    job, applied, warnings = apply_ai_settings(base_job, raw_settings or {})
    name = " ".join(str(parsed.get("name") or "AI style").split())[:60] or "AI style"
    return {
        "name": name,
        "description": str(parsed.get("description") or description).strip(),
        "rationale": str(parsed.get("rationale") or "").strip(),
        "request": description,
        "settings": applied,
        "warnings": warnings,
        "job": job,
        "model": config["model"],
        "base_url": config["base_url"],
    }


def refine_style_preset(previous: dict, feedback: str, *, base_job: Job | None = None,
                        base_url: str = "", model: str = "", api_key: str = "",
                        opener=None, timeout: int = 90) -> dict:
    """Revise a generated style proposal using follow-up feedback."""
    feedback = str(feedback or "").strip()
    if len(feedback) < 3:
        raise ValueError("Describe the refinement in a few words.")
    if not isinstance(previous, dict) or not isinstance(previous.get("settings"), dict):
        raise ValueError("Generate a style first, then refine it.")
    base = previous.get("job")
    if not isinstance(base, Job):
        base = base_job or presets.default_job()
    config = ai_config(base_url=base_url, model=model, api_key=api_key)
    original_request = (str(previous.get("request") or "") or
                        str(previous.get("description") or "") or "a print style")
    module = str(previous.get("module") or "")
    proposed = {
        "name": previous.get("name", "AI style"),
        "description": previous.get("description", ""),
        "rationale": previous.get("rationale", ""),
        "settings": previous.get("settings", {}),
    }
    payload = {
        "model": config["model"],
        "messages": [
            {"role": "system", "content": module_system_prompt(module) if module else SYSTEM_PROMPT},
            {"role": "user", "content": (build_module_prompt(module, original_request, base)
                                         if module else build_prompt(original_request, base))},
            {"role": "assistant", "content": json.dumps(proposed, ensure_ascii=False)},
            {"role": "user", "content": (
                "Revise the style using this follow-up feedback: " + feedback +
                "\nKeep what works, change what the feedback asks for, and return the "
                "complete revised JSON object in the same shape (name, description, "
                "rationale, settings). Return ONLY the JSON object.")},
        ],
        "temperature": 0.4,
        "response_format": {"type": "json_object"},
    }
    data = _post_json(config["endpoint"], payload, config["api_key"], opener=opener, timeout=timeout)
    parsed = _parse_json_object(_message_text(data))
    raw_settings = parsed.get("settings")
    if raw_settings is None and isinstance(parsed.get("values"), dict):
        raw_settings = parsed["values"]
    if module:
        job, applied, warnings = apply_ai_module_settings(base, module, raw_settings or {})
    else:
        job, applied, warnings = apply_ai_settings(base, raw_settings or {})
    name = " ".join(str(parsed.get("name") or previous.get("name") or "AI style").split())[:60]
    return {
        "name": name or "AI style",
        "description": str(parsed.get("description") or previous.get("description") or feedback).strip(),
        "rationale": str(parsed.get("rationale") or previous.get("rationale") or "").strip(),
        "request": str(previous.get("request") or original_request),
        "feedback": feedback,
        "revision": int(previous.get("revision", 0) or 0) + 1,
        "settings": applied,
        "warnings": warnings,
        "job": job,
        "module": module,
        "model": config["model"],
        "base_url": config["base_url"],
    }


PROMPT_PRESETS = (
    {"id": "warm-academic", "name": "Warm academic handout",
     "description": "Warm academic handout: elegant serif body, generous leading, restrained "
                    "navy or burgundy accents, compact tables, narrow margins and quiet rules."},
    {"id": "modern-report", "name": "Modern report",
     "description": "Modern technical report: clean sans-serif body, clear heading hierarchy, "
                    "cool neutral accents, aligned numeric tables, tight but readable leading."},
    {"id": "compact-reference", "name": "Compact reference",
     "description": "Compact reference sheet: small but legible body type, dense grids, "
                    "repeating table headers, compact lists, minimal block spacing, strong "
                    "heading separation."},
    {"id": "elegant-book", "name": "Elegant book page",
     "description": "Elegant book page: old-style serif, generous margins and leading, "
                    "understated headings, hyphenated justified text, simple quote and figure "
                    "styling."},
    {"id": "technical-manual", "name": "Technical manual",
     "description": "Technical manual: readable body, monospace code with clear padding and "
                    "line separation, practical tables, numbered headings and callout-friendly "
                    "quotes."},
    {"id": "screen-friendly", "name": "Screen-friendly reader",
     "description": "Screen-friendly reader proof: slightly larger type, comfortable leading, "
                    "high-contrast headings, loose line spacing and minimal hyphenation."},
    {"id": "care-handout", "name": "Care / social report handout",
     "description": "Calm, readable care documentation handout: clear sans-serif body, generous "
                    "leading, friendly accent colour, strong section headings, accessible tables "
                    "and gentle callout boxes; avoid cramped type or decorative clutter."},
    {"id": "data-appendix", "name": "Data appendix / table-heavy",
     "description": "Data appendix: compact tables with aligned numeric columns, repeated table "
                    "headers, crisp rules, small but legible body type, restrained accents and "
                    "tabular figures; optimise density without losing clarity."},
    {"id": "newsletter-zine", "name": "Newsletter / zine",
     "description": "Friendly newsletter or zine: expressive heading type, a bright but "
                    "print-safe accent palette, comfortable body text, pull-quote styling, "
                    "lively figure captions and clear section rhythm."},
    {"id": "minimal-memo", "name": "Minimal memo",
     "description": "Minimal one-page memo: clean neutral typography, restrained black/grey "
                    "palette, tight heading hierarchy, simple tables, generous margins and no "
                    "ornament; prioritise fast scanning and print clarity."},
)

HISTORY_LIMIT = 20


def prompt_presets() -> list[dict]:
    """Built-in plus saved custom style-brief presets for dialogs and CLI."""
    builtins = [dict(item) for item in PROMPT_PRESETS]
    known = {item["id"] for item in builtins}
    custom = [item for item in load_custom_presets() if item["id"] not in known]
    return builtins + custom


def prompt_preset(key: str) -> dict | None:
    """Find a prompt preset by id or case-insensitive name."""
    wanted = str(key or "").strip().lower()
    for item in prompt_presets():
        if wanted in {item["id"].lower(), item["name"].lower()}:
            return dict(item)
    return None


PROMPTS_ENV = "MDPRINT_AI_PROMPTS"


def custom_presets_path() -> Path:
    """Where user-saved AI prompt presets live (never secrets)."""
    env = os.environ.get(PROMPTS_ENV)
    if env:
        return Path(env).expanduser()
    return presets.store_path().parent / "ai-prompt-presets.json"


def load_custom_presets(path: str | Path | None = None) -> list[dict]:
    target = Path(path).expanduser() if path else custom_presets_path()
    if not target.is_file():
        return []
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    items = raw.get("presets") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        return []
    rows = []
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        key = str(item.get("id") or "").strip()
        name = str(item.get("name") or "").strip()
        description = str(item.get("description") or "").strip()
        if not key or not name or not description or key in seen:
            continue
        seen.add(key)
        rows.append({"id": key, "name": name, "description": description, "custom": True})
    return rows


def _prompt_id(name: str, existing: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", str(name or "").strip().lower()).strip("-") or "custom"
    candidate = base[:48]
    suffix = 2
    while candidate in existing:
        candidate = f"{base[:44]}-{suffix}"
        suffix += 1
    return candidate


def save_custom_preset(name: str, description: str, path: str | Path | None = None) -> dict:
    """Save or replace a user prompt preset; returns the stored preset with ``custom``."""
    name = " ".join(str(name or "").split()).strip()
    description = " ".join(str(description or "").split()).strip()
    if not name:
        raise ValueError("Prompt preset name cannot be empty.")
    if len(name) > 60:
        raise ValueError("Prompt preset name must be at most 60 characters.")
    if len(description) < 8:
        raise ValueError("Describe the prompt preset in a few words (at least 8 characters).")
    target = Path(path).expanduser() if path else custom_presets_path()
    existing = load_custom_presets(target)
    same = next((item for item in existing if item["name"].casefold() == name.casefold()), None)
    if same is not None:
        key = same["id"]
        rows = [dict(item, name=name, description=description) if item["id"] == key else item
                for item in existing]
    else:
        key = _prompt_id(name, {item["id"] for item in existing})
        rows = [*existing, {"id": key, "name": name, "description": description}]
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": 1, "presets": [
        {"id": item["id"], "name": item["name"], "description": item["description"]}
        for item in rows]}
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    return {"id": key, "name": name, "description": description, "custom": True}


def delete_custom_preset(key: str, path: str | Path | None = None) -> bool:
    target = Path(path).expanduser() if path else custom_presets_path()
    existing = load_custom_presets(target)
    wanted = str(key or "").strip().lower()
    rows = [item for item in existing
            if wanted not in {item["id"].lower(), item["name"].lower()}]
    if len(rows) == len(existing):
        return False
    target.write_text(json.dumps({"version": 1, "presets": [
        {"id": item["id"], "name": item["name"], "description": item["description"]}
        for item in rows]}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True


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
    settings = dict(entry.get("settings") or {})
    module = str(entry.get("module") or "")
    if module:
        job, applied, warnings = apply_ai_module_settings(presets.default_job(), module, settings)
    else:
        job, applied, warnings = apply_ai_settings(presets.default_job(), settings)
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
    count = max(CANDIDATE_COUNT, min(int(count), MAX_CANDIDATES))
    original = str(description or "").strip()
    candidates = []
    for index in range(count):
        brief = original
        if index > 0:
            brief = (f"{original}\nFor this alternative #{index + 1}, choose a clearly "
                     "different typographic and layout direction while still matching the brief.")
        result = generate_style_preset(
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
