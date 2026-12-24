"""Structured notifications for the Qt workbench (foundation rail)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from PySide6.QtCore import QObject, Signal


@dataclass(frozen=True)
class Notification:
    severity: str
    source: str
    message: str
    actions: tuple = field(default_factory=tuple)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    def to_dict(self) -> dict:
        return {"severity": self.severity, "source": self.source, "message": self.message,
                "actions": list(self.actions), "timestamp": self.timestamp}


class NotificationCentre(QObject):
    """Small severity/source/actions notification bus replacing status strings."""

    added = Signal(object)

    def __init__(self, parent=None, *, limit: int = 200):
        super().__init__(parent)
        self._items: list[Notification] = []
        self.limit = limit

    @property
    def history(self) -> list[Notification]:
        return list(self._items)

    @property
    def latest(self) -> Notification | None:
        return self._items[-1] if self._items else None

    def notify(self, severity: str, source: str, message: str, *, actions=()) -> Notification:
        item = Notification(str(severity), str(source), str(message), tuple(actions or ()))
        self._items.append(item)
        del self._items[:-self.limit]
        self.added.emit(item)
        return item

    def clear(self) -> None:
        self._items.clear()


__all__ = ["Notification", "NotificationCentre"]
