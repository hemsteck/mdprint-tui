"""Combining several Markdown files into one document."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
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


def folders_parent(path: Path) -> Path:
    return path.parent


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
    def test_bounded_draft_refills_body_after_a_later_chapters_front_matter(self):
        from mdprint.merge import merge_sources

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            one, two, three = (root / f"{number}.md" for number in range(3))
            one.write_text("# First\n", encoding="utf-8")
            two.write_text("---\ntitle: Internal\n---\n\n" + "Second chapter body.\n" * 100, encoding="utf-8")
            three.write_text("# Third\n", encoding="utf-8")
            draft = merge_sources([one, two, three], limit=120)
        self.assertIn("Second chapter body.", draft)
        self.assertNotIn("Internal", draft)
        self.assertNotIn("# Third", draft)
        self.assertLess(len(draft), 130)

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

    def test_files_are_merged_without_page_break_when_toggled(self):
        job = presets.default_job()
        job.inputs = [str(self.one), str(self.two)]
        job.combine_page_break = False
        merged = pipeline.merged_markdown(job, self.dir / "gesek.md")
        text = merged.read_text(encoding="utf-8")
        self.assertNotIn("```pagebreak", text,
                         "no pagebreak fence when combine_page_break is off")
        merged = pipeline.merged_markdown(self.job, self.dir / "gesmd.md")
        self.assertIn("```pagebreak", merged.read_text(encoding="utf-8"))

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
        from mdprint import fields as F
        field = F.FIELDS_BY_KEY["combine"]
        self.assertEqual(field.kind, "bool")
        self.assertEqual(field.tab, "Output")
        for group in ("output", "format"):
            self.assertNotIn("combine", presets.as_blob(presets.default_job(), group))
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

    def test_combined_outputs_survive_without_out(self):
        """R1: no --out means the first input's folder — never the deleted merge scratch."""
        sub_a = self.dir / "kap one"
        sub_b = self.dir / "kap two"
        sub_a.mkdir()
        sub_b.mkdir()
        one = sub_a / "alpha.md"
        two = sub_b / "beta.md"
        one.write_text("# Alpha\n\nWords of alpha.\n", encoding="utf-8")
        two.write_text("# Beta\n\nWords of beta.\n", encoding="utf-8")
        job = presets.default_job()
        job.inputs = [str(one), str(two)]
        job.combine = True
        job.sheet.paper = "A4"
        job.mode = "pages"
        job.content.columns = 1
        job.css.style_dir = str(FIXTURES / "styles")
        job.css.style_id = "t-plain"
        results = pipeline.build_job(job)
        self.assertEqual(len(results), 1)
        result = results[0]
        for label, path in (("print_pdf", result.print_pdf), ("job", result.job_path),
                            ("css", result.css_path)):
            self.assertTrue(path and Path(path).is_file(),
                            f"{label} vanished after build: {path}")
            self.assertNotIn("mdprint_merge_", str(path))
        self.assertEqual(Path(result.print_pdf).parent, one.parent)
        self.assertEqual(result.source, str(one), "provenance is the first chapter")
        self.assertEqual(result.sources, [str(one), str(two)])
        saved = json.loads(Path(result.job_path).read_text(encoding="utf-8"))
        self.assertEqual(saved["inputs"], [str(one), str(two)],
                         "the saved job remembers the chapters, not gesamt.md")

    def test_chapter_local_images_keep_identity(self):
        """R2: each chapter's relative images resolve against that chapter's own folder."""

        def png(path, w, h, rgb):
            pix = fitz.Pixmap(fitz.csRGB, w, h, bytes(rgb) * (w * h), False)
            pix.save(str(path))
            pix = None

        sub_a = self.dir / "kap eins"
        sub_b = self.dir / "kap zwei"
        sub_a.mkdir()
        sub_b.mkdir()
        red = sub_a / "pic.png"
        blue = sub_b / "pic.png"
        png(red, 100, 100, (255, 0, 0))
        png(blue, 60, 40, (0, 0, 255))

        one = sub_a / "a.md"
        two = sub_b / "b.md"
        one.write_text("# Alpha\n\n![red](pic.png)\n\nSecond.\n", encoding="utf-8")
        two.write_text("---\ntitle: ignored\n---\n\n# Beta\n\n![blue][logo]\n\n"
                       "[logo]: pic.png\n", encoding="utf-8")
        job = presets.default_job()
        job.inputs = [str(one), str(two)]
        job.combine = True
        job.sheet.paper = "A4"
        job.mode = "pages"
        job.content.columns = 1
        job.css.style_dir = str(FIXTURES / "styles")
        job.css.style_id = "t-plain"
        result = pipeline.build_job(job)[0]

        def means(doc, page):
            found = []
            for info in page.get_images(full=True):
                pix = fitz.Pixmap(doc, info[0])
                samples = pix.samples
                step = pix.n
                count = pix.width * pix.height
                found.append((pix.width, pix.height,
                              tuple(round(sum(samples[i::step][:count]) / count)
                                    for i in range(3)) if pix.n >= 3 else ()))
            return found

        doc = fitz.open(result.print_pdf)
        try:
            page_one = means(doc, doc[0])
            page_two = means(doc, doc[1])
        finally:
            doc.close()
        # page 1 carries the 100x100 red picture, page 2 the 60x40 blue one
        self.assertIn(100, [w for w, _h, _c in page_one], page_one)
        self.assertIn((60, 40), [(w, h) for w, h, _c in page_two if (w, h) == (60, 40)]
                      or [(w, h) for w, h, _c in page_two], page_two)
        red_mean = [c for w, h, c in page_one if (w, h) == (100, 100)]
        blue_mean = [c for w, h, c in page_two if (w, h) == (60, 40)]
        self.assertTrue(red_mean and blue_mean, (page_one, page_two))
        self.assertGreater(red_mean[0][0], blue_mean[0][0] + 40,
                           f"page 1 should be red, page 2 blue: {red_mean} {blue_mean}")
        self.assertTrue(any(Path(asset).name == "pic.png" and Path(asset).parent in
                            (sub_a.resolve(), sub_b.resolve())
                            for asset in result.assets), result.assets)
        self.assertEqual({Path(a).parent for a in result.assets
                          if Path(a).name == "pic.png"},
                         {sub_a.resolve(), sub_b.resolve()},
                         "both chapters' pic.png files are distinct assets")
        digests = {hashlib.sha256(p.read_bytes()).hexdigest() for p in (red, blue)}
        self.assertEqual(len(digests), 2)

    def test_an_obsidian_image_embed_resolves_in_its_own_chapter(self):
        """A dialect embed in a later chapter must not resolve against chapter 1's folder."""
        sub_a = self.dir / "kap a"
        sub_b = self.dir / "kap b"
        sub_a.mkdir()
        sub_b.mkdir()
        pix = fitz.Pixmap(fitz.csRGB, 80, 60, bytes((0, 200, 0)) * 4800, False)
        pix.save(str(sub_b / "foto.png"))
        one = sub_a / "a.md"
        two = sub_b / "b.md"
        one.write_text("# Alpha\n\nNo picture here.\n", encoding="utf-8")
        two.write_text("# Beta\n\n![[foto.png|grun]]\n\nEnde.\n", encoding="utf-8")
        job = presets.default_job()
        job.inputs = [str(one), str(two)]
        job.combine = True
        job.sheet.paper = "A4"
        job.mode = "pages"
        job.content.columns = 1
        job.css.style_dir = str(FIXTURES / "styles")
        job.css.style_id = "t-plain"
        result = pipeline.build_job(job)[0]
        doc = fitz.open(result.print_pdf)
        try:
            page_two = [(info[2], info[3]) for info in doc[1].get_images(full=True)]
        finally:
            doc.close()
        self.assertIn((80, 60), page_two)
        self.assertTrue(any(Path(a).name == "foto.png" for a in result.assets),
                        result.assets)

    def test_a_missing_chapter_image_names_its_chapter_and_reference(self):
        """R2: a missing local file must name its chapter and the reference, not fail quietly."""
        sub_a = self.dir / "kap eins"
        sub_a.mkdir()
        one = sub_a / "kapitel.md"
        one.write_text("# Alpha\n\n![gone](does-not-exist.png)\n", encoding="utf-8")
        two = self.dir / "b.md"
        two.write_text("# Beta\n\nWords.\n", encoding="utf-8")
        job = presets.default_job()
        job.inputs = [str(one), str(two)]
        job.combine = True
        job.sheet.paper = "A4"
        job.mode = "pages"
        job.content.columns = 1
        job.css.style_dir = str(FIXTURES / "styles")
        job.css.style_id = "t-plain"
        result = pipeline.build_job(job)[0]
        self.assertTrue(any("kapitel.md" in w and "does-not-exist.png" in w
                            for w in result.warnings), result.warnings)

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


    @unittest.skipUnless(have_renderer(), "no Chromium/Edge for rendering")
    def test_cli_combined_build_without_out_leaves_its_pdf_after_exit(self):
        """R1: the deferred cleanup of the merge dir must not take the PDF with it."""
        folder = self.dir / "cli no out"
        (folder / "one").mkdir(parents=True)
        (folder / "two").mkdir(parents=True)
        a = folder / "one" / "a.md"
        b = folder / "two" / "b.md"
        a.write_text("# Alpha\n\nErster Teil.\n", encoding="utf-8")
        b.write_text("# Beta\n\nZweiter Teil.\n", encoding="utf-8")
        project = Path(__file__).resolve().parents[1]
        proc = subprocess.run(
            [sys.executable, "-m", "mdprint", "build", str(a), str(b), "--combine",
             "--style", "t-plain", "--style-dir", str(FIXTURES / "styles"),
             "--paper", "A4", "--mode", "pages", "--columns", "1", "--quiet", "--json"],
            cwd=str(project), capture_output=True, text=True, timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        pdf = Path(payload[0]["print_pdf"])
        self.assertTrue(pdf.is_file(), f"PDF vanished with the process: {pdf}")
        self.assertEqual(pdf.parent, folders_parent(a))
        self.assertTrue(Path(payload[0]["job_path"]).is_file())
        self.assertTrue(Path(payload[0]["sources"][0]) == a)
        self.assertNotIn("mdprint_merge_", proc.stdout)

    @unittest.skipUnless(have_renderer(), "no Chromium/Edge for rendering")
    def test_combined_bundle_rebuilds_away_from_the_originals(self):
        """R2 acceptance: extract the ZIP elsewhere, delete the originals, rebuild both."""
        import zipfile

        source = self.dir / "source"
        sub_a = source / "kap eins"
        sub_b = source / "kap zwei"
        sub_a.mkdir(parents=True)
        sub_b.mkdir(parents=True)

        def png(path, w, h, rgb):
            pix = fitz.Pixmap(fitz.csRGB, w, h, bytes(rgb) * (w * h), False)
            pix.save(str(path))

        png(sub_a / "pic.png", 100, 100, (255, 0, 0))
        png(sub_b / "pic.png", 60, 40, (0, 0, 255))
        one = sub_a / "a.md"
        two = sub_b / "b.md"
        one.write_text("# Alpha\n\n![red](pic.png)\n", encoding="utf-8")
        two.write_text("# Beta\n\n![blue][logo]\n\n[logo]: pic.png\n", encoding="utf-8")

        out = self.dir / "out"
        bundle = self.dir / "bundle.zip"
        code = self.run_cli("build", str(one), str(two), "--combine", "--style", "t-plain",
                            "--style-dir", str(FIXTURES / "styles"), "--paper", "A4",
                            "--mode", "pages", "--columns", "1", "--out", str(out),
                            "--bundle", str(bundle), "--quiet")
        self.assertEqual(code, 0)
        extracted = self.dir / "elsewhere"
        with zipfile.ZipFile(bundle) as zf:
            names = zf.namelist()
            zf.extractall(extracted)
        arcs = [n for n in names if n.lower().endswith(".md")]
        self.assertEqual(len(arcs), 2, names)
        self.assertTrue(any(n.endswith("kap eins/pic.png") for n in names), names)
        self.assertTrue(any(n.endswith("kap zwei/pic.png") for n in names), names)
        readme = (extracted / "README.txt").read_text(encoding="utf-8")
        self.assertIn(arcs[0], readme)
        self.assertIn(arcs[1], readme)
        # originals gone: the rebuild can only work from the extracted bundle
        for path in sorted(source.rglob("*"), reverse=True):
            path.unlink() if path.is_file() else path.rmdir()
        source.rmdir()

        rebuilt = self.dir / "rebuilt"
        code = self.run_cli("build", str(extracted / arcs[0]), str(extracted / arcs[1]),
                            "--job", str(extracted / "job.json"), "--out", str(rebuilt),
                            "--quiet")
        self.assertEqual(code, 0)
        pdfs = [p for p in rebuilt.glob("*.pdf") if "_Leseseiten" not in p.name]
        self.assertEqual(len(pdfs), 1, list(rebuilt.iterdir()))
        doc = fitz.open(pdfs[0])
        try:
            self.assertEqual(doc.page_count, 2)
            self.assertIn("Alpha", doc[0].get_text())
            self.assertIn("Beta", doc[1].get_text())
            page_one = [(info[2], info[3]) for info in doc[0].get_images(full=True)]
            page_two = [(info[2], info[3]) for info in doc[1].get_images(full=True)]
        finally:
            doc.close()
        self.assertIn((100, 100), page_one, page_one)
        self.assertIn((60, 40), page_two, page_two)


if __name__ == "__main__":
    unittest.main()
