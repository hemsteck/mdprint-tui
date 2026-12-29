"""Full-height right-hand Inspect sidebar with direct-CSS live samples."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDockWidget, QLabel, QSizePolicy, QVBoxLayout, QWidget


class InspectSidebar(QWidget):
    """Live square and live type stacked in one always-visible sidebar."""

    def __init__(self, live, live_square, parent=None):
        super().__init__(parent)
        self.setObjectName('inspect_sidebar')
        self.setAccessibleName('Inspect direct CSS sidebar')
        self.live = live
        self.live_square = live_square
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)
        head = QLabel('Inspect · direct CSS')
        head.setObjectName('inspectHeading')
        head.setStyleSheet('QLabel#inspectHeading { font-weight: 700; }')
        root.addWidget(head)
        root.addWidget(live_square)
        caption = QLabel('Live type')
        caption.setObjectName('inspectLiveType')
        caption.setStyleSheet('QLabel#inspectLiveType { font-weight: 600; }')
        root.addWidget(caption)
        live.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        root.addWidget(live, 1)


class InspectDockMixin:
    """Add the third full-height right-hand sidebar."""

    def _init_inspect_dock(self):
        live = getattr(self, 'live', None)
        square = getattr(self, 'live_square', None)
        if live is None or square is None:
            return
        panel = InspectSidebar(live, square, self)
        box = QDockWidget('Inspect', self)
        box.setObjectName('inspect_dock')
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable | QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        box.setWidget(panel)
        box.setMinimumWidth(0)
        panel.setMinimumWidth(0)
        panel.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.inspect_dock = box
        self.inspect_sidebar = panel
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
        anchor = getattr(self, 'style_settings_dock', None) or getattr(self, 'settings_dock', None)
        if anchor is not None:
            self.splitDockWidget(anchor, box, Qt.Orientation.Horizontal)
        if hasattr(self, 'workspace_docks'):
            self.workspace_docks['inspect'] = box
        self.show_inspect = box.toggleViewAction()
        self.show_inspect.setText('Inspect')
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace('&', '').lower() == 'view':
                menu.addAction(self.show_inspect)
                break
        try:
            self.resizeDocks([self.settings_dock, self.style_settings_dock, box], [220, 180, 170], Qt.Orientation.Horizontal)
        except (AttributeError, RuntimeError):
            pass
        return box


__all__ = ['InspectDockMixin', 'InspectSidebar']
