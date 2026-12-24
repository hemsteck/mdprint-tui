"""Application controller composing the document, style/preview controllers and services."""
from __future__ import annotations

from ...document import JobDocument
from ..notifications import NotificationCentre
from ..tasks import TaskService
from .inspector import InspectorController
from .preview import PreviewController
from .style import StyleController


class AppController:
    def __init__(self, job=None, *, parent=None, tasks: TaskService | None = None):
        self.document = JobDocument(job)
        self.notifications = NotificationCentre(parent)
        self.tasks = tasks or TaskService()
        self.style = StyleController(self.document, self.notifications, self.tasks)
        self.preview = PreviewController(self.document, self.tasks, self.notifications)
        self.inspector = InspectorController(
            self.document, style_controller=self.style, preview=self.preview,
            tasks=self.tasks, notifications=self.notifications, parent=parent)

    def apply_override(self, variable: str, value: str) -> bool:
        applied = self.style.apply_override(variable, value)
        if applied:
            self.preview.schedule("style override")
        return applied

    def undo(self):
        extra = self.document.undo()
        if extra is not None:
            self.preview.schedule("undo")
        return extra is not None

    def redo(self):
        extra = self.document.redo()
        if extra is not None:
            self.preview.schedule("redo")
        return extra is not None


__all__ = ["AppController"]
