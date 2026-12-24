"""Licensing and component inventory for a packaged or running mdprint (M01/M12).

The inventory reports what is actually available: mdprint's own version and schema
metadata, the Python runtime, installed Python components with their declared
licences, and the availability/version of the optional rendering runtimes
(Chromium, Vivliostyle and WeasyPrint).  It never contacts the network and never
includes absolute home paths, so it is safe to attach to a release report.
"""
from __future__ import annotations

import importlib.metadata as metadata
import platform
import sys
from pathlib import Path

#: Distribution names to report, with the role and whether a render path needs them.
COMPONENT_ROLES = {
    "mdprint": ("application", True),
    "PySide6": ("Qt desktop workbench (optional)", False),
    "PySide6-Essentials": ("Qt desktop workbench (optional)", False),
    "pymupdf": ("PDF reading, measurement and comparison", True),
    "weasyprint": ("HTML/CSS → PDF renderer (optional)", False),
    "tinycss2": ("CSS parsing", False),
    "cssselect2": ("CSS selector matching", False),
    "tinyhtml5": ("HTML5 parsing for WeasyPrint", False),
    "pyphen": ("Hyphenation dictionaries", False),
    "fonttools": ("Font inspection/subsetting support", False),
    "lxml": ("XML/HTML support", False),
    "pillow": ("Image support", False),
    "cffi": ("WeasyPrint ABI bindings", False),
    "pydyf": ("PDF writer for WeasyPrint", False),
    "pyinstaller": ("Portable packaging (build-time)", False),
    "ruff": ("Lint (build-time)", False),
}

_ALIASES = {
    "pymupdf": ("PyMuPDF", "pymupdf"),
    "pyinstaller": ("PyInstaller", "pyinstaller"),
    "pillow": ("Pillow", "pillow"),
    "fonttools": ("fonttools",),
    "ruff": ("ruff",),
    "pyyaml": ("PyYAML",),
}


def _norm(name: str) -> str:
    return name.strip().lower().replace("_", "-").replace(".", "-")


def _distributions() -> dict[str, metadata.Distribution]:
    table = {}
    for dist in metadata.distributions():
        name = dist.metadata.get("Name") or ""
        if name:
            table.setdefault(_norm(name), dist)
    return table


def _dist_for(name: str, table: dict[str, metadata.Distribution]):
    candidates = _ALIASES.get(_norm(name), (name,))
    for candidate in (name, *candidates):
        dist = table.get(_norm(candidate))
        if dist is not None:
            return dist
    return None


def _license_text(dist) -> str:
    if dist is None:
        return ""
    meta = dist.metadata
    for key in ("License-Expression", "License"):
        value = (meta.get(key) or "").strip()
        if value and "\n" not in value and len(value) <= 120:
            return value
    classifiers = meta.get_all("Classifier") or []
    for classifier in classifiers:
        if classifier.startswith("License ::"):
            return classifier.split("::")[-1].strip()
    classifiers = [c.split("::")[-1].strip() for c in classifiers
                   if c.startswith("License ::" )]
    return ", ".join(classifiers) if classifiers else "see distribution metadata"


def _version_of(dist) -> str:
    if dist is None:
        return ""
    return str(dist.version or "")


def _component_rows() -> list[dict]:
    table = _distributions()
    rows = []
    for name, (role, required) in COMPONENT_ROLES.items():
        if name == "mdprint":
            import mdprint

            rows.append({"name": "mdprint", "version": getattr(mdprint, "__version__", "unknown"),
                         "license": "see LICENSE", "role": role, "required": required,
                         "installed": True})
            continue
        dist = _dist_for(name, table)
        rows.append({
            "name": name,
            "version": _version_of(dist),
            "license": _license_text(dist),
            "role": role,
            "required": required,
            "installed": dist is not None,
        })
    return rows


