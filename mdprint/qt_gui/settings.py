"""Generate searchable Qt settings from the shared field table."""
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QCompleter,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import cssbuild, fields, geometry, presets
from ..preset_scope import compose
from ..setting_info import explain, renderer_note
from ..spec import MODES, Job
from ..styles import get_style, load_styles
from ..validation import parse_entry
from .css_workspace import CssWorkspace
from .variables_panel import VariablesPanel

GROUPS = {"output": "Imposition", "format": "Style", "job": "Output"}
#: Sidebar tabs: title, field groups, field sections (empty = custom page).
SIDEBAR_TABS = (
    ("Imposition", ("output",), ("Sheet",)),
    ("Output", ("job",), ("Output",)),
    ("Type", ("format",), ("Body text", "Headings", "Paragraphs")),
    ("Page", ("format",), ("Layout", "Scaling")),
    ("Blocks", ("format",), ("Lists", "Code", "Tables", "Quotes & figures")),
    ("Style", ("format",), ("Style", "Colour")),
    ("Document", ("format",), ("Document", "CSS")),
    ("Variables", ("format",), ()),
)
TAB_GROUP = {"Imposition": "output", "Output": "job"}


COMMON = frozenset("""
mode sheet.paper sheet.orientation sheet.pages_per_sheet sheet.duplex sheet.flip sheet.gap_mm
sheet.trim_width_mm sheet.trim_height_mm sheet.fit
sheet.guides sheet.bleed_mm sheet.crop_marks content.columns content.body_size_pt
content.margin_mm css.style_id content.leading content.wide_table_flow sheet.page_numbers sheet.running_head
output_dir renderer combine name_suffix sheet.reader_pdf
""".split())
MODE_SETTINGS = {
    "booklet": {"sheet.signature_pages", "sheet.equal_signatures", "sheet.creep_mm",
                "sheet.paper_thickness_mm"},
    "labels": {"sheet.label_count", "sheet.label_start_slot", "sheet.label_fill", "sheet.cols", "sheet.rows"},
    "nup": {"sheet.auto_rotate", "sheet.cols", "sheet.rows"},
}
MODE_LAYOUTS = {"pages": "a4-1sheet", "booklet": "a7-booklet-a4", "nup": "nup-4-handout",
                "zine": "zine-a4", "pocketfold": "pocketfold-a4"}
MODE = fields.Field("mode", "Layout mode", "enum", MODES, "How pages are placed on sheets.")


