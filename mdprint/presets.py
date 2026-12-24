"""Read independent imposition and style recipes, including legacy mixed stores."""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

from .preset_scope import (
    CSS_PRESET_KEYS,
    STYLE_MODULES,
    VARIABLE_GROUPS,
    compose,
    entries,
    group_keys,
    module_keys,
    owner,
    project,
)
from .spec import (
    MODE_PRESETS,
    PRESET_ALIASES,
    PRESET_KIND,
    PRESET_KINDS,
    Job,
)

STORE_VERSION = 3
SESSION_FIELDS = ("inputs", "output_dir", "open_after")
#: how a preset marks its kind inside the store
KIND_KEY = "kind"
KIND_ATTR = "_preset_kind"
MODULE_ATTR = "_style_module"
GROUP_ATTR = "_preset_group"
ID_ATTR = "_preset_id"
IDENTITIES_KEY = "preset_ids"
_BUILTIN_MODULES = {
    "Ruled tables": ("tables", {"table_rules": "all", "table_banding": "shade"}),
    "Compact tables": ("tables", {"table_scale": 0.9, "cell_pad_mm": 0.4}),
    "Wrapped code": ("code", {"code_wrap": True, "code_line_numbers": False}),
    "Keep blocks together": ("blocks", {
        "keep_figures_together": True, "keep_quotes_together": True, "keep_lists_together": True,
    }),
}


#: presets a load had to skip, with the reason — a silently dropped preset looks to the user
#: like a preset that vanished, so `_read_store` records it and the front ends report it.
LAST_SKIPPED: list[tuple[str, str]] = []


def store_path() -> Path:
    """Location of the user preset file."""
    env = os.environ.get("MDPRINT_PRESETS")
    if env:
        return Path(env).expanduser()
    from . import paths
    return paths.config_dir() / "presets.json"


def locks_path() -> Path:
    """Location of the lock file (which job fields a preset may not overwrite)."""
    env = os.environ.get("MDPRINT_LOCKS")
    if env:
        return Path(env).expanduser()
    return store_path().parent / "locks.json"


def load_locks() -> set[str]:
    """Field keys that presets must leave alone."""
    path = locks_path()
    if not path.is_file():
        return set()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return set()
    if isinstance(raw, dict):
        raw = raw.get("locked", [])
    return {str(k) for k in (raw or []) if str(k).strip()}


def save_locks(keys) -> Path:
    """Persist the lock set (an empty set removes the file)."""
    path = locks_path()
    keys = sorted({str(k) for k in keys if str(k).strip()})
    if not keys:
        if path.is_file():
            try:
                path.unlink()
            except OSError:
                pass                     # the lock file is already gone; nothing to remove
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": STORE_VERSION, "locked": keys},
                               indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def heading() -> dict:
    """Short summary of the lock store for the CLI/logs."""
    keys = sorted(load_locks())
    return {"path": str(locks_path()), "count": len(keys), "locked": keys}


def default_job() -> Job:
    """A fresh session: A4, one sheet per page, 4 text columns (default look preset)."""
    from .spec import DEFAULT_FORMAT_PRESET, DEFAULT_OUTPUT_PRESET, preset
    base = preset(DEFAULT_OUTPUT_PRESET)
    return apply_to_job(base, preset(DEFAULT_FORMAT_PRESET), kind="format")


# --------------------------------------------------------------------------- kinds
def kind_of(blob: dict | None = None, name: str = "", job: Job | None = None) -> str:
    """Legacy unmarked entries are inferred from their actual fields, even for shadows."""
    if job is not None:
        declared = getattr(job, KIND_ATTR, None)
        if declared:
            return declared
    if blob is not None:
        declared = blob.get(KIND_KEY)
        if declared in (*PRESET_KINDS, "both"):
            return declared
        kinds = {owner(key) for key, _ in entries(blob)} - {"job"}
        return kinds.pop() if len(kinds) == 1 else "both"
    return PRESET_KIND.get(name, "both")


