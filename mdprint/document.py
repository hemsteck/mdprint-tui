"""Qt-free job document state, transactions and undo/redo history (foundation rails)."""
from __future__ import annotations

import copy
import json
from contextlib import contextmanager

from . import fields, job_ops, presets
from .spec import Job

HISTORY_LIMIT = 64


class JobDocument:
    """Owns the working job, saved baseline, history and change listeners.

    The document is Qt-free: Qt controllers and panels subscribe to it, while
    existing ``EditorSession``/settings history remains a compatible facade.
    """

    def __init__(self, job=None):
        self._job = job if job is not None else presets.default_job()
        self._baseline = Job.from_dict(self._job.to_dict())
        self._undo: list[dict] = []
        self._redo: list[dict] = []
        self._listeners: list = []
        self._saved_extra: dict = {}

    @property
    def job(self):
        return self._job

    @property
    def baseline(self):
        return Job.from_dict(self._baseline.to_dict())

    @property
    def dirty(self) -> bool:
        return self._job.to_dict() != self._baseline.to_dict()

    @property
    def undo_count(self) -> int:
        return len(self._undo)

    @property
    def redo_count(self) -> int:
        return len(self._redo)

    def subscribe(self, listener):
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener) if listener in self._listeners else None

    def _emit(self, reason: str, extra: dict | None = None) -> None:
        for listener in list(self._listeners):
            try:
                listener(self, reason, extra or {})
            except TypeError:
                listener(reason)

    def capture_state(self, extra: dict | None = None) -> dict:
        return {"job": Job.from_dict(self._job.to_dict()),
                "extra": copy.deepcopy(extra or {})}

    @staticmethod
    def state_signature(state: dict) -> str:
        payload = {"job": state["job"].to_dict(),
                   "extra": state.get("extra", {})}
        return json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)

    def push_history(self, before: dict) -> bool:
        if self.state_signature(before) == self.state_signature(self.capture_state()):
            return False
        self._undo.append(before)
        del self._undo[:-HISTORY_LIMIT]
        self._redo.clear()
        self._emit("history")
        return True

    def restore_state(self, state: dict) -> dict:
        self._job = Job.from_dict(state["job"].to_dict())
        extra = copy.deepcopy(state.get("extra", {}))
        self._emit("restore", extra)
        return extra

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo(self, extra: dict | None = None) -> dict | None:
        if not self._undo:
            return None
        current = self.capture_state(extra)
        state = self._undo.pop()
        restored = self.restore_state(state)
        self._redo.append(current)
        self._emit("history")
        self._emit("change", restored)
        return restored

    def redo(self, extra: dict | None = None) -> dict | None:
        if not self._redo:
            return None
        current = self.capture_state(extra)
        state = self._redo.pop()
        restored = self.restore_state(state)
        self._undo.append(current)
        self._emit("history")
        self._emit("change", restored)
        return restored

    def set_value(self, key: str, value, *, extra: dict | None = None) -> bool:
        before = self.capture_state(extra)
        fields.set_value(self._job, key, value)
        changed = self.push_history(before)
        if changed:
            self._emit("change", {"key": key})
        return changed

    def apply_patch(self, patch, *, extra: dict | None = None) -> bool:
        before = self.capture_state(extra)
        updated = job_ops.apply_job_patch(self._job, patch, inplace=False, validate=False)
        self._job = updated
        changed = self.push_history(before)
        if changed:
            self._emit("change", {"patch": True})
        return changed

    def replace(self, job, *, extra: dict | None = None, record: bool = True) -> None:
        before = self.capture_state(extra) if record else None
        self._job = job
        if before is not None:
            self.push_history(before)
        self._emit("change", {"replace": True})

    def adopt(self, job) -> None:
        """Bind an externally owned job object without recording history or emitting."""
        self._job = job

    def mark_saved(self, extra: dict | None = None) -> None:
        self._baseline = Job.from_dict(self._job.to_dict())
        self._saved_extra = copy.deepcopy(extra or {})
        self._emit("saved")

    def clone(self):
        return job_ops.clone_job(self._job)

    def diff(self, other):
        return job_ops.diff_jobs(self._job, other)

    def merge(self, other, base=None, *, prefer: str = "other"):
        merged = job_ops.merge_jobs(base or self._baseline, other, self._job, prefer=prefer)
        self.replace(merged)
        return merged

    @contextmanager
    def transaction(self, name: str = "transaction", *, extra: dict | None = None):
        before = self.capture_state(extra)
        yield self
        if self.push_history(before):
            self._emit("change", {"transaction": name})


__all__ = ["HISTORY_LIMIT", "JobDocument"]
