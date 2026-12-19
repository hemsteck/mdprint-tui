"""Save and apply named references to style layers, imposition and a printer."""
import json
from contextlib import ExitStack
from dataclasses import asdict, dataclass, replace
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
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from .. import presets
from ..preset_scope import STYLE_MODULES, compose
from . import calibration
from .work import geometry_for

STORAGE_PREFIX = "print/recipes/"
RECIPE_PRESETS = (("output", "imposition"), ("format", "style"))
PRESET_LABELS = {"output": "Imposition preset", "format": "Style preset", "module": "Style module"}


@dataclass(frozen=True)
class PresetRef:
    """Keep the saved name for display when the preset cannot be resolved."""

    name: str
    identity: str = ""
    scope: str = ""

    @classmethod
    def selected(cls, name, catalog):
        name = name or ""
        if name not in catalog:
            return cls(name)
        preset = catalog[name]
        return cls(name, presets.identity(name, preset), presets.style_module(preset))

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

    def apply(self, job, preferences, locks, catalogs, *, trace=None):
        changes = []
        for kind, slot in RECIPE_PRESETS:
            reference = getattr(self, slot)
            name = reference.resolve(catalogs[kind])
            if not name:
                label = "style" if kind == "format" else "imposition"
                if reference.name:
                    raise ValueError(f"{label.capitalize()} preset “{reference.name}” is missing. Choose another preset.")
                raise ValueError(f"Choose an available {label} preset.")
            assignments = []
            job, change = compose(job, catalogs[kind][name], kind, locks, trace=assignments)
            if trace is not None:
                trace.extend((name, item) for item in assignments)
            changes.extend(change)
        modules = catalogs.get("module", {})
        for reference in self.modules:
            name = reference.resolve(modules)
            if not name:
                raise ValueError(f"Style module “{reference.name}” is missing. Remove or replace it.")
            assignments = []
            job, change = presets.compose_module(job, modules[name], locks, trace=assignments)
            if trace is not None:
                trace.extend((name, item) for item in assignments)
            changes.extend(change)
        job = calibration.apply_profile(job, preferences, self.printer)
        geometry_for(job)
        return job, changes


def _recipe_entries(preferences):
    for key in preferences.allKeys():
        if key.startswith(STORAGE_PREFIX):
            entry = json.loads(preferences.value(key, type=str))
            name = entry.pop("name")
            for kind in ("style", "imposition"):
                entry[kind] = PresetRef.read(entry[kind])
            entry["modules"] = tuple(PresetRef.read(value) for value in entry.get("modules", ()))
            yield key, name, Recipe(**entry)


def saved_recipes(preferences):
    return {name: recipe for _, name, recipe in _recipe_entries(preferences)}


def _recipe_key(name):
    return STORAGE_PREFIX + sha256(name.encode()).hexdigest()


def _save_recipes(preferences, updates):
    """Write the batch in one QSettings sync and retain existing storage keys."""
    keys = {name: key for key, name, _ in _recipe_entries(preferences)}
    encoded = {keys.get(name, _recipe_key(name)): json.dumps({"name": name, **asdict(recipe)}, ensure_ascii=False)
               for name, recipe in updates.items()}
    before = {key: preferences.value(key) for key in encoded}
    for key, value in encoded.items():
        preferences.setValue(key, value)
    preferences.sync()
    if preferences.status() != preferences.Status.NoError:
        for key, value in before.items():
            if value is None:
                preferences.remove(key)
            else:
                preferences.setValue(key, value)
        preferences.sync()
        raise OSError("Could not save recipes in desktop preferences.")


def _catalogs():
    result = {kind: presets.all_presets(kind) for kind, _ in RECIPE_PRESETS}
    result["module"] = {name: job for name, job in presets.all_presets().items() if presets.style_module(job)}
    return result


def _missing_key(kind, reference):
    return kind, reference.identity or f"name:{reference.name}"


