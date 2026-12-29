"""Generate searchable Qt settings from the shared field table."""
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCompleter,
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import cssbuild, fields, geometry, presets, provenance
from ..preset_scope import compose
from ..setting_info import explain, renderer_note
from ..spec import MODES, Job
from ..styles import get_style, load_styles
from ..validation import parse_entry
from .css_workspace import CssWorkspace
from .density import current_metrics
from .settings_presets_mixin import SettingsPanelMixin
from .settings_widgets import CollapsibleSection, SettingRow
from .sidebar_panels import ENGINE_ONLY_KEYS as ENGINE_ONLY_KEYS
from .sidebar_panels import SIDEBAR_PANELS as SIDEBAR_PANELS
from .sidebar_panels import SIDEBAR_TABS as SIDEBAR_TABS
from .sidebar_panels import TAB_GROUP as TAB_GROUP
from .sidebar_panels import SettingsSidebar, SidebarTabsProxy, tab_spec

GROUPS = {'output': 'Imposition', 'format': 'Style', 'job': 'Output'}
COMMON = frozenset('\nmode sheet.paper sheet.orientation sheet.pages_per_sheet sheet.duplex sheet.flip sheet.gap_mm\nsheet.trim_width_mm sheet.trim_height_mm sheet.fit\nsheet.guides sheet.bleed_mm sheet.crop_marks content.columns content.body_size_pt\ncontent.margin_mm css.style_id content.leading content.wide_table_flow sheet.page_numbers sheet.running_head\noutput_dir renderer combine name_suffix sheet.reader_pdf\n'.split())
MODE_SETTINGS = {'booklet': {'sheet.signature_pages', 'sheet.equal_signatures', 'sheet.creep_mm', 'sheet.paper_thickness_mm'}, 'labels': {'sheet.label_count', 'sheet.label_start_slot', 'sheet.label_fill', 'sheet.cols', 'sheet.rows'}, 'nup': {'sheet.auto_rotate', 'sheet.cols', 'sheet.rows'}}
MODE_LAYOUTS = {'pages': 'a4-1sheet', 'booklet': 'a7-booklet-a4', 'nup': 'nup-4-handout', 'zine': 'zine-a4', 'pocketfold': 'pocketfold-a4'}
MODE_PRESERVED = ('sheet.paper', 'sheet.gap_mm', 'sheet.sheet_margin_mm', 'sheet.trim_width_mm', 'sheet.trim_height_mm', 'sheet.fit', 'sheet.paper_thickness_mm', 'sheet.bleed_mm', 'sheet.crop_marks', 'sheet.marks', 'sheet.watermark')
MODE = fields.Field('mode', 'Layout mode', 'enum', MODES, 'How pages are placed on sheets.')

