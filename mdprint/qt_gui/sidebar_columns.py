"""Slice 3: per-sidebar column controls, width presets, fit and remembered widths."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QDockWidget, QMenu

WIDTH_PRESETS = {"narrow": 160, "balanced": 220, "wide": 300}
SIDEBAR_NAMES = {"left": "Left sidebar", "right": "Right sidebar"}


class SidebarColumnsMixin:
    """Left/right sidebar column menus: 1/2/3 columns, width presets, fit, remembered widths."""

    def _init_sidebar_columns(self):
        if hasattr(self, '_init_workbench_v10'):
            self._init_workbench_v10()
        from .platform_tools import init_platform_tools
        init_platform_tools(self)
        from .planner_web_panel import init_planner_web_tools
        init_planner_web_tools(self)
        self._sidebar_widths = self._read_sidebar_widths()
        self._sidebar_columns_pref = {}
        self._sidebar_presets = {}
        for side in ("left", "right"):
            raw = self.preferences.value(f"sidebars/{side}/columns", 0)
            self._sidebar_columns_pref[side] = int(raw or 0)
            self._sidebar_presets[side] = str(
                self.preferences.value(f"sidebars/{side}/preset", "balanced") or "balanced"
            )
        self._sidebar_apply = False
        self._sidebar_save_timer = QTimer(self, singleShot=True, interval=300)
        self._sidebar_save_timer.timeout.connect(self._save_sidebar_widths)
        self._sidebar_restore_timer = QTimer(self)
        self._sidebar_restore_timer.setSingleShot(True)
        self._sidebar_restore_timer.setInterval(50)
        self._sidebar_restore_timer.timeout.connect(self._restore_sidebar_state)
        self.sidebar_menus = {}
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        if view_menu is not None:
            self.sidebar_menu_root = view_menu.addMenu("Sidebars")
            for side, title in SIDEBAR_NAMES.items():
                submenu = self.sidebar_menu_root.addMenu(title)
                self.sidebar_menus[side] = self._populate_sidebar_menu(submenu, side)
        for dock in self._sidebar_docks("left") + self._sidebar_docks("right"):
            self._bind_sidebar_dock_menu(dock)
        self._sidebar_restore_timer.start()

    def _read_sidebar_widths(self):
        raw = str(self.preferences.value("sidebars/widths", "") or "")
        widths = {}
        for token in raw.split("\u001f"):
            if "=" not in token:
                continue
            key, value = token.split("=", 1)
            if key and value.isdigit():
                widths[key] = int(value)
        return widths

    def _write_sidebar_widths(self):
        raw = "\u001f".join(f"{key}={value}" for key, value in sorted(self._sidebar_widths.items()))
        self.preferences.setValue("sidebars/widths", raw)
        self.preferences.sync()

    def _sidebar_area(self, side):
        return (
            Qt.DockWidgetArea.LeftDockWidgetArea
            if side == "left"
            else Qt.DockWidgetArea.RightDockWidgetArea
        )

    def _sidebar_docks(self, side):
        area = self._sidebar_area(side)
        seen = []
        for dock in list(getattr(self, "workspace_docks", {}).values()) + list(
            getattr(self, "extra_docks", {}).values()
        ):
            if dock is None or dock in seen:
                continue
            if dock.isHidden() or self.dockWidgetArea(dock) != area:
                continue
            seen.append(dock)
        return seen

    def sidebar_docks(self, side):
        return list(self._sidebar_docks(side))

    def sidebar_columns(self, side):
        docks = self._sidebar_docks(side)
        columns = []
        seen = set()
        for dock in sorted(
            docks, key=lambda d: (max(0, d.geometry().x()), max(0, d.geometry().y()))
        ):
            if dock in seen:
                continue
            group = [dock]
            seen.add(dock)
            for other in self.tabifiedDockWidgets(dock):
                if other in docks and other not in seen:
                    group.append(other)
                    seen.add(other)
            columns.append(group)
        return columns

    def sidebar_column_count(self, side):
        return len(self.sidebar_columns(side))

    def _sidebar_anchors(self, side):
        columns = self.sidebar_columns(side)
        anchors = []
        for group in columns:
            if not group:
                continue
            visible = [dock for dock in group if dock.geometry().x() >= 0]
            pool = visible or group
            anchors.append(max(pool, key=lambda dock: dock.geometry().width() * max(1, dock.geometry().height())))
        return anchors

    def _apply_sidebar_widths(self, side, use_preset=False):
        docks = self._sidebar_docks(side)
        if not docks:
            return
        anchors = self._sidebar_anchors(side)
        widths = []
        preset = self._sidebar_presets.get(side, "balanced")
        preset_width = WIDTH_PRESETS.get(preset, 220)
        for index, anchor in enumerate(anchors):
            key = self._sidebar_key(anchor)
            if not use_preset and key in self._sidebar_widths:
                widths.append(self._sidebar_widths[key])
            else:
                widths.append(preset_width)
        if not widths:
            return
        self._sidebar_apply = True
        try:
            self.resizeDocks(anchors, widths, Qt.Orientation.Horizontal)
        finally:
            self._sidebar_apply = False

    def _sidebar_key(self, dock):
        if dock is None:
            return ""
        for key, candidate in getattr(self, "workspace_docks", {}).items():
            if candidate is dock:
                return key
        for key, candidate in getattr(self, "extra_docks", {}).items():
            if candidate is dock:
                return key
        return dock.objectName() or ""

    def _bind_sidebar_dock_menu(self, dock):
        if dock is None or getattr(dock, "_mdprint_sidebar_menu", False):
            return
        dock._mdprint_sidebar_menu = True
        dock.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        dock.customContextMenuRequested.connect(
            lambda pos, d=dock: self._show_sidebar_dock_menu(d, pos)
        )
        dock.installEventFilter(self)

    def _show_sidebar_dock_menu(self, dock, pos):
        side = (
            "left" if self.dockWidgetArea(dock) == Qt.DockWidgetArea.LeftDockWidgetArea else "right"
        )
        menu = self._populate_sidebar_menu(QMenu(self), side)
        menu.exec(dock.mapToGlobal(pos))

    def _populate_sidebar_menu(self, menu, side):
        columns_menu = menu.addMenu("Columns")
        group = QActionGroup(menu)
        group.setExclusive(True)
        current = self.sidebar_column_count(side)
        for count in (1, 2, 3):
            action = QAction(f"{count} column" + ("" if count == 1 else "s"), menu)
            action.setCheckable(True)
            action.setChecked(current == count)
            action.triggered.connect(
                lambda _checked=False, s=side, n=count: self.set_sidebar_columns(s, n)
            )
            group.addAction(action)
            columns_menu.addAction(action)
        width_menu = menu.addMenu("Width preset")
        wgroup = QActionGroup(menu)
        wgroup.setExclusive(True)
        current_preset = self._sidebar_presets.get(side, "balanced")
        for name in ("narrow", "balanced", "wide"):
            action = QAction(name.title(), menu)
            action.setCheckable(True)
            action.setChecked(name == current_preset)
            action.triggered.connect(
                lambda _checked=False, s=side, p=name: self.apply_sidebar_width_preset(s, p)
            )
            wgroup.addAction(action)
            width_menu.addAction(action)
        fit = QAction("Fit columns", menu)
        fit.triggered.connect(lambda _checked=False, s=side: self.fit_sidebar_columns(s))
        menu.addAction(fit)
        remember = QAction("Remember widths", menu)
        remember.triggered.connect(lambda _checked=False, s=side: self.remember_sidebar_widths(s))
        menu.addAction(remember)
        menu.setProperty("mdprint_sidebar_menu", side)
        return menu

    def sidebar_menu(self, side):
        menu = QMenu(self)
        return self._populate_sidebar_menu(menu, side)

    def set_sidebar_columns(self, side, count):
        count = max(1, min(3, int(count)))
        columns = self.sidebar_columns(side)
        if not columns:
            return 0
        anchors = self._sidebar_anchors(side)
        if count < len(columns):
            for index in range(count, len(columns)):
                target = anchors[index % count]
                for dock in columns[index]:
                    if dock is target:
                        continue
                    self.removeDockWidget(dock)
                    self.addDockWidget(self._sidebar_area(side), dock)
                    self.tabifyDockWidget(target, dock)
                    dock.show()
                target.raise_()
        elif count > len(columns):
            active = [dock for group in columns for dock in group]
            preferred = ['settings', 'blocks', 'style', 'inspect', 'documents', 'imposition', 'outline', 'findings', 'history', 'swatches', 'notes', 'presets', 'css_workspace']
            by_key = {self._sidebar_key(dock): dock for dock in active}
            leaders = [by_key[key] for key in preferred if key in by_key]
            leaders = leaders[:count]
            for dock in active:
                if len(leaders) >= count:
                    break
                if dock not in leaders:
                    leaders.append(dock)
            extras = {anchor: [] for anchor in leaders}
            for index, dock in enumerate(dock for dock in active if dock not in leaders):
                extras[leaders[index % max(1, len(leaders))]].append(dock)
            for dock in active:
                self.removeDockWidget(dock)
            previous = None
            for anchor in leaders:
                self.addDockWidget(self._sidebar_area(side), anchor)
                anchor.show()
                if previous is not None:
                    self.splitDockWidget(previous, anchor, Qt.Orientation.Horizontal)
                    anchor.show()
                previous = anchor
            for anchor, group in extras.items():
                for dock in group:
                    self.addDockWidget(self._sidebar_area(side), dock)
                    self.tabifyDockWidget(anchor, dock)
                    dock.show()
                anchor.raise_()
        self._sidebar_columns_pref[side] = count
        self.preferences.setValue(f'sidebars/{side}/columns', count)
        self.preferences.sync()
        self._apply_sidebar_widths(side, use_preset=True)
        self.remember_sidebar_widths(side)
        if hasattr(self, '_report'):
            self._report(f'{SIDEBAR_NAMES[side]}: {self.sidebar_column_count(side)} column(s).')
        return self.sidebar_column_count(side)

    def apply_sidebar_width_preset(self, side, preset):
        preset = str(preset).lower()
        if preset not in WIDTH_PRESETS:
            preset = "balanced"
        self._sidebar_presets[side] = preset
        self.preferences.setValue(f"sidebars/{side}/preset", preset)
        self.preferences.sync()
        for anchor in self._sidebar_anchors(side):
            self._sidebar_widths[self._sidebar_key(anchor)] = WIDTH_PRESETS[preset]
        self._write_sidebar_widths()
        self._apply_sidebar_widths(side, use_preset=True)
        self.remember_sidebar_widths(side)
        return preset

    def fit_sidebar_columns(self, side):
        anchors = self._sidebar_anchors(side)
        if not anchors:
            return 0
        docks = self._sidebar_docks(side)
        left = min(d.geometry().x() for d in docks if d.geometry().x() >= 0)
        right = max(d.geometry().x() + d.geometry().width() for d in docks if d.geometry().x() >= 0)
        span = max(1, right - left)
        width = max(120, min(360, span // len(anchors)))
        for anchor in anchors:
            self._sidebar_widths[self._sidebar_key(anchor)] = width
        self._write_sidebar_widths()
        self._sidebar_apply = True
        try:
            self.resizeDocks(anchors, [width] * len(anchors), Qt.Orientation.Horizontal)
        finally:
            self._sidebar_apply = False
        self.remember_sidebar_widths(side)
        return width

    def _save_sidebar_widths(self):
        if getattr(self, "_sidebar_apply", False):
            return
        for side in ("left", "right"):
            for dock in self._sidebar_docks(side):
                key = self._sidebar_key(dock)
                width = dock.geometry().width()
                if key and width > 0:
                    self._sidebar_widths[key] = width
        self._write_sidebar_widths()

    def remember_sidebar_widths(self, side=None):
        sides = (side,) if side else ("left", "right")
        for name in sides:
            for dock in self._sidebar_docks(name):
                key = self._sidebar_key(dock)
                width = dock.geometry().width()
                if key and width > 0:
                    self._sidebar_widths[key] = width
        self._write_sidebar_widths()

    def _restore_sidebar_state(self):
        if not hasattr(self, "sidebar_menus"):
            return
        for side in ("left", "right"):
            count = self._sidebar_columns_pref.get(side, 0)
            if count in (1, 2, 3) and count != self.sidebar_column_count(side):
                self.set_sidebar_columns(side, count)
            self._apply_sidebar_widths(side)

    def eventFilter(self, obj, event):
        if (
            isinstance(obj, QDockWidget)
            and event.type() == QEvent.Type.Resize
            and not getattr(self, "_sidebar_apply", False)
        ):
            key = self._sidebar_key(obj)
            if key and hasattr(self, "_sidebar_save_timer"):
                self._sidebar_save_timer.start()
        if hasattr(super(), "eventFilter"):
            return super().eventFilter(obj, event)
        return False


__all__ = ["SidebarColumnsMixin", "WIDTH_PRESETS"]
