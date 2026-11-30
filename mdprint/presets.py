"""Preset store: built-in presets plus editable user presets.

A preset carries **one kind** of settings:

``output``  the print set-up — mode, paper, imposition, marks, files
``format``  the look — columns, typography, margins, CSS

so an output preset and a format preset can be combined freely: pick "A7 booklet on A4"
and independently any look.  ``both`` is accepted for presets written before the split
(they are applied wholly, exactly as before).

A preset never carries the machine-specific parts: the input file list and the output
folder stay with the session.

Built-in presets ship in :mod:`mdprint.spec` and are read-only; user presets live in
``%LOCALAPPDATA%/mdprint/presets.json`` (or ``~/.mdprint/presets.json``) and may
shadow a built-in of the same name.  The GUI can apply, update, rename, delete,
import and export them.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .spec import (
    MODE_PRESETS,
    PRESET_ALIASES,
    PRESET_KIND,
    PRESET_KINDS,
    Job,
)

STORE_VERSION = 2
# Fields a preset may carry at all.
JOB_FIELDS = ("mode", "style_id", "content", "sheet", "css", "renderer", "keep_html",
              "name_suffix", "combine")
# Fields that stay with the session and are never taken from a preset.
SESSION_FIELDS = ("inputs", "output_dir", "open_after")
# Which part of a job each kind owns (a preset of that kind only ever touches these).
KIND_PARTS = {
    "output": ("mode", "sheet", "renderer", "keep_html", "name_suffix", "combine"),
    # `style_id` is the job-wide style fallback next to `css.style_id`: the look owns both
    "format": ("content", "css", "style_id"),
}
#: how a preset marks its kind inside the store
KIND_KEY = "kind"
KIND_ATTR = "_preset_kind"


#: presets a load had to skip, with the reason — a silently dropped preset looks to the user
#: like a preset that vanished, so `_read_store` records it and the front ends report it.
LAST_SKIPPED: list[tuple[str, str]] = []


def store_path() -> Path:
    """Location of the user preset file."""
    env = os.environ.get("MDPRINT_PRESETS")
    if env:
        return Path(env).expanduser()
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) / "mdprint" if base else Path.home() / ".mdprint"
    return root / "presets.json"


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
                pass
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
    """A fresh session: the default output set-up plus the default look (A4, 2 columns)."""
    from .spec import DEFAULT_FORMAT_PRESET, DEFAULT_OUTPUT_PRESET, preset
    base = preset(DEFAULT_OUTPUT_PRESET)
    return apply_to_job(base, preset(DEFAULT_FORMAT_PRESET), kind="format")


# --------------------------------------------------------------------------- kinds
def kind_of(blob: dict | None = None, name: str = "", job: Job | None = None) -> str:
    """The kind of a preset: declared first, then the built-in table, then inferred.

    Legacy presets carry no marker; they are classified by what they contain, and a
    preset that mixes both groups stays ``both`` (applied wholly, as before).
    """
    if isinstance(blob, dict):
        declared = str(blob.get(KIND_KEY, "") or "").strip().lower()
        if declared in PRESET_KINDS:
            return declared
    if name and name in PRESET_KIND:
        return PRESET_KIND[name]
    if job is not None:
        declared = str(job.__dict__.get(KIND_ATTR, "") or "").strip().lower()
        if declared in PRESET_KINDS:
            return declared
        blob = job.to_dict()
    if not isinstance(blob, dict):
        return "both"
    carries_out = any(part in blob for part in KIND_PARTS["output"])
    carries_fmt = any(part in blob for part in KIND_PARTS["format"])
    if carries_out and carries_fmt:
        return "both"
    if carries_fmt:
        return "format"
    return "output" if carries_out else "both"


def parts_for(kind: str | None) -> tuple[str, ...]:
    """Job parts a kind may touch (empty = everything, i.e. a "both" preset)."""
    return KIND_PARTS.get(str(kind or "").strip().lower(), ())


# --------------------------------------------------------------------------- capture/apply
def capture(job: Job, kind: str | None = None) -> Job:
    """Copy of a job without the session fields — what a preset stores.

    With a `kind`, only that group of settings is kept.
    """
    data = {k: v for k, v in job.to_dict().items() if k not in SESSION_FIELDS}
    parts = parts_for(kind)
    if parts:
        data = {k: v for k, v in data.items() if k in parts}
    copy = Job.from_dict(data)
    copy.__dict__[KIND_ATTR] = kind or job.__dict__.get(KIND_ATTR) or kind_of(job=job)
    return copy


def as_blob(job: Job, kind: str | None = None) -> dict:
    """Serialisable preset body: session fields out, one kind's settings only.

    The filter has to run on the *result*: a Job always carries every section (an
    unfilled one simply has defaults), so dropping keys from the input dict would leave
    the blob looking complete while the kind marker said "format".
    """
    effective = kind or job.__dict__.get(KIND_ATTR) or kind_of(job=job)
    blob = {k: v for k, v in capture(job).to_dict().items() if k not in SESSION_FIELDS}
    parts = parts_for(effective)
    if parts:
        blob = {k: v for k, v in blob.items() if k in parts}
    blob[KIND_KEY] = effective
    return blob


def apply_to_job(job: Job, preset: Job, kind: str | None = None) -> Job:
    """Copy a preset into `job`; `kind` limits it to one group of settings.

    Session fields (inputs, output folder, open-after) always stay with the job, and so
    does the other group when a kind is given — that is what makes an output preset and
    a format preset combinable.
    """
    keep = {k: getattr(job, k) for k in SESSION_FIELDS}
    effective_kind = kind or preset.__dict__.get(KIND_ATTR) or kind_of(job=preset)
    parts = parts_for(effective_kind)
    if parts:
        merged = job.to_dict()
        source = preset.to_dict()
        for part in parts:
            if part in source:
                merged[part] = source[part]
        new = Job.from_dict(merged)
    else:
        new = Job.from_dict(preset.to_dict())
    for k, v in keep.items():
        setattr(new, k, v)
    new.inputs = list(keep["inputs"] or [])
    # preserve any preview counter the front end keeps on the instance
    if "_preview_pages" in job.__dict__:
        new.__dict__["_preview_pages"] = job.__dict__["_preview_pages"]
    # NOTE: the preset kind is deliberately *not* copied onto the job — it describes a
    # stored preset, and a working job that remembered it would mislabel the next save
    return new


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
    out: dict[str, Job] = {}
    for name, data in (entries or {}).items():
        if isinstance(data, dict):
            try:
                job = Job.from_dict(data)
            except Exception as exc:            # a corrupt blob must not kill the store …
                LAST_SKIPPED.append((str(name), str(exc)))
                continue
            job.__dict__[KIND_ATTR] = kind_of(data, name)
            out[name] = job
    return out


def _write_store(presets: dict[str, Job]) -> Path:
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": STORE_VERSION,
               "presets": {name: as_blob(job) for name, job in presets.items()}}
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    return path


def user_presets() -> dict[str, Job]:
    return _read_store()


def builtin_presets() -> dict[str, Job]:
    out: dict[str, Job] = {}
    for name, job in MODE_PRESETS.items():
        copy = Job.from_dict(job.to_dict())
        copy.__dict__[KIND_ATTR] = PRESET_KIND.get(name, kind_of(job=job))
        out[name] = copy
    return out


def all_presets(kind: str | None = None) -> dict[str, Job]:
    """Built-ins first, user presets overriding by name; optionally one kind only.

    A ``both`` preset (written before the split) shows up in every list, because it
    really does set both groups.
    """
    merged = builtin_presets()
    merged.update(_read_store())
    # a legacy alias resolves to its canonical name instead of showing as a duplicate
    for alias, canonical in PRESET_ALIASES.items():
        merged.pop(alias, None)
    if kind:
        want = str(kind).strip().lower()
        merged = {n: j for n, j in merged.items()
                  if kind_of(job=j, name=n) in (want, "both")}
    return dict(sorted(merged.items()))


def presets_of_kind(kind: str) -> dict[str, Job]:
    return all_presets(kind)


def is_builtin(name: str) -> bool:
    return name in MODE_PRESETS


def get_preset(name: str) -> Job:
    name = PRESET_ALIASES.get(name, name)
    presets = all_presets()
    if name not in presets:
        raise KeyError(f"unknown preset {name!r}: {', '.join(sorted(presets))}")
    return presets[name]


def save_preset(name: str, job: Job, kind: str | None = None) -> Path:
    """Create or update a user preset (a built-in name gets shadowed)."""
    name = name.strip()
    if not name:
        raise ValueError("preset name must not be empty")
    presets = user_presets()
    presets[name] = capture(job, kind)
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
    presets[new] = presets.pop(old)
    return _write_store(presets)


def export_presets(path: str | Path, names: list[str] | None = None) -> Path:
    """Write the user presets (or a selection) to a shareable JSON file."""
    presets = user_presets()
    if names:
        presets = {k: v for k, v in presets.items() if k in names}
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": STORE_VERSION,
               "presets": {n: as_blob(j) for n, j in presets.items()}}
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    return path


def import_presets(path: str | Path, *, overwrite: bool = True) -> list[str]:
    """Merge presets from a JSON file; returns the names that were touched."""
    data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    entries = data.get("presets", data) if isinstance(data, dict) else {}
    presets = user_presets()
    touched: list[str] = []
    for name, blob in (entries or {}).items():
        if not isinstance(blob, dict):
            continue
        if name in presets and not overwrite:
            continue
        try:
            job = Job.from_dict(blob)
        except Exception as exc:                # … but it must not vanish without a word
            LAST_SKIPPED.append((str(name), str(exc)))
            continue
        job.__dict__[KIND_ATTR] = kind_of(blob, name)
        presets[name] = job
        touched.append(name)
    if touched:
        _write_store(presets)
    return sorted(touched)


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
    if kind == "format":
        return (f"{columns_text(content.columns):15} {origin:8} "
                f"{kind_text(kind):11} style {preset.css.style_id or 'catalogue default'}")
    return (f"{preset.mode:10} {sheet.paper.upper():5} {sheet.orientation:9} "
            f"{columns_text(content.columns):15}"
            f"{', duplex' if sheet.duplex else ''} · {origin} · {kind_text(kind)}")
