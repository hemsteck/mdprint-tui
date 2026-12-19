"""Saved AI provider profiles (endpoint, model and optional API key).

Profiles live in a separate user-config file (``ai-providers.json`` next to the
preset store, or ``MDPRINT_AI_PROVIDERS``).  The file contains the API key only
when the user explicitly saves one; it is never written into presets, jobs,
rebuild bundles or generation history, and the CLI only reports whether a key is
saved, never its value.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import presets

PROVIDER_ENV = "MDPRINT_AI_PROVIDERS"
DEFAULT_OPENAI_URL = "https://api.openai.com/v1"


def providers_path() -> Path:
    env = os.environ.get(PROVIDER_ENV)
    if env:
        return Path(env).expanduser()
    try:
        return presets.store_path().parent / "ai-providers.json"
    except (RuntimeError, OSError):
        return Path.cwd() / ".mdprint" / "ai-providers.json"


def _read(path: Path) -> dict:
    if not path.is_file():
        return {"version": 1, "active": "", "providers": {}}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": 1, "active": "", "providers": {}}
    if not isinstance(raw, dict):
        return {"version": 1, "active": "", "providers": {}}
    providers = raw.get("providers")
    if not isinstance(providers, dict):
        providers = {}
    return {"version": 1, "active": str(raw.get("active") or ""), "providers": providers}


def _write(data: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _profile(name: str, raw: dict, *, include_secrets: bool) -> dict:
    item = {
        "name": name,
        "base_url": str(raw.get("base_url") or ""),
        "model": str(raw.get("model") or ""),
        "has_key": bool(str(raw.get("api_key") or "").strip()),
    }
    if include_secrets:
        item["api_key"] = str(raw.get("api_key") or "")
    return item


def list_providers(*, include_secrets: bool = False, path: str | Path | None = None) -> list[dict]:
    target = Path(path).expanduser() if path else providers_path()
    data = _read(target)
    names = sorted(data["providers"], key=str.lower)
    if data["active"] in data["providers"]:
        names.remove(data["active"])
        names.insert(0, data["active"])
    return [_profile(name, data["providers"][name], include_secrets=include_secrets)
            for name in names if isinstance(data["providers"][name], dict)]


def get_provider(name: str, *, include_secrets: bool = True,
                 path: str | Path | None = None) -> dict | None:
    wanted = str(name or "").strip()
    if not wanted:
        return None
    target = Path(path).expanduser() if path else providers_path()
    data = _read(target)
    raw = data["providers"].get(wanted)
    if raw is None:
        for key, value in data["providers"].items():
            if key.lower() == wanted.lower() and isinstance(value, dict):
                wanted, raw = key, value
                break
    if not isinstance(raw, dict):
        return None
    return _profile(wanted, raw, include_secrets=include_secrets)


def active_provider(*, path: str | Path | None = None) -> str:
    target = Path(path).expanduser() if path else providers_path()
    return _read(target)["active"]


def active_config(*, include_secrets: bool = True,
                  path: str | Path | None = None) -> dict:
    """The active saved profile as {base_url, model, api_key}, or an empty dict."""
    target = Path(path).expanduser() if path else providers_path()
    data = _read(target)
    name = data["active"]
    raw = data["providers"].get(name)
    if not isinstance(raw, dict):
        return {}
    return _profile(name, raw, include_secrets=include_secrets)


def save_provider(name: str, base_url: str, model: str, api_key: str | None = None, *,
                  activate: bool = True, path: str | Path | None = None) -> Path:
    """Create/update a saved provider profile and return its configuration path."""
    wanted = str(name or "").strip()
    if not wanted:
        raise ValueError("Give the provider a name before saving it.")
    target = Path(path).expanduser() if path else providers_path()
    data = _read(target)
    existing = data["providers"].get(wanted)
    existing = existing if isinstance(existing, dict) else {}
    if api_key is None:
        key = str(existing.get("api_key") or "")
        if not key:
            key = (os.environ.get("MDPRINT_AI_API_KEY")
                   or os.environ.get("OPENAI_API_KEY") or "").strip()
    else:
        key = str(api_key).strip()
    data["providers"][wanted] = {
        "base_url": str(base_url or existing.get("base_url") or "").strip(),
        "model": str(model or existing.get("model") or "").strip(),
        "api_key": key,
    }
    if activate:
        data["active"] = wanted
    _write(data, target)
    return target


def set_active_provider(name: str, *, path: str | Path | None = None) -> bool:
    target = Path(path).expanduser() if path else providers_path()
    data = _read(target)
    if name not in data["providers"]:
        return False
    data["active"] = name
    _write(data, target)
    return True


def delete_provider(name: str, *, path: str | Path | None = None) -> bool:
    target = Path(path).expanduser() if path else providers_path()
    data = _read(target)
    if name not in data["providers"]:
        return False
    del data["providers"][name]
    if data.get("active") == name:
        data["active"] = ""
    _write(data, target)
    return True
