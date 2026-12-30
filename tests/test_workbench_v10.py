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
