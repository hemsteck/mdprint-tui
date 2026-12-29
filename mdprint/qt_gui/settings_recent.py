"""UI v5 Slice 3: Settings 'recently changed' tray with before/after, revert and jump."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDockWidget,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


def _raw_value(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def _shown_value(value):
    if value is None or value == "":
        return "(empty)"
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


class RecentChangesPanel(QWidget):
    """Session tray of changed settings with cumulative before/after values."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.entries = {}
        self.order = []
        self.revert_buttons = {}
        self.jump_buttons = {}
        self._reverting = False
        self.setObjectName("recentChangesPanel")
        self.setAccessibleName("Recently changed settings tray")
        root = QVBoxLayout(self)
        root.setContentsMargins(5, 5, 5, 5)
        root.setSpacing(3)
        self.title = QLabel("Recently changed settings")
        self.title.setObjectName("recentChangesTitle")
        root.addWidget(self.title)
        self.search = QLineEdit()
        self.search.setAccessibleName("Search recently changed settings")
        self.search.setPlaceholderText("Search changed settings…")
        self.search.textChanged.connect(lambda _text: self.refresh())
        root.addWidget(self.search)
        self.table = QTableWidget(0, 4)
        self.table.setAccessibleName("Recently changed settings table")
        self.table.setHorizontalHeaderLabels(["Setting", "Before", "After", "Actions"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setMinimumHeight(120)
        root.addWidget(self.table, 1)
        footer = QHBoxLayout()
        footer.setSpacing(3)
        self.count_label = QLabel("0 changed setting(s)")
        self.count_label.setObjectName("recentChangesCount")
        self.clear_button = QPushButton("Clear")
        self.clear_button.setAccessibleName("Clear recently changed settings")
        self.clear_button.clicked.connect(self.clear)
        footer.addWidget(self.count_label)
        footer.addStretch(1)
        footer.addWidget(self.clear_button)
        root.addLayout(footer)
        self.status = QLabel("Session history of changed settings.")
        self.status.setObjectName("recentChangesStatus")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.refresh()

    def record_change(self, key, before, after):
        if self._reverting or before == after:
            return
        existing = self.entries.get(key)
        if existing is not None:
            existing["after"] = after
            existing["count"] = int(existing.get("count", 1)) + 1
            entry = existing
        else:
            rows = getattr(getattr(self.host, "settings", None), "rows", {})
            row = rows.get(key)
            label = row.field.label if row is not None else key
            entry = {
                "key": key,
                "label": label,
                "before": before,
                "after": after,
                "count": 1,
            }
            self.entries[key] = entry
        self.order = [key] + [item for item in self.order if item != key]
        if len(self.order) > 40:
            drop = self.order[40:]
            self.order = self.order[:40]
            for stale in drop:
                self.entries.pop(stale, None)
        self.refresh()

    def visible_entries(self):
        needle = self.search.text().strip().casefold()
        rows = []
        for key in self.order:
            entry = self.entries.get(key)
            if entry is None:
                continue
            haystack = f"{entry['label']} {key} {_shown_value(entry['before'])} {_shown_value(entry['after'])}".casefold()
            if needle and needle not in haystack:
                continue
            rows.append(entry)
        return rows

    def refresh(self):
        rows = self.visible_entries()
        self.table.setRowCount(len(rows))
        self.revert_buttons = {}
        self.jump_buttons = {}
        for index, entry in enumerate(rows):
            key = entry["key"]
            label_item = QTableWidgetItem(f"{entry['label']}  ·  {key}")
            label_item.setToolTip(key)
            self.table.setItem(index, 0, label_item)
            self.table.setItem(index, 1, QTableWidgetItem(_shown_value(entry["before"])))
            self.table.setItem(index, 2, QTableWidgetItem(_shown_value(entry["after"])))
            holder = QWidget()
            row_layout = QHBoxLayout(holder)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(2)
            revert = QPushButton("Revert")
            revert.setAccessibleName(f"Revert {key}")
            revert.setToolTip(f"Restore {key} to {_shown_value(entry['before'])}")
            revert.clicked.connect(lambda _checked=False, k=key: self.revert(k))
            jump = QPushButton("Jump")
            jump.setAccessibleName(f"Jump to {key}")
            jump.setToolTip("Jump to this setting control")
            jump.clicked.connect(lambda _checked=False, k=key: self.jump_to_control(k))
            row_layout.addWidget(revert)
            row_layout.addWidget(jump)
            self.table.setCellWidget(index, 3, holder)
            self.revert_buttons[key] = revert
            self.jump_buttons[key] = jump
        self.table.resizeRowsToContents()
        self.count_label.setText(f"{len(rows)} changed setting(s)")
        self.title.setText(f"Recently changed settings · {len(self.entries)} in session")

    def revert(self, key):
        entry = self.entries.get(key)
        settings = getattr(self.host, "settings", None)
        if entry is None or settings is None:
            return False
        self._reverting = True
        try:
            settings._edit(key, _raw_value(entry["before"]))
        finally:
            self._reverting = False
        if key in getattr(settings, "errors", {}):
            self.status.setText(f"Could not revert {key}: {settings.errors[key]}")
            self.refresh()
            return False
        self.entries.pop(key, None)
        self.order = [item for item in self.order if item != key]
        self.refresh()
        self.status.setText(f"Reverted {key} to {_shown_value(entry['before'])}")
        if hasattr(self.host, "_report"):
            self.host._report(f"Reverted setting · {key}")
        return True

    def jump_to_control(self, key):
        settings = getattr(self.host, "settings", None)
        if settings is None or key not in getattr(settings, "rows", {}):
            return False
        settings.focus_field(key)
        panel = getattr(self.host, "contextual_panel", None)
        if panel is not None and hasattr(panel, "show_setting_context"):
            panel.show_setting_context(key)
        self.status.setText(f"Jumped to {key}")
        return True

    def clear(self):
        self.entries.clear()
        self.order.clear()
        self.refresh()
        self.status.setText("Cleared recently changed settings.")


class RecentChangesMixin:
    """Creates the Recently changed settings dock and wires setting edits into it."""

    def _init_recent_changes(self):
        self.recent_panel = RecentChangesPanel(self)
        box = QDockWidget("Recently changed", self)
        box.setObjectName("recent_changes_dock")
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        box.setWidget(self.recent_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
        target = getattr(self, "settings_dock", None) or getattr(self, "contextual_dock", None)
        if target is not None:
            self.tabifyDockWidget(target, box)
        box.hide()
        self.recent_dock = box
        self.recent_changes = self.recent_panel
        self.recent_changes_action = box.toggleViewAction()
        self.recent_changes_action.setText("Recently changed")
        self.recent_changes_action.setToolTip(
            "Settings changed in this session with revert and jump"
        )
        self.recent_changes_action.setObjectName("recentChangesAction")
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        if view_menu is not None:
            view_menu.addAction(self.recent_changes_action)
        settings = getattr(self, "settings", None)
        if settings is not None and hasattr(settings, "setting_changed"):
            settings.setting_changed.connect(self.recent_panel.record_change)


__all__ = ["RecentChangesMixin", "RecentChangesPanel"]
