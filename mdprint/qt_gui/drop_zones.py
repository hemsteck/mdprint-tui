"""Dock drag overlay: show possible drop areas and multi-column sidebars."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QDockWidget, QMainWindow, QTabBar, QWidget


class DropOverlay(QWidget):
    """Mouse-transparent highlight overlay drawn over the window while dragging."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("dropZonesOverlay")
        self.setAccessibleName("Dock drop areas overlay")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.active = False
        self.hover_label = None
        self._cursor = QPoint(0, 0)
        self.hide()

    def begin_drag(self, global_pos: QPoint):
        parent = self.parentWidget()
        if parent is None:
            return
        self.setGeometry(parent.rect())
        self.active = True
        self.move_drag(global_pos)
        self.show()
        self.raise_()

    def move_drag(self, global_pos: QPoint):
        if not self.active:
            return
        parent = self.parentWidget()
        if parent is None:
            return
        if self.geometry() != parent.rect():
            self.setGeometry(parent.rect())
        self._cursor = self.mapFromGlobal(global_pos)
        self.hover_label = None
        for label, rect in self.zones():
            if rect.contains(self._cursor):
                self.hover_label = label
        self.update()

    def end_drag(self):
        self.active = False
        self.hover_label = None
        self.hide()

    def zones(self):
        w, h = max(1, self.width()), max(1, self.height())
        return [
            ("Left column 1", QRect(0, 0, int(w * 0.14), h)),
            ("Left column 2", QRect(int(w * 0.14), 0, int(w * 0.12), h)),
            ("Right column 1", QRect(int(w * 0.74), 0, int(w * 0.12), h)),
            ("Right column 2", QRect(int(w * 0.86), 0, int(w * 0.14), h)),
            ("Top dock area", QRect(int(w * 0.26), 0, int(w * 0.48), int(h * 0.16))),
            ("Bottom dock area", QRect(int(w * 0.26), int(h * 0.84), int(w * 0.48), int(h * 0.16))),
            (
                "Center / tab group",
                QRect(int(w * 0.26), int(h * 0.16), int(w * 0.48), int(h * 0.68)),
            ),
            (
                "Tab into current group",
                QRect(int(w * 0.30), 0, int(w * 0.40), min(110, int(h * 0.12))),
            ),
        ]

    def paintEvent(self, event):
        if not self.active:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        overlay = QColor(10, 17, 22, 90)
        painter.fillRect(self.rect(), overlay)
        for label, rect in self.zones():
            chosen = label == self.hover_label
            if chosen:
                painter.setBrush(QColor(47, 157, 130, 170))
                pen = QPen(QColor("#5fe0bd"), 4)
                pen.setStyle(Qt.PenStyle.SolidLine)
            else:
                painter.setBrush(QColor(24, 35, 44, 110))
                pen = QPen(QColor("#5a6d7a"), 2)
                pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawRoundedRect(rect.adjusted(3, 3, -3, -3), 8, 8)
            painter.setPen(QColor("#ffffff" if chosen else "#b7c9d4"))
            font = painter.font()
            font.setPixelSize(16 if chosen else 14)
            font.setBold(chosen)
            painter.setFont(font)
            painter.drawText(
                rect.adjusted(10, 8, -10, -8),
                Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
                label,
            )
        painter.setPen(QColor("#e6edf2"))
        font = painter.font()
        font.setPixelSize(18)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(
            self.rect().adjusted(16, 8, -16, -8),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
            "Drop panel into highlighted area · side areas accept multiple columns",
        )
        painter.end()


class DropZonesMixin:
    """Show possible dock areas while a panel/tab is dragged; keep multi-column nesting."""

    def _init_drop_zones(self):
        self.drop_overlay = DropOverlay(self)
        self._drop_press_global = None
        self._drop_press_obj = None
        self._drop_dragging = False
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def _is_dock_drag_source(self, obj):
        if not isinstance(obj, QWidget):
            return False
        if isinstance(obj, QTabBar):
            parent = obj.parentWidget()
            if parent is self or isinstance(parent, QMainWindow):
                return True
        widget = obj
        dock = None
        while widget is not None:
            if isinstance(widget, QDockWidget):
                dock = widget
                break
            widget = widget.parentWidget()
        if dock is None:
            return False
        content = dock.widget()
        if content is not None and (obj is content or content.isAncestorOf(obj)):
            return False
        return True

    def show_drop_areas(self, global_pos=None):
        parent = self.drop_overlay.parentWidget()
        if parent is not None:
            self.drop_overlay.setGeometry(parent.rect())
        self.drop_overlay.begin_drag(global_pos or self.mapToGlobal(self.rect().center()))
        self._drop_dragging = True

    def hide_drop_areas(self):
        self.drop_overlay.end_drag()
        self._drop_dragging = False
        self._drop_press_obj = None

    def eventFilter(self, obj, event):
        kind = event.type()
        if not getattr(self, "layout_locked", False):
            if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                if self._is_dock_drag_source(obj):
                    self._drop_press_global = event.globalPosition().toPoint()
                    self._drop_press_obj = obj
                    self._drop_dragging = False
            elif kind == QEvent.Type.MouseMove and self._drop_press_obj is not None:
                if event.buttons() & Qt.MouseButton.LeftButton:
                    pos = event.globalPosition().toPoint()
                    if not self._drop_dragging and self._drop_press_global is not None:
                        if (pos - self._drop_press_global).manhattanLength() >= 6:
                            self.show_drop_areas(pos)
                    elif self._drop_dragging:
                        self.drop_overlay.move_drag(pos)
            elif kind == QEvent.Type.MouseButtonRelease and self._drop_dragging:
                self.hide_drop_areas()
            elif kind == QEvent.Type.MouseButtonRelease:
                self._drop_press_obj = None
        if hasattr(super(), "eventFilter"):
            return super().eventFilter(obj, event)
        return False


__all__ = ["DropOverlay", "DropZonesMixin"]
