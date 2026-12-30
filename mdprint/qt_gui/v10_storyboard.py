"""Workbench v10 storyboard stage timeline (item 33)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .. import v10_tools


def _dock(host, attr):
    dock = getattr(host, attr, None)
    if dock is None:
        docks = getattr(host, 'extra_docks', {}) or {}
        dock = docks.get(attr.removesuffix('_dock') if attr.endswith('_dock') else attr)
    return dock


class StageCardWidget(QWidget):
    """Painted stage card with thumbnail, panel list and active marker."""

    def __init__(self, stage, active=False):
        super().__init__()
        self.stage = stage
        self.active = active
        self.setObjectName("storyboardStageCard")
        self.setAccessibleName(f"Storyboard stage {stage['name']}")
        self.setFixedSize(150, 52)

    def set_active(self, active):
        if self.active != active:
            self.active = active
            self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), QColor("#182c36") if not self.active else QColor("#204b43"))
            painter.setPen(QPen(QColor("#5fe0bd" if self.active else "#3e5563"), 2 if self.active else 1))
            painter.drawRoundedRect(self.rect().adjusted(1, 1, -2, -2), 4, 4)
            # thumbnail outline of panel group
            painter.setPen(QPen(QColor("#e0a35c"), 1))
            painter.setBrush(QColor("#22343f"))
            painter.drawRect(7, 9, 30, 32)
            for row in range(3):
                painter.drawLine(10, 15 + row * 8, 33, 15 + row * 8)
            painter.setPen(QColor("#d8e8e4"))
            painter.drawText(44, 20, self.stage["name"])
            painter.setPen(QColor("#9fb6c0"))
            painter.drawText(44, 35, f"{len(self.stage.get('panels', []))} panels · drag to reorder")
            painter.drawText(44, 47, ", ".join(self.stage.get("panels", [])[:2]))
        finally:
            painter.end()


class StoryboardPanel(QWidget):
    """Item 33: video-editor style stage timeline with panel groups and job storyboards."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.stages = [dict(stage) for stage in v10_tools.STORY_STAGES]
        self.cards = {}
        self.current = 0
        self.setObjectName("storyboardPanel")
        self.setAccessibleName("Storyboard workflow timeline")
        root = QVBoxLayout(self)
        root.setContentsMargins(5, 3, 5, 3)
        self.list = QListWidget()
        self.list.setAccessibleName("Storyboard stage cards (drag to reorder)")
        self.list.setFlow(QListWidget.Flow.LeftToRight)
        self.list.setSpacing(4)
        self.list.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list.setMaximumHeight(66)
        self.list.model().rowsMoved.connect(self._rows_moved)
        root.addWidget(self.list)
        row = QHBoxLayout()
        self.prev_button = QPushButton("◀")
        self.prev_button.setAccessibleName("Previous storyboard stage")
        self.prev_button.clicked.connect(lambda: self.scrub_to(max(0, self.current - 1)))
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName("Storyboard stage scrubber")
        self.slider.valueChanged.connect(self.scrub_to)
        self.next_button = QPushButton("▶")
        self.next_button.setAccessibleName("Next storyboard stage")
        self.next_button.clicked.connect(lambda: self.scrub_to(min(len(self.stages) - 1, self.current + 1)))
        self.focus_check = QCheckBox("Focus stage panels")
        self.focus_check.setAccessibleName("Focus panel group for active storyboard stage")
        self.focus_check.toggled.connect(lambda _checked: self.scrub_to(self.current))
        self.save_button = QPushButton("Save")
        self.save_button.setAccessibleName("Save storyboard for this job")
        self.save_button.clicked.connect(self.save_storyboard)
        self.load_button = QPushButton("Load")
        self.load_button.setAccessibleName("Load storyboard for this job")
        self.load_button.clicked.connect(self.load_storyboard)
        for widget in (self.prev_button, self.slider, self.next_button, self.focus_check, self.save_button, self.load_button):
            row.addWidget(widget, 1 if widget is self.slider else 0)
        root.addLayout(row)
        self.status = QLabel("Stages: Import → Style → Proof → Impose → Print")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self._rebuild()

    def _rebuild(self, current=None):
        current = self.current if current is None else current
        self.list.blockSignals(True)
        self.list.clear()
        self.cards = {}
        for index, stage in enumerate(self.stages):
            item = QListWidgetItem()
            card = StageCardWidget(stage, active=index == current)
            item.setSizeHint(QSize(152, 52))
            item.setData(Qt.ItemDataRole.UserRole, stage["id"])
            item.setToolTip(f"{stage['name']} · panels: {', '.join(stage['panels'])}")
            self.list.addItem(item)
            self.list.setItemWidget(item, card)
            self.cards[stage["id"]] = card
        self.list.blockSignals(False)
        self.slider.blockSignals(True)
        self.slider.setRange(0, max(0, len(self.stages) - 1))
        self.slider.setValue(max(0, min(len(self.stages) - 1, current)))
        self.slider.blockSignals(False)

    def _rows_moved(self, *_args):
        order = [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]
        active_id = self.stages[self.current]["id"] if self.stages else ""
        self.stages = v10_tools.reorder_stages(order, self.stages)
        self.current = next((i for i, s in enumerate(self.stages) if s["id"] == active_id), 0)
        self._rebuild(self.current)
        self.status.setText("Storyboard order: " + " → ".join(stage["name"] for stage in self.stages))
        return True

    def reorder_stages(self, order):
        active_id = self.stages[self.current]["id"] if self.stages else ""
        self.stages = v10_tools.reorder_stages(order, self.stages)
        self.current = next((i for i, s in enumerate(self.stages) if s["id"] == active_id), 0)
        self._rebuild(self.current)
        self.status.setText("Storyboard order: " + " → ".join(stage["name"] for stage in self.stages))
        return [stage["id"] for stage in self.stages]

    def move_stage(self, stage_id, delta):
        order = [s["id"] for s in self.stages]
        if stage_id not in order:
            return False
        old = order.index(stage_id)
        target = max(0, min(len(order) - 1, old + int(delta)))
        order.insert(target, order.pop(old))
        self.reorder_stages(order)
        return True

    def _stage_docks(self, stage):
        result = []
        for name in stage.get("panels", []):
            dock = _dock(self.host, f"{name}_dock") or _dock(self.host, name)
            if dock is not None and dock not in result:
                result.append(dock)
        return result

    def _show_stage(self, stage):
        docks = self._stage_docks(stage)
        all_docks = []
        for dock in list(getattr(self.host, "workspace_docks", {}).values()) + list(getattr(self.host, "extra_docks", {}).values()):
            if dock is not None and dock not in all_docks:
                all_docks.append(dock)
        if self.focus_check.isChecked():
            for dock in all_docks:
                dock.setVisible(dock in docks)
        for dock in docks:
            dock.show()
            dock.raise_()
        if stage["id"] == "proof" and hasattr(self.host, "preview"):
            self.host.preview.show()
            self.host.preview.raise_()
        return [dock.windowTitle() for dock in docks]

    def scrub_to(self, index):
        if not self.stages:
            return False
        index = max(0, min(len(self.stages) - 1, int(index)))
        self.current = index
        self.slider.blockSignals(True)
        self.slider.setValue(index)
        self.slider.blockSignals(False)
        for stage_id, card in self.cards.items():
            card.set_active(stage_id == self.stages[index]["id"])
        shown = self._show_stage(self.stages[index])
        if hasattr(self.host, "_report"):
            self.host._report(f"Storyboard stage · {self.stages[index]['name']}")
        self.status.setText(
            f"Stage {index + 1}/{len(self.stages)} · {self.stages[index]['name']} · panels: {', '.join(self.stages[index]['panels'])}"
            + (f" · raised: {', '.join(shown)}" if shown else "")
        )
        self.list.setCurrentRow(index)
        return True

    def _pref_key(self):
        inputs = getattr(getattr(self.host, "job", None), "inputs", None) or []
        key = Path(inputs[0]).name if inputs else "untitled"
        return "storyboard/" + key.replace(" ", "_")

    def save_storyboard(self):
        prefs = getattr(self.host, "preferences", None)
        if prefs is None:
            return False
        prefs.setValue(self._pref_key(), ",".join(stage["id"] for stage in self.stages))
        prefs.setValue(self._pref_key() + "/current", str(self.current))
        prefs.sync()
        self.status.setText("Saved storyboard · " + " → ".join(stage["name"] for stage in self.stages))
        return True

    def load_storyboard(self):
        prefs = getattr(self.host, "preferences", None)
        if prefs is None:
            return False
        raw = str(prefs.value(self._pref_key(), "") or "")
        if not raw:
            return False
        self.stages = v10_tools.reorder_stages(raw.split(","), self.stages)
        try:
            saved = int(prefs.value(self._pref_key() + "/current", 0) or 0)
        except (TypeError, ValueError):
            saved = 0
        self.current = max(0, min(len(self.stages) - 1, saved))
        self._rebuild(self.current)
        return True


__all__ = ["StageCardWidget", "StoryboardPanel"]
