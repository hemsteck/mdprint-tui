"""Qt helpers and dialog for named workspace layouts."""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QSettings
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
)

from .. import workspace_layouts as core


def preferences_for(window):
    prefs = getattr(window, "preferences", None)
    return prefs if prefs is not None else QSettings("mdprint", "Qt desktop")


def capture(window) -> dict:
    geometry = window.saveGeometry()
    panels = window.panels.saveState()
    preview = getattr(window, "preview", None)
    preview_index = preview.currentIndex() if preview is not None and hasattr(preview, "currentIndex") else 0
    preview_tab = ""
    if preview is not None and hasattr(preview, "tabText") and hasattr(preview, "count"):
        if 0 <= preview_index < preview.count():
            preview_tab = str(preview.tabText(preview_index) or "")
    documents = getattr(window, "documents_panel", None)
    settings = getattr(window, "settings", None)
    return {"geometry": geometry, "panels": panels, "preview": preview_index,
            "preview_tab": preview_tab,
            "documents_visible": bool(documents.isVisible()) if documents is not None else True,
            "settings_visible": bool(settings.isVisible()) if settings is not None else True}


def encode_window(window) -> str:
    state = capture(window)
    return core.encode_state(geometry=state["geometry"], panels=state["panels"],
                             preview=state["preview"], preview_tab=state["preview_tab"],
                             documents_visible=state["documents_visible"],
                             settings_visible=state["settings_visible"])


def apply_state(window, state: dict) -> None:
    if state.get("geometry"):
        window.restoreGeometry(QByteArray(state["geometry"]))
    if state.get("panels") and hasattr(window, "panels"):
        window.panels.restoreState(QByteArray(state["panels"]))
    documents = getattr(window, "documents_panel", None)
    if documents is not None and "documents_visible" in state:
        documents.setVisible(bool(state["documents_visible"]))
    settings = getattr(window, "settings", None)
    if settings is not None and "settings_visible" in state:
        settings.setVisible(bool(state["settings_visible"]))
    preview = getattr(window, "preview", None)
    if preview is not None and hasattr(preview, "setCurrentIndex"):
        index = int(state.get("preview", 0) or 0)
        tab = str(state.get("preview_tab", "") or "")
        chosen = -1
        if tab and hasattr(preview, "findText"):
            chosen = preview.findText(tab)
        if chosen < 0 and hasattr(preview, "count"):
            chosen = index if 0 <= index < preview.count() else -1
        if chosen >= 0:
            preview.setCurrentIndex(chosen)


def list_names(preferences=None) -> list[str]:
    return core.list_names(preferences or QSettings("mdprint", "Qt desktop"))


def save_current(window, name: str, preferences=None) -> str:
    prefs = preferences or preferences_for(window)
    return core.save(prefs, name, encode_window(window))


def restore(window, name: str, preferences=None) -> dict:
    prefs = preferences or preferences_for(window)
    state = core.get(prefs, name)
    if state is None:
        raise KeyError(f"No saved workspace layout named {name!r}.")
    apply_state(window, state)
    return state


def delete(name: str, preferences=None) -> bool:
    prefs = preferences or QSettings("mdprint", "Qt desktop")
    return core.delete(prefs, name)


class WorkspaceLayoutsDialog(QDialog):
    """List, save, restore and delete named window/dock layouts."""

    def __init__(self, window, preferences=None):
        super().__init__(window)
        self.window = window
        self.preferences = preferences or preferences_for(window)
        self.setWindowTitle("Workspace layouts")
        self.resize(460, 320)
        self.list_widget = QListWidget()
        self.list_widget.setAccessibleName("Saved workspace layouts")
        self.status = QLabel(wordWrap=True)
        save_button = QPushButton("Save current…")
        save_button.clicked.connect(self.save_current)
        restore_button = QPushButton("Restore")
        restore_button.clicked.connect(self.restore_selected)
        delete_button = QPushButton("Delete")
        delete_button.clicked.connect(self.delete_selected)
        row = QHBoxLayout()
        row.addWidget(save_button)
        row.addWidget(restore_button)
        row.addWidget(delete_button)
        row.addStretch(1)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Workspace layouts store window geometry, panel/dock state and the active proof tab.",
            wordWrap=True))
        layout.addWidget(self.list_widget, 1)
        layout.addWidget(self.status)
        layout.addLayout(row)
        layout.addWidget(close)
        self.refresh()

    def refresh(self) -> None:
        self.list_widget.clear()
        for name in core.list_names(self.preferences):
            self.list_widget.addItem(name)
        self.status.setText(f"{self.list_widget.count()} saved layout(s).")

    def selected_name(self) -> str:
        item = self.list_widget.currentItem()
        return item.text() if item is not None else ""

    def save_current(self) -> str:
        name, ok = QInputDialog.getText(self, "Save workspace layout", "Layout name:")
        name = str(name or "").strip()
        if not ok or not name:
            return ""
        try:
            saved = save_current(self.window, name, self.preferences)
        except ValueError as error:
            self.status.setText(str(error))
            return ""
        self.refresh()
        self.status.setText(f"Saved workspace layout: {saved}")
        return saved

    def restore_selected(self) -> dict | None:
        name = self.selected_name()
        if not name:
            self.status.setText("Select a workspace layout to restore.")
            return None
        try:
            state = restore(self.window, name, self.preferences)
        except (KeyError, ValueError) as error:
            self.status.setText(str(error))
            return None
        self.status.setText(f"Restored workspace layout: {name}")
        return state

    def delete_selected(self) -> bool:
        name = self.selected_name()
        if not name:
            self.status.setText("Select a workspace layout to delete.")
            return False
        removed = delete(name, self.preferences)
        self.refresh()
        self.status.setText(f"Deleted workspace layout: {name}" if removed
                            else f"Workspace layout not found: {name}")
        return removed


def save_workspace_layout(self) -> str:
    """Window action: ask for a name and save the current geometry/panels/active tab."""
    name, ok = QInputDialog.getText(self, "Save workspace layout", "Layout name:")
    name = str(name or "").strip()
    if not ok or not name:
        return ""
    try:
        saved = save_current(self, name)
    except ValueError as error:
        self._report(str(error))
        return ""
    self._report(f"Saved workspace layout: {saved}")
    return saved


def manage_workspace_layouts(self) -> None:
    """Window action: open the named workspace layouts manager."""
    dialog = WorkspaceLayoutsDialog(self)
    dialog.exec()
    dialog.setParent(None)
    dialog.deleteLater()
