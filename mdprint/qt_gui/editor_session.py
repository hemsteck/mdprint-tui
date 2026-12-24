"""Shared editing session for the styling workbench (Quick style, CSS, Modules).

The model is toolkit-free: it stores the saved baseline, current values, dirty
state and an undo/redo history of atomic change transactions.  Panels read their
saved-value tooltips from the same baseline and report edits through the session,
so a value saved on load or preset apply is deterministic across all tabs.
"""
from __future__ import annotations

import copy
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Callable, Mapping

_MISSING = object()


@dataclass(frozen=True)
class Change:
    key: str
    before: Any
    after: Any


@dataclass(frozen=True)
class Transaction:
    name: str
    changes: tuple[Change, ...]


def format_saved_tooltip(base: str, saved: str, differs: bool) -> str:
    """Deterministic tooltip: append ``Saved: …`` only when a saved value differs."""
    if differs and saved:
        return f"{base}\nSaved: {saved}"
    return base


class EditorSession:
    """Baseline/current value store with dirty tracking and undo/redo transactions."""

    def __init__(self) -> None:
        self._baseline: dict[str, Any] = {}
        self._current: dict[str, Any] = {}
        self._undo: list[Transaction] = []
        self._redo: list[Transaction] = []
        self._pending: list[Change] | None = None
        self._pending_name = ""
        self._listeners: list[Callable[[], None]] = []

    # ------------------------------------------------------------ inspection
    @property
    def baseline(self) -> dict[str, Any]:
        return copy.deepcopy(self._baseline)

    @property
    def snapshot(self) -> dict[str, Any]:
        return copy.deepcopy(self._current)

    def saved(self, key: str, default: Any = None):
        return copy.deepcopy(self._baseline.get(key, default))

    def current(self, key: str, default: Any = None):
        return copy.deepcopy(self._current.get(key, default))

    def saved_tooltip(self, key: str, base: str, *, suffix: str = "") -> str:
        """Tooltip for *key* using the shared session baseline."""
        saved = self.saved(key, "")
        shown = "" if saved in (None, "") else f"{saved}{suffix}"
        return format_saved_tooltip(base, shown, self.dirty(key))

    def dirty(self, key: str | None = None) -> bool:
        if key is not None:
            return self._current.get(key, _MISSING) != self._baseline.get(key, _MISSING)
        keys = set(self._baseline) | set(self._current)
        return any(self._current.get(name, _MISSING) != self._baseline.get(name, _MISSING)
                   for name in keys)

    def changed_keys(self) -> set[str]:
        keys = set(self._baseline) | set(self._current)
        return {name for name in keys
                if self._current.get(name, _MISSING) != self._baseline.get(name, _MISSING)}

    def has_baseline_prefix(self, prefix: str) -> bool:
        return any(key.startswith(prefix) for key in self._baseline) or any(
            key.startswith(prefix) for key in self._current)

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    # ------------------------------------------------------------- mutations
    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    def subscribe(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)

        def unsubscribe() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return unsubscribe

    def capture_baseline(self, values: Mapping[str, Any] | None = None, *,
                         prefix: str = "", reset_history: bool = True) -> None:
        """Record a new saved baseline, replacing the keys under *prefix* if given."""
        if prefix:
            for key in [name for name in self._baseline if name.startswith(prefix)]:
                self._baseline.pop(key, None)
            for key in [name for name in self._current if name.startswith(prefix)]:
                self._current.pop(key, None)
        for key, value in (values or {}).items():
            copied = copy.deepcopy(value)
            self._baseline[key] = copied
            self._current[key] = copy.deepcopy(copied)
        if reset_history:
            self._undo.clear()
            self._redo.clear()
        self._notify()

    def observe(self, key: str, value: Any) -> None:
        """Update the current value without creating an undo entry (UI refresh)."""
        copied = copy.deepcopy(value)
        if self._current.get(key, _MISSING) == copied:
            return
        self._current[key] = copied
        self._notify()

    def set(self, key: str, value: Any, *, record: bool = True) -> bool:
        """Set a current value; returns True when it changed."""
        before = self._current.get(key, _MISSING)
        after = copy.deepcopy(value)
        if before == after:
            return False
        self._current[key] = after
        if record:
            change = Change(key, copy.deepcopy(before) if before is not _MISSING else None,
                            copy.deepcopy(after))
            if self._pending is not None:
                self._pending.append(change)
            else:
                self._undo.append(Transaction("edit", (change,)))
                self._redo.clear()
        self._notify()
        return True

    # ----------------------------------------------------------- transactions
    def begin(self, name: str) -> None:
        if self._pending is not None:
            raise RuntimeError("a transaction is already open")
        self._pending = []
        self._pending_name = name

    def commit(self) -> Transaction | None:
        if self._pending is None:
            raise RuntimeError("no open transaction")
        changes = tuple(self._pending)
        name = self._pending_name
        self._pending = None
        self._pending_name = ""
        if not changes:
            return None
        transaction = Transaction(name, changes)
        self._undo.append(transaction)
        self._redo.clear()
        self._notify()
        return transaction

    def rollback(self) -> None:
        if self._pending is None:
            raise RuntimeError("no open transaction")
        for change in reversed(self._pending):
            if change.before is _MISSING or (change.before is None and change.key not in self._baseline):
                # `before` None is a real value only when the key existed; set() records
                # None for a previously missing key, so restore by deleting it.
                self._current.pop(change.key, None)
            else:
                self._current[change.key] = copy.deepcopy(change.before)
        self._pending = None
        self._pending_name = ""
        self._notify()

    @contextmanager
    def transaction(self, name: str):
        self.begin(name)
        try:
            yield self
        except Exception:
            self.rollback()
            raise
        else:
            self.commit()

    def clear_history(self) -> None:
        self._undo.clear()
        self._redo.clear()
        self._notify()

    # -------------------------------------------------------------- undo/redo
    def undo(self) -> Transaction | None:
        if not self._undo:
            return None
        transaction = self._undo.pop()
        for change in reversed(transaction.changes):
            if change.before is None and change.key not in self._baseline:
                self._current.pop(change.key, None)
            else:
                self._current[change.key] = copy.deepcopy(change.before)
        self._redo.append(transaction)
        self._notify()
        return transaction

    def redo(self) -> Transaction | None:
        if not self._redo:
            return None
        transaction = self._redo.pop()
        for change in transaction.changes:
            self._current[change.key] = copy.deepcopy(change.after)
        self._undo.append(transaction)
        self._notify()
        return transaction
