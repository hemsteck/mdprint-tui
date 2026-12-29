"""Slice 5: independent Tab size setting (Compact / Comfortable / Large)."""

from __future__ import annotations

from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QApplication

from .theme import DEFAULT_TAB_SIZE, TAB_SIZES, normalise_tab_size
from .theme import set_tab_size as apply_tab_size

TAB_LABELS = (("compact", "Compact"), ("comfortable", "Comfortable"), ("large", "Large"))


class TabDensityMixin:
    """Tab size is independent from row density and applies to all QTabBars immediately."""

    def _init_tab_density(self):
        self.tab_size_name = normalise_tab_size(
            self.preferences.value("tab_size", DEFAULT_TAB_SIZE)
        )
        self.tab_size_actions = {}
        self.tab_size_group = QActionGroup(self)
        self.tab_size_group.setExclusive(True)
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        self.tab_size_menu = view_menu.addMenu("Tab size") if view_menu is not None else None
        for name, label in TAB_LABELS:
            action = QAction(label, self)
            action.setObjectName(f"tabSize_{name}")
            action.setCheckable(True)
            action.setToolTip(f"Tabs: {label} (independent from row density)")
            action.triggered.connect(lambda _checked=False, n=name: self.set_tab_size(n))
            self.tab_size_group.addAction(action)
            self.tab_size_actions[name] = action
            if self.tab_size_menu is not None:
                self.tab_size_menu.addAction(action)
        self.tab_size_actions[self.tab_size_name].setChecked(True)
        app = QApplication.instance()
        if app is not None:
            apply_tab_size(self.tab_size_name, app)
        self._sync_tab_size_actions()

    def _sync_tab_size_actions(self):
        for name, action in getattr(self, "tab_size_actions", {}).items():
            action.blockSignals(True)
            action.setChecked(name == self.tab_size_name)
            action.blockSignals(False)

    def set_tab_size(self, name, save=True):
        name = normalise_tab_size(name)
        self.tab_size_name = name
        app = QApplication.instance()
        if app is not None:
            apply_tab_size(name, app)
        self._sync_tab_size_actions()
        if save:
            self.preferences.setValue("tab_size", name)
            self.preferences.sync()
        if hasattr(self, "_report"):
            self._report(f"Tab size: {name.title()} ({TAB_SIZES[name]['px']} px tabs).")
        return name

    def tab_size(self):
        return getattr(self, "tab_size_name", DEFAULT_TAB_SIZE)


__all__ = ["TAB_LABELS", "TabDensityMixin"]
