"""Custom resizing-handle affordances for QMainWindow dock separators."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QToolTip

SIDEBAR_KEYS = ('documents', 'imposition', 'settings', 'style_settings', 'blocks', 'document')
MIN_EXTENT = 36
MAX_GAP = 10


class ResizeHandleMixin:
    """Grip dots, double-click reset, Shift-click collapse and width tooltips."""

    def _init_resize_handles(self):
        self._collapsed_extents = {}
        self._resize_sep = None
        self.installEventFilter(self)

    def eventFilter(self, obj, event):
        if obj is self and not getattr(self, 'layout_locked', False):
            kind = event.type()
            if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                pos = event.position().toPoint()
                sep = self.separator_at(pos)
                if sep is not None:
                    if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                        self._shift_separator(sep)
                        return True
                    self._resize_sep = sep
            elif kind == QEvent.Type.MouseButtonDblClick and event.button() == Qt.MouseButton.LeftButton:
                sep = self.separator_at(event.position().toPoint())
                if sep is not None:
                    self._reset_separator(sep)
                    return True
            elif kind == QEvent.Type.MouseMove and getattr(self, '_resize_sep', None) is not None and event.buttons() & Qt.MouseButton.LeftButton:
                a, b = self._resize_sep['a'], self._resize_sep['b']
                try:
                    if self._resize_sep['orientation'] == 'vertical':
                        text = f'{a.windowTitle()}: {a.geometry().width()} px  |  {b.windowTitle()}: {b.geometry().width()} px'
                    else:
                        text = f'{a.windowTitle()}: {a.geometry().height()} px  |  {b.windowTitle()}: {b.geometry().height()} px'
                except RuntimeError:
                    text = ''
                if text:
                    QToolTip.showText(event.globalPosition().toPoint(), text, self)
                self.update()
            elif kind == QEvent.Type.MouseButtonRelease and getattr(self, '_resize_sep', None) is not None:
                QToolTip.hideText()
                self._resize_sep = None
                self.update()
        return super().eventFilter(obj, event) if hasattr(super(), 'eventFilter') else False

    def _resize_docks(self):
        docks = []
        for dock in getattr(self, 'workspace_docks', {}).values():
            try:
                if dock.isVisible() and not dock.isHidden() and dock.isFloating() is False:
                    docks.append(dock)
            except RuntimeError:
                continue
        unique = []
        seen = set()
        for dock in docks:
            if id(dock) not in seen:
                seen.add(id(dock))
                unique.append(dock)
        return unique

    def separator_at(self, pos: QPoint):
        """Return {'rect', 'orientation', 'a', 'b', 'gap'} for a separator near pos."""
        if getattr(self, 'layout_locked', False):
            return None
        docks = self._resize_docks()
        best = None
        for first in docks:
            a = first.geometry()
            for second in docks:
                if first is second:
                    continue
                b = second.geometry()
                if a.right() < b.left() and b.left() - a.right() - 1 <= MAX_GAP:
                    top = max(a.top(), b.top())
                    bottom = min(a.bottom(), b.bottom())
                    if bottom - top >= 30:
                        gap = QRect(a.right() + 1, top, b.left() - a.right() - 1, bottom - top + 1)
                        if gap.left() - 1 <= pos.x() <= gap.right() + 1 and gap.top() <= pos.y() <= gap.bottom():
                            candidate = {'rect': gap, 'orientation': 'vertical', 'a': first, 'b': second, 'gap': gap.width()}
                            best = best or candidate
                if a.bottom() < b.top() and b.top() - a.bottom() - 1 <= MAX_GAP:
                    left = max(a.left(), b.left())
                    right = min(a.right(), b.right())
                    if right - left >= 30:
                        gap = QRect(left, a.bottom() + 1, right - left + 1, b.top() - a.bottom() - 1)
                        if gap.top() - 1 <= pos.y() <= gap.bottom() + 1 and gap.left() <= pos.x() <= gap.right():
                            candidate = {'rect': gap, 'orientation': 'horizontal', 'a': first, 'b': second, 'gap': gap.height()}
                            best = best or candidate
        return best

    def _reset_separator(self, sep) -> None:
        a, b = sep['a'], sep['b']
        if sep['orientation'] == 'vertical':
            ga, gb = a.geometry(), b.geometry()
            total = max(120, ga.width() + gb.width())
            first = total // 2
            second = total - first
            self.resizeDocks([a, b], [first, second], Qt.Orientation.Horizontal)
        else:
            ga, gb = a.geometry(), b.geometry()
            total = max(120, ga.height() + gb.height())
            first = total // 2
            second = total - first
            self.resizeDocks([a, b], [first, second], Qt.Orientation.Vertical)
        self._collapsed_extents.pop(id(a), None)
        self._collapsed_extents.pop(id(b), None)
        self.update()

    def _shift_separator(self, sep) -> None:
        if sep['orientation'] != 'vertical':
            return
        a, b = sep['a'], sep['b']
        keys = {id(getattr(self, f'{key}_dock', None)): key for key in SIDEBAR_KEYS}
        target = a if id(a) in keys else b if id(b) in keys else a
        width = target.geometry().width()
        saved = self._collapsed_extents.get(id(target))
        if saved is not None and width <= MIN_EXTENT + 28:
            self.resizeDocks([target], [int(saved)], Qt.Orientation.Horizontal)
            self._collapsed_extents.pop(id(target), None)
        else:
            self._collapsed_extents[id(target)] = max(width, MIN_EXTENT + 28)
            self.resizeDocks([target], [MIN_EXTENT], Qt.Orientation.Horizontal)
        self.update()

    def mousePressEvent(self, event):
        self._resize_sep = None
        if event.button() == Qt.MouseButton.LeftButton and not getattr(self, 'layout_locked', False):
            pos = event.position().toPoint()
            sep = self.separator_at(pos)
            if sep is not None:
                modifiers = event.modifiers()
                if modifiers & Qt.KeyboardModifier.ShiftModifier:
                    self._shift_separator(sep)
                    event.accept()
                    return
                self._resize_sep = sep
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not getattr(self, 'layout_locked', False):
            sep = self.separator_at(event.position().toPoint())
            if sep is not None:
                self._reset_separator(sep)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):
        sep = self.separator_at(event.position().toPoint())
        if getattr(self, '_resize_sep', None) is not None and event.buttons() & Qt.MouseButton.LeftButton:
            super().mouseMoveEvent(event)
            a, b = self._resize_sep['a'], self._resize_sep['b']
            try:
                if self._resize_sep['orientation'] == 'vertical':
                    text = f'{a.windowTitle()}: {a.geometry().width()} px  |  {b.windowTitle()}: {b.geometry().width()} px'
                else:
                    text = f'{a.windowTitle()}: {a.geometry().height()} px  |  {b.windowTitle()}: {b.geometry().height()} px'
            except RuntimeError:
                text = ''
            if text:
                QToolTip.showText(event.globalPosition().toPoint(), text, self)
            self.update()
            event.accept()
            return
        if sep is not None:
            cursor = Qt.CursorShape.SplitHCursor if sep['orientation'] == 'vertical' else Qt.CursorShape.SplitVCursor
            self.setCursor(cursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if getattr(self, '_resize_sep', None) is not None:
            QToolTip.hideText()
            self._resize_sep = None
            self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if getattr(self, 'layout_locked', False):
            return
        docks = self._resize_docks()
        if not docks:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        colour = QColor(self.palette().mid().color())
        colour.setAlpha(170)
        painter.setBrush(colour)
        painter.setPen(Qt.PenStyle.NoPen)
        seen = set()
        for first in docks:
            a = first.geometry()
            for second in docks:
                if first is second:
                    continue
                b = second.geometry()
                gap = None
                vertical = False
                if a.right() < b.left() and b.left() - a.right() - 1 <= MAX_GAP:
                    top = max(a.top(), b.top())
                    bottom = min(a.bottom(), b.bottom())
                    if bottom - top >= 30:
                        gap = QRect(a.right() + 1, top, b.left() - a.right() - 1, bottom - top + 1)
                        vertical = True
                elif a.bottom() < b.top() and b.top() - a.bottom() - 1 <= MAX_GAP:
                    left = max(a.left(), b.left())
                    right = min(a.right(), b.right())
                    if right - left >= 30:
                        gap = QRect(left, a.bottom() + 1, right - left + 1, b.top() - a.bottom() - 1)
                if gap is None or gap.width() < 2 or gap.height() < 2:
                    continue
                key = (gap.x(), gap.y(), gap.width(), gap.height())
                if key in seen:
                    continue
                seen.add(key)
                center = gap.center()
                for offset in (-6, 0, 6):
                    if vertical:
                        painter.drawEllipse(QPoint(center.x(), center.y() + offset), 1, 1)
                    else:
                        painter.drawEllipse(QPoint(center.x() + offset, center.y()), 1, 1)
        painter.end()


__all__ = ['ResizeHandleMixin', 'SIDEBAR_KEYS']
