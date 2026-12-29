"""Bottom styling workbench dock and its MainWindow mixin."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDockWidget,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import fields, presets, stylebot
from .ai_panel import AIProposalsPanel
from .css_workbench import CssWorkbenchPanel
from .density import current_metrics
from .editor_session import EditorSession
from .modules_panel import ModulesPanel
from .quick_style import QuickStylePanel
from .stylebot_panel import PdfBlockPicker, resolve_block_selector


class StyleWorkbench(QDockWidget):
    """Dock with Quick style, CSS workbench, Modules and AI styles tabs."""
    field_changed = Signal(str, str)
    inline_changed = Signal(str)
    module_job = Signal(object, object)
    ai_job = Signal(object)
    preset_saved = Signal(str)
    css_preset_requested = Signal(str)
    open_workspace = Signal()
    edit_module = Signal(str)
    message = Signal(str)
    restore_requested = Signal(str, object)
    stylebot_applied = Signal(str, object)
    stylebot_reset = Signal(str)
    pick_requested = Signal(bool)
    gallery_requested = Signal()
    modules_requested = Signal()

    def __init__(self, parent=None):
        super().__init__('Styling workbench', parent)
        self.setObjectName('styleWorkbench')
        self.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        self.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable | QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        self.setMinimumHeight(current_metrics().style_dock_min_height)
        self.session = EditorSession()
        self.quick = QuickStylePanel()
        self.css = CssWorkbenchPanel()
        self.modules = ModulesPanel()
        self.ai = AIProposalsPanel()
        self.quick.bind_session(self.session)
        self.css.bind_session(self.session)
        self.modules.bind_session(self.session)
        self.tabs = QTabWidget()
        self.tabs.setMovable(True)
        for panel, title in ((self.quick, 'Quick edits'), (self.css, 'CSS workbench'), (self.modules, 'Modules'), (self.ai, 'AI styles')):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setMinimumSize(0, 0)
            scroll.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
            scroll.setWidget(panel)
            self.tabs.addTab(scroll, title)
        host = QWidget()
        host_layout = QVBoxLayout(host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(0)
        strip = QWidget()
        strip_layout = QHBoxLayout(strip)
        strip_layout.setContentsMargins(2, 1, 2, 1)
        strip_layout.setSpacing(2)
        self.drag_grip = QLabel('⋮⋮')
        self.drag_grip.setObjectName('dockDragGrip')
        self.drag_grip.setAccessibleName('Workbench drag grip')
        self.drag_grip.setToolTip('Drag dock tabs to reorder or move them between areas')
        strip_layout.addWidget(self.drag_grip)
        strip_layout.addStretch(1)
        self._strip_stretch_index = strip_layout.count() - 1
        self.strip_layout = strip_layout
        self.workflow_strip = strip
        host_layout.addWidget(strip)
        host_layout.addWidget(self.tabs, 1)
        self.setWidget(host)

    def attach_status_widgets(self, doc_widget, summary_widget, status_widget):
        """Move the active document summary and build status into the bottom strip."""
        for widget in (doc_widget, summary_widget, status_widget):
            if widget is None:
                continue
            parent = widget.parentWidget()
            if parent is not None and parent.layout() is not None:
                parent.layout().removeWidget(widget)
            if hasattr(widget, 'setWordWrap'):
                try:
                    widget.setWordWrap(False)
                except RuntimeError:
                    pass
        if doc_widget is not None:
            doc_widget.setMinimumWidth(0)
            doc_widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            doc_widget.setObjectName('document')
            self.strip_layout.insertWidget(self._strip_stretch_index, doc_widget, 1)
        if summary_widget is not None:
            summary_widget.setMinimumWidth(0)
            summary_widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            self.strip_layout.insertWidget(self._strip_stretch_index + 1, summary_widget, 1)
        if status_widget is not None:
            status_widget.setMinimumWidth(0)
            status_widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            self.strip_layout.insertWidget(self._strip_stretch_index + 2, status_widget, 2)
        self._strip_stretch_index = self.strip_layout.count() - 1
        self.quick.field_changed.connect(self.field_changed.emit)
        self.quick.message.connect(self.message.emit)
        self.css.field_changed.connect(self.field_changed.emit)
        self.css.inline_changed.connect(self.inline_changed.emit)
        self.css.open_workspace.connect(self.open_workspace.emit)
        self.css.preset_requested.connect(self.css_preset_requested.emit)
        self.css.preset_saved.connect(self.preset_saved.emit)
        self.css.message.connect(self.message.emit)
        self.css.stylebot_applied.connect(self.stylebot_applied.emit)
        self.css.stylebot_reset.connect(self.stylebot_reset.emit)
        self.css.pick_requested.connect(self.pick_requested.emit)
        self.modules.stack_applied.connect(self.module_job.emit)
        self.modules.edit_requested.connect(self.edit_module.emit)
        self.modules.message.connect(self.message.emit)
        self.ai.apply_requested.connect(self.ai_job.emit)
        self.ai.preset_saved.connect(self.preset_saved.emit)
        self.ai.message.connect(self.message.emit)

    def apply_density(self, metrics=None):
        m = metrics or current_metrics()
        self.setMinimumHeight(m.style_dock_min_height)
        self.updateGeometry()

    def sync_job(self, job, locks=(), *, capture_saved: bool=False):
        self.quick.sync(job, capture_saved=capture_saved)
        self.css.sync(job, capture_saved=capture_saved)
        self.modules.sync_job(job, locks=locks, capture_base=capture_saved)
        self.ai.sync_job(job)

    def capture_saved(self, job):
        self.session.clear_history()
        self.quick.capture_saved(job)
        self.css.capture_saved(job)
        self.modules.capture_base(job)

    def is_dirty(self) -> bool:
        return self.session.dirty()

    def changed_keys(self) -> set[str]:
        return self.session.changed_keys()

    def can_undo(self) -> bool:
        return self.session.can_undo()

    def can_redo(self) -> bool:
        return self.session.can_redo()

    def undo(self) -> bool:
        transaction = self.session.undo()
        if transaction is None:
            return False
        for change in reversed(transaction.changes):
            self.restore_requested.emit(change.key, change.before)
        return True

    def redo(self) -> bool:
        transaction = self.session.redo()
        if transaction is None:
            return False
        for change in transaction.changes:
            self.restore_requested.emit(change.key, change.after)
        return True

class StyleDockMixin:
    """Wire the styling workbench into MainWindow without growing window.py."""

    def _init_modules_dock(self):
        """Host the style-module stack as a first-class right-hand dock ("Modules").

        The panel instance is the one ``style_dock.modules`` already points at; it is
        moved out of the styling workbench's tab strip into the right settings dock
        group, with a View-menu toggle and workspace visibility persistence. State
        and signals stay wired to the shared workbench session.
        """
        panel = self.style_dock.modules
        panel.setMinimumWidth(0)
        panel.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        tabs = self.style_dock.tabs
        for index in range(tabs.count()):
            page = tabs.widget(index)
            if page is panel or (hasattr(page, 'widget') and page.widget() is panel):
                tabs.removeTab(index)
                break
        box = QDockWidget('Modules', self)
        box.setObjectName('modules_dock')
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setWidget(panel)
        self.modules_dock = box
        if hasattr(self, 'workspace_docks'):
            self.workspace_docks['modules'] = box
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, box)
        group = getattr(self, 'style_dock', None)
        if group is not None:
            self.tabifyDockWidget(group, box)
            group.raise_()
        from PySide6.QtWidgets import QMenu
        self.show_modules = box.toggleViewAction()
        self.show_modules.setText('Modules')
        for menu in self.menuBar().findChildren(QMenu):
            if menu.title().replace('&', '').strip().lower() == 'view':
                menu.addAction(self.show_modules)
                break
        return box

    def _init_style_dock(self):
        self.style_dock = StyleWorkbench(self)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.style_dock)
        console = getattr(self, 'console_dock', None)
        if console is not None:
            self.tabifyDockWidget(self.style_dock, console)
            console.show()
        self.style_dock.raise_()
        self.style_dock.attach_status_widgets(getattr(self, 'doc_label', None), getattr(self, 'summary', None), getattr(self, 'status', None))
        if console is not None:
            self.style_dock.raise_()
        self.style_dock.field_changed.connect(self._style_field_changed)
        self.style_dock.inline_changed.connect(self._style_inline_changed)
        self.style_dock.module_job.connect(self._style_module_applied)
        self.style_dock.ai_job.connect(self._style_ai_applied)
        self.style_dock.preset_saved.connect(self._style_preset_saved)
        self.style_dock.css_preset_requested.connect(self._style_css_preset_requested)
        self.style_dock.open_workspace.connect(self.open_css_workspace)
        self.style_dock.edit_module.connect(self._style_edit_module)
        self.style_dock.restore_requested.connect(self._style_restore_value)
        self.style_dock.message.connect(self._report)
        self.style_dock.stylebot_applied.connect(self._stylebot_applied)
        self.style_dock.stylebot_reset.connect(self._stylebot_reset)
        self.style_dock.pick_requested.connect(self._style_pick_requested)
        self.live_block_picker = PdfBlockPicker(self.reader, self)
        self.live_block_picker.block_picked.connect(self._live_block_picked)
        self.settings.job_changed.connect(self._style_job_changed)
        if hasattr(self.settings, 'preset_applied'):
            self.settings.preset_applied.connect(self._style_preset_applied)
        self._style_last_source = '__unset__'
        self._style_track_source(self.source())
        self.style_dock.sync_job(self.job, locks=getattr(self.settings, 'locks', ()), capture_saved=True)
        self._style_add_view_action()
        self.settings.history_changed.connect(self._sync_history_actions)
        self._sync_history_actions(False, False)

    def _sync_history_actions(self, *_args):
        self.undo_action.setEnabled(self.settings.can_undo())
        self.redo_action.setEnabled(self.settings.can_redo())

    def undo(self):
        if self.settings.undo():
            self._report('Undid last setting change')
            return
        if hasattr(self, 'style_dock') and self.style_dock.undo():
            self._report('Undid last style change')
            return
        self._report('Nothing to undo')

    def redo(self):
        if self.settings.redo():
            self._report('Redid setting change')
            return
        if hasattr(self, 'style_dock') and self.style_dock.redo():
            self._report('Redid style change')
            return
        self._report('Nothing to redo')

    def _style_add_view_action(self):
        action = self.style_dock.toggleViewAction()
        action.setText('Styling workbench')
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace('&', '').lower() == 'view':
                menu.addSeparator()
                menu.addAction(action)
                break

    def _style_track_source(self, source):
        if source != getattr(self, '_style_last_source', '__unset__'):
            self._style_last_source = source
            if hasattr(self, 'style_dock'):
                self.style_dock.capture_saved(self.job)

    def _style_field_changed(self, key: str, value: str):
        if key in self.settings.rows:
            self.settings._edit(key, str(value))
            return
        before = self.settings._capture_state()
        try:
            fields.set_value(self.job, key, value)
        except (KeyError, ValueError, TypeError) as error:
            self._report(f'Could not apply {key}: {error}')
            return
        self.settings._push_history(before)
        self.settings.job_changed.emit()

    def _style_job_changed(self):
        if hasattr(self, 'style_dock'):
            self.style_dock.sync_job(self.job, locks=getattr(self.settings, 'locks', ()))

    def _style_pick_requested(self, enabled: bool):
        if enabled and hasattr(self, 'preview') and hasattr(self, 'reader'):
            self.preview.setCurrentWidget(self.reader)
        if hasattr(self, 'live_block_picker') and self.live_block_picker is not None:
            self.live_block_picker.set_enabled(bool(enabled))
        self._report('Pick a block in the Reading PDF' if enabled else 'Stopped block picking')

    def _live_block_picked(self, block):
        description = getattr(block, 'description', '')
        if hasattr(self, 'contextual_panel'):
            self.contextual_panel.show_block_context('', description)
        source = self.source() if hasattr(self, 'source') else ''
        if not source and getattr(self.job, 'inputs', None):
            source = self.job.inputs[0]
        if not source:
            self._report('Add Markdown and refresh the proof before picking a block.')
            return
        selector = resolve_block_selector(self.job, source, block)
        panel = self.style_dock.css.stylebot
        if not selector:
            panel.select_block('', getattr(block, 'description', ''))
            self._report('Could not match that block to the draft HTML; pick inside a text block or type a CSS selector in StyleBot.')
            return
        panel.select_block(selector, description)
        if hasattr(self, 'contextual_panel'):
            self.contextual_panel.show_block_context(selector, description)
        self.style_dock.tabs.setCurrentWidget(self.style_dock.css)
        self.style_dock.css.inner.setCurrentWidget(panel)
        self._report(f'Block selected · {selector}')

    def _stylebot_apply(self, selector: str, values, *, reset: bool=False):
        before = self.settings._capture_state()
        try:
            if reset:
                css = stylebot.remove_block(self.job.css.extra_css, selector)
                self.job.css.extra_css = css
            else:
                css = stylebot.apply_to_job(self.job, selector, values)
        except (ValueError, KeyError) as error:
            self._report(f'StyleBot: {error}')
            return
        row = self.settings.rows.get('css.extra_css')
        if row is not None:
            row.set_value(css, 'css.extra_css' in self.settings.locks)
        self.settings.record_override('css.extra_css', css)
        self.settings._push_history(before)
        self.settings.job_changed.emit()
        if reset:
            self._report(f'StyleBot: reset block {selector}')
            if hasattr(self, 'record_activity'):
                self.record_activity('stylebot', f'StyleBot · {selector}', 'reset block')
        else:
            count = len([value for value in (values or {}).values() if str(value).strip()])
            self._report(f'StyleBot: {count} declaration(s) applied to {selector}')
            if hasattr(self, 'record_activity'):
                self.record_activity('stylebot', f'StyleBot · {selector}', f'{count} declaration(s)')

    def _stylebot_applied(self, selector: str, values):
        self._stylebot_apply(selector, values)

    def _stylebot_reset(self, selector: str):
        self._stylebot_apply(selector, {}, reset=True)

    def _style_inline_changed(self, text: str):
        before = self.settings._capture_state()
        self.job.css.extra_css = text
        row = self.settings.rows.get('css.extra_css')
        if row is not None:
            row.set_value(text, 'css.extra_css' in self.settings.locks)
        self.settings.record_override('css.extra_css', text)
        self.settings._push_history(before)
        self.settings.job_changed.emit()
        if hasattr(self, 'record_activity'):
            self.record_activity('css', 'Inline CSS', f'{len(str(text or ""))} char(s)')

    def _style_module_applied(self, job, trace):
        if self.settings.errors:
            self._report('Correct highlighted settings before applying style modules.')
            return
        before = self.settings._capture_state()
        self.settings.bind_job(job)
        if trace:
            self.settings.record_sources(trace)
        self.settings._push_history(before)
        self.style_dock.sync_job(job, locks=self.settings.locks)
        self.refresh()
        count = sum((1 for _name, change in trace or [] if not change.pinned))
        self._report(f'Applied module stack · {count} setting change(s)')
        if hasattr(self, 'record_activity'):
            self.record_activity('module', 'Style modules', f'{count} setting change(s)')

    def _style_ai_applied(self, job):
        before = self.settings._capture_state()
        self.settings.bind_job(job)
        self.settings._push_history(before)
        self.style_dock.sync_job(job, locks=self.settings.locks, capture_saved=True)
        self.refresh()
        self._report('Applied AI style preset')

    def _style_preset_saved(self, name: str):
        self.settings.refresh_catalog()
        self.style_dock.css.refresh_presets()

    def _style_css_preset_requested(self, name: str):
        if self.settings.errors:
            self._report('Correct highlighted settings before applying a CSS preset.')
            return
        before = self.settings._capture_state()
        try:
            job = presets.apply_to_job(self.job, presets.get_preset(name), 'css', locks=self.settings.locks)
        except (ValueError, KeyError, OSError) as error:
            self._report(f'Could not apply CSS preset: {error}')
            return
        self.settings.bind_job(job)
        self.settings._push_history(before)
        self.style_dock.sync_job(job, locks=self.settings.locks)
        self.refresh()
        self._report(f'Applied CSS preset · {name}')

    def _style_preset_applied(self):
        self.style_dock.capture_saved(self.job)

    def _style_restore_value(self, key: str, value):
        if key.startswith('quick.override.'):
            field_key = key[len('quick.override.'):]
            self._style_field_changed(field_key, '' if value is None else str(value))
        elif key.startswith('quick.slider.'):
            field_key = key[len('quick.slider.'):]
            rendered = '' if value is None else f'{float(value):g}'
            self._style_field_changed(field_key, rendered)
        elif key.startswith('css.override:'):
            name = key.split(':', 1)[1]
            self._style_field_changed('css.var.' + name.lstrip('-'), '' if value is None else str(value))
        elif key == 'css.inline':
            self._style_inline_changed('' if value is None else str(value))
        elif key == 'modules.enabled':
            panel = self.style_dock.modules
            panel.restore_enabled(value)
            panel.apply_stack()

    def _style_edit_module(self, name: str):
        if self.settings.errors:
            self._report('Correct highlighted settings before editing a style module.')
            return
        from PySide6.QtWidgets import QDialog

        from . import style_modules
        dialog = style_modules.StyleModules(self, self.job, self.settings.locks, can_compare=False, preset_name=name)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted and dialog.updated_job is not None:
                changes = []
                presets_name = dialog.preset.currentText()
                presets.compose_module(self.job, dialog.preset.currentData(), self.settings.locks, trace=changes)
                self.settings.bind_job(dialog.updated_job)
                self.settings.record_sources(((presets_name, item) for item in changes))
                self.style_dock.sync_job(dialog.updated_job, locks=self.settings.locks)
                self.refresh()
                self._report(f'Edited style module · {presets_name}')
        finally:
            dialog.deleteLater()
