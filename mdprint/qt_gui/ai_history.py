"""Qt dialog for browsing previous AI style generations."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .. import ai_styles


class AIHistoryDialog(QDialog):
    """List saved AI style generations and restore one for preview or saving."""

    COLUMNS = ("Time", "Name", "Request", "Settings", "Model")

    def __init__(self, parent=None, entries=None):
        super().__init__(parent)
        self.setWindowTitle("AI style history")
        self.resize(840, 560)
        self.entries = list(ai_styles.load_history() if entries is None else entries)
        self.chosen = None
        self.restored = None
        self.table = QTableWidget(len(self.entries), len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(list(self.COLUMNS))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.itemDoubleClicked.connect(lambda _item: self.accept())
        for row, entry in enumerate(self.entries):
            values = (
                str(entry.get("timestamp", "")),
                str(entry.get("name", "")),
                str(entry.get("request", "") or entry.get("description", "")),
                str(len(entry.get("settings") or {})),
                str(entry.get("model", "")),
            )
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(value))
        self.status = QLabel(wordWrap=True)
        self.preview = QPlainTextEdit(readOnly=True)
        self.use_button = QPushButton("Use selected generation", enabled=False)
        self.use_button.clicked.connect(self.accept)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        row_layout = QHBoxLayout()
        row_layout.addWidget(self.use_button)
        row_layout.addStretch(1)
        row_layout.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            f"{len(self.entries)} saved generation(s), newest first. "
            "Select one to preview its settings."))
        layout.addWidget(self.table, 1)
        layout.addWidget(self.status)
        layout.addWidget(self.preview, 2)
        layout.addLayout(row_layout)
        if self.entries:
            self.table.selectRow(0)

    def selected_entry(self):
        row = self.table.currentRow()
        if 0 <= row < len(self.entries) and self.table.selectionModel().hasSelection():
            return self.entries[row]
        return None

    def _selection_changed(self):
        entry = self.selected_entry()
        self.chosen = entry
        if entry is None:
            self.use_button.setEnabled(False)
            self.restored = None
            return
        try:
            restored = ai_styles.restore_history_entry(entry)
        except (ValueError, TypeError) as error:
            self.status.setText(f"Could not restore this generation: {error}")
            self.use_button.setEnabled(False)
            self.restored = None
            return
        self.restored = restored
        self.preview.setPlainText(ai_styles.describe_result(restored)
                                  + f"\nModel: {entry.get('model', '')}")
        self.status.setText(
            f"{entry.get('name', 'AI style')} · {len(restored.get('settings', {}))} setting(s)")
        self.use_button.setEnabled(True)

    def selected_result(self):
        return self.restored
