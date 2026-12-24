"""Style controller: document edits, doctor fixes and group presets."""
from __future__ import annotations

from ... import css_doctor, preset_scope, presets


class StyleController:
    def __init__(self, document, notifications=None, tasks=None):
        self.document = document
        self.notifications = notifications
        self.tasks = tasks

    def _notify(self, severity: str, message: str) -> None:
        if self.notifications is not None:
            self.notifications.notify(severity, "style", message)

    def set_field(self, key: str, value) -> bool:
        try:
            return self.document.set_value(key, value)
        except (KeyError, TypeError, ValueError) as error:
            self._notify("error", f"Could not set {key}\n{error}")
            return False

    def apply_override(self, variable: str, value: str) -> bool:
        return self.set_field("css.var." + variable.lstrip("-"), value)

    def apply_fix(self, fix: dict) -> bool:
        try:
            updated = css_doctor.apply_fix(self.document.job, fix)
        except (KeyError, TypeError, ValueError) as error:
            self._notify("error", f"Could not apply fix\n{error}")
            return False
        self.document.replace(updated)
        self._notify("info", fix.get("label") or f"Applied {fix.get('action')} {fix.get('key')}")
        return True

    def apply_group_preset(self, name: str, *, locks=()) -> bool:
        try:
            preset = presets.get_preset(name)
            updated, _changes = preset_scope.compose(
                self.document.job, preset, "css", locks=locks)
        except (KeyError, ValueError, OSError) as error:
            self._notify("error", f"Could not apply group preset {name}\n{error}")
            return False
        self.document.replace(updated)
        self._notify("info", f"Applied group preset · {name}")
        return True

    def undo(self):
        return self.document.undo()

    def redo(self):
        return self.document.redo()


__all__ = ["StyleController"]
