"""Pure job document operations: clone, diff, merge and patch.

These APIs replace repeated ``Job.from_dict(job.to_dict())`` copies and ad-hoc
attribute edits.  Runtime-only fields (``field_provenance``, ``setting_sources`` and
private migration markers) never appear in a diff and are not merged.
"""
from __future__ import annotations

import copy
import dataclasses
import json
import re
from dataclasses import dataclass, field
from typing import Any

_RUNTIME_FIELDS = frozenset({"field_provenance", "setting_sources"})
_SIMPLE_KEY = re.compile(r"^[A-Za-z0-9_:-]+$")


class _Missing:
    def __repr__(self) -> str:
        return "<missing>"


MISSING = _Missing()


class MergeConflict(ValueError):
    """Raised when ``prefer="raise"`` and two branches changed the same path."""

    def __init__(self, conflicts: list["Change"]):
        self.conflicts = list(conflicts)
        self.paths = tuple(change.path for change in self.conflicts)
        detail = "; ".join(f"{change.path} ({change.old!r} → {change.new!r})" for change in self.conflicts)
        super().__init__(f"Merge conflicts: {detail}")


@dataclass(frozen=True)
class Change:
    """One value difference at a dotted/bracketed job path."""

    path: str
    old: Any = None
    new: Any = None
    old_present: bool = True
    new_present: bool = True

    def to_dict(self) -> dict:
        return {"path": self.path, "old": self.old, "new": self.new,
                "old_present": self.old_present, "new_present": self.new_present}

    @classmethod
    def from_dict(cls, data: dict) -> "Change":
        return cls(str(data["path"]), data.get("old"), data.get("new"),
                   bool(data.get("old_present", True)), bool(data.get("new_present", True)))

    def inverse(self) -> "Change":
        return Change(self.path, self.new if self.new_present else None,
                      self.old if self.old_present else None,
                      self.new_present, self.old_present)

    def __bool__(self) -> bool:
        return self.old != self.new or self.old_present != self.new_present


@dataclass(frozen=True)
class JobDiff:
    """Ordered job changes; empty diffs are falsey."""

    changes: tuple[Change, ...] = field(default_factory=tuple)

    def __bool__(self) -> bool:
        return bool(self.changes)

    def __len__(self) -> int:
        return len(self.changes)

    def __iter__(self):
        return iter(self.changes)

    def paths(self) -> list[str]:
        return [change.path for change in self.changes]

    def to_dict(self) -> dict:
        return {"changes": [change.to_dict() for change in self.changes]}

    @classmethod
    def from_dict(cls, data) -> "JobDiff":
        if isinstance(data, cls):
            return data
        entries = data.get("changes", []) if isinstance(data, dict) else data
        return cls(tuple(change if isinstance(change, Change) else Change.from_dict(change)
                         for change in (entries or [])))

    def inverse(self) -> "JobDiff":
        return JobDiff(tuple(change.inverse() for change in self.changes))

    def apply(self, job):
        return job.apply_patch(self)


def _join(prefix: str, key: str) -> str:
    if not prefix:
        return key if _SIMPLE_KEY.match(key) else f"[{json.dumps(key)}]"
    if _SIMPLE_KEY.match(key):
        return f"{prefix}.{key}"
    return f"{prefix}[{json.dumps(key)}]"


def _segments(path: str) -> list[str]:
    if not isinstance(path, str) or not path:
        raise ValueError("Job path must be a non-empty string.")
    out: list[str] = []
    i, size = 0, len(path)
    decoder = json.JSONDecoder()
    while i < size:
        char = path[i]
        if char == ".":
            i += 1
            continue
        if char == "[":
            try:
                key, consumed = decoder.raw_decode(path[i + 1:])
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid job path {path!r}") from exc
            if not isinstance(key, str) or i + 1 + consumed >= size or path[i + 1 + consumed] != "]":
                raise ValueError(f"Invalid job path {path!r}")
            out.append(key)
            i = i + 2 + consumed
            continue
        start = i
        while i < size and path[i] not in ".[":
            i += 1
        out.append(path[start:i])
    if not out:
        raise ValueError(f"Invalid job path {path!r}")
    return out


def _get_path(obj, path: str, default=MISSING):
    current = obj
    for segment in _segments(path):
        if isinstance(current, dict):
            if segment not in current:
                return default
            current = current[segment]
        else:
            if not hasattr(current, segment):
                return default
            current = getattr(current, segment)
    return current


