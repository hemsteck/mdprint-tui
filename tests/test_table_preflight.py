import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint.source_map import TABLE_SOURCE_PREFIX, TableCell, TableHit
from mdprint.table_preflight import inspect_tables


class TablePreflightTest(unittest.TestCase):
    def test_localizes_absent_rows_and_cell_text_without_guessing_a_page(self):
        prefix = TABLE_SOURCE_PREFIX

        def marked(key, text):
            return f'<td><a href="{prefix}{key}"></a>{text}</td>'

        markup = (
            f"<table><thead><tr>{marked(1, 'Heading')}</tr></thead><tbody>"
            f"<tr>{marked(2, 'Only part')}</tr><tr>{marked(3, 'Entirely missing')}</tr>"
            f"<tr>{marked(4, 'OK')}{marked(5, 'Missing cell')}</tr>"
            f"<tr>{marked(6, 'XYZ')}</tr><tr>{marked(7, 'First middle end')}</tr></tbody></table>"
        )
        cells = tuple(TableCell("chapter.md", line, column)
                      for line, column in [(1, 1), (2, 1), (3, 1), (4, 1), (4, 2), (5, 1), (6, 1)])
        hits = tuple(TableHit(page, box, cells[key - 1], key) for key, page, box in [
            (1, 1, (10, 10, 75, 35)),
            (1, 2, (10, 10, 75, 35)),
            (2, 1, (10, 40, 75, 60)),
            (4, 2, (10, 40, 75, 60)),
            (6, 2, (165, 70, 200, 95)),
            (7, 1, (10, 95, 75, 120)),
            (7, 2, (10, 95, 75, 120)),
        ])
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "proof.pdf"
            with fitz.open() as pdf:
                page = pdf.new_page(width=200, height=120)
                page.insert_text((14, 25), "Heading")
                page.insert_text((14, 55), "Only")
                page.insert_text((14, 110), "First")
                page = pdf.new_page(width=200, height=120)
                page.insert_text((14, 25), "Heading")
                page.insert_text((14, 55), "OK")
                page.insert_text((184, 90), "XYZ")
                page.insert_text((14, 110), "end")
                pdf.save(path)
            findings = inspect_tables(markup, path, prefix, cells, hits, cover=True)
        self.assertEqual([(issue.cell.line, issue.cell.column, issue.page, issue.reason) for issue in findings], [
            (2, 1, 1, "text-unverified"),
            (3, 1, None, "row-unlocated"),
            (4, 2, None, "cell-unlocated"),
            (5, 1, 2, "outside-page"),
            (6, 1, None, "text-unverified"),
        ])
