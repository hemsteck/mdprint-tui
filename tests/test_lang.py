"""Document language: front matter first, then the job field, then English.

The rendered HTML hard-coded ``lang="de"``, so an English document was hyphenated with
German rules.  Chromium honours the document language for hyphenation, so this is a
typesetting behaviour, not a label.
"""
from __future__ import annotations

import unittest

from mdprint import geometry, mdrender, presets
from mdprint.styles import get_style


def _render(source: str, job=None) -> dict:
    job = job or presets.default_job()
    style = get_style(job.css.style_id or None)
    geom = geometry.resolve(job, style)
    _markup, _body, stats = mdrender.build_html(source, geom, style, job, 4.0)
    return stats


class LanguageTest(unittest.TestCase):
    def test_default_is_english(self):
        self.assertEqual(_render("Just text.\n")["lang"], "en")

    def test_front_matter_lang_wins(self):
        self.assertEqual(_render("---\nlang: fr\n---\n\nTexte.\n")["lang"], "fr")

    def test_german_front_matter_key_is_accepted(self):
        self.assertEqual(_render("---\nsprache: it\n---\n\nTesto.\n")["lang"], "it")

    def test_job_field_used_when_front_matter_is_silent(self):
        job = presets.default_job()
        job.content.doc_lang = "de"
        self.assertEqual(_render("Text.\n", job)["lang"], "de")

    def test_front_matter_beats_the_job_field(self):
        job = presets.default_job()
        job.content.doc_lang = "de"
        self.assertEqual(_render("---\nlang: it\n---\n\nx\n", job)["lang"], "it")

    def test_html_document_defaults_to_english(self):
        self.assertIn("lang='en'", mdrender.html_document("<p>x</p>", "/* c */"))

    def test_html_document_honours_an_explicit_language(self):
        self.assertIn("lang='de'", mdrender.html_document("<p>x</p>", "/* c */", lang="de"))


if __name__ == "__main__":
    unittest.main()
