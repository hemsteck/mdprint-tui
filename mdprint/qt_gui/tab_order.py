"""Persisted pin/reorder behaviour for dock tab strips and workbench tabs."""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QTabBar

DEFAULT_PINS = {'right': ['settings'], 'bottom': []}
DEFAULT_WORKBENCH_PINS = ['Quick edits']
GROUP_TITLES = {'right': ('Layout', 'Document', 'Modules', 'Vivliostyle', 'More'), 'bottom': ('Styling workbench', 'Style gallery', 'Modules', 'Console')}


class TabOrderMixin:
    """Pins at the front, native drag reorder, QSettings persistence."""

    def _init_tab_order(self):
        self._tab_pins = {}
        self._tab_order = {}
        self._tab_bars = {}
        self._tab_reordering = False
        self._tab_order_bound = False
        if not hasattr(self, '_tab_names'):
            self._tab_names = {}
        if not hasattr(self, '_tab_badges'):
            self._tab_badges = {}
        for group in ('right', 'bottom'):
            self._tab_pins[group] = self._read_list(f'tabs/{group}_pins', DEFAULT_PINS[group])
            self._tab_order[group] = self._read_list(f'tabs/{group}_order', [])
        self._workbench_pins = self._read_list('tabs/workbench_pins', DEFAULT_WORKBENCH_PINS)
        self._workbench_order = self._read_list('tabs/workbench_order', [])
        self._tab_bind_timer = QTimer(self)
        self._tab_bind_timer.setSingleShot(True)
        self._tab_bind_timer.setInterval(0)
        self._tab_bind_timer.timeout.connect(self._bind_and_apply_tab_strips)
        self._tab_bind_timer.start()

    def _read_list(self, key: str, default: list) -> list:
        value = self.preferences.value(key, default)
        if isinstance(value, str):
            return [part for part in value.split('\u001f') if part] or list(default)
        if value is None:
            return list(default)
        try:
            return [str(item) for item in value] or list(default)
        except TypeError:
            return list(default)

    def _write_list(self, key: str, values: list) -> None:
        self.preferences.setValue(key, list(values))
        self.preferences.sync()

    def _group_keys(self, group: str) -> tuple:
        return {'right': ('settings', 'document', 'modules', 'vivliostyle', 'more'), 'bottom': ('style', 'gallery', 'modules', 'console')}[group]

    def _tab_bar_for(self, group: str):
        if group in self._tab_bars:
            bar = self._tab_bars[group]
            try:
                bar.tabText(0)
                return bar
            except RuntimeError:
                self._tab_bars.pop(group, None)
        expected = set(GROUP_TITLES[group])
        required = 'Layout' if group == 'right' else 'Styling workbench'
        required_key = 'settings' if group == 'right' else 'style'
        mapping = self._title_key_map(group)
        required_titles = {title for title, key in mapping.items() if key == required_key} or {required}
        matches = []
        for bar in self.findChildren(QTabBar):
            if bar.objectName() == 'qt_tabwidget_tabbar':
                continue
            try:
                titles = [bar.tabText(i) for i in range(bar.count())]
            except RuntimeError:
                continue
            valid = set(titles) <= expected or (bool(titles) and all(title in mapping for title in titles))
            if any(title in titles for title in required_titles) and valid and len(titles) >= 2:
                matches.append(bar)
        if not matches:
            return None
        reference = getattr(self, 'settings_dock', None) if group == 'right' else getattr(self, 'style_dock', None)
        if reference is None:
            reference = getattr(self, 'gallery_dock', None)
        if reference is not None:
            try:
                ref_rect = reference.geometry()
            except RuntimeError:
                ref_rect = None
        else:
            ref_rect = None
        if ref_rect is not None and not ref_rect.isEmpty():
            def score(bar):
                geo = bar.geometry()
                inter = geo.intersected(ref_rect)
                same_x = int(geo.x() == ref_rect.x())
                same_w = int(geo.width() == ref_rect.width())
                area = 0 if inter.isEmpty() else inter.width() * inter.height()
                return (same_x + same_w, area, int(bar.isVisible()))
            matches.sort(key=score, reverse=True)
        else:
            matches.sort(key=lambda bar: int(bar.isVisible()), reverse=True)
        bar = matches[0]
        self._tab_bars[group] = bar
        return bar

    def _bind_tab_strip(self, group: str):
        bar = self._tab_bar_for(group)
        if bar is None or getattr(bar, '_mdprint_tab_bound', False):
            return bar
        bar._mdprint_tab_bound = True
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        bar.customContextMenuRequested.connect(lambda pos, g=group, b=bar: self._tab_context_menu(g, b, pos))
        bar.tabMoved.connect(lambda _from, _to, g=group: self._after_tab_moved(g))
        mapping = self._title_key_map(group)
        for index in range(bar.count()):
            key = mapping.get(bar.tabText(index))
            if key is not None:
                bar.setTabData(index, key)
        return bar

    def _bind_and_apply_tab_strips(self):
        for group in ('right', 'bottom'):
            self._bind_tab_strip(group)
        self._bind_workbench_tabs()
        self._apply_saved_tab_layout()
        if hasattr(self, '_refresh_tab_extras'):
            self._refresh_tab_extras()
        self._tab_order_bound = True

    def _title_key_map(self, group: str) -> dict:
        out = {}
        label_fn = getattr(self, '_tab_display_label', None)
        alias_fn = getattr(self, '_tab_label_aliases', None)
        for key in self._group_keys(group):
            dock = getattr(self, f'{key}_dock', None)
            if dock is not None:
                out[dock.windowTitle()] = key
                if alias_fn is not None:
                    for alias in alias_fn(group, key):
                        out[alias] = key
                if label_fn is not None:
                    out[label_fn(group, key)] = key
        return out

    def _current_dock_order(self, group: str) -> list:
        bar = self._tab_bar_for(group)
        if bar is None:
            return list(self._tab_order.get(group, []))
        mapping = self._title_key_map(group)
        return [mapping.get(bar.tabText(i), bar.tabText(i)) for i in range(bar.count())]

    def tab_order(self, group: str) -> list:
        self._bind_tab_strip(group)
        return self._current_dock_order(group)

    def pinned_tabs(self, group: str) -> list:
        return list(self._tab_pins.get(group, []))

    def pin_tab(self, group: str, key: str, pinned: bool = True):
        pins = list(self._tab_pins.get(group, []))
        if key not in self._group_keys(group):
            return pins
        if pinned and key not in pins:
            pins.append(key)
        if not pinned and key in pins:
            pins.remove(key)
        self._tab_pins[group] = pins
        self._write_list(f'tabs/{group}_pins', pins)
        self._apply_group_layout(group)
        return pins

    def _merged_target(self, group: str) -> list:
        current = self._current_dock_order(group)
        saved = [key for key in self._tab_order.get(group, []) if key in current]
        rest = [key for key in saved if key not in current]
        base = current + rest
        pins = [key for key in self._tab_pins.get(group, []) if key in base]
        ordered = pins + [key for key in base if key not in pins]
        unknown = [key for key in current if key not in ordered]
        return ordered + unknown

    def _after_tab_moved(self, group: str):
        if self._tab_reordering:
            return
        self._apply_group_layout(group)

    def _apply_group_layout(self, group: str):
        bar = self._tab_bar_for(group)
        if bar is None:
            return
        target = self._merged_target(group)
        self._tab_reordering = True
        try:
            for _ in range(len(target) * 2):
                current = self._current_dock_order(group)
                if current == target:
                    break
                changed = False
                for index, key in enumerate(target):
                    if index >= len(current) or current[index] == key:
                        continue
                    source = current.index(key) if key in current else -1
                    if source >= 0:
                        self._drag_bar_tab(bar, source, index)
                        changed = True
                        break
                if not changed:
                    break
        finally:
            self._tab_reordering = False
        final = self._current_dock_order(group)
        self._tab_order[group] = final
        self._write_list(f'tabs/{group}_order', final)
        if hasattr(self, '_apply_tab_labels'):
            self._apply_tab_labels(group)

    def _apply_saved_tab_layout(self):
        for group in ('right', 'bottom'):
            self._apply_group_layout(group)
        self._apply_workbench_layout()

    def _drag_bar_tab(self, bar: QTabBar, source: int, target: int) -> bool:
        if source == target or source < 0 or target < 0:
            return False
        geo = bar.geometry()
        keys = GROUP_TITLES['right'] + GROUP_TITLES['bottom']
        references = []
        for key, dock in list(getattr(self, 'workspace_docks', {}).items()) + [(name, getattr(self, f'{name}_dock', None)) for name in ('style', 'gallery', 'settings', 'blocks', 'document', 'more', 'modules', 'vivliostyle')]:
            if dock is not None and not dock.isHidden() and dock.windowTitle() in keys and dock not in references:
                references.append(dock)
        if references and not any((dock.geometry().x() == geo.x() and dock.geometry().width() == geo.width()) for dock in references):
            return False
        from PySide6.QtTest import QTest
        r_from = bar.tabRect(source)
        r_to = bar.tabRect(target)
        if not r_from.isValid() or not r_to.isValid():
            return False
        start = r_from.center()
        end = r_to.center()
        QTest.mousePress(bar, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
        steps = max(4, abs(end.x() - start.x()) // 8)
        for step in range(1, steps + 1):
            x = start.x() + (end.x() - start.x()) * step // steps
            y = start.y() + (end.y() - start.y()) * step // steps
            QTest.mouseMove(bar, QPoint(x, y))
            app = self.window().windowHandle()
            if app is not None:
                from PySide6.QtWidgets import QApplication
                QApplication.processEvents()
        QTest.mouseRelease(bar, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
        from PySide6.QtWidgets import QApplication
        QApplication.processEvents()
        return True

    def _tab_context_menu(self, group: str, bar: QTabBar, pos):
        index = bar.tabAt(pos)
        if index < 0:
            index = bar.currentIndex()
        if index < 0:
            return
        mapping = self._title_key_map(group)
        key = mapping.get(bar.tabText(index))
        if key is None:
            return
        menu = QMenu(self)
        pinned = key in self._tab_pins.get(group, [])
        action = QAction(f'Unpin {bar.tabText(index)}' if pinned else f'Pin {bar.tabText(index)}', self)
        action.triggered.connect(lambda _checked=False: self.pin_tab(group, key, not pinned))
        menu.addAction(action)
        front = QAction(f'Move {bar.tabText(index)} to front', self)
        front.triggered.connect(lambda _checked=False: self.move_tab_front(group, key))
        menu.addAction(front)
        menu.exec(bar.mapToGlobal(pos))

    def move_tab_front(self, group: str, key: str):
        if key in self._group_keys(group) and key not in self._tab_pins.get(group, []):
            pins = list(self._tab_pins.get(group, [])) + [key]
            pins = [key] + [item for item in pins if item != key]
            self._tab_pins[group] = pins
            self._write_list(f'tabs/{group}_pins', pins)
        self._apply_group_layout(group)

    # --- Styling workbench internal tabs (Quick edits / CSS / AI) ---
    def _bind_workbench_tabs(self):
        dock = getattr(self, 'style_dock', None)
        if dock is None:
            return
        bar = dock.tabs.tabBar()
        if getattr(bar, '_mdprint_tab_bound', False):
            return
        bar._mdprint_tab_bound = True
        bar.tabMoved.connect(lambda _from, _to: self._after_workbench_moved())
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        bar.customContextMenuRequested.connect(self._workbench_context_menu)

    def workbench_order(self) -> list:
        dock = getattr(self, 'style_dock', None)
        if dock is None:
            return list(self._workbench_order)
        bar = dock.tabs.tabBar()
        return [bar.tabText(i) for i in range(bar.count())]

    def workbench_pins(self) -> list:
        return list(self._workbench_pins)

    def pin_workbench_tab(self, title: str, pinned: bool = True):
        pins = list(self._workbench_pins)
        if pinned and title not in pins:
            pins.append(title)
        if not pinned and title in pins:
            pins.remove(title)
        self._workbench_pins = pins
        self._write_list('tabs/workbench_pins', pins)
        self._apply_workbench_layout()
        return pins

    def _after_workbench_moved(self):
        if self._tab_reordering:
            return
        self._apply_workbench_layout()

    def _apply_workbench_layout(self):
        dock = getattr(self, 'style_dock', None)
        if dock is None:
            return
        bar = dock.tabs.tabBar()
        current = [bar.tabText(i) for i in range(bar.count())]
        saved = [title for title in self._workbench_order if title in current]
        base = current if current else saved
        pins = [title for title in self._workbench_pins if title in base]
        target = pins + [title for title in base if title not in pins] + [title for title in saved if title not in base]
        self._tab_reordering = True
        try:
            for index, title in enumerate(target):
                cur = [bar.tabText(i) for i in range(bar.count())]
                if title in cur and cur[index] != title:
                    bar.moveTab(cur.index(title), index)
        finally:
            self._tab_reordering = False
        final = [bar.tabText(i) for i in range(bar.count())]
        self._workbench_order = final
        self._write_list('tabs/workbench_order', final)

    def _workbench_context_menu(self, pos):
        dock = getattr(self, 'style_dock', None)
        if dock is None:
            return
        bar = dock.tabs.tabBar()
        index = bar.tabAt(pos)
        if index < 0:
            index = bar.currentIndex()
        if index < 0:
            return
        title = bar.tabText(index)
        menu = QMenu(self)
        pinned = title in self._workbench_pins
        action = QAction(f'Unpin {title}' if pinned else f'Pin {title}', self)
        action.triggered.connect(lambda _checked=False: self.pin_workbench_tab(title, not pinned))
        menu.addAction(action)
        front = QAction(f'Move {title} to front', self)
        front.triggered.connect(lambda _checked=False: self.pin_workbench_tab(title, True))
        menu.addAction(front)
        menu.exec(bar.mapToGlobal(pos))


__all__ = ['DEFAULT_PINS', 'DEFAULT_WORKBENCH_PINS', 'GROUP_TITLES', 'TabOrderMixin']
