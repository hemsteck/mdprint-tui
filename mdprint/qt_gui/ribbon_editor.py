"""Ribbon editor dialog for UI v6 Slice 2."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from .workbench_ribbon import RIBBON_ITEMS, _item_label


class RibbonEditorDialog(QDialog):
    """Choose, reorder and group ribbon items for the current workspace profile."""

    def __init__(self, host, ribbon):
        super().__init__(host)
        self.host = host
        self.ribbon = ribbon
        self.setObjectName("ribbonEditorDialog")
        self.setWindowTitle("Customize Workbench ribbon")
        self.setAccessibleName("Customize Workbench ribbon dialog")
        self.resize(720, 420)
        root = QVBoxLayout(self)
        self.title = QLabel("Available actions, fields and toggles")
        root.addWidget(self.title)
        columns = QHBoxLayout()
        self.available_list = QListWidget()
        self.available_list.setAccessibleName("Available ribbon items")
        self.available_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        for item_id, (label, tip, _kind) in RIBBON_ITEMS.items():
            item = QListWidgetItem(f"{label} · {item_id}")
            item.setData(Qt.ItemDataRole.UserRole, item_id)
            item.setToolTip(tip)
            self.available_list.addItem(item)
        self.chosen_list = QListWidget()
        self.chosen_list.setAccessibleName("Ribbon layout for current workspace")
        self.chosen_list.setDragEnabled(True)
        self.chosen_list.setAcceptDrops(True)
        self.chosen_list.setDropIndicatorShown(True)
        self.chosen_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.chosen_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.chosen_list.model().rowsMoved.connect(self._chosen_reordered)
        columns.addWidget(self.available_list, 1)
        middle = QVBoxLayout()
        self.add_button = QPushButton("Add →")
        self.add_button.setAccessibleName("Add selected ribbon item")
        self.add_button.clicked.connect(self.add_selected)
        self.remove_button = QPushButton("← Remove")
        self.remove_button.setAccessibleName("Remove selected ribbon item")
        self.remove_button.clicked.connect(self.remove_selected)
        self.group_button = QPushButton("Group as menu…")
        self.group_button.setAccessibleName("Group selected ribbon items into compact menu")
        self.group_button.clicked.connect(self.group_selected)
        middle.addStretch(1)
        middle.addWidget(self.add_button)
        middle.addWidget(self.remove_button)
        middle.addWidget(self.group_button)
        middle.addStretch(1)
        columns.addLayout(middle)
        right = QVBoxLayout()
        right.addWidget(QLabel("Current ribbon · drag to reorder"))
        right.addWidget(self.chosen_list, 1)
        columns.addLayout(right, 1)
        root.addLayout(columns, 1)
        footer = QHBoxLayout()
        self.profile_label = QLabel("")
        self.profile_label.setObjectName("ribbonProfileLabel")
        self.reset_button = QPushButton("Reset default")
        self.reset_button.setAccessibleName("Reset Workbench ribbon to default")
        self.reset_button.clicked.connect(self.reset_default)
        self.close_button = QPushButton("Close")
        self.close_button.setAccessibleName("Close Workbench ribbon editor")
        self.close_button.clicked.connect(self.hide)
        footer.addWidget(self.profile_label)
        footer.addStretch(1)
        footer.addWidget(self.reset_button)
        footer.addWidget(self.close_button)
        root.addLayout(footer)
        self.refresh()

    def refresh(self):
        self.profile_label.setText(f"Profile · {self.ribbon.workspace()}")
        self.chosen_list.clear()
        for index, entry in enumerate(self.ribbon.entries):
            if isinstance(entry, dict):
                text = f"▸ Menu · {entry['group']} ({len(entry.get('items', []))} items)"
                item = QListWidgetItem(text)
                item.setData(
                    Qt.ItemDataRole.UserRole,
                    {"group": entry["group"], "items": list(entry.get("items", []))},
                )
            else:
                item = QListWidgetItem(_item_label(entry))
                item.setData(Qt.ItemDataRole.UserRole, entry)
            self.chosen_list.addItem(item)

    def add_selected(self):
        for item in self.available_list.selectedItems():
            self.ribbon.add_item(item.data(Qt.ItemDataRole.UserRole))
        self.refresh()

    def remove_selected(self):
        rows = sorted(
            (self.chosen_list.row(item) for item in self.chosen_list.selectedItems()), reverse=True
        )
        for row in rows:
            self.ribbon.remove_entry(row)
        self.refresh()

    def group_selected(self):
        items = [item.data(Qt.ItemDataRole.UserRole) for item in self.chosen_list.selectedItems()]
        item_ids = [entry for entry in items if isinstance(entry, str)]
        if not item_ids:
            self.profile_label.setText("Select plain ribbon items to group into a menu.")
            return
        name, ok = QInputDialog.getText(
            self, "Group ribbon items", "Compact menu name:", text="Menu"
        )
        if ok and str(name).strip():
            self.ribbon.group_items(str(name).strip(), item_ids)
            self.refresh()

    def reset_default(self):
        self.ribbon.reset_default()
        self.refresh()

    def _chosen_reordered(self, *_args):
        entries = []
        for row in range(self.chosen_list.count()):
            data = self.chosen_list.item(row).data(Qt.ItemDataRole.UserRole)
            entries.append(data)
        self.ribbon.set_entries(entries, save=True)

    def move_entry(self, old, new):
        self.ribbon.move_entry(old, new)
        self.refresh()


__all__ = ["RibbonEditorDialog"]
