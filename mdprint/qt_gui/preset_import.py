"""Review the names and setting changes in an imported preset archive."""
import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .. import fields, presets
from ..preset_scope import STYLE_MODULES, entries, owner


class PresetImportDialog(QDialog):
    def __init__(self, parent, review):
        super().__init__(parent)
        self.setWindowTitle("Review preset import")
        self.resize(880, 610)
        self.review = review
        self.received = sorted(review.incoming, key=str.casefold)
        self.destinations = {}
        self.controls = []

        self.table = QTableWidget(len(self.received), 5)
        self.table.setHorizontalHeaderLabels(["Incoming preset", "Scope", "Status", "Action", "Name in library"])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setStretchLastSection(True)
        for row, name in enumerate(self.received):
            job = review.incoming[name]
            prior = review.existing.get(name)
            module = presets.style_module(job)
            scope = STYLE_MODULES[module][0] if module else {
                "format": "Style", "output": "Imposition", "both": "Combined",
            }[presets.kind_of(job=job)]
            blocked = review.conflict(name)
            status = blocked or ("Built-in name" if prior and presets.identity(name, prior).startswith("builtin:")
                                 else "Existing name" if prior else "New preset")
            for column, value in enumerate((name, scope, status)):
                self.table.setItem(row, column, QTableWidgetItem(value))
            action = QComboBox()
            action.setAccessibleName(f"Import action for {name}")
            action.addItem("Keep existing" if prior else "Skip", "skip")
            if not blocked:
                action.addItem("Replace" if prior else "Add", "original")
            action.addItem("Import under a new name", "copy")
            if not prior and not blocked:
                action.setCurrentIndex(1)
            destination = QLineEdit(name)
            destination.setAccessibleName(f"Destination name for {name}")
            destination.setReadOnly(True)
            self.controls.append((action, destination))
            self.table.setCellWidget(row, 3, action)
            self.table.setCellWidget(row, 4, destination)
            action.currentIndexChanged.connect(lambda _, row=row: self._action_changed(row))
            destination.textChanged.connect(self._validate)
        for column, width in enumerate((175, 118, 180, 185)):
            self.table.setColumnWidth(column, width)

        self.resources = QLabel(wordWrap=True)
        self.resources.setTextFormat(Qt.TextFormat.PlainText)
        self.details = QTableWidget(0, 3)
        self.details.setAccessibleName("Settings in the selected preset")
        self.details.setHorizontalHeaderLabels(["Changed setting", "Existing", "Incoming"])
        self.details.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.details.horizontalHeader().setStretchLastSection(True)
        self.details.setColumnWidth(0, 245)
        self.details.setColumnWidth(1, 260)
        self.status = QLabel(wordWrap=True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.apply = buttons.addButton("Import selected presets", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.resources)
        layout.addWidget(self.details, 1)
        if review.rejected:
            warnings = QPlainTextEdit(readOnly=True, maximumHeight=110)
            warnings.setAccessibleName("Skipped invalid presets")
            warnings.setPlainText("\n".join(f"{name} · {reason}" for name, reason in review.rejected))
            layout.addWidget(warnings)
        layout.addWidget(self.status)
        layout.addWidget(buttons)
        self.table.currentCellChanged.connect(self._show_changes)
        if self.received:
            self.table.setCurrentCell(0, 0)
        self._validate()

    def _action_changed(self, row):
        action, destination = self.controls[row]
        name = self.received[row]
        copy = action.currentData() == "copy"
        destination.setReadOnly(not copy)
        if copy and destination.text() == name:
            destination.setText(f"{name} (imported)")
        elif not copy:
            destination.setText(name)
        self._validate()

    def _validate(self):
        destinations = {}
        try:
            for source, (action, name) in zip(self.received, self.controls):
                selected = action.currentData()
                if selected != "skip":
                    target = name.text().strip() if selected == "copy" else source
                    if selected == "copy" and target == source:
                        raise ValueError(f"Enter a new name for “{source}”.")
                    destinations[source] = target
            self.review.validate(destinations)
        except ValueError as error:
            self.status.setText(str(error))
            self.apply.setEnabled(False)
            return
        self.destinations = destinations
        self.apply.setEnabled(bool(destinations))
        invalid = len(self.review.rejected)
        message = f"{len(destinations)} selected for import" if self.received else "No valid presets in this file"
        self.status.setText(message + (f" · {invalid} invalid" if invalid else ""))

    def _show_changes(self, row, *_):
        if row < 0:
            return
        name = self.received[row]
        jobs = self.review.existing.get(name), self.review.incoming[name]
        from .. import fonts, styles
        job = jobs[1]
        warnings = []
        if presets.kind_of(job=job) != "output":
            try:
                styles.get_style(job.effective_style_id())
            except (KeyError, OSError, ValueError) as error:
                warnings.append(str(error))
            for attr in ("body_font", "heading_font", "mono_font", "code_block_font"):
                note = fonts.missing_installed(getattr(job.content, attr, ""), label=attr)
                if note:
                    warnings.append(note)
        self.resources.setText("\n".join(warnings))
        self.resources.setVisible(bool(warnings))
        existing, incoming = (dict(entries(presets.as_blob(job))) if job else {} for job in jobs)
        keys = [key for key in sorted(existing.keys() | incoming.keys())
                if owner(key) != "job" and (key not in existing or key not in incoming
                                            or existing[key] != incoming[key])]
        self.details.setRowCount(max(1, len(keys)))
        self.details.clearContents()
        if not keys:
            self.details.setItem(0, 0, QTableWidgetItem("Settings match"))
        for row, key in enumerate(keys):
            field = fields.FIELDS_BY_KEY.get(key)
            values = [json.dumps(source[key], ensure_ascii=False) if key in source else "Not supplied"
                      for source in (existing, incoming)]
            for column, text in enumerate((field.label if field else key, *values)):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                self.details.setItem(row, column, item)

    def accept(self):
        self._validate()
        if self.apply.isEnabled():
            super().accept()
