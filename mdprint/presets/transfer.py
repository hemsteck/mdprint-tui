"""Preset export/import/describe helpers; re-exported by the presets package."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from ..preset_scope import STYLE_MODULES
from ..spec import PRESET_ALIASES, PRESET_KINDS, Job
from . import (
    ID_ATTR,
    LAST_SKIPPED,
    STORE_VERSION,
    _decode,
    _write_store,
    all_presets,
    as_blob,
    builtin_presets,
    capture,
    identity,
    is_builtin,
    kind_of,
    style_module,
    user_presets,
)
from .text import columns_text, kind_text


def export_presets(path: str | Path, names: list[str] | None = None) -> Path:
    """Write the user presets (or a selection) to a shareable JSON file."""
    presets = user_presets()
    if names:
        presets = {k: v for k, v in all_presets().items() if k in names}
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": STORE_VERSION,
               "presets": {n: as_blob(j) for n, j in presets.items()}}
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    return path


def export_style_archive(job: Job, path: str | Path) -> Path:
    """Export a style recipe and its CSS catalogue without job paths or font files."""
    from zipfile import ZIP_DEFLATED, ZipFile

    from ..styles import base_css_text, get_style

    style = get_style(job.effective_style_id(), job.css.style_dir or None)
    blob = as_blob(job, "format")
    css = blob.setdefault("css", {})
    css["style_id"] = style.id
    if job.css.extra_css_file:
        extra = Path(job.css.extra_css_file).expanduser().read_text(encoding="utf-8")
        css["extra_css"] = extra + "\n" + job.css.extra_css
    recipe = {"version": STORE_VERSION, "presets": {style.name: blob}}
    catalogue = {**style.as_dict(), "file": "style.css"}
    destination = Path(path).expanduser()
    with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("preset.json", json.dumps(recipe, indent=2, ensure_ascii=False))
        archive.writestr("styles/catalog.json", json.dumps([catalogue], indent=2, ensure_ascii=False))
        archive.writestr("styles/style.css", style.text)
        archive.writestr("styles/00_base.css", base_css_text(style.path.parent if style.path else None))
        archive.writestr("README.txt",
                         "Point the job's Style folder at the styles directory. "
                         "Import preset.json with mdprint preset-import and apply the style preset.\n"
                         "Use the Font folder setting to locate any custom families on this machine.\n")
    return destination


def _import_scope(job: Job) -> tuple[str, str]:
    return kind_of(job=job), style_module(job)


@dataclass(frozen=True)
class PresetImport:
    incoming: dict[str, Job]
    existing: dict[str, Job]
    rejected: tuple[tuple[str, str], ...]

    def conflict(self, name: str) -> str:
        """Explain why an incoming preset cannot be imported under its own name."""
        if name in PRESET_ALIASES:
            return "This name is reserved for a built-in alias."
        prior = self.existing.get(name)
        if prior and _import_scope(prior) != _import_scope(self.incoming[name]):
            return "This name belongs to another preset scope."
        return ""

    def validate(self, destinations: dict[str, str]) -> None:
        used = set()
        for incoming, name in destinations.items():
            if incoming not in self.incoming:
                raise ValueError(f"Unknown preset “{incoming}” in this import.")
            if not name or name != name.strip():
                raise ValueError(f"Enter a destination name for “{incoming}”.")
            if name in used:
                raise ValueError(f"More than one preset targets “{name}”.")
            used.add(name)
            if name == incoming:
                if reason := self.conflict(incoming):
                    raise ValueError(f"“{name}” · {reason}")
            elif name in self.existing or name in PRESET_ALIASES:
                raise ValueError(f"“{name}” already exists. Choose a new name.")


def review_import(path: str | Path) -> PresetImport:
    """Decode a preset archive and list conflicts without writing the preset store."""
    data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    source = data.get("presets", data) if isinstance(data, dict) else None
    if not isinstance(source, dict):
        raise ValueError("Expected a mapping of preset names to settings")
    incoming, rejected = {}, []
    for name, blob in source.items():
        try:
            if not name or name != name.strip() or not isinstance(blob, dict):
                raise ValueError("A preset needs a name and a settings object.")
            job = _decode(blob)
            if not getattr(job, "_preset_fields", ()):
                raise ValueError("No compatible preset settings were found.")
            incoming[name] = job
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            rejected.append((name, str(error)))
    return PresetImport(incoming, all_presets(), tuple(rejected))


def apply_import(review: PresetImport, destinations: dict[str, str]) -> list[str]:
    """Apply the reviewed choices together, guarding against changes to the targets."""
    review.validate(destinations)
    if not destinations:
        return []
    custom = user_presets()
    existing = {**builtin_presets(), **custom}
    for name in destinations.values():
        old, current = review.existing.get(name), existing.get(name)
        if ((old is None) != (current is None) or
                (old and current and (identity(name, old), as_blob(old)) !=
                 (identity(name, current), as_blob(current)))):
            raise ValueError(f"Preset “{name}” changed. Reopen the import review.")
    for source, name in destinations.items():
        job = _decode(as_blob(review.incoming[source]))
        setattr(job, ID_ATTR, identity(name, custom[name]) if name in custom else uuid4().hex)
        custom[name] = job
    _write_store(custom)
    return sorted(destinations.values())


def import_presets(path: str | Path, *, overwrite: bool = True) -> list[str]:
    """Import compatible entries without a dialog for command-line callers."""
    review = review_import(path)
    LAST_SKIPPED.extend(review.rejected)
    incoming = dict(review.incoming)
    for name, job in review.incoming.items():
        prior = review.existing.get(name)
        if prior and kind_of(job=job) == "both" and not style_module(prior):
            scope = kind_of(job=prior)
            if scope in PRESET_KINDS:
                # Older files may hold the complete job. Keep the scope of the target preset.
                incoming[name] = capture(job, scope)
    review = PresetImport(incoming, review.existing, review.rejected)
    destinations = {}
    for name in review.incoming:
        prior = review.existing.get(name)
        if reason := review.conflict(name):
            LAST_SKIPPED.append((name, reason))
        elif overwrite or prior is None:
            destinations[name] = name
    return apply_import(review, destinations)



def describe(name: str, preset: Job) -> str:
    """One-line summary used by the GUI list and the CLI."""
    sheet = preset.sheet
    content = preset.content
    kind = kind_of(job=preset, name=name)
    origin = "built-in" if is_builtin(name) else "own"
    if module := style_module(preset):
        return f"{STYLE_MODULES[module][0]} style module · {origin}"
    if kind == "format":
        return (f"{columns_text(content.columns):15} {origin:8} "
                f"{kind_text(kind):11} style {preset.css.style_id or 'catalogue default'}")
    return (f"{preset.mode:10} {sheet.paper.upper():5} {sheet.orientation:9}"
            f"{' · duplex' if sheet.duplex else ''} · {origin} · {kind_text(kind)}")
