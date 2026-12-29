"""Context-aware right-tab overflow panel ("More")."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDockWidget, QLabel, QPushButton, QVBoxLayout, QWidget


class MorePanel(QWidget):
    """Overflow tab exposing contextual right-side panels."""

    modules_requested = Signal()
    vivliostyle_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('more_panel')
        self.setAccessibleName('More right-side panels')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(3)
        caption = QLabel('Contextual panels — open on demand or when used by the job.')
        caption.setWordWrap(True)
        layout.addWidget(caption)
        self.modules_button = QPushButton('Modules')
        self.modules_button.setAccessibleName('Open Modules panel')
        self.modules_button.setToolTip('Show the Modules tab when modules are in use or on demand')
        self.modules_button.clicked.connect(self.modules_requested.emit)
        self.vivliostyle_button = QPushButton('Vivliostyle')
        self.vivliostyle_button.setAccessibleName('Open Vivliostyle panel')
        self.vivliostyle_button.setToolTip('Show the Vivliostyle engine tab on demand')
        self.vivliostyle_button.clicked.connect(self.vivliostyle_requested.emit)
        layout.addWidget(self.modules_button)
        layout.addWidget(self.vivliostyle_button)
        layout.addStretch(1)


class ContextTabsMixin:
    """Hide contextual right tabs behind a More overflow unless the job uses them."""

    def _init_more_dock(self):
        self._context_revealed = {'modules': False, 'vivliostyle': False}
        self.more_panel = MorePanel(self)
        box = QDockWidget('More', self)
        box.setObjectName('more_dock')
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable | QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        box.setWidget(self.more_panel)
        self.more_dock = box
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
        group = getattr(self, 'settings_dock', None)
        if group is not None:
            self.tabifyDockWidget(group, box)
            group.raise_()
        if hasattr(self, 'workspace_docks'):
            self.workspace_docks['more'] = box
        self.more_panel.modules_requested.connect(lambda: self._reveal_contextual('modules'))
        self.more_panel.vivliostyle_requested.connect(lambda: self._reveal_contextual('vivliostyle'))
        from PySide6.QtGui import QAction
        action = QAction('More panels', self)
        action.setCheckable(True)
        action.setChecked(True)
        self.show_more = action
        action.toggled.connect(box.setVisible)
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace('&', '').lower() == 'view':
                menu.addAction(action)
                break
        self.settings.job_changed.connect(self._update_context_tabs)
        self._update_context_tabs()

    def _modules_in_use(self) -> bool:
        try:
            panel = getattr(self.style_dock, 'modules', None)
            if panel is not None and hasattr(panel, 'enabled_modules') and panel.enabled_modules():
                return True
        except (RuntimeError, AttributeError):
            pass
        try:
            from ..presets import style_module
            return bool(style_module(self.job))
        except (ImportError, AttributeError, TypeError):
            return False

    def _vivliostyle_in_use(self) -> bool:
        return str(getattr(self.job, 'renderer', '') or '').strip().lower() == 'vivliostyle'

    def _reveal_contextual(self, which: str):
        if which not in self._context_revealed:
            return
        self._context_revealed[which] = True
        self._update_context_tabs(reveal=which)

    def _update_context_tabs(self, reveal: str | None = None):
        if not hasattr(self, 'more_dock'):
            return
        if reveal in self._context_revealed:
            self._context_revealed[reveal] = True
        checks = (
            ('modules', getattr(self, 'modules_dock', None), self._modules_in_use(), getattr(self, 'show_modules', None)),
            ('vivliostyle', getattr(self, 'vivliostyle_dock', None), self._vivliostyle_in_use(), getattr(self, 'show_vivliostyle', None)),
        )
        any_visible = False
        hidden_any = False
        for key, dock, in_use, action in checks:
            if dock is None:
                continue
            visible = bool(in_use or self._context_revealed.get(key, False))
            was_hidden = dock.isHidden()
            if visible:
                any_visible = True
            else:
                hidden_any = True
            dock.setVisible(visible)
            if visible and was_hidden:
                anchor = getattr(self, 'style_dock', None) if key == 'modules' else getattr(self, 'settings_dock', None)
                if anchor is not None and dock not in self.tabifiedDockWidgets(anchor):
                    self.tabifyDockWidget(anchor, dock)
                    dock.show()
                if in_use:
                    dock.raise_()
            if action is not None:
                action.blockSignals(True)
                action.setChecked(visible)
                action.blockSignals(False)
        self.more_dock.setVisible(hidden_any or not any_visible)
        if hasattr(self, 'show_more'):
            self.show_more.blockSignals(True)
            self.show_more.setChecked(not self.more_dock.isHidden())
            self.show_more.blockSignals(False)


__all__ = ['ContextTabsMixin', 'MorePanel']
