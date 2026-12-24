"""Shared settled render: count, preview and 1:1 reuse one full render; keys invalidate."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf as fitz

from mdprint import pipeline, presets
from mdprint.geometry import resolve


class SettledRenderTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.md = self.root / "doc.md"
        self.md.write_text("# Title\n\nSome text.\n", encoding="utf-8")
        self.job = presets.default_job()
        self.cache = self.root / "cache"
        self.renders = []

    def fake_typeset(self, job, md, style, char_limit, dependencies=None):
        # Full renders include style/font/variable identity, like the real CSS path.
        key = (job.content.columns, job.content.body_font, job.effective_style_id(),
               tuple(sorted(job.css.variables.items())), char_limit)
        return f"<html>{key}</html>", resolve(job, style)

    def fake_render(self, html, key, renderer, html_path, pdf_path, **kwargs):
        self.renders.append(key)
        with fitz.open() as pdf:
            for _ in range(3):
                pdf.new_page()
            pdf.save(pdf_path)
        return {"engine": "fake"}

    def test_count_preview_and_1_1_share_one_settled_render(self):
        with patch.object(pipeline.cache, "_typeset_html", side_effect=self.fake_typeset), \
                patch.object(pipeline.cache, "render_raw", side_effect=self.fake_render):
            pages, how = pipeline.count_logical_pages(self.job, self.md, cache_dir=self.cache)
            self.assertEqual((pages, how), (3, "gezaehlt"))
            self.assertEqual(len(self.renders), 1)
            pages2, how2 = pipeline.count_logical_pages(self.job, self.md, cache_dir=self.cache)
            self.assertEqual((pages2, how2), (3, "cache"))
            preview = pipeline.render_first_page(self.job, self.md, cache_dir=self.cache, pages=1)
            self.assertEqual(len(self.renders), 1, "preview derives from the settled render")
            self.assertNotEqual(preview.name, "count_3.pdf")
            with fitz.open(preview) as pdf:
                self.assertEqual(pdf.page_count, 1)
            sheet = pipeline.render_first_sheet(self.job, self.md, cache_dir=self.cache)
            self.assertTrue(sheet.is_file())

    def test_document_css_and_dimension_changes_invalidate_settled_render(self):
        with patch.object(pipeline.cache, "_typeset_html", side_effect=self.fake_typeset), \
                patch.object(pipeline.cache, "render_raw", side_effect=self.fake_render):
            pipeline.count_logical_pages(self.job, self.md, cache_dir=self.cache)
            self.assertEqual(len(self.renders), 1)
            self.job.content.columns = 2
            _pages, how = pipeline.count_logical_pages(self.job, self.md, cache_dir=self.cache)
            self.assertEqual(how, "gezaehlt")
            self.assertEqual(len(self.renders), 2)
            self.job.css.variables = {"--mdp-body-size": "9pt"}
            _pages, how = pipeline.count_logical_pages(self.job, self.md, cache_dir=self.cache)
            self.assertEqual(how, "gezaehlt")
            self.assertEqual(len(self.renders), 3)
            self.job.content.body_font = "Other Font"
            _pages, how = pipeline.count_logical_pages(self.job, self.md, cache_dir=self.cache)
            self.assertEqual(how, "gezaehlt")
            self.assertEqual(len(self.renders), 4)

    def test_register_settled_copies_raw_pdf_for_matching_html(self):
        raw = self.root / "raw.pdf"
        with fitz.open() as pdf:
            pdf.new_page()
            pdf.save(raw)
        style = pipeline.get_style(self.job.effective_style_id())
        target = pipeline.register_settled(self.job, self.md, style,
                                           "<html>same</html>", raw, cache_dir=self.cache)
        self.assertIsNotNone(target)
        self.assertTrue(Path(target).is_file())
        self.assertEqual(Path(target).read_bytes(), raw.read_bytes())


if __name__ == "__main__":
    unittest.main()
