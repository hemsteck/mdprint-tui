"""UI v5 Slice 5: named collapsible tab stacks per sidebar column with drag between stacks."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .sidebar_columns import SIDEBAR_NAMES


class StackList(QListWidget):
    """Tab list accepting dragged tabs from other stacks."""

    keys_dropped = Signal(str, str, list, int)

    def __init__(self, panel, stack_id):
        super().__init__()
        self.panel = panel
        self.stack_id = stack_id
        self.setAccessibleName("Stack tabs")
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QListWidget.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.setMaximumHeight(96)

    def dropEvent(self, event):
        source = event.source()
        if isinstance(source, StackList) and source is not self:
            keys = [item.data(Qt.ItemDataRole.UserRole) for item in source.selectedItems()]
            if not keys:
                keys = (
                    [item.data(Qt.ItemDataRole.UserRole) for item in source._drag_keys()]
                    if hasattr(source, "_drag_keys")
                    else []
                )
            row = self.indexAt(event.position().toPoint()).row()
            if row < 0:
                row = self.count()
            self.keys_dropped.emit(source.stack_id, self.stack_id, [k for k in keys if k], row)
            event.acceptProposedAction()
            return
        super().dropEvent(event)

    def _drag_keys(self):
        return list(self.selectedItems())


class StackBox(QWidget):
    """One named stack: collapse header, name editor and draggable tab list."""

    def __init__(self, panel, stack):
        super().__init__()
        self.panel = panel
        self.stack_id = stack["id"]
        self.setObjectName(f"tabStack_{self.stack_id}")
        self.setAccessibleName(f"Tab stack {stack['name']}")
        root = QVBoxLayout(self)
        root.setContentsMargins(3, 2, 3, 2)
        root.setSpacing(2)
        header = QHBoxLayout()
        header.setSpacing(3)
        self.collapse_button = QPushButton()
        self.collapse_button.setFixedWidth(26)
        self.collapse_button.setCheckable(True)
        self.collapse_button.setAccessibleName(f"Collapse stack {stack['name']}")
        self.collapse_button.toggled.connect(self._collapse_toggled)
        self.name_edit = QLineEdit(stack["name"])
        self.name_edit.setAccessibleName(f"Rename stack {stack['name']}")
        self.name_edit.editingFinished.connect(self._name_changed)
        self.side_label = QLabel(stack["side"].title())
        self.side_label.setObjectName("stackSideLabel")
        header.addWidget(self.collapse_button)
        header.addWidget(self.side_label)
        header.addWidget(self.name_edit, 1)
        root.addLayout(header)
        self.list = StackList(panel, self.stack_id)
        self.list.setAccessibleName(f"Tabs in stack {stack['name']}")
        self.list.keys_dropped.connect(panel.move_tabs)
        root.addWidget(self.list)
        self.collapsed = bool(stack.get("collapsed"))
        self.collapse_button.setChecked(self.collapsed)
        self.list.setVisible(not self.collapsed)
        self.collapse_button.setText("▸" if self.collapsed else "▾")
        self.sync_items(stack)

    def sync_items(self, stack):
        self.list.clear()
        for key in stack.get("keys", []):
            title = self.panel.dock_title(key)
            item = QListWidgetItem(title)
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setToolTip(f"{title} · {key}")
            self.list.addItem(item)
        self.name_edit.setText(stack["name"])

    def _collapse_toggled(self, collapsed):
        self.collapsed = bool(collapsed)
        self.list.setVisible(not self.collapsed)
        self.collapse_button.setText("▸" if self.collapsed else "▾")
        self.panel.set_collapsed(self.stack_id, self.collapsed)

    def _name_changed(self):
        name = self.name_edit.text().strip() or "Stack"
        self.panel.rename_stack(self.stack_id, name)


class TabStacksPanel(QWidget):
    """Named stack manager for every sidebar column."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.stacks = []
        self.stack_boxes = {}
        self._next_id = 1
        self.setObjectName("tabStacksPanel")
        self.setAccessibleName("Tab stacks per sidebar column")
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(3)
        self.title = QLabel("Tab stacks · per sidebar column")
        self.title.setObjectName("tabStacksTitle")
        root.addWidget(self.title)
        self.status = QLabel("Rename, collapse or drag tabs between stacks.")
        self.status.setObjectName("tabStacksStatus")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.host_widget = QWidget()
        self.rows_layout = QVBoxLayout(self.host_widget)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(3)
        self.rows_layout.addStretch(1)
        self.scroll.setWidget(self.host_widget)
        root.addWidget(self.scroll, 1)
        self.refresh_from_window()

    def _names_map(self):
        raw = str(self.host.preferences.value("tab_stacks/names", "") or "")
        names = {}
        for part in raw.split("\u001f"):
            if "=" in part:
                key, value = part.split("=", 1)
                if key and value:
                    names[key] = value
        return names

    def _collapsed_map(self):
        raw = str(self.host.preferences.value("tab_stacks/collapsed", "") or "")
        return {part for part in raw.split("\u001f") if part}

    def _save_state(self):
        names = "\u001f".join(f"{stack['id']}={stack['name']}" for stack in self.stacks)
        collapsed = "\u001f".join(stack["id"] for stack in self.stacks if stack.get("collapsed"))
        self.host.preferences.setValue("tab_stacks/names", names)
        self.host.preferences.setValue("tab_stacks/collapsed", collapsed)
        self.host.preferences.sync()

    def dock_title(self, key):
        dock = self.host.dock_for_key(key) if hasattr(self.host, "dock_for_key") else None
        if dock is not None:
            return dock.windowTitle().replace("⚑ ", "")
        return str(key)

    def _column_keys(self, group):
        keys = []
        for dock in group:
            key = self.host._sidebar_key(dock) if hasattr(self.host, "_sidebar_key") else ""
            if not key:
                key = dock.objectName()
            if key and key not in keys:
                keys.append(key)
        return keys

    def refresh_from_window(self):
        old = {stack["id"]: stack for stack in self.stacks}
        names = self._names_map()
        collapsed = self._collapsed_map()
        stacks = []
        if hasattr(self.host, "sidebar_columns"):
            for side in ("left", "right"):
                for index, group in enumerate(self.host.sidebar_columns(side)):
                    sid = f"{side}:{index}"
                    previous = old.get(sid)
                    keys = self._column_keys(group)
                    if previous is not None:
                        keys = [key for key in previous.get("keys", []) if key in keys] + [
                            k for k in keys if k not in previous.get("keys", [])
                        ]
                    default_name = f"{SIDEBAR_NAMES[side].replace(' sidebar', '')} {index + 1}"
                    stacks.append(
                        {
                            "id": sid,
                            "side": side,
                            "name": (previous or {}).get("name") or names.get(sid) or default_name,
                            "keys": keys,
                            "collapsed": sid in collapsed
                            or bool((previous or {}).get("collapsed")),
                        }
                    )
        bottom_keys = []
        for attr in ("style_dock", "gallery_dock", "console_dock", "modules_dock"):
            dock = getattr(self.host, attr, None)
            if dock is None:
                continue
            if (
                hasattr(self.host, "dockWidgetArea")
                and self.host.dockWidgetArea(dock) != Qt.DockWidgetArea.BottomDockWidgetArea
            ):
                continue
            key = self.host._sidebar_key(dock) if hasattr(self.host, "_sidebar_key") else ""
            if key and key not in bottom_keys:
                bottom_keys.append(key)
        if bottom_keys:
            sid = "bottom:0"
            previous = old.get(sid)
            stacks.append(
                {
                    "id": sid,
                    "side": "bottom",
                    "name": (previous or {}).get("name") or names.get(sid) or "Bottom 1",
                    "keys": (previous or {}).get("keys", bottom_keys)
                    if previous is not None
                    else bottom_keys,
                    "collapsed": sid in collapsed or bool((previous or {}).get("collapsed")),
                }
            )
        for index, stack in enumerate(stacks):
            if not any(stack["id"] == existing["id"] for existing in old.values()):
                stack["collapsed"] = stack["id"] in collapsed
        self.stacks = stacks
        self._rebuild_rows()
        return stacks

    def _rebuild_rows(self):
        while self.rows_layout.count() > 1:
            item = self.rows_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.stack_boxes = {}
        for stack in self.stacks:
            box = StackBox(self, stack)
            self.stack_boxes[stack["id"]] = box
            self.rows_layout.insertWidget(self.rows_layout.count() - 1, box)

    def stack(self, stack_id):
        return next((stack for stack in self.stacks if stack["id"] == stack_id), None)

    def rename_stack(self, stack_id, name):
        stack = self.stack(stack_id)
        if stack is None:
            return False
        stack["name"] = name
        self._save_state()
        box = self.stack_boxes.get(stack_id)
        if box is not None:
            box.setAccessibleName(f"Tab stack {name}")
            box.collapse_button.setAccessibleName(f"Collapse stack {name}")
            box.name_edit.setAccessibleName(f"Rename stack {name}")
            box.list.setAccessibleName(f"Tabs in stack {name}")
        self.status.setText(f"Renamed stack · {name}")
        return True

    def set_collapsed(self, stack_id, collapsed):
        stack = self.stack(stack_id)
        if stack is None:
            return False
        stack["collapsed"] = bool(collapsed)
        self._save_state()
        self.status.setText(f"{'Collapsed' if collapsed else 'Expanded'} stack · {stack['name']}")
        return True

    def move_tabs(self, source_id, target_id, keys, row=-1):
        if source_id == target_id:
            return 0
        source = self.stack(source_id)
        target = self.stack(target_id)
        if source is None or target is None:
            return 0
        moved = []
        for key in keys:
            key = str(key)
            if key not in source["keys"]:
                continue
            anchor = next((k for k in target["keys"] if k != key), "")
            if hasattr(self.host, "apply_stack_move"):
                self.host.apply_stack_move(key, anchor, target["side"])
            source["keys"].remove(key)
            index = row if 0 <= row <= len(target["keys"]) else len(target["keys"])
            target["keys"].insert(index, key)
            moved.append(key)
        if not moved:
            return 0
        self._rebuild_rows()
        self._save_state()
        self.status.setText(f"Moved {len(moved)} tab(s) · {source['name']} → {target['name']}")
        if hasattr(self.host, "_report"):
            self.host._report(f"Tab stack move · {len(moved)} tab(s) to {target['name']}")
        return len(moved)