def capture(job: Job, kind: str | None = None) -> Job:
    """Snapshot for a worker or capture one side of a recipe."""
    module = style_module(job)
    data = project(job, kind, module=module) if kind else job.to_dict()
    for key in SESSION_FIELDS:
        data.pop(key, None)
    copy = Job.from_dict(data)
    if kind:
        setattr(copy, KIND_ATTR, kind)
        if module:
            setattr(copy, MODULE_ATTR, module)
        if group := style_group(job):
            setattr(copy, GROUP_ATTR, group)
        if hasattr(job, "_preset_fields"):
            copy.__dict__["_preset_fields"] = frozenset(key for key, _ in entries(data))
        if identity := getattr(job, ID_ATTR, ""):
            setattr(copy, ID_ATTR, identity)
    return copy


def as_blob(job: Job, kind: str | None = None) -> dict:
    kind = kind or kind_of(job=job)
    if kind == "both":
        # Preserve the original mixed entry on unrelated saves and exports.
        if "_legacy_blob" not in job.__dict__:
            raise ValueError("Choose imposition or style for a working job")
        return job.__dict__["_legacy_blob"]
    module = style_module(job)
    blob = {**project(job, kind, module=module, group=style_group(job)), KIND_KEY: kind}
    if module:
        blob["module"] = module
    if group := style_group(job):
        blob["group"] = group
    return blob


def style_module(job: Job | None) -> str:
    return getattr(job, MODULE_ATTR, "")


def style_group(job: Job | None) -> str:
    return getattr(job, GROUP_ATTR, "") if job is not None else ""


def legacy_identity(name: str) -> str:
    """Give presets created before identities a repeatable starting identifier."""
    return uuid5(NAMESPACE_URL, f"mdprint:preset:{name}").hex


def identity(name: str, job: Job) -> str:
    return getattr(job, ID_ATTR, f"builtin:{name}")


def apply_to_job(job: Job, preset: Job, kind: str | None = None, *, locks=()) -> Job:
    declared = kind_of(job=preset)
    if style_module(preset):
        raise ValueError("Apply this preset as a style module.")
    if kind and declared not in ("both", kind):
        raise ValueError(f"Expected {kind_text(kind)}, got {kind_text(declared)}")
    return compose(job, preset, kind or declared, locks)[0]


def selected(job: Job, imposition: str = "", format_preset: str = "", modules=()) -> Job:
    for kind, name in (("output", imposition), ("format", format_preset)):
        if name:
            job = apply_to_job(job, get_preset(name), kind)
    for name in modules:
        job, _ = compose_module(job, get_preset(name))
    return job


def compose_module(job: Job, recipe: Job, locks=(), *, trace=None):
    module = style_module(recipe)
    if not module:
        raise ValueError("Choose a modular style preset.")
    return compose(job, recipe, "format", locks, trace=trace)


