"""Qt desktop workbench for planning, previewing, building and sending PDFs."""
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from PySide6.QtCore import QSettings, Qt, QTimer, Slot
from PySide6.QtPrintSupport import QPrinterInfo
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
)
from PySide6.QtWidgets import QFileDialog as QFileDialog
from PySide6.QtWidgets import QInputDialog as QInputDialog

from .. import pipeline, printout
from ..desktop_state import revision, stamps_current
from . import calibration
from .activity_timeline import ActivityTimelineMixin
from .ai_copilot import AICopilotMixin
from .block_shelf import BlockShelfMixin
from .command_palette import CommandPaletteMixin
from .comparison import ProofComparison
from .contextual_properties import ContextualPropertiesMixin
from .diagnostics_report import show_diagnostics_report
from .dock_variants import DockVariantsMixin
from .drop_zones import DropZonesMixin
from .extra_panels import ExtraPanelsMixin
from .file_tools import FileActionsMixin
from .gallery_dock import GalleryDockMixin
from .inspect_dock import InspectDockMixin
from .layout_lock import LayoutLockMixin
from .layout_variants import LayoutVariantsMixin
from .live_square import LiveSquarePane
from .live_type import LiveTypePane
from .merge_planner import MergePlannerMixin
from .metric_dashboard import MetricDashboardMixin
from .module_composer import ModuleComposerMixin
from .more_dock import ContextTabsMixin
from .preflight_panel import PreflightPanel
from .preview import PdfPane, PreviewPane, ProofPair, SheetMap
from .print_dialog import PrintConfirmation
from .proof_diff_overlay import ProofDiffMixin
from .proof_page_rail import ProofPageRailMixin
from .proof_work import EXCLUSIVE_WORK, ProofWorkMixin
from .reference_studio import ReferenceStudioMixin
from .resize_handles import ResizeHandleMixin
from .settings import SettingsPanel
from .settings_recent import RecentChangesMixin
from .sidebar_columns import SidebarColumnsMixin
from .sidebar_peek import SidebarPeekMixin
from .style_dock import StyleDockMixin
from .tab_density import TabDensityMixin
from .tab_extras import TabExtrasMixin
from .tab_order import TabOrderMixin
from .tab_stacks import TabStacksMixin
from .theme_studio import ThemeStudioMixin
from .time_machine import TimeMachineMixin
from .vivliostyle_panel import VivliostyleDockMixin
from .window_chrome import (
    _find_on_sheet,
    _layout,
    _menu,
    _open_finding,
    _open_reader,
    _open_sheet,
    _open_table_finding,
    _set_ui_density,
    _show_assembly,
    find_in_pdf,
    show_accessibility,
    show_shortcuts,
)
from .work import Finished, ProofCache, Request, Worker, canonical, draft, full_proof
from .workbench_ribbon import WorkbenchRibbonMixin
from .workspace_center import WorkspaceCenterMixin
from .workspace_hud import WorkspaceHotkeyMixin
from .workspace_layouts import (
    _autosave_workspace,
    _quick_workspace,
    manage_workspace_layouts,
    restore_autosave,
    restore_autosave_files,
    save_autosave,
    save_workspace_layout,
)

BUILD_STAGES = {'start': (0, 'Preparing document'), 'layout': (0, 'Preparing Markdown and CSS'), 'render': (1, 'Rendering reading pages'), 'pdf': (2, 'Checking page geometry'), 'pages': (3, 'Imposing sheets'), 'impose': (4, 'Checking and saving PDFs'), 'done': (5, 'PDF saved'), 'failed': (5, 'Build failed')}
BUILD_STEPS = 5