def _missing_presets(saved, catalogs):
    missing = {}
    for name, recipe in sorted(saved.items(), key=lambda item: item[0].casefold()):
        slots = [(kind, getattr(recipe, slot)) for kind, slot in RECIPE_PRESETS]
        slots.extend(("module", ref) for ref in recipe.modules)
        for kind, reference in slots:
            if reference.name and not reference.resolve(catalogs[kind]):
                key = _missing_key(kind, reference)
                previous, affected = missing.setdefault(key, (reference, {}))
                affected[name] = recipe
                if reference.scope and not previous.scope:
                    missing[key] = reference, affected
    return missing


def _repair_recipe(recipe, key, replacement):
    def relink(kind, reference):
        return replacement if _missing_key(kind, reference) == key else reference

    return replace(recipe, style=relink("format", recipe.style),
                   imposition=relink("output", recipe.imposition),
                   modules=tuple(relink("module", ref) for ref in recipe.modules))


class RecipeRepairDialog(QDialog):
    def __init__(self, parent, missing, catalogs):
        super().__init__(parent)
        self.setWindowTitle("Repair print recipes")
        self.resize(490, 360)
        self.missing, self.catalogs = missing, catalogs
        self.selected = None
        self.reference = QComboBox()
        for key, (ref, affected) in missing.items():
            group = PRESET_LABELS[key[0]]
            if ref.scope:
                group = f"{STYLE_MODULES[ref.scope][0]} module" if ref.scope in STYLE_MODULES else group
            self.reference.addItem(f"{ref.name} · {group} ({len(affected)})", key)
        self.replacement = QComboBox()
        self.summary = QLabel(wordWrap=True)
        self.affected = QPlainTextEdit(readOnly=True)
        self.affected.setAccessibleName("Affected print recipes")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.repair = buttons.addButton("Repair recipes", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form = QFormLayout(self)
        form.addRow("Missing preset", self.reference)
        form.addRow("Replacement", self.replacement)
        form.addRow(self.summary)
        form.addRow("Affected recipes", self.affected)
        form.addRow(buttons)
        self.reference.currentIndexChanged.connect(self._select)
        self.replacement.currentIndexChanged.connect(self._enable_repair)
        self._select()

    def _select(self):
        key = tuple(self.reference.currentData())
        reference, affected = self.missing[key]
        self.affected.setPlainText("\n".join(affected))
        with QSignalBlocker(self.replacement):
            self.replacement.clear()
            self.replacement.addItem("Choose a replacement", "")
            for name, job in self.catalogs[key[0]].items():
                scope = presets.style_module(job)
                if not reference.scope or scope == reference.scope:
                    label = f"{name} · {STYLE_MODULES[scope][0]}" if scope else name
                    self.replacement.addItem(label, name)
        message = ""
        if self.replacement.count() == 1:
            message = "Create or import a compatible preset before repairing these recipes."
        elif key[0] == "module" and not reference.scope:
            message = "The original module’s scope is unavailable. Check the replacement’s scope before saving."
        self.summary.setText(message)
        self._enable_repair()

    def _enable_repair(self):
        self.repair.setEnabled(bool(self.replacement.currentData()))

    def accept(self):
        if self.repair.isEnabled():
            key = tuple(self.reference.currentData())
            self.selected = key, PresetRef.selected(self.replacement.currentData(), self.catalogs[key[0]])
            super().accept()


class RecipeDialog(QDialog):
    compare_requested = Signal()
    selection_changed = Signal()

    def __init__(self, parent, job, preferences, locks, applied, *, can_compare=False):
        super().__init__(parent)
        self.setWindowTitle("Print recipes")
        self.job, self.preferences, self.locks = job, preferences, locks
        self.catalogs = _catalogs()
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
        details = QPushButton("Show setting sources", checkable=True)
        self.trace = QPlainTextEdit(readOnly=True)
        self.trace.hide()
        self.trace.setMaximumHeight(150)
        details.toggled.connect(self.trace.setVisible)
        form.addRow(details)
        form.addRow(self.trace)
        form.addRow(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.save = buttons.addButton("Save recipe", QDialogButtonBox.ButtonRole.ActionRole)
        self.apply = buttons.addButton("Apply to job", QDialogButtonBox.ButtonRole.AcceptRole)
        self.compare = buttons.addButton("Compare proofs", QDialogButtonBox.ButtonRole.ActionRole)
        self.repair = QPushButton("Repair missing presets…")
        self.repair.setEnabled(bool(_missing_presets(self.saved, self.catalogs)))
        self.compare.setVisible(can_compare)
        self.save.clicked.connect(self._save)
        self.apply.clicked.connect(self.accept)
        self.compare.clicked.connect(self.compare_requested)
        self.repair.clicked.connect(self._repair)
        buttons.rejected.connect(self.reject)
        form.addRow(self.repair)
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
        self.loaded_recipe = self._recipe()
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
            trace = []
            self.trace.clear()
            job, changes = recipe.apply(self.job, self.preferences, self.locks, self.catalogs, trace=trace)
        except (OSError, ValueError, KeyError) as error:
            self.summary.setText(str(error))
            self.apply.setEnabled(False)
            self.proposed_job = None
            self.compare.setEnabled(False)
            return
        self.setting_sources = trace
        lines = []
        for name, item in trace:
            action = "pinned · skipped" if item.pinned else "applied"
            value = str(item.after) if item.before == item.after else f"{item.before} → {item.after}"
            lines.append(f"{item.key} · {name} · {action} · {value}")
        self.trace.setPlainText("\n".join(lines) or "No values changed.")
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
        self.preferences.sync()
        if name in saved_recipes(self.preferences) and name != self.pick.currentData():
            yes = QMessageBox.StandardButton.Yes
            if QMessageBox.question(self, "Replace print recipe?", f"Replace the saved recipe {name}?",
                                    defaultButton=QMessageBox.StandardButton.No) != yes:
                return
        try:
            _save_recipes(self.preferences, {name: recipe})
        except OSError as error:
            self.summary.setText(str(error))
            return
        self.saved[name] = recipe
        index = self.pick.findData(name)
        if index < 0:
            self.pick.addItem(name, name)
            index = self.pick.count() - 1
        self.pick.setCurrentIndex(index)
        self.loaded_recipe = recipe
        self.repair.setEnabled(bool(_missing_presets(self.saved, self.catalogs)))
        self.summary.setText(f"Saved {name}.")

    def _repair(self):
        self.preferences.sync()
        missing = _missing_presets(saved_recipes(self.preferences), self.catalogs)
        if not missing:
            self.status.setText("All saved recipe references are available.")
            self.repair.setEnabled(False)
            return
        dialog = RecipeRepairDialog(self, missing, self.catalogs)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            key, replacement = dialog.selected
        finally:
            dialog.deleteLater()

        self.preferences.sync()
        latest = saved_recipes(self.preferences)
        current_catalog = _catalogs()
        _, planned = missing[key]
        _, affected = _missing_presets(latest, current_catalog).get(key, (None, {}))
        catalog = current_catalog[key[0]]
        current_replacement = PresetRef.selected(replacement.resolve(catalog), catalog)
        if planned != affected or current_replacement != replacement:
            self.status.setText("The selected preset or recipes changed. Review the repair again.")
            return
        updates = {name: _repair_recipe(recipe, key, replacement) for name, recipe in affected.items()}
        try:
            _save_recipes(self.preferences, updates)
        except OSError as error:
            self.status.setText(str(error))
            return
        selected = self.pick.currentData()
        has_edits = self.name.text() != selected or self._recipe() != self.loaded_recipe
        self.saved.update(updates)
        if selected in updates and not has_edits:
            self._select()
        status = f"Repaired {len(updates)} {'recipe' if len(updates) == 1 else 'recipes'}."
        if selected in updates and has_edits:
            status += " Your unsaved edits are still open."
        self.status.setText(status)
        self.repair.setEnabled(bool(_missing_presets({**latest, **updates}, current_catalog)))

    def accept(self):
        recipe = self._recipe()
        try:
            self.updated_job, _ = recipe.apply(self.job, self.preferences, self.locks, self.catalogs)
        except (OSError, ValueError, KeyError):
            self._review()
            return
        self.applied_recipe = recipe
        super().accept()
