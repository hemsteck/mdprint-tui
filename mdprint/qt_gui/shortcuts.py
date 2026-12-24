"""Keyboard shortcut discovery and conflict reporting for the Qt workbench."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)


def iter_actions(root):
    """Yield ``(menu_path, QAction)`` for every non-separator action under *root*."""
    menubar = root.menuBar() if hasattr(root, "menuBar") else root
    for top in menubar.actions():
        menu = top.menu()
        if menu is not None:
            title = top.text().replace("&", "")
            yield from _walk_menu(menu, title)


def _walk_menu(menu, prefix: str):
    for action in menu.actions():
        if action.isSeparator():
            continue
        submenu = action.menu()
        label = action.text().replace("&", "")
        if submenu is not None:
            yield from _walk_menu(submenu, f"{prefix} → {label}" if prefix else label)
        else:
            yield prefix, action


def action_entries(root) -> list[dict]:
    entries = []
    for menu, action in iter_actions(root):
        shortcut = action.shortcut().toString()
        entries.append({
            "menu": menu,
            "label": action.text().replace("&", ""),
            "shortcut": shortcut,
            "enabled": bool(action.isEnabled()),
            "checkable": bool(action.isCheckable()),
            "action": action,
        })
    return entries


def shortcut_conflicts(entries) -> dict[str, list[str]]:
    by_shortcut: dict[str, list[str]] = {}
    for entry in entries:
        key = str(entry.get("shortcut") or "").strip()
        if key:
            by_shortcut.setdefault(key, []).append(
                f"{entry.get('menu', '')} → {entry.get('label', '')}")
    return {key: labels for key, labels in by_shortcut.items() if len(labels) > 1}


class ShortcutDialog(QDialog):
    """Searchable shortcut sheet with conflict warnings."""

    def __init__(self, entries, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Keyboard shortcuts")
        self.resize(660, 420)
        self.setAccessibleName("Keyboard shortcuts")
        self.entries = list(entries)
        self.conflicts = shortcut_conflicts(self.entries)
        self.filter = QLineEdit(placeholderText="Filter actions or shortcuts")
        self.filter.setAccessibleName("Filter keyboard shortcuts")
        self.filter.textChanged.connect(self._filter)
        self.table = QTableWidget(0, 3)
        self.table.setAccessibleName("Keyboard shortcut list")
        self.table.setHorizontalHeaderLabels(["Action", "Shortcut", "Menu"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.warning = QLabel()
        self.warning.setWordWrap(True)
        if self.conflicts:
            details = "; ".join(f"{key}: {', '.join(labels)}"
                                for key, labels in sorted(self.conflicts.items()))
            self.warning.setText(f"Shortcut conflicts: {details}")
        else:
            self.warning.setText("No duplicate shortcuts found.")
        self.run_button = QPushButton("Run selected", enabled=False)
        self.run_button.clicked.connect(self._run)
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.accept)
        self.table.itemSelectionChanged.connect(self._selection)
        footer = QHBoxLayout()
        footer.addWidget(self.run_button)
        footer.addStretch(1)
        footer.addWidget(self.close_button)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Every menu action with its keyboard shortcut:"))
        layout.addWidget(self.filter)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.warning)
        layout.addLayout(footer)
        self._populate()

    def _populate(self):
        needle = self.filter.text().strip().lower()
        rows = [entry for entry in self.entries
                if not needle or needle in entry["label"].lower()
                or needle in entry["shortcut"].lower() or needle in entry["menu"].lower()]
        self.table.setRowCount(len(rows))
        self._rows = rows
        for index, entry in enumerate(rows):
            values = (entry["label"], entry["shortcut"] or "—", entry["menu"])
            for column, value in enumerate(values):
                self.table.setItem(index, column, QTableWidgetItem(str(value)))
        self.table.resizeRowsToContents()
        self.row_count_label = len(rows)

    def _filter(self, *_):
        self._populate()

    def _selection(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        self.run_button.setEnabled(bool(rows))

    def selected_action(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        index = rows[0].row()
        if 0 <= index < len(self._rows):
            return self._rows[index]["action"]
        return None

    def _run(self):
        action = self.selected_action()
        if action is not None and action.isEnabled():
            action.trigger()
