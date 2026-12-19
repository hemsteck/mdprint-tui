"""Local PDF page embeds: selectors, page rendering cache and Markdown expansion."""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint import cssbuild, dialects, geometry, mdrender, pdfembed, presets
from mdprint.renderstats import RenderStats
from mdprint.spec import Job
from mdprint.styles import get_style


def make_pdf(path: Path, pages: int = 3) -> Path:
    document = fitz.open()
    for number in range(1, pages + 1):
        page = document.new_page(width=300, height=420)
        page.insert_text((40, 60), f"Page {number}", fontsize=22)
        if number == 2:
            page.set_rotation(90)
    document.save(path)
    document.close()
    return path


class PDFEmbedTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="mdp-pdfembed-"))
        self.addCleanup(lambda: shutil.rmtree(self.folder, ignore_errors=True))
        self.pdf = make_pdf(self.folder / "report.pdf")

    def test_page_selector_supports_single_ranges_and_lists(self):
        pages, warnings = pdfembed.parse_page_spec("2-3,1", 3)
        self.assertEqual(pages, [2, 3, 1])
        self.assertEqual(warnings, [])
        pages, warnings = pdfembed.parse_page_spec("2-9", 3)
        self.assertEqual(pages, [2, 3])
        self.assertTrue(any("out of range" in item for item in warnings))
        pages, warnings = pdfembed.parse_page_spec("7", 3)
        self.assertEqual(pages, [])
        self.assertTrue(any("out of range" in item for item in warnings))
        pages, warnings = pdfembed.parse_page_spec("", 3)
        self.assertEqual(pages, [1])
        self.assertEqual(warnings, [])

    def test_render_pages_writes_cached_pngs(self):
        cache = self.folder / "cache"
        rendered, warnings = pdfembed.render_pages(self.pdf, "1,3", dpi=96, cache_folder=cache)
        self.assertEqual([number for number, _path in rendered], [1, 3])
        self.assertEqual(warnings, [])
        self.assertTrue(all(path.is_file() and path.suffix == ".png" for _n, path in rendered))
        mtime = rendered[0][1].stat().st_mtime_ns
        again, _warnings = pdfembed.render_pages(self.pdf, "1,3", dpi=96, cache_folder=cache)
        self.assertEqual(rendered, again)
        self.assertEqual(rendered[0][1].stat().st_mtime_ns, mtime)

    def test_expand_standard_markdown_pdf_embeds(self):
        text = ("Intro\n\n![Annual report](report.pdf#page=2-3)\n\n"
                "![Missing](nowhere.pdf#page=2)\n\n![Bad page](report.pdf#page=99)\n")
        stats = RenderStats()
        expanded = pdfembed.expand_pdf_embeds(text, self.folder, stats, dpi=96,
                                              cache_folder=self.folder / "cache")
        self.assertIn("Annual report — page 2", expanded)
        self.assertIn("Annual report — page 3", expanded)
        self.assertEqual(expanded.count("file:///"), 2)
        self.assertIn("PDF embed missing: Missing", expanded)
        self.assertIn("PDF embed unavailable: Bad page", expanded)
        self.assertEqual(stats.pdf_embeds, 2)
        self.assertTrue(any("nowhere.pdf" in warning for warning in stats.embed_warnings))
        self.assertTrue(any("out of range" in warning for warning in stats.embed_warnings))

    def test_obsidian_pdf_embed_resolves_to_selected_page_figure(self):
        source = self.folder / "doc.md"
        source.write_text("# Report\n\n![[report.pdf#page=2|Annual report]]\n", encoding="utf-8")
        stats = RenderStats()
        resolved = dialects.resolve_embeds(source.read_text(encoding="utf-8"), base=self.folder,
                                           vault=None, stats=stats)
        self.assertIn("![Annual report](", resolved)
        self.assertIn("report.pdf#page=2", resolved)
        job = presets.default_job()
        job.inputs = [str(source)]
        job.content.markdown_flavor = "obsidian"
        job.content.markdown_embeds = True
        job.content.pdf_embed_dpi = 72
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        markup, _body, stats = mdrender.build_html(
            source.read_text(encoding="utf-8"), geom, style, job, 10.0, mdrender.RenderStats())
        self.assertIn("Annual report", markup)
        self.assertIn("file:///", markup)
        self.assertNotIn(".pdf", markup.split("<img", 1)[1].split(">", 1)[0])
        self.assertGreaterEqual(stats["pdf_embeds"], 1)

    def test_field_controls_embed_dpi(self):
        from mdprint import fields

        job = Job()
        self.assertEqual(fields.get_value(job, "content.pdf_embed_dpi"), 144)
        fields.set_value(job, "content.pdf_embed_dpi", 200)
        self.assertEqual(job.content.pdf_embed_dpi, 200)


if __name__ == "__main__":
    unittest.main()
