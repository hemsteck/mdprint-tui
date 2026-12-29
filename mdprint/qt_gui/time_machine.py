"""UI v6 Slice 3: bottom time-machine scrubber with filmstrip, hover preview and branches."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)


def _placeholder_pixmap(label, color="#1d3340"):
    pix = QPixmap(120, 72)
    pix.fill(QColor(color))
    painter = QPainter(pix)
    try:
        painter.setPen(QColor("#d8e8e4"))
        painter.drawText(
            pix.rect().adjusted(4, 4, -4, -4),
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            str(label),
        )
    finally:
        painter.end()
    return pix


class TimeMachinePanel(QWidget):
    """Filmstrip + slider scrubber over activity snapshots, with named branches."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.film_items = []
        self.branches = {}
        self.current_index = 0
        self.preview_index = -1
        self._updating = False
        self.setObjectName("timeMachinePanel")
        self.setAccessibleName("Time machine scrubber")
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 3, 4, 3)
        root.setSpacing(3)
        header = QHBoxLayout()
        header.setSpacing(4)
        self.title = QLabel("Time machine")
        self.title.setObjectName("timeMachineTitle")
        header.addWidget(self.title)
        self.snapshot_name_edit = QLineEdit()
        self.snapshot_name_edit.setAccessibleName("Snapshot or branch name")
        self.snapshot_name_edit.setPlaceholderText("Name snapshot / branch…")
        self.snapshot_name_edit.setMaximumWidth(170)
        self.save_snapshot_button = QPushButton("Save snapshot")
        self.save_snapshot_button.setAccessibleName("Save named snapshot or branch")
        self.save_snapshot_button.clicked.connect(self._save_from_button)
        self.branch_combo = QComboBox()
        self.branch_combo.setAccessibleName("Named snapshots and branches")
        self.branch_combo.setMinimumWidth(130)
        self.restore_branch_button = QPushButton("Restore branch")
        self.restore_branch_button.setAccessibleName("Restore selected snapshot branch")
        self.restore_branch_button.clicked.connect(self._restore_selected_branch)
        self.delete_branch_button = QPushButton("Delete branch")
        self.delete_branch_button.setAccessibleName("Delete selected snapshot branch")
        self.delete_branch_button.clicked.connect(self._delete_selected_branch)
        header.addWidget(self.snapshot_name_edit)
        header.addWidget(self.save_snapshot_button)
        header.addStretch(1)
        header.addWidget(QLabel("Branches"))
        header.addWidget(self.branch_combo)
        header.addWidget(self.restore_branch_button)
        header.addWidget(self.delete_branch_button)
        root.addLayout(header)
        self.filmstrip = QListWidget()
        self.filmstrip.setObjectName("timeMachineFilmstrip")
        self.filmstrip.setAccessibleName("Time machine filmstrip thumbnails")
        self.filmstrip.setViewMode(QListWidget.ViewMode.IconMode)
        self.filmstrip.setFlow(QListWidget.Flow.LeftToRight)
        self.filmstrip.setWrapping(False)
        self.filmstrip.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.filmstrip.setMovement(QListWidget.Movement.Static)
        self.filmstrip.setIconSize(QSize(120, 72))
        self.filmstrip.setFixedHeight(104)
        self.filmstrip.setSpacing(3)
        self.filmstrip.setMouseTracking(True)
        self.filmstrip.itemEntered.connect(self._item_hovered)
        self.filmstrip.itemClicked.connect(self._item_clicked)
        root.addWidget(self.filmstrip)
        slider_row = QHBoxLayout()
        slider_row.setSpacing(4)
        self.time_slider = QSlider(Qt.Orientation.Horizontal)
        self.time_slider.setAccessibleName("Time machine session scrubber")
        self.time_slider.setSingleStep(1)
        self.time_slider.setPageStep(1)
        self.time_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.time_slider.sliderPressed.connect(self._slider_pressed)
        self.time_slider.sliderMoved.connect(self.preview_at)
        self.time_slider.sliderReleased.connect(self._slider_released)
        self.position_label = QLabel("0 / 0")
        self.position_label.setObjectName("timeMachinePosition")
        slider_row.addWidget(QLabel("Scrub"))
        slider_row.addWidget(self.time_slider, 1)
        slider_row.addWidget(self.position_label)
        root.addLayout(slider_row)
        detail_row = QHBoxLayout()
        detail_row.setSpacing(5)
        self.preview_label = QLabel()
        self.preview_label.setObjectName("timeMachinePreview")
        self.preview_label.setFixedSize(168, 100)
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setAccessibleName("Time machine hover preview")
        self.preview_caption = QLabel(
            "Hover the filmstrip or drag the slider to preview; release to restore."
        )
        self.preview_caption.setObjectName("timeMachineCaption")
        self.preview_caption.setWordWrap(True)
        self.status = QLabel("Session filmstrip ready.")
        self.status.setObjectName("timeMachineStatus")
        self.status.setWordWrap(True)
        caption_col = QVBoxLayout()
        caption_col.setSpacing(1)
        caption_col.addWidget(self.preview_caption)
        caption_col.addWidget(self.status)
        caption_col.addStretch(1)
        detail_row.addWidget(self.preview_label)
        detail_row.addLayout(caption_col, 1)
        root.addLayout(detail_row)
        hint = QLabel(
            "Enter snapshots apply snapshots to all panels. Thumbnails capture the workbench at each recorded change."
        )
        hint.setObjectName("timeMachineHint")
        hint.setWordWrap(True)
        root.addWidget(hint)
        self.refresh()

    def entries(self):
        host = self.host
        entries = [
            {
                "index": 0,
                "kind": "baseline",
                "label": "Original",
                "detail": "Session start",
                "snapshot": getattr(host, "_activity_baseline_snapshot", None),
                "thumb": getattr(host, "_activity_baseline_thumb", None),
            }
        ]
        events = getattr(host, "_activity_events", []) or []
        for index, event in enumerate(events, start=1):
            entries.append(
                {
                    "index": index,
                    "id": event.get("id"),
                    "kind": event.get("kind", "change"),
                    "label": event.get("label", ""),
                    "detail": event.get("detail", ""),
                    "time": event.get("time", ""),
                    "snapshot": event.get("after_snapshot"),
                    "thumb": event.get("thumb"),
                }
            )
        return entries

    def refresh(self):
        entries = self.entries()
        self._updating = True
        try:
            self.filmstrip.clear()
            self.film_items = []
            for entry in entries:
                thumb = entry.get("thumb")
                if not isinstance(thumb, QPixmap) or thumb.isNull():
                    thumb = _placeholder_pixmap(
                        entry["label"][:18], "#26404f" if entry["kind"] == "baseline" else "#1d3340"
                    )
                item = QListWidgetItem(
                    QIcon(thumb), f"#{entry['index']} · {entry['kind']}\n{entry['label']}"
                )
                item.setData(Qt.ItemDataRole.UserRole, entry["index"])
                item.setToolTip(
                    f"#{entry['index']} · {entry['kind']} · {entry['label']} · {entry['detail']}"
                )
                item.setSizeHint(QSize(132, 86))
                self.filmstrip.addItem(item)
                self.film_items.append(item)
            count = max(0, len(entries) - 1)
            self.time_slider.blockSignals(True)
            self.time_slider.setRange(0, count)
            self.time_slider.setValue(min(self.current_index, count))
            self.time_slider.blockSignals(False)
            self.position_label.setText(f"{min(self.current_index, count)} / {count}")
            self.title.setText(f"Time machine · {count} change(s)")
            if entries:
                self._show_preview(entries[min(self.current_index, len(entries) - 1)], hover=False)
            self._refresh_branches()
        finally:
            self._updating = False

    def _refresh_branches(self):
        current = self.branch_combo.currentText()
        self.branch_combo.blockSignals(True)
        self.branch_combo.clear()
        for name in sorted(self.branches):
            self.branch_combo.addItem(name)
        index = self.branch_combo.findText(current)
        if index >= 0:
            self.branch_combo.setCurrentIndex(index)
        self.branch_combo.blockSignals(False)
        has_any = bool(self.branches)
        self.restore_branch_button.setEnabled(has_any)
        self.delete_branch_button.setEnabled(has_any)

    def entry_at(self, index):
        entries = self.entries()
        if 0 <= index < len(entries):
            return entries[index]
        return None

    def _show_preview(self, entry, hover=True):
        thumb = entry.get("thumb")
        if not isinstance(thumb, QPixmap) or thumb.isNull():
            thumb = _placeholder_pixmap(entry["label"][:18])
        self.preview_label.setPixmap(
            thumb.scaled(
                self.preview_label.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        prefix = "Hover preview" if hover else "Position"
        self.preview_caption.setText(
            f"{prefix} · #{entry['index']} · {entry['kind']} · {entry['label']} · {entry['detail']}"
        )

    def preview_at(self, index):
        entry = self.entry_at(int(index))
        if entry is None:
            return None
        self.preview_index = int(index)
        self._show_preview(entry, hover=True)
        self.status.setText(
            f"Previewing #{entry['index']} · {entry['label']} — release to restore this state."
        )
        return entry

    def restore_at(self, index):
        index = int(index)
        entry = self.entry_at(index)
        if entry is None or entry.get("snapshot") is None:
            self.status.setText("No snapshot at this position.")
            return False
        result = self.host.jump_activity_snapshot(entry["snapshot"])
        if result:
            self.current_index = index
            self._updating = True
            try:
                self.time_slider.blockSignals(True)
                self.time_slider.setValue(index)
                self.time_slider.blockSignals(False)
                self.position_label.setText(f"{index} / {max(0, len(self.entries()) - 1)}")
                self.filmstrip.setCurrentRow(index)
                self._show_preview(entry, hover=False)
            finally:
                self._updating = False
            self.status.setText(f"Restored #{index} · {entry['label']} · {entry['detail']}")
            if hasattr(self.host, "_report"):
                self.host._report(f"Time machine · restored #{index} · {entry['label']}")
        return result

    def _item_hovered(self, item):
        if item is not None and not self._updating:
            self.preview_at(item.data(Qt.ItemDataRole.UserRole))

    def _item_clicked(self, item):
        if item is not None:
            self.restore_at(item.data(Qt.ItemDataRole.UserRole))

    def _slider_pressed(self):
        self.preview_at(self.time_slider.value())

    def _slider_released(self):
        self.restore_at(self.time_slider.value())

    def save_snapshot(self, name=None, index=None):
        if index is None:
            index = self.current_index
        label = str(name or self.snapshot_name_edit.text() or "").strip()
        if not label:
            label = f"Snapshot {len(self.branches) + 1}"
        entry = self.entry_at(int(index))
        if entry is None or entry.get("snapshot") is None:
            self.status.setText("Nothing to save at this position.")
            return None
        thumb = entry.get("thumb")
        if not isinstance(thumb, QPixmap) or thumb.isNull():
            thumb = _placeholder_pixmap(entry["label"][:18])
        self.branches[label] = {
            "name": label,
            "index": int(index),
            "snapshot": entry["snapshot"],
            "thumb": QPixmap(thumb),
            "label": entry["label"],
            "time": datetime.now().strftime("%H:%M:%S"),
        }
        self._refresh_branches()
        self.branch_combo.setCurrentIndex(self.branch_combo.findText(label))
        self.status.setText(f"Saved branch '{label}' at #{entry['index']} · {entry['label']}")
        return label

    def _save_from_button(self):
        name = self.save_snapshot()
        if name:
            self.snapshot_name_edit.clear()

    def restore_branch(self, name):
        branch = self.branches.get(str(name))
        if branch is None:
            return False
        result = self.host.jump_activity_snapshot(branch["snapshot"])
        if result:
            self.current_index = branch["index"]
            self.refresh()
            self.status.setText(f"Restored branch '{name}' · {branch['label']}")
        return result

    def _restore_selected_branch(self):
        self.restore_branch(self.branch_combo.currentText())

    def delete_branch(self, name):
        if str(name) in self.branches:
            self.branches.pop(str(name), None)
            self._refresh_branches()
            self.status.setText(f"Deleted branch '{name}'")
            return True
        return False

    def _delete_selected_branch(self):
        self.delete_branch(self.branch_combo.currentText())


class TimeMachineMixin:
    """Adds the bottom Time machine dock wired to activity snapshots."""

    def _init_time_machine(self):
        self.time_machine_panel = TimeMachinePanel(self)
        box = QDockWidget("Time machine", self)
        box.setObjectName("time_machine_dock")
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        box.setWidget(self.time_machine_panel)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, box)
        box.hide()
        box.visibilityChanged.connect(
            lambda visible: self.time_machine_panel.refresh() if visible else None
        )
        self.time_machine_dock = box
        self.time_machine = self.time_machine_panel
        self.time_machine_action = box.toggleViewAction()
        self.time_machine_action.setText("Time machine scrubber")
        self.time_machine_action.setToolTip(
            "Rewind the session with filmstrip thumbnails, hover preview and branches"
        )
        self.time_machine_action.setObjectName("timeMachineAction")
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        if view_menu is not None:
            view_menu.addAction(self.time_machine_action)


__all__ = ["TimeMachineMixin", "TimeMachinePanel"]
