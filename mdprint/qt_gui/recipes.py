"""Save and apply named references to a style, an imposition and a printer."""
import json
from dataclasses import asdict, dataclass
from hashlib import sha256

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtPrintSupport import QPrinterInfo
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
)

from .. import presets
from ..preset_scope import compose
from . import calibration
from .work import geometry_for

STORAGE_PREFIX = "print/recipes/"


@dataclass(frozen=True)
class Recipe:
    style: str
    imposition: str
    printer: str

    def apply(self, job, preferences, locks, catalogs):
        changes = []
        for kind, name in (("output", self.imposition), ("format", self.style)):
            if name not in catalogs[kind]:
                label = "style" if kind == "format" else "imposition"
                raise ValueError(f"Choose an available {label} preset.")
            job, change = compose(job, catalogs[kind][name], kind, locks)
            changes.extend(change)
        job = calibration.apply_profile(job, preferences, self.printer)
        geometry_for(job)
        return job, changes


def saved_recipes(preferences):
    recipes = {}
    for key in preferences.allKeys():
        if key.startswith(STORAGE_PREFIX):
            entry = json.loads(preferences.value(key, type=str))
            name = entry.pop("name")
            recipes[name] = Recipe(**entry)
    return recipes


class RecipeDialog(QDialog):
    def __init__(self, parent, job, preferences, locks, applied):
        super().__init__(parent)
        self.setWindowTitle("Print recipes")
        self.job, self.preferences, self.locks = job, preferences, locks
        self.catalogs = {kind: presets.all_presets(kind) for kind in ("format", "output")}
        self.saved = saved_recipes(preferences)
        self.updated_job = None
        self.applied_recipe = None

        self.pick = QComboBox()
        self.pick.addItem("New recipe", "")
        for name in sorted(self.saved, key=str.casefold):
            self.pick.addItem(name, name)
        self.name = QLineEdit(placeholderText="Recipe name")
        self.style = QComboBox()
        self.style.addItems(list(self.catalogs["format"]))
        self.imposition = QComboBox()
        self.imposition.addItems(list(self.catalogs["output"]))
        self.printer = QComboBox(editable=True)
        self.printer.addItem("System default printer", "")
        names = set(QPrinterInfo.availablePrinterNames()) | calibration.profile_names(preferences)
        for name in sorted(names):
            self.printer.addItem(name, name)
        self.summary = QLabel(wordWrap=True)
        self.summary.setTextFormat(Qt.TextFormat.PlainText)

        form = QFormLayout(self)
        for label, widget in (("Saved recipe", self.pick), ("Name", self.name),
                              ("Style preset", self.style), ("Imposition preset", self.imposition),
                              ("Printer profile", self.printer)):
            form.addRow(label, widget)
        form.addRow(self.summary)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.save = buttons.addButton("Save recipe", QDialogButtonBox.ButtonRole.ActionRole)
        self.apply = buttons.addButton("Apply to job", QDialogButtonBox.ButtonRole.AcceptRole)
        self.save.clicked.connect(self._save)
        self.apply.clicked.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

        self.defaults = Recipe(applied.get("format", ""), applied.get("output", ""), job.calibration_printer)
        self.pick.currentIndexChanged.connect(self._select)
        for signal in (self.name.textChanged, self.style.currentTextChanged, self.imposition.currentTextChanged,
                       self.printer.currentTextChanged):
            signal.connect(self._review)
        self._select()

    def _select(self):
        name = self.pick.currentData()
        recipe = self.saved[name] if name else self.defaults
        with QSignalBlocker(self.name), QSignalBlocker(self.style), QSignalBlocker(self.imposition), QSignalBlocker(self.printer):
            self.name.setText(name)
            for box, key, value in ((self.style, "format", recipe.style),
                                    (self.imposition, "output", recipe.imposition)):
                box.clear()
                box.addItem("Choose a preset", "")
                for label in self.catalogs[key]:
                    box.addItem(label, label)
                index = box.findData(value)
                if value and index < 0:
                    box.addItem(f"{value} (missing)", value)
                    index = box.count() - 1
                box.setCurrentIndex(max(0, index))
            self.printer.setCurrentIndex(0)
            if recipe.printer:
                self.printer.setCurrentText(recipe.printer)
        self._review()

    def _recipe(self):
        printer = self.printer.currentText().strip()
        if printer == self.printer.itemText(0):
            printer = ""
        return Recipe(self.style.currentData(), self.imposition.currentData(), printer)

    def _review(self):
        recipe = self._recipe()
        references_exist = (recipe.style in self.catalogs["format"] and
                            recipe.imposition in self.catalogs["output"])
        self.save.setEnabled(references_exist and bool(self.name.text().strip()))
        try:
            job, changes = recipe.apply(self.job, self.preferences, self.locks, self.catalogs)
        except (OSError, ValueError, KeyError) as error:
            self.summary.setText(str(error))
            self.apply.setEnabled(False)
            return
        pinned = sum(change.pinned for change in changes)
        self.summary.setText(f"{len(changes) - pinned} preset changes · {pinned} pinned\n"
                             f"{recipe.printer or 'System default printer'} · "
                             f"back offsets {job.calibration_x_mm:g}, {job.calibration_y_mm:g} mm")
        self.apply.setEnabled(True)

    def _save(self):
        name = self.name.text().strip()
        if not name or not self.save.isEnabled():
            return
        recipe = self._recipe()
        key = STORAGE_PREFIX + sha256(name.encode()).hexdigest()
        if self.preferences.contains(key) and name != self.pick.currentData():
            yes = QMessageBox.StandardButton.Yes
            if QMessageBox.question(self, "Replace print recipe?", f"Replace the saved recipe {name}?",
                                    defaultButton=QMessageBox.StandardButton.No) != yes:
                return
        encoded = json.dumps({"name": name, **asdict(recipe)}, ensure_ascii=False)
        self.preferences.setValue(key, encoded)
        self.preferences.sync()
        if self.preferences.status() != self.preferences.Status.NoError:
            self.summary.setText("Could not save this recipe in desktop preferences.")
            return
        self.saved[name] = recipe
        index = self.pick.findData(name)
        if index < 0:
            self.pick.addItem(name, name)
            index = self.pick.count() - 1
        self.pick.setCurrentIndex(index)
        self.summary.setText(f"Saved {name}.")

    def accept(self):
        recipe = self._recipe()
        try:
            self.updated_job, _ = recipe.apply(self.job, self.preferences, self.locks, self.catalogs)
        except (OSError, ValueError, KeyError):
            self._review()
            return
        self.applied_recipe = recipe
        super().accept()
