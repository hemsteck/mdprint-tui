"""UI v5 Slice 6: collapsible sidebar peek rails with hover/click peek and workspace memory."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class SidebarRail(QWidget):
    """Narrow vertical rail shown in place of a collapsed sidebar column."""

    peek_requested = Signal(str)
    peek_left = Signal(str)
    clicked = Signal(str)

    def __init__(self, column_id, names, side):
        super().__init__()
        self.column_id = column_id
        self.side = side
        self.setObjectName("sidebarPeekRail")
        names_text = " · ".join(str(name) for name in names)
        self.setAccessibleName(f"Collapsed sidebar column. Peek {names_text}")
        self.setToolTip(f"Collapsed sidebar — hover or click to peek: {names_text}")
        self.setFixedWidth(28)
        self.setStyleSheet(
            "QWidget#sidebarPeekRail { background-color: rgba(20, 34, 44, 225); "
            "border: 1px solid #3e5563; border-radius: 5px; }"
            "QLabel { color: #cfe4de; background: transparent; }"
            "QPushButton { background: transparent; border: none; color: #5fe0bd; font-weight: 700; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(1, 3, 1, 3)
        root.setSpacing(2)
        self.arrow = QPushButton("❯" if side == "left" else "❮")
        self.arrow.setAccessibleName(f"Peek {self.side} sidebar column")
        self.arrow.clicked.connect(lambda _checked=False: self.clicked.emit(self.column_id))
        root.addWidget(self.arrow)
        self.label = QLabel("\n".join(str(name)[:1] for name in names[:8]))
        self.label.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        root.addWidget(self.label, 1)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.peek_requested.emit(self.column_id)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.peek_left.emit(self.column_id)


class PeekOverlay(QWidget):
    """Overlay list of panels in a collapsed sidebar column; appears over the proof."""

    panel_requested = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("sidebarPeekOverlay")
        self.setAccessibleName("Sidebar peek overlay")
        self.setStyleSheet(
            "QWidget#sidebarPeekOverlay { background-color: rgba(11, 23, 31, 242); "
            "border: 2px solid #5fe0bd; border-radius: 8px; }"
            "QLabel { color: #e9f4f2; background: transparent; }"
            "QPushButton { text-align: left; padding: 5px 8px; background-color: #1d3340; "
            "color: #e9f4f2; border: 1px solid #3d5f6d; border-radius: 4px; }"
            "QPushButton:hover { background-color: #2c4b5b; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(4)
        self.title = QLabel("Peek")
        self.title.setObjectName("peekTitle")
        self.title.setWordWrap(True)
        root.addWidget(self.title)
        self.list = QWidget()
        self.list_layout = QVBoxLayout(self.list)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(3)
        root.addWidget(self.list)
        self.hint = QLabel("Click a panel to open the column · move away to retract")
        self.hint.setWordWrap(True)
        root.addWidget(self.hint)
        self.buttons = {}
        self.column_id = ""
        self.hide()

    def show_for(self, entry, bounds):
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.buttons = {}
        self.column_id = entry["id"]
        self.title.setText(f"Peek · {entry['side'].title()} column")
        for key, title in zip(entry["keys"], entry["titles"]):
            button = QPushButton(str(title))
            button.setAccessibleName(f"Open peeked panel {title}")
            button.setToolTip(f"Open {title} and restore the column")
            button.clicked.connect(lambda _checked=False, k=key: self.panel_requested.emit(k))
            self.list_layout.addWidget(button)
            self.buttons[key] = button
        self.setGeometry(bounds)
        self.show()
        self.raise_()
        self.adjustSize()
        self.setGeometry(bounds)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.hide()


class SidebarPeekMixin:
    """Collapse sidebar columns to peek rails, peek on hover/click, remember per workspace."""

    def _init_sidebar_peek(self):
        self.peek_overlay = PeekOverlay(self)
        self.peek_overlay.panel_requested.connect(self._open_peeked_panel)
        self.peek_rails = {}
        self._peek_entries = {}
        self._peek_restoring = False
        self._peek_hide_timer = QTimer(self)
        self._peek_hide_timer.setSingleShot(True)
        self._peek_hide_timer.setInterval(220)
        self._peek_hide_timer.timeout.connect(self._hide_peek_if_away)
        self.peek_collapse_left_action = None
        self.peek_collapse_right_action = None
        self.peek_expand_action = None
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        if view_menu is not None:
            submenu = view_menu.addMenu("Sidebar peek")
            left_action = submenu.addAction("Collapse left sidebar column")
            left_action.triggered.connect(lambda: self.collapse_column("left", 0))
            right_action = submenu.addAction("Collapse right sidebar column")
            right_action.triggered.connect(lambda: self.collapse_column("right", 0))
            expand_action = submenu.addAction("Expand all peek rails")
            expand_action.triggered.connect(self.expand_all_peek_columns)
            self.peek_collapse_left_action = left_action
            self.peek_collapse_right_action = right_action
            self.peek_expand_action = expand_action
        self.installEventFilter(self)
        self._peek_restore_timer = QTimer(self)
        self._peek_restore_timer.setSingleShot(True)
        self._peek_restore_timer.setInterval(0)
        self._peek_restore_timer.timeout.connect(self.restore_peek_state)
        self._peek_restore_timer.start()

    def _peek_workspace(self):
        combo = getattr(self, "workspace_combo", None)
        if combo is not None and combo.currentText():
            return combo.currentText()
        variant = getattr(self, "active_variant", None)
        return variant or "Standard"

    def _peek_workspace_key(self, workspace=None):
        name = str(workspace if workspace is not None else self._peek_workspace())
        return "".join(char if char.isalnum() or char in "-_" else "_" for char in name)

    def _read_peek_state(self, workspace):
        raw = self.preferences.value(f"sidebar_peek/{self._peek_workspace_key(workspace)}", [])
        if isinstance(raw, list):
            return [str(item) for item in raw if item]
        if isinstance(raw, str) and raw:
            return [part for part in raw.split("\u001f") if part]
        return []

    def _write_peek_state(self):
        if getattr(self, "_peek_restoring", False):
            return
        workspace = self._peek_workspace()
        ids = sorted(self._peek_entries)
        self.preferences.setValue(f"sidebar_peek/{self._peek_workspace_key(workspace)}", ids)
        self.preferences.sync()

    def _column_entries(self, side):
        entries = []
        if not hasattr(self, "sidebar_columns"):
            return entries
        for index, group in enumerate(self.sidebar_columns(side)):
            keys = []
            titles = []
            docks = []
            for dock in group:
                key = (
                    self._sidebar_key(dock) if hasattr(self, "_sidebar_key") else dock.objectName()
                )
                if key and key not in keys:
                    keys.append(key)
                    titles.append(dock.windowTitle().replace("⚑ ", ""))
                    docks.append(dock)
            if keys:
                entries.append(
                    {
                        "id": f"{side}:{keys[0]}",
                        "side": side,
                        "anchor": keys[0],
                        "keys": keys,
                        "titles": titles,
                        "docks": docks,
                    }
                )
        return entries

    def collapse_column(self, side, index=0, anchor=""):
        entries = self._column_entries(side)
        if anchor:
            entry = next(
                (item for item in entries if item["anchor"] == anchor or anchor in item["keys"]),
                None,
            )
        else:
            entry = entries[index] if 0 <= index < len(entries) else None
        if entry is None:
            return None
        if entry["id"] in self._peek_entries:
            return entry["id"]
        for dock in entry["docks"]:
            dock.hide()
        self._peek_entries[entry["id"]] = entry
        self._add_rail(entry)
        self._write_peek_state()
        if hasattr(self, "_report"):
            self._report(f"Collapsed sidebar column · {' · '.join(entry['titles'])}")
        return entry["id"]

    def _add_rail(self, entry):
        rail = SidebarRail(entry["id"], entry["titles"], entry["side"])
        rail.peek_requested.connect(self.peek_column)
        rail.peek_left.connect(self._rail_left)
        rail.clicked.connect(self.peek_column)
        self.peek_rails[entry["id"]] = rail
        rail.show()
        self._layout_rails()
        rail.raise_()

    def _layout_rails(self):
        left_y = 110
        right_y = 110
        for entry_id, rail in self.peek_rails.items():
            if rail.isHidden():
                continue
            side = self._peek_entries.get(entry_id, {}).get("side", "left")
            if side == "left":
                rail.setGeometry(2, left_y, 28, min(260, max(120, self.height() - 180)))
                left_y += 270
            else:
                rail.setGeometry(
                    max(0, self.width() - 30), right_y, 28, min(260, max(120, self.height() - 180))
                )
                right_y += 270

    def _peek_bounds(self, side):
        width = min(300, max(200, int(self.width() * 0.22)))
        height = min(300, max(140, 44 + 34 * max(1, 4)))
        y = 110
        if side == "left":
            x = 38
        else:
            x = max(8, self.width() - width - 38)
        return QtCoreRect(x, y, width, height)

    def peek_column(self, column_id):
        entry = self._peek_entries.get(column_id)
        if entry is None:
            return False
        self.peek_overlay.show_for(entry, self._peek_bounds(entry["side"]))
        self._peek_hide_timer.stop()
        return True

    def hide_peek(self):
        self.peek_overlay.hide()
        self._peek_hide_timer.stop()

    def _rail_left(self, column_id):
        if self.peek_overlay.column_id == column_id and self.peek_overlay.isVisible():
            self._peek_hide_timer.start()

    def _hide_peek_if_away(self):
        if not self.peek_overlay.isVisible():
            return
        cursor = self.mapFromGlobal(self.cursor().pos())
        in_overlay = self.peek_overlay.geometry().contains(cursor)
        in_rail = any(
            rail.geometry().contains(cursor)
            for rail in self.peek_rails.values()
            if not rail.isHidden()
        )
        if not in_overlay and not in_rail:
            self.peek_overlay.hide()

    def click_rail(self, column_id):
        return self.peek_column(column_id)

    def _open_peeked_panel(self, key):
        entry = self._peek_entries.get(self.peek_overlay.column_id)
        if entry is None:
            return False
        column_id = entry["id"]
        self.expand_column(column_id)
        for dock, dock_key in zip(entry["docks"], entry["keys"]):
            if dock_key == key:
                dock.show()
                dock.raise_()
                break
        self.hide_peek()
        return True

    def expand_column(self, column_id):
        entry = self._peek_entries.pop(column_id, None)
        if entry is None:
            return False
        rail = self.peek_rails.pop(column_id, None)
        if rail is not None:
            rail.hide()
            rail.deleteLater()
        for dock in entry["docks"]:
            dock.show()
        anchor = entry["docks"][0] if entry["docks"] else None
        if anchor is not None:
            anchor.raise_()
        if self.peek_overlay.column_id == column_id:
            self.peek_overlay.hide()
        self._write_peek_state()
        if hasattr(self, "_report"):
            self._report(f"Restored sidebar column · {' · '.join(entry['titles'])}")
        return True

    def expand_all_peek_columns(self):
        for column_id in list(self._peek_entries):
            self.expand_column(column_id)
        self.hide_peek()

    def _discard_peek_entries(self):
        for column_id in list(self._peek_entries):
            self._peek_entries.pop(column_id, None)
            rail = self.peek_rails.pop(column_id, None)
            if rail is not None:
                rail.hide()
                rail.deleteLater()

    def restore_peek_state(self):
        if not hasattr(self, "peek_overlay"):
            return
        self.hide_peek()
        self._peek_restoring = True
        try:
            self._discard_peek_entries()
            workspace = self._peek_workspace()
            saved = self._read_peek_state(workspace)
            for item in saved:
                if ":" not in item:
                    continue
                side, anchor = item.split(":", 1)
                if side not in ("left", "right"):
                    continue
                self.collapse_column(side, anchor=anchor)
            self._layout_rails()
        finally:
            self._peek_restoring = False

    def select_workspace(self, name):
        result = super().select_workspace(name)
        if result is not None:
            self.restore_peek_state()
        return result

    def apply_variant_layout(self, name):
        result = super().apply_variant_layout(name)
        self.restore_peek_state()
        return result

    def eventFilter(self, obj, event):
        if obj is self and event.type() == QEvent.Type.Resize and hasattr(self, "peek_rails"):
            self._layout_rails()
        if hasattr(super(), "eventFilter"):
            return super().eventFilter(obj, event)
        return False


def QtCoreRect(x, y, w, h):
    from PySide6.QtCore import QRect

    return QRect(int(x), int(y), int(w), int(h))


__all__ = ["PeekOverlay", "SidebarPeekMixin", "SidebarRail"]
