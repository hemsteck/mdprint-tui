"""Store one duplex registration profile per printer and export a test sheet."""
from dataclasses import replace
from hashlib import sha256

import pymupdf as fitz
from PySide6.QtPrintSupport import QPrinterInfo
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QMessageBox,
)

from ..geometry import sheet_duplex
from ..paper import PT_PER_MM
from .work import geometry_for


def write_pattern(path, job):
    geom = geometry_for(job)
    width, height = geom.sheet_w_mm * PT_PER_MM, geom.sheet_h_mm * PT_PER_MM
    with fitz.open() as pdf:
        for side in ("Front", "Back"):
            page = pdf.new_page(width=width, height=height)
            for x in (24, width / 2, width - 24):
                for y in (56, height / 2, height - 24):
                    page.draw_line((x - 9, y), (x + 9, y), width=0.5)
                    page.draw_line((x, y - 9), (x, y + 9), width=0.5)
            page.insert_text((24, 21), side, fontsize=11)
            page.insert_textbox((24, 25, width - 24, 47),
                                "Print both sides at actual size. Compare the crosses through the sheet.",
                                fontsize=7)
            if side == "Back" and job.sheet.flip == "long" and job.mode in {"pages", "nup", "booklet"}:
                page.set_rotation(180)
        pdf.save(path)


class CalibrationDialog(QDialog):
    def __init__(self, parent, job, preferences):
        super().__init__(parent)
        self.setWindowTitle("Printer calibration")
        self.job, self.preferences = job, preferences
        self.printer = QComboBox(editable=True)
        self.printer.addItems(QPrinterInfo.availablePrinterNames())
        self.printer.setCurrentText(job.calibration_printer or QPrinterInfo.defaultPrinterName())
        self.x = QDoubleSpinBox(minimum=-10, maximum=10, singleStep=0.1, suffix=" mm")
        self.y = QDoubleSpinBox(minimum=-10, maximum=10, singleStep=0.1, suffix=" mm")
        self.apply_profile = QCheckBox("Use this profile in the current job", checked=True)
        self.printer.currentTextChanged.connect(self._load_profile)
        self._load_profile()
        layout = QFormLayout(self)
        layout.addRow("Printer", self.printer)
        layout.addRow("Move finished back right", self.x)
        layout.addRow("Move finished back down", self.y)
        layout.addRow(self.apply_profile)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.addButton("Save test sheet…", QDialogButtonBox.ButtonRole.ActionRole).clicked.connect(self._pattern)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def _key(self):
        name = self.printer.currentText().strip()
        return "calibration/" + sha256(name.encode()).hexdigest()

    def _load_profile(self):
        key = self._key()
        self.x.setValue(self.preferences.value(f"{key}/x", 0.0, type=float))
        self.y.setValue(self.preferences.value(f"{key}/y", 0.0, type=float))

    def _pattern(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save duplex test sheet", "duplex-test.pdf", "PDF (*.pdf)")
        if path:
            try:
                write_pattern(path, self.job)
            except (OSError, ValueError, RuntimeError) as error:
                QMessageBox.warning(self, "Could not save test sheet", str(error))

    def updated_job(self):
        printer = self.printer.currentText().strip()
        if not printer:
            raise ValueError("Choose or enter a printer name.")
        x, y = self.x.value(), self.y.value()
        self.preferences.setValue(f"{self._key()}/x", x)
        self.preferences.setValue(f"{self._key()}/y", y)
        if not self.apply_profile.isChecked():
            return replace(self.job, calibration_printer="", calibration_x_mm=0, calibration_y_mm=0)
        return replace(self.job, calibration_printer=printer, calibration_x_mm=x, calibration_y_mm=y)


def applied_printer(job):
    if job.calibration_printer and sheet_duplex(job) and (job.calibration_x_mm or job.calibration_y_mm):
        return job.calibration_printer
    return ""
