"""Combining several Markdown files into one document."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint import geometry, mdrender, pipeline, presets, render
from mdprint.styles import get_style

FIXTURES = Path(__file__).resolve().parent / "fixtures"
STYLE = get_style(None)


def have_renderer() -> bool:
    return render.find_browser() is not None


FILE_ONE = """---
title: Gesamtwerk
author: mdprint
---

# Erstes Kapitel

Text des ersten Teils.
"""

FILE_TWO = """---
title: Eigener Titel der zweiten Datei
author: Niemand
---

# Zweites Kapitel

Text des zweiten Teils mit einer Fussnote[^x].

[^x]: Eine Anmerkung im zweiten Teil.
"""


class MergeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.one = self.dir / "teil1.md"
        self.two = self.dir / "teil2.md"
        self.one.write_text(FILE_ONE, encoding="utf-8")
        self.two.write_text(FILE_TWO, encoding="utf-8")
        self.job = presets.default_job()
        self.job.inputs = [str(self.one), str(self.two)]

    def tearDown(self):
        self._tmp.cleanup()

    def test_files_are_merged_in_order_with_page_breaks(self):
        merged = pipeline.merged_markdown(self.job, self.dir / "gesamt.md")
        text = merged.read_text(encoding="utf-8")
        self.assertLess(text.index("Erstes Kapitel"), text.index("Zweites Kapitel"))
        self.assertEqual(text.count("```pagebreak"), 1, "one fence between two files")
        self.assertIn("title: Gesamtwerk", text, "the first file keeps its front matter")
        self.assertNotIn("Eigener Titel", text, "later front matter is dropped")
        self.assertIn("[^x]: Eine Anmerkung", text, "content of later files stays")
        # the sources themselves are never touched
        self.assertEqual(self.one.read_text(encoding="utf-8"), FILE_ONE)
        self.assertEqual(self.two.read_text(encoding="utf-8"), FILE_TWO)

    def test_combined_base_names_the_output_after_the_first_file(self):
        job = presets.default_job()
        base = pipeline.combined_base(job, "bericht.md", STYLE)
        self.assertEqual(base, f"bericht_gesamt_pages_{STYLE.id}")
        job.name_suffix = "probe"
        self.assertEqual(pipeline.combined_base(job, "bericht.md", STYLE),
                         f"bericht_probe_gesamt_pages_{STYLE.id}")

    def test_pagebreak_fence_is_not_a_code_block(self):
        job = presets.default_job()
        geom = geometry.resolve(job, STYLE)
        markup, _body, stats = mdrender.build_html(
            "Vorher\n\n```pagebreak\n```\n\nNachher\n", geom, STYLE, job, 4.0)
        self.assertIn('<div class="mdp-break"></div>', markup)
        self.assertEqual(stats["code_blocks"], 0, "the break fence is not counted")
        self.assertIn("Nachher", markup)

    def test_option_table_and_presets_carry_the_switch(self):
        from mdprint.tui import fields as F
        field = F.FIELDS_BY_KEY["combine"]
        self.assertEqual(field.kind, "bool")
        self.assertEqual(field.tab, "Output")
        blob = presets.as_blob(presets.default_job())
        self.assertIn("combine", blob, "presets must remember how inputs are built")
        job = presets.get_preset("a4-1seite")
        self.assertFalse(job.combine)


@unittest.skipUnless(have_renderer(), "no Chromium/Edge for PDF rendering")
class CombinedBuildTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.one = self.dir / "teil1.md"
        self.two = self.dir / "teil2.md"
        self.one.write_text(FILE_ONE, encoding="utf-8")
        self.two.write_text(FILE_TWO, encoding="utf-8")
        self.job = presets.default_job()
        self.job.inputs = [str(self.one), str(self.two)]
        self.job.css.style_dir = str(FIXTURES / "styles")
        self.job.css.style_id = "t-plain"
        self.job.content.columns = 1
        self.job.output_dir = str(self.dir)

    def tearDown(self):
        self._tmp.cleanup()

    def test_combine_builds_one_pdf_with_a_page_per_file(self):
        self.job.combine = True
        results = pipeline.build_job(self.job)
        self.assertEqual(len(results), 1, "combined inputs produce ONE document")
        result = results[0]
        self.assertIn("_gesamt_", Path(result.print_pdf).name)
        doc = fitz.open(result.print_pdf)
        try:
            self.assertEqual(doc.page_count, 2, "each file starts a fresh page")
            self.assertIn("Zweites Kapitel", doc[1].get_text())
            self.assertNotIn("Zweites Kapitel", doc[0].get_text())
            self.assertEqual(doc.get_toc(),
                             [[1, "Erstes Kapitel", 1], [1, "Zweites Kapitel", 2]])
            self.assertEqual(doc.metadata["title"], "Gesamtwerk")
            self.assertEqual(doc.metadata["author"], "mdprint")
            self.assertNotIn("Eigener Titel", doc[1].get_text(),
                             "no second title block in the middle of the document")
            self.assertIn("Eine Anmerkung im zweiten Teil.", doc[1].get_text(),
                          "footnotes of later files still work")
        finally:
            doc.close()

    def test_without_combine_every_file_gets_its_own_pdf(self):
        results = pipeline.build_job(self.job)
        self.assertEqual(len(results), 2)
        for result in results:
            self.assertNotIn("gesamt", Path(result.print_pdf).name)

    def test_combine_with_one_input_is_a_plain_build(self):
        self.job.combine = True
        self.job.inputs = [str(self.one)]
        results = pipeline.build_job(self.job)
        self.assertEqual(len(results), 1)
        self.assertNotIn("gesamt", Path(results[0].print_pdf).name)


@unittest.skipUnless(have_renderer(), "no Chromium/Edge for PDF rendering")
class CombinedCliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.one = self.dir / "a.md"
        self.two = self.dir / "b.md"
        self.one.write_text("# Alpha\n\nErster Teil.\n", encoding="utf-8")
        self.two.write_text("# Beta\n\nZweiter Teil.\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def run_cli(self, *argv) -> int:
        import contextlib
        import io

        from mdprint import cli
        with contextlib.redirect_stdout(io.StringIO()):
            return cli.main(list(argv))

    def test_cli_combine_makes_one_pdf_and_check_covers_it(self):
        out = self.dir / "cli"
        code = self.run_cli("build", str(self.one), str(self.two), "--combine",
                            "--style", "t-plain", "--style-dir", str(FIXTURES / "styles"),
                            "--paper", "A4", "--mode", "pages", "--columns", "1",
                            "--out", str(out), "--quiet")
        self.assertEqual(code, 0)
        pdfs = list(out.glob("*.pdf"))
        self.assertEqual(len(pdfs), 1)
        self.assertIn("gesamt", pdfs[0].name)
        # one control sheet for the merged document, not one per file
        code = self.run_cli("check", str(self.one), str(self.two), "--combine",
                            "--style", "t-plain", "--style-dir", str(FIXTURES / "styles"),
                            "--paper", "A4", "--mode", "pages", "--columns", "1",
                            "--out", str(self.dir / "check"), "--quiet")
        self.assertEqual(code, 0)
        reports = list((self.dir / "check").glob("*_Kontrolle.txt"))
        self.assertEqual(len(reports), 1, "the merged document is checked as a whole")
        self.assertIn("PASS", reports[0].read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