class TabStacksMixin:
    """Creates the Tab stacks dock and physical dock-stack movement helper."""

    def dock_for_key(self, key):
        if not key:
            return None
        for mapping_name in ("workspace_docks", "extra_docks"):
            mapping = getattr(self, mapping_name, {})
            if key in mapping:
                return mapping[key]
        dock = getattr(self, key if key.endswith("_dock") else f"{key}_dock", None)
        return dock

    def apply_stack_move(self, key, anchor_key, target_side):
        dock = self.dock_for_key(key)
        anchor = self.dock_for_key(anchor_key)
        if dock is None or anchor is None or dock is anchor:
            return False
        area = self.dockWidgetArea(anchor)
        self.removeDockWidget(dock)
        self.addDockWidget(area, dock)
        self.tabifyDockWidget(anchor, dock)
        dock.show()
        anchor.raise_()
        return True

    def _init_tab_stacks(self):
        self.tab_stacks_panel = TabStacksPanel(self)
        box = QDockWidget("Tab stacks", self)
        box.setObjectName("tab_stacks_dock")
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        box.setWidget(self.tab_stacks_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
        target = getattr(self, "settings_dock", None) or getattr(self, "contextual_dock", None)
        if target is not None:
            self.tabifyDockWidget(target, box)
        box.hide()
        self.tab_stacks_dock = box
        self.tab_stacks = self.tab_stacks_panel
        self.tab_stacks_action = box.toggleViewAction()
        self.tab_stacks_action.setText("Tab stacks")
        self.tab_stacks_action.setToolTip("Named collapsible tab stacks per sidebar column")
        self.tab_stacks_action.setObjectName("tabStacksAction")
        self.tab_stacks_action.triggered.connect(self._refresh_tab_stacks)
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        if view_menu is not None:
            view_menu.addAction(self.tab_stacks_action)

    def _refresh_tab_stacks(self):
        if hasattr(self, "tab_stacks_panel"):
            self.tab_stacks_panel.refresh_from_window()


__all__ = ["StackBox", "StackList", "TabStacksMixin", "TabStacksPanel"]
