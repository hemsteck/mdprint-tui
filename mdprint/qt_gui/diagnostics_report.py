"""Qt dialog for previewing, copying and saving a redacted diagnostics report."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from .. import diagnostics


def default_redaction_terms(job=None) -> str:
    terms = []
    try:
        from PySide6.QtPrintSupport import QPrinterInfo
        printer = QPrinterInfo.defaultPrinterName()
        if printer:
            terms.append(printer)
    except Exception:
        pass
    try:
        printer = str(getattr(job, "calibration_printer", "") or "").strip()
        if printer and printer not in terms:
            terms.append(printer)
    except Exception:
        pass
    return ", ".join(terms)


class DiagnosticsReportDialog(QDialog):
    """Preview and copy the exact redacted report; nothing is sent automatically."""

    def __init__(self, job=None, parent=None):
        super().__init__(parent)
        self.job = job
        self.setWindowTitle("Diagnostics report")
        self.resize(820, 620)
        self.redact = QCheckBox("Redact home/temp/drive paths and sensitive terms", checked=True)
        self.include_job = QCheckBox("Include job summary and validation findings", checked=job is not None)
        self.include_cache = QCheckBox("Include cache size summary")
        self.as_json = QCheckBox("JSON instead of human-readable text")
        self.terms = QLineEdit(default_redaction_terms(job))
        self.terms.setPlaceholderText("Comma-separated extra terms (e.g. printer names)")
        self.terms.setAccessibleName("Extra redaction terms")
        self.preview = QPlainTextEdit(readOnly=True)
        self.preview.setAccessibleName("Diagnostics report preview")
        self.status = QLabel(wordWrap=True)
        self.copy_button = QPushButton("Copy report")
        self.copy_button.clicked.connect(self.copy_report)
        self.save_button = QPushButton("Save report…")
        self.save_button.clicked.connect(self.save_report)
        self.refresh_button = QPushButton("Refresh preview")
        self.refresh_button.clicked.connect(self.refresh)
        row = QHBoxLayout()
        row.addWidget(self.copy_button)
        row.addWidget(self.save_button)
        row.addWidget(self.refresh_button)
        row.addStretch(1)
        form = QFormLayout()
        form.addRow(self.redact)
        form.addRow(self.include_job)
        form.addRow(self.include_cache)
        form.addRow(self.as_json)
        form.addRow("Extra terms", self.terms)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Preview exactly what will be copied or saved. Review it before sharing; "
            "the preview is never sent automatically.", wordWrap=True))
        layout.addLayout(form)
        layout.addWidget(QLabel("Report preview"))
        layout.addWidget(self.preview, 1)
        layout.addWidget(self.status)
        layout.addLayout(row)
        layout.addWidget(close)
        for box in (self.redact, self.include_job, self.include_cache, self.as_json):
            box.toggled.connect(self.refresh)
        self.terms.editingFinished.connect(self.refresh)
        self.refresh()

    def term_list(self) -> list[str]:
        return [item.strip() for item in self.terms.text().split(",") if item.strip()]

    def report_data(self) -> dict:
        job = self.job if self.include_job.isChecked() else None
        return diagnostics.build_report(
            job, redact=self.redact.isChecked(), extra_terms=self.term_list(),
            with_cache=self.include_cache.isChecked())

    def report_text(self) -> str:
        report = self.report_data()
        if self.as_json.isChecked():
            return json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        return diagnostics.format_report(report) + "\n"

    def refresh(self):
        try:
            text = self.report_text()
        except Exception as error:  # keep the dialog usable on a broken install
            text = f"Could not build diagnostics report: {type(error).__name__}: {error}\n"
        self.preview.setPlainText(text)
        self.status.setText(f"{len(text):,} characters in preview.")
        return text

    def copy_report(self) -> str:
        text = self.refresh()
        QApplication.clipboard().setText(text)
        self.status.setText("Diagnostics report copied to the clipboard.")
        return text

    def save_report(self, path: str | Path | None = None) -> Path | None:
        if path is None:
            target, _filter = QFileDialog.getSaveFileName(
                self, "Save diagnostics report", "mdprint-diagnostics.txt",
                "Text files (*.txt);;JSON files (*.json);;All files (*)")
            if not target:
                return None
            path = target
        target = Path(path).expanduser()
        target.write_text(self.refresh(), encoding="utf-8")
        self.status.setText(f"Saved diagnostics report: {target.name}")
        return target


def show_diagnostics_report(self) -> None:
    """Window action: open the previewable/copyable diagnostics report."""
    dialog = DiagnosticsReportDialog(getattr(self, "job", None), self)
    dialog.exec()
    dialog.setParent(None)
    dialog.deleteLater()
