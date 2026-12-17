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


def profile_key(printer):
    return "calibration/" + sha256(printer.encode()).hexdigest()


def profile_names(preferences):
    return {str(preferences.value(key)) for key in preferences.allKeys()
            if key.startswith("calibration/") and key.endswith("/name") and preferences.value(key)}


def profile_offsets(preferences, printer):
    key = profile_key(printer)
    return tuple(preferences.value(f"{key}/{axis}", 0.0, type=float) for axis in ("x", "y"))


def apply_profile(job, preferences, printer):
    x, y = profile_offsets(preferences, printer) if printer else (0.0, 0.0)
    return replace(job, calibration_printer=printer, calibration_x_mm=x, calibration_y_mm=y)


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
        self.printer.addItems(sorted(set(QPrinterInfo.availablePrinterNames()) | profile_names(preferences)))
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

    def _load_profile(self):
        x, y = profile_offsets(self.preferences, self.printer.currentText().strip())
        self.x.setValue(x)
        self.y.setValue(y)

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
        key = profile_key(printer)
        self.preferences.setValue(f"{key}/name", printer)
        self.preferences.setValue(f"{key}/x", self.x.value())
        self.preferences.setValue(f"{key}/y", self.y.value())
        return apply_profile(self.job, self.preferences, printer if self.apply_profile.isChecked() else "")


def applied_printer(job):
    if job.calibration_printer and sheet_duplex(job) and (job.calibration_x_mm or job.calibration_y_mm):
        return job.calibration_printer
    return ""
