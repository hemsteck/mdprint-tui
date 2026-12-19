"""Qt dialog showing a source-located Markdown feature report."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .. import dialects, mdreport


class MarkdownReportDialog(QDialog):
    COLUMNS = ("Feature", "Status", "Count", "Source lines", "Notes")

    def __init__(self, parent, source_path, job):
        super().__init__(parent)
        self.setWindowTitle("Markdown feature report")
        self.resize(920, 560)
        self.source_path = Path(source_path)
        self.source_text = self.source_path.read_text(encoding="utf-8")
        self.job = job
        self.rows = mdreport.scan(self.source_text, job, base_dir=self.source_path.parent)
        flavors = dialects.plan(
            getattr(job.content, "markdown_flavor", "auto"), self.source_text)
        self.header = QLabel(
            f"{self.source_path.name} · dialect {flavors['dialect']} "
            f"(detected {flavors['detected']}) · {len(self.rows)} feature(s). "
            "Double-click a row to open its first source line.", wordWrap=True)
        self.table = QTableWidget(len(self.rows), len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(list(self.COLUMNS))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.itemDoubleClicked.connect(self._open_line)
        for row_index, row in enumerate(self.rows):
            values = (row.feature, row.status, str(row.count), row.line_text(), row.note)
            for column, value in enumerate(values):
                self.table.setItem(row_index, column, QTableWidgetItem(value))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.header)
        layout.addWidget(self.table, 1)
        layout.addWidget(buttons)

    def _open_line(self, item):
        row = item.row()
        if row < 0 or row >= len(self.rows) or not self.rows[row].lines:
            return
        show_source_line(self, self.source_path, self.rows[row].lines[0])


def show_source_line(parent, path: Path, line_number: int):
    """Read-only source viewer with one 1-based line highlighted."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    dialog = QDialog(parent)
    dialog.setWindowTitle(f"{path.name} · line {line_number}")
    dialog.resize(780, 520)
    edit = QPlainTextEdit(text, readOnly=True)
    edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    cursor = edit.textCursor()
    block = edit.document().findBlockByNumber(max(0, line_number - 1))
    if block.isValid():
        cursor.setPosition(block.position())
        cursor.movePosition(cursor.MoveOperation.EndOfBlock, cursor.MoveMode.KeepAnchor)
        edit.setTextCursor(cursor)
        edit.centerCursor()
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(f"Markdown line {line_number}"))
    layout.addWidget(edit, 1)
    layout.addWidget(buttons)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()
