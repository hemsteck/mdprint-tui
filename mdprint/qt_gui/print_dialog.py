"""Review the file and printer parameters before submitting an imposed PDF."""
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtPrintSupport import QPrinterInfo
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
)

from .. import printout
from ..paper import paper as paper_lookup


class PrintConfirmation(QDialog):
    def __init__(self, parent, target, job):
        super().__init__(parent)
        self.setWindowTitle("Confirm print")
        available = printout.available()
        controlled_print = bool(available["sumatrapdf"] or available["lp"])
        self.printer = QComboBox(editable=True)
        self.printer.addItem("System default printer")
        self.printer.addItems(QPrinterInfo.availablePrinterNames())
        self.copies = QSpinBox(minimum=1, maximum=999)
        self.printer.setEnabled(controlled_print)
        self.copies.setEnabled(controlled_print)
        self.paper = QComboBox()
        self.paper.addItems([key for key in printout.PAPER_NAMES if key != "A4L"])
        self.paper.setCurrentText(printout.PAPER_NAMES[paper_lookup(job.sheet.paper).key].upper())
        sides = printout.job_sides(job)
        if sides != "one-sided" and job.calibration_printer and (job.calibration_x_mm or job.calibration_y_mm):
            self.printer.setCurrentText(job.calibration_printer)
        sided_label = {"one-sided": "Single-sided", "two-sided-short-edge": "Duplex · short edge",
                       "two-sided-long-edge": "Duplex · long edge"}[sides]
        form = QFormLayout()
        form.addRow("PDF", QLabel(Path(target).name))
        form.addRow("Printer", self.printer)
        form.addRow("Printer stock", self.paper)
        form.addRow("Copies", self.copies)
        form.addRow("Scaling", QLabel("100% actual size"))
        form.addRow("Sides", QLabel(sided_label))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        send = buttons.addButton("Print", QDialogButtonBox.ButtonRole.AcceptRole)
        open_pdf = buttons.addButton("Open PDF", QDialogButtonBox.ButtonRole.ActionRole)
        open_pdf.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(target).resolve()))))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        note = QLabel(wordWrap=True)
        layout.addWidget(note)
        layout.addWidget(buttons)
        try:
            media = printout.media_sizes(target)
            read_error = ""
        except (OSError, RuntimeError, ValueError) as error:
            media = []
            read_error = f"Could not verify the PDF size. {error}"

        if media:
            faces_per_sheet = 1 if sides == "one-sided" else 2
            sheets = (len(media) + faces_per_sheet - 1) // faces_per_sheet
            self.paper_use = QLabel()
            form.insertRow(4, "Paper use", self.paper_use)

            def update_paper_use():
                copies = self.copies.value()
                suffix = "sheet" if sheets * copies == 1 else "sheets"
                label = f"{sheets * copies} {suffix}"
                if copies > 1:
                    label += f" ({sheets} per copy)"
                self.paper_use.setText(label)

            self.copies.valueChanged.connect(update_paper_use)
            update_paper_use()

        def verify_stock():
            mismatch = printout.oversized_faces(media, self.paper.currentText())
            error = read_error or (mismatch[0][1] if mismatch else "")
            send.setEnabled(controlled_print and not error)
            guidance = ("" if controlled_print else
                        "Open the saved PDF and select the stock, sides and actual size in your print dialog.")
            note.setText(" ".join(text for text in (error, guidance) if text))
            note.setVisible(bool(error or guidance))

        self.paper.currentTextChanged.connect(verify_stock)
        verify_stock()

    def values(self):
        name = self.printer.currentText().strip()
        return (name if name and name != self.printer.itemText(0) else None,
                self.copies.value(), self.paper.currentText())
