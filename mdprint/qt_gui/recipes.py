"""Save and apply named references to style layers, imposition and a printer."""
import json
from contextlib import ExitStack
from dataclasses import asdict, dataclass
from hashlib import sha256

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtPrintSupport import QPrinterInfo
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from .. import presets
from ..preset_scope import STYLE_MODULES, compose
from . import calibration
from .work import geometry_for

STORAGE_PREFIX = "print/recipes/"


@dataclass(frozen=True)
class PresetRef:
    """Keep the saved name for display when the preset cannot be resolved."""

    name: str
    identity: str = ""

    @classmethod
    def selected(cls, name, catalog):
        name = name or ""
        return cls(name, presets.identity(name, catalog[name])) if name in catalog else cls(name)

    @classmethod
    def read(cls, value):
        return cls(value) if isinstance(value, str) else cls(**value)

    def resolve(self, catalog):
        if self.identity.startswith("builtin:"):
            name = self.identity.removeprefix("builtin:")
            return name if name in catalog else ""
        identity = self.identity or presets.legacy_identity(self.name)
        if self.name in catalog and presets.identity(self.name, catalog[self.name]) == identity:
            return self.name
        name = next((name for name, job in catalog.items() if presets.identity(name, job) == identity), "")
        if name or self.identity:
            return name
        # Older recipes contain only a display name.
        return self.name if self.name in catalog else ""


@dataclass(frozen=True)
class Recipe:
    style: PresetRef
    imposition: PresetRef
    printer: str
    modules: tuple[PresetRef, ...] = ()

    def apply(self, job, preferences, locks, catalogs):
        changes = []
        for kind, reference in (("output", self.imposition), ("format", self.style)):
            name = reference.resolve(catalogs[kind])
            if not name:
                label = "style" if kind == "format" else "imposition"
                if reference.name:
                    raise ValueError(f"{label.capitalize()} preset “{reference.name}” is missing. Choose another preset.")
                raise ValueError(f"Choose an available {label} preset.")
            job, change = compose(job, catalogs[kind][name], kind, locks)
            changes.extend(change)
        modules = catalogs.get("module", {})
        for reference in self.modules:
            name = reference.resolve(modules)
            if not name:
                raise ValueError(f"Style module “{reference.name}” is missing. Remove or replace it.")
            job, change = presets.compose_module(job, modules[name], locks)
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
            for kind in ("style", "imposition"):
                entry[kind] = PresetRef.read(entry[kind])
            entry["modules"] = tuple(PresetRef.read(value) for value in entry.get("modules", ()))
            recipes[name] = Recipe(**entry)
    return recipes


