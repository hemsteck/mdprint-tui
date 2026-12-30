"""Workbench v10 overlays: layout inspector (22), proof loupe (31), storyboard (33)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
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
    return getattr(host, attr, None)


class LayoutInspectorOverlay(QWidget):
    """Item 22: live grid/measurement overlay for sidebars and the proof area."""

    columnResized = Signal(str, int)
    columnSelected = Signal(dict)

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.requested = True
        self.selected = ""
        self.dragging = None
        self.setObjectName("layoutInspectorOverlay")
        self.setAccessibleName("Live layout inspector grid overlay")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setStyleSheet("background: transparent;")

    def measure(self):
        host = self.host
        result = []
        origin = self.mapFrom(host, QPoint(0, 0))
        for side in ("left", "right"):
            getter = getattr(host, "sidebar_columns", None)
            columns = getter(side) if callable(getter) else []
            for index, group in enumerate(columns):
                if not group:
                    continue
                anchor = max(
                    group,
                    key=lambda dock: dock.geometry().width() * max(1, dock.geometry().height()),
                )
                geo = anchor.geometry()
                result.append(
                    {
                        "id": f"{side}:{index}",
                        "side": side,
                        "index": index,
                        "label": f"{side}:{index}",
                        "x": geo.x() - origin.x(),
                        "y": geo.y() - origin.y(),
                        "w": geo.width(),
                        "h": geo.height(),
                        "min_w": 140,
                        "max_w": 460,
                        "gap": 6,
                        "docks": [d.windowTitle() for d in group],
                    }
                )
        preview = getattr(host, "preview", None)
        if preview is not None and preview.isVisible():
            geo = preview.geometry()
            result.append(
                {
                    "id": "proof",
                    "side": "center",
                    "index": 0,
                    "label": "proof",
                    "x": geo.x() - origin.x(),
                    "y": geo.y() - origin.y(),
                    "w": geo.width(),
                    "h": geo.height(),
                    "min_w": 300,
                    "max_w": 2400,
                    "gap": 6,
                    "docks": ["Proof"],
                }
            )
        return result

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), QColor(10, 30, 36, 28))
            rects = self.measure()
            gap = 6
            for index, item in enumerate(rects):
                selected = item["id"] == self.selected
                color = QColor(
                    "#5fe0bd" if selected else "#46a8ff" if item["side"] == "center" else "#e0a35c"
                )
                painter.setPen(QPen(color, 2 if selected else 1))
                painter.setBrush(
                    QColor(70, 168, 255, 24)
                    if item["side"] == "center"
                    else QColor(224, 163, 92, 24)
                )
                rect = QRectF(item["x"], item["y"], item["w"], item["h"])
                painter.drawRect(rect)
                text = f"{item['label']} · {item['w']}px (min {item['min_w']} max {item['max_w']})"
                painter.fillRect(
                    QRectF(item["x"] + 3, item["y"] + 3, min(item["w"] - 6, 250), 20),
                    QColor(16, 34, 42, 220),
                )
                painter.setPen(QColor("#d8e8e4"))
                painter.drawText(int(item["x"] + 7), int(item["y"] + 17), text)
                if item["side"] != "center":
                    painter.setPen(QPen(QColor("#ffcf7a"), 1, Qt.PenStyle.DashLine))
                    painter.drawLine(
                        item["x"] + item["w"] + gap // 2,
                        item["y"],
                        item["x"] + item["w"] + gap // 2,
                        item["y"] + item["h"],
                    )
                    painter.drawText(
                        int(item["x"] + item["w"] + gap + 2),
                        int(item["y"] + item["h"] // 2),
                        "6px gap",
                    )
            painter.setPen(QColor("#d8e8e4"))
            painter.drawText(
                8,
                self.height() - 8,
                f"{len(rects)} layout regions · drag a sidebar edge to resize · 6px gaps · min/max constraints shown",
            )
        finally:
            painter.end()

    def select_at(self, point):
        for item in reversed(self.measure()):
            if (
                item["x"] <= point.x() <= item["x"] + item["w"]
                and item["y"] <= point.y() <= item["y"] + item["h"]
            ):
                self.selected = item["id"]
                self.columnSelected.emit(dict(item))
                self.update()
                return dict(item)
        return None

    def begin_drag(self, side, index, width):
        self.dragging = {"side": side, "index": index, "start_width": int(width)}
        return self.dragging

    def drag_to(self, width):
        if not self.dragging:
            return False
        width = max(140, min(460, int(width)))
        self.dragging["width"] = width
        self.columnResized.emit(self.dragging["side"], width)
        self.update()
        return width

    def end_drag(self):
        self.dragging = None

    def mousePressEvent(self, event):
        point = event.position().toPoint()
        hit = self.select_at(point)
        if hit and hit["side"] != "center":
            edge = point.x() >= hit["x"] + hit["w"] - 14
            if edge or True:
                self.begin_drag(hit["side"], hit["index"], hit["w"])
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.dragging:
            self.drag_to(
                self.dragging["start_width"]
                + (
                    event.position().toPoint().x()
                    - (self.measure()[0]["x"] if self.measure() else 0)
                )
            )
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self.end_drag()
        super().mouseReleaseEvent(event)


class ProofLoupe(QWidget):
    """Item 31: magnifier lens with rulers, colour picker and pinned readout."""

    def __init__(self, host):
        super().__init__(host, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.host = host
        self.source = None
        self.last = {}
        self.pinned = {}
        self.zoom = 2
        self.setObjectName("proofLoupe")
        self.setAccessibleName("Proof loupe and measure tool")
        self.resize(180, 250)
        self.image = QPixmap()
        self.ruler = "0 px"

    def set_source(self, widget):
        self.source = widget
        if widget is not None:
            widget.installEventFilter(self)
        return widget

    def inspect_at(self, point, source=None):
        widget = source or self.source
        if widget is None:
            return None
        self.source = widget
        local = QPoint(point)
        color = QColor("#ffffff")
        try:
            grab = widget.grab().toImage()
            if grab.width() and grab.height():
                local = QPoint(
                    max(0, min(grab.width() - 1, local.x())),
                    max(0, min(grab.height() - 1, local.y())),
                )
                color = grab.pixelColor(local)
                size = 32 // self.zoom
                self.image = QPixmap.fromImage(
                    grab.copy(
                        max(0, local.x() - size), max(0, local.y() - size), 2 * size, 2 * size
                    )
                )
            else:
                self.image = widget.grab()
        except (RuntimeError, ValueError):
            self.image = QPixmap()
        geo = widget.rect()
        mm_per_px = 25.4 / 96.0
        self.last = {
            "x": local.x(),
            "y": local.y(),
            "page_x_mm": round(local.x() * mm_per_px, 2),
            "page_y_mm": round(local.y() * mm_per_px, 2),
            "color": color.name(),
            "rgb": [color.red(), color.green(), color.blue()],
            "width_px": geo.width(),
            "height_px": geo.height(),
            "ruler": f"{local.x()} px · {local.x() * mm_per_px:.1f} mm",
            "gap_to_right_mm": round((geo.width() - local.x()) * mm_per_px, 2),
            "gap_to_bottom_mm": round((geo.height() - local.y()) * mm_per_px, 2),
            "ruler_step_px": 10,
            "units": "px/pt",
        }
        self.ruler = self.last["ruler"]
        self.update()
        return dict(self.last)

    def pin(self):
        self.pinned = dict(self.last)
        return dict(self.pinned)

    def update_from_global(self, global_pos):
        if self.source is None:
            return None
        local = self.source.mapFromGlobal(global_pos)
        result = self.inspect_at(local, self.source)
        self.move(global_pos + QPoint(18, 18))
        self.show()
        return result

    def eventFilter(self, watched, event):
        if watched is self.source and event.type() == QEvent.Type.MouseMove:
            local = event.position().toPoint() if hasattr(event, "position") else event.pos()
            self.inspect_at(local, watched)
            self.move(watched.mapToGlobal(local) + QPoint(18, 18))
            self.show()
        elif watched is self.source and event.type() == QEvent.Type.Leave:
            self.hide()
        return super().eventFilter(watched, event)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), QColor("#14262f"))
            painter.setPen(QPen(QColor("#5fe0bd"), 1))
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
            if not self.image.isNull():
                painter.drawPixmap(8, 8, 164, 130, self.image)
                painter.setPen(QPen(QColor("#ff6b6b"), 1))
                painter.drawLine(90, 8, 90, 138)
                painter.drawLine(8, 73, 172, 73)
            painter.setPen(QColor("#d8e8e4"))
            painter.drawText(8, 154, f"x/y {self.last.get('x', 0)}/{self.last.get('y', 0)} px")
            painter.drawText(8, 170, f"ruler {self.last.get('ruler', '0 px')}")
            painter.drawText(8, 186, f"colour {self.last.get('color', '—')}")
            painter.drawText(
                8,
                202,
                f"gap R {self.last.get('gap_to_right_mm', 0)} mm · B {self.last.get('gap_to_bottom_mm', 0)} mm",
            )
            painter.drawText(
                8, 218, f"size {self.last.get('width_px', 0)}×{self.last.get('height_px', 0)} px"
            )
        finally:
            painter.end()


class StoryboardPanel(QWidget):
    """Item 33: stage cards timeline with drag reorder, scrub and saved job storyboards."""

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
        self.list.setAccessibleName("Storyboard stages (drag to reorder)")
        self.list.setFlow(QListWidget.Flow.LeftToRight)
        self.list.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.list.setMaximumHeight(64)
        self.list.model().rowsMoved.connect(self._rows_moved)
        root.addWidget(self.list)
        row = QHBoxLayout()
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, max(0, len(self.stages) - 1))
        self.slider.setAccessibleName("Storyboard stage scrubber")
        self.slider.valueChanged.connect(self.scrub_to)
        self.prev_button = QPushButton("◀")
        self.prev_button.setAccessibleName("Previous storyboard stage")
        self.prev_button.clicked.connect(lambda: self.scrub_to(max(0, self.current - 1)))
        self.next_button = QPushButton("▶")
        self.next_button.setAccessibleName("Next storyboard stage")
        self.next_button.clicked.connect(
            lambda: self.scrub_to(min(len(self.stages) - 1, self.current + 1))
        )
        self.save_button = QPushButton("Save")
        self.save_button.setAccessibleName("Save storyboard for this job")
        self.save_button.clicked.connect(self.save_storyboard)
        self.load_button = QPushButton("Load")
        self.load_button.setAccessibleName("Load storyboard for this job")
        self.load_button.clicked.connect(self.load_storyboard)
        for widget in (
            self.prev_button,
            self.slider,
            self.next_button,
            self.save_button,
            self.load_button,
        ):
            row.addWidget(widget, 1 if widget is self.slider else 0)
        root.addLayout(row)
        self.status = QLabel("Stages: Import → Style → Proof → Impose → Print")
        root.addWidget(self.status)
        self._rebuild()
        self.load_storyboard()

    def _rebuild(self):
        self.list.clear()
        self.cards = {}
        for stage in self.stages:
            item = QListWidgetItem(f"{stage['name']} · {', '.join(stage['panels'][:3])}")
            item.setData(Qt.ItemDataRole.UserRole, stage["id"])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsDragEnabled)
            self.list.addItem(item)
            self.cards[stage["id"]] = item
        self.slider.setRange(0, max(0, len(self.stages) - 1))

    def _rows_moved(self, *_args):
        order = [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]
        self.stages = v10_tools.reorder_stages(order, self.stages)
        self._rebuild()
        self.status.setText(
            "Storyboard order: " + " → ".join(stage["name"] for stage in self.stages)
        )
        return True

    def reorder_stages(self, order):
        self.stages = v10_tools.reorder_stages(order, self.stages)
        self._rebuild()
        self.status.setText(
            "Storyboard order: " + " → ".join(stage["name"] for stage in self.stages)
        )
        return [stage["id"] for stage in self.stages]

    def _show_stage(self, stage):
        for name in stage.get("panels", []):
            dock = _dock(self.host, f"{name}_dock")
            if dock is None:
                docks = getattr(self.host, "extra_docks", {})
                dock = docks.get(name)
            if dock is not None:
                dock.show()
                dock.raise_()
        if stage["id"] == "proof" and hasattr(self.host, "preview"):
            self.host.preview.raise_()

    def scrub_to(self, index):
        if not self.stages:
            return False
        index = max(0, min(len(self.stages) - 1, int(index)))
        self.current = index
        self.slider.blockSignals(True)
        self.slider.setValue(index)
        self.slider.blockSignals(False)
        self._show_stage(self.stages[index])
        if hasattr(self.host, "_report"):
            self.host._report(f"Storyboard stage · {self.stages[index]['name']}")
        self.status.setText(
            f"Stage {index + 1}/{len(self.stages)} · {self.stages[index]['name']} · panels: {', '.join(self.stages[index]['panels'])}"
        )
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
        prefs.sync()
        self.status.setText(
            "Saved storyboard · " + " → ".join(stage["name"] for stage in self.stages)
        )
        return True

    def load_storyboard(self):
        prefs = getattr(self.host, "preferences", None)
        raw = str(prefs.value(self._pref_key(), "") or "") if prefs is not None else ""
        if raw:
            self.stages = v10_tools.reorder_stages(raw.split(","), self.stages)
            self._rebuild()
            return True
        return False


__all__ = ["LayoutInspectorOverlay", "ProofLoupe", "StoryboardPanel"]
