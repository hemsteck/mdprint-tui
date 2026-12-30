"""Item 105: manifest-based plugin API for styles, blocks, renderers and preflight packs."""

from __future__ import annotations

import importlib.util
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

API_VERSION = 1
KINDS = ("style", "block", "renderer", "preflight_pack")
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")


@dataclass
class Plugin:
    id: str
    name: str
    version: str
    api_version: int
    kinds: list
    description: str
    root: str
    files: dict = field(default_factory=dict)
    data: dict = field(default_factory=dict)
    module: object = None

    def as_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "api_version": self.api_version,
            "kinds": list(self.kinds),
            "description": self.description,
            "root": self.root,
            "files": dict(self.files),
        }


def _inside(root, relative):
    """Resolve a manifest path and enforce the sandbox boundary inside the plugin root."""
    if not relative or str(relative).startswith(("/", "\\")) or ".." in Path(str(relative)).parts:
        raise ValueError(f"Plugin path escapes plugin root: {relative!r}")
    candidate = (root / relative).resolve()
    root_resolved = root.resolve()
    if candidate != root_resolved and root_resolved not in candidate.parents:
        raise ValueError(f"Plugin path escapes plugin root: {relative!r}")
    return candidate


def validate_manifest(manifest, root=None):
    if not isinstance(manifest, dict):
        raise ValueError("Plugin manifest must be a JSON object")
    plugin_id = str(manifest.get("id", "")).strip()
    if not _ID_RE.match(plugin_id):
        raise ValueError(f"Invalid plugin id: {plugin_id!r}")
    version = str(manifest.get("version", "")).strip()
    if not _VERSION_RE.match(version):
        raise ValueError(f"Invalid semantic version for {plugin_id}: {version!r}")
    api_version = int(manifest.get("api_version", 0) or 0)
    if api_version != API_VERSION:
        raise ValueError(
            f"Plugin {plugin_id} targets API v{api_version}; host supports v{API_VERSION}"
        )
    kinds = manifest.get("kinds", [])
    if isinstance(kinds, str):
        kinds = [kinds]
    if not isinstance(kinds, list) or not kinds:
        raise ValueError(f"Plugin {plugin_id} must declare kinds")
    invalid = [kind for kind in kinds if kind not in KINDS]
    if invalid:
        raise ValueError(f"Plugin {plugin_id} has unknown kind(s): {', '.join(map(str, invalid))}")
    files = manifest.get("files", {})
    if not isinstance(files, dict):
        raise ValueError(f"Plugin {plugin_id} files must be an object")
    if root is not None:
        for relative in files.values():
            _inside(Path(root), relative)
    return {
        "id": plugin_id,
        "name": str(manifest.get("name") or plugin_id),
        "version": version,
        "api_version": api_version,
        "kinds": list(dict.fromkeys(kinds)),
        "description": str(manifest.get("description") or ""),
        "files": files,
        "sandbox": {
            "allow_network": False,
            "allow_subprocess": False,
            "read_only_root": str(root) if root else "",
        },
    }


def plugin_dirs(extra=None):
    dirs = []
    env = os.environ.get("MDPRINT_PLUGIN_DIRS", "")
    for part in env.split(os.pathsep):
        if part.strip():
            dirs.append(Path(part.strip()))
    if extra:
        for path in extra:
            dirs.append(Path(path))
    dirs.append(Path.home() / ".mdprint" / "plugins")
    unique = []
    for path in dirs:
        resolved = path.expanduser()
        if resolved not in unique:
            unique.append(resolved)
    return unique


def discover_plugins(dirs=None):
    """Scan plugin directories for manifest.json files; returns plugins and errors."""
    roots = dirs if dirs is not None else plugin_dirs()
    plugins = []
    errors = []
    for root_dir in roots:
        root_dir = Path(root_dir)
        if not root_dir.is_dir():
            continue
        for manifest_path in sorted(root_dir.glob("*/manifest.json")):
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                meta = validate_manifest(manifest, manifest_path.parent)
                plugins.append(
                    Plugin(
                        meta["id"],
                        meta["name"],
                        meta["version"],
                        meta["api_version"],
                        meta["kinds"],
                        meta["description"],
                        str(manifest_path.parent),
                        meta["files"],
                        {"sandbox": meta["sandbox"]},
                    )
                )
            except (OSError, ValueError, json.JSONDecodeError, TypeError) as error:
                errors.append({"path": str(manifest_path), "error": str(error)})
    seen = {}
    for plugin in plugins:
        if plugin.id in seen:
            errors.append(
                {
                    "path": plugin.root,
                    "error": f"Duplicate plugin id {plugin.id!r} (already loaded from {seen[plugin.id]})",
                }
            )
        seen[plugin.id] = plugin.root
    unique = []
    used = set()
    for plugin in plugins:
        if plugin.id not in used:
            used.add(plugin.id)
            unique.append(plugin)
    return {"plugins": unique, "errors": errors}


def load_plugin_content(plugin, *, allow_code=False):
    """Load declared CSS/JSON data and optionally Python entry points inside the sandbox."""
    root = Path(plugin.root)
    data = {"styles": {}, "preflight_packs": {}, "blocks": {}, "renderers": {}}
    for key, relative in plugin.files.items():
        path = _inside(root, relative)
        if not path.is_file():
            raise ValueError(f"Missing plugin file for {plugin.id}: {relative}")
        suffix = path.suffix.lower()
        if suffix == ".css":
            data["styles"][key] = path.read_text(encoding="utf-8")
        elif suffix == ".json":
            if key == "preflight_pack" or "pack" in key:
                data["preflight_packs"][key] = json.loads(path.read_text(encoding="utf-8"))
            else:
                data[key] = json.loads(path.read_text(encoding="utf-8"))
        elif suffix == ".py":
            if not allow_code:
                data.setdefault("declared_code", []).append(key)
                continue
            spec = importlib.util.spec_from_file_location(f"mdprint_plugin_{plugin.id}_{key}", path)
            if spec is None or spec.loader is None:
                raise ValueError(f"Cannot load plugin module {key}")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            plugin.module = module
            exports = getattr(module, "EXPORTS", {})
            for name, callback in exports.items():
                kind = "renderers" if name.startswith("renderer") else "blocks"
                data[kind][name] = callback
    plugin.data.update(data)
    return data


def load_all_plugins(dirs=None, *, allow_code=False):
    discovery = discover_plugins(dirs)
    loaded = []
    errors = list(discovery["errors"])
    for plugin in discovery["plugins"]:
        try:
            load_plugin_content(plugin, allow_code=allow_code)
            loaded.append(plugin)
        except (OSError, ValueError, json.JSONDecodeError, ImportError, SyntaxError) as error:
            errors.append({"path": plugin.root, "error": str(error)})
    return {"plugins": loaded, "errors": errors}


def apply_plugin_styles(job, plugins):
    """Append loaded plugin CSS to job.css.extra_css; returns applied plugin ids."""
    applied = []
    for plugin in plugins:
        styles = plugin.data.get("styles", {})
        if not styles:
            continue
        css = "\n".join(
            f"/* plugin {plugin.id} {plugin.version}: {key} */\n{text}"
            for key, text in styles.items()
        )
        job.css.extra_css = (getattr(job.css, "extra_css", "") or "") + "\n" + css
        applied.append(plugin.id)
    return applied


__all__ = [
    "API_VERSION",
    "KINDS",
    "Plugin",
    "apply_plugin_styles",
    "discover_plugins",
    "load_all_plugins",
    "load_plugin_content",
    "plugin_dirs",
    "validate_manifest",
]
