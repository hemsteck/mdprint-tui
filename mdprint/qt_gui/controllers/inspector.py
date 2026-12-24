"""Inspector controller: element selection, override edits and proof actions."""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from .style import StyleController


class InspectorController(QObject):
    """Coordinates the Inspector dock with StyleController/JobDocument/PreviewController."""

    element_changed = Signal(object)
    override_changed = Signal(str, str)
    selector_copied = Signal(str)
    explain_requested = Signal(object)
    sizing_requested = Signal(object)

    def __init__(self, document, *, style_controller=None, preview=None, tasks=None,
                 notifications=None, parent=None):
        super().__init__(parent)
        self.document = document
        self.style_controller = style_controller or StyleController(document, notifications, tasks)
        self.preview = preview
        self.tasks = tasks
        self.notifications = notifications
        self.element = None
        self.selector = ""

    def _notify(self, severity: str, message: str) -> None:
        if self.notifications is not None:
            self.notifications.notify(severity, "inspector", message)

    def set_element(self, element, selector: str = ""):
        """Select an element for inspection; clears when *element* is None."""
        self.element = element
        self.selector = str(selector or "") if element is not None else ""
        self.element_changed.emit(self.element)
        return self.element

    def clear(self):
        return self.set_element(None, "")

    def select_selector(self, selector: str):
        self.selector = str(selector or "")
        if not self.selector:
            self.clear()
        else:
            self.element_changed.emit(self.element)
        return self.selector

    @staticmethod
    def _variable(name: str) -> str:
        raw = str(name or "").strip()
        if not raw:
            raise ValueError("A CSS variable name is required.")
        return raw if raw.startswith("--") else f"--{raw.lstrip('-')}"

    def apply_override(self, name: str, value: str) -> bool:
        try:
            variable = self._variable(name)
        except ValueError as error:
            self._notify("error", str(error))
            return False
        key = "css.var." + variable.lstrip("-")
        before = self.document.undo_count
        applied = self.style_controller.set_field(key, value)
        if applied and self.preview is not None:
            self.preview.schedule(f"inspector override {variable}")
        if applied:
            self.override_changed.emit(variable, str(value))
            if self.document.undo_count > before:
                self._notify("info", f"Set {variable}")
        return applied

    def remove_override(self, name: str) -> bool:
        variable = self._variable(name)
        job = self.document.job
        present = variable in (getattr(job.css, "variables", {}) or {})
        if not present:
            return False
        before = self.document.undo_count
        with self.document.transaction(f"remove {variable}"):
            job.css.variables.pop(variable, None)
            content_vars = getattr(getattr(job, "content", None), "variables", None)
            if isinstance(content_vars, dict):
                content_vars.pop(variable, None)
        changed = self.document.undo_count > before
        if changed and self.preview is not None:
            self.preview.schedule(f"inspector remove {variable}")
        if changed:
            self.override_changed.emit(variable, "")
            self._notify("info", f"Removed override {variable}")
        return changed

    def copy_selector(self) -> str:
        if not self.selector:
            self._notify("warning", "Select an element to copy its selector.")
            return ""
        self.selector_copied.emit(self.selector)
        return self.selector

    def request_explain(self) -> bool:
        if self.element is None:
            self._notify("warning", "Select an element to explain its CSS.")
            return False
        self.explain_requested.emit(self.element)
        return True

    def request_sizing(self) -> bool:
        if self.element is None:
            self._notify("warning", "Select an element to edit its sizing.")
            return False
        self.sizing_requested.emit(self.element)
        return True

    def refresh_from_preview(self) -> None:
        """Called when preview content changed; keeps selection only if still valid."""
        self.element_changed.emit(self.element)


__all__ = ["InspectorController"]