class SettingRow(QWidget):
    changed = Signal(str, object)
    pin_changed = Signal(str, bool)
    explain_requested = Signal(str)
    inherit_requested = Signal(str)
    reset_requested = Signal(str)

    def __init__(self, field):
        super().__init__()
        self.field = field
        self.setToolTip(field.help)
        field_name = QLabel(field.label)
        field_name.setWordWrap(True)
        self.pin = QToolButton()
        self.pin.setText("Pin")
        self.pin.setCheckable(True)
        self.pin.setAccessibleName(f"Pin {field.label}")
        self.pin.setToolTip("Keep this value when applying a preset")
        self.pin.toggled.connect(lambda checked: self.pin_changed.emit(field.key, checked))
        self.pin.setVisible(field.group != "job")
        path = None
        self.control: QCheckBox | QLineEdit | QComboBox | QPlainTextEdit
        self.slider = None
        if field.kind == "bool":
            self.control = QCheckBox()
            self.control.toggled.connect(self._edited)
        elif field.kind == "enum":
            self.control = QComboBox()
            self.control.addItems([str(choice) for choice in field.choices])
            self.control.currentTextChanged.connect(self._edited)
        elif field.kind == "multiline":
            text = self.control = QPlainTextEdit()
            text.setMaximumHeight(95)
            text.textChanged.connect(lambda: self._edited(text.toPlainText()))
        else:
            self.control = QLineEdit()
            self.control.textChanged.connect(self._edited)
            if field.kind == "path":
                path = QToolButton()
                path.setText("…")
                path.setAccessibleName(f"Browse for {field.label}")
                path.clicked.connect(self._browse)
            elif field.kind == "slider":
                self.slider = QSlider(Qt.Orientation.Horizontal)
                self.slider.setRange(0, round((field.hi - field.lo) / field.step))
                self.slider.setAccessibleName(f"Adjust {field.label}")
                self.slider.valueChanged.connect(self._slider_moved)
                self.control.textChanged.connect(self._sync_slider)
            elif field.kind == "color":
                path = QToolButton()
                path.setText("Colour…")
                path.setAccessibleName(f"Choose {field.label}")
                path.clicked.connect(self._choose_color)
        self.control.setAccessibleName(field.label)
        self._base_tooltip = field.help
        self._inherited = ""
        self.control.setToolTip(field.help)
        self.control.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.control.customContextMenuRequested.connect(self._menu)
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.control, 1)
        if self.slider:
            row.addWidget(self.slider, 1)
        if path:
            row.addWidget(path)
        row.addWidget(self.pin)
        self.error = QLabel()
        self.error.setObjectName("fieldError")
        self.error.setWordWrap(True)
        self.error.hide()
        layout = QFormLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.addRow(field_name, holder)
        layout.addRow(self.error)
        field_name.setBuddy(self.control)

    def _menu(self, pos):
        menu = (self.control.createStandardContextMenu()
                if isinstance(self.control, (QLineEdit, QPlainTextEdit)) else QMenu(self))
        action = menu.addAction("Explain setting")
        action.triggered.connect(lambda: self.explain_requested.emit(self.field.key))
        if self.field.group == "format":
            inherited = menu.addAction("Restore inherited setting")
            inherited.triggered.connect(lambda: self.inherit_requested.emit(self.field.key))
            reset = menu.addAction("Restore field default")
            reset.triggered.connect(lambda: self.reset_requested.emit(self.field.key))
        menu.exec(self.control.mapToGlobal(pos))
        menu.deleteLater()

    def _browse(self):
        if not isinstance(self.control, QLineEdit):
            return
        if self.field.key in {"css.extra_css_file"}:
            value, _ = QFileDialog.getOpenFileName(self, self.field.label, self.control.text())
        else:
            value = QFileDialog.getExistingDirectory(self, self.field.label, self.control.text())
        if value:
            self.control.setText(value)

    def _edited(self, value):
        self.changed.emit(self.field.key, value)

    def _slider_moved(self, step):
        value = self.field.lo + step * self.field.step
        self.control.setText(f"{value:.8g}")

    def _sync_slider(self, value):
        if self.slider is None:
            return
        try:
            parsed = parse_entry(self.field, value)
        except (ValueError, TypeError):
            return
        number = self.field.default if parsed in ("", None) else float(parsed)
        with QSignalBlocker(self.slider):
            self.slider.setValue(round((number - self.field.lo) / self.field.step))

    def _choose_color(self):
        value = self.control.text().strip()
        color = QColor(value)
        if not color.isValid():
            color = QColor(f"#{value}")
        chosen = QColorDialog.getColor(color if color.isValid() else QColor("black"), self, self.field.label)
        if chosen.isValid():
            self.control.setText(chosen.name())

    def set_value(self, value, pinned):
        text = "" if value is None else str(value)
        with QSignalBlocker(self.control), QSignalBlocker(self.pin):
            if isinstance(self.control, QCheckBox):
                self.control.setChecked(bool(value))
            elif isinstance(self.control, QComboBox):
                if self.control.findText(text) == -1:
                    self.control.addItem(text)
                self.control.setCurrentText(text)
            elif isinstance(self.control, QPlainTextEdit):
                self.control.setPlainText(text)
            else:
                self.control.setText(text)
            self.pin.setChecked(pinned)
        self._sync_slider(text)
        self.set_error("")

    def set_inherited(self, value):
        """Show the inherited stylesheet value when the input itself is empty."""
        text = str(value or "").strip()
        self._inherited = text
        note = f"Inherited: {text}" if text else ""
        if isinstance(self.control, QLineEdit):
            self.control.setPlaceholderText(note)
        elif isinstance(self.control, QPlainTextEdit):
            self.control.setPlaceholderText(note)
        self._refresh_tooltip(text)

    def _refresh_tooltip(self, extra=""):
        parts = [self._base_tooltip]
        if self._inherited:
            parts.append(f"Inherited: {self._inherited}")
        if extra:
            parts.append(extra)
        tooltip = "\n\n".join(parts)
        self.setToolTip(tooltip)
        self.control.setToolTip(tooltip)

    def set_error(self, error):
        self.error.setText(error)
        self.error.setVisible(bool(error))
        self.control.setProperty("invalid", bool(error))
        self.control.style().unpolish(self.control)
        self.control.style().polish(self.control)


