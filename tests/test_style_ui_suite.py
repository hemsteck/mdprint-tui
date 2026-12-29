"""Consolidated behaviour suite: style_ui (7 original module(s)).
Sources: test_stylebot.py, test_style_dock.py, test_inspector.py, test_inspector_controller.py, test_history.py, test_proof_notes.py, test_editor_session.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import importlib.util
    import tempfile
    from pathlib import Path
    from unittest.mock import patch

    from mdprint import stylebot
    from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
    def have_qt():
        try:
            return importlib.util.find_spec('PySide6.QtWidgets') is not None
        except ModuleNotFoundError:
            return False
    class StyleBotCoreTest(unittest.TestCase):
        def test_grouped_properties_cover_spacing_border_size_type(self):
            titles = [title for title, _rows in stylebot.GROUPS]; self.assertEqual(titles, ['Spacing', 'Border & background', 'Size', 'Typography'])
            for name in ('margin-top', 'margin-right', 'padding-left', 'border-width', 'background-color', 'width', 'max-width', 'font-size', 'line-height', 'color', 'text-align'):
                self.assertIn(name, stylebot.PROPERTY_LABELS)
        def test_upsert_read_reset_block_round_trip(self):
            css = '/* base */\nmain p { color: black; }\n'; css = stylebot.upsert_block(css, 'main p', {'margin-top': '2mm', 'padding-left': '4pt', 'color': '#1f3a5f'})
            self.assertIn('/* mdprint-stylebot: main p */', css); self.assertIn('margin-top: 2mm;', css)
            self.assertIn('padding-left: 4pt;', css); self.assertIn('color: #1f3a5f;', css)
            self.assertIn('main p { color: black; }', css); self.assertEqual(stylebot.read_block(css, 'main p'), {'margin-top': '2mm', 'padding-left': '4pt', 'color': '#1f3a5f'})
            updated = stylebot.upsert_block(css, 'main p', {'padding-left': '6pt'}); self.assertEqual(updated.count('mdprint-stylebot: main p'), 1)
            self.assertEqual(stylebot.read_block(updated, 'main p'), {'padding-left': '6pt'}); self.assertNotIn('margin-top', stylebot.read_block(updated, 'main p'))
            removed = stylebot.remove_block(updated, 'main p'); self.assertNotIn('mdprint-stylebot', removed)
            self.assertIn('main p { color: black; }', removed); self.assertEqual(stylebot.read_block(stylebot.upsert_block('', 'main p', {}), 'main p'), {})
        def test_validation_rejects_bad_selector_and_values(self):
            for bad in ('', 'main p {', 'a; b', 'a\nb', 'a */ b'):
                with self.assertRaises(ValueError):
                    stylebot.validate_selector(bad)
            self.assertEqual(stylebot.validate_selector('main p:first-child'), 'main p:first-child'); self.assertTrue(stylebot.validate_value('margin-top', '2'))
            self.assertTrue(stylebot.validate_value('padding-top', '-2mm')); self.assertEqual(stylebot.validate_value('margin-top', '-2mm'), '')
            self.assertEqual(stylebot.validate_value('margin-top', 'auto'), ''); self.assertEqual(stylebot.validate_value('width', '50%'), '')
            self.assertTrue(stylebot.validate_value('color', 'notacolour')); self.assertEqual(stylebot.validate_value('color', 'teal'), '')
            self.assertEqual(stylebot.validate_value('border-style', 'dashed'), ''); self.assertTrue(stylebot.validate_value('border-style', 'wavy'))
            self.assertEqual(stylebot.validate_value('font-weight', '600'), ''); self.assertEqual(stylebot.validate_value('line-height', '1.35'), '')
            self.assertTrue(stylebot.validate_value('font-family', 'Arial; color:red')); self.assertEqual(stylebot.validate_value('text-align', 'center'), '')
        def test_apply_to_job_and_read_survives_existing_job_formats(self):
            job = Job(); css = stylebot.apply_to_job(job, 'section h2', {'margin-bottom': '1.5mm'})
            self.assertEqual(job.css.extra_css, css); self.assertEqual(stylebot.read_block(job.css.extra_css, 'section h2'), {'margin-bottom': '1.5mm'})
            clone = Job.from_dict(job.to_dict()); self.assertEqual(clone.css.extra_css, css)
        def test_page_blocks_and_hit_testing(self):
            import pymupdf as fitz
            doc = fitz.open(); page = doc.new_page(width=300, height=400)
            page.insert_text((40, 80), 'Pick me please', fontsize=12); page.insert_text((40, 240), 'Second block', fontsize=12)
            blocks = stylebot.page_blocks(page); self.assertGreaterEqual(len(blocks), 2)
            first = next((block for block in blocks if 'Pick me' in block.text)); self.assertIn('PDF text', first.description)
            self.assertEqual(stylebot.block_at(blocks, 45, 76), first); self.assertIsNone(stylebot.block_at(blocks, 290, 390))
        def test_view_transform_roundtrip_and_scroll(self):
            t = stylebot.view_transform((600, 800), (300, 400), mode='fit'); self.assertAlmostEqual(t.scale, 2.0)
            self.assertEqual(t.to_view(100, 150), (200.0, 300.0)); self.assertEqual(t.to_page(200.0, 300.0), (100.0, 150.0))
            self.assertEqual(t.rect_px((10, 20, 30, 40)), (20.0, 40.0, 60.0, 80.0)); custom = stylebot.view_transform((500, 500), (400, 800), mode='custom', zoom=1.5, scroll=(20, 30))
            self.assertAlmostEqual(custom.scale, 1.5); self.assertEqual(custom.to_view(0, 0), (-20.0, -30.0))
    @unittest.skipUnless(have_qt(), 'install mdprint[qt] for StyleBot tests')
    class StyleBotQtTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            cls.app = QApplication.instance() or QApplication(['mdprint-stylebot-tests'])
        def _window(self):
            from PySide6.QtCore import QSettings

            from mdprint import presets
            from mdprint.qt_gui.window import MainWindow
            root = Path(tempfile.mkdtemp()); self.addCleanup(lambda: __import__('shutil').rmtree(root, ignore_errors=True))
            prefs_file = root / 'qt-prefs.ini'
            class LocalSettings:
                Format = QSettings.Format; Scope = QSettings.Scope
                @staticmethod
                def defaultFormat():
                    return QSettings.defaultFormat()
                def __new__(cls, *_args, **_kwargs):
                    return QSettings(str(prefs_file), QSettings.Format.IniFormat)
            settings_patch = patch('mdprint.qt_gui.window.QSettings', new=LocalSettings); settings_patch.start()
            self.addCleanup(settings_patch.stop); env = patch.dict('os.environ', {'MDPRINT_PRESETS': str(root / 'presets.json'), 'MDPRINT_LOCKS': str(root / 'locks.json'), 'MDPRINT_ACTIVITY': str(root / 'activity.jsonl'), 'MDPRINT_PREFS': str(root / 'prefs.json')})
            env.start(); self.addCleanup(env.stop)
            window = MainWindow(presets.default_job()); window.resize(1400, 860)
            self.addCleanup(window.deleteLater); self.addCleanup(window.close)
            return window
        def test_stylebot_tab_controls_apply_and_reset_signal(self):
            from mdprint.qt_gui.stylebot_panel import StyleBotPanel
            panel = StyleBotPanel(); self.addCleanup(panel.deleteLater)
            applied, reset = ([], []); panel.rule_applied.connect(lambda selector, values: applied.append((selector, values)))
            panel.rule_reset.connect(reset.append); panel.selector.setText('main p')
            panel.entries['margin-top'].setText('2mm'); panel.entries['padding-left'].setText('4pt')
            panel.entries['color'].setText('#1f3a5f'); panel.apply_button.click()
            self.assertEqual(applied, [('main p', {'margin-top': '2mm', 'padding-left': '4pt', 'color': '#1f3a5f'})]); self.assertIn('Applied 3', panel.status.text())
            panel.reset_button.click(); self.assertEqual(reset, ['main p'])
            job = Job(css=CssSpec(extra_css=stylebot.upsert_block('', 'main p', {'margin-top': '2mm', 'color': 'teal'}))); panel.sync(job)
            self.assertEqual(panel.entries['margin-top'].text(), '2mm'); self.assertEqual(panel.entries['color'].text(), 'teal')
            panel.entries['color'].setText('notacolour'); applied.clear()
            panel.apply_button.click(); self.assertEqual(applied, [])
            self.assertIn('CSS colour', panel.status.text())
        def test_css_workbench_groups_stylebot_tab_and_filters(self):
            from mdprint.qt_gui.css_workbench import CssWorkbenchPanel
            panel = CssWorkbenchPanel(); self.addCleanup(panel.deleteLater)
            panel.sync(Job()); self.assertEqual([panel.inner.tabText(i) for i in range(panel.inner.count())], ['Variables', 'Inline CSS', 'StyleBot'])
            self.assertEqual(panel.table.columnCount(), len(panel.COLUMNS)); self.assertEqual(panel.COLUMNS[4], 'Group')
            self.assertGreater(panel.table.rowCount(), 0); self.assertIs(panel.inner.widget(2), panel.stylebot)
            self.assertGreater(panel.group_filter.count(), 1); panel.group_filter.setCurrentText('Tables')
            self.app.processEvents(); visible = [panel.table.item(row, 0).text() for row in range(panel.table.rowCount()) if not panel.table.isRowHidden(row)]
            self.assertTrue(visible); self.assertTrue(all((panel.table.item(row, 4).text() == 'Tables' for row in range(panel.table.rowCount()) if not panel.table.isRowHidden(row))))
        def test_all_settings_sections_and_css_groups_start_expanded(self):
            from mdprint import presets
            from mdprint.qt_gui.css_workspace import CssWorkspace
            from mdprint.qt_gui.settings import SettingsPanel
            panel = SettingsPanel(presets.default_job()); self.addCleanup(panel.deleteLater)
            sections = [section for view in panel.sidebar_views for section in view.sections.values()]; self.assertTrue(sections)
            self.assertTrue(all((section.expanded for section in sections))); workspace = CssWorkspace(None, Job())
            self.addCleanup(workspace.deleteLater); view = workspace.variables
            view.group_by.setCurrentIndex(view.group_by.findData('group')); self.app.processEvents()
            self.assertGreater(view.tree.topLevelItemCount(), 0); self.assertTrue(all((view.tree.topLevelItem(index).isExpanded() for index in range(view.tree.topLevelItemCount()))))
        def test_window_stylebot_apply_and_undo(self):
            window = self._window(); window._stylebot_applied('main p', {'margin-top': '3mm', 'color': '#123456'})
            self.assertIn('mdprint-stylebot: main p', window.job.css.extra_css); self.assertIn('margin-top: 3mm;', window.job.css.extra_css)
            self.assertIn('color: #123456;', window.job.css.extra_css); self.assertTrue(window.settings.can_undo())
            window.settings.undo(); self.assertNotIn('mdprint-stylebot: main p', window.job.css.extra_css)
            window._stylebot_reset('main p')
        def test_pdf_block_picker_loads_blocks_maps_hover_and_emits_click(self):
            import pymupdf as fitz
            from PySide6.QtCore import QEvent, QPointF, Qt
            from PySide6.QtGui import QMouseEvent
            from PySide6.QtPdf import QPdfDocument
            from PySide6.QtPdfWidgets import QPdfView

            from mdprint.qt_gui.stylebot_panel import PdfBlockPicker
            tmp = Path(tempfile.mkdtemp()); self.addCleanup(lambda: __import__('shutil').rmtree(tmp, ignore_errors=True))
            pdf = tmp / 'pick.pdf'; doc = fitz.open()
            page = doc.new_page(width=300, height=400); page.insert_text((40, 80), 'Pick this block', fontsize=12)
            doc.save(pdf); doc.close()
            view = QPdfView(); self.addCleanup(view.deleteLater)
            document = QPdfDocument(); self.addCleanup(document.deleteLater)
            document.load(str(pdf)); view.setDocument(document)
            view.setPageMode(QPdfView.PageMode.SinglePage); view.setZoomMode(QPdfView.ZoomMode.FitInView)
            view.resize(500, 500); view.show()
            self.app.processEvents()
            class Pane:
                path = str(pdf); nav = view.pageNavigator()
            Pane.view = view; picker = PdfBlockPicker(Pane())
            self.addCleanup(picker.rubber.deleteLater); picked = []
            picker.block_picked.connect(picked.append); picker.set_enabled(True)
            self.assertTrue(picker.blocks); block = next((item for item in picker.blocks if 'Pick this block' in item.text))
            transform = picker._transform(); x0, y0, x1, y1 = block.box
            vx, vy = transform.to_view((x0 + x1) / 2, (y0 + y1) / 2); found, _ = picker._block_at(QPointF(vx, vy))
            self.assertEqual(found.text, block.text); event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(vx, vy), QPointF(vx, vy), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            picker.eventFilter(view.viewport(), event); self.assertTrue(picked)
            self.assertEqual(picked[0].text, block.text); picker.set_enabled(False)
            self.assertFalse(picker.rubber.isVisible())
        def test_pick_selector_resolves_draft_block(self):
            from mdprint import geometry
            from mdprint.qt_gui.stylebot_panel import resolve_block_selector
            from mdprint.styles import get_style
            from mdprint.typesetting import Document
            tmp = Path(tempfile.mkdtemp()); self.addCleanup(lambda: __import__('shutil').rmtree(tmp, ignore_errors=True))
            source = tmp / 'sample.md'; source.write_text('# Heading\n\nHello StyleBot world.\n', encoding='utf-8')
            job = Job(mode='pages', inputs=[str(source)], content=ContentSpec(columns=1), sheet=SheetSpec(paper='A4')); style = get_style(job.effective_style_id(), job.css.style_dir or None)
            geom = geometry.resolve(job, style); document = Document(job, source, style, geom)
            document.typeset(); block = stylebot.PreviewBlock((0, 0, 10, 10), 'PDF text · Helvetica · 12.00 pt · #000000\nHello StyleBot world')
            selector = resolve_block_selector(job, source, block); self.assertTrue(selector)
            self.assertIn('p', selector); self.assertEqual(resolve_block_selector(job, None, block), '')
            self.assertEqual(resolve_block_selector(job, source, stylebot.PreviewBlock((0, 0, 1, 1), 'PDF text · x\nNo such paragraph anywhere')), '')
    return [StyleBotCoreTest, StyleBotQtTest]
expose(globals(), _load_1())
def _load_2():
    import importlib.util
    import os
    import tempfile
    from pathlib import Path
    from unittest.mock import patch

    from mdprint import presets
    from mdprint.spec import Job
    def have_qt():
        try:
            return importlib.util.find_spec('PySide6.QtPdfWidgets') is not None
        except ModuleNotFoundError:
            return False
    @unittest.skipUnless(have_qt(), 'install mdprint[qt] for the Qt workbench tests')
    class StyleDockTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtCore import QSettings
            from PySide6.QtWidgets import QApplication
            cls.storage = tempfile.TemporaryDirectory(); cls.addClassCleanup(cls.storage.cleanup)
            QSettings.setDefaultFormat(QSettings.Format.IniFormat); QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.storage.name)
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-style-dock-test'])
        def setUp(self):
            from PySide6.QtCore import QSettings

            from mdprint.qt_gui.window import MainWindow
            prefs = QSettings('mdprint', 'Qt desktop'); prefs.clear(); prefs.sync()
            directory = tempfile.TemporaryDirectory(); self.addCleanup(directory.cleanup)
            self.root = Path(directory.name); env = patch.dict(os.environ, MDPRINT_LOCKS=str(self.root / 'locks.json'), MDPRINT_PRESETS=str(self.root / 'presets.json'), MDPRINT_FONTS=str(self.root / 'fonts.json'))
            env.start(); self.addCleanup(env.stop)
            self.source = self.root / 'document.md'; self.source.write_text('# Document\n\nProof content\n')
            self.window = MainWindow(presets.default_job()); self.addCleanup(self.close_window)
            self.window.auto.setChecked(False); self.window.add_paths([self.source])
            self.app.processEvents()
        def close_window(self):
            from PySide6.QtCore import QEvent
            self.window.worker.shutdown(); self.app.processEvents()
            self.window.close(); self.window.deleteLater()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.app.processEvents()
        def test_bottom_dock_has_four_tabs_and_quick_controls(self):
            from PySide6.QtCore import Qt
            self.window.show(); self.app.processEvents()
            dock = self.window.style_dock; self.assertEqual(self.window.dockWidgetArea(dock), Qt.DockWidgetArea.BottomDockWidgetArea)
            self.assertEqual([dock.tabs.tabText(index) for index in range(dock.tabs.count())], ['Quick edits', 'CSS workbench', 'AI styles']); self.assertEqual(len(dock.quick.colors), 7)
            modules_dock = self.window.modules_dock; self.assertEqual(modules_dock.objectName(), 'modules_dock'); self.assertEqual(modules_dock.windowTitle(), 'Modules'); self.assertIs(modules_dock.widget(), dock.modules)
            self.assertIs(self.window.dockWidgetArea(modules_dock), Qt.DockWidgetArea.BottomDockWidgetArea)
            self.assertTrue(modules_dock.isHidden()); self.window.more_panel.modules_button.click(); self.app.processEvents()
            self.assertIn(modules_dock, self.window.tabifiedDockWidgets(dock)); self.assertIn('modules', self.window.workspace_docks)
            self.assertIn(self.window.console_dock, self.window.tabifiedDockWidgets(dock))
            self.assertIs(self.window.doc_label.parentWidget(), dock.workflow_strip)
            self.assertIs(self.window.summary.parentWidget(), dock.workflow_strip)
            self.assertIs(self.window.status.parentWidget(), dock.workflow_strip)
            gallery = self.window.gallery_dock; self.assertEqual(gallery.objectName(), 'gallery_dock'); self.assertEqual(gallery.windowTitle(), 'Style gallery')
            self.assertIs(self.window.dockWidgetArea(gallery), Qt.DockWidgetArea.BottomDockWidgetArea); self.assertIn(gallery, self.window.tabifiedDockWidgets(dock))
            panel = self.window.gallery_panel; self.assertGreaterEqual(panel.items.count(), 1); panel.search.setText('swiss'); self.assertGreaterEqual(panel.items.count(), 1)
            applied = panel.apply_selected(); self.assertTrue(applied); self.app.processEvents(); self.assertEqual(self.window.job.css.style_id, applied)
            self.assertGreaterEqual(self.window.style_dock.modules.choice.count(), 65)
            self.assertEqual(len(dock.quick.sliders), 3); self.assertIn('content.body_size_pt', dock.quick.sliders)
            self.assertGreater(dock.css.table.rowCount(), 20); self.assertGreaterEqual(dock.modules.choice.count(), 4)
            self.assertEqual(dock.ai.generate_button.text(), 'Generate 3 styles')
        def test_colour_control_updates_job_and_tooltip_shows_saved_value(self):
            quick = self.window.style_dock.quick; control = quick.colors['content.accent_color']
            control._commit('#123456'); self.app.processEvents()
            self.assertEqual(self.window.job.content.accent_color, '#123456'); self.assertEqual(control.hex.text(), '#123456')
            self.assertIn('Saved:', control.swatch.toolTip()); self.assertTrue(control._differs())
            quick.capture_saved(self.window.job); quick.sync(self.window.job)
            self.assertFalse(control._differs()); self.assertNotIn('Saved:', control.swatch.toolTip())
        def test_css_presets_save_and_apply_from_workbench(self):
            from PySide6.QtWidgets import QInputDialog
            panel = self.window.style_dock.css; self.window.job.css.extra_css = 'p { color: teal }'
            self.window.job.css.variables['--mdp-accent'] = '#123456'
            with patch.object(QInputDialog, 'getText', return_value=('My CSS', True)):
                panel._save_preset()
            self.assertIn('My CSS', presets.all_presets('css')); self.assertNotIn('My CSS', presets.all_presets('format'))
            index = panel.preset_combo.findData('My CSS'); self.assertGreaterEqual(index, 0)
            panel.preset_combo.setCurrentIndex(index); self.window.job.css.extra_css = ''
            panel.apply_selected_preset(); self.app.processEvents()
            self.assertEqual(self.window.job.css.extra_css, 'p { color: teal }'); self.assertEqual(self.window.job.css.variables['--mdp-accent'], '#123456')
        def test_variable_group_preset_saves_applies_and_undoes(self):
            from PySide6.QtWidgets import QInputDialog
            panel = self.window.style_dock.css; self.window.job.content.cell_pad_mm = 2.5
            tables_index = panel.group_scope.findData('tables'); self.assertGreaterEqual(tables_index, 0)
            panel.group_scope.setCurrentIndex(tables_index)
            with patch.object(QInputDialog, 'getText', return_value=('Tables: airy', True)):
                panel._save_group_preset()
            self.assertIn('Tables: airy', presets.all_presets('css')); self.assertNotIn('Tables: airy', presets.all_presets('format'))
            self.assertEqual(presets.style_group(presets.get_preset('Tables: airy')), 'tables'); index = panel.group_combo.findData('Tables: airy')
            self.assertGreaterEqual(index, 0); panel.group_combo.setCurrentIndex(index)
            self.window.job.content.cell_pad_mm = 0.6; panel.apply_selected_group_preset()
            self.app.processEvents(); self.assertEqual(self.window.job.css.variables.get('--mdp-cell-pad'), '2.5mm')
            self.assertTrue(any((name in self.window.job.css.variables for name in ('--mdp-cell-pad', '--mdp-table-size')))); self.assertTrue(self.window.settings.undo())
            self.app.processEvents(); self.assertNotIn('--mdp-cell-pad', self.window.job.css.variables)
        def test_font_size_slider_updates_job_and_spin(self):
            from PySide6.QtTest import QTest
            control = self.window.style_dock.quick.sliders['content.body_size_pt']
            control.slider.setValue(int(round(7.0 / control.step))); self.app.processEvents()
            self.assertAlmostEqual(control.spin.value(), 7.0, places=2); self.assertAlmostEqual(self.window.job.content.body_size_pt, 7.5, places=3)
            QTest.qWait(450); self.app.processEvents()
            self.assertAlmostEqual(self.window.job.content.body_size_pt, 7.0, places=3); self.assertAlmostEqual(control.spin.value(), 7.0, places=2)
            self.assertIn('Saved:', control.spin.toolTip())
        def test_css_workbench_override_inherit_and_inline_css(self):
            css = self.window.style_dock.css; css.select_variable('--mdp-ink')
            self.assertEqual(css.current_var, '--mdp-ink'); css.override_edit.setText('#112233')
            css.apply_override(); self.app.processEvents()
            self.assertEqual(self.window.job.css.variables.get('--mdp-ink'), '#112233'); source = ' | '.join((css.table.item(row, 3).text() for row in range(css.table.rowCount()) if css.table.item(row, 0).text() == '--mdp-ink'))
            self.assertIn('Job override', source); css.clear_override()
            self.app.processEvents(); self.assertNotIn('--mdp-ink', self.window.job.css.variables)
            css.search.setText('body-size'); self.app.processEvents()
            visible = [css.table.item(row, 0).text() for row in range(css.table.rowCount()) if not css.table.isRowHidden(row)]; self.assertTrue(visible)
            self.assertTrue(all(('body' in name.lower() or 'size' in name.lower() for name in visible))); css.search.clear()
            css.inline.setPlainText('p { color: red; }'); css._apply_inline()
            self.app.processEvents(); self.assertEqual(self.window.job.css.extra_css, 'p { color: red; }')
        def test_modules_enable_reorder_remove_and_live_preview(self):
            modules = self.window.style_dock.modules; modules.add_module('Ruled tables')
            self.app.processEvents(); self.assertEqual(self.window.job.content.table_rules, 'all')
            modules.add_module('Compact tables'); self.app.processEvents()
            self.assertEqual(modules.enabled_modules(), ['Ruled tables', 'Compact tables']); self.assertAlmostEqual(self.window.job.content.table_scale, 0.9)
            modules.stack.setCurrentRow(1); modules.move_selected(-1)
            self.app.processEvents(); self.assertEqual(modules.enabled_modules(), ['Compact tables', 'Ruled tables'])
            first = modules.stack.item(0)
            from PySide6.QtCore import Qt
            first.setCheckState(Qt.CheckState.Unchecked); self.app.processEvents()
            self.assertEqual(modules.enabled_modules(), ['Ruled tables']); self.assertAlmostEqual(self.window.job.content.table_scale, 1.0)
            self.assertEqual(self.window.job.content.table_rules, 'all'); modules.stack.setCurrentRow(0)
            modules.remove_selected(); modules.stack.setCurrentRow(0)
            modules.remove_selected(); self.app.processEvents()
            self.assertEqual(modules.enabled_modules(), []); self.assertNotEqual(self.window.job.content.table_rules, 'all')
        def test_workbench_shares_one_editor_session_and_tracks_dirty_state(self):
            dock = self.window.style_dock; self.assertIs(dock.quick.session, dock.session)
            self.assertIs(dock.css.session, dock.session); self.assertIs(dock.modules.session, dock.session)
            self.assertFalse(dock.is_dirty()); dock.quick.colors['content.accent_color']._commit('#123456')
            self.app.processEvents(); self.assertTrue(dock.session.dirty('quick.override.content.accent_color'))
            self.assertTrue(dock.is_dirty()); dock.quick.capture_saved(self.window.job)
            self.app.processEvents(); self.assertFalse(dock.session.dirty('quick.override.content.accent_color'))
            dock.css.select_variable('--mdp-ink'); dock.css.override_edit.setText('#112233')
            dock.css.apply_override(); self.app.processEvents()
            self.assertTrue(dock.session.dirty('css.override:--mdp-ink')); self.assertTrue(dock.is_dirty())
            dock.css.inline.setPlainText('p { color: blue; }'); dock.css._apply_inline()
            self.app.processEvents(); self.assertTrue(dock.session.dirty('css.inline'))
        def test_session_undo_redo_restores_quick_css_and_modules(self):
            dock = self.window.style_dock; dock.quick.colors['content.accent_color']._commit('#123456')
            self.app.processEvents(); self.assertEqual(self.window.job.content.accent_color, '#123456')
            self.assertTrue(dock.undo()); self.app.processEvents()
            self.assertFalse(self.window.job.content.accent_color); self.assertTrue(dock.redo())
            self.app.processEvents(); self.assertEqual(self.window.job.content.accent_color, '#123456')
            dock.css.select_variable('--mdp-ink'); dock.css.override_edit.setText('#112233')
            dock.css.apply_override(); self.app.processEvents()
            self.assertEqual(self.window.job.css.variables.get('--mdp-ink'), '#112233'); self.assertTrue(dock.undo())
            self.app.processEvents(); self.assertNotIn('--mdp-ink', self.window.job.css.variables)
            self.assertTrue(dock.redo()); self.app.processEvents()
            self.assertEqual(self.window.job.css.variables.get('--mdp-ink'), '#112233'); modules = dock.modules
            modules.add_module('Ruled tables'); self.app.processEvents()
            self.assertEqual(self.window.job.content.table_rules, 'all'); self.assertTrue(dock.undo())
            self.app.processEvents(); self.assertEqual(modules.enabled_modules(), [])
            self.assertNotEqual(self.window.job.content.table_rules, 'all'); self.assertTrue(dock.redo())
            self.app.processEvents(); self.assertEqual(modules.enabled_modules(), ['Ruled tables'])
            self.assertEqual(self.window.job.content.table_rules, 'all')
        def test_css_workbench_saved_tooltip_reads_the_session_baseline(self):
            css = self.window.style_dock.css; css.select_variable('--mdp-ink')
            css.override_edit.setText('#112233'); css._sync_editor_tooltip()
            self.assertIn('Saved override', css.override_edit.toolTip()); self.assertIn('(inherited)', css.override_edit.toolTip())
            css.override_edit.setText(''); css._sync_editor_tooltip()
            self.assertEqual(css.override_edit.toolTip(), 'Empty = inherit the stylesheet value')
        def _candidates(self):
            jobs = []
            for name, size, accent in (('Warm Academic', 7.0, '#8b3a2f'), ('Cool Report', 8.0, '#1f3a5f'), ('Compact Notes', 6.5, '#226644')):
                job = Job.from_dict(self.window.job.to_dict()); job.content.body_size_pt = size
                job.content.accent_color = accent; jobs.append({'name': name, 'description': f'A {name} look', 'rationale': 'Balanced type and accent', 'settings': {'content.body_size_pt': size, 'content.accent_color': accent}, 'job': job})
            return jobs
        def test_ai_panel_shows_three_cards_and_expandable_comparison(self):
            panel = self.window.style_dock.ai; candidates = self._candidates()
            panel.show_candidates(candidates); self.app.processEvents()
            self.assertEqual(len(panel.cards), 3); self.assertEqual([card.title.text() for card in panel.cards], ['Warm Academic', 'Cool Report', 'Compact Notes'])
            self.assertFalse(panel.compare_toggle.isHidden()); self.assertTrue(panel.comparison.isHidden())
            panel.compare_toggle.setChecked(True); self.app.processEvents()
            self.assertFalse(panel.comparison.isHidden()); self.assertEqual(panel.comparison.columnCount(), 4)
            self.assertGreaterEqual(panel.comparison.rowCount(), 2); panel.cards[0].apply_button.click()
            self.app.processEvents(); self.assertAlmostEqual(self.window.job.content.body_size_pt, 7.0)
            self.assertEqual(self.window.job.content.accent_color, '#8b3a2f'); self.assertIn('Applied AI style', panel.status.text())
        def test_ai_font_suggestion_confirms_and_calls_installer(self):
            from mdprint import fontinstall
            panel = self.window.style_dock.ai; candidate = self._candidates()[0]
            candidate['settings']['content.body_font'] = '"Cormorant Garamond", serif'; candidate['job'].content.body_font = '"Cormorant Garamond", serif'
            panel.confirm_install = lambda family: True
            with patch.object(fontinstall, 'suggested_families', return_value=['Cormorant Garamond']), patch.object(fontinstall, 'install_family', return_value={'family': 'Cormorant Garamond', 'files': [{'path': 'portable.ttf'}], 'system_paths': ['windows.ttf']}) as installer:
                panel.show_candidates([candidate]); self.app.processEvents()
                self.assertFalse(panel.cards[0].install_button.isHidden()); panel.cards[0].install_button.click()
                self.app.processEvents(); installer.assert_called_once()
                self.assertEqual(candidate['installed_fonts'], ['Cormorant Garamond']); self.assertIn('Installed', panel.status.text())
        def test_ai_save_candidate_creates_unique_preset_names(self):
            panel = self.window.style_dock.ai; candidate = self._candidates()[0]
            panel.save_candidate(candidate); self.assertIn('Warm Academic', presets.all_presets())
            panel.save_candidate(candidate); self.assertIn('Warm Academic 2', presets.all_presets())
            self.assertIn('Saved AI style preset', panel.status.text())
    return [StyleDockTest]
expose(globals(), _load_2())
def _load_3():
    from types import SimpleNamespace

    from mdprint import geometry, presets, proof_inspection
    from mdprint.block_layout import Blocks
    from mdprint.measure import Element
    from mdprint.proof_inspection import (
        ROLE_BY_TAG,
        annotate_roles,
        element_details,
        element_payload,
        element_role,
        role_for_node,
        role_for_tag,
    )
    from mdprint.styles import get_style
    class RoleAnnotationTest(unittest.TestCase):
        def test_tags_map_to_stable_roles(self):
            self.assertEqual(ROLE_BY_TAG['h1'], 'heading'); self.assertEqual(ROLE_BY_TAG['p'], 'paragraph')
            self.assertEqual(ROLE_BY_TAG['ul'], 'list'); self.assertEqual(ROLE_BY_TAG['blockquote'], 'quote')
            self.assertEqual(ROLE_BY_TAG['aside'], 'callout'); self.assertEqual(ROLE_BY_TAG['pre'], 'code')
            self.assertEqual(ROLE_BY_TAG['table'], 'table'); self.assertEqual(ROLE_BY_TAG['figure'], 'figure')
            self.assertEqual(ROLE_BY_TAG['td'], 'table-cell'); self.assertEqual(ROLE_BY_TAG['img'], 'image')
            self.assertEqual(role_for_tag('h3'), 'heading'); self.assertEqual(role_for_tag('span'), '')
        def test_annotate_roles_adds_attrs_once_and_preserves_existing(self):
            markup = '<main><h1>Title</h1><p class="lede">Text</p><ul><li>one</li></ul><blockquote><p>Q</p></blockquote><pre><code>x</code></pre><table><tr><td>A</td></tr></table><figure><img src="a.png"></figure><p data-mdp-role="custom">kept</p></main>'; result = annotate_roles(markup)
            self.assertIn('<h1 data-mdp-role="heading">Title</h1>', result); self.assertIn('<p data-mdp-role="paragraph" class="lede">Text</p>', result)
            self.assertIn('<ul data-mdp-role="list">', result); self.assertIn('<blockquote data-mdp-role="quote">', result)
            self.assertIn('<pre data-mdp-role="code">', result); self.assertIn('<table data-mdp-role="table">', result)
            self.assertIn('<td data-mdp-role="table-cell">A</td>', result); self.assertIn('<figure data-mdp-role="figure">', result)
            self.assertIn('<img data-mdp-role="image" src="a.png">', result); self.assertEqual(result.count('data-mdp-role="custom"'), 1)
            self.assertNotIn('data-mdp-role="paragraph" data-mdp-role', result); self.assertEqual(annotate_roles(result), result)
        def test_block_layout_sets_role_beside_block_key(self):
            heading = Element('h2', {}, ['Heading']); para = Element('p', {}, ['Body'])
            table = Element('table', {}, [Element('tr', {}, [Element('td', {}, ['x'])])]); figure = Element('figure', {}, [Element('img', {'src': 'a.png'})])
            blocks = Blocks(); items = list(blocks.collect([heading, para, table, figure]))
            by_tag = {node.tag: (block, node) for node, block in items}
            for tag, role in (('h2', 'heading'), ('p', 'paragraph'), ('table', 'table'), ('figure', 'figure')):
                block, node = by_tag[tag]
                with self.subTest(tag=tag):
                    self.assertEqual(block.role, role); self.assertEqual(node.attrs['data-mdp-role'], role)
                    self.assertIn('data-mdp-block', node.attrs)
            self.assertEqual(role_for_node(Element('blockquote', {})), 'quote'); self.assertEqual(role_for_node(Element('aside', {})), 'callout')
        def test_mdrender_marks_every_block_family_and_pdf_has_no_attrs(self):
            from mdprint import mdrender, presets
            from mdprint.block_layout import system_font
            job = presets.default_job(); style = get_style(job.css.style_id or None)
            geom = geometry.resolve(job, style); source = '# Title\n\nPara\n\n- item\n\n> quote\n\n```text\ncode\n```\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n![Cap](img.png)\n'
            markup, _body, _stats = mdrender.build_html(source, geom, style, job, 9.0)
            for fragment in ('<h1 data-mdp-role="heading"', '<p data-mdp-role="paragraph"', '<ul data-mdp-role="list"', '<blockquote data-mdp-role="quote"', '<pre data-mdp-role="code"', '<table data-mdp-role="table"'):
                self.assertIn(fragment, markup)
            html = mdrender.html_document(markup, 'body{}'); text_only = __import__('re').sub('<[^>]+>', '', html)
            self.assertNotIn('data-mdp-role', text_only); self.assertNotIn('data-mdp-block', text_only)
        def test_element_role_for_pdf_and_table_cells(self):
            text = SimpleNamespace(table_cell=None, description='PDF text · Serif · 10 pt\nHello'); image = SimpleNamespace(table_cell=None, description='PDF image · 10 × 20 px')
            cell = SimpleNamespace(table_cell=object(), description=''); self.assertEqual(element_role(text), 'text')
            self.assertEqual(element_role(image), 'image'); self.assertEqual(element_role(cell), 'table-cell')
            details = element_details(text); self.assertEqual(details['role'], 'text')
    class RoleProofSelectorTest(unittest.TestCase):
        @unittest.skipUnless(__import__('importlib').util.find_spec('cssselect2'), 'requires CSS deps')
        def test_proof_selector_prefers_role_and_block_key(self):
            from mdprint.qt_gui.css_inspection import proof_selector
            document = SimpleNamespace(table_cells=[]); html = '<main><p data-mdp-role="paragraph" data-mdp-block="para-abc-1">Unique proof text</p></main>'
            element = SimpleNamespace(table_cell=None, description='PDF text\nUnique proof text'); selector = proof_selector(document, html, element)
            self.assertEqual(selector, 'p[data-mdp-role="paragraph"][data-mdp-block="para-abc-1"]'); html2 = '<main><p data-mdp-block="para-abc-1">Unique proof text</p></main>'
            self.assertEqual(proof_selector(document, html2, element), 'p[data-mdp-block="para-abc-1"]'); self.assertEqual(proof_selector(document, '<main><p>Unique proof text</p></main>', element), 'main > p:nth-of-type(1)')
    class InspectorDockTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            cls.app = QApplication.instance() or QApplication([])
        def _payload(self):
            job = presets.default_job(); style = get_style(job.css.style_id or None)
            geom = geometry.resolve(job, style); element = SimpleNamespace(table_cell=None, description='PDF text · Serif · 10.5 pt · #111111\nBody text', box=SimpleNamespace(x0=10, y0=20, width=100, height=12))
            return element_payload(job, element, style=style, geom=geom, selector='p[data-mdp-role="paragraph"][data-mdp-block="para-1"]', block_key='para-1', rules=['line 4 · p → color: #111; font-size: 10pt'])
        def test_dock_renders_element_tokens_rules_and_copies_selector(self):
            from mdprint.qt_gui.inspector_dock import InspectorDock
            dock = InspectorDock(); payload = self._payload()
            dock.show_element(payload); text = dock.element_text.toPlainText()
            self.assertIn('text', text); self.assertIn('Block key · para-1', text)
            self.assertIn('Selector · p[data-mdp-role="paragraph"][data-mdp-block="para-1"]', text); self.assertIn('Box · x 10.0 pt', text)
            self.assertEqual(dock.tokens.rowCount(), len(payload['tokens'])); self.assertGreater(dock.tokens.rowCount(), 100)
            self.assertEqual(dock.rules.count(), 1); self.assertIn('color: #111', dock.rules.item(0).text())
            dock.copy_selector()
            from PySide6.QtWidgets import QApplication
            self.assertEqual(QApplication.clipboard().text(), 'p[data-mdp-role="paragraph"][data-mdp-block="para-1"]'); self.assertIn('Copied selector', dock.message.text())
            self.assertEqual(dock.copy_selector_button.accessibleName(), 'Copy role selector'); self.assertEqual(dock.element_text.accessibleName(), 'Inspected element details')
            self.assertEqual(dock.tokens.accessibleName(), 'Tokens in effect'); self.assertEqual(dock.rules.accessibleName(), 'Matched CSS rules')
        def test_dock_override_validates_emits_and_active_buttons(self):
            from mdprint.qt_gui.inspector_dock import InspectorDock
            dock = InspectorDock(); dock.show_element(self._payload())
            self.assertIn('--mdp-accent', dock.override_edits); seen = []
            dock.override_requested.connect(lambda name, value: seen.append((name, value))); accent = dock.override_edits['--mdp-accent']
            accent.setText('teal'); dock._commit('--mdp-accent', accent)
            self.assertEqual(seen, [('--mdp-accent', '#008080')]); self.assertEqual(accent.text(), '#008080')
            accent.setText('not-a-colour'); dock._commit('--mdp-accent', accent)
            self.assertEqual(len(seen), 1); self.assertTrue(dock.message.text())
            self.assertTrue(accent.styleSheet()); explanations, sizings = ([], [])
            dock.explain_requested.connect(lambda: explanations.append(True)); dock.sizing_requested.connect(lambda: sizings.append(True))
            dock.explain_button.click(); dock.sizing_button.click()
            self.assertEqual((explanations, sizings), ([True], [True])); dock.clear()
            self.assertEqual(dock.tokens.rowCount(), 0); self.assertEqual(dock.rules.count(), 0)
            self.assertEqual(dock.selector, ''); self.assertEqual(role_for_node(Element('p', {'data-mdp-role': 'custom'}), 'paragraph'), 'custom')
    return [RoleAnnotationTest, RoleProofSelectorTest, InspectorDockTest]
expose(globals(), _load_3())
def _load_4():
    from mdprint import presets
    from mdprint.document import JobDocument
    from mdprint.qt_gui.controllers.inspector import InspectorController
    from mdprint.qt_gui.controllers.preview import PreviewController
    from mdprint.qt_gui.notifications import NotificationCentre
    class InspectorControllerTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            cls.app = QApplication.instance() or QApplication([])
        def setUp(self):
            self.doc = JobDocument(presets.default_job()); self.notes = NotificationCentre()
            self.preview = PreviewController(self.doc); self.controller = InspectorController(self.doc, preview=self.preview, notifications=self.notes)
            self.seen = []; self.controller.element_changed.connect(self.seen.append)
        def test_selection_explain_sizing_and_copy_selector(self):
            self.assertFalse(self.controller.request_explain()); self.assertEqual(self.notes.latest.severity, 'warning')
            self.assertFalse(self.controller.copy_selector()); element = {'role': 'heading', 'text': 'Title'}
            self.assertIs(self.controller.set_element(element, 'h1[data-mdp-role="heading"]'), element); self.assertEqual(self.controller.selector, 'h1[data-mdp-role="heading"]')
            explained, sized, copied = ([], [], []); self.controller.explain_requested.connect(explained.append)
            self.controller.sizing_requested.connect(sized.append); self.controller.selector_copied.connect(copied.append)
            self.assertTrue(self.controller.request_explain()); self.assertTrue(self.controller.request_sizing())
            self.assertEqual(explained, [element]); self.assertEqual(sized, [element])
            self.assertEqual(self.controller.copy_selector(), 'h1[data-mdp-role="heading"]'); self.assertEqual(copied, ['h1[data-mdp-role="heading"]'])
            self.controller.clear(); self.assertIsNone(self.controller.element)
            self.assertEqual(self.controller.selector, ''); self.assertIsNone(self.seen[-1])
        def test_override_set_undo_redo_and_remove_in_one_undo(self):
            changed = []; self.controller.override_changed.connect(lambda name, value: changed.append((name, value)))
            self.assertTrue(self.controller.apply_override('--mdp-accent', '#112233')); self.assertEqual(self.doc.job.css.variables['--mdp-accent'], '#112233')
            self.assertIn('inspector override --mdp-accent', self.preview.pending_reason); self.assertEqual(changed[-1], ('--mdp-accent', '#112233'))
            self.assertEqual(self.notes.latest.source, 'inspector'); self.assertTrue(self.controller.apply_override('mdp-rule', '#444444'))
            self.assertEqual(self.doc.job.css.variables['--mdp-rule'], '#444444'); self.assertTrue(self.controller.remove_override('--mdp-accent'))
            self.assertNotIn('--mdp-accent', self.doc.job.css.variables); self.assertIn('--mdp-rule', self.doc.job.css.variables)
            self.assertFalse(self.controller.remove_override('--mdp-accent')); self.doc.undo()
            self.assertEqual(self.doc.job.css.variables['--mdp-accent'], '#112233')
        def test_invalid_variable_and_missing_value_feedback(self):
            self.assertFalse(self.controller.apply_override('', '#fff')); self.assertEqual(self.notes.latest.severity, 'error')
            with self.assertRaises(ValueError):
                self.controller.remove_override('   ')
        def test_app_controller_composes_inspector(self):
            from mdprint.qt_gui.controllers import AppController
            app_controller = AppController(presets.default_job()); self.assertIsInstance(app_controller.inspector, InspectorController)
            self.assertTrue(app_controller.inspector.apply_override('--mdp-accent', '#abcdef')); self.assertEqual(app_controller.document.job.css.variables['--mdp-accent'], '#abcdef')
            self.assertEqual(app_controller.inspector.document, app_controller.document)
    return [InspectorControllerTest]
expose(globals(), _load_4())
def _load_5():
    import contextlib
    import importlib.util
    import io
    import os
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import patch

    from mdprint import presets, printlog
    from mdprint.cli import main
    def have_qt():
        try:
            return importlib.util.find_spec('PySide6.QtWidgets') is not None
        except ModuleNotFoundError:
            return False
    class HistoryCoreTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.addCleanup(self._tmp.cleanup)
            self.dir = Path(self._tmp.name); self._old = os.environ.get(printlog.LOG_ENV)
            self.addCleanup(self._restore_env); os.environ[printlog.LOG_ENV] = str(self.dir / 'printlog.jsonl')
        def _restore_env(self):
            if self._old is None:
                os.environ.pop(printlog.LOG_ENV, None)
            else:
                os.environ[printlog.LOG_ENV] = self._old
        def _record(self, pdf: Path, **over):
            result = SimpleNamespace(source=str(self.dir / 'doc.md'), mode='pages', style='01-ieee-compact', logical_pages=3, sheets=2, engine='msedge.exe (exit 0)', print_pdf=str(pdf), reader_pdf='', job_path=str(self.dir / 'job.json')); printlog.record_build(result, presets.default_job())
            record = printlog.read()[-1]; record.update(over)
            return record
        def test_build_record_keeps_proof_paths_and_resolves_existing_pdf(self):
            pdf = self.dir / 'proof.pdf'; pdf.write_bytes(b'%PDF-1.4\n')
            record = self._record(pdf); self.assertEqual(record['pdf'], str(pdf))
            self.assertEqual(record['job_path'], str(self.dir / 'job.json')); self.assertEqual(printlog.record_pdf(record), pdf)
            missing = self.dir / 'gone.pdf'; self.assertIsNone(printlog.record_pdf({'pdf': str(missing)}))
            launched = []; opened = printlog.open_record(record, launcher=launched.append)
            self.assertEqual(opened, pdf); self.assertEqual(launched, [pdf])
            with self.assertRaises(FileNotFoundError):
                printlog.open_record({'pdf': str(missing)}, launcher=launched.append)
        def test_cli_printlog_open_launches_linked_pdf_and_rejects_bad_index(self):
            pdf = self.dir / 'proof.pdf'; pdf.write_bytes(b'%PDF-1.4\n')
            self._record(pdf); launched = []
            out = io.StringIO()
            with patch.object(printlog, '_launch', launched.append), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = main(['printlog', '--open', '1'])
            self.assertEqual(code, 0); self.assertEqual(launched, [pdf])
            self.assertIn('Opened proof PDF', out.getvalue())
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                bad = main(['printlog', '--open', '9'])
            self.assertEqual(bad, 2)
    @unittest.skipUnless(have_qt(), 'install mdprint[qt] for the Qt history tests')
    class HistoryDialogTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-history-test'])
        def test_dialog_lists_newest_first_and_opens_linked_proof(self):
            from mdprint.qt_gui.history import HistoryDialog
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); old_pdf = root / 'old.pdf'
                new_pdf = root / 'new.pdf'; old_pdf.write_bytes(b'%PDF-1.4\n')
                new_pdf.write_bytes(b'%PDF-1.4\n'); records = [{'timestamp': '2026-12-19T10:00:00', 'kind': 'build', 'input': 'old.md', 'pdf': str(old_pdf), 'mode': 'pages', 'style': 's1', 'logical_pages': 2, 'sheets': 1, 'engine': 'chromium'}, {'timestamp': '2026-12-19T11:00:00', 'kind': 'print', 'pdf': str(new_pdf), 'printer': 'LaserJet', 'paper': 'A4'}, {'timestamp': '2026-12-19T11:05:00', 'kind': 'build', 'input': 'gone.md', 'pdf': str(root / 'gone.pdf')}]
                dialog = HistoryDialog(records=records); self.addCleanup(dialog.deleteLater)
                self.assertEqual(dialog.table.rowCount(), 3); self.assertEqual(dialog.table.item(0, 1).text(), 'build')
                self.assertEqual(dialog.table.item(0, 2).text(), 'gone.md'); self.assertEqual(dialog.table.item(1, 1).text(), 'print')
                self.assertEqual(dialog.table.item(1, 2).text(), 'new.pdf'); dialog.table.selectRow(0)
                self.app.processEvents(); self.assertFalse(dialog.open_button.isEnabled())
                dialog.table.selectRow(1); self.app.processEvents()
                self.assertTrue(dialog.open_button.isEnabled())
                with patch('mdprint.qt_gui.history.QDesktopServices.openUrl') as open_url:
                    opened = dialog.open_selected()
                self.assertEqual(opened, new_pdf); open_url.assert_called_once()
                dialog.table.selectRow(2); self.app.processEvents()
                self.assertTrue(dialog.open_button.isEnabled())
                with patch('mdprint.qt_gui.history.QDesktopServices.openUrl') as open_url:
                    opened = dialog.open_selected()
                self.assertEqual(opened, old_pdf); open_url.assert_called_once()
    return [HistoryCoreTest, HistoryDialogTest]
expose(globals(), _load_5())
def _load_6():
    import contextlib
    import importlib.util
    import io
    import json
    import os
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import patch

    from mdprint import presets, printlog
    from mdprint.cli import main
    def have_qt():
        try:
            return importlib.util.find_spec('PySide6.QtWidgets') is not None
        except ModuleNotFoundError:
            return False
    def run_cli(*argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(list(argv))
        return (code, out.getvalue())
    class ProofNotesCoreTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.addCleanup(self._tmp.cleanup)
            self.dir = Path(self._tmp.name); self._old = os.environ.get(printlog.LOG_ENV)
            self.addCleanup(self._restore); os.environ[printlog.LOG_ENV] = str(self.dir / 'printlog.jsonl')
            result = SimpleNamespace(source=str(self.dir / 'doc.md'), mode='pages', style='s1', logical_pages=2, sheets=1, engine='chromium', print_pdf=str(self.dir / 'proof.pdf'), reader_pdf='', job_path=str(self.dir / 'job.json')); printlog.record_build(result, presets.default_job())
            self.record = printlog.read()[0]
        def _restore(self):
            if self._old is None:
                os.environ.pop(printlog.LOG_ENV, None)
            else:
                os.environ[printlog.LOG_ENV] = self._old
        def test_note_sidecar_roundtrip_clear_and_describe(self):
            self.assertEqual(printlog.notes_path(), self.dir / 'printlog-notes.json'); self.assertEqual(printlog.record_note(self.record), '')
            printlog.set_note(self.record, 'check the gutter on sheet 2'); self.assertEqual(printlog.record_note(self.record), 'check the gutter on sheet 2')
            with_note = printlog.read_with_notes(); self.assertEqual(with_note[0]['note'], 'check the gutter on sheet 2')
            self.assertIn('note: check the gutter', printlog.describe(with_note[0])); printlog.set_note(self.record, '')
            self.assertEqual(printlog.notes(), {}); self.assertNotIn('note', printlog.read_with_notes()[0])
        def test_damaged_sidecar_reads_empty(self):
            printlog.notes_path().write_text('{broken', encoding='utf-8'); self.assertEqual(printlog.notes(), {})
            printlog.set_note(self.record, 'fresh'); self.assertEqual(printlog.record_note(self.record), 'fresh')
        def test_cli_notes_attach_clear_and_json(self):
            code, out = run_cli('printlog', '--note', '1', 'gutter check'); self.assertEqual(code, 0)
            self.assertIn('Note saved for history entry 1.', out); self.assertIn('note: gutter check', out)
            code, out = run_cli('printlog', '--json'); self.assertEqual(code, 0)
            payload = json.loads(out); self.assertEqual(payload['records'][0]['note'], 'gutter check')
            self.assertEqual(payload['notes_path'], str(printlog.notes_path())); code, out = run_cli('printlog', '--note', '1', '')
            self.assertEqual(code, 0); self.assertIn('Note cleared', out)
            self.assertEqual(printlog.notes(), {}); code, out = run_cli('printlog', '--note', '9', 'bad')
            self.assertEqual(code, 2); self.assertIn('out of range', out)
    @unittest.skipUnless(have_qt(), 'install mdprint[qt] for the Qt history tests')
    class ProofNotesQtTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-notes-test'])
        def test_dialog_shows_edits_note_and_opens_job_json(self):
            from mdprint.qt_gui.history import HistoryDialog
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); pdf = root / 'proof.pdf'
                job = root / 'job.json'; pdf.write_bytes(b'%PDF-1.4\n')
                job.write_text('{}', encoding='utf-8'); records = [{'timestamp': '2026-12-24T10:00:00', 'kind': 'build', 'input': 'doc.md', 'pdf': str(pdf), 'job_path': str(job), 'mode': 'pages', 'style': 's1', 'logical_pages': 1, 'sheets': 1}]
                dialog = HistoryDialog(records=records); self.addCleanup(dialog.deleteLater)
                self.assertEqual(dialog.table.columnCount(), len(dialog.COLUMNS)); dialog.table.selectRow(0)
                self.app.processEvents(); self.assertTrue(dialog.note_button.isEnabled())
                self.assertTrue(dialog.job_button.isEnabled())
                with patch('mdprint.qt_gui.history.QInputDialog.getText', return_value=('verify fold', True)):
                    self.assertEqual(dialog.edit_note(), 'verify fold')
                self.assertEqual(dialog.table.item(0, len(dialog.COLUMNS) - 1).text(), 'verify fold'); self.assertEqual(printlog.record_note(records[0]), 'verify fold')
                self.assertEqual(dialog.status.text(), 'Note saved.')
                with patch('mdprint.qt_gui.history.QDesktopServices.openUrl') as open_url:
                    self.assertEqual(dialog.open_job(), job)
                open_url.assert_called_once()
                with patch('mdprint.qt_gui.history.QInputDialog.getText', return_value=('', True)):
                    self.assertEqual(dialog.edit_note(), '')
                self.assertEqual(dialog.status.text(), 'Note cleared.')
    return [ProofNotesCoreTest, ProofNotesQtTest]
expose(globals(), _load_6())
def _load_7():
    from mdprint.qt_gui.editor_session import (
        Change,
        EditorSession,
        Transaction,
        format_saved_tooltip,
    )
    class BaselineTest(unittest.TestCase):
        def test_capture_sets_saved_baseline_and_clears_dirty(self):
            session = EditorSession(); session.capture_baseline({'quick.override.content.accent_color': '#111111', 'css.inline': 'p { color: red; }'})
            self.assertEqual(session.saved('quick.override.content.accent_color'), '#111111'); self.assertEqual(session.current('css.inline'), 'p { color: red; }')
            self.assertFalse(session.dirty()); session.set('quick.override.content.accent_color', '#222222')
            self.assertTrue(session.dirty('quick.override.content.accent_color')); self.assertTrue(session.dirty())
            session.capture_baseline({'quick.override.content.accent_color': '#222222'}, prefix='quick.'); self.assertFalse(session.dirty())
        def test_capture_with_prefix_removes_stale_keys(self):
            session = EditorSession(); session.capture_baseline({'css.override:--mdp-a': '1', 'quick.x': 'keep'}, prefix='css.')
            session.capture_baseline({'css.override:--mdp-b': '2'}, prefix='css.'); self.assertEqual(session.saved('css.override:--mdp-a'), None)
            self.assertEqual(session.saved('css.override:--mdp-b'), '2'); self.assertEqual(session.saved('quick.x'), 'keep')
            self.assertFalse(session.has_baseline_prefix('css.override:--mdp-a')); self.assertTrue(session.has_baseline_prefix('css.override:--mdp-b'))
        def test_snapshots_are_copies_and_tooltips_are_deterministic(self):
            session = EditorSession(); session.capture_baseline({'value': 'saved'})
            snapshot = session.snapshot; snapshot['value'] = 'mutated'
            self.assertEqual(session.current('value'), 'saved'); self.assertEqual(session.saved_tooltip('value', 'Base'), 'Base')
            session.set('value', 'new'); self.assertEqual(session.saved_tooltip('value', 'Base'), 'Base\nSaved: saved')
            self.assertEqual(format_saved_tooltip('Base', 'saved', True), 'Base\nSaved: saved'); self.assertEqual(format_saved_tooltip('Base', 'saved', False), 'Base')
            self.assertEqual(format_saved_tooltip('Base', '', True), 'Base')
    class HistoryTest(unittest.TestCase):
        def test_set_undo_redo_and_redo_cleared_by_new_edit(self):
            session = EditorSession(); session.capture_baseline({'a': 'one'})
            session.set('a', 'two'); self.assertTrue(session.can_undo)
            self.assertFalse(session.can_redo); tx = session.undo()
            self.assertIsInstance(tx, Transaction); self.assertEqual(session.current('a'), 'one')
            self.assertTrue(session.can_redo); self.assertFalse(session.can_undo)
            session.redo(); self.assertEqual(session.current('a'), 'two')
            self.assertFalse(session.can_redo); session.set('a', 'three')
            self.assertFalse(session.can_redo); changed = session.undo()
            self.assertEqual(changed.changes[0], Change('a', 'two', 'three'))
        def test_transaction_groups_changes_and_rollback_restores_values(self):
            session = EditorSession(); session.capture_baseline({'a': 'one', 'b': 'two'})
            with session.transaction('pair'):
                session.set('a', 'A'); session.set('b', 'B')
            self.assertEqual(session.changed_keys(), {'a', 'b'}); transaction = session.undo()
            self.assertEqual(transaction.name, 'pair'); self.assertEqual(session.current('a'), 'one')
            self.assertEqual(session.current('b'), 'two'); session.redo()
            self.assertEqual(session.current('a'), 'A')
            with self.assertRaises(RuntimeError):
                with session.transaction('broken'):
                    session.set('a', 'failed'); session.set('new', 'temporary')
                    raise RuntimeError('nope')
            self.assertEqual(session.current('a'), 'A'); self.assertEqual(session.current('new'), None)
            self.assertTrue(session.dirty('a'))
        def test_nested_begin_is_refused_and_noop_transaction_adds_no_history(self):
            session = EditorSession(); session.capture_baseline({'a': 1})
            session.begin('outer')
            with self.assertRaises(RuntimeError):
                session.begin('inner')
            session.rollback()
            with session.transaction('noop'):
                session.set('a', 1)
            self.assertFalse(session.can_undo); self.assertFalse(session.dirty())
        def test_subscribers_are_notified_on_edit_undo_and_redo(self):
            session = EditorSession(); calls = []
            unsubscribe = session.subscribe(lambda: calls.append(session.dirty())); session.capture_baseline({'a': '1'})
            session.set('a', '2'); session.undo()
            session.redo(); unsubscribe()
            session.set('a', '3'); self.assertEqual(calls, [False, True, False, True])
            self.assertTrue(session.dirty())
    return [BaselineTest, HistoryTest]
expose(globals(), _load_7())
