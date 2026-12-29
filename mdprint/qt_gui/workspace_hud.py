"""Slice 6: workspace hotkeys, quick-switch HUD and undo stack."""

from __future__ import annotations

import copy

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from .workspace_center import VARIANT_ITEMS


class WorkspaceHud(QWidget):
    """Transient bottom-centre HUD naming the active workspace."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("workspaceHud")
        self.setAccessibleName("Workspace change HUD")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setStyleSheet(
            "QWidget#workspaceHud { background-color: rgba(12, 22, 29, 232); "
            "border: 2px solid #5fe0bd; border-radius: 9px; }"
            "QLabel { color: #f2f8fb; background: transparent; }"
            "QLabel#workspaceHudTitle { font-size: 16px; font-weight: 700; }"
            "QLabel#workspaceHudDetail { font-size: 12px; color: #9fd9cb; }"
        )
        self.title = QLabel("")
        self.title.setObjectName("workspaceHudTitle")
        self.detail = QLabel("")
        self.detail.setObjectName("workspaceHudDetail")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 10, 18, 10)
        layout.setSpacing(2)
        layout.addWidget(self.title)
        layout.addWidget(self.detail)
        self.hide()

    def text(self):
        return self.title.text()

    def show_message(self, title, detail=""):
        self.title.setText(f"◆ {title}")
        self.detail.setText(detail)
        self.adjustSize()
        self.position()
        self.show()
        self.raise_()

    def position(self):
        parent = self.parentWidget()
        if parent is None:
            return
        x = max(0, (parent.width() - self.width()) // 2)
        y = max(0, parent.height() - self.height() - 78)
        self.move(x, y)


class WorkspaceHotkeyMixin:
    """Alt+0 Standard, Alt+1/Variant 1, Alt+2/Variant 2, Alt+5/Variant 5, HUD and undo."""

    def _init_workspace_hud(self):
        self._workspace_undo_stack = []
        self._workspace_undo_ready = True
        self.workspace_hud = WorkspaceHud(self)
        self.workspace_hud_timer = QTimer(self)
        self.workspace_hud_timer.setSingleShot(True)
        self.workspace_hud_timer.setInterval(1800)
        self.workspace_hud_timer.timeout.connect(self.workspace_hud.hide)
        self.workspace_standard_action = QAction("Standard workspace", self)
        self.workspace_standard_action.setObjectName("workspaceStandardAction")
        self.workspace_standard_action.setShortcut("Alt+0")
        self.workspace_standard_action.setToolTip("Switch to the Standard workspace (Alt+0)")
        self.workspace_standard_action.triggered.connect(lambda: self.select_workspace("Standard"))
        if hasattr(self, "variant_menu") and self.variant_menu is not None:
            self.variant_menu.insertAction(self.variant1_action, self.workspace_standard_action)
        self.variant1_action.setShortcut("Alt+1")
        self.variant1_action.setToolTip("Variant 1 · Total Cockpit 4K (Alt+1)")
        self.variant2_action.setShortcut("Alt+2")
        self.variant2_action.setToolTip("Variant 2 · Command Center Matrix (Alt+2)")
        self.variant5_action.setShortcut("Alt+5")
        self.variant5_action.setToolTip("Variant 5 · Dense Asset Atlas (Alt+5)")
        self.workspace_undo_action = QAction("Undo workspace change", self)
        self.workspace_undo_action.setObjectName("workspaceUndoAction")
        self.workspace_undo_action.setShortcut("Ctrl+Alt+Z")
        self.workspace_undo_action.setToolTip("Restore the previous workspace layout (Ctrl+Alt+Z)")
        self.workspace_undo_action.setEnabled(False)
        self.workspace_undo_action.triggered.connect(self.undo_workspace_change)
        target_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "edit":
                target_menu = menu
                break
        if target_menu is not None:
            target_menu.addAction(self.workspace_undo_action)
        else:
            self.addAction(self.workspace_undo_action)
        for action in (
            self.workspace_standard_action,
            self.variant1_action,
            self.variant2_action,
            self.variant5_action,
            self.workspace_undo_action,
        ):
            self.addAction(action)

    def _workspace_snapshot(self):
        from .workspace_layouts import capture

        combo = ""
        if hasattr(self, "workspace_combo"):
            combo = self.workspace_combo.currentText()
        return {
            "state": copy.deepcopy(capture(self)),
            "variant": getattr(self, "active_variant", None),
            "combo": combo or "Standard",
        }

    def _push_workspace_undo(self, snapshot):
        if not getattr(self, "_workspace_undo_ready", False):
            return
        self._workspace_undo_stack.append(snapshot)
        self._workspace_undo_stack = self._workspace_undo_stack[-20:]
        if hasattr(self, "workspace_undo_action"):
            self.workspace_undo_action.setEnabled(bool(self._workspace_undo_stack))

    def _variant_title(self, name):
        key = str(name).lower()
        for title, value in VARIANT_ITEMS.items():
            if value == key or title.lower().startswith(key) or key in value:
                return title
        return next(
            (title for title, value in VARIANT_ITEMS.items() if value == str(name)), str(name)
        )

    def _show_workspace_hud(self, name, detail=""):
        if not hasattr(self, "workspace_hud"):
            return
        detail = detail or "Workspace layout"
        self.workspace_hud.show_message(str(name), detail)
        if hasattr(self, "workspace_hud_timer"):
            self.workspace_hud_timer.start()

    def hide_workspace_hud(self):
        if hasattr(self, "workspace_hud"):
            self.workspace_hud.hide()
        if hasattr(self, "workspace_hud_timer"):
            self.workspace_hud_timer.stop()

    def apply_variant_layout(self, name: str):
        before = self._workspace_snapshot()
        result = super().apply_variant_layout(name)
        self._push_workspace_undo(before)
        title = self._variant_title(name)
        self._show_workspace_hud(title, "Workspace variant")
        return result

    def select_workspace(self, name: str):
        if name in VARIANT_ITEMS:
            return super().select_workspace(name)
        before = self._workspace_snapshot()
        result = super().select_workspace(name)
        if result is None:
            return result
        self._push_workspace_undo(before)
        detail = "Workspace layout"
        if name == "Standard":
            detail = "Default workspace (Alt+0)"
        self._show_workspace_hud(name, detail)
        return result

    def workspace_undo_depth(self):
        return len(getattr(self, "_workspace_undo_stack", []))

    def undo_workspace_change(self):
        stack = getattr(self, "_workspace_undo_stack", [])
        if not stack:
            if hasattr(self, "_report"):
                self._report("Nothing to undo in workspace history.")
            return False
        snapshot = stack.pop()
        from .workspace_layouts import apply_state

        apply_state(self, snapshot["state"])
        self.active_variant = snapshot.get("variant")
        combo = snapshot.get("combo", "Standard")
        if hasattr(self, "workspace_combo"):
            self._sync_workspace_combo(combo)
        if hasattr(self, "workspace_undo_action"):
            self.workspace_undo_action.setEnabled(bool(stack))
        self._show_workspace_hud(f"Undo · {combo}", "Restored previous workspace")
        if hasattr(self, "_autosave_workspace"):
            self._autosave_workspace()
        if hasattr(self, "_report"):
            self._report(f"Restored workspace: {combo}.")
        return True


__all__ = ["WorkspaceHotkeyMixin", "WorkspaceHud"]