def _decode(data: dict) -> Job:
    kind = kind_of(data)
    job = Job.from_dict(data)
    actual = dict(entries(job.to_dict()))
    supplied = {key for key, _ in entries(data) if key in actual and owner(key) != "job"}
    module = data.get("module", "")
    if module:
        if kind != "format":
            raise ValueError("A style module must be a format preset.")
        supplied &= module_keys(module)
        if not isinstance(job.css.module_css, dict):
            raise ValueError("Expected CSS declarations by module scope.")
        if module not in job.css.module_css:
            supplied.discard("css.module_css")
            job.css.module_css = {}
        else:
            job.css.module_css = {module: job.css.module_css[module]}
        if not supplied:
            raise ValueError("The style module contains no settings in its scope.")
        setattr(job, MODULE_ATTR, module)
    if kind == "css":
        supplied &= CSS_PRESET_KEYS
        group = str(data.get("group", "") or "")
        if group:
            if group not in VARIABLE_GROUPS:
                raise ValueError(f"Unknown variable group {group!r}")
            supplied &= {"css.variables"}
            allowed = group_keys(group)
            job.css.variables = {name: value for name, value in job.css.variables.items()
                                 if name in allowed}
            if not supplied or not job.css.variables:
                raise ValueError("The variable group preset contains no settings in its scope.")
            job.css.extra_css = ""
            job.css.extra_css_file = ""
            job.css.module_css = {}
            job.css.disable_base_css = False
            job.css.disable_style_css = False
            job.__dict__["_preset_fields"] = frozenset({"css.variables"})
            setattr(job, GROUP_ATTR, group)
            job = capture(job, "css")
            setattr(job, KIND_ATTR, "css")
            setattr(job, GROUP_ATTR, group)
            return job
        if not supplied:
            raise ValueError("The CSS preset contains no settings in its scope.")
        job.__dict__["_preset_fields"] = frozenset(supplied)
        job = capture(job, "css")
        setattr(job, KIND_ATTR, "css")
        return job
    if kind in PRESET_KINDS:
        # Some version 2 output recipes had headers and other formatting in their
        # sheet fields. Retain the authored values in the style picker as well.
        defaults = dict(entries(Job().to_dict()))
        crossover = {key for key in supplied if owner(key) != kind
                     and actual[key] != defaults[key]}
        if crossover:
            supplied = {key for key in supplied if owner(key) == kind} | crossover
            kind = "both"
    job.__dict__["_preset_fields"] = frozenset(supplied)
    if kind == "both":
        job.__dict__["_legacy_blob"] = data
    else:
        job = capture(job, kind)
    setattr(job, KIND_ATTR, kind)
    return job


# --------------------------------------------------------------------------- store
def _read_store() -> dict[str, Job]:
    path = store_path()
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    entries = raw.get("presets", raw) if isinstance(raw, dict) else {}
    identities = raw.get(IDENTITIES_KEY, {}) if isinstance(raw, dict) and "presets" in raw else {}
    if not isinstance(identities, dict):
        identities = {}
    out: dict[str, Job] = {}
    for name, data in (entries.items() if isinstance(entries, dict) else ()):
        if isinstance(data, dict):
            try:
                job = _decode(data)
                stored_id = identities.get(name)
                setattr(job, ID_ATTR, stored_id if isinstance(stored_id, str) and stored_id
                        else legacy_identity(name))
            except Exception as exc:            # a corrupt blob must not kill the store …
                LAST_SKIPPED.append((str(name), str(exc)))
                continue
            out[name] = job
    return out


def _history():
    if not store_path().is_file():
        return {}
    raw = json.loads(store_path().read_text(encoding="utf-8"))
    return raw.get("history", {}) if isinstance(raw, dict) and "presets" in raw else {}


def revisions(name):
    job = user_presets()[name]
    return _history().get(identity(name, job), [])


def restore_revision(name, revision, expected):
    custom = user_presets()
    job = custom[name]
    if as_blob(job) != expected or revision not in revisions(name):
        raise ValueError("This preset changed. Reopen the history.")
    restored = _decode(revision)
    if _import_scope(restored) != _import_scope(job) or kind_of(job=restored) != "format":
        raise ValueError("Choose a revision of the same style or module.")
    restored.validate()
    setattr(restored, ID_ATTR, identity(name, job))
    custom[name] = restored
    return _write_store(custom)


def _write_store(presets: dict[str, Job]) -> Path:
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": STORE_VERSION,
        "presets": {name: as_blob(job) for name, job in presets.items()},
        IDENTITIES_KEY: {name: identity(name, job) for name, job in presets.items()},
    }
    previous = {identity(name, job): as_blob(job) for name, job in _read_store().items()}
    history = _history()
    payload["history"] = {}
    for name, job in presets.items():
        key = identity(name, job)
        if kind_of(job=job) != "format":
            continue
        records = history.get(key, [])
        if key in previous and previous[key] != payload["presets"][name]:
            records = [previous[key], *records][:25]
        if records:
            payload["history"][key] = records
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".presets-", delete=False) as file:
        pending = Path(file.name)
        try:
            file.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
        except Exception:
            file.close()
            pending.unlink(missing_ok=True)
            raise
    try:
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)
    return path


def user_presets() -> dict[str, Job]:
    return _read_store()


