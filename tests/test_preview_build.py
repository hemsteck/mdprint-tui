"""Full print-sheet preview: all inputs combined, cached by content + settings."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pymupdf as fitz

from mdprint import pipeline, presets, preview_build
from mdprint.styles import get_style


def _pdf(path: Path, pages: int = 2, text: str = "page") -> Path:
    doc = fitz.open()
    for n in range(pages):
        pg = doc.new_page(width=595.28, height=841.89)
        pg.insert_text((60, 90), f"{text} {n + 1}")
    doc.save(str(path))
    doc.close()
    return path


class FullPreviewTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mdp-prev-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, True))
        self.a = self.tmp / "a.md"
        self.b = self.tmp / "b.md"
        self.a.write_text("# A\n\nfirst input\n", encoding="utf-8")
        self.b.write_text("# B\n\nsecond input\n", encoding="utf-8")
        self.job = presets.default_job()
        self.job.inputs = [str(self.a), str(self.b)]
        self.style = get_style(None)

    def _run(self, job):
        seen = {}

        def fake_build(preview_job, md, **kwargs):
            seen["job"] = preview_job
            seen["md"] = Path(md)
            seen["kwargs"] = kwargs
            outdir = Path(kwargs["outdir"])
            print_pdf = _pdf(outdir / "printpreview.pdf", 2, "sheet")
            reader = _pdf(outdir / "printpreview_Leseseiten.pdf", 2, "logical")
            return pipeline.BuildResult(
                source=str(self.a), mode="pages", style="st", style_name="S",
                print_pdf=str(print_pdf), reader_pdf=str(reader),
                logical_pages=2, sheets=2)

        def fake_merge(job, path):
            path.write_text(self.a.read_text(encoding="utf-8") + "\n\n"
                            + self.b.read_text(encoding="utf-8"), encoding="utf-8")
            return path

        with mock.patch.object(pipeline, "build_file", fake_build), \
                mock.patch.object(preview_build.merge, "merged_markdown", fake_merge):
            info = preview_build.render_full_preview(
                job, style=self.style, cache_dir=self.tmp / "cache")
        return info, seen

    def test_it_combines_every_input_even_when_combine_is_off(self):
        self.assertFalse(self.job.combine)
        info, seen = self._run(self.job)
        self.assertTrue(seen["job"].combine, "the preview always shows the publication")
        self.assertEqual(seen["job"].inputs, [str(self.a), str(self.b)])
        merged = seen["md"].read_text(encoding="utf-8")
        self.assertIn("first input", merged)
        self.assertIn("second input", merged)
        self.assertEqual(info.logical_pages, 2)
        self.assertEqual(info.sheets, 2)
        self.assertFalse(info.cached)

    def test_the_second_call_is_served_from_cache(self):
        info, seen = self._run(self.job)
        with mock.patch.object(pipeline, "build_file",
                               side_effect=AssertionError("no rebuild on a cache hit")):
            again = preview_build.render_full_preview(
                self.job, style=self.style, cache_dir=self.tmp / "cache")
        self.assertTrue(again.cached)
        self.assertEqual(again.print_pdf, info.print_pdf)
        self.assertEqual(again.logical_pages, 2)
        self.assertEqual(again.sheets, 2, "counts come from the sidecar, not a guess")

    def test_a_changed_setting_or_input_misses_the_cache(self):
        self._run(self.job)
        self.job.content.body_size_pt = 9.5
        info, seen = self._run(self.job)
        self.assertFalse(info.cached, "a setting change must produce a fresh preview")
        self.job.content.body_size_pt = 7.5
        self.a.write_text("# A\n\nchanged text\n", encoding="utf-8")
        info, _ = self._run(self.job)
        self.assertFalse(info.cached, "an input edit must produce a fresh preview")

    def test_pages_mode_uses_the_print_pdf_as_the_reader(self):
        def fake_build(preview_job, md, **kwargs):
            outdir = Path(kwargs["outdir"])
            print_pdf = _pdf(outdir / "printpreview.pdf", 3, "logical")
            return pipeline.BuildResult(
                source=str(self.a), mode="pages", style="st", style_name="S",
                print_pdf=str(print_pdf), reader_pdf="",
                logical_pages=3, sheets=3)

        with mock.patch.object(pipeline, "build_file", fake_build), \
                mock.patch.object(preview_build.merge, "merged_markdown",
                                  lambda job, path: path):
            info = preview_build.render_full_preview(
                self.job, style=self.style, cache_dir=self.tmp / "cache")
        self.assertEqual(info.reader_pdf, info.print_pdf)

    def test_old_preview_folders_are_pruned(self):
        cache = self.tmp / "cache"
        for n in range(6):
            self.job.content.body_size_pt = 7.5 + n * 0.1
            self._run(self.job)
        dirs = [p for p in (cache / "full_preview").iterdir() if p.is_dir()]
        self.assertLessEqual(len(dirs), 3, "only the current preview and two spares stay")

    def test_first_pages_pdf_cuts_a_cached_first_page(self):
        info, _ = self._run(self.job)
        first = preview_build.first_pages_pdf(info.reader_pdf, 1)
        self.assertIsNotNone(first)
        doc = fitz.open(str(first))
        try:
            self.assertEqual(doc.page_count, 1)
            self.assertIn("logical 1", doc[0].get_text())
        finally:
            doc.close()

    def test_no_inputs_is_a_clear_error(self):
        self.job.inputs = []
        with self.assertRaises(ValueError):
            preview_build.render_full_preview(
                self.job, style=self.style, cache_dir=self.tmp / "cache")


if __name__ == "__main__":
    unittest.main()
