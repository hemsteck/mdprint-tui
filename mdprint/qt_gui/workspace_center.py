"""Reworked Workbench control center and workspace selector."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QToolButton, QWidget

WORKSPACE_ITEMS = (
    "Standard",
    "Proof",
    "Print check",
    "Variant 1 · Total Cockpit 4K",
    "Variant 2 · Command Center Matrix",
    "Variant 5 · Dense Asset Atlas",
)
VARIANT_ITEMS = {
    "Variant 1 · Total Cockpit 4K": "v1",
    "Variant 2 · Command Center Matrix": "v2",
    "Variant 5 · Dense Asset Atlas": "v5",
}


class WorkspaceCenterMixin:
    """Own panel-level workbench controls: workspace selector, All, Lock, CSS, Save, Layouts."""

    def _init_workspace_center(self):
        self.workspace_combo = QComboBox()
        self.workspace_combo.setAccessibleName("Workspace layout")
        self.workspace_combo.setToolTip(
            "Switch workspace: Standard, Proof, Print check or a fully packed layout variant"
        )
        for item in WORKSPACE_ITEMS:
            self.workspace_combo.addItem(item)
        self.workspace_combo.setMinimumWidth(230)
        self.workspace_combo.activated.connect(
            lambda _index: self.select_workspace(self.workspace_combo.currentText())
        )

        self.ws_all_button = self._center_button(
            "All", "Show all panels (maximum information)", self._show_all_panels
        )
        self.ws_lock_button = self._center_button(
            "Lock", "Lock or unlock dock layout", self._toggle_lock_from_center
        )
        self.ws_lock_button.setCheckable(True)
        self.ws_css_button = self._center_button(
            "CSS",
            "Open the dedicated CSS Workspace panel",
            lambda: self.show_extra_panel("css_workspace", True),
        )
        self.ws_save_button = self._center_button(
            "Save", "Save the current workspace layout…", self.save_workspace_layout
        )
        self.ws_manage_button = self._center_button(
            "Layouts", "Manage saved workspace layouts…", self.manage_workspace_layouts
        )
        controls = QWidget()
        controls.setObjectName("workbenchControls")
        controls.setAccessibleName("Workbench control center")
        row = QHBoxLayout(controls)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        label = QLabel("Workspace")
        label.setObjectName("workbenchGroupLabel")
        row.addWidget(label)
        row.addWidget(self.workspace_combo)
        row.addWidget(self.ws_all_button)
        row.addWidget(self.ws_lock_button)
        row.addWidget(self.ws_css_button)
        row.addWidget(self.ws_save_button)
        row.addWidget(self.ws_manage_button)
        self.workbench_controls = controls
        if hasattr(self, "style_dock") and hasattr(self.style_dock, "strip_layout"):
            self.style_dock.strip_layout.insertWidget(1, controls, 0)
        if hasattr(self, "lock_layout_action") and self.lock_layout_action is not None:
            self.lock_layout_action.toggled.connect(self._sync_center_lock)
            self._sync_center_lock(self.lock_layout_action.isChecked())
        saved = str(self.preferences.value("workspace_variant", "") or "")
        if saved in VARIANT_ITEMS:
            self.active_variant = VARIANT_ITEMS[saved]
        self._sync_workspace_combo(saved if saved in WORKSPACE_ITEMS else "Standard")

    def _center_button(self, label, tooltip, callback):
        button = QToolButton()
        button.setText(label)
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        button.setAutoRaise(True)
        button.clicked.connect(callback)
        return button

    def _toggle_lock_from_center(self):
        if hasattr(self, "lock_layout_action") and self.lock_layout_action is not None:
            self.lock_layout_action.setChecked(not self.lock_layout_action.isChecked())

    def _sync_center_lock(self, locked: bool):
        if hasattr(self, "ws_lock_button") and self.ws_lock_button is not None:
            self.ws_lock_button.blockSignals(True)
            self.ws_lock_button.setChecked(bool(locked))
            self.ws_lock_button.blockSignals(False)

    def _sync_workspace_combo(self, name: str):
        if hasattr(self, "workspace_combo") and self.workspace_combo is not None:
            index = self.workspace_combo.findText(name)
            if index >= 0:
                self.workspace_combo.blockSignals(True)
                self.workspace_combo.setCurrentIndex(index)
                self.workspace_combo.blockSignals(False)
        self.preferences.setValue("workspace_variant", name if name in VARIANT_ITEMS else "")
        self.preferences.sync()

    def select_workspace(self, name: str):
        name = str(name)
        if name in VARIANT_ITEMS:
            result = self.apply_variant_layout(VARIANT_ITEMS[name])
            self._sync_workspace_combo(name)
            self.active_variant = VARIANT_ITEMS[name]
            self.preferences.setValue("workspace_variant", name)
            self.preferences.sync()
            return result
        from .workspace_layouts import restore as restore_workspace

        try:
            restore_workspace(self, name)
        except KeyError:
            self._report(f"Workspace layout not found: {name}")
            return None
        self.active_variant = None
        self._sync_workspace_combo(name)
        if hasattr(self, "_report"):
            self._report(f"Workspace layout: {name}.")
        if hasattr(self, "_autosave_workspace"):
            self._autosave_workspace()
        return name


__all__ = ["WORKSPACE_ITEMS", "WorkspaceCenterMixin"]
