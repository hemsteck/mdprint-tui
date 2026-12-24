"""Footnotes and definition lists: parsing, label cleanup, and the rendered PDF."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint import geometry, mdrender, pipeline, presets, render
from mdprint.styles import get_style

FIXTURES = Path(__file__).resolve().parent / "fixtures"
STYLE = get_style(None)

SOURCE = """---
title: Fussnoten-Probe
author: mdprint
---

# Einleitung

Ein Absatz mit einer Anmerkung[^1] und einer zweiten[^lang].

[^1]: Erste Anmerkung, kurz.

[^lang]: Zweite Anmerkung ueber zwei Saetze.

Kohaesion
: Zusammenhalt durch sprachliche Mittel.

## Zweiter Abschnitt

Wiederholung derselben Anmerkung[^1].
"""


def have_renderer() -> bool:
    return render.find_browser() is not None


def build_html(source: str, **content):
    job = presets.default_job()
    for key, value in content.items():
        setattr(job.content, key, value)
    geom = geometry.resolve(job, STYLE)
    return mdrender.build_html(source, geom, STYLE, job, 4.0)


class FootnoteMarkupTest(unittest.TestCase):
    def test_references_and_notes_are_rendered(self):
        markup, _body, stats = build_html(SOURCE)
        self.assertIn('class="footnote-ref"', markup)
        self.assertEqual(markup.count('class="footnote-item"'), 2)
        self.assertIn('<section class="footnotes">', markup)
        self.assertIn('<hr class="footnotes-sep">', markup)
        self.assertEqual(stats["footnotes"], 2)
        self.assertNotIn("[^1]:", markup, "the definition must not stay literal text")

    def test_repeated_reference_shows_the_note_number(self):
        """`[1:1]` is an anchor id, not a label the reader should see."""
        import re
        markup, _body, _stats = build_html(SOURCE)
        self.assertNotIn("[1:1]", markup)
        labels = re.findall(r'class="footnote-ref"><a[^>]*>(\[[^\]]*\])', markup)
        self.assertEqual(labels, ["[1]", "[2]", "[1]"])
        # the distinct anchors are kept, so each reference gets its own back-arrow
        self.assertIn('id="fnref1:1"', markup)
        self.assertEqual(markup.count('class="footnote-backref"'), 3)

    def test_definition_lists(self):
        markup, _body, _stats = build_html(SOURCE)
        self.assertIn("<dl data-mdp-role=\"list\">", markup)
        self.assertIn("<dt>Kohaesion</dt>", markup)
        self.assertIn("<dd>Zusammenhalt durch sprachliche Mittel.</dd>", markup)

    def test_switch_off_keeps_the_source_text(self):
        markup, _body, stats = build_html(SOURCE, footnotes=False)
        self.assertNotIn('class="footnote-ref"', markup)
        self.assertNotIn('class="footnotes"', markup)
        self.assertIn("[^1]", markup)
        self.assertIn("[^lang]:", markup)
        self.assertEqual(stats["footnotes"], 0)

    def test_outline_and_frontmatter_are_exposed(self):
        _markup, _body, stats = build_html(SOURCE)
        self.assertEqual([item[1] for item in stats["outline"]],
                         ["Einleitung", "Zweiter Abschnitt"])
        self.assertEqual([item[0] for item in stats["outline"]], [1, 2])
        self.assertEqual(stats["frontmatter"]["author"], "mdprint")

    def test_option_table_offers_the_switch(self):
        from mdprint import fields as F
        field = F.FIELDS_BY_KEY["content.footnotes"]
        self.assertEqual(field.kind, "bool")
        self.assertEqual(field.tab, "Document")


@unittest.skipUnless(have_renderer(), "no Chromium/Edge for PDF rendering")
class FootnotePdfTest(unittest.TestCase):
    def build(self, tmp: Path, **content) -> Path:
        job = presets.default_job()
        job.css.style_dir = str(FIXTURES / "styles")
        job.css.style_id = "t-plain"
        job.output_dir = str(tmp)
        job.content.columns = 1
        for key, value in content.items():
            setattr(job.content, key, value)
        md = tmp / "probe.md"
        md.write_text(SOURCE, encoding="utf-8")
        result = pipeline.build_file(job, md)
        return Path(result.print_pdf)

    def test_notes_reach_the_pdf_and_the_reference_does_not_stay_literal(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = self.build(Path(tmp))
            doc = fitz.open(pdf)
            try:
                text = doc[0].get_text()
            finally:
                doc.close()
            self.assertIn("Erste Anmerkung, kurz.", text)
            self.assertIn("Zweite Anmerkung ueber zwei Saetze.", text)
            self.assertIn("Zusammenhalt durch sprachliche Mittel.", text)
            self.assertNotIn("[^1]", text, "an unresolved footnote reference is a bug")
            self.assertNotIn("[^lang]", text)

    def test_pdf_metadata_comes_from_the_front_matter(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = self.build(Path(tmp))
            doc = fitz.open(pdf)
            try:
                meta = doc.metadata
                self.assertEqual(meta.get("title"), "Fussnoten-Probe")
                self.assertEqual(meta.get("author"), "mdprint")
                self.assertIn("mdprint", meta.get("producer", ""))
            finally:
                doc.close()

    def test_switched_off_the_reference_stays_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = self.build(Path(tmp), footnotes=False)
            doc = fitz.open(pdf)
            try:
                text = doc[0].get_text()
            finally:
                doc.close()
            self.assertIn("[^1]", text)
            self.assertNotIn("Erste Anmerkung, kurz.\n1.", text)


if __name__ == "__main__":
    unittest.main()
