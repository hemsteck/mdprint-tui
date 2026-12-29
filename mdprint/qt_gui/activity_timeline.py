"""UI v6 Slice 1: Global activity / undo timeline across settings, CSS, workspace, batch and theme."""

from __future__ import annotations

import copy
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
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

from ..spec import Job
from . import theme, workspace_layouts
from .workspace_center import VARIANT_ITEMS


def _shown(value):
    if value is None or value == "":
        return "(empty)"
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


class ActivityTimelinePanel(QWidget):
    """Session timeline with diff previews, revert, jump-to-state, undo and redo."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.events = []
        self.jump_buttons = {}
        self.revert_buttons = {}
        self.setObjectName("activityTimelinePanel")
        self.setAccessibleName("Global activity and undo timeline")
        root = QVBoxLayout(self)
        root.setContentsMargins(5, 5, 5, 5)
        root.setSpacing(3)
        self.title = QLabel("Activity timeline")
        self.title.setObjectName("activityTimelineTitle")
        root.addWidget(self.title)
        self.search = QLineEdit()
        self.search.setAccessibleName("Search activity timeline")
        self.search.setPlaceholderText("Filter changes by label, kind or value…")
        self.search.textChanged.connect(lambda _text: self.refresh())
        root.addWidget(self.search)
        self.table = QTableWidget(0, 4)
        self.table.setAccessibleName("Activity timeline table")
        self.table.setHorizontalHeaderLabels(["Time", "Kind", "Change", "Actions"])
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        root.addWidget(self.table, 1)
        controls = QHBoxLayout()
        controls.setSpacing(3)
        self.undo_button = QPushButton("Undo state")
        self.undo_button.setAccessibleName("Undo timeline state change")
        self.undo_button.clicked.connect(self.undo)
        self.redo_button = QPushButton("Redo state")
        self.redo_button.setAccessibleName("Redo timeline state change")
        self.redo_button.clicked.connect(self.redo)
        self.clear_button = QPushButton("Clear")
        self.clear_button.setAccessibleName("Clear activity timeline")
        self.clear_button.clicked.connect(self.clear)
        controls.addWidget(self.undo_button)
        controls.addWidget(self.redo_button)
        controls.addStretch(1)
        controls.addWidget(self.clear_button)
        root.addLayout(controls)
        self.status = QLabel(
            "Session changes appear here; Revert undoes one change, Jump restores that state."
        )
        self.status.setObjectName("activityTimelineStatus")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.refresh()

    def add_event(self, event):
        self.events.append(event)
        if len(self.events) > 80:
            self.events = self.events[-80:]
        self.refresh()

    def visible_events(self):
        needle = self.search.text().strip().casefold()
        rows = []
        for event in reversed(self.events):
            text = f"{event['kind']} {event['label']} {event['detail']}".casefold()
            if needle and needle not in text:
                continue
            rows.append(event)
        return rows

    def refresh(self):
        rows = self.visible_events()
        self.table.setRowCount(len(rows))
        self.jump_buttons = {}
        self.revert_buttons = {}
        for index, event in enumerate(rows):
            self.table.setItem(index, 0, QTableWidgetItem(event["time"]))
            self.table.setItem(index, 1, QTableWidgetItem(event["kind"]))
            change = QTableWidgetItem(f"{event['label']} · {event['detail']}")
            change.setToolTip(event["detail"])
            self.table.setItem(index, 2, change)
            holder = QWidget()
            buttons = QHBoxLayout(holder)
            buttons.setContentsMargins(0, 0, 0, 0)
            buttons.setSpacing(2)
            revert = QPushButton("Revert")
            revert.setAccessibleName(f"Revert activity {event['id']}")
            revert.clicked.connect(lambda _checked=False, eid=event["id"]: self.revert(eid))
            jump = QPushButton("Jump")
            jump.setAccessibleName(f"Jump to activity {event['id']}")
            jump.clicked.connect(lambda _checked=False, eid=event["id"]: self.jump(eid))
            buttons.addWidget(revert)
            buttons.addWidget(jump)
            self.table.setCellWidget(index, 3, holder)
            self.jump_buttons[event["id"]] = jump
            self.revert_buttons[event["id"]] = revert
        self.table.resizeRowsToContents()
        self.title.setText(f"Activity timeline · {len(self.events)} change(s)")
        self.undo_button.setEnabled(bool(getattr(self.host, "_activity_undo_stack", [])))
        self.redo_button.setEnabled(bool(getattr(self.host, "_activity_redo_stack", [])))

    def get_event(self, event_id):
        return next((item for item in self.events if item['id'] == event_id), None)

    def jump(self, event_id):
        event = self.get_event(event_id)
        if event is None:
            return False
        result = self.host.jump_activity_snapshot(event["after_snapshot"])
        if result:
            self.status.setText(f"Jumped to {event['label']} · {event['time']}")
        self.refresh()
        return result

    def revert(self, event_id):
        event = self.get_event(event_id)
        if event is None:
            return False
        result = self.host.jump_activity_snapshot(event["before_snapshot"])
        if result:
            self.status.setText(f"Reverted {event['label']} · {event['time']}")
        self.refresh()
        return result

    def undo(self):
        result = self.host.undo_activity_state()
        if result:
            self.status.setText("Undid timeline state")
        self.refresh()
        return result

    def redo(self):
        result = self.host.redo_activity_state()
        if result:
            self.status.setText("Redid timeline state")
        self.refresh()
        return result

    def clear(self):
        self.events.clear()
        self.refresh()
        self.status.setText("Cleared activity timeline.")


class ActivityTimelineMixin:
    """Captures global activity events and owns snapshot jump/undo/redo."""

    def _init_activity_timeline(self):
        self._activity_events = []
        self._activity_next_id = 1
        self._activity_undo_stack = []
        self._activity_redo_stack = []
        self._timeline_suppress = True
        self._last_activity_snapshot = self._capture_activity_snapshot()
        self._activity_baseline_snapshot = self._last_activity_snapshot
        self._activity_baseline_thumb = self._activity_thumbnail()
        self.activity_timeline_panel = ActivityTimelinePanel(self)
        self.activity_timeline = self.activity_timeline_panel
        box = QDockWidget("Activity timeline", self)
        box.setObjectName("activity_timeline_dock")
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        box.setWidget(self.activity_timeline_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
        target = getattr(self, "settings_dock", None) or getattr(self, "contextual_dock", None)
        if target is not None:
            self.tabifyDockWidget(target, box)
        box.hide()
        self.activity_timeline_dock = box
        self.activity_timeline_action = box.toggleViewAction()
        self.activity_timeline_action.setText("Activity timeline")
        self.activity_timeline_action.setToolTip(
            "Global activity, diff previews and undo/redo timeline"
        )
        self.activity_timeline_action.setObjectName("activityTimelineAction")
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        if view_menu is not None:
            view_menu.addAction(self.activity_timeline_action)
        settings = getattr(self, "settings", None)
        if settings is not None and hasattr(settings, "setting_changed"):
            settings.setting_changed.connect(self._record_setting_activity)
        self._timeline_suppress = False

    def _activity_thumbnail(self):
        pix = self.grab() if self.isVisible() and self.width() > 0 else QPixmap()
        if not pix.isNull():
            return pix.scaled(120, 72, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        placeholder = QPixmap(120, 72)
        placeholder.fill(QColor('#1d3340'))
        painter = QPainter(placeholder)
        try:
            painter.setPen(QColor('#d8e8e4'))
            painter.drawText(
                placeholder.rect().adjusted(4, 4, -4, -4),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                f'{len(getattr(self, "_activity_events", [])) + 1} · state',
            )
        finally:
            painter.end()
        return placeholder

    def _capture_activity_snapshot(self):
        app = QApplication.instance()
        try:
            workspace = dict(workspace_layouts.capture(self))
        except (AttributeError, RuntimeError, TypeError):
            workspace = {}
        return {
            "job": copy.deepcopy(self.job.to_dict()),
            "applied": dict(getattr(self.settings, "applied", {})),
            "locks": set(getattr(self.settings, "locks", set())),
            "workspace": workspace,
            "variant": getattr(self, "active_variant", None),
            "combo": self.workspace_combo.currentText()
            if hasattr(self, "workspace_combo")
            else "Standard",
            "theme": theme.theme_profile(app) if app is not None else {},
        }

    def _record_setting_activity(self, key, before, after):
        settings = getattr(self, "settings", None)
        rows = getattr(settings, "rows", {})
        row = rows.get(key)
        label = row.field.label if row is not None else key
        self.record_activity(
            "setting",
            label,
            f"{key}: {_shown(before)} → {_shown(after)}",
            key=key,
            before=before,
            after=after,
        )

    def record_activity(self, kind, label, detail="", *, key="", before=None, after=None):
        if getattr(self, "_timeline_suppress", False) or not hasattr(
            self, "activity_timeline_panel"
        ):
            return None
        after_snapshot = self._capture_activity_snapshot()
        event = {
            "id": self._activity_next_id,
            "time": datetime.now().strftime("%H:%M:%S"),
            "kind": str(kind),
            "label": str(label),
            "detail": str(detail),
            "key": str(key or ""),
            "before": before,
            "after": after,
            "before_snapshot": getattr(self, "_last_activity_snapshot", None),
            "after_snapshot": after_snapshot,
            "thumb": self._activity_thumbnail() if hasattr(self, "_activity_thumbnail") else None,
        }
        self._activity_next_id += 1
        self._last_activity_snapshot = after_snapshot
        self._activity_events.append(event)
        if len(self._activity_events) > 80:
            self._activity_events = self._activity_events[-80:]
        self.activity_timeline_panel.add_event(event)
        if hasattr(self, "time_machine_panel"):
            self.time_machine_panel.refresh()
        return event

    def jump_activity_snapshot(self, snapshot):
        if not snapshot:
            return False
        current = self._capture_activity_snapshot()
        if current.get("job") == snapshot.get("job") and current.get("combo") == snapshot.get(
            "combo"
        ):
            return True
        self._timeline_suppress = True
        try:
            self._apply_activity_snapshot(snapshot)
        finally:
            self._timeline_suppress = False
        self._activity_undo_stack.append(current)
        self._activity_undo_stack = self._activity_undo_stack[-30:]
        self._activity_redo_stack = []
        if hasattr(self, "activity_timeline_panel"):
            self.activity_timeline_panel.refresh()
        if hasattr(self, "_report"):
            self._report("Activity timeline · jumped to state")
        return True

    def _apply_activity_snapshot(self, snapshot):
        settings = getattr(self, "settings", None)
        if settings is None:
            return
        state = {
            "job": Job.from_dict(copy.deepcopy(snapshot.get("job", {}))),
            "applied": dict(snapshot.get("applied", {})),
            "locks": set(snapshot.get("locks", set())),
        }
        settings._restore_state(state)
        workspace = snapshot.get("workspace")
        if workspace:
            workspace_layouts.apply_state(self, workspace)
        self.active_variant = snapshot.get("variant")
        combo = snapshot.get("combo", "Standard")
        if hasattr(self, "_sync_workspace_combo"):
            self._sync_workspace_combo(combo)
        theme_name = snapshot.get("theme") or {}
        app = QApplication.instance()
        if app is not None and theme_name:
            theme.apply_theme(
                app,
                theme_name.get("theme", "light"),
                theme_name.get("density", "compact"),
                theme_name.get("tab_size", "comfortable"),
                theme_name.get("ui_scale", 100),
                theme_name.get("accent", ""),
                theme_name.get("tokens", {}),
            )
            panel = getattr(self, "theme_panel", None)
            if panel is not None:
                panel.sync_from_app()
        if hasattr(settings, "job_changed"):
            settings.job_changed.emit()
        self._last_activity_snapshot = copy.deepcopy(snapshot)

    def undo_activity_state(self):
        if not getattr(self, "_activity_undo_stack", None):
            return False
        snapshot = self._activity_undo_stack.pop()
        current = self._capture_activity_snapshot()
        self._timeline_suppress = True
        try:
            self._apply_activity_snapshot(snapshot)
        finally:
            self._timeline_suppress = False
        self._activity_redo_stack.append(current)
        if hasattr(self, "activity_timeline_panel"):
            self.activity_timeline_panel.refresh()
        return True

    def redo_activity_state(self):
        if not getattr(self, "_activity_redo_stack", None):
            return False
        snapshot = self._activity_redo_stack.pop()
        current = self._capture_activity_snapshot()
        self._timeline_suppress = True
        try:
            self._apply_activity_snapshot(snapshot)
        finally:
            self._timeline_suppress = False
        self._activity_undo_stack.append(current)
        if hasattr(self, "activity_timeline_panel"):
            self.activity_timeline_panel.refresh()
        return True

    def select_workspace(self, name):
        result = super().select_workspace(name)
        if result is not None and name not in VARIANT_ITEMS:
            self.record_activity("workspace", f"Workspace {name}", f"Switched to {name}")
        return result

    def apply_variant_layout(self, name):
        result = super().apply_variant_layout(name)
        title = next(
            (label for label, value in VARIANT_ITEMS.items() if value == str(result).lower()),
            str(name),
        )
        self.record_activity("workspace", f"Workspace {title}", f"Variant {result}")
        return result


__all__ = ["ActivityTimelineMixin", "ActivityTimelinePanel"]
