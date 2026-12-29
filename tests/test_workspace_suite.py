"""Consolidated behaviour suite: workspace (3 original module(s)).
Sources: test_workspace_features.py, test_workspace_layouts.py, test_ui_density.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import importlib.util
    import os
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import patch
    def have_qt():
        try:
            return importlib.util.find_spec('PySide6.QtWidgets') is not None
        except ModuleNotFoundError:
            return False
    @unittest.skipUnless(have_qt(), 'install mdprint[qt] for workspace feature tests')
    class WorkspaceAutosaveUnitTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-workspace-feature-tests'])
        def _window(self):
            from PySide6.QtCore import Qt
            from PySide6.QtWidgets import QLabel, QListWidget, QMainWindow, QSplitter, QTabWidget
            window = QMainWindow(); window.resize(900, 600)
            window.panels = QSplitter(Qt.Orientation.Horizontal); window.panels.addWidget(QLabel('documents'))
            window.panels.addWidget(QLabel('settings')); window.setCentralWidget(window.panels)
            window.preview = QTabWidget(); window.preview.addTab(QLabel('Sheet'), 'Sheet PDF')
            window.preview.addTab(QLabel('Reader'), 'Reading PDF'); window.items = QListWidget()
            window.items.addItem('a.md'); window.items.addItem('b.md')
            window.items.setCurrentRow(1); window.job = SimpleNamespace(inputs=['a.md', 'b.md'])
            return window
        def test_autosave_roundtrip_files_row_tab_and_crash_flag(self):
            from PySide6.QtCore import QSettings

            from mdprint.qt_gui import workspace_layouts as ui
            with tempfile.TemporaryDirectory() as tmp:
                prefs = QSettings(str(Path(tmp) / 'prefs.ini'), QSettings.Format.IniFormat); window = self._window()
                self.addCleanup(window.deleteLater); window.preview.setCurrentIndex(1)
                self.assertTrue(ui.save_autosave(window, prefs, clean=False)); restored_window = self._window()
                self.addCleanup(restored_window.deleteLater); restored_window.preview.setCurrentIndex(0)
                restored_window.items.setCurrentRow(0); info = ui.restore_autosave(restored_window, prefs)
                self.assertIsNotNone(info); self.assertTrue(info['crashed'])
                self.assertEqual(info['files'], ['a.md', 'b.md']); self.assertEqual(info['row'], 1)
                self.assertEqual(restored_window.preview.currentIndex(), 1); self.assertEqual(restored_window.items.currentRow(), 1)
                ui.save_autosave(window, prefs, clean=True); second = ui.restore_autosave(restored_window, prefs)
                self.assertFalse(second['crashed']); self.assertTrue(second['clean'])
        def test_restore_autosave_files_skips_missing_paths(self):
            from PySide6.QtCore import QSettings

            from mdprint.qt_gui import workspace_layouts as ui
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); keep = root / 'keep.md'
                keep.write_text('# Keep\n', encoding='utf-8'); prefs = QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat)
                window = self._window(); self.addCleanup(window.deleteLater)
                window.job = SimpleNamespace(inputs=[str(keep), str(root / 'gone.md')]); ui.save_autosave(window, prefs)
                target = self._window(); self.addCleanup(target.deleteLater)
                target.job = SimpleNamespace(inputs=[]); calls = []
                target._sync_inputs = lambda row=0: calls.append(row); info = ui.restore_autosave(target, prefs)
                paths = ui.restore_autosave_files(target, info); self.assertEqual(paths, [str(keep)])
                self.assertEqual(target.job.inputs, [str(keep)]); self.assertEqual(calls, [1])
                ui.clear_autosave(prefs); self.assertIsNone(ui.restore_autosave(target, prefs))
        def test_compact_layout_narrows_sidebar_labels_without_docks(self):
            from PySide6.QtCore import Qt
            from PySide6.QtWidgets import QLabel, QMainWindow, QPushButton, QSplitter

            from mdprint.qt_gui.responsive_layout import apply_compact
            window = QMainWindow(); self.addCleanup(window.deleteLater)
            window.resize(1200, 700); window.panels = QSplitter(Qt.Orientation.Horizontal)
            window.documents_panel = QLabel('Documents'); window.settings = QLabel('Settings')
            window.log = QLabel('Log'); window.panels.addWidget(window.documents_panel)
            window.panels.addWidget(QLabel('Center')); window.panels.addWidget(window.settings)
            window.setCentralWidget(window.panels); window.show()
            button = QPushButton('Add Markdown…'); window._compact_buttons = [(button, 'Add Markdown…', 'Add +')]
            self.assertTrue(apply_compact(window, True)); self.assertEqual(button.text(), 'Add +')
            self.assertEqual(window.documents_panel.maximumWidth(), 16777215); self.assertEqual(window.settings.maximumWidth(), 16777215)
            self.assertLess(window.panels.sizes()[0], 200); self.assertFalse(apply_compact(window, False))
            self.assertEqual(button.text(), 'Add Markdown…'); self.assertGreater(window.documents_panel.maximumWidth(), 190)
    @unittest.skipUnless(have_qt(), 'install mdprint[qt] for workspace feature tests')
    class WorkspaceFullWindowTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-workspace-window-tests'])
        def setUp(self):
            from PySide6.QtCore import QSettings
            self.root = Path(tempfile.mkdtemp()); self.addCleanup(lambda: __import__('shutil').rmtree(self.root, ignore_errors=True))
            prefs_file = self.root / 'qt-prefs.ini'
            class LocalSettings:
                Format = QSettings.Format; Scope = QSettings.Scope
                @staticmethod
                def defaultFormat():
                    return QSettings.defaultFormat()
                def __new__(cls, *_args, **_kwargs):
                    return QSettings(str(prefs_file), QSettings.Format.IniFormat)
            self.settings_patch = patch('mdprint.qt_gui.window.QSettings', new=LocalSettings); self.settings_patch.start()
            self.addCleanup(self.settings_patch.stop); self.env = patch.dict(os.environ, {'MDPRINT_PRESETS': str(self.root / 'presets.json'), 'MDPRINT_LOCKS': str(self.root / 'locks.json'), 'MDPRINT_ACTIVITY': str(self.root / 'activity.jsonl'), 'MDPRINT_PREFS': str(self.root / 'prefs.json')})
            self.env.start(); self.addCleanup(self.env.stop)
        def _window(self):
            from mdprint import presets
            from mdprint.qt_gui.window import MainWindow
            window = MainWindow(presets.default_job()); window.resize(1400, 900)
            window.show(); self.app.processEvents()
            self.addCleanup(window.deleteLater); self.addCleanup(window.close)
            return window
        def test_docks_can_move_bottom_tabify_and_toggle_from_view_menu(self):
            from PySide6.QtCore import Qt
            from PySide6.QtWidgets import QDockWidget
            window = self._window(); docks = window.workspace_docks
            self.assertEqual(set(docks), {'documents', 'imposition', 'proof', 'settings', 'style', 'blocks', 'document', 'modules', 'vivliostyle', 'gallery', 'more', 'inspect', 'console', 'css_workspace', 'outline', 'findings', 'history', 'swatches', 'notes', 'ai_prompts', 'patterns', 'fonts', 'presets', 'calculator', 'print_queue', 'diagnostics'}); self.assertTrue(all((isinstance(dock, QDockWidget) for dock in docks.values())))
            options = window.dockOptions(); self.assertTrue(options & window.DockOption.AllowTabbedDocks)
            self.assertTrue(options & window.DockOption.AllowNestedDocks); self.assertTrue(options & window.DockOption.AnimatedDocks)
            self.assertTrue(docks['documents'].isVisible()); self.assertTrue(docks['proof'].isVisible())
            window.show_console.setChecked(True); self.app.processEvents()
            self.assertTrue(docks['console'].isVisible()); window.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, docks['settings'])
            self.assertEqual(window.dockWidgetArea(docks['settings']), Qt.DockWidgetArea.BottomDockWidgetArea); window.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, docks['proof'])
            window.tabifyDockWidget(docks['documents'], docks['proof']); self.app.processEvents()
            self.assertIn(docks['proof'], window.tabifiedDockWidgets(docks['documents']))
        def test_compact_action_shortens_labels_narrows_docks_and_persists(self):
            window = self._window(); window.compact_action.setChecked(True)
            self.app.processEvents(); self.assertTrue(window.compact_mode)
            labels = [button.text() for button, _, _ in window._compact_buttons]; self.assertIn('Add +', labels)
            self.assertIn('Output', labels); self.assertEqual(window.documents_panel.maximumWidth(), 16777215)
            self.assertEqual(window.settings.maximumWidth(), 16777215); self.assertTrue(bool(window.preferences.value('compact_layout', False, type=bool)))
            window.compact_action.setChecked(False); self.app.processEvents()
            self.assertFalse(window.compact_mode); self.assertGreater(window.documents_panel.maximumWidth(), 190)
            self.assertIn('Add Markdown…', [button.text() for button, _, _ in window._compact_buttons])
        def test_autosave_restores_open_files_tab_and_clean_shutdown_flag(self):
            window = self._window(); source = self.root / 'recover.md'
            source.write_text('# Recovered\n\nText.\n', encoding='utf-8'); window.add_paths([str(source)])
            self.app.processEvents(); window.preview.setCurrentWidget(window.reader)
            self.app.processEvents(); window._autosave_workspace()
            prefs = window.preferences; self.assertTrue(prefs.value('workspace_autosave/state'))
            self.assertFalse(bool(prefs.value('workspace_autosave/clean', True, type=bool))); second = self._window()
            self.assertEqual(len(second.job.inputs), 1); self.assertEqual(Path(second.job.inputs[0]).resolve(), source.resolve())
            self.assertEqual(second.preview.tabText(second.preview.currentIndex()), 'Reading PDF'); window.close()
            self.assertTrue(bool(prefs.value('workspace_autosave/clean', False, type=bool)))
    return [WorkspaceAutosaveUnitTest, WorkspaceFullWindowTest]
expose(globals(), _load_1())
def _load_2():
    import importlib.util
    import os
    import tempfile
    from pathlib import Path
    from unittest.mock import patch

    from mdprint import workspace_layouts as core
    def have_qt():
        try:
            return importlib.util.find_spec('PySide6.QtWidgets') is not None
        except ModuleNotFoundError:
            return False
    class WorkspaceCoreTest(unittest.TestCase):
        def test_names_validate(self):
            self.assertEqual(core.clean_name('  Review  '), 'Review')
            for bad in ('', '   ', 'a/b', 'a:b', 'x' * 61, '..'):
                with self.assertRaises(ValueError, msg=bad):
                    core.clean_name(bad)
            with self.assertRaises(ValueError):
                core.encode_state(geometry=b'x', panels=b'y', preview=0); core.decode_state('not-json')
            self.assertEqual(core.decode_state(core.encode_state(geometry=b'\x01\x02', panels=b'panels', preview=2, preview_tab='Sheet PDF')), {'version': 1, 'layout_version': 4, 'geometry': b'\x01\x02', 'panels': b'panels', 'preview': 2, 'preview_tab': 'Sheet PDF', 'documents_visible': True, 'imposition_visible': True, 'settings_visible': True, 'style_visible': True, 'blocks_visible': True, 'document_visible': True, 'modules_visible': True, 'vivliostyle_visible': True})
            with self.assertRaises(ValueError):
                core.decode_state('{"version": 99}')
        def test_store_roundtrip_list_delete_and_corrupt_ignored(self):
            from PySide6.QtCore import QSettings
            with tempfile.TemporaryDirectory() as tmp:
                settings = QSettings(str(Path(tmp) / 'prefs.ini'), QSettings.Format.IniFormat); state = core.encode_state(geometry=b'geo', panels=b'pan', preview=1)
                self.assertEqual(core.save(settings, 'Writing', state), 'Writing'); self.assertIn('Writing', core.list_names(settings))
                self.assertEqual(core.get(settings, 'Writing')['geometry'], b'geo'); self.assertTrue(core.exists(settings, 'Writing'))
                settings.setValue('workspaces/Broken', '{bad json'); self.assertIsNone(core.get(settings, 'Broken'))
                self.assertEqual(core.list_names(settings), ['Broken', 'Writing']); self.assertTrue(core.delete(settings, 'Writing'))
                self.assertFalse(core.delete(settings, 'Writing')); self.assertEqual(core.list_names(settings), ['Broken'])
    @unittest.skipUnless(have_qt(), 'install mdprint[qt] for workspace layout tests')
    class WorkspaceLayoutsQtTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-workspace-tests'])
        def _window(self):
            from PySide6.QtCore import Qt
            from PySide6.QtWidgets import QLabel, QMainWindow, QSplitter, QTabWidget
            window = QMainWindow(); window.resize(900, 600)
            panels = window.panels = QSplitter(Qt.Orientation.Horizontal); panels.addWidget(QLabel('documents'))
            panels.addWidget(QLabel('settings')); panels.setSizes([300, 600])
            window.setCentralWidget(panels); window.preview = QTabWidget()
            window.preview.addTab(QLabel('Sheet'), 'Sheet PDF'); window.preview.addTab(QLabel('Reader'), 'Reading PDF')
            window.preview.addTab(QLabel('Preflight'), 'Preflight'); return window
        def test_save_change_restore_and_delete_window_layout(self):
            from PySide6.QtCore import QSettings

            from mdprint.qt_gui import workspace_layouts as ui
            with tempfile.TemporaryDirectory() as tmp:
                prefs = QSettings(str(Path(tmp) / 'prefs.ini'), QSettings.Format.IniFormat); window = self._window()
                self.addCleanup(window.deleteLater); window.preview.setCurrentIndex(2)
                self.assertEqual(ui.save_current(window, 'Proof', prefs), 'Proof'); self.assertEqual(ui.list_names(prefs), ['Proof'])
                window.preview.setCurrentIndex(0); window.resize(600, 400)
                window.panels.setSizes([600, 300]); ui.apply_state(window, {'geometry': b'', 'panels': b'', 'preview': 1, 'preview_tab': 'Proof'})
                state = ui.restore(window, 'Proof', prefs); self.assertEqual(state['preview_tab'], 'Preflight')
                self.assertEqual(window.preview.currentIndex(), 2); self.assertNotEqual(window.panels.sizes(), [600, 300])
                with self.assertRaises(KeyError):
                    ui.restore(window, 'Missing', prefs)
                self.assertTrue(ui.delete('Proof', prefs)); self.assertEqual(ui.list_names(prefs), [])
        def test_quick_restore_by_digit_key_and_helper(self):
            from PySide6.QtCore import QEvent, QSettings, Qt
            from PySide6.QtGui import QKeyEvent

            from mdprint.qt_gui import workspace_layouts as ui
            with tempfile.TemporaryDirectory() as tmp:
                prefs = QSettings(str(Path(tmp) / 'prefs.ini'), QSettings.Format.IniFormat); window = self._window()
                self.addCleanup(window.deleteLater); window.preview.setCurrentIndex(0)
                ui.save_current(window, 'Alpha', prefs); window.preview.setCurrentIndex(1)
                ui.save_current(window, 'Bravo', prefs); window.preview.setCurrentIndex(0)
                self.assertEqual(ui.quick_restore(window, 2, prefs), 'Bravo'); self.assertEqual(window.preview.currentIndex(), 1)
                self.assertIsNone(ui.quick_restore(window, 9, prefs)); dialog = ui.WorkspaceLayoutsDialog(window, prefs)
                self.addCleanup(dialog.deleteLater); window.preview.setCurrentIndex(2)
                key = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_1, Qt.KeyboardModifier.NoModifier, '1'); dialog.list_widget.setCurrentItem(dialog.list_widget.item(0))
                dialog.keyPressEvent(key); self.assertIn('Restored workspace layout: Alpha', dialog.status.text())
                self.assertEqual(window.preview.currentIndex(), 0)
        def test_dialog_saves_restores_and_deletes_named_layouts(self):
            from PySide6.QtCore import QSettings

            from mdprint.qt_gui import workspace_layouts as ui
            with tempfile.TemporaryDirectory() as tmp:
                prefs = QSettings(str(Path(tmp) / 'prefs.ini'), QSettings.Format.IniFormat); window = self._window()
                self.addCleanup(window.deleteLater); dialog = ui.WorkspaceLayoutsDialog(window, prefs)
                self.addCleanup(dialog.deleteLater)
                with patch('mdprint.qt_gui.workspace_layouts.QInputDialog.getText', return_value=('Handout', True)):
                    self.assertEqual(dialog.save_current(), 'Handout')
                self.assertEqual(dialog.list_widget.count(), 1); self.assertIn('Saved workspace layout', dialog.status.text())
                dialog.list_widget.setCurrentRow(0); self.assertIsNotNone(dialog.restore_selected())
                self.assertIn('Restored workspace layout', dialog.status.text()); self.assertTrue(dialog.delete_selected())
                self.assertEqual(dialog.list_widget.count(), 0); self.assertIn('Deleted workspace layout', dialog.status.text())
                with patch('mdprint.qt_gui.workspace_layouts.QInputDialog.getText', return_value=('bad/name', True)):
                    self.assertEqual(dialog.save_current(), '')
                self.assertIn('cannot contain', dialog.status.text())
    return [WorkspaceCoreTest, WorkspaceLayoutsQtTest]
expose(globals(), _load_2())
def _load_3():
    import importlib.util
    import os
    import shutil
    import tempfile
    from pathlib import Path
    from unittest.mock import patch
    def have_qt():
        try:
            return importlib.util.find_spec('PySide6.QtWidgets') is not None
        except ModuleNotFoundError:
            return False
    @unittest.skipUnless(have_qt(), 'install mdprint[qt] for UI density tests')
    class UiDensityTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-density-tests'])
        def setUp(self):
            from PySide6.QtCore import QCoreApplication, QEvent

            from mdprint.qt_gui.theme import apply_theme
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete); apply_theme(self.app, 'light', 'compact')
            self.addCleanup(lambda: (QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete), apply_theme(self.app, 'light', 'compact')))
        def test_compact_is_default_with_smaller_heading_and_trimmed_stylesheet(self):
            from mdprint.qt_gui.density import metrics
            from mdprint.qt_gui.theme import apply_theme
            density = apply_theme(self.app, 'light'); self.assertEqual(density, 'compact')
            self.assertEqual(self.app.property('mdprint_density'), 'compact'); self.assertEqual(self.app.font().pixelSize(), 9)
            self.assertEqual(metrics('compact').label_width, 96); self.assertEqual(metrics('compact').pin_size, 12)
            stylesheet = self.app.styleSheet(); self.assertIn('font-size: 12px', stylesheet)
            self.assertIn('QLabel#fieldError', stylesheet); self.assertIn('QLineEdit[invalid="true"]', stylesheet)
            self.assertIn('QPushButton#primary:disabled', stylesheet); self.assertNotIn('QPushButton, QToolButton', stylesheet)
            self.assertIn('QMainWindow::separator:hover', stylesheet); self.assertNotIn('QPushButton:hover', stylesheet)
        def test_comfortable_density_restores_roomier_metrics(self):
            from mdprint.qt_gui.density import metrics
            from mdprint.qt_gui.theme import apply_theme, set_density
            density = apply_theme(self.app, 'light', 'comfortable'); self.assertEqual(density, 'comfortable')
            self.assertEqual(self.app.font().pixelSize(), 12); self.assertIn('font-size: 18px', self.app.styleSheet())
            self.assertEqual(metrics('comfortable').label_width, 120); self.assertEqual(metrics('comfortable').pin_size, 16)
            self.assertEqual(set_density('compact', self.app), 'compact'); self.assertEqual(self.app.font().pixelSize(), 9)
        def test_setting_row_geometry_tracks_density_and_keeps_accessibility(self):
            from mdprint import fields
            from mdprint.qt_gui.density import metrics
            from mdprint.qt_gui.settings_widgets import SettingRow
            from mdprint.qt_gui.theme import apply_theme
            field = next((f for f in fields.FIELDS if f.group == 'format')); row = SettingRow(field)
            self.addCleanup(row.deleteLater); self.assertEqual(row.pin.width(), metrics('compact').pin_size)
            self.assertEqual(row.title_label.width(), metrics('compact').label_width); self.assertTrue(row.pin.accessibleName())
            self.assertTrue(row.control.accessibleName()); compact_height = row.sizeHint().height()
            apply_theme(self.app, 'light', 'comfortable'); row.apply_density(metrics('comfortable'))
            self.assertEqual(row.pin.width(), metrics('comfortable').pin_size); self.assertEqual(row.title_label.width(), metrics('comfortable').label_width)
            self.assertGreaterEqual(row.sizeHint().height(), compact_height); self.assertTrue(row.pin.accessibleName())
            apply_theme(self.app, 'light', 'compact'); row.apply_density(metrics('compact'))
            self.assertEqual(row.pin.width(), metrics('compact').pin_size)
        def test_set_error_skips_repeated_style_polish(self):
            from mdprint import fields
            from mdprint.qt_gui.settings_widgets import SettingRow
            field = next((f for f in fields.FIELDS if f.group == 'format' and f.kind in {'text', 'enum'})); row = SettingRow(field)
            self.addCleanup(row.deleteLater); polishes = []
            original = row.control.style; row.set_error('')
            row.set_error('bad value'); self.assertEqual(row._error, 'bad value')
            self.assertTrue(row.error.text() == 'bad value'); polishes.append(row._error)
            row.set_error('bad value'); self.assertEqual(row._error, polishes[0])
            self.assertTrue(original() is row.control.style()); row.set_error('')
            self.assertEqual(row._error, ''); self.assertFalse(row.error.isVisible())
    @unittest.skipUnless(have_qt(), 'install mdprint[qt] for UI density window tests')
    class UiDensityWindowTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-density-window-tests'])
        def setUp(self):
            from PySide6.QtCore import QSettings
            self.root = Path(tempfile.mkdtemp()); self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))
            prefs_file = self.root / 'qt-prefs.ini'
            class LocalSettings:
                Format = QSettings.Format; Scope = QSettings.Scope
                @staticmethod
                def defaultFormat():
                    return QSettings.defaultFormat()
                def __new__(cls, *_args, **_kwargs):
                    return QSettings(str(prefs_file), QSettings.Format.IniFormat)
            self.settings_patch = patch('mdprint.qt_gui.window.QSettings', new=LocalSettings); self.settings_patch.start()
            self.addCleanup(self.settings_patch.stop); self.env = patch.dict(os.environ, {'MDPRINT_PRESETS': str(self.root / 'presets.json'), 'MDPRINT_LOCKS': str(self.root / 'locks.json'), 'MDPRINT_ACTIVITY': str(self.root / 'activity.jsonl'), 'MDPRINT_PREFS': str(self.root / 'prefs.json')})
            self.env.start(); self.addCleanup(self.env.stop)
        def test_density_menu_switch_updates_rows_and_persists(self):
            from mdprint import presets
            from mdprint.qt_gui.density import metrics
            from mdprint.qt_gui.window import MainWindow
            window = MainWindow(presets.default_job()); window.resize(1400, 900)
            window.show(); self.addCleanup(window.deleteLater)
            self.addCleanup(window.close); self.assertEqual(window.density_name, 'compact')
            self.assertTrue(window.ui_compact_action.isChecked()); self.assertFalse(window.ui_comfortable_action.isChecked())
            self.assertEqual(self.app.font().pixelSize(), 9); row = window.settings.rows['content.body_size_pt']
            self.assertEqual(row.pin.width(), metrics('compact').pin_size); window.set_ui_density('comfortable')
            self.app.processEvents(); self.assertEqual(window.density_name, 'comfortable')
            self.assertTrue(window.ui_comfortable_action.isChecked()); self.assertEqual(str(window.preferences.value('ui_density', '')), 'comfortable')
            self.assertEqual(self.app.font().pixelSize(), 12); self.assertEqual(row.pin.width(), metrics('comfortable').pin_size)
            window.set_ui_density('compact'); self.app.processEvents()
            self.assertEqual(row.pin.width(), metrics('compact').pin_size); self.assertEqual(str(window.preferences.value('ui_density', '')), 'compact')
    return [UiDensityTest, UiDensityWindowTest]
expose(globals(), _load_3())
