"""Dock drag overlay: drop areas, panel previews, modifiers, snap ratios and multi-column hints."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QDockWidget, QMainWindow, QTabBar, QWidget

SNAP_RATIOS = (0.25, 0.5, 0.75)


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
        self.mode = "dock"
        self.snap_ratio = 0.5
        self.source_title = ""
        self.modifier_hint = "Shift: new column · Ctrl: add as tab · Esc: cancel"
        self.hide()

    def begin_drag(self, global_pos: QPoint, source: str = ""):
        parent = self.parentWidget()
        if parent is None:
            return
        self.source_title = str(source or "")
        self.mode = "dock"
        self.snap_ratio = 0.5
        self.setGeometry(parent.rect())
        self.active = True
        self.move_drag(global_pos, Qt.KeyboardModifier.NoModifier)
        self.show()
        self.raise_()

    def move_drag(self, global_pos: QPoint, modifiers=Qt.KeyboardModifier.NoModifier):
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
        if modifiers & Qt.KeyboardModifier.ShiftModifier:
            self.mode = "new_column"
        elif modifiers & Qt.KeyboardModifier.ControlModifier:
            self.mode = "tab"
        else:
            self.mode = "dock"
        self.snap_ratio = self._snap_ratio_for(self.hover_label)
        self.update()

    def _snap_ratio_for(self, label):
        if not label:
            return 0.5
        rect = next((r for name, r in self.zones() if name == label), self.rect())
        if label in ("Top dock area", "Bottom dock area"):
            frac = (self._cursor.y() - rect.top()) / max(1, rect.height())
        else:
            frac = (self._cursor.x() - rect.left()) / max(1, rect.width())
        frac = max(0.0, min(1.0, frac))
        return min(SNAP_RATIOS, key=lambda ratio: abs(frac - ratio))

    def end_drag(self):
        self.active = False
        self.hover_label = None
        self.hide()

    def action_label(self):
        if self.mode == "new_column":
            return "New column (Shift)"
        if self.mode == "tab":
            return "Add as tab (Ctrl)"
        return "Dock into column"

    def active_modifier_hint(self):
        return f"{self.action_label()} · {int(round(self.snap_ratio * 100))}% snap · {self.modifier_hint}"

    def preview_rect(self):
        if not self.active:
            return QRect()
        label = self.hover_label or "Center / tab group"
        rect = next((r for name, r in self.zones() if name == label), self.rect())
        ratio = self.snap_ratio
        if self.mode == "tab":
            w = max(80, int(rect.width() * 0.42 * max(0.5, ratio)))
            h = max(60, int(rect.height() * 0.28))
            return QRect(rect.center().x() - w // 2, rect.top() + 10, w, h)
        if label == "Top dock area":
            return QRect(rect.left(), rect.top(), rect.width(), max(50, int(rect.height() * ratio)))
        if label == "Bottom dock area":
            h = max(50, int(rect.height() * ratio))
            return QRect(rect.left(), rect.bottom() - h, rect.width(), h)
        if label in ("Left column 1", "Left column 2"):
            return QRect(rect.left(), rect.top(), max(40, int(rect.width() * ratio)), rect.height())
        if label in ("Right column 1", "Right column 2"):
            w = max(40, int(rect.width() * ratio))
            return QRect(rect.right() - w, rect.top(), w, rect.height())
        w = max(80, int(rect.width() * ratio))
        h = max(60, int(rect.height() * ratio))
        return QRect(rect.center().x() - w // 2, rect.center().y() - h // 2, w, h)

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
        painter.fillRect(self.rect(), QColor(10, 17, 22, 90))
        for label, rect in self.zones():
            chosen = label == self.hover_label
            if chosen:
                painter.setBrush(QColor(47, 157, 130, 155))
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
        preview = self.preview_rect()
        if not preview.isEmpty():
            colour = {
                "dock": QColor(47, 157, 130),
                "new_column": QColor(197, 138, 60),
                "tab": QColor(144, 112, 216),
            }[self.mode]
            fill = QColor(colour)
            fill.setAlpha(115)
            painter.setBrush(fill)
            painter.setPen(QPen(colour.lighter(150), 3))
            painter.drawRoundedRect(preview, 6, 6)
            painter.setPen(QColor("#ffffff"))
            font = painter.font()
            font.setPixelSize(15)
            font.setBold(True)
            painter.setFont(font)
            title = self.source_title or "panel"
            caption = f"{title} · {self.action_label()} · {int(round(self.snap_ratio * 100))}%"
            painter.drawText(
                preview.adjusted(8, 6, -8, -6),
                Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
                caption,
            )
            for step in SNAP_RATIOS:
                painter.setPen(QColor("#ffffff"))
                font.setPixelSize(13)
                font.setBold(False)
                painter.setFont(font)
                painter.drawText(
                    preview.adjusted(8, 6, -8, -6),
                    Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight,
                    f"snap {int(step * 100)}%",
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
        font.setPixelSize(15)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QColor("#5fe0bd"))
        painter.drawText(
            self.rect().adjusted(16, 12, -16, -24),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
            self.active_modifier_hint(),
        )
        painter.end()


class DropZonesMixin:
    """Show possible dock areas while a panel/tab is dragged; keep multi-column nesting."""

    def _init_drop_zones(self):
        self.drop_overlay = DropOverlay(self)
        self._drop_press_global = None
        self._drop_press_obj = None
        self._drop_dragging = False
        self._drop_source_title = ""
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

    def _drag_source_title(self, obj):
        if isinstance(obj, QTabBar):
            index = obj.currentIndex()
            if index >= 0:
                text = obj.tabText(index)
                if text:
                    return text.replace("⚑ ", "")
        widget = obj
        while widget is not None:
            if isinstance(widget, QDockWidget):
                return widget.windowTitle().replace("⚑ ", "")
            widget = widget.parentWidget()
        return ""

    def show_drop_areas(self, global_pos=None, source=None, modifiers=None):
        parent = self.drop_overlay.parentWidget()
        if parent is not None:
            self.drop_overlay.setGeometry(parent.rect())
        self.drop_overlay.begin_drag(
            global_pos or self.mapToGlobal(self.rect().center()),
            source or self._drop_source_title or "",
        )
        if modifiers is not None:
            self.drop_overlay.move_drag(
                global_pos or self.mapToGlobal(self.rect().center()), modifiers
            )
        self._drop_dragging = True

    def hide_drop_areas(self):
        self.drop_overlay.end_drag()
        self._drop_dragging = False
        self._drop_press_obj = None

    def eventFilter(self, obj, event):
        kind = event.type()
        if (
            kind == QEvent.Type.KeyPress
            and event.key() == Qt.Key.Key_Escape
            and self._drop_dragging
        ):
            self.hide_drop_areas()
            return True
        if not getattr(self, "layout_locked", False):
            if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                if self._is_dock_drag_source(obj):
                    self._drop_press_global = event.globalPosition().toPoint()
                    self._drop_press_obj = obj
                    self._drop_source_title = self._drag_source_title(obj)
                    self._drop_dragging = False
            elif kind == QEvent.Type.MouseMove and self._drop_press_obj is not None:
                if event.buttons() & Qt.MouseButton.LeftButton:
                    pos = event.globalPosition().toPoint()
                    if not self._drop_dragging and self._drop_press_global is not None:
                        if (pos - self._drop_press_global).manhattanLength() >= 6:
                            self.show_drop_areas(pos, self._drop_source_title, event.modifiers())
                    elif self._drop_dragging:
                        self.drop_overlay.move_drag(pos, event.modifiers())
            elif kind == QEvent.Type.MouseButtonRelease and self._drop_dragging:
                self.hide_drop_areas()
            elif kind == QEvent.Type.MouseButtonRelease:
                self._drop_press_obj = None
        if hasattr(super(), "eventFilter"):
            return super().eventFilter(obj, event)
        return False


__all__ = ["DropOverlay", "DropZonesMixin", "SNAP_RATIOS"]