class SettingsPanel(QWidget):
    job_changed = Signal()
    title = Signal(str)
    catalog_changed = Signal()
    ai_style_requested = Signal()
    preset_applied = Signal()

    def __init__(self, job):
        super().__init__()
        self.job = job
        self.locks = presets.load_locks()
        self.style_dir = None
        self.origin_trace = job.setting_sources
        self.inherited = Job.from_dict(job.to_dict())
        self.applied = {}
        self.errors = {}
        self.layout_error = ""
        self.rows = {}
        self.pickers = {}
        self.summaries = {}
        self._row_tab = {}
        search = QLineEdit(placeholderText="Find a setting across all tabs")
        search.setClearButtonEnabled(True)
        search.textChanged.connect(self._filter)
        self.search = search
        self.advanced = QCheckBox("Show all settings")
        self.advanced.toggled.connect(self._filter)
        release = QPushButton("Release all pins")
        release.setToolTip("Unpin every setting so presets can update it again")
        release.clicked.connect(self.release_all_pins)
        header = QHBoxLayout()
        header.addWidget(self.advanced)
        header.addStretch(1)
        header.addWidget(release)
        self.tabs = QTabWidget()
        self.preset_bars = {}
        preset_host = QWidget()
        preset_layout = QVBoxLayout(preset_host)
        preset_layout.setContentsMargins(0, 0, 0, 0)
        for group in ("output", "format"):
            bar = QWidget()
            body = QVBoxLayout(bar)
            body.setContentsMargins(4, 2, 4, 2)
            self._preset_picker(body, group)
            preset_layout.addWidget(bar)
            self.preset_bars[group] = bar
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(search)
        layout.addLayout(header)
        layout.addWidget(preset_host)
        layout.addWidget(self.tabs, 1)
        self.variables_panel = None
        for index, (title, groups, sections) in enumerate(SIDEBAR_TABS):
            tab = QWidget()
            body = QVBoxLayout(tab)
            body.setContentsMargins(0, 0, 0, 0)
            if title == "Variables":
                self.variables_panel = VariablesPanel()
                body.addWidget(self.variables_panel)
            else:
                frame = QWidget()
                form = QVBoxLayout(frame)
                form.setContentsMargins(8, 2, 8, 6)
                for field in (MODE, *fields.FIELDS):
                    if field.group not in groups or field.key == "sheet.pages_per_sheet_preview":
                        continue
                    if sections and field.tab not in sections:
                        continue
                    row = SettingRow(field)
                    self.rows[field.key] = row
                    self._row_tab[field.key] = index
                    row.changed.connect(self._edit)
                    row.pin_changed.connect(self._pin)
                    row.explain_requested.connect(self._explain)
                    row.inherit_requested.connect(self._inherit)
                    row.reset_requested.connect(self._reset)
                    form.addWidget(row)
                form.addStretch(1)
                scroll = QScrollArea(widgetResizable=True)
                scroll.setWidget(frame)
                body.addWidget(scroll, 1)
            self.tabs.addTab(tab, title)
        self.tabs.currentChanged.connect(self._sync_preset_bar)
        self._sync_preset_bar()
        self.refresh_catalog()
        self.bind_job(job)

    def _sync_preset_bar(self, *_):
        current = self.tabs.tabText(self.tabs.currentIndex())
        current = current.split(" (", 1)[0]
        group = TAB_GROUP.get(current, "format" if current in {t[0] for t in SIDEBAR_TABS} else None)
        for key, bar in self.preset_bars.items():
            bar.setVisible(key == group)

    def apply_preset(self, group, name):
        index = self.pickers[group].findText(name)
        if index >= 0:
            self.pickers[group].setCurrentIndex(index)
            self._apply(group)

    def release_all_pins(self):
        count = len(self.locks)
        self.locks.clear()
        try:
            presets.save_locks(self.locks)
        except OSError as error:
            self.title.emit(str(error))
        for row in self.rows.values():
            with QSignalBlocker(row.pin):
                row.pin.setChecked(False)
        self._update_comparisons()
        self.title.emit("Released all pins" if count else "No pinned settings to release")

    def _preset_picker(self, layout, group):
        combo = QComboBox()
        combo.setAccessibleName(f"{GROUPS[group]} preset")
        combo.currentIndexChanged.connect(lambda: self._compare(group))
        summary = QLabel("Choose a preset to compare.")
        summary.setWordWrap(True)
        apply = QPushButton("Apply")
        apply.clicked.connect(lambda: self._apply(group))
        detail = QPushButton("Details")
        detail.clicked.connect(lambda: self._details(group))
        save = QPushButton("Save preset…")
        save.clicked.connect(lambda: self._save(group))
        rename = QPushButton("Rename…")
        rename.clicked.connect(lambda: self._rename_preset(group))
        delete = QPushButton("Delete…")
        delete.clicked.connect(lambda: self._delete_preset(group))
        row = QHBoxLayout()
        for widget in (apply, detail, save):
            row.addWidget(widget)
        manage = QHBoxLayout()
        for widget in (rename, delete):
            manage.addWidget(widget)
        if group == "format":
            ai_button = QPushButton("AI style…")
            ai_button.setToolTip("Describe a look and let an AI endpoint propose style settings")
            ai_button.clicked.connect(self.ai_style_requested.emit)
            manage.addWidget(ai_button)
        manage.addStretch()
        layout.addWidget(combo)
        layout.addWidget(summary)
        layout.addLayout(row)
        layout.addLayout(manage)
        self.pickers[group] = combo
        self.summaries[group] = summary

    def refresh_catalog(self):
        for group, combo in self.pickers.items():
            prior = combo.currentText()
            with QSignalBlocker(combo):
                combo.clear()
                combo.addItem("Select a preset", None)
                for name, recipe in presets.all_presets(group).items():
                    combo.addItem(name, recipe)
                combo.setCurrentIndex(max(0, combo.findText(prior)))
        self.catalog_changed.emit()

    def _rename_preset(self, group):
        name = self.pickers[group].currentText()
        if not name or name == "Select a preset":
            self.title.emit("Choose a preset first")
            return
        new, accepted = QInputDialog.getText(self, "Rename preset", f"New name for {name}", text=name)
        new = new.strip()
        if not accepted or not new or new == name:
            return
        try:
            presets.rename_preset(name, new)
        except (OSError, ValueError, KeyError) as error:
            QMessageBox.warning(self, "Could not rename preset", str(error))
            return
        self.refresh_catalog()
        self.pickers[group].setCurrentText(new)
        self.title.emit(f"Renamed preset {name} → {new}")

    def _delete_preset(self, group):
        name = self.pickers[group].currentText()
        if not name or name == "Select a preset":
            self.title.emit("Choose a preset first")
            return
        yes = QMessageBox.StandardButton.Yes
        if QMessageBox.question(self, "Delete preset", f"Delete the preset {name}?") != yes:
            return
        try:
            removed = presets.delete_preset(name)
        except (OSError, ValueError, KeyError) as error:
            QMessageBox.warning(self, "Could not delete preset", str(error))
            return
        self.refresh_catalog()
        self.title.emit(f"Deleted preset {name}" if removed
                        else f"{name} is built in and cannot be deleted")

    def _filter(self, *_):
        words = self.search.text().lower().split()
        counts = [0] * len(SIDEBAR_TABS)
        common = COMMON | MODE_SETTINGS.get(self.job.mode, set())
        for key, row in self.rows.items():
            f = row.field
            matched = all(word in f"{key} {f.label} {f.help}".lower() for word in words)
            shown = matched and bool(words or self.advanced.isChecked() or key in common
                                     or key in self.errors or key == self.layout_error)
            row.setVisible(shown)
            counts[self._row_tab[key]] += shown
        for index, (title, _groups, _sections) in enumerate(SIDEBAR_TABS):
            self.tabs.setTabText(index, f"{title} ({counts[index]})" if words else title)
        current = self.tabs.currentIndex()
        if words and current < len(counts) and not counts[current]:
            found = next((i for i, count in enumerate(counts) if count), None)
            if found is not None:
                self.tabs.setCurrentIndex(found)

    def focus_field(self, key):
        row = self.rows[key]
        self.search.clear()
        if key not in COMMON and key not in MODE_SETTINGS.get(self.job.mode, ()):
            self.advanced.setChecked(True)
        index = self._row_tab.get(key, 0)
        self.tabs.setCurrentIndex(index)
        self.tabs.widget(index).findChild(QScrollArea).ensureWidgetVisible(row)
        row.control.setFocus()

    def show_layout_error(self, key="", message=""):
        previous = self.layout_error
        self.layout_error = key
        if previous and previous != key:
            self.rows[previous].set_error(self.errors.get(previous, ""))
        if key:
            self.rows[key].set_error(self.errors.get(key, message))
        if previous != key:
            self._filter()

    def bind_job(self, job: Job):
        self.job = job
        self.origin_trace = job.setting_sources
        self.inherited = Job.from_dict(job.to_dict())
        self.errors.clear()
        self._style_suggestions()
        for key, row in self.rows.items():
            row.set_value(fields.get_value(job, key), key in self.locks)
        self._show_inherited(job)
        self._show_renderer_notes()
        self._update_comparisons()
        self._filter()
        if self.variables_panel is not None:
            self.variables_panel.schedule(job)

    def _show_inherited(self, job):
        """Put the effective stylesheet value beside every empty variable input."""
        try:
            style = get_style(job.effective_style_id(), job.css.style_dir or None)
            geom = geometry.resolve(job, style)
            values = {name: value for name, value, _source in
                      cssbuild.css_variables(job, style, geom)}
        except (OSError, ValueError, KeyError):
            values = {}
        for row in self.rows.values():
            var = row.field.var
            row.set_inherited(values.get(var, "") if var else "")

    def _show_renderer_notes(self):
        for key, row in self.rows.items():
            note = renderer_note(self.job.renderer, key)
            row._refresh_tooltip(note)

    def _style_suggestions(self):
        folder = self.job.css.style_dir or ""
        if self.style_dir == folder:
            return
        self.style_dir = folder
        try:
            choices = [style.id for style in load_styles(folder or None)]
        except (OSError, ValueError):
            choices = []
        control = self.rows["css.style_id"].control
        if not isinstance(control, QLineEdit):
            return
        prior = control.completer()
        completer = QCompleter(choices, control)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        control.setCompleter(completer)
        if prior is not None:
            prior.deleteLater()

    def _edit(self, key, raw):
        row = self.rows[key]
        if key == "mode" and raw in MODE_LAYOUTS and not self.errors:
            applied = presets.apply_to_job(self.job, presets.get_preset(MODE_LAYOUTS[raw]), "output",
                                           locks=self.locks - {"mode"})
            self.applied["output"] = MODE_LAYOUTS[raw]
            self.bind_job(applied)
            self.job_changed.emit()
            return
        try:
            value = parse_entry(row.field, raw)
            fields.set_value(self.job, key, value)
        except (ValueError, TypeError) as error:
            self.errors[key] = str(error)
        else:
            self.errors.pop(key, None)
            self.record_override(key, fields.get_value(self.job, key))
            if key == "css.style_dir":
                self._style_suggestions()
            if key == "renderer":
                self._show_renderer_notes()
            if key in {"content.scale_mode", "content.scale_override",
                       "content.margin_mm", "content.margins_explicit"}:
                self._sync_related(key)
        row.set_error(self.errors.get(key, ""))
        self._update_comparisons()
        if key == "mode":
            self._filter()
        if self.variables_panel is not None:
            self.variables_panel.schedule(self.job)
        self.job_changed.emit()

    def _sync_related(self, key):
        peers = {"content.scale_mode": "content.scale_override",
                 "content.scale_override": "content.scale_mode",
                 "content.margin_mm": "content.margins_explicit",
                 "content.margins_explicit": "content.margin_mm"}
        peer = peers[key]
        if peer not in self.errors:
            self.rows[peer].set_value(fields.get_value(self.job, peer), peer in self.locks)

    def _pin(self, key, pinned):
        if pinned:
            self.locks.add(key)
        else:
            self.locks.discard(key)
        try:
            presets.save_locks(self.locks)
        except OSError as error:
            self.title.emit(str(error))
        self._update_comparisons()

    def _compare(self, group):
        recipe = self.pickers[group].currentData()
        if recipe is None:
            self.summaries[group].setText("Choose a preset to compare.")
            return self.job, []
        applied, changes = compose(self.job, recipe, group, self.locks)
        blocked = sum(change.pinned for change in changes)
        self.summaries[group].setText(f"{len(changes) - blocked} changes · {blocked} pinned")
        return applied, changes

    def _update_comparisons(self):
        for group in self.pickers:
            self._compare(group)

    def _details(self, group):
        if self.pickers[group].currentData() is None:
            return
        _, changes = self._compare(group)
        dialog = QDialog(self)
        dialog.setWindowTitle("Compare preset")
        dialog.resize(640, 380)
        table = QTableWidget(len(changes), 4)
        table.setHorizontalHeaderLabels(["Setting", "Current", "Preset", "Action"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for index, change in enumerate(changes):
            field = fields.FIELDS_BY_KEY.get(change.key)
            values = (field.label if field else change.key, change.before, change.after,
                      "Keep pinned" if change.pinned else "Replace")
            for column, value in enumerate(values):
                table.setItem(index, column, QTableWidgetItem("Default" if value in ("", None) else str(value)))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        layout = QVBoxLayout(dialog)
        layout.addWidget(table)
        layout.addWidget(buttons)
        dialog.exec()

    def _apply(self, group):
        if self.errors or self.pickers[group].currentData() is None:
            return
        trace = []
        job, _ = compose(self.job, self.pickers[group].currentData(), group, self.locks, trace=trace)
        self.applied[group] = self.pickers[group].currentText()
        self.bind_job(job)
        self.record_sources((self.applied[group], change) for change in trace)
        self.preset_applied.emit()
        self.job_changed.emit()

    def _save(self, group):
        if self.errors:
            return
        name, ok = QInputDialog.getText(self, f"Save {GROUPS[group].lower()} preset", "Name")
        if not ok or not name.strip():
            return
        name = name.strip()
        if name in presets.all_presets():
            yes = QMessageBox.StandardButton.Yes
            if QMessageBox.question(self, "Replace preset?", f"Save over “{name}”?") != yes:
                return
        try:
            path = presets.save_preset(name, self.job, group)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Could not save preset", str(error))
            return
        self.refresh_catalog()
        self.pickers[group].setCurrentText(name)
        self.title.emit(f"Saved {name} · {Path(path).name}")

    def _explain(self, key):
        if key == "mode":
            QMessageBox.information(self, "Layout mode", f"{self.job.mode}\n\n{MODE.help}")
            return
        current = fields.FIELDS_BY_KEY[key]
        try:
            value, source, _ = explain(self.job, key, self.applied.get(current.group, ""))
            trace = self.origin_trace.get(key, [])
            if trace:
                source = "\n".join(trace)
            details = f"{current.label} · {value}\n{source}\n\n{self.rows[key].toolTip()}"
        except (OSError, ValueError, KeyError) as error:
            details = str(error)
        QMessageBox.information(self, current.label, details)

    def record_override(self, key, value):
        lines = self.origin_trace.get(key)
        if lines:
            if lines[-1].startswith("Job override · "):
                lines.pop()
            lines.append(f"Job override · {str(value)[:300]}")
            del lines[:-32]

    def record_sources(self, trace):
        for name, change in trace:
            action = "pinned · kept" if change.pinned else "unchanged" if change.before == change.after else "applied"
            value = change.before if change.pinned else change.after
            lines = self.origin_trace.setdefault(change.key, [])
            lines.append(f"{name} · {action} · {str(value)[:300]}")
            del lines[:-32]

    def _inherit(self, key):
        value = fields.get_value(self.inherited, key)
        self.rows[key].set_value(value, key in self.locks)
        self._edit(key, value)

    def _reset(self, key):
        baseline = fields.get_value(Job(), key)
        row = self.rows[key]
        row.set_value(baseline, key in self.locks)
        self._edit(key, baseline)

    def show_css(self, *, configure=None):
        dialog = CssWorkspace(self, self.job)
        if configure:
            configure(dialog)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            edited = dialog.edited_job
            if dialog.pin_modules.isChecked() != ("css.module_css" in self.locks):
                self._pin("css.module_css", dialog.pin_modules.isChecked())
            if (edited.content, edited.css) == (self.job.content, self.job.css):
                return
            for key, before, after in (("content.variables", self.job.content.variables, edited.content.variables),
                                       ("css.variables", self.job.css.variables, edited.css.variables),
                                       ("css.extra_css", self.job.css.extra_css, edited.css.extra_css),
                                       ("css.module_css", self.job.css.module_css, edited.css.module_css)):
                if before != after:
                    self.record_override(key, after)
            self.job.content.variables = edited.content.variables
            self.job.css.variables = edited.css.variables
            self.job.css.extra_css = edited.css.extra_css
            self.job.css.module_css = edited.css.module_css
            key = "css.extra_css"
            self.rows[key].set_value(edited.css.extra_css, key in self.locks)
            self._update_comparisons()
            if self.variables_panel is not None:
                self.variables_panel.refresh(self.job)
            self.job_changed.emit()
        finally:
            dialog.deleteLater()