class RecipeDialog(QDialog):
    compare_requested = Signal()
    selection_changed = Signal()

    def __init__(self, parent, job, preferences, locks, applied, *, can_compare=False):
        super().__init__(parent)
        self.setWindowTitle("Print recipes")
        self.job, self.preferences, self.locks = job, preferences, locks
        self.catalogs = {kind: presets.all_presets(kind) for kind in ("format", "output")}
        self.catalogs["module"] = {name: job for name, job in presets.all_presets().items()
                                   if presets.style_module(job)}
        self.saved = saved_recipes(preferences)
        self.updated_job = None
        self.applied_recipe = None
        self.proposed_job = None
        self.reviewed_recipe = None

        self.pick = QComboBox()
        self.pick.addItem("New recipe", "")
        for name in sorted(self.saved, key=str.casefold):
            self.pick.addItem(name, name)
        self.name = QLineEdit(placeholderText="Recipe name")
        self.style = QComboBox()
        self.style.addItems(list(self.catalogs["format"]))
        self.imposition = QComboBox()
        self.imposition.addItems(list(self.catalogs["output"]))
        self.module_choice = QComboBox()
        self.module_choice.setAccessibleName("Available style modules")
        for name, module in self.catalogs["module"].items():
            self.module_choice.addItem(f"{name} · {STYLE_MODULES[presets.style_module(module)][0]}", name)
        self.modules = QListWidget()
        self.modules.setAccessibleName("Style modules in application order")
        self.modules.setMaximumHeight(110)
        self.add_module = QPushButton("Add")
        self.remove_module = QPushButton("Remove")
        self.module_up = QPushButton("Move up")
        self.module_down = QPushButton("Move down")
        choose_module = QHBoxLayout()
        choose_module.addWidget(self.module_choice, 1)
        choose_module.addWidget(self.add_module)
        order_modules = QHBoxLayout()
        for button in (self.module_up, self.module_down, self.remove_module):
            order_modules.addWidget(button)
        stack = QVBoxLayout()
        stack.addLayout(choose_module)
        stack.addWidget(self.modules)
        stack.addLayout(order_modules)
        self.printer = QComboBox(editable=True)
        self.printer.addItem("System default printer", "")
        names = set(QPrinterInfo.availablePrinterNames()) | calibration.profile_names(preferences)
        for name in sorted(names):
            self.printer.addItem(name, name)
        self.summary = QLabel(wordWrap=True)
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.status = QLabel(wordWrap=True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)

        form = QFormLayout(self)
        for label, widget in (("Saved recipe", self.pick), ("Name", self.name),
                              ("Style preset", self.style)):
            form.addRow(label, widget)
        form.addRow("Style module order", stack)
        form.addRow("Imposition preset", self.imposition)
        form.addRow("Printer profile", self.printer)
        form.addRow(self.summary)
        form.addRow(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.save = buttons.addButton("Save recipe", QDialogButtonBox.ButtonRole.ActionRole)
        self.apply = buttons.addButton("Apply to job", QDialogButtonBox.ButtonRole.AcceptRole)
        self.compare = buttons.addButton("Compare proofs", QDialogButtonBox.ButtonRole.ActionRole)
        self.compare.setVisible(can_compare)
        self.save.clicked.connect(self._save)
        self.apply.clicked.connect(self.accept)
        self.compare.clicked.connect(self.compare_requested)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

        self.defaults = Recipe(
            PresetRef.selected(applied.get("format", ""), self.catalogs["format"]),
            PresetRef.selected(applied.get("output", ""), self.catalogs["output"]),
            job.calibration_printer,
        )
        self.pick.currentIndexChanged.connect(self._select)
        self.module_choice.currentIndexChanged.connect(self._review)
        self.modules.currentRowChanged.connect(self._review)
        self.add_module.clicked.connect(self._add_module)
        self.remove_module.clicked.connect(self._remove_module)
        self.module_up.clicked.connect(lambda: self._move_module(-1))
        self.module_down.clicked.connect(lambda: self._move_module(1))
        for signal in (self.name.textChanged, self.style.currentTextChanged, self.imposition.currentTextChanged,
                       self.printer.currentTextChanged):
            signal.connect(self._review)
        self._select()

    def _select(self):
        name = self.pick.currentData()
        recipe = self.saved[name] if name else self.defaults
        controls = (self.name, self.style, self.imposition, self.printer, self.modules)
        with ExitStack() as stack:
            for control in controls:
                stack.enter_context(QSignalBlocker(control))
            self.name.setText(name)
            for box, key, reference in ((self.style, "format", recipe.style),
                                        (self.imposition, "output", recipe.imposition)):
                box.clear()
                box.addItem("Choose a preset", "")
                catalog = self.catalogs[key]
                for label in catalog:
                    box.addItem(label, label)
                index = box.findData(reference.resolve(catalog))
                if reference.name and index == 0:
                    box.addItem(f"{reference.name} (missing)", reference)
                    index = box.count() - 1
                box.setCurrentIndex(max(0, index))
            self.printer.setCurrentIndex(0)
            if recipe.printer:
                self.printer.setCurrentText(recipe.printer)
            self.modules.clear()
            for module in recipe.modules:
                self.modules.addItem(self._module_item(module))
        self._review()

    def _module_item(self, reference):
        catalog = self.catalogs["module"]
        name = reference.resolve(catalog)
        label = name or f"{reference.name} (missing)"
        item = QListWidgetItem(label)
        item.setData(Qt.ItemDataRole.UserRole, PresetRef.selected(name, catalog) if name else reference)
        return item

    def _add_module(self):
        name = self.module_choice.currentData()
        catalog = self.catalogs["module"]
        reference = PresetRef.selected(name, catalog)
        if name and reference not in self._recipe().modules:
            self.modules.addItem(self._module_item(reference))
            self.modules.setCurrentRow(self.modules.count() - 1)

    def _remove_module(self):
        self.modules.takeItem(self.modules.currentRow())
        self._review()

    def _move_module(self, offset):
        row = self.modules.currentRow()
        target = row + offset
        if row >= 0 and 0 <= target < self.modules.count():
            with QSignalBlocker(self.modules):
                self.modules.insertItem(target, self.modules.takeItem(row))
                self.modules.setCurrentRow(target)
            self._review()

    def _recipe(self):
        printer = self.printer.currentText().strip()
        if printer == self.printer.itemText(0):
            printer = ""
        modules = tuple(self.modules.item(row).data(Qt.ItemDataRole.UserRole)
                        for row in range(self.modules.count()))
        style, imposition = (value if isinstance(value, PresetRef) else PresetRef.selected(value, self.catalogs[key])
                             for value, key in ((self.style.currentData(), "format"),
                                                (self.imposition.currentData(), "output")))
        return Recipe(style, imposition, printer, modules)

    def _review(self):
        recipe = self._recipe()
        changed = recipe != self.reviewed_recipe
        if changed:
            self.reviewed_recipe = recipe
            self.selection_changed.emit()
            self.status.clear()
        row = self.modules.currentRow()
        choice = self.module_choice.currentData()
        self.add_module.setEnabled(bool(choice) and PresetRef.selected(choice, self.catalogs["module"]) not in recipe.modules)
        self.remove_module.setEnabled(row >= 0)
        self.module_up.setEnabled(row > 0)
        self.module_down.setEnabled(0 <= row < len(recipe.modules) - 1)
        references_exist = (bool(recipe.style.resolve(self.catalogs["format"])) and
                            bool(recipe.imposition.resolve(self.catalogs["output"])) and
                            all(ref.resolve(self.catalogs["module"]) for ref in recipe.modules))
        self.save.setEnabled(references_exist and bool(self.name.text().strip()))
        try:
            job, changes = recipe.apply(self.job, self.preferences, self.locks, self.catalogs)
        except (OSError, ValueError, KeyError) as error:
            self.summary.setText(str(error))
            self.apply.setEnabled(False)
            self.proposed_job = None
            self.compare.setEnabled(False)
            return
        pinned = sum(change.pinned for change in changes)
        self.summary.setText(f"{len(changes) - pinned} preset changes · {pinned} pinned\n"
                             f"{recipe.printer or 'System default printer'} · "
                             f"back offsets {job.calibration_x_mm:g}, {job.calibration_y_mm:g} mm")
        self.apply.setEnabled(True)
        if changed or self.proposed_job is None:
            self.compare.setEnabled(True)
        self.proposed_job = job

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
