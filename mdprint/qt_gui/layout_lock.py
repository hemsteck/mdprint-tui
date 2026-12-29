"""View controls: lock the layout and show every panel once without duplicates."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QDockWidget


class LayoutLockMixin:
    """Persistent layout lock plus a max-info, no-duplicate show-all action."""

    def _init_layout_controls(self):
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace('&', '').lower() == 'view':
                view_menu = menu
                break
        self.lock_layout_action = QAction('Lock layout', self)
        self.lock_layout_action.setCheckable(True)
        self.lock_layout_action.setToolTip('Prevent moving, floating, closing or resizing docks')
        self.lock_layout_action.setShortcut('Ctrl+Shift+L')
        self.lock_layout_action.toggled.connect(self._apply_layout_lock)
        self.show_all_action = QAction('Show all panels (max info)', self)
        self.show_all_action.setToolTip('Show every panel once, without duplicate docks')
        self.show_all_action.triggered.connect(self._show_all_panels)
        if view_menu is not None:
            view_menu.addSeparator()
            view_menu.addAction(self.lock_layout_action)
            view_menu.addAction(self.show_all_action)
        self.layout_locked = False
        raw = self.preferences.value('layout_locked', False)
        locked = raw if isinstance(raw, bool) else str(raw).lower() in ('1', 'true', 'yes')
        if locked:
            self.lock_layout_action.setChecked(True)
        else:
            self._apply_layout_lock(False)

    def _apply_layout_lock(self, locked: bool):
        locked = bool(locked)
        self.layout_locked = locked
        self.preferences.setValue('layout_locked', locked)
        self.preferences.sync()
        for dock in getattr(self, 'workspace_docks', {}).values():
            try:
                if locked:
                    dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
                else:
                    dock.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
                    dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable | QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
            except RuntimeError:
                continue
        style_dock = getattr(self, 'style_dock', None)
        if style_dock is not None:
            style_dock.tabs.setMovable(not locked)
        if getattr(self, 'lock_layout_action', None) is not None and self.lock_layout_action.isChecked() != locked:
            self.lock_layout_action.blockSignals(True)
            self.lock_layout_action.setChecked(locked)
            self.lock_layout_action.blockSignals(False)

    def _show_all_panels(self):
        keys = ('documents', 'imposition', 'proof', 'settings', 'style_settings', 'blocks', 'document', 'style', 'gallery', 'inspect')
        for key in keys:
            dock = getattr(self, f'{key}_dock', None)
            if dock is not None:
                dock.show()
        if hasattr(self, '_reveal_contextual'):
            self._reveal_contextual('modules')
            self._reveal_contextual('vivliostyle')
        for name in ('show_documents', 'show_imposition', 'show_proof', 'show_settings', 'show_style', 'show_blocks', 'show_document', 'show_gallery', 'show_inspect'):
            action = getattr(self, name, None)
            if action is not None:
                action.blockSignals(True)
                action.setChecked(True)
                action.blockSignals(False)
        for key in getattr(self, 'extra_docks', {}):
            if hasattr(self, 'show_extra_panel'):
                self.show_extra_panel(key, True)
        if hasattr(self, 'more_dock'):
            self.more_dock.hide()
            if hasattr(self, 'show_more'):
                self.show_more.blockSignals(True)
                self.show_more.setChecked(False)
                self.show_more.blockSignals(False)
        if hasattr(self, 'style_dock'):
            self.style_dock.raise_()
        if hasattr(self, 'proof_dock'):
            self.proof_dock.raise_()


__all__ = ['LayoutLockMixin']