def _vivliostyle_details() -> dict:
    info = {"available": False, "version": "", "bundled": False, "browser": ""}
    try:
        from . import vivliostyle
        command, cwd = vivliostyle.runtime()
    except Exception:
        return info
    if not command:
        return info
    executable = Path(command[0])
    info["available"] = executable.exists()
    if not info["available"]:
        return info
    # The bundled CLI has a package.json beside the CLI entry point in the staged tree.
    root = executable.parent
    for candidate in (root.parent / "package.json", root / "package.json",
                      Path(cwd) / "package.json" if cwd else None):
        if candidate is None or not candidate.is_file():
            continue
        try:
            import json
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("name") in {"vivliostyle", "vivliostyle-cli"}:
            info["version"] = str(data.get("version") or "")
            break
    info["bundled"] = "vivliostyle" in str(executable).replace("\\", "/").lower()
    try:
        browser_path = Path(cwd) / "browser" if cwd else None
    except TypeError:
        browser_path = None
    if browser_path is not None and browser_path.is_dir():
        info["browser"] = "chromium (bundled)"
    return info


def _renderer_rows() -> dict:
    from . import render

    browser = render.find_browser()
    chromium = {"available": browser is not None,
                "executable": Path(browser).name if browser else "",
                "version": "", "bundled": False}
    if browser:
        chromium["bundled"] = "vivliostyle" in str(browser).replace("\\", "/").lower()
    weasy_version = ""
    try:
        import weasyprint
        weasy_version = str(getattr(weasyprint, "__version__", "") or "")
    except Exception:
        pass
    if not weasy_version:
        dist = _dist_for("weasyprint", _distributions())
        weasy_version = _version_of(dist)
    viv = _vivliostyle_details()
    return {
        "chromium": chromium,
        "weasyprint": {"available": bool(weasy_version), "version": weasy_version},
        "vivliostyle": viv,
    }


def build_inventory() -> dict:
    """Return the JSON-serialisable component inventory (no secrets, no absolute paths)."""
    import mdprint

    from . import settings_schema, tokens
    from .spec import JOB_SCHEMA_VERSION

    components = _component_rows()
    return {
        "inventory_version": 1,
        "mdprint": {
            "version": getattr(mdprint, "__version__", "unknown"),
            "schema_version": JOB_SCHEMA_VERSION,
            "token_version": getattr(tokens, "TOKEN_VERSION", None),
            "token_count": len(settings_schema.fields.REGISTRY.all()),
            "registry_hash": settings_schema.registry_hash(),
            "frozen": bool(getattr(sys, "frozen", False)),
        },
        "python": {
            "version": sys.version.split()[0],
            "implementation": platform.python_implementation(),
            "platform": platform.system(),
            "machine": platform.machine(),
        },
        "components": components,
        "renderers": _renderer_rows(),
        "notes": [
            "Optional renderers: Chromium can be system-installed or bundled; "
            "Vivliostyle requires Node plus Chromium; WeasyPrint requires GTK/Pango on Windows.",
            "Licence strings come from installed distribution metadata; review the "
            "full licence files before redistribution.",
        ],
    }


def format_inventory(inventory: dict) -> str:
    """Human-readable inventory for release notes and support."""
    meta = inventory.get("mdprint") or {}
    lines = [
        f"mdprint inventory — mdprint {meta.get('version')}",
        f"  schema {meta.get('schema_version')} · tokens {meta.get('token_count')} "
        f"(v{meta.get('token_version')}) · registry {str(meta.get('registry_hash', ''))[:12]}… "
        f"· frozen={meta.get('frozen')}",
        "Components:",
    ]
    for row in inventory.get("components") or []:
        status = row.get("version") or "not installed"
        lines.append(f"  {row['name']:<22} {status:<14} {row.get('license', '')}")
    renderers = inventory.get("renderers") or {}
    lines.append("Renderers:")
    chromium = renderers.get("chromium") or {}
    lines.append(f"  chromium               {'found' if chromium.get('available') else 'missing'}"
                 f" {chromium.get('executable', '')}"
                 f"{' (bundled)' if chromium.get('bundled') else ''}")
    weasy = renderers.get("weasyprint") or {}
    lines.append(f"  weasyprint             {'found' if weasy.get('available') else 'missing'}"
                 f" {weasy.get('version', '')}")
    viv = renderers.get("vivliostyle") or {}
    lines.append(f"  vivliostyle            {'found' if viv.get('available') else 'missing'}"
                 f" {viv.get('version', '')}{' (bundled)' if viv.get('bundled') else ''}")
    return "\n".join(lines)
