"""Slice 1: tab overflow menu, pinned micro-tabs, rename and count badges."""

from __future__ import annotations

import json

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QInputDialog, QMenu, QTabBar, QToolButton


class TabExtrasMixin:
    """Top dock tabs: overflow menu, pin glyphs, double-click rename, count badges."""

    def _init_tab_extras(self):
        self._tab_names = self._read_tab_json("tabs/names", {})
        self._tab_badges = self._read_tab_json("tabs/badges", {})
        self.tab_overflow_buttons = {}
        if not hasattr(self, "_tab_default_titles"):
            self._tab_default_titles = {}
            for group in ("right", "bottom"):
                for key in self._group_keys(group):
                    dock = getattr(self, f"{key}_dock", None)
                    if dock is None and hasattr(self, "workspace_docks"):
                        dock = self.workspace_docks.get(key)
                    if dock is not None:
                        self._tab_default_titles[self._tab_token(group, key)] = dock.windowTitle()
        for group in ("right", "bottom"):
            button = QToolButton(self)
            button.setObjectName(f"tabOverflow_{group}")
            button.setText("⌄")
            button.setToolTip(f"All {group} tabs — overflow menu")
            button.setAccessibleName(f"All tabs in {group} dock strip")
            button.setAutoRaise(True)
            button.setFixedWidth(26)
            button.setFixedHeight(24)
            button.clicked.connect(lambda _checked=False, g=group: self._show_tab_overflow(g))
            button.hide()
            self.tab_overflow_buttons[group] = button
        self._tab_refresh_timer = QTimer(self)
        self._tab_refresh_timer.setSingleShot(True)
        self._tab_refresh_timer.setInterval(0)
        self._tab_refresh_timer.timeout.connect(self._refresh_tab_extras)
        self._tab_labels_timer = QTimer(self)
        self._tab_labels_timer.setSingleShot(True)
        self._tab_labels_timer.setInterval(0)
        self._tab_labels_timer.timeout.connect(self._deferred_tab_labels)
        self._tab_overflow_timer = QTimer(self)
        self._tab_overflow_timer.setSingleShot(True)
        self._tab_overflow_timer.setInterval(0)
        self._tab_overflow_timer.timeout.connect(self._position_tab_overflow)
        self._tab_refresh_timer.start()

    def _read_tab_json(self, key, default):
        raw = self.preferences.value(key, "")
        if isinstance(raw, dict):
            return dict(raw)
        try:
            value = json.loads(str(raw or "{}"))
            return value if isinstance(value, dict) else dict(default)
        except (TypeError, ValueError):
            return dict(default)

    def _write_tab_json(self, key, value):
        self.preferences.setValue(key, json.dumps(value, sort_keys=True))
        self.preferences.sync()

    def _tab_token(self, group, key):
        return f"{group}:{key}"

    def _tab_base_name(self, group, key):
        custom = (getattr(self, "_tab_names", {}) or {}).get(self._tab_token(group, key))
        if custom:
            return str(custom)
        defaults = getattr(self, "_tab_default_titles", {}) or {}
        token = self._tab_token(group, key)
        if token in defaults:
            return str(defaults[token])
        dock = getattr(self, f"{key}_dock", None)
        if dock is None and hasattr(self, "workspace_docks"):
            dock = self.workspace_docks.get(key)
        try:
            return dock.windowTitle() if dock is not None else str(key)
        except RuntimeError:
            return str(key)

    def _tab_badge_count(self, group, key):
        raw = (getattr(self, "_tab_badges", {}) or {}).get(self._tab_token(group, key), 0)
        try:
            return max(0, int(raw))
        except (TypeError, ValueError):
            return 0

    def rename_tab(self, group, key, name):
        name = str(name or "").strip()
        names = dict(getattr(self, "_tab_names", {}) or {})
        token = self._tab_token(group, key)
        if name and name != self._tab_base_name(group, key):
            names[token] = name
        else:
            names.pop(token, None)
        self._tab_names = names
        self._write_tab_json("tabs/names", names)
        self._apply_tab_labels(group)
        return name

    def set_tab_badge(self, group, key, count):
        badges = dict(getattr(self, "_tab_badges", {}) or {})
        token = self._tab_token(group, key)
        try:
            value = max(0, int(count))
        except (TypeError, ValueError):
            value = 0
        if value:
            badges[token] = value
        else:
            badges.pop(token, None)
        self._tab_badges = badges
        self._write_tab_json("tabs/badges", badges)
        self._apply_tab_labels(group)
        return value

    def _tab_label_aliases(self, group, key):
        base = self._tab_base_name(group, key)
        dock = getattr(self, f"{key}_dock", None)
        if dock is None and hasattr(self, "workspace_docks"):
            dock = self.workspace_docks.get(key)
        try:
            raw = dock.windowTitle() if dock is not None else str(key)
        except RuntimeError:
            raw = str(key)
        labels = {raw, base}
        count = self._tab_badge_count(group, key)
        if count:
            labels.add(f"{raw} {count}")
            labels.add(f"{base} {count}")
            labels.add(f"{self._tab_base_name(group, key)} {count}")
        defaults = getattr(self, "_tab_default_titles", {}) or {}
        default = defaults.get(self._tab_token(group, key))
        if default:
            labels.add(str(default))
            if count:
                labels.add(f"{default} {count}")
        aliases = set()
        for label in labels:
            aliases.add(label)
            aliases.add(f"⚑ {label}")
        return aliases

    def _tab_display_label(self, group, key):
        base = self._tab_base_name(group, key)
        count = self._tab_badge_count(group, key)
        if count:
            base = f"{base} {count}"
        if key in self._tab_pins.get(group, []):
            base = f"⚑ {base}"
        return base

    def tab_badges(self, group=None):
        if group is None:
            return dict(self._tab_badges)
        prefix = f"{group}:"
        return {
            key.split(":", 1)[1]: value
            for key, value in self._tab_badges.items()
            if key.startswith(prefix)
        }

    def _apply_tab_labels(self, group):
        bar = self._tab_bar_for(group)
        if bar is None:
            return
        mapping = self._title_key_map(group)
        keys = set(self._group_keys(group))
        self._tab_reordering = True
        try:
            for index in range(bar.count()):
                current = bar.tabText(index)
                key = mapping.get(current)
                if key is None:
                    data = bar.tabData(index)
                    if isinstance(data, str) and data in keys:
                        key = data
                if key is None:
                    continue
                bar.setTabData(index, key)
                label = self._tab_display_label(group, key)
                dock = getattr(self, f"{key}_dock", None)
                if dock is None and hasattr(self, "workspace_docks"):
                    dock = self.workspace_docks.get(key)
                if dock is not None and dock.windowTitle() != label:
                    dock.setWindowTitle(label)
                if label != current:
                    bar.setTabText(index, label)
        finally:
            self._tab_reordering = False
        self._position_tab_overflow()

    def _tab_menu(self, group):
        bar = self._tab_bar_for(group)
        if bar is None:
            return None
        menu = QMenu(self)
        mapping = self._title_key_map(group)
        for index in range(bar.count()):
            text = bar.tabText(index)
            action = QAction(text, menu)
            action.setCheckable(True)
            action.setChecked(index == bar.currentIndex())
            action.triggered.connect(lambda _checked=False, b=bar, i=index: b.setCurrentIndex(i))
            menu.addAction(action)
        current = bar.currentIndex()
        current_key = mapping.get(bar.tabText(current)) if 0 <= current < bar.count() else None
        if current_key is not None:
            menu.addSeparator()
            pinned = current_key in self._tab_pins.get(group, [])
            pin_action = QAction(
                f"Unpin {self._tab_base_name(group, current_key)}"
                if pinned
                else f"Pin {self._tab_base_name(group, current_key)}",
                menu,
            )
            pin_action.triggered.connect(
                lambda _checked=False: self.pin_tab(group, current_key, not pinned)
            )
            menu.addAction(pin_action)
            rename_action = QAction("Rename tab…", menu)
            rename_action.triggered.connect(
                lambda _checked=False: self._prompt_rename_tab(group, current, bar)
            )
            menu.addAction(rename_action)
            badge_action = QAction("Set badge count…", menu)
            badge_action.triggered.connect(
                lambda _checked=False, k=current_key: self._prompt_badge(group, k)
            )
            menu.addAction(badge_action)
        return menu

    def _show_tab_overflow(self, group):
        menu = self._tab_menu(group)
        if menu is None:
            return
        button = self.tab_overflow_buttons.get(group)
        menu.exec(
            button.mapToGlobal(QPoint(0, button.height()))
            if button is not None
            else self.mapToGlobal(self.rect().center())
        )

    def _prompt_rename_tab(self, group, index, bar):
        mapping = self._title_key_map(group)
        if not 0 <= index < bar.count():
            return
        key = mapping.get(bar.tabText(index))
        if key is None:
            return
        name, accepted = QInputDialog.getText(
            self, "Rename tab", "Tab label:", text=self._tab_base_name(group, key)
        )
        if accepted:
            self.rename_tab(group, key, name)

    def _prompt_badge(self, group, key):
        value, accepted = QInputDialog.getInt(
            self,
            "Tab badge",
            "Badge count (0 clears):",
            self._tab_badge_count(group, key),
            0,
            999,
            1,
        )
        if accepted:
            self.set_tab_badge(group, key, value)

    def _position_tab_overflow(self):
        if not hasattr(self, "tab_overflow_buttons"):
            return
        for group, button in self.tab_overflow_buttons.items():
            bar = self._tab_bar_for(group)
            if bar is None:
                button.hide()
                continue
            try:
                geo = bar.geometry()
                crowded = bar.count() > 1 and bar.sizeHint().width() > max(0, geo.width() - 28)
                if not crowded:
                    button.hide()
                    continue
                if button.parentWidget() is not bar:
                    button.setParent(bar)
                button.setGeometry(
                    max(0, bar.width() - 28), 1, 26, min(24, max(16, bar.height() - 2))
                )
                button.show()
                button.raise_()
            except RuntimeError:
                button.hide()

    def _deferred_tab_labels(self):
        if not hasattr(self, "tab_overflow_buttons"):
            return
        for group in ("right", "bottom"):
            self._apply_tab_labels(group)
        self._position_tab_overflow()

    def _refresh_tab_extras(self):
        if not hasattr(self, "tab_overflow_buttons"):
            return
        for group in ("right", "bottom"):
            bar = self._bind_tab_strip(group)
            if bar is not None:
                if not getattr(bar, "_mdprint_extra_bound", False):
                    bar._mdprint_extra_bound = True
                    bar.installEventFilter(self)
                self._apply_tab_labels(group)
        self._position_tab_overflow()
        self._tab_labels_timer.start()

    def eventFilter(self, obj, event):
        if (
            isinstance(obj, QTabBar)
            and event.type() == QEvent.Type.MouseButtonDblClick
            and event.button() == Qt.MouseButton.LeftButton
        ):
            for group in ("right", "bottom"):
                if obj is self._tab_bar_for(group):
                    index = obj.tabAt(event.position().toPoint())
                    self._prompt_rename_tab(group, index, obj)
                    return True
        if isinstance(obj, QTabBar) and event.type() == QEvent.Type.Resize:
            self._tab_overflow_timer.start()
        if hasattr(super(), "eventFilter"):
            return super().eventFilter(obj, event)
        return False


__all__ = ["TabExtrasMixin"]
