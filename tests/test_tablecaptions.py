"""Continuation captions for split tables: HTML extraction and PDF stamping."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint import fields, geometry, mdrender, presets, tablecaptions
from mdprint.spec import Job
from mdprint.styles import get_style

HEADER_TABLE = """
<table class="mdp-table-wide"><caption class="mdp-table-caption">
<span class="mdp-caption-number">Table 1.</span> Bench values</caption>
<thead><tr><th>id</th><th>reading</th><th>unit</th></tr></thead>
<tbody><tr><td>a</td><td>12.4</td><td>bar</td></tr></tbody></table>
"""

MULTI_HEADER = """
<table><caption class="mdp-table-caption">Quarterly metrics</caption>
<thead><tr><th>Group A</th><th>Group B</th></tr>
<tr><th>id</th><th>unit</th></tr></thead>
<tbody><tr><td>1</td><td>kg</td></tr></tbody></table>
<table><thead><tr><th>no caption</th></tr></thead></table>
"""


def _page_with_rows(page, caption, rows, *, ys=(40, 70)):
    if caption:
        page.insert_text((40, 30), caption, fontsize=9)
    for row_y, cells in zip(ys, rows):
        for x, text in zip((40, 110, 190, 280), cells):
            page.insert_text((x, row_y), text, fontsize=9)


class TableCaptionHtmlTest(unittest.TestCase):
    def test_extracts_caption_and_header_cells_and_skips_uncaptioned_tables(self):
        infos = tablecaptions.tables_from_html(HEADER_TABLE)
        self.assertEqual(len(infos), 1)
        self.assertIn("Table 1.", infos[0].caption)
        self.assertEqual(infos[0].header_cells, ("id", "reading", "unit"))
        self.assertEqual(infos[0].header_tokens, ("id", "reading", "unit"))
        multi = tablecaptions.tables_from_html(MULTI_HEADER)
        self.assertEqual(len(multi), 1)
        self.assertEqual(multi[0].caption, "Quarterly metrics")
        self.assertEqual(multi[0].header_cells, ("Group A", "Group B", "id", "unit"))

    def test_captioned_markdown_fixture_renders_extractable_table_info(self):
        root = Path(__file__).resolve().parents[1]
        source = root / "tests" / "fixtures" / "split_table_captioned.md"
        job = presets.default_job()
        job.inputs = [str(source)]
        job.content.caption_numbers = "document"
        style = get_style(job.effective_style_id())
        geom = geometry.resolve(job, style)
        markup, _body, _stats = mdrender.build_html(
            source.read_text(encoding="utf-8"), geom, style, job, 10.0,
            mdrender.RenderStats())
        infos = tablecaptions.tables_from_html(markup)
        self.assertEqual(len(infos), 1)
        self.assertIn("Table 1.", infos[0].caption)
        self.assertIn("Calibration readings", infos[0].caption)
        self.assertEqual(infos[0].header_cells, ("id", "reading", "unit", "note"))

    def test_setting_exists_in_tables_section_and_defaults_off(self):
        job = Job()
        self.assertFalse(job.content.table_continuation_caption)
        fields.set_value(job, "content.table_continuation_caption", True)
        self.assertTrue(job.content.table_continuation_caption)
        self.assertEqual(fields.FIELDS_BY_KEY["content.table_continuation_caption"].label,
                         "Continuation captions")


class TableCaptionStampTest(unittest.TestCase):
    def test_stamps_caption_on_continuation_pages_only(self):
        infos = tablecaptions.tables_from_html(HEADER_TABLE)
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.pdf"
            out = Path(tmp) / "out.pdf"
            with fitz.open() as doc:
                page1 = doc.new_page()
                _page_with_rows(page1, "Table 1. Bench values",
                                [("id", "reading", "unit"), ("a", "12.4", "bar")])
                page2 = doc.new_page()
                _page_with_rows(page2, None,
                                [("id", "reading", "unit"), ("b", "8.1", "bar")],
                                ys=(40, 70))
                doc.save(src)
            count = tablecaptions.stamp_table_continuations(src, out, infos)
            self.assertEqual(count, 1)
            with fitz.open(out) as result:
                first = result[0].get_text()
                second = result[1].get_text()
            self.assertNotIn("(continued)", first)
            self.assertIn("Table 1. Bench values (continued)", second)

    def test_multi_header_table_stamps_one_row_continuation(self):
        infos = tablecaptions.tables_from_html(MULTI_HEADER)
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "multi.pdf"
            out = Path(tmp) / "multi-out.pdf"
            with fitz.open() as doc:
                page1 = doc.new_page()
                _page_with_rows(page1, "Quarterly metrics",
                                [("Group A", "Group B"), ("id", "unit")],
                                ys=(50, 70))
                page3 = doc.new_page()
                _page_with_rows(page3, None, [("Group A", "Group B"), ("id", "unit")],
                                ys=(40, 60))
                # a single body row on the continuation page
                page3.insert_text((40, 82), "7        kg", fontsize=9)
                doc.save(src)
            count = tablecaptions.stamp_table_continuations(src, out, infos)
            self.assertEqual(count, 1)
            with fitz.open(out) as result:
                self.assertIn("Quarterly metrics (continued)", result[1].get_text())
                self.assertNotIn("(continued)", result[0].get_text())

    def test_uncaptioned_table_header_is_not_stamped(self):
        infos = tablecaptions.tables_from_html(MULTI_HEADER)
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "none.pdf"
            with fitz.open() as doc:
                _page_with_rows(doc.new_page(), "No caption", [("x", "y")])
                _page_with_rows(doc.new_page(), None, [("x", "y")])
                doc.save(src)
            self.assertEqual(tablecaptions.stamp_table_continuations(src, src, infos), 0)


if __name__ == "__main__":
    unittest.main()
