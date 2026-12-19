"""Saved build and print history with reopenable proof PDFs."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .. import printlog


class HistoryDialog(QDialog):
    COLUMNS = ("Time", "Kind", "Document", "Summary", "Proof PDF")

    def __init__(self, parent=None, records=None):
        super().__init__(parent)
        self.setWindowTitle("Build and print history")
        self.resize(980, 560)
        self.records = list(reversed(records if records is not None else printlog.read()))
        self.records = [record for record in self.records if isinstance(record, dict)]
        self.status = QLabel(wordWrap=True)
        self.table = QTableWidget(len(self.records), len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(list(self.COLUMNS))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.itemDoubleClicked.connect(lambda _item: self.open_selected())
        for row_index, record in enumerate(self.records):
            kind = str(record.get("kind", ""))
            if kind == "print":
                document = Path(str(record.get("pdf", "") or "")).name
                summary = f"→ {record.get('printer', '?')} · {record.get('paper', '')}".strip()
            else:
                document = str(record.get("input", "") or "")
                summary = (f"{record.get('mode', '')}/{record.get('style', '')} · "
                           f"{record.get('logical_pages', 0)}p → {record.get('sheets', 0)}s"
                           f" · {record.get('engine', '')}")
            proof = str(record.get("pdf", "") or record.get("reader_pdf", "") or "")
            values = (str(record.get("timestamp", "")), kind, document, summary, proof)
            for column, value in enumerate(values):
                self.table.setItem(row_index, column, QTableWidgetItem(value))
        self.open_button = QPushButton("Open proof PDF", enabled=False)
        self.open_button.clicked.connect(self.open_selected)
        self.folder_button = QPushButton("Open PDF folder", enabled=False)
        self.folder_button.clicked.connect(self.open_folder)
        buttons = QHBoxLayout()
        buttons.addWidget(self.open_button)
        buttons.addWidget(self.folder_button)
        buttons.addStretch(1)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        buttons.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            f"{len(self.records)} saved build/print record(s), newest first. "
            "Select an entry to reopen its proof PDF.", wordWrap=True))
        layout.addWidget(self.table, 1)
        layout.addWidget(self.status)
        layout.addLayout(buttons)
        if self.records:
            self.table.selectRow(0)

    def selected_record(self):
        row = self.table.currentRow()
        if 0 <= row < len(self.records) and self.table.selectionModel().hasSelection():
            return self.records[row]
        return None

    def _selection_changed(self):
        record = self.selected_record()
        path = printlog.record_pdf(record) if record else None
        self.open_button.setEnabled(path is not None)
        self.folder_button.setEnabled(path is not None)
        if record is not None and path is None:
            self.status.setText("No existing proof PDF is linked to this history entry.")
        elif path is not None:
            self.status.setText(str(path))

    def open_selected(self):
        record = self.selected_record()
        if record is None:
            return None
        try:
            path = printlog.record_pdf(record)
            if path is None:
                raise FileNotFoundError("No existing proof PDF is linked to this history entry.")
        except FileNotFoundError as error:
            self.status.setText(str(error))
            return None
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        self.status.setText(f"Opened {path.name}")
        return path

    def open_folder(self):
        record = self.selected_record()
        if record is None:
            return None
        path = printlog.record_pdf(record)
        if path is None:
            self.status.setText("No existing proof PDF folder for this entry.")
            return None
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        self.status.setText(f"Opened {path.parent}")
        return path.parent
