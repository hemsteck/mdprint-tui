"""StyleBot core, CSS workbench grouping, expanded defaults and preview picker."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mdprint import stylebot
from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec


def have_qt():
    try:
        return importlib.util.find_spec("PySide6.QtWidgets") is not None
    except ModuleNotFoundError:
        return False


class StyleBotCoreTest(unittest.TestCase):
    def test_grouped_properties_cover_spacing_border_size_type(self):
        titles = [title for title, _rows in stylebot.GROUPS]
        self.assertEqual(titles, ["Spacing", "Border & background", "Size", "Typography"])
        for name in ("margin-top", "margin-right", "padding-left", "border-width",
                     "background-color", "width", "max-width", "font-size",
                     "line-height", "color", "text-align"):
            self.assertIn(name, stylebot.PROPERTY_LABELS)

    def test_upsert_read_reset_block_round_trip(self):
        css = "/* base */\nmain p { color: black; }\n"
        css = stylebot.upsert_block(css, "main p", {
            "margin-top": "2mm", "padding-left": "4pt", "color": "#1f3a5f"})
        self.assertIn("/* mdprint-stylebot: main p */", css)
        self.assertIn("margin-top: 2mm;", css)
        self.assertIn("padding-left: 4pt;", css)
        self.assertIn("color: #1f3a5f;", css)
        self.assertIn("main p { color: black; }", css)
        self.assertEqual(stylebot.read_block(css, "main p"),
                         {"margin-top": "2mm", "padding-left": "4pt", "color": "#1f3a5f"})
        updated = stylebot.upsert_block(css, "main p", {"padding-left": "6pt"})
        self.assertEqual(updated.count("mdprint-stylebot: main p"), 1)
        self.assertEqual(stylebot.read_block(updated, "main p"), {"padding-left": "6pt"})
        self.assertNotIn("margin-top", stylebot.read_block(updated, "main p"))
        removed = stylebot.remove_block(updated, "main p")
        self.assertNotIn("mdprint-stylebot", removed)
        self.assertIn("main p { color: black; }", removed)
        self.assertEqual(stylebot.read_block(stylebot.upsert_block("", "main p", {}), "main p"), {})

    def test_validation_rejects_bad_selector_and_values(self):
        for bad in ("", "main p {", "a; b", "a\nb", "a */ b"):
            with self.assertRaises(ValueError):
                stylebot.validate_selector(bad)
        self.assertEqual(stylebot.validate_selector("main p:first-child"), "main p:first-child")
        self.assertTrue(stylebot.validate_value("margin-top", "2"))  # unit required
        self.assertTrue(stylebot.validate_value("padding-top", "-2mm"))  # nonnegative
        self.assertEqual(stylebot.validate_value("margin-top", "-2mm"), "")
        self.assertEqual(stylebot.validate_value("margin-top", "auto"), "")
        self.assertEqual(stylebot.validate_value("width", "50%"), "")
        self.assertTrue(stylebot.validate_value("color", "notacolour"))
        self.assertEqual(stylebot.validate_value("color", "teal"), "")
        self.assertEqual(stylebot.validate_value("border-style", "dashed"), "")
        self.assertTrue(stylebot.validate_value("border-style", "wavy"))
        self.assertEqual(stylebot.validate_value("font-weight", "600"), "")
        self.assertEqual(stylebot.validate_value("line-height", "1.35"), "")
        self.assertTrue(stylebot.validate_value("font-family", "Arial; color:red"))
        self.assertEqual(stylebot.validate_value("text-align", "center"), "")

    def test_apply_to_job_and_read_survives_existing_job_formats(self):
        job = Job()
        css = stylebot.apply_to_job(job, "section h2", {"margin-bottom": "1.5mm"})
        self.assertEqual(job.css.extra_css, css)
        self.assertEqual(stylebot.read_block(job.css.extra_css, "section h2"),
                         {"margin-bottom": "1.5mm"})
        # Round-trip through the existing job JSON helper keeps the string intact.
        clone = Job.from_dict(job.to_dict())
        self.assertEqual(clone.css.extra_css, css)

    def test_page_blocks_and_hit_testing(self):
        import pymupdf as fitz
        doc = fitz.open()
        page = doc.new_page(width=300, height=400)
        page.insert_text((40, 80), "Pick me please", fontsize=12)
        page.insert_text((40, 240), "Second block", fontsize=12)
        blocks = stylebot.page_blocks(page)
        self.assertGreaterEqual(len(blocks), 2)
        first = next(block for block in blocks if "Pick me" in block.text)
        self.assertIn("PDF text", first.description)
        self.assertEqual(stylebot.block_at(blocks, 45, 76), first)
        self.assertIsNone(stylebot.block_at(blocks, 290, 390))

    def test_view_transform_roundtrip_and_scroll(self):
        t = stylebot.view_transform((600, 800), (300, 400), mode="fit")
        self.assertAlmostEqual(t.scale, 2.0)
        self.assertEqual(t.to_view(100, 150), (200.0, 300.0))
        self.assertEqual(t.to_page(200.0, 300.0), (100.0, 150.0))
        self.assertEqual(t.rect_px((10, 20, 30, 40)), (20.0, 40.0, 60.0, 80.0))
        custom = stylebot.view_transform((500, 500), (400, 800), mode="custom",
                                         zoom=1.5, scroll=(20, 30))
        self.assertAlmostEqual(custom.scale, 1.5)
        self.assertEqual(custom.to_view(0, 0), (-20.0, -30.0))


@unittest.skipUnless(have_qt(), "install mdprint[qt] for StyleBot tests")
class StyleBotQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication(["mdprint-stylebot-tests"])

    def _window(self):
        from PySide6.QtCore import QSettings

        from mdprint import presets
        from mdprint.qt_gui.window import MainWindow

        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        prefs_file = root / "qt-prefs.ini"

        class LocalSettings:
            Format = QSettings.Format
            Scope = QSettings.Scope

            @staticmethod
            def defaultFormat():
                return QSettings.defaultFormat()

            def __new__(cls, *_args, **_kwargs):
                return QSettings(str(prefs_file), QSettings.Format.IniFormat)

        settings_patch = patch("mdprint.qt_gui.window.QSettings", new=LocalSettings)
        settings_patch.start()
        self.addCleanup(settings_patch.stop)
        env = patch.dict("os.environ", {
            "MDPRINT_PRESETS": str(root / "presets.json"),
            "MDPRINT_LOCKS": str(root / "locks.json"),
            "MDPRINT_ACTIVITY": str(root / "activity.jsonl"),
            "MDPRINT_PREFS": str(root / "prefs.json"),
        })
        env.start()
        self.addCleanup(env.stop)
        window = MainWindow(presets.default_job())
        window.resize(1400, 860)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        return window

    def test_stylebot_tab_controls_apply_and_reset_signal(self):
        from mdprint.qt_gui.stylebot_panel import StyleBotPanel
        panel = StyleBotPanel()
        self.addCleanup(panel.deleteLater)
        applied, reset = [], []
        panel.rule_applied.connect(lambda selector, values: applied.append((selector, values)))
        panel.rule_reset.connect(reset.append)
        panel.selector.setText("main p")
        panel.entries["margin-top"].setText("2mm")
        panel.entries["padding-left"].setText("4pt")
        panel.entries["color"].setText("#1f3a5f")
        panel.apply_button.click()
        self.assertEqual(applied, [("main p", {"margin-top": "2mm", "padding-left": "4pt",
                                               "color": "#1f3a5f"})])
        self.assertIn("Applied 3", panel.status.text())
        panel.reset_button.click()
        self.assertEqual(reset, ["main p"])
        job = Job(css=CssSpec(extra_css=stylebot.upsert_block(
            "", "main p", {"margin-top": "2mm", "color": "teal"})))
        panel.sync(job)
        self.assertEqual(panel.entries["margin-top"].text(), "2mm")
        self.assertEqual(panel.entries["color"].text(), "teal")
        panel.entries["color"].setText("notacolour")
        applied.clear()
        panel.apply_button.click()
        self.assertEqual(applied, [])
        self.assertIn("CSS colour", panel.status.text())

    def test_css_workbench_groups_stylebot_tab_and_filters(self):
        from mdprint.qt_gui.css_workbench import CssWorkbenchPanel
        panel = CssWorkbenchPanel()
        self.addCleanup(panel.deleteLater)
        panel.sync(Job())
        self.assertEqual([panel.inner.tabText(i) for i in range(panel.inner.count())],
                         ["Variables", "Inline CSS", "StyleBot"])
        self.assertEqual(panel.table.columnCount(), len(panel.COLUMNS))
        self.assertEqual(panel.COLUMNS[4], "Group")
        self.assertGreater(panel.table.rowCount(), 0)
        self.assertIs(panel.inner.widget(2), panel.stylebot)
        self.assertGreater(panel.group_filter.count(), 1)
        panel.group_filter.setCurrentText("Tables")
        self.app.processEvents()
        visible = [panel.table.item(row, 0).text() for row in range(panel.table.rowCount())
                   if not panel.table.isRowHidden(row)]
        self.assertTrue(visible)
        self.assertTrue(all(panel.table.item(row, 4).text() == "Tables"
                            for row in range(panel.table.rowCount())
                            if not panel.table.isRowHidden(row)))

    def test_all_settings_sections_and_css_groups_start_expanded(self):
        from mdprint import presets
        from mdprint.qt_gui.css_workspace import CssWorkspace
        from mdprint.qt_gui.settings import SettingsPanel
        panel = SettingsPanel(presets.default_job())
        self.addCleanup(panel.deleteLater)
        sections = [section for view in panel.sidebar_views
                    for section in view.sections.values()]
        self.assertTrue(sections)
        self.assertTrue(all(section.expanded for section in sections))
        workspace = CssWorkspace(None, Job())
        self.addCleanup(workspace.deleteLater)
        view = workspace.variables
        view.group_by.setCurrentIndex(view.group_by.findData("group"))
        self.app.processEvents()
        self.assertGreater(view.tree.topLevelItemCount(), 0)
        self.assertTrue(all(view.tree.topLevelItem(index).isExpanded()
                            for index in range(view.tree.topLevelItemCount())))

    def test_window_stylebot_apply_and_undo(self):
        window = self._window()
        window._stylebot_applied("main p", {"margin-top": "3mm", "color": "#123456"})
        self.assertIn("mdprint-stylebot: main p", window.job.css.extra_css)
        self.assertIn("margin-top: 3mm;", window.job.css.extra_css)
        self.assertIn("color: #123456;", window.job.css.extra_css)
        self.assertTrue(window.settings.can_undo())
        window.settings.undo()
        self.assertNotIn("mdprint-stylebot: main p", window.job.css.extra_css)
        window._stylebot_reset("main p")

    def test_pdf_block_picker_loads_blocks_maps_hover_and_emits_click(self):
        import pymupdf as fitz
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtPdfWidgets import QPdfView

        from mdprint.qt_gui.stylebot_panel import PdfBlockPicker

        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        pdf = tmp / "pick.pdf"
        doc = fitz.open()
        page = doc.new_page(width=300, height=400)
        page.insert_text((40, 80), "Pick this block", fontsize=12)
        doc.save(pdf)
        doc.close()
        view = QPdfView()
        self.addCleanup(view.deleteLater)
        document = QPdfDocument()
        self.addCleanup(document.deleteLater)
        document.load(str(pdf))
        view.setDocument(document)
        view.setPageMode(QPdfView.PageMode.SinglePage)
        view.setZoomMode(QPdfView.ZoomMode.FitInView)
        view.resize(500, 500)
        view.show()
        self.app.processEvents()

        class Pane:
            path = str(pdf)
            nav = view.pageNavigator()

        Pane.view = view
        picker = PdfBlockPicker(Pane())
        self.addCleanup(picker.rubber.deleteLater)
        picked = []
        picker.block_picked.connect(picked.append)
        picker.set_enabled(True)
        self.assertTrue(picker.blocks)
        block = next(item for item in picker.blocks if "Pick this block" in item.text)
        transform = picker._transform()
        x0, y0, x1, y1 = block.box
        vx, vy = transform.to_view((x0 + x1) / 2, (y0 + y1) / 2)
        found, _ = picker._block_at(QPointF(vx, vy))
        self.assertEqual(found.text, block.text)
        event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(vx, vy),
                            QPointF(vx, vy), Qt.MouseButton.LeftButton,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        picker.eventFilter(view.viewport(), event)
        self.assertTrue(picked)
        self.assertEqual(picked[0].text, block.text)
        picker.set_enabled(False)
        self.assertFalse(picker.rubber.isVisible())

    def test_pick_selector_resolves_draft_block(self):
        from mdprint import geometry
        from mdprint.qt_gui.stylebot_panel import resolve_block_selector
        from mdprint.styles import get_style
        from mdprint.typesetting import Document

        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        source = tmp / "sample.md"
        source.write_text("# Heading\n\nHello StyleBot world.\n", encoding="utf-8")
        job = Job(mode="pages", inputs=[str(source)], content=ContentSpec(columns=1),
                  sheet=SheetSpec(paper="A4"))
        style = get_style(job.effective_style_id(), job.css.style_dir or None)
        geom = geometry.resolve(job, style)
        document = Document(job, source, style, geom)
        document.typeset()
        block = stylebot.PreviewBlock(
            (0, 0, 10, 10), "PDF text · Helvetica · 12.00 pt · #000000\nHello StyleBot world")
        selector = resolve_block_selector(job, source, block)
        self.assertTrue(selector)
        self.assertIn("p", selector)
        self.assertEqual(resolve_block_selector(job, None, block), "")
        self.assertEqual(resolve_block_selector(job, source, stylebot.PreviewBlock(
            (0, 0, 1, 1), "PDF text · x\nNo such paragraph anywhere")), "")


if __name__ == "__main__":
    unittest.main()
