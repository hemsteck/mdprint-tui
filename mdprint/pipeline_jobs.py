"""Job-file helpers split out of pipeline.py to keep the build module under budget."""
from __future__ import annotations

from pathlib import Path

from .spec import Job


def _unique(path: Path) -> Path:
    if not path.exists():
        return path
    i = 2
    while True:
        cand = path.with_name(f"{path.stem}_{i}{path.suffix}")
        if not cand.exists():
            return cand
        i += 1


#: Job keys that describe *where/how it ran*, not the setting: a delta must ignore them.
_COSMETIC_KEYS = frozenset({"inputs", "output_dir", "open_after", "setting_sources"})


def _flatten(data: dict, prefix: str = "") -> dict:
    """Nested spec dicts → dotted leaf keys (`content.columns`), so a diff reads plainly."""
    out: dict = {}
    for key, value in (data or {}).items():
        name = f"{prefix}{key}"
        if isinstance(value, dict):
            out.update(_flatten(value, name + "."))
        else:
            out[name] = value
    return out


def settings_delta(previous: Job, current: Job) -> str:
    """One line naming the settings that changed between two jobs, or "" when none did.

    Cosmetic keys (the input path, the output folder, open-after) are ignored: they say
    nothing about what a build produced.  Only the last segment of a key is shown, the way
    the setting is spoken about (`pages_per_sheet 4 → 2`, not `sheet.pages_per_sheet`).
    """
    old, new = _flatten(previous.to_dict()), _flatten(current.to_dict())
    changes: list[str] = []
    for key in sorted(set(old) | set(new)):
        if key.split(".", 1)[0] in _COSMETIC_KEYS:
            continue
        before, after = old.get(key), new.get(key)
        if before != after:
            changes.append(f"{key.rpartition('.')[2]} {before} → {after}")
    if not changes:
        return ""
    return "changed since the last build: " + ", ".join(changes)


def job_delta(job_path: Path, current: Job) -> str:
    """The delta against the job JSON already written at `job_path`, or "" if there is none."""
    if not job_path.is_file():
        return ""
    try:
        previous = Job.load(job_path)
    except Exception:                    # a corrupt/hand-edited job file is not worth failing a build
        return ""
    try:
        return settings_delta(previous, current)
    except Exception:                    # a delta is a courtesy; never let it break the build
        return ""


def keep_previous_job(job_path: Path, prev_path: Path) -> None:
    """Copy the job JSON about to be replaced to `prev_path` (best effort)."""
    try:
        prev_path.write_bytes(job_path.read_bytes())
    except OSError:
        pass  # a missing .prev only costs the *next* delta; never fail the build over it
