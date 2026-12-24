"""Generic reusable stack editor (ordered checkable rows)."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QVBoxLayout, QWidget


class StackEditor(QWidget):
    changed = Signal()
    selected = Signal(str)

    def __init__(self, parent=None, *, accessible_name: str = "Ordered stack"):
        super().__init__(parent)
        self.list = QListWidget()
        self.list.setAccessibleName(accessible_name)
        self.list.setDragDropMode(self.list.DragDropMode.InternalMove)
        self.list.itemChanged.connect(lambda _item: self.changed.emit())
        self.list.currentItemChanged.connect(
            lambda current, _previous: self.selected.emit(current.data(Qt.ItemDataRole.UserRole))
            if current is not None else self.selected.emit(""))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.list)

    def add(self, key: str, label: str, *, checked: bool = True, data=None):
        item = QListWidgetItem(label)
        item.setData(Qt.ItemDataRole.UserRole, key)
        if data is not None:
            item.setData(Qt.ItemDataRole.UserRole + 1, data)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        self.list.addItem(item)
        return item

    def ordered(self) -> list[str]:
        return [self.list.item(index).data(Qt.ItemDataRole.UserRole)
                for index in range(self.list.count())]

    def checked(self) -> list[str]:
        return [self.list.item(index).data(Qt.ItemDataRole.UserRole)
                for index in range(self.list.count())
                if self.list.item(index).checkState() == Qt.CheckState.Checked]

    def clear(self) -> None:
        self.list.clear()

    def move_selected(self, delta: int) -> None:
        row = self.list.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= self.list.count():
            return
        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.list.setCurrentRow(target)
        self.changed.emit()


__all__ = ["StackEditor"]
