"""Item 110: per-task AI provider/model routing with estimates, cache and redaction."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

TASKS = ("style", "layout", "translation", "review")
REDACTED = "[REDACTED]"
_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_SECRET = re.compile(
    r"(?i)\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|api[_-]?key\s*[=:]\s*\S+|bearer\s+\S+)"
)
_PHONE = re.compile(r"(?<!\w)\+?\d[\d\s()./-]{7,}\d(?!\w)")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b")


@dataclass
class Provider:
    name: str
    models: dict = field(
        default_factory=dict
    )  # model -> {'input_per_1k':, 'output_per_1k':, 'local': bool}
    default_model: str = ""
    available: bool = True

    def rate(self, model):
        info = self.models.get(model, {})
        return (
            float(info.get("input_per_1k", 0.0)),
            float(info.get("output_per_1k", 0.0)),
            bool(info.get("local", False)),
        )


@dataclass
class Route:
    task: str
    primary: tuple
    fallbacks: list = field(default_factory=list)
    max_output_tokens: int = 700
    redact: bool = True


DEFAULT_CONFIG = {
    "providers": {
        "cloud": {
            "models": {
                "fast": {"input_per_1k": 0.0003, "output_per_1k": 0.0012},
                "quality": {"input_per_1k": 0.0025, "output_per_1k": 0.010},
            }
        },
        "local": {"models": {"ollama": {"input_per_1k": 0.0, "output_per_1k": 0.0, "local": True}}},
    },
    "routes": {
        "style": {
            "primary": ["cloud", "quality"],
            "fallbacks": [["cloud", "fast"], ["local", "ollama"]],
            "redact": False,
        },
        "layout": {
            "primary": ["cloud", "fast"],
            "fallbacks": [["local", "ollama"]],
            "redact": False,
        },
        "translation": {
            "primary": ["cloud", "quality"],
            "fallbacks": [["local", "ollama"]],
            "redact": True,
        },
        "review": {
            "primary": ["cloud", "fast"],
            "fallbacks": [["local", "ollama"]],
            "redact": True,
        },
    },
}


def redact_text(text):
    """Remove emails, phone-like numbers, secrets, IBANs and user paths before remote AI calls."""
    result = str(text or "")
    result = _SECRET.sub(REDACTED, result)
    result = _EMAIL.sub(REDACTED, result)
    result = _IBAN.sub(REDACTED, result)
    result = _PHONE.sub(REDACTED, result)
    result = re.sub(r'(?i)\b[A-Z]:\\[^\s"\']+', REDACTED, result)
    return result


def estimate_tokens(text):
    text = str(text or "")
    return max(1, int((len(text) + 3) // 4)) if text else 1


def load_config(path=None, overrides=None):
    config = json.loads(json.dumps(DEFAULT_CONFIG))
    if path:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        for key in ("providers", "routes"):
            if key in data:
                for name, value in data[key].items():
                    config[key][name] = value
    if overrides:
        for key in ("providers", "routes"):
            if key in overrides:
                for name, value in overrides[key].items():
                    config[key].setdefault(name, {}).update(value)
    return config


class AITaskRouter:
    """Route each AI task to a provider/model chain, estimate cost, cache results and redact."""

    def __init__(self, config=None, *, cache_dir=None, caller=None):
        self.config = config if config is not None else load_config()
        self.providers = {}
        for name, data in self.config.get("providers", {}).items():
            models = data.get("models", {})
            default = data.get("default_model") or next(iter(models), "")
            self.providers[name] = Provider(
                name, models, default, bool(data.get("available", True))
            )
        self.routes = {}
        for task, data in self.config.get("routes", {}).items():
            self.routes[task] = Route(
                task,
                tuple(data["primary"]),
                [tuple(item) for item in data.get("fallbacks", [])],
                int(data.get("max_output_tokens", 700)),
                bool(data.get("redact", True)),
            )
        for task in TASKS:
            if task not in self.routes:
                raise KeyError(f"Missing route for AI task {task!r}")
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.cache = {}
        self.caller = caller
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            for cache_file in self.cache_dir.glob("*.json"):
                try:
                    data = json.loads(cache_file.read_text(encoding="utf-8"))
                    self.cache[cache_file.stem] = data
                except (OSError, json.JSONDecodeError):
                    continue
        self.history = []

    def route(self, task):
        if task not in self.routes:
            raise KeyError(f"Unknown AI task {task!r}; choose from {', '.join(TASKS)}")
        route = self.routes[task]
        chain = [route.primary] + list(route.fallbacks)
        valid = []
        for provider_name, model in chain:
            provider = self.providers.get(provider_name)
            if provider is None or not provider.available:
                continue
            pinned = model if model not in ("", "default") else provider.default_model
            if pinned and provider.models and pinned not in provider.models:
                # Allow a provider default when the named model is not catalogued.
                pinned = provider.default_model or pinned
            valid.append((provider_name, pinned))
        if not valid:
            raise RuntimeError(f"No available provider for task {task!r}")
        return valid

    def estimate(self, task, prompt, output_tokens=None):
        route = self.routes[task]
        tokens_in = estimate_tokens(prompt)
        tokens_out = int(output_tokens if output_tokens is not None else route.max_output_tokens)
        order = self.route(task)
        primary_name, model = order[0]
        provider = self.providers[primary_name]
        input_rate, output_rate, local = provider.rate(model)
        cost = (tokens_in / 1000.0) * input_rate + (tokens_out / 1000.0) * output_rate
        return {
            "task": task,
            "provider": primary_name,
            "model": model,
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "cost_usd": round(cost, 6),
            "local": local,
            "fallback_chain": [f"{p}/{m}" for p, m in order[1:]],
        }

    def _cache_key(self, task, provider, model, text):
        raw = json.dumps(
            {"task": task, "provider": provider, "model": model, "prompt": text}, sort_keys=True
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def invoke(self, task, prompt, *, output_tokens=None, use_cache=True):
        """Run a routed task with fallback; caller(provider, model, prompt) supplies the actual call."""
        if task not in self.routes:
            raise KeyError(f"Unknown AI task {task!r}")
        route = self.routes[task]
        clean = redact_text(prompt) if route.redact else str(prompt or "")
        estimate = self.estimate(task, clean, output_tokens=output_tokens)
        chain = self.route(task)
        route_key = self._cache_key(task, "route:" + ",".join(f"{p}/{m}" for p, m in chain), "", clean)
        if use_cache and route_key in self.cache:
            cached = dict(self.cache[route_key])
            cached.update({"cached": True, "task": task, "provider": cached.get("provider"), "model": cached.get("model"), "redacted": bool(route.redact and clean != str(prompt or ""))})
            self.history.append({"task": task, "provider": cached.get("provider"), "model": cached.get("model"), "cached": True})
            return cached
        errors = []
        for provider_name, model in chain:
            key = self._cache_key(task, provider_name, model, clean)
            if use_cache and key in self.cache:
                cached = dict(self.cache[key])
                cached.update(
                    {
                        "cached": True,
                        "task": task,
                        "provider": provider_name,
                        "model": model,
                        "redacted": bool(route.redact and clean != str(prompt or "")),
                    }
                )
                self.history.append(
                    {"task": task, "provider": provider_name, "model": model, "cached": True}
                )
                return cached
            if self.caller is None:
                errors.append(f"{provider_name}: no caller configured")
                continue
            try:
                output = self.caller(provider_name, model, clean)
                if isinstance(output, dict):
                    output_text = str(output.get("text", output.get("content", "")))
                else:
                    output_text = str(output)
            except Exception as error:  # fall back on any provider failure
                errors.append(f"{provider_name}/{model}: {type(error).__name__}: {error}")
                continue
            result = {
                "task": task,
                "provider": provider_name,
                "model": model,
                "text": output_text,
                "cached": False,
                "redacted": bool(route.redact and clean != str(prompt or "")),
                "estimate": {
                    "input_tokens": estimate["input_tokens"],
                    "output_tokens": output_tokens
                    if output_tokens is not None
                    else estimate_tokens(output_text),
                    "cost_usd": estimate["cost_usd"],
                },
                "fallbacks_tried": errors,
            }
            if use_cache:
                self.cache[key] = result
                self.cache[route_key] = result
                if self.cache_dir:
                    (self.cache_dir / f"{route_key}.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
                if self.cache_dir:
                    (self.cache_dir / f"{key}.json").write_text(
                        json.dumps(result, ensure_ascii=False), encoding="utf-8"
                    )
            self.history.append(
                {"task": task, "provider": provider_name, "model": model, "cached": False}
            )
            return result
        raise RuntimeError(f"All providers failed for task {task!r}: " + "; ".join(errors))

    def clear_cache(self):
        self.cache.clear()
        if self.cache_dir:
            for path in self.cache_dir.glob("*.json"):
                path.unlink(missing_ok=True)
        return True


__all__ = [
    "DEFAULT_CONFIG",
    "AITaskRouter",
    "Provider",
    "REDACTED",
    "Route",
    "TASKS",
    "estimate_tokens",
    "load_config",
    "redact_text",
]
