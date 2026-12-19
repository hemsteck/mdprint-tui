"""Renderer evidence and actual PDF font usage."""
from types import SimpleNamespace

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ..fields import FIELDS
from ..setting_info import support_level


class Capabilities(QDialog):
    def __init__(self, parent, job, result):
        super().__init__(parent)
        self.setWindowTitle("Renderer support and PDF fonts")
        self.resize(990, 680)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Selected renderer · {job.renderer}    PDF tested indicates a representative fixture."))
        search = QLineEdit(placeholderText="Find a setting or support level")
        layout.addWidget(search)
        engines = ("vivliostyle", "chromium", "weasyprint")
        rows = [*FIELDS, SimpleNamespace(key="css.module_css", label="Module CSS", group="format")]
        table = QTableWidget(len(rows), 4)
        table.setHorizontalHeaderLabels(["Setting", "Vivliostyle", "Chromium", "WeasyPrint"])
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for i, field in enumerate(rows):
            for j, value in enumerate([field.label, *(support_level(engine, field) for engine in engines)]):
                item = QTableWidgetItem(value)
                item.setToolTip(f"{field.key} · {value}")
                table.setItem(i, j, item)
        table.setWordWrap(True)
        for column in range(4):
            table.setColumnWidth(column, 225)
        table.resizeRowsToContents()

        def filter_rows(text):
            for i, field in enumerate(rows):
                table.setRowHidden(i, all(text.casefold() not in table.item(i, j).toolTip().casefold()
                                          for j in range(4)))
        search.textChanged.connect(filter_rows)
        layout.addWidget(table, 1)
        lines = [f"Requested {key} · {getattr(job.content, key) or 'style default'}"
                 for key in ("body_font", "heading_font", "mono_font", "code_block_font")]
        if result and result.proof_report:
            lines.append(f"PDF engine · {result.engine}")
            lines.extend(result.font_notes)
            for face in result.proof_report.faces:
                status = "embedded" if face.embedded else "unembedded"
                lines.append(f"{face.name} · {status} · {face.asked_by or 'unattributed face'} · pages {face.pages}")
        else:
            lines.append("Build a PDF to check the actual fonts and embedding.")
        fonts = QPlainTextEdit("\n".join(lines), readOnly=True)
        fonts.setMaximumHeight(155)
        layout.addWidget(fonts)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout.addWidget(close)
