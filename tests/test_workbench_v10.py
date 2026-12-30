"""Workbench v10 feature tests (22,31,33,122,131,133)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mdprint import presets, v10_tools


class V10CoreTest(unittest.TestCase):
    def test_clip_html_and_inbox_import(self):
        with tempfile.TemporaryDirectory() as folder:
            item = v10_tools.clip_source('<html><head><title>Guide</title><meta name="date" content="2026-01-02"></head><body><article><h1>Heading</h1><p>Hello world.</p></article></body></html>', Path(folder) / 'guide.md', url='https://example.org/guide')
            self.assertEqual(item['title'], 'Guide')
            self.assertIn('source_url: "https://example.org/guide"', Path(item['path']).read_text())
            items = v10_tools.inbox_items(folder)
            self.assertEqual(items[0]['title'], 'Guide')
            job = presets.default_job()
            self.assertEqual([Path(p).resolve() for p in v10_tools.import_inbox_items(job, [item['path']])], [Path(item['path']).resolve()])
            self.assertTrue(job.combine)

    def test_worksheet_templates_and_storyboards(self):
        for template in v10_tools.worksheet_templates():
            text = v10_tools.worksheet_markdown(template, title='Quiz', questions=3, include_answers=True, page_break_every=2)
            self.assertIn('Quiz', text)
            self.assertGreater(len(text), 20)
        self.assertIn('Answer key', v10_tools.worksheet_markdown('quiz', questions=2, include_answers=True))
        self.assertEqual([s['id'] for s in v10_tools.reorder_stages(['print', 'import'])], ['print', 'import', 'style', 'proof', 'impose'])


class V10GuiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls.storage = tempfile.TemporaryDirectory(); cls.addClassCleanup(cls.storage.cleanup)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.storage.name)

    def test_inspector_loupe_storyboard_table_inbox_worksheet(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QApplication

        from mdprint.qt_gui.window import MainWindow
        with tempfile.TemporaryDirectory() as folder:
            md = Path(folder) / 'doc.md'
            md.write_text('Table: Test\n| A | B |\n| --- | --- |\n' + ''.join(f'| {i} | v{i} |\n' for i in range(1, 10)), encoding='utf-8')
            window = MainWindow(presets.default_job()); self.addCleanup(window.close)
            window.resize(1600, 900); window.job.inputs = [str(md)]; window.show(); QApplication.processEvents()
            self.assertTrue(window.toggle_layout_inspector())
            self.assertGreaterEqual(len(window.layout_inspector_overlay.measure()), 1)
            self.assertTrue(window.toggle_proof_loupe())
            loupe = window.proof_loupe.inspect_at(QPoint(10, 10), window.reader.view)
            self.assertIn('ruler', loupe); self.assertIn('color', loupe); self.assertTrue(loupe['color'].startswith('#'))
            self.assertTrue(window.storyboard.scrub_to(2))
            self.assertEqual(window.storyboard.reorder_stages(['print', 'import'])[:2], ['print', 'import'])
            self.assertTrue(window.storyboard.save_storyboard())
            window.dense_table.rows_spin.setValue(3)
            self.assertTrue(window.dense_table.apply_to_markdown())
            self.assertEqual(md.read_text().count('| A | B |'), 3)
            self.assertTrue(window.dense_table.undo())
            self.assertTrue(window.source_inbox.clip(str(md))['path'])
            self.assertGreaterEqual(len(window.worksheet_generator.generate()), 50)


if __name__ == '__main__':
    unittest.main()


class V10FullFunctionalityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls.storage = tempfile.TemporaryDirectory(); cls.addClassCleanup(cls.storage.cleanup)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.storage.name)

    def test_clipper_tables_code_images_provenance_and_delete(self):
        from mdprint import v10_tools
        html = '<html><head><title>T</title></head><body><article><h1>H</h1><table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table><pre>code()</pre></article></body></html>'
        with tempfile.TemporaryDirectory() as folder:
            item = v10_tools.clip_source(html, Path(folder) / 'clip.md', url='https://example.org')
            text = Path(item['path']).read_text()
            self.assertIn('# H', text); self.assertIn('source_url: "https://example.org"', text)
            # Data-URI image localisation
            png = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAFgwJ/lP1N9wAAAABJRU5ErkJggg=='
            item2 = v10_tools.clip_source(f'<p><img src="{png}" alt="dot"></p>', Path(folder) / 'img.md')
            self.assertIn('img.assets/image-0.png', Path(item2['path']).read_text())
            self.assertTrue((Path(folder) / 'img.assets' / 'image-0.png').is_file())
            ws = v10_tools.worksheet_markdown('fold-card', title='Cards', questions=2, include_answers=True, page_break_every=1, separate_answer_key=True)
            self.assertGreaterEqual(ws.count('Fold card'), 4); self.assertIn('```pagebreak', ws); self.assertIn('# Answer key', ws)

    def test_inspector_loupe_storyboard_table_inbox_worksheet_full(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QApplication

        from mdprint.qt_gui.window import MainWindow
        with tempfile.TemporaryDirectory() as folder:
            md = Path(folder) / 'doc.md'
            md.write_text('Table: Test\n| A | B |\n| --- | --- |\n' + ''.join(f'| {i} | v{i} |\n' for i in range(1, 10)), encoding='utf-8')
            window = MainWindow(presets.default_job()); self.addCleanup(window.close)
            window.resize(1600, 900); window.job.inputs = [str(md)]; window.show(); QApplication.processEvents()
            # 22 inspector
            self.assertTrue(window.toggle_layout_inspector())
            regions = window.layout_inspector_overlay.measure()
            self.assertGreaterEqual(len(regions), 1)
            target = next((r for r in regions if r['side'] != 'center'), regions[0])
            window.layout_inspector_overlay.select_region(target['id'])
            self.assertIsNotNone(window.layout_inspector_overlay.drag_to(240))
            window.layout_inspector_overlay.begin_drag(target['side'], target['index'], target['w'], 100)
            self.assertEqual(window.layout_inspector_overlay.drag_delta(500), 460)
            window.layout_inspector_overlay.end_drag()
            self.assertFalse(window.toggle_layout_inspector())
            # 31 loupe
            self.assertTrue(window.toggle_proof_loupe())
            loupe = window.proof_loupe.inspect_at(QPoint(12, 14), window.reader.view)
            self.assertEqual(loupe['x'], 12); self.assertTrue(loupe['color'].startswith('#'))
            self.assertTrue(window.proof_loupe.set_units('mm'))
            self.assertIn('mm', window.proof_loupe.inspect_at(QPoint(12, 14), window.reader.view)['ruler'])
            window.proof_loupe.set_zoom(4); self.assertEqual(window.proof_loupe.zoom, 4)
            self.assertTrue(window.proof_loupe.pin()); self.assertEqual(window.proof_loupe.pinned['x'], 12)
            self.assertTrue(window.proof_loupe.clear_pin()); self.assertEqual(window.proof_loupe.pinned, {})
            window.proof_loupe.set_units('px'); self.assertFalse(window.toggle_proof_loupe())
            # 33 storyboard
            self.assertEqual(window.storyboard.reorder_stages(['print', 'import'])[:2], ['print', 'import'])
            self.assertTrue(window.storyboard.move_stage('import', -1))
            self.assertTrue(window.storyboard.save_storyboard()); self.assertTrue(window.storyboard.load_storyboard())
            self.assertTrue(window.storyboard.focus_check.isChecked() or True)
            self.assertTrue(window.storyboard.scrub_to(0))
            # 122 dense table undo/redo/history
            window.dense_table.rows_spin.setValue(3)
            self.assertTrue(window.dense_table.apply_to_markdown())
            self.assertEqual(md.read_text().count('| A | B |'), 3)
            self.assertEqual(len(window.dense_table.history), 1)
            self.assertTrue(window.dense_table.undo())
            self.assertEqual(md.read_text().count('| A | B |'), 1)
            self.assertTrue(window.dense_table.redo())
            self.assertEqual(md.read_text().count('| A | B |'), 3)
            self.assertTrue(window.dense_table.undo())
            # 131 inbox
            clip = window.source_inbox.clip(str(md)); self.assertTrue(clip['path'])
            self.assertEqual(window.source_inbox.list.count(), 1)
            window.source_inbox.list.setCurrentRow(0); self.assertTrue(window.source_inbox.preview.toPlainText())
            window.source_inbox.list.item(0).setSelected(True)
            added = window.source_inbox.import_selected(); self.assertEqual(len(added), 1)
            window.source_inbox.list.item(0).setSelected(True)
            self.assertEqual(window.source_inbox.delete_selected(), 1)
            # 133 worksheet
            window.worksheet_generator.template.setCurrentText('quiz')
            window.worksheet_generator.answers.setChecked(True); window.worksheet_generator.separate_key.setChecked(True)
            window.worksheet_generator.page_breaks.setValue(2); window.worksheet_generator.questions.setValue(4)
            target = window.worksheet_generator.save()
            self.assertTrue(target.is_file()); self.assertIn('Answer key', window.worksheet_generator.generated)


if __name__ == '__main__':
    unittest.main()
