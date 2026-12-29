"""Bottom Vivliostyle panel: engine/flow fields and Block Layout tools.

The panel is a sibling of the Styling workbench in the bottom dock area.  It
reuses ``SettingsPanel``'s shared rows/validation/undo plumbing through the
``vivliostyle`` sidebar view, so search and focus routing keep working without
duplicating state.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDockWidget,
    QGridLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class VivliostylePanel(QDockWidget):
    """Dock hosting engine-only settings plus flow/Block Layout entry points."""

    def __init__(self, sidebar, host, parent=None):
        super().__init__("Vivliostyle", parent)
        self.setObjectName("vivliostyle_dock")
        self.sidebar = sidebar
        self.host = host
        self.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable
                         | QDockWidget.DockWidgetFeature.DockWidgetMovable
                         | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(sidebar, 1)

        self.action_widget = QWidget()
        self.action_grid = QGridLayout(self.action_widget)
        self.action_grid.setContentsMargins(4, 2, 4, 4)
        self.action_grid.setHorizontalSpacing(4)
        self.action_grid.setVerticalSpacing(2)
        self.block_layout_button = self._button(
            "Block layout…", "Edit per-block spans, columns and table panels",
            "Block layout and table panels", "edit_block_layout", 0, 0)
        self.table_flow_button = self._button(
            "Compare table flow…", "Compare wide-table flow candidates",
            "Compare wide-table flow", "compare_table_flow", 0, 1)
        self.text_flow_button = self._button(
            "Inspect text flow…", "Inspect the current text flow",
            "Inspect text flow", "show_text_flow", 1, 0)
        self.capabilities_button = self._button(
            "Renderer support…", "Renderer support and PDF fonts",
            "Renderer support and PDF fonts", "show_capabilities", 1, 1)
        layout.addWidget(self.action_widget)
        self.setWidget(body)
        self.setMinimumHeight(120)

    def _button(self, label, tooltip, accessible_name, method_name, row, col):
        button = QPushButton(label)
        button.setToolTip(tooltip)
        button.setAccessibleName(accessible_name)
        callback = getattr(self.host, method_name, None)
        if callable(callback):
            button.clicked.connect(lambda _checked=False, call=callback: call())
        else:
            button.setEnabled(False)
        self.action_grid.addWidget(button, row, col)
        return button

    def buttons(self):
        return [self.block_layout_button, self.table_flow_button,
                self.text_flow_button, self.capabilities_button]

    def apply_density(self, metrics=None) -> None:
        if metrics is not None:
            self.action_grid.setContentsMargins(
                metrics.frame_margin_h, metrics.frame_margin_top,
                metrics.frame_margin_h, metrics.frame_margin_bottom)
            self.action_grid.setHorizontalSpacing(metrics.frame_spacing)
            self.action_grid.setVerticalSpacing(max(1, metrics.frame_spacing // 2))
        if hasattr(self.sidebar, "apply_density"):
            self.sidebar.apply_density(metrics)


class VivliostyleDockMixin:
    """Wire the bottom Vivliostyle panel into MainWindow without growing window.py."""

    def _init_vivliostyle_dock(self):
        sidebar = getattr(self.settings, "vivliostyle_sidebar", None)
        if sidebar is None:
            return
        self.vivliostyle_sidebar = sidebar
        self.vivliostyle_settings = sidebar
        sidebar.setMinimumWidth(0)
        sidebar.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.vivliostyle_dock = VivliostylePanel(sidebar, self, self)
        self.vivliostyle_panel = self.vivliostyle_dock
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.vivliostyle_dock)
        if hasattr(self, "style_dock"):
            # Sibling of the Styling workbench in the bottom area, side by side by default.
            self.splitDockWidget(self.style_dock, self.vivliostyle_dock,
                                 Qt.Orientation.Horizontal)
        if hasattr(self, "workspace_docks"):
            self.workspace_docks["vivliostyle"] = self.vivliostyle_dock
        action = self.vivliostyle_dock.toggleViewAction()
        action.setText("Vivliostyle")
        self.show_vivliostyle = action
        action.toggled.connect(self.vivliostyle_dock.setVisible)
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if (menu is not None
                    and menu_action.text().replace("&", "").lower() == "view"):
                menu.addAction(action)
                break
        action.setChecked(not self.vivliostyle_dock.isHidden())

        def sync(visible, target=action):
            try:
                target.blockSignals(True)
                target.setChecked(bool(visible))
                target.blockSignals(False)
            except RuntimeError:
                pass

        self.vivliostyle_dock.visibilityChanged.connect(sync)


__all__ = ["VivliostylePanel", "VivliostyleDockMixin"]
