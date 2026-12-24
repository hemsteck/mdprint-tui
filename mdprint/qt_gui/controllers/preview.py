"""Preview controller: generation-based stale-result rejection for draft renders."""
from __future__ import annotations


class PreviewController:
    def __init__(self, document, tasks=None, notifications=None):
        self.document = document
        self.tasks = tasks
        self.notifications = notifications
        self.generation = 0
        self.pending_reason = ""
        self.last_reason = ""

    def schedule(self, reason: str = "draft") -> int:
        self.generation += 1
        self.pending_reason = str(reason)
        return self.generation

    def cancel(self) -> None:
        self.generation += 1
        self.pending_reason = ""

    def is_current(self, generation: int) -> bool:
        return int(generation) == self.generation

    def finish(self, generation: int, result=None):
        if not self.is_current(generation):
            return None
        self.last_reason = self.pending_reason
        self.pending_reason = ""
        return result


__all__ = ["PreviewController"]
