"""SettingsPanel preset/filter mixin extracted from qt_gui/settings.py."""
from __future__ import annotations

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPushButton

from .. import presets
from .density import current_metrics

GROUPS = {'output': 'Imposition', 'format': 'Style', 'job': 'Output'}

class SettingsPanelMixin:

    def apply_density(self, metrics=None):
        """Apply new density metrics to every sidebar, section and row."""
        m = metrics or current_metrics()
        self._metrics = m
        for view in self.sidebar_views:
            view.apply_density(m)
        for row in self.rows.values():
            row.apply_density(m)
        self.updateGeometry()

    def _sync_preset_bar(self, *_):
        """Preset bars belong to fixed panels now: output in Layout, format in Design."""
        return None

    def apply_preset(self, group, name):
        index = self.pickers[group].findText(name)
        if index >= 0:
            self.pickers[group].setCurrentIndex(index)
            self._apply(group)

    def apply_layout_preset(self, name):
        """Apply a preset card from the Layout panel using the matching picker."""
        if self.errors:
            return False
        try:
            preset = presets.get_preset(name)
        except (KeyError, OSError, ValueError):
            return False
        kind = presets.kind_of(job=preset, name=name)
        group = 'output' if kind == 'output' else 'format'
        combo = self.pickers.get(group)
        index = combo.findText(name) if combo is not None else -1
        if index < 0:
            return False
        combo.setCurrentIndex(index)
        self._apply(group)
        return True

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
        self.title.emit('Released all pins' if count else 'No pinned settings to release')

    def _preset_picker(self, layout, group):
        combo = QComboBox()
        combo.setAccessibleName(f'{GROUPS[group]} preset')
        combo.currentIndexChanged.connect(lambda: self._compare(group))
        summary = QLabel('Choose a preset to compare.')
        summary.setWordWrap(True)
        apply = QPushButton('Apply')
        apply.clicked.connect(lambda: self._apply(group))
        detail = QPushButton('Details')
        detail.clicked.connect(lambda: self._details(group))
        save = QPushButton('Save preset…')
        save.clicked.connect(lambda: self._save(group))
        rename = QPushButton('Rename…')
        rename.clicked.connect(lambda: self._rename_preset(group))
        delete = QPushButton('Delete…')
        delete.clicked.connect(lambda: self._delete_preset(group))
        row = QHBoxLayout()
        for widget in (apply, detail, save):
            row.addWidget(widget)
        manage = QHBoxLayout()
        for widget in (rename, delete):
            manage.addWidget(widget)
        if group == 'format':
            ai_button = QPushButton('AI style…')
            ai_button.setToolTip('Describe a look and let an AI endpoint propose style settings')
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
                combo.addItem('Select a preset', None)
                for name, recipe in presets.all_presets(group).items():
                    combo.addItem(name, recipe)
                combo.setCurrentIndex(max(0, combo.findText(prior)))
        self.catalog_changed.emit()

    def _rename_preset(self, group):
        name = self.pickers[group].currentText()
        if not name or name == 'Select a preset':
            self.title.emit('Choose a preset first')
            return
        new, accepted = QInputDialog.getText(self, 'Rename preset', f'New name for {name}', text=name)
        new = new.strip()
        if not accepted or not new or new == name:
            return
        try:
            presets.rename_preset(name, new)
        except (OSError, ValueError, KeyError) as error:
            QMessageBox.warning(self, 'Could not rename preset', str(error))
            return
        self.refresh_catalog()
        self.pickers[group].setCurrentText(new)
        self.title.emit(f'Renamed preset {name} → {new}')

    def _delete_preset(self, group):
        name = self.pickers[group].currentText()
        if not name or name == 'Select a preset':
            self.title.emit('Choose a preset first')
            return
        yes = QMessageBox.StandardButton.Yes
        if QMessageBox.question(self, 'Delete preset', f'Delete the preset {name}?') != yes:
            return
        try:
            removed = presets.delete_preset(name)
        except (OSError, ValueError, KeyError) as error:
            QMessageBox.warning(self, 'Could not delete preset', str(error))
            return
        self.refresh_catalog()
        self.title.emit(f'Deleted preset {name}' if removed else f'{name} is built in and cannot be deleted')

    def _filter(self, *_):
        words = self.search.text().lower().split()
        from .settings import COMMON, MODE_SETTINGS
        counts = {view.panel_name: [0] * view.tabs.count() for view in self.sidebar_views}
        common = COMMON | MODE_SETTINGS.get(self.job.mode, set())
        shown_keys = set()
        for key, row in self.rows.items():
            f = row.field
            matched = all((word in f'{key} {f.label} {f.help}'.lower() for word in words))
            shown = matched and bool(words or self.advanced.isChecked() or key in common or (key in self.errors) or (key == self.layout_error))
            row.setVisible(shown)
            if shown:
                shown_keys.add(key)
            view = self._row_view[key]
            counts[view.panel_name][self._row_tab[key]] += shown
        for section, rows in self._section_rows:
            has_matches = any((row.field.key in shown_keys for row in rows))
            section.setVisible(has_matches)
            if words and has_matches:
                section.set_expanded(True)
        for view in self.sidebar_views:
            for host in getattr(view, 'section_hosts', []):
                host.sync_visibility()
        for view in self.sidebar_views:
            panel_counts = counts[view.panel_name]
            for index, title in enumerate(view.tab_titles):
                view.tabs.setTabText(index, f'{title} ({panel_counts[index]})' if words else title)
            current = view.tabs.currentIndex()
            if words and current < len(panel_counts) and (not panel_counts[current]):
                found = next((i for i, count in enumerate(panel_counts) if count), None)
                if found is not None:
                    view.tabs.setCurrentIndex(found)
