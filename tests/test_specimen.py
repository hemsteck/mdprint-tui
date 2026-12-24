"""Specimen fixture, per-group cache keys, gallery widget and CLI."""
from __future__ import annotations

import json
import tempfile
import time
import types
import unittest
from pathlib import Path

from mdprint import presets, specimen
from mdprint.cli_gallery import cmd_gallery
from mdprint.styles import load_styles


class SpecimenCoreTest(unittest.TestCase):
    def setUp(self):
        self.job = presets.default_job()
        self.style = load_styles()[0]

    def test_canonical_fixture_has_eight_groups_and_required_elements(self):
        text = specimen.fixture_text()
        slices = specimen.fixture_slices()
        self.assertEqual(list(slices), list(specimen.GROUP_KEYS))
        self.assertEqual(len(slices), 8)
        for needle in ("# Specimen H1", "## Heading level two", "### Heading level three",
                       "#### Heading level four", "```python", "| Feature | Setting | Value |",
                       "[ ] Open task item", "[x] Completed task item", "[^spec]",
                       "[!NOTE]", "> A plain pull quotation"):
            self.assertIn(needle, text)
        self.assertNotIn("specimen:typography", slices["typography"])
        self.assertIn("Specimen H1", slices["typography"])
        self.assertIn("| Feature |", slices["tables"])
        self.assertIn("def specimen_hello", slices["code"])
        for key, label in specimen.GROUPS:
            self.assertTrue(label)
            self.assertTrue(specimen.fixture_group_text(key).strip())

    def test_table_padding_change_dirties_only_tables_card(self):
        keys = {item.group: item.cache_key for item in specimen.specimen_items(self.job, self.style)}
        self.job.content.cell_pad_mm = 1.75
        changed = {item.group: item.cache_key for item in specimen.specimen_items(self.job, self.style)}
        dirty = [group for group in keys if keys[group] != changed[group]]
        self.assertEqual(dirty, ["tables"])
        self.job.content.para_gap_mm = 2.1
        changed2 = {item.group: item.cache_key for item in specimen.specimen_items(self.job, self.style)}
        dirty2 = [group for group in changed if changed[group] != changed2[group]]
        self.assertIn("paragraphs", dirty2)
        self.assertNotIn("tables", dirty2)

    def test_gallery_cli_json_lists_specimen_and_keys(self):
        import contextlib
        import io

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = cmd_gallery(types.SimpleNamespace(job="", style="", json=True,
                                                     specimen=True))
        self.assertEqual(code, 0)
        payload = json.loads(buffer.getvalue())
        self.assertEqual(payload["groups"], list(specimen.GROUP_KEYS))
        self.assertEqual(len(payload["items"]), 8)
        self.assertTrue(all(item["cache_key"] for item in payload["items"]))
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(cmd_gallery(types.SimpleNamespace(job="", style="", json=False,
                                                               specimen=True)), 0)
        self.assertIn("Typography", buffer.getvalue())

    def test_fixture_builds_through_the_real_pipeline(self):
        try:
            import pymupdf as fitz
        except ImportError:
            self.skipTest("pymupdf is not installed")
        from mdprint import pipeline

        job = presets.default_job()
        job.renderer = "weasyprint"
        ids = [style.id for style in load_styles()]
        job.style_id = job.css.style_id = "report" if "report" in ids else ids[0]
        if hasattr(job.content, "footnotes"):
            job.content.footnotes = True
        if hasattr(job.content, "toc"):
            job.content.toc = True
        with tempfile.TemporaryDirectory() as tmp:
            job.inputs = [str(specimen.SPECIMEN_PATH)]
            job.output_dir = tmp
            result = pipeline.build_job(job)[0]
            pdf = Path(result.print_pdf)
            self.assertTrue(pdf.is_file() and pdf.stat().st_size > 0)
            doc = fitz.open(pdf)
            try:
                text = " ".join(" ".join(page.get_text() for page in doc).split())
            finally:
                doc.close()
            for needle in ("Specimen H1", "Heading level two", "Heading level four",
                           "A plain pull quotation", "specimen_hello", "Feature"):
                self.assertIn(needle, text)


class SpecimenGalleryQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def _wait(self, predicate, timeout=3.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.app.processEvents()
            if predicate():
                return True
            time.sleep(0.01)
        return predicate()

    def test_first_paint_caches_and_table_change_dirties_only_tables(self):
        from mdprint.qt_gui.specimen_gallery import SpecimenGallery

        job = presets.default_job()
        style = load_styles()[0]
        calls = []

        def renderer(j, s, group, markdown):
            calls.append(group)
            return f"<div class='specimen-{group}'>{group}</div>"

        gallery = SpecimenGallery(renderer=renderer)
        gallery.set_job(job, style)
        requested = gallery.paint()
        self.assertEqual(len(requested), 8)
        gallery.wait(2)
        self._wait(lambda: len(gallery.cache) == 8)
        self.assertEqual(gallery.cached_groups(), list(specimen.GROUP_KEYS))
        self.assertEqual(len(calls), 8)
        self.assertEqual(gallery.paint(), [])
        self.assertEqual(len(calls), 8)
        job.content.cell_pad_mm = 1.9
        gallery.set_job(job, style)
        self.assertEqual(gallery.paint(), ["tables"])
        gallery.wait(2)
        self._wait(lambda: len(calls) == 9)
        self.assertEqual(calls[-1], "tables")
        self.assertEqual(gallery.cards.count(), 8)
        # changing active card updates the large preview from cache
        gallery._select_row(0)
        self.assertEqual(gallery.active_group, "typography")
        self.assertIn("typography", gallery.active.toPlainText())
        gallery.close_gallery()

    def test_stale_render_result_is_rejected(self):
        from mdprint.qt_gui.specimen_gallery import SpecimenGallery

        job = presets.default_job()
        style = load_styles()[0]
        gallery = SpecimenGallery(renderer=lambda j, s, g, md: g)
        gallery.set_job(job, style)
        item = gallery.items[0]
        gallery.preview.schedule("newer")
        gallery._result_ready("specimen:typography",
                              (0, item.group, item.cache_key, "stale"))
        self.assertEqual(gallery.cache, {})
        current = gallery.preview.generation
        gallery._result_ready("specimen:typography",
                              (current, item.group, item.cache_key, "fresh"))
        self.assertEqual(gallery.cache[item.cache_key], "fresh")


if __name__ == "__main__":
    unittest.main()


class StyleGalleryTabsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_style_gallery_has_styles_and_specimens_tabs(self):
        from PySide6.QtWidgets import QTabWidget

        from mdprint.qt_gui.style_tools import StyleGallery

        gallery = StyleGallery(None, presets.default_job())
        try:
            self.assertIsInstance(gallery.tabs, QTabWidget)
            labels = [gallery.tabs.tabText(i) for i in range(gallery.tabs.count())]
            self.assertEqual(labels, ["Styles", "Specimens"])
            gallery.tabs.setCurrentIndex(1)
            self.app.processEvents()
            self.assertIsNotNone(gallery.specimens.job)
            self.assertTrue(gallery.specimens.cards.count() == 8)
            gallery.specimens.close_gallery()
            gallery.specimens.wait(1)
        finally:
            gallery.deleteLater()
            self.app.processEvents()