def _set_path(obj, path: str, value) -> None:
    segments = _segments(path)
    current = obj
    for segment in segments[:-1]:
        if isinstance(current, dict):
            if segment not in current:
                current[segment] = {}
            current = current[segment]
        else:
            if not hasattr(current, segment):
                raise ValueError(f"Unknown job path {path!r}")
            current = getattr(current, segment)
    last = segments[-1]
    if isinstance(current, dict):
        current[last] = value
    elif hasattr(current, last):
        setattr(current, last, value)
    else:
        raise ValueError(f"Unknown job path {path!r}")


def _delete_path(obj, path: str) -> None:
    segments = _segments(path)
    current = obj
    for segment in segments[:-1]:
        if isinstance(current, dict):
            if segment not in current:
                return
            current = current[segment]
        else:
            if not hasattr(current, segment):
                return
            current = getattr(current, segment)
    last = segments[-1]
    if isinstance(current, dict):
        current.pop(last, None)
    else:
        raise ValueError(f"Cannot remove attribute path {path!r}")


def _walk(a, b, prefix: str, changes: list[Change]) -> None:
    if dataclasses.is_dataclass(a) and dataclasses.is_dataclass(b) and type(a) is type(b):
        for item in dataclasses.fields(a):
            if item.name in _RUNTIME_FIELDS:
                continue
            _walk(getattr(a, item.name), getattr(b, item.name), _join(prefix, item.name), changes)
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for key in sorted(set(a) | set(b), key=str):
            path = _join(prefix, str(key))
            if key not in a:
                changes.append(Change(path, None, copy.deepcopy(b[key]), False, True))
            elif key not in b:
                changes.append(Change(path, copy.deepcopy(a[key]), None, True, False))
            else:
                _walk(a[key], b[key], path, changes)
        return
    if a != b:
        changes.append(Change(prefix, copy.deepcopy(a), copy.deepcopy(b)))


def clone_job(job):
    return copy.deepcopy(job)


def diff_jobs(left, right) -> JobDiff:
    """Deterministic recursive diff of two jobs (left → right)."""
    changes: list[Change] = []
    _walk(left, right, "", changes)
    return JobDiff(tuple(changes))


def _apply_change(target, change: Change) -> None:
    if change.new_present:
        _set_path(target, change.path, copy.deepcopy(change.new))
    else:
        _delete_path(target, change.path)


def apply_job_patch(job, patch, *, inplace: bool = False, validate: bool = True):
    """Apply a ``JobDiff``/change list/path→value mapping and return the job.

    Copies by default so callers get a new document; pass ``inplace=True`` to edit
    the existing job.  Invalid patches raise ``ValueError`` (or the validation error
    when ``validate=True``).
    """
    if isinstance(patch, JobDiff):
        changes = patch.changes
    elif isinstance(patch, dict) and "changes" in patch:
        changes = JobDiff.from_dict(patch).changes
    elif isinstance(patch, (list, tuple)):
        changes = tuple(change if isinstance(change, Change) else Change.from_dict(change)
                        for change in patch)
    elif isinstance(patch, dict):
        changes = tuple(Change(str(path), None, value, False, True) for path, value in patch.items())
    else:
        raise TypeError(f"Unsupported job patch type: {type(patch).__name__}")
    target = job if inplace else clone_job(job)
    for change in changes:
        _apply_change(target, change)
    if validate:
        target.validate()
    return target


def merge_jobs(base_job, other, base=None, *, prefer: str = "other"):
    """Merge ``other`` into a clone of ``base_job``.

    With ``base=None`` this is a sparse two-way merge: fields in ``other`` that differ
    from a fresh ``Job()`` default are applied.  With ``base=<Job>`` it is a three-way
    merge of changes ``base → other`` onto ``base_job``.  Conflicting changes are
    resolved by ``prefer="other"`` (default), kept with ``prefer="self"`` or raise
    ``MergeConflict`` with ``prefer="raise"``.
    """
    if prefer not in ("other", "self", "raise"):
        raise ValueError("prefer must be 'other', 'self' or 'raise'")
    from .spec import Job  # local import avoids a spec ↔ job_ops cycle at import time

    base_job_obj = base if base is not None else Job()
    incoming = diff_jobs(base_job_obj, other)
    target = clone_job(base_job)
    conflicts: list[Change] = []
    pending: list[Change] = []
    for change in incoming:
        current = _get_path(target, change.path)
        base_value = _get_path(base_job_obj, change.path)
        if (current is MISSING and base_value is MISSING) or (
                current is not MISSING and base_value is not MISSING and current == base_value):
            pending.append(change)
            continue
        if current is MISSING and change.new_present and change.new == base_value:
            continue
        if current is not MISSING and current == change.new:
            continue
        conflicts.append(change)
        if prefer == "other":
            pending.append(change)
    if conflicts and prefer == "raise":
        raise MergeConflict(conflicts)
    for change in pending:
        _apply_change(target, change)
    return target
