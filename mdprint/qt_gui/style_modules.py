"""Save and preview independent groups of style settings."""
from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .. import fields, presets
from ..preset_scope import STYLE_MODULES
from .work import geometry_for


class StyleModules(QDialog):
    compare_requested = Signal()
    selection_changed = Signal()

    def __init__(self, parent, job, locks, *, can_compare=False, preset_name=""):
        super().__init__(parent)
        self.setWindowTitle("Modular style presets")
        self.resize(690, 480)
        self.job, self.locks = job, locks
        self.updated_job = None

        self.scope = QComboBox()
        for key, (label, _) in STYLE_MODULES.items():
            self.scope.addItem(label, key)
        self.preset = QComboBox()
        self.status = QLabel(wordWrap=True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.preview = QTableWidget(0, 4)
        self.preview.setHorizontalHeaderLabels(["Setting", "Current", "Preset", "Source after applying"])
        self.preview.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.preview.horizontalHeader().setStretchLastSection(True)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.apply = self.buttons.addButton("Apply module", QDialogButtonBox.ButtonRole.AcceptRole)
        self.compare = self.buttons.addButton("Compare proofs", QDialogButtonBox.ButtonRole.ActionRole)
        self.compare.setVisible(can_compare)
        self.export = self.buttons.addButton("Export module…", QDialogButtonBox.ButtonRole.ActionRole)
        self.export.clicked.connect(self._export)
        save = self.buttons.addButton("Save current module…", QDialogButtonBox.ButtonRole.ActionRole)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.compare.clicked.connect(self.compare_requested)
        save.clicked.connect(self._save)

        form = QFormLayout()
        form.addRow("Scope", self.scope)
        form.addRow("Preset", self.preset)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.status)
        layout.addWidget(self.preview, 1)
        layout.addWidget(self.buttons)
        self.scope.currentIndexChanged.connect(self._reload)
        self.preset.currentIndexChanged.connect(self._review)
        self._reload()
        if preset_name:
            recipe = presets.all_presets().get(preset_name)
            module = presets.style_module(recipe) if recipe is not None else ""
            scope_index = self.scope.findData(module)
            if scope_index >= 0:
                self.scope.setCurrentIndex(scope_index)
                self._reload()
            preset_index = self.preset.findText(preset_name)
            if preset_index >= 0:
                self.preset.setCurrentIndex(preset_index)
                self._review()

    def _reload(self, *_):
        with QSignalBlocker(self.preset):
            self.preset.clear()
            self.preset.addItem("Select a module preset", None)
            for name, recipe in presets.all_presets().items():
                if presets.style_module(recipe) == self.scope.currentData():
                    self.preset.addItem(name, recipe)
        self._review()

    def _review(self):
        self.selection_changed.emit()
        recipe = self.preset.currentData()
        self.updated_job = None
        self.export.setEnabled(recipe is not None)
        self.apply.setEnabled(False)
        self.compare.setEnabled(False)
        self.preview.setRowCount(0)
        if recipe is None:
            self.status.setText("Select a preset to review its changes, or save the current settings for this scope.")
            return
        candidate, changes = presets.compose_module(self.job, recipe, self.locks)
        self.preview.setRowCount(len(changes))
        for row, change in enumerate(changes):
            field = fields.FIELDS_BY_KEY.get(change.key)
            cells = (field.label if field else change.key, change.before, change.after,
                     "Pinned current value" if change.pinned else self.preset.currentText())
            for column, value in enumerate(cells):
                self.preview.setItem(row, column, QTableWidgetItem("Default" if value is None else str(value)))
        try:
            geometry_for(candidate)
        except (ValueError, KeyError, OSError, RuntimeError) as error:
            self.status.setText(str(error))
            return
        count = sum(not change.pinned for change in changes)
        self.status.setText(f"{count} changes · {len(changes) - count} pinned")
        self.updated_job = candidate
        self.apply.setEnabled(bool(count))
        self.compare.setEnabled(bool(count))

    def _export(self):
        name = self.preset.currentText()
        path, _ = QFileDialog.getSaveFileName(self, "Export module", "module.json", "Preset (*.json)")
        if path:
            try:
                presets.export_presets(path, [name])
                self.status.setText(f"Exported {name}")
            except (KeyError, ValueError, OSError) as error:
                self.status.setText(str(error))

    def _save(self):
        name, accepted = QInputDialog.getText(self, "Save style module", "Name")
        name = name.strip()
        if not accepted or not name:
            return
        if name in presets.all_presets():
            yes = QMessageBox.StandardButton.Yes
            if QMessageBox.question(self, "Replace preset?", f"Save over “{name}”?",
                                    defaultButton=QMessageBox.StandardButton.No) != yes:
                return
        try:
            presets.save_preset(name, self.job, "format", module=self.scope.currentData())
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Could not save module", str(error))
            return
        self._reload()
        self.preset.setCurrentText(name)
