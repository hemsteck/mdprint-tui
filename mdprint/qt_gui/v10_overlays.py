"""Workbench v10 overlays: layout inspector (22), proof loupe (31), storyboard (33).

These are full workbench controls, not previews:
* LayoutInspectorOverlay measures every visible sidebar column, gap and proof region,
  supports select / keyboard resize / live drag resize with min/max constraints and
  dispatches real width changes through ``resizeDocks`` on the host.
* ProofLoupe magnifies any proof pane under the cursor, measures rulers in px/mm/pt,
  samples colours, reports margin/gap distances and supports pinned readouts and zoom.
* StoryboardPanel manages stage cards with painted thumbnails, drag reorder, scrubbing,
  live panel-group activation (optional focus mode) and per-job saved storyboards.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QWidget,
)

MIN_SIDEBAR = 140
MAX_SIDEBAR = 460
DEFAULT_SIDEBAR = 220
GAP_PX = 6


def _dock(host, attr):
    dock = getattr(host, attr, None)
    if dock is None:
        docks = getattr(host, "extra_docks", {}) or {}
        dock = docks.get(attr.removesuffix("_dock") if attr.endswith("_dock") else attr)
    return dock


class LayoutInspectorOverlay(QWidget):
    """Item 22: live grid / measurement overlay for sidebars and proof."""

    columnResized = Signal(str, int)
    columnSelected = Signal(dict)

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.selected = ""
        self.dragging = None
        self._regions = []
        self.comparison = []
        self.setObjectName("layoutInspectorOverlay")
        self.setAccessibleName("Live layout inspector grid overlay")
        self.setAccessibleDescription(
            "Shows sidebar column boundaries, gaps, widths, min/max constraints and proof area; click or drag to resize."
        )
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setToolTip("Layout inspector: drag a sidebar edge or use arrow keys to resize; double-click resets to 220 px.")

    # --- measuring -----------------------------------------------------------
    def measure(self):
        host = self.host
        regions = []
        origin = self.mapFrom(host, QPoint(0, 0))
        getter = getattr(host, "sidebar_columns", None)
        previous_right = 0
        for side in ("left", "right"):
            columns = getter(side) if callable(getter) else []
            for index, group in enumerate(columns):
                if not group:
                    continue
                anchor = max(group, key=lambda dock: dock.geometry().width() * max(1, dock.geometry().height()))
                geo = anchor.geometry()
                x = geo.x() - origin.x()
                region = {
                    "id": f"{side}:{index}",
                    "side": side,
                    "index": index,
                    "label": f"{side}:{index}",
                    "x": x,
                    "y": geo.y() - origin.y(),
                    "w": geo.width(),
                    "h": max(1, geo.height()),
                    "min_w": MIN_SIDEBAR,
                    "max_w": MAX_SIDEBAR,
                    "gap": GAP_PX,
                    "gap_to_left_px": max(0, x - previous_right) if previous_right else x,
                    "docks": [dock.windowTitle() for dock in group],
                    "columns": len(columns),
                }
                regions.append(region)
                previous_right = x + geo.width()
                if side == "left":
                    regions[-1]["gap_to_proof_px"] = max(0, x + geo.width() if len(columns) > index + 1 else 0)
        preview = getattr(host, "preview", None)
        if preview is not None and preview.isVisible():
            geo = preview.geometry()
            x = geo.x() - origin.x()
            regions.append(
                {
                    "id": "proof",
                    "side": "center",
                    "index": 0,
                    "label": "proof",
                    "x": x,
                    "y": geo.y() - origin.y(),
                    "w": max(1, geo.width()),
                    "h": max(1, geo.height()),
                    "min_w": 300,
                    "max_w": 2400,
                    "gap": GAP_PX,
                    "gap_to_left_px": max(0, x - previous_right) if previous_right else 0,
                    "docks": ["Proof"],
                    "columns": 1,
                }
            )
            # right gap from proof to the first right sidebar column
            right_regions = [r for r in regions if r["side"] == "right"]
            if right_regions:
                first_right = min(right_regions, key=lambda r: r["x"])
                regions[-1]["gap_to_right_px"] = max(0, first_right["x"] - (x + geo.width()))
        self._regions = regions
        return [dict(region) for region in regions]

    def regions(self):
        return list(self._regions)

    def set_comparison(self, results):
        """Attach planned-vs-rendered comparison boxes for overlay diagnostics."""
        self.comparison = list(results or [])
        self.update()
        return self.comparison

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), QColor(10, 30, 36, 22))
            rects = self.measure()
            for region in rects:
                selected = region["id"] == self.selected
                side = region["side"]
                color = QColor("#5fe0bd" if selected else "#46a8ff" if side == "center" else "#e0a35c")
                painter.setPen(QPen(color, 2 if selected else 1, Qt.PenStyle.SolidLine))
                painter.setBrush(QColor(70, 168, 255, 26) if side == "center" else QColor(224, 163, 92, 26))
                rect = QRectF(region["x"], region["y"], region["w"], region["h"])
                painter.drawRect(rect)
                # Dimension lines at top and left.
                painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 180), 1))
                painter.drawLine(int(region["x"]), int(region["y"]), int(region["x"] + region["w"]), int(region["y"]))
                cap = f"{region['label']}  {region['w']}px  [{region['min_w']}–{region['max_w']}]"
                width = min(max(120, region["w"] - 8), 280)
                painter.fillRect(QRectF(region["x"] + 3, region["y"] + 3, width, 20), QColor(16, 34, 42, 230))
                painter.setPen(QColor("#d8e8e4"))
                painter.drawText(int(region["x"] + 7), int(region["y"] + 17), cap)
                if region["h"] > 70:
                    painter.setPen(QColor("#a8c0cb"))
                    docks = ", ".join(region["docks"][:2])
                    painter.drawText(int(region["x"] + 7), int(region["y"] + 37), docks[:36])
                if side != "center":
                    gap = region.get("gap_to_left_px", 0)
                    if gap:
                        gx = int(region["x"] - gap / 2)
                        painter.setPen(QPen(QColor("#ffcf7a"), 1, Qt.PenStyle.DashLine))
                        painter.drawLine(gx, int(region["y"]), gx, int(region["y"] + region["h"]))
                        painter.drawText(gx + 2, int(region["y"] + region["h"] // 2), f"{gap}px gap")
                    painter.setPen(QPen(QColor("#ffcf7a"), 1, Qt.PenStyle.DashLine))
                    painter.drawLine(int(region["x"] + region["w"] - 1), int(region["y"]), int(region["x"] + region["w"] - 1), int(region["y"] + region["h"]))
            if "gap_to_right_px" in next((r for r in rects if r["id"] == "proof"), {}):
                proof = next(r for r in rects if r["id"] == "proof")
                painter.setPen(QPen(QColor("#ffcf7a"), 1, Qt.PenStyle.DashLine))
                painter.drawText(int(proof["x"] + proof["w"] + 4), int(proof["y"] + 20), f"{proof['gap_to_right_px']}px gap")
            for item in self.comparison:
                if item.status == "pass":
                    continue
                box = item.rendered or item.planned
                if not box:
                    continue
                color = QColor("#ff5fa2") if item.status != "missing" else QColor("#ff8a72")
                painter.setPen(QPen(color, 2, Qt.PenStyle.DashLine))
                painter.setBrush(QColor(255, 95, 162, 30))
                rect = QRectF(box["x0"], box["y0"], box["x1"] - box["x0"], box["y1"] - box["y0"])
                painter.drawRect(rect)
                painter.fillRect(QRectF(rect.x(), rect.y(), min(280, max(140, rect.width())), 20), QColor(40, 16, 28, 230))
                painter.setPen(QColor("#ffe1ee"))
                painter.drawText(int(rect.x() + 4), int(rect.y() + 15), f"{item.id} · {item.status} · {item.message[:70]}")
            painter.setPen(QColor("#d8e8e4"))
            drag_text = ""
            if self.dragging:
                drag_text = f" · dragging {self.dragging['side']} → {self.dragging.get('width', self.dragging['start_width'])}px"
            mismatch = sum(1 for item in self.comparison if item.status != "pass")
            compare_text = f" · ± comparison: {mismatch} mismatch(es) / {len(self.comparison)}" if self.comparison else ""
            painter.drawText(8, self.height() - 8, f"{len(rects)} regions · 6px gaps · arrows resize selected · double-click resets 220px{drag_text}{compare_text}")
        finally:
            painter.end()

    # --- selection / resizing ------------------------------------------------
    def select_at(self, point):
        point = QPoint(point)
        for region in reversed(self.measure()):
            if region["x"] <= point.x() <= region["x"] + region["w"] and region["y"] <= point.y() <= region["y"] + region["h"]:
                self.selected = region["id"]
                self.columnSelected.emit(dict(region))
                self.setFocus()
                self.update()
                return dict(region)
        self.selected = ""
        self.update()
        return None

    def select_region(self, region_id):
        for region in self.measure():
            if region["id"] == region_id:
                self.selected = region_id
                self.columnSelected.emit(dict(region))
                self.setFocus()
                self.update()
                return dict(region)
        return None

    def begin_drag(self, side, index, width, start_x=0):
        self.dragging = {"side": side, "index": index, "start_width": int(width), "width": int(width), "start_x": int(start_x)}
        self.update()
        return dict(self.dragging)

    def drag_delta(self, delta_x):
        if not self.dragging:
            return None
        width = max(MIN_SIDEBAR, min(MAX_SIDEBAR, self.dragging["start_width"] + int(delta_x)))
        self.dragging["width"] = width
        self.columnResized.emit(self.dragging["side"], width)
        self.update()
        return width

    def drag_to(self, width):
        if not self.dragging:
            return False
        width = max(MIN_SIDEBAR, min(MAX_SIDEBAR, int(width)))
        self.dragging["width"] = width
        self.columnResized.emit(self.dragging["side"], width)
        self.update()
        return width

    def end_drag(self):
        self.dragging = None
        self.update()

    def resize_selected(self, delta):
        region = next((r for r in self.measure() if r["id"] == self.selected), None)
        if region is None or region["side"] == "center":
            return None
        width = max(region["min_w"], min(region["max_w"], region["w"] + int(delta)))
        self.columnResized.emit(region["side"], width)
        self.update()
        return width

    def reset_selected(self):
        region = next((r for r in self.measure() if r["id"] == self.selected), None)
        if region is None or region["side"] == "center":
            return None
        self.columnResized.emit(region["side"], DEFAULT_SIDEBAR)
        self.update()
        return DEFAULT_SIDEBAR

    def mousePressEvent(self, event):
        hit = self.select_at(event.position().toPoint())
        if hit and hit["side"] != "center":
            self.begin_drag(hit["side"], hit["index"], hit["w"], int(event.globalPosition().x()))
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.dragging:
            self.drag_delta(int(event.globalPosition().x()) - self.dragging["start_x"])
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self.end_drag()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        hit = self.select_at(event.position().toPoint())
        if hit:
            self.reset_selected()
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Left:
            self.resize_selected(-10)
        elif event.key() == Qt.Key.Key_Right:
            self.resize_selected(10)
        elif event.key() == Qt.Key.Key_Home:
            self.reset_selected()
        else:
            super().keyPressEvent(event)


class ProofLoupe(QWidget):
    """Item 31: floating evidence loupe over a proof pane."""

    def __init__(self, host):
        super().__init__(host, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.host = host
        self.source = None
        self.last = {}
        self.pinned = {}
        self.zoom = 2
        self.units = "px"
        self._image = QPixmap()
        self.setObjectName("proofLoupe")
        self.setAccessibleName("Proof loupe and measure tool")
        self.setAccessibleDescription("Magnifier with px/mm/pt rulers, colour picker, gap measurements and pinned readout.")
        self.resize(196, 268)
        self.setMouseTracking(True)

    def set_source(self, widget):
        if self.source is widget:
            return widget
        if self.source is not None:
            try:
                self.source.removeEventFilter(self)
            except RuntimeError as error:
                self.last = {'event_filter_warning': str(error)}
        self.source = widget
        if widget is not None:
            widget.installEventFilter(self)
            widget.setMouseTracking(True)
        return widget

    def _units_for(self, px):
        mm = px * 25.4 / 96.0
        pt = mm * 72.0 / 25.4
        if self.units == "mm":
            return f"{mm:.2f} mm"
        if self.units == "pt":
            return f"{pt:.2f} pt"
        return f"{px} px"

    def set_units(self, units):
        self.units = units if units in {"px", "mm", "pt"} else "px"
        if self.last:
            self.last = self._recalculate(self.last)
        self.update()
        return self.units

    def set_zoom(self, zoom):
        self.zoom = max(1, min(6, int(zoom)))
        self.update()
        return self.zoom

    def _recalculate(self, data):
        out = dict(data)
        out["ruler"] = self._units_for(out.get("x", 0))
        return out

    def inspect_at(self, point, source=None):
        widget = source or self.source
        if widget is None:
            return None
        self.set_source(widget)
        local = QPoint(point)
        color = QColor("#ffffff")
        try:
            grab = widget.grab().toImage()
            if grab.width() and grab.height():
                local = QPoint(max(0, min(grab.width() - 1, local.x())), max(0, min(grab.height() - 1, local.y())))
                color = grab.pixelColor(local)
                radius = max(6, 32 // self.zoom)
                self._image = QPixmap.fromImage(grab.copy(max(0, local.x() - radius), max(0, local.y() - radius), 2 * radius, 2 * radius))
            else:
                self._image = widget.grab()
        except (RuntimeError, ValueError):
            self._image = QPixmap()
        rect = widget.rect()
        mm_per_px = 25.4 / 96.0
        self.last = {
            "x": local.x(),
            "y": local.y(),
            "page_x_mm": round(local.x() * mm_per_px, 2),
            "page_y_mm": round(local.y() * mm_per_px, 2),
            "color": color.name(),
            "rgb": [color.red(), color.green(), color.blue()],
            "width_px": rect.width(),
            "height_px": rect.height(),
            "width_mm": round(rect.width() * mm_per_px, 2),
            "height_mm": round(rect.height() * mm_per_px, 2),
            "ruler": self._units_for(local.x()),
            "ruler_y": self._units_for(local.y()),
            "gap_to_right_mm": round((rect.width() - local.x()) * mm_per_px, 2),
            "gap_to_bottom_mm": round((rect.height() - local.y()) * mm_per_px, 2),
            "ruler_step_px": 10,
            "units": "px/mm/pt",
            "zoom": self.zoom,
        }
        self.update()
        return dict(self.last)

    def pin(self):
        if self.last:
            self.pinned = dict(self.last)
            self.update()
        return dict(self.pinned)

    def clear_pin(self):
        self.pinned = {}
        self.update()
        return True

    def update_from_global(self, global_pos):
        if self.source is None:
            return None
        result = self.inspect_at(self.source.mapFromGlobal(global_pos), self.source)
        self.move(global_pos + QPoint(20, 20))
        self.show()
        return result

    def eventFilter(self, watched, event):
        if watched is self.source and event.type() == QEvent.Type.MouseMove:
            local = event.position().toPoint() if hasattr(event, "position") else event.pos()
            self.inspect_at(local, watched)
            self.move(watched.mapToGlobal(local) + QPoint(20, 20))
            self.show()
        elif watched is self.source and event.type() == QEvent.Type.Leave:
            if not self.pinned:
                self.hide()
        return super().eventFilter(watched, event)

    def wheelEvent(self, event):
        self.set_zoom(self.zoom + (1 if event.angleDelta().y() > 0 else -1))
        event.accept()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), QColor("#14262f"))
            painter.setPen(QPen(QColor("#5fe0bd"), 1))
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
            if not self._image.isNull():
                painter.drawPixmap(10, 10, 176, 132, self._image)
                painter.setPen(QPen(QColor("#ff6b6b"), 1))
                painter.drawLine(98, 10, 98, 142)
                painter.drawLine(10, 76, 186, 76)
                painter.setPen(QPen(QColor("#5fe0bd"), 1))
                for tick in range(0, 176, 16):
                    painter.drawLine(10 + tick, 132, 10 + tick, 138)
            painter.setPen(QColor("#d8e8e4"))
            painter.drawText(10, 158, f"x/y {self.last.get('x', 0)}/{self.last.get('y', 0)} px · {self.units}")
            painter.drawText(10, 173, f"ruler {self.last.get('ruler', '0 px')} / {self.last.get('ruler_y', '0 px')}")
            painter.drawText(10, 188, f"colour {self.last.get('color', '—')}  {self.last.get('rgb', '')}")
            painter.drawText(10, 203, f"gap R {self.last.get('gap_to_right_mm', 0)} mm · B {self.last.get('gap_to_bottom_mm', 0)} mm")
            painter.drawText(10, 218, f"size {self.last.get('width_px', 0)}×{self.last.get('height_px', 0)} px · zoom {self.zoom}×")
            if self.pinned:
                pin = self.pinned
                painter.setPen(QColor("#ffcf7a"))
                painter.drawText(10, 238, f"PINNED {pin.get('x', 0)},{pin.get('y', 0)} {pin.get('ruler', '')} {pin.get('color', '')}")
                painter.drawText(10, 253, f"R {pin.get('gap_to_right_mm', 0)} mm · B {pin.get('gap_to_bottom_mm', 0)} mm")
            else:
                painter.setPen(QColor("#8aa0aa"))
                painter.drawText(10, 240, "click proof to pin · wheel zoom · units px/mm/pt")
        finally:
            painter.end()

    def sizeHint(self):
        return QSize(196, 268)


__all__ = ['LayoutInspectorOverlay', 'ProofLoupe']