def builtin_presets() -> dict[str, Job]:
    out: dict[str, Job] = {}
    for name, job in MODE_PRESETS.items():
        copy = Job.from_dict(job.to_dict())
        copy.__dict__[KIND_ATTR] = PRESET_KIND.get(name, kind_of(job=job))
        out[name] = copy
    for name, (module, settings) in _BUILTIN_MODULES.items():
        out[name] = _decode({"kind": "format", "module": module, "content": settings})
    return out


def all_presets(kind: str | None = None) -> dict[str, Job]:
    """Built-ins first, user presets overriding by name; optionally one kind only.

    A legacy mixed preset appears in both lists with the selected scope.
    """
    merged = builtin_presets()
    merged.update(_read_store())
    # a legacy alias resolves to its canonical name instead of showing as a duplicate
    for alias in PRESET_ALIASES:
        merged.pop(alias, None)
    if kind:
        want = str(kind).strip().lower()
        merged = {n: capture(j, want) for n, j in merged.items()
                  if not style_module(j) and kind_of(job=j, name=n) in (want, "both")}
    return dict(sorted(merged.items()))


def presets_of_kind(kind: str) -> dict[str, Job]:
    return all_presets(kind)


def is_builtin(name: str) -> bool:
    return name in MODE_PRESETS or name in _BUILTIN_MODULES


def get_preset(name: str) -> Job:
    name = PRESET_ALIASES.get(name, name)
    presets = all_presets()
    if name not in presets:
        raise KeyError(f"unknown preset {name!r}: {', '.join(sorted(presets))}")
    return presets[name]


def save_preset(name: str, job: Job, kind: str | None = None, *, module: str = "",
                group: str = "") -> Path:
    """Create or update a user preset (a built-in name gets shadowed)."""
    name = name.strip()
    if not name:
        raise ValueError("preset name must not be empty")
    presets = user_presets()
    kind = kind or kind_of(job=job)
    if kind not in PRESET_KINDS:
        raise ValueError("Choose imposition or style when saving a preset")
    if module and kind != "format":
        raise ValueError("A style module must be a format preset.")
    if group and kind != "css":
        raise ValueError("A variable group preset must be a CSS preset.")
    if module and group:
        raise ValueError("Choose either a style module or a variable group.")
    prior = all_presets().get(name)
    if prior and (style_module(prior) != module or style_group(prior) != group):
        raise ValueError("This name belongs to another preset scope.")
    existing = kind_of(job=presets.get(name), name=name)
    if name in presets and existing == "both":
        raise ValueError("Use Save as with a new name to preserve this mixed preset")
    if existing not in (kind, "both"):
        raise ValueError("This name belongs to the other preset group")
    if group:
        snapshot = _decode({**project(job, "css", group=group), KIND_KEY: "css",
                            "group": group})
    else:
        snapshot = (_decode({**project(job, kind, module=module), KIND_KEY: kind, "module": module})
                    if module else capture(job, kind))
    setattr(snapshot, ID_ATTR, identity(name, presets[name]) if name in presets else uuid4().hex)
    presets[name] = snapshot
    return _write_store(presets)


def delete_preset(name: str) -> bool:
    """Remove a user preset. Built-ins can only be shadowed, never deleted."""
    presets = user_presets()
    if name not in presets:
        return False
    del presets[name]
    _write_store(presets)
    return True


def rename_preset(old: str, new: str) -> Path:
    presets = user_presets()
    if old not in presets:
        raise KeyError(f"no user preset {old!r}")
    new = new.strip()
    if not new:
        raise ValueError("preset name must not be empty")
    if new != old and (new in PRESET_ALIASES or new in all_presets()):
        raise ValueError(f"A preset named {new!r} already exists.")
    presets[new] = presets.pop(old)
    return _write_store(presets)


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

    from .styles import base_css_text, get_style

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


def columns_text(columns: int) -> str:
    if not columns:
        return "style default"
    return "1 column" if columns == 1 else f"{columns} columns"


def kind_text(kind: str) -> str:
    return {"output": "print set-up", "format": "look", "both": "combined"}.get(kind, kind)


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
