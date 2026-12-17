"""Regression checks against the produced PDF's real coordinates and text."""
import re
import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint import pipeline, presets
from mdprint.dense_content import Settings
from mdprint.geometry import resolve
from mdprint.styles import get_style

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "dense-print-sample.md"


class DensePdfTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.job = presets.default_job()
        self.job.renderer = "dense"
        self.job.content.columns = 4
        self.job.output_dir = str(self.root / "output")
        self.style = get_style(self.job.effective_style_id())
        self.settings = Settings.from_job(self.job, resolve(self.job, self.style))

    def test_partial_spans_share_the_page_and_repeat_table_headers(self):
        result = pipeline.build_file(self.job, SAMPLE, style=self.style)
        self.assertEqual(result.engine, "mdprint Dense")
        self.assertEqual(result.stats["table_spans"], [1, 2, 3, 3])
        with fitz.open(result.print_pdf) as pdf:
            self.assertEqual(len(pdf), 2)
            page = pdf[0]
            shading = sorted((drawing["rect"] for drawing in page.get_drawings()
                              if drawing["fill"] and drawing["fill"][0] > 0.8),
                             key=lambda rect: rect.y0)
            self.assertEqual(len(shading), 4)
            for box, span in zip(shading, [1, 2, 3, 3]):
                self.assertAlmostEqual(box.width, self.settings.column_width * span
                                       + self.settings.gap * (span - 1), places=2)
            for box in shading[1:3]:
                side_text = [word for word in page.get_text("words")
                             if word[0] > box.x1 and box.y1 > word[1] >= box.y0]
                self.assertTrue(side_text, "The neighboring column should remain usable.")
            heading = page.search_for("From draft to press")[0]
            self.assertLess(heading.y1, shading[2].y0)
            self.assertLess(shading[2].y0 - heading.y1, 10)
            for page in pdf:
                self.assertEqual(len(page.search_for("Width in millimeters")), 1)
            text = "\n".join(page.get_text() for page in pdf)
            self.assertEqual([int(value) for value in re.findall(r"(?m)^(\d+) mm$", text)],
                             list(range(5, 151, 2)))

    def test_links_images_and_long_tokens_stay_in_their_column(self):
        source = self.root / "links.md"
        source.write_text("# Destination\n\n"
                          "[Jump](#destination) and [Site](https://example.org/)\n\n"
                          + "W" * 140 + "\n\n"
                          "![Sample](sample%20image.png)\n\n"
                          "```text\n"
                          + "  " + "x" * 110 + "\n```\n", encoding="utf-8")
        with fitz.open() as image:
            page = image.new_page(width=20, height=20)
            page.draw_rect(page.rect, fill=(0, 0, 1))
            page.get_pixmap().save(self.root / "sample image.png")
        result = pipeline.build_file(self.job, source, style=self.style)
        with fitz.open(result.print_pdf) as pdf:
            page = pdf[0]
            links = page.get_links()
            self.assertTrue(any(link.get("uri") == "https://example.org/" for link in links))
            self.assertTrue(any(link["kind"] == fitz.LINK_GOTO for link in links))
            self.assertTrue(page.get_images())
            words = [word for word in page.get_text("words") if set(word[4]) in ({"W"}, {"x"})]
            self.assertEqual(sum(word[4].count("W") for word in words), 140)
            self.assertEqual(sum(word[4].count("x") for word in words), 110)
            for word in words:
                self.assertLessEqual(word[2], self.settings.margins[3] + self.settings.column_width)

    def test_prose_balances_above_a_wide_table_without_reordering(self):
        source = self.root / "balanced.md"
        paragraphs = "\n\n".join(f"Observation {number} records the field values checked before the review."
                                   for number in range(1, 7))
        source.write_text(
            "# Review\n\n" + paragraphs + "\n\n## Measurements\n\n"
            "| Measurement identifier | Long description of expected observations |\n"
            "| --- | --- |\n| Last value | Check the measured reading with the rest of the figures |\n\n"
            "Continue with the review notes.\n",
            encoding="utf-8",
        )
        result = pipeline.build_file(self.job, source, style=self.style)
        self.assertEqual(result.stats["table_spans"], [2])
        with fitz.open(result.print_pdf) as pdf:
            page = pdf[0]
            hits = [page.search_for(f"Observation {number}")[0] for number in range(1, 7)]
            self.assertGreater(hits[-1].x0 - hits[0].x0, self.settings.column_width)
            self.assertLess(abs(hits[0].y0 - hits[3].y0), 28)
            heading = page.search_for("Measurements")[0]
            data = page.search_for("Last value")[0]
            self.assertGreater(heading.y0, max(hit.y0 for hit in hits))
            self.assertGreater(data.y0, heading.y0)
            body = page.get_text()
            self.assertEqual(re.findall(r"Observation (\d)", body), list("123456"))
            self.assertGreater(page.search_for("Continue with the review")[0].x0, data.x1)
        self.job.content.wide_table_flow = "prose-below"
        result = pipeline.build_file(self.job, source, style=self.style)
        with fitz.open(result.print_pdf) as pdf:
            page = pdf[0]
            self.assertGreater(page.search_for("Continue with the review")[0].y0,
                               page.search_for("Last value")[0].y1)
