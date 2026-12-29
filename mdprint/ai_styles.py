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
from functools import lru_cache

from . import ai_providers, fields, presets
from .ai_modules import (
    FORBIDDEN_KEYS as FORBIDDEN_KEYS,
)
from .ai_modules import (
    AIResponseError as AIResponseError,
)
from .ai_modules import (
    AIUnavailable as AIUnavailable,
)
from .ai_modules import (
    apply_ai_module_settings as apply_ai_module_settings,
)
from .ai_modules import (
    build_module_prompt as build_module_prompt,
)
from .ai_modules import (
    generate_module_candidates as generate_module_candidates,
)
from .ai_modules import (
    generate_module_preset as generate_module_preset,
)
from .ai_modules import (
    module_catalogue_text as module_catalogue_text,
)
from .ai_modules import (
    module_system_prompt as module_system_prompt,
)
from .spec import Job
from .validation import parse_entry

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434/v1"
DEFAULT_OPENAI_URL = "https://api.openai.com/v1"
DEFAULT_OLLAMA_MODEL = "llama3.2"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"

#: Settings the AI must never rewrite: they select files, styles or modules.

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


from .ai_history import (
    CANDIDATE_COUNT as CANDIDATE_COUNT,
)
from .ai_history import (
    HISTORY_LIMIT as HISTORY_LIMIT,
)
from .ai_history import (
    MAX_CANDIDATES as MAX_CANDIDATES,
)
from .ai_history import (
    _history_entry as _history_entry,
)
from .ai_history import (
    comparison_rows as comparison_rows,
)
from .ai_history import (
    describe_candidates as describe_candidates,
)
from .ai_history import (
    describe_result as describe_result,
)
from .ai_history import (
    generate_style_candidates as generate_style_candidates,
)
from .ai_history import (
    history_path as history_path,
)
from .ai_history import (
    load_history as load_history,
)
from .ai_history import (
    record_history as record_history,
)
from .ai_history import (
    restore_history_entry as restore_history_entry,
)
from .ai_prompts import (
    PROMPT_PRESETS as PROMPT_PRESETS,
)
from .ai_prompts import (
    PROMPTS_ENV as PROMPTS_ENV,
)
from .ai_prompts import (
    custom_presets_path as custom_presets_path,
)
from .ai_prompts import (
    delete_custom_preset as delete_custom_preset,
)
from .ai_prompts import (
    load_custom_presets as load_custom_presets,
)
from .ai_prompts import (
    prompt_preset as prompt_preset,
)
from .ai_prompts import (
    prompt_presets as prompt_presets,
)
from .ai_prompts import (
    save_custom_preset as save_custom_preset,
)