class SettingsPanel(SettingsPanelMixin, QWidget):
    job_changed = Signal()
    title = Signal(str)
    catalog_changed = Signal()
    ai_style_requested = Signal()
    preset_applied = Signal()
    style_gallery_requested = Signal()
    css_workspace_requested = Signal()
    history_changed = Signal(bool, bool)
    setting_changed = Signal(str, object, object)

    def __init__(self, job):
        super().__init__()
        self._metrics = current_metrics()
        from ..document import JobDocument
        self.document = JobDocument(job)
        self.job = job
        self.locks = presets.load_locks()
        self.style_dir = None
        self.origin_trace = job.setting_sources
        self.inherited = Job.from_dict(job.to_dict())
        self.applied = {}
        self.errors = {}
        self.layout_error = ''
        self.rows = {}
        self.pickers = {}
        self.summaries = {}
        self._row_view = {}
        self._row_tab = {}
        self._row_section = {}
        self._section_rows = []
        self._section_host_map = {}
        self.sections = {}
        self.preset_bars = {}
        self._undo_stack = []
        self._redo_stack = []
        self.imposition_sidebar = SettingsSidebar(self, 'imposition', self)
        self.layout_sidebar = SettingsSidebar(self, 'layout', self)
        self.style_sidebar = SettingsSidebar(self, 'style', self)
        self.blocks_sidebar = SettingsSidebar(self, 'blocks', self)
        self.document_sidebar = SettingsSidebar(self, 'document', self)
        self.vivliostyle_sidebar = SettingsSidebar(self, 'vivliostyle', self)
        self.sidebar_views = [self.imposition_sidebar, self.layout_sidebar, self.style_sidebar, self.blocks_sidebar, self.document_sidebar, self.vivliostyle_sidebar]
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.layout_sidebar)
        for view in self.sidebar_views:
            self._populate_sidebar(view)
            if hasattr(view.tabs, 'attach_extra') and view.panel_name == 'style':
                view.tabs.attach_extra('Style', view.preset_host)
        self.search = self.layout_sidebar.search
        self.advanced = self.layout_sidebar.advanced
        self.tabs = SidebarTabsProxy([view.tabs for view in self.sidebar_views])
        self.imposition_tabs = self.imposition_sidebar.tabs
        self.layout_tabs = self.layout_sidebar.tabs
        self.style_tabs = self.style_sidebar.tabs
        self.blocks_tabs = self.blocks_sidebar.tabs
        self.document_tabs = self.document_sidebar.tabs
        self.vivliostyle_tabs = self.vivliostyle_sidebar.tabs
        self.refresh_catalog()
        self.bind_job(job)

    def _populate_sidebar(self, view):
        """Create one panel's preset bar, accordion tabs and shared rows."""
        m = self._metrics
        group = view.preset_group
        if group and group not in self.preset_bars:
            bar = QWidget()
            body = QVBoxLayout(bar)
            body.setContentsMargins(m.preset_margin_h, m.preset_margin_v, m.preset_margin_h, m.preset_margin_v)
            view.preset_bar_layouts.append(body)
            self._preset_picker(body, group)
            view.preset_layout.addWidget(bar)
            view.preset_bars[group] = bar
            self.preset_bars[group] = bar
        if view.panel_name == 'imposition':
            from .mode_cards import ModeCards
            self.mode_cards = ModeCards(self)
            self.mode_cards.mode_requested.connect(self.apply_mode)
            view.mode_cards = self.mode_cards
            view.preset_layout.addWidget(self.mode_cards)
        if view.panel_name == 'layout':
            from .layout_cards import LayoutPresetCards
            self.layout_cards = LayoutPresetCards(self)
            self.layout_cards.preset_requested.connect(self.apply_layout_preset)
            view.layout_cards = self.layout_cards
            view.preset_layout.addWidget(self.layout_cards)
        if view.panel_name == 'style':
            self.style_gallery_button = QPushButton('Style gallery…')
            self.style_gallery_button.setAccessibleName('Open style gallery')
            self.style_gallery_button.setToolTip('Browse styles with thumbnails and vibe/tag search')
            self.style_gallery_button.clicked.connect(self.style_gallery_requested.emit)
            view.style_gallery_button = self.style_gallery_button
            view.preset_layout.addWidget(self.style_gallery_button)
            self.style_css_button = QPushButton('CSS workspace…')
            self.style_css_button.setAccessibleName('Open CSS workspace')
            self.style_css_button.setToolTip('Open the CSS variables and inline CSS workspace')
            self.style_css_button.clicked.connect(self.css_workspace_requested.emit)
            view.style_css_button = self.style_css_button
            view.preset_layout.addWidget(self.style_css_button)
        for index, title in enumerate(view.tab_titles):
            _title, groups, sections = tab_spec(title)
            frame = QWidget()
            view.frames.append(frame)
            form = QVBoxLayout(frame)
            form.setContentsMargins(m.frame_margin_h, m.frame_margin_top, m.frame_margin_h, m.frame_margin_bottom)
            form.setSpacing(m.frame_spacing)
            grouped: dict[str, list] = {}
            if view.panel_name == 'vivliostyle':
                by_key = {field.key: field for field in fields.FIELDS}
                ordered = [by_key[key] for key in ENGINE_ONLY_KEYS if key in by_key]
                grouped['Engine and flow'] = ordered
            else:
                for field in (MODE, *fields.FIELDS):
                    if field.key in ENGINE_ONLY_KEYS:
                        continue
                    if field.group not in groups:
                        continue
                    if sections and field.tab not in sections:
                        continue
                    grouped.setdefault(field.tab, []).append(field)
            sections_in_page = []
            for section_name, section_fields in grouped.items():
                section = CollapsibleSection(section_name or title, expanded=True)
                rows_in_section = []
                for field in section_fields:
                    row = SettingRow(field)
                    self.rows[field.key] = row
                    self._row_view[field.key] = view
                    self._row_tab[field.key] = index
                    self._row_section[field.key] = section
                    row.changed.connect(self._edit)
                    row.pin_changed.connect(self._pin)
                    row.explain_requested.connect(self._explain)
                    row.inherit_requested.connect(self._inherit)
                    row.reset_requested.connect(self._reset)
                    section.add_widget(row)
                    rows_in_section.append(row)
                sections_in_page.append(section)
                view.sections[index, section_name or title] = section
                view.section_rows.append((section, rows_in_section))
                self.sections[view.panel_name, index, section_name or title] = section
                self._section_rows.append((section, rows_in_section))
            if len(sections_in_page) > 1:
                from .settings_widgets import SectionTabsHost
                host = SectionTabsHost(sections_in_page)
                view.section_hosts.append(host)
                self._section_host_map.update({section: host for section in sections_in_page})
                form.addWidget(host)
            elif sections_in_page:
                form.addWidget(sections_in_page[0])
            form.addStretch(1)
            scroll = QScrollArea(widgetResizable=True)
            scroll.setWidget(frame)
            view.tabs.addItem(scroll, title)

    def _search_changed(self, source=None):
        view_source = source or self.layout_sidebar
        text = view_source.search.text()
        advanced = view_source.advanced.isChecked()
        for view in self.sidebar_views:
            if view is view_source:
                continue
            view.set_search(text)
            view.set_advanced(advanced)
        self._filter()

    def focus_field(self, key):
        row = self.rows[key]
        self.layout_sidebar.search.clear()
        if key not in COMMON and key not in MODE_SETTINGS.get(self.job.mode, ()):
            self.layout_sidebar.advanced.setChecked(True)
        section = self._row_section.get(key)
        if section is not None:
            section.set_expanded(True)
            host = self._section_host_map.get(section)
            if host is not None:
                host.show_section(section)
        view = self._row_view.get(key, self.layout_sidebar)
        win = self.window()
        if win is not None and win is not self:
            dock_name = {'imposition': 'imposition_dock', 'layout': 'settings_dock', 'style': 'style_settings_dock', 'blocks': 'blocks_dock', 'document': 'document_dock', 'vivliostyle': 'vivliostyle_dock'}.get(view.panel_name, 'settings_dock')
            dock = getattr(win, dock_name, None)
            if dock is not None:
                if dock.isHidden():
                    dock.show()
                dock.raise_()
                if dock_name == 'vivliostyle_dock' and hasattr(win, 'show_vivliostyle'):
                    win.show_vivliostyle.blockSignals(True)
                    win.show_vivliostyle.setChecked(True)
                    win.show_vivliostyle.blockSignals(False)
        index = self._row_tab.get(key, 0)
        view.tabs.setCurrentIndex(index)
        page = view.tabs.widget(index)
        scroll = page if isinstance(page, QScrollArea) else page.findChild(QScrollArea)
        if scroll is not None:
            scroll.ensureWidgetVisible(row)
        row.control.setFocus()

    def show_layout_error(self, key='', message=''):
        previous = self.layout_error
        self.layout_error = key
        if previous and previous != key:
            self.rows[previous].set_error(self.errors.get(previous, ''))
        if key:
            self.rows[key].set_error(self.errors.get(key, message))
        if previous != key:
            self._filter()

    def bind_job(self, job: Job):
        self.job = job
        if hasattr(self, 'document'):
            self.document.adopt(job)
        self.origin_trace = job.setting_sources
        self.inherited = Job.from_dict(job.to_dict())
        self.errors.clear()
        self._style_suggestions()
        for key, row in self.rows.items():
            row.set_value(fields.get_value(job, key), key in self.locks)
        if hasattr(self, 'mode_cards'):
            self.mode_cards.set_mode(job.mode)
        self._show_inherited(job)
        self._show_renderer_notes()
        self._update_comparisons()
        self._filter()

    def _capture_state(self):
        state = self.document.capture_state({'applied': dict(self.applied), 'locks': set(self.locks)})
        return {'job': state['job'], 'applied': dict(state['extra']['applied']), 'locks': set(state['extra']['locks'])}

    @staticmethod
    def _state_signature(state):
        from ..document import JobDocument
        return JobDocument.state_signature({'job': state['job'], 'extra': {'applied': dict(state['applied']), 'locks': set(state['locks'])}})

    def _document_state(self, state):
        return {'job': state['job'], 'extra': {'applied': dict(state['applied']), 'locks': set(state['locks'])}}

    def _push_history(self, before):
        if self._state_signature(before) == self._state_signature(self._capture_state()):
            return
        self.document.adopt(self.job)
        self.document.push_history(self._document_state(before))
        self.history_changed.emit(self.can_undo(), self.can_redo())

    def _restore_state(self, state):
        self.applied = dict(state['applied'])
        self.locks = set(state['locks'])
        try:
            presets.save_locks(self.locks)
        except OSError:
            pass
        self.bind_job(Job.from_dict(state['job'].to_dict()))
        if hasattr(self, 'document'):
            self.document.adopt(self.job)

    def can_undo(self) -> bool:
        return self.document.can_undo()

    def can_redo(self) -> bool:
        return self.document.can_redo()

    def _history_extra(self):
        return {'applied': dict(self.applied), 'locks': set(self.locks)}

    def undo(self) -> bool:
        if not self.document.can_undo():
            return False
        self.document.adopt(self.job)
        extra = self.document.undo(self._history_extra())
        state = {'job': Job.from_dict(self.document.job.to_dict()), 'applied': dict(extra.get('applied', {})), 'locks': set(extra.get('locks', set()))}
        self._restore_state(state)
        self.history_changed.emit(self.can_undo(), self.can_redo())
        self.title.emit('Undid last setting change')
        self.job_changed.emit()
        return True

    def redo(self) -> bool:
        if not self.document.can_redo():
            return False
        self.document.adopt(self.job)
        extra = self.document.redo(self._history_extra())
        state = {'job': Job.from_dict(self.document.job.to_dict()), 'applied': dict(extra.get('applied', {})), 'locks': set(extra.get('locks', set()))}
        self._restore_state(state)
        self.history_changed.emit(self.can_undo(), self.can_redo())
        self.title.emit('Redid setting change')
        self.job_changed.emit()
        return True

    def _show_inherited(self, job):
        """Put the effective stylesheet value beside every empty variable input."""
        try:
            style = get_style(job.effective_style_id(), job.css.style_dir or None)
            geom = geometry.resolve(job, style)
            values = {name: value for name, value, _source in cssbuild.css_variables(job, style, geom)}
        except (OSError, ValueError, KeyError):
            values = {}
        for row in self.rows.values():
            var = row.field.var
            row.set_inherited(values.get(var, '') if var else '')

    def _show_renderer_notes(self):
        for key, row in self.rows.items():
            note = renderer_note(self.job.renderer, key)
            row._refresh_tooltip(note)

    def _style_suggestions(self):
        folder = self.job.css.style_dir or ''
        if self.style_dir == folder:
            return
        self.style_dir = folder
        try:
            choices = [style.id for style in load_styles(folder or None)]
        except (OSError, ValueError):
            choices = []
        control = self.rows['css.style_id'].control
        if not isinstance(control, QLineEdit):
            return
        prior = control.completer()
        completer = QCompleter(choices, control)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        control.setCompleter(completer)
        if prior is not None:
            prior.deleteLater()

    def apply_mode(self, mode):
        """Switch imposition mode from a quick card, preserving explicit sheet setup."""
        if mode not in MODE_LAYOUTS:
            return False
        before = self._capture_state()
        previous = self.job
        preset_name = MODE_LAYOUTS[mode]
        applied = presets.apply_to_job(previous, presets.get_preset(preset_name), 'output', locks=self.locks - {'mode'})
        kept = []
        for kept_key in MODE_PRESERVED:
            if provenance.source(previous, kept_key) != provenance.EXPLICIT:
                continue
            if fields.get_value(previous, kept_key) == fields.get_value(applied, kept_key):
                continue
            fields.set_value(applied, kept_key, fields.get_value(previous, kept_key))
            provenance.mark(applied, kept_key, provenance.EXPLICIT)
            kept.append(kept_key)
        self.applied['output'] = preset_name
        self.bind_job(applied)
        note = f'Layout mode {mode}: applied {preset_name}'
        if kept:
            note += f" (kept {', '.join(kept)})"
        self.title.emit(note)
        self._push_history(before)
        self.job_changed.emit()
        return True

    def _edit(self, key, raw):
        row = self.rows[key]
        before_value = fields.get_value(self.job, key)
        if key == 'mode' and raw in MODE_LAYOUTS and (not self.errors):
            self.apply_mode(raw)
            after_value = fields.get_value(self.job, key)
            if after_value != before_value:
                self.setting_changed.emit(key, before_value, after_value)
            return
        before = self._capture_state()
        try:
            value = parse_entry(row.field, raw)
            fields.set_value(self.job, key, value)
        except (ValueError, TypeError) as error:
            self.errors[key] = str(error)
        else:
            self.errors.pop(key, None)
            self.record_override(key, fields.get_value(self.job, key))
            if key == 'css.style_dir':
                self._style_suggestions()
            if key == 'renderer':
                self._show_renderer_notes()
            if key in {'content.scale_mode', 'content.scale_override', 'content.margin_mm', 'content.margins_explicit'}:
                self._sync_related(key)
        row.set_error(self.errors.get(key, ''))
        self._update_comparisons()
        if key == 'mode':
            self._filter()
        self._push_history(before)
        if key not in self.errors:
            after_value = fields.get_value(self.job, key)
            if after_value != before_value:
                self.setting_changed.emit(key, before_value, after_value)
        self.job_changed.emit()

    def _sync_related(self, key):
        peers = {'content.scale_mode': 'content.scale_override', 'content.scale_override': 'content.scale_mode', 'content.margin_mm': 'content.margins_explicit', 'content.margins_explicit': 'content.margin_mm'}
        peer = peers[key]
        if peer not in self.errors:
            self.rows[peer].set_value(fields.get_value(self.job, peer), peer in self.locks)

    def _pin(self, key, pinned):
        before = self._capture_state()
        if pinned:
            self.locks.add(key)
        else:
            self.locks.discard(key)
        try:
            presets.save_locks(self.locks)
        except OSError as error:
            self.title.emit(str(error))
        self._update_comparisons()
        self._push_history(before)

    def _compare(self, group):
        recipe = self.pickers[group].currentData()
        if recipe is None:
            self.summaries[group].setText('Choose a preset to compare.')
            return (self.job, [])
        applied, changes = compose(self.job, recipe, group, self.locks)
        blocked = sum((change.pinned for change in changes))
        self.summaries[group].setText(f'{len(changes) - blocked} changes · {blocked} pinned')
        return (applied, changes)

    def _update_comparisons(self):
        for group in self.pickers:
            self._compare(group)

    def _details(self, group):
        if self.pickers[group].currentData() is None:
            return
        _, changes = self._compare(group)
        dialog = QDialog(self)
        dialog.setWindowTitle('Compare preset')
        dialog.resize(640, 380)
        table = QTableWidget(len(changes), 4)
        table.setHorizontalHeaderLabels(['Setting', 'Current', 'Preset', 'Action'])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for index, change in enumerate(changes):
            field = fields.FIELDS_BY_KEY.get(change.key)
            values = (field.label if field else change.key, change.before, change.after, 'Keep pinned' if change.pinned else 'Replace')
            for column, value in enumerate(values):
                table.setItem(index, column, QTableWidgetItem('Default' if value in ('', None) else str(value)))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        layout = QVBoxLayout(dialog)
        layout.addWidget(table)
        layout.addWidget(buttons)
        dialog.exec()

    def _apply(self, group):
        if self.errors or self.pickers[group].currentData() is None:
            return
        before = self._capture_state()
        trace = []
        job, _ = compose(self.job, self.pickers[group].currentData(), group, self.locks, trace=trace)
        self.applied[group] = self.pickers[group].currentText()
        self.bind_job(job)
        self.record_sources(((self.applied[group], change) for change in trace))
        self._push_history(before)
        self.preset_applied.emit()
        self.job_changed.emit()

    def _save(self, group):
        if self.errors:
            return
        name, ok = QInputDialog.getText(self, f'Save {GROUPS[group].lower()} preset', 'Name')
        if not ok or not name.strip():
            return
        name = name.strip()
        if name in presets.all_presets():
            yes = QMessageBox.StandardButton.Yes
            if QMessageBox.question(self, 'Replace preset?', f'Save over “{name}”?') != yes:
                return
        try:
            path = presets.save_preset(name, self.job, group)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, 'Could not save preset', str(error))
            return
        self.refresh_catalog()
        self.pickers[group].setCurrentText(name)
        self.title.emit(f'Saved {name} · {Path(path).name}')

    def _explain(self, key):
        if key == 'mode':
            QMessageBox.information(self, 'Layout mode', f'{self.job.mode}\n\n{MODE.help}')
            return
        current = fields.FIELDS_BY_KEY[key]
        try:
            value, source, _ = explain(self.job, key, self.applied.get(current.group, ''))
            trace = self.origin_trace.get(key, [])
            if trace:
                source = '\n'.join(trace)
            details = f'{current.label} · {value}\n{source}\n\n{self.rows[key].toolTip()}'
        except (OSError, ValueError, KeyError) as error:
            details = str(error)
        QMessageBox.information(self, current.label, details)

    def record_override(self, key, value):
        lines = self.origin_trace.get(key)
        if lines:
            if lines[-1].startswith('Job override · '):
                lines.pop()
            lines.append(f'Job override · {str(value)[:300]}')
            del lines[:-32]

    def record_sources(self, trace):
        for name, change in trace:
            action = 'pinned · kept' if change.pinned else 'unchanged' if change.before == change.after else 'applied'
            value = change.before if change.pinned else change.after
            lines = self.origin_trace.setdefault(change.key, [])
            lines.append(f'{name} · {action} · {str(value)[:300]}')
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
            history_before = self._capture_state()
            if dialog.pin_modules.isChecked() != ('css.module_css' in self.locks):
                self._pin('css.module_css', dialog.pin_modules.isChecked())
            if (edited.content, edited.css) == (self.job.content, self.job.css):
                return
            for key, before, after in (('content.variables', self.job.content.variables, edited.content.variables), ('css.variables', self.job.css.variables, edited.css.variables), ('css.extra_css', self.job.css.extra_css, edited.css.extra_css), ('css.module_css', self.job.css.module_css, edited.css.module_css)):
                if before != after:
                    self.record_override(key, after)
            self.job.content.variables = edited.content.variables
            self.job.css.variables = edited.css.variables
            self.job.css.extra_css = edited.css.extra_css
            self.job.css.module_css = edited.css.module_css
            key = 'css.extra_css'
            self.rows[key].set_value(edited.css.extra_css, key in self.locks)
            self._update_comparisons()
            self._push_history(history_before)
            self.job_changed.emit()
        finally:
            dialog.deleteLater()