class MainWindow(ProofWorkMixin, StyleDockMixin, GalleryDockMixin, ExtraPanelsMixin, ContextualPropertiesMixin, RecentChangesMixin, TabStacksMixin, WorkbenchRibbonMixin, ActivityTimelineMixin, TimeMachineMixin, MetricDashboardMixin, BlockShelfMixin, ProofPageRailMixin, ProofDiffMixin, ReferenceStudioMixin, MergePlannerMixin, ModuleComposerMixin, AICopilotMixin, LayoutVariantsMixin, SidebarPeekMixin, WorkspaceHotkeyMixin, DockVariantsMixin, WorkspaceCenterMixin, CommandPaletteMixin, SidebarColumnsMixin, TabDensityMixin, ThemeStudioMixin, TabExtrasMixin, DropZonesMixin, InspectDockMixin, ContextTabsMixin, TabOrderMixin, LayoutLockMixin, ResizeHandleMixin, VivliostyleDockMixin, FileActionsMixin, QMainWindow):
    _layout = _layout
    _menu = _menu
    show_shortcuts = show_shortcuts
    show_accessibility = show_accessibility
    _find_on_sheet = _find_on_sheet
    _open_reader = _open_reader
    _open_sheet = _open_sheet
    _open_finding = _open_finding
    _open_table_finding = _open_table_finding
    _show_assembly = _show_assembly
    find_in_pdf = find_in_pdf
    set_ui_density = _set_ui_density
    save_workspace_layout = save_workspace_layout
    manage_workspace_layouts = manage_workspace_layouts
    _quick_workspace = _quick_workspace
    _autosave_workspace = _autosave_workspace
    show_diagnostics_report = show_diagnostics_report
    def __init__(self, job):
        super().__init__()
        self.setWindowTitle('mdprint')
        self.setAcceptDrops(True)
        self.resize(1600, 920)
        self.setMinimumSize(760, 560)
        if QSettings.defaultFormat() != QSettings.Format.NativeFormat:
            self.preferences = QSettings(QSettings.defaultFormat(), QSettings.Scope.UserScope, 'mdprint', 'Qt desktop')
        else:
            self.preferences = QSettings('mdprint', 'Qt desktop')
        from .density import DEFAULT_DENSITY, normalise_density
        from .theme import set_density
        self.density_name = normalise_density(self.preferences.value('ui_density', DEFAULT_DENSITY))
        active_app = QApplication.instance()
        if active_app is not None and normalise_density(active_app.property('mdprint_density')) != self.density_name:
            set_density(self.density_name, active_app)
        self._responsive_hid_documents = False
        self.proofs = TemporaryDirectory(prefix='mdprint-proof-', ignore_cleanup_errors=True)
        self.proof_cache = ProofCache()
        self.worker = Worker(self)
        self.worker.finished.connect(self._work_finished, Qt.ConnectionType.QueuedConnection)
        self.worker.progress.connect(self._report, Qt.ConnectionType.QueuedConnection)
        self.worker.build_progress.connect(self._update_build_progress, Qt.ConnectionType.QueuedConnection)
        self.active = set()
        self.build_request = None
        self.finished: dict[str, Finished] = {}
        self.previous: dict[str, Finished] = {}
        self.finished_revisions: dict[str, tuple] = {}
        self.print_after = False
        self.draft_key = None
        self.draft_cancel = Event()
        self.draft_dependencies = ()
        self.displayed_draft = None
        self.automatic_proof = None
        self.style_sample_cancel = Event()
        self.style_sample_request = None
        self.proof_review = None
        self.presented_source = ''
        self.last_revision = None
        self.plan_geometry = None
        self.reader_geometry = None
        job.inputs = [canonical(item) for item in job.inputs]
        self.settings = SettingsPanel(job)
        self.imposition_settings = self.settings.imposition_sidebar
        self.style_settings = self.settings.style_sidebar
        self.blocks_settings = self.settings.blocks_sidebar
        self.document_settings = self.settings.document_sidebar
        self.settings.job_changed.connect(self.refresh)
        self.settings.title.connect(self._report)
        self.settings.ai_style_requested.connect(self.create_ai_style)
        self.settings.style_gallery_requested.connect(self.choose_style)
        self.settings.css_workspace_requested.connect(self.open_css_workspace)
        self.settings.job_changed.connect(self._refresh_live_sample)
        self.settings.job_changed.connect(self._refresh_live_square)
        self.items = QListWidget()
        self.items.setAccessibleName('Markdown documents')
        self.items.currentRowChanged.connect(lambda _: self.refresh())
        self.status = QLabel('Add Markdown to begin')
        self.status.setObjectName('status')
        self.status.setWordWrap(True)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.heading = QLabel('mdprint')
        self.heading.setObjectName('heading')
        self.doc_label = QLabel()
        self.doc_label.setWordWrap(True)
        self.doc_label.setObjectName('document')
        self.sheet = PdfPane()
        self.reader = PdfPane()
        self.live = LiveTypePane()
        self.live.refresh(job)
        self.live_square = LiveSquarePane()
        self.live_square.refresh(job)
        self.map = SheetMap()
        self.map.reader_requested.connect(self._open_reader)
        self.map.sheet_requested.connect(self._open_sheet)
        self.map.assembly_requested.connect(self._show_assembly)
        self.preview = PreviewPane()
        self.preview.add_action('Find on sheet', self._find_on_sheet)
        self.preflight = PreflightPanel(self._open_finding, self.settings.focus_field, self._open_table_finding)
        for widget, title in ((self.sheet, 'Sheet PDF'), (self.reader, 'Reading PDF'), (self.map, 'Sheet map'), (self.preflight, 'Preflight')):
            self.preview.addTab(widget, title)
        self.proof_pair = ProofPair()
        self.pair_tab = self.preview.addTab(self.proof_pair, 'Reader & sheet')
        self.before_after = ProofComparison()
        self.before_tab = self.preview.addTab(self.before_after, 'Before / after')
        self.preview.hide_tab(self.before_tab)
        self.preview.add_inspect('Reader & sheet', self.proof_pair)
        self.preview.add_inspect('Before / after', self.before_after)
        self.proof_progress = QProgressBar(visible=False, textVisible=False, maximum=0)
        self.proof_progress.setAccessibleName('Rendering the reader and sheet proofs')
        self.proof_progress.setFixedHeight(5)
        self.build_progress = QProgressBar(visible=False, maximum=0)
        self.build_progress.setAccessibleName('Build progress')
        self.scope = QComboBox()
        self.scope.setAccessibleName('Multiple document output')
        self.scope.addItem('Combine into one PDF', True)
        self.scope.addItem('Separate PDFs', False)
        self.scope.currentIndexChanged.connect(self._set_scope)
        self.auto = QCheckBox('Auto draft')
        self.auto.setChecked(True)
        self.auto.toggled.connect(self.refresh)
        self.build_button = QPushButton('Build && preview')
        self.build_button.setObjectName('primary')
        self.build_button.clicked.connect(self.build)
        self.print_button = QPushButton('Print…')
        self.print_button.clicked.connect(self.print_current)
        self.timer = QTimer(self, singleShot=True, interval=500)
        self.timer.timeout.connect(self._start_draft)
        self.watch = QTimer(self, interval=700)
        self.watch.timeout.connect(self._poll)
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setAccessibleName('Build activity log')
        self.log.document().setMaximumBlockCount(300)
        self.log.setMaximumHeight(120)
        self.log.hide()
        self._layout()
        from .responsive_layout import apply_responsive
        apply_responsive(self, self.width())
        self._menu()
        self._init_style_dock()
        self._init_modules_dock()
        self._init_vivliostyle_dock()
        self._init_gallery_dock()
        self._init_inspect_dock()
        self._init_more_dock()
        self._init_extra_panels()
        self._init_contextual_properties()
        self._init_recent_changes()
        self._init_tab_order()
        self._init_tab_extras()
        self._init_layout_controls()
        self._init_dock_variants()
        self._init_workspace_center()
        self._init_workspace_hud()
        self._init_command_palette()
        self._init_sidebar_columns()
        self._init_tab_density()
        self._init_theme_studio()
        self._init_tab_stacks()
        self._init_sidebar_peek()
        self._init_activity_timeline()
        self._init_time_machine()
        self._init_workbench_ribbon()
        self._init_metric_dashboard()
        self._init_block_shelf()
        self._init_proof_page_rail()
        self._init_proof_diff()
        self._init_reference_studio()
        self._init_merge_planner()
        self._init_module_composer()
        self._init_ai_copilot()
        self._init_layout_variants()
        self._init_drop_zones()
        self._init_resize_handles()
        self._sync_inputs()
        from .workspace_layouts import ensure_defaults
        ensure_defaults(self)
        restored = restore_autosave(self)
        if restored is not None:
            if not self.job.inputs and restored['files']:
                restore_autosave_files(self, restored)
            self._report('Recovered workspace after an unexpected last session.' if restored['crashed'] else 'Restored last workspace.')
        else:
            geometry = self.preferences.value('geometry')
            if geometry:
                self.restoreGeometry(geometry)
            if int(self.preferences.value('layout_version', 0, type=int) or 0) >= 5:
                layout = self.preferences.value('panels')
                if layout:
                    self.panels.restoreState(layout)
        from .responsive_layout import apply_compact
        apply_compact(self, bool(self.preferences.value('compact_layout', False, type=bool)))
        self.preferences.setValue('workspace_autosave/clean', False)
        self.preferences.sync()
        self.autosave_timer = QTimer(self, interval=15000)
        self.autosave_timer.timeout.connect(self._autosave_workspace)
        self.autosave_timer.start()
        tabs = getattr(self.preview, 'tabs', None)
        if tabs is not None and hasattr(tabs, 'currentChanged'):
            tabs.currentChanged.connect(lambda _index: self._autosave_workspace())
        self.watch.start()
        self.refresh()

    @property
    def job(self):
        return self.settings.job
    def _start_draft(self):
        if getattr(self, '_closing', False) or self.active or self.settings.errors or (not self.source()) or self._current() or (self.plan_geometry is None):
            return
        request = Request.capture(self.job, self.source())
        cancel = self.draft_cancel = Event()
        if request.job.renderer == 'vivliostyle':
            self.active.add('proof')
            self.proof_progress.show()
            self._report('Rendering reader and sheet proofs…')
            workspace = self.proofs.name
            self.worker.start('proof', request, lambda queued: full_proof(queued, workspace, cancel.is_set))
            return
        self.active.add('draft')
        self._report('Rendering draft…')
        self.worker.start('draft', request, lambda queued: draft(queued, cancel.is_set))
    def build(self):
        current = self._current()
        if self._can_reuse(current) and (not EXCLUSIVE_WORK & self.active):
            self.refresh()
            self.preview.setCurrentWidget(self.proof_pair if self.job.renderer == 'vivliostyle' else self.sheet)
            self._report(f'Current proof · {Path(current.result.print_pdf).name}')
            return
        self._start_build()
    def _can_reuse(self, current):
        if not current:
            return False
        result = current.result
        extras = [result.css_path, result.job_path, result.instructions_path]
        if self.job.keep_html:
            extras.append(result.html_path)
        if self.save_extras.isChecked() or self.job.keep_html:
            return all((path and Path(path).is_file() for path in extras))
        return True
    def _start_build(self, print_after=False, all_files=False):
        if self.settings.errors or self.plan_geometry is None or EXCLUSIVE_WORK & self.active:
            return
        self.timer.stop()
        self.draft_cancel.set()
        request = Request.capture(self.job, self.source(), all_files=all_files)
        self.print_after = print_after
        self.build_request = request
        self.active.add('build')
        count = 1 if request.job.combine else len(request.job.inputs)
        self.build_progress.setRange(0, count * BUILD_STEPS)
        self.build_progress.setValue(0)
        self.build_progress.setFormat('Preparing build…')
        self.build_progress.setToolTip('')
        self._report('Building PDF…')
        self.refresh()
        extras = self.save_extras.isChecked() or request.job.keep_html
        self._metric_build_start = time.perf_counter()
        self.worker.start('build', request, lambda queued: self._build_outputs(queued, extras))
    def _build_outputs(self, request, extras):
        request.job.open_after = False
        results = pipeline.build_job(request.job, emit_extras=extras, proof_dir=Path(self.proofs.name), track_table_sources=True, progress=lambda step, detail: self.worker.progress.emit(f'{step} · {detail}'), document_progress=lambda index, total, name, stage: self.worker.build_progress.emit(request, index, total, name, stage))
        outputs = [Finished.capture(result) for result in results if result.print_pdf]
        warnings = [f'{Path(result.source).name} · {warning}' for result in results for warning in result.warnings]
        return (outputs, warnings, len(results) - len(outputs))
    @Slot(object, int, int, str, str)
    def _update_build_progress(self, request, index, total, name, stage):
        if request is not self.build_request or 'build' not in self.active or stage not in BUILD_STAGES:
            return
        step, label = BUILD_STAGES[stage]
        value = index * BUILD_STEPS + step
        if value >= self.build_progress.value():
            self.build_progress.setValue(value)
            self.build_progress.setFormat(f'PDF {index + 1} of {total} · {label}')
            self.build_progress.setToolTip(name)
    @Slot(str, object, object, str)
    def _work_finished(self, action, request, payload, error):
        if action == 'build':
            started = getattr(self, '_metric_build_start', None)
            if started is not None:
                self.last_build_seconds = max(0.0, time.perf_counter() - started)
                self._metric_build_start = None
        if action == 'candidate-review':
            self._show_proof_review(request, payload, error)
            return
        if action == 'style-sample':
            pending = self.style_sample_request
            if pending and pending[0] is request:
                pending[1].show_sample(pending[2], payload, error)
            return
        self.active.discard(action)
        matches = revision(self.job, source=request.source) == request.revision and (not self.settings.errors)
        if action == 'proof':
            selected = matches and self.source() == request.source and (not EXCLUSIVE_WORK & self.active)
            if payload:
                item, scratch = payload
                if selected and item.files_current():
                    result = item.result
                    reader = result.reader_pdf or result.print_pdf
                    self._show_documents(result.print_pdf, reader, request.source)
                    self._discard_automatic_proof()
                    self.automatic_proof = (item, scratch)
                    self.draft_key = self.displayed_draft = (request.revision, request.source)
                    self.draft_dependencies = item.dependencies
                    self._report('Full proof ready')
                else:
                    scratch.cleanup()
            elif selected and error:
                self.draft_key = (request.revision, request.source)
                self._report(f'Proof unavailable · {error}')
        elif action == 'draft':
            if matches and self.source() == request.source and (payload is not None or error):
                self.draft_key = (request.revision, request.source)
                if not error and (not EXCLUSIVE_WORK & self.active):
                    path, self.draft_dependencies = payload
                    if not stamps_current(self.draft_dependencies):
                        self.draft_key = None
                        self.refresh()
                        return
                    was_empty = not self.sheet.path and (not self.reader.path)
                    if was_empty or not self.sheet.path:
                        self.sheet.status.setText('Build & preview to see the exact sheet PDF.')
                    self.reader.open(path, keep_position=not was_empty)
                    self.live.refresh(self.job)
                    self.reader_geometry = self.plan_geometry
                    if was_empty and self.preview.currentWidget() == self.sheet:
                        self.preview.setCurrentWidget(self.reader)
                    self.displayed_draft = self.draft_key
            if not EXCLUSIVE_WORK & self.active and (payload is not None or error):
                self._report(f'Draft unavailable · {error}' if error else 'Draft ready')
        elif action == 'build':
            self.build_request = None
            print_after, self.print_after = (self.print_after, False)
            if error:
                self._report(f'Build failed · {error}')
            else:
                outputs, warnings, failed = payload
                for warning in warnings:
                    self.log.appendPlainText(warning)
                built = {canonical(item.result.source): item for item in outputs}
                for source, item in built.items():
                    if source in self.finished:
                        self.previous[source] = self.finished[source]
                    self.finished[source] = item
                    known = request.result_revisions.get(source)
                    if known is None:
                        known = revision(request.job, source=source)
                    self.finished_revisions[source] = known
                if matches and self.source() in built:
                    target = self.proof_pair if request.job.renderer == 'vivliostyle' else self.sheet
                    self.preview.setCurrentWidget(target)
                amount = f"{len(outputs)} PDF{('' if len(outputs) == 1 else 's')}"
                summary = f'Built {amount}' if matches else f'Saved {amount} earlier'
                if failed:
                    summary += f' · {failed} failed. See Build activity.'
                elif warnings:
                    summary += f" · {len(warnings)} notice{('' if len(warnings) == 1 else 's')}"
                self._report(summary)
                if print_after and matches and (self.source() == request.source) and self._current():
                    self.refresh()
                    self.print_current()
        elif action == 'density':
            if error:
                self._report(f'Comparison unavailable · {error}')
            elif matches and self.source() == request.source:
                self._report('Column counts measured')
                self._choose_density(payload)
            else:
                self._report('The job changed during comparison.')
        elif action == 'budget':
            if error:
                self._report(f'Comparison unavailable · {error}')
            elif payload:
                try:
                    if matches and self.source() == request.source:
                        self._report('Layout proofs ready to compare')
                        self._choose_budget(request, payload)
                    else:
                        self._report('The job changed during comparison.')
                finally:
                    payload.close()
            elif not matches:
                self._report('The job changed during comparison.')
        elif action == 'table-flow':
            try:
                if error:
                    self._report(f'Comparison unavailable · {error}')
                elif not matches or self.source() != request.source or (not payload.files_current()):
                    self._report('The job or one of its resources changed during comparison.')
                else:
                    self._report('Wide-table flow proofs ready to compare')
                    self._choose_table_flow(request, payload)
            finally:
                if payload:
                    payload.close()
        elif action == 'print':
            if error:
                self._report(f'Print failed · {error}')
            else:
                self._report(payload[0]['message'] if payload else 'No PDF sent')
        if hasattr(self, 'metric_dashboard'):
            self.metric_dashboard.refresh_metrics()
        self.refresh()
    def print_current(self):
        if self.settings.errors or not self.source() or EXCLUSIVE_WORK & self.active:
            return
        item = self._current()
        if item is None:
            yes = QMessageBox.StandardButton.Yes
            if QMessageBox.question(self, 'Rebuild and print?', 'Build the current job before reviewing the print settings?') == yes:
                self._start_build(print_after=True)
            return
        dialog = PrintConfirmation(self, item.result.print_pdf, self.job)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if item.result.content_findings:
            findings = item.result.content_findings
            messages = '\n'.join((message for _, message in findings[:8]))
            if len(findings) > 8:
                messages += f'\nSee Preflight for {len(findings) - 8} more findings.'
            confirm = QMessageBox.question(self, 'Print despite proof findings?', f'{messages}\n\nSend this PDF to the selected printer?', defaultButton=QMessageBox.StandardButton.No)
            if confirm != QMessageBox.StandardButton.Yes:
                return
        if self._current() is not item:
            self._report('The PDF changed while reviewing print settings. Review it again.')
            return
        printer, copies, paper = dialog.values()
        calibrated = calibration.applied_printer(self.job)
        if calibrated and calibrated != (printer or QPrinterInfo.defaultPrinterName()):
            self._report(f'This proof is calibrated for {calibrated}. Select that printer or rebuild with another profile.')
            return
        request = Request.capture(self.job, self.source())
        self.active.add('print')
        self._report('Sending PDF to printer…')
        self.refresh()
        def send(queued):
            if revision(queued.job, source=queued.source) != queued.revision or not item.files_current():
                raise RuntimeError('The PDF or its source changed before printing.')
            return printout.print_job_results(queued.job, [item.result], printer=printer, copies=copies, paper=paper)
        self.worker.start('print', request, send)
    def _refresh_live_sample(self):
        live = getattr(self, 'live', None)
        if live is not None and hasattr(live, 'refresh') and getattr(self, 'job', None) is not None:
            live.refresh(self.job)
    def _refresh_live_square(self):
        square = getattr(self, 'live_square', None)
        if square is not None and hasattr(square, 'refresh') and getattr(self, 'job', None) is not None:
            square.refresh(self.job)
    def _update_section_modes(self):
        settings = getattr(self, 'settings', None)
        if settings is None:
            return
        for view in getattr(settings, 'sidebar_views', []):
            if hasattr(view, 'update_section_mode'):
                view.update_section_mode()
    def showEvent(self, event):
        super().showEvent(event)
        from .responsive_layout import apply_responsive
        timer = getattr(self, '_responsive_timer', None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(0)
            timer.timeout.connect(lambda: (apply_responsive(self, self.width()), self._update_section_modes()) if hasattr(self, '_layout') else None)
            self._responsive_timer = timer
        timer.start()
    def resizeEvent(self, event):
        super().resizeEvent(event)
        from .responsive_layout import apply_responsive
        apply_responsive(self, event.size().width())
        self._update_section_modes()
    def closeEvent(self, event):
        if self.active & EXCLUSIVE_WORK:
            self._report('Wait for the current operation to finish before closing.')
            event.ignore()
            return
        self._closing = True
        self.timer.stop()
        self.draft_cancel.set()
        self.style_sample_cancel.set()
        self._cancel_proof_review()
        self.watch.stop()
        if hasattr(self, 'autosave_timer'):
            self.autosave_timer.stop()
        save_autosave(self, clean=True)
        self.preferences.setValue('geometry', self.saveGeometry())
        self.preferences.setValue('panels', self.panels.saveState())
        self.preferences.setValue('layout_version', 5)
        self.worker.shutdown()
        self.sheet.open(None)
        self.reader.open(None)
        self.live.clear()
        self.proof_pair.open(None, None, keep_position=False)
        self._discard_automatic_proof()
        self.proofs.cleanup()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        for name in ('_tab_bind_timer', '_tab_refresh_timer', '_tab_labels_timer', '_tab_overflow_timer', '_sidebar_restore_timer', '_sidebar_save_timer', '_responsive_timer', 'workspace_hud_timer', '_peek_restore_timer', '_peek_hide_timer'):
            timer = getattr(self, name, None)
            if timer is not None:
                timer.stop()
        event.accept()
