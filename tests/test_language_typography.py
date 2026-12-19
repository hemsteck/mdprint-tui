"""Per-language typography: the opt-in `content.smart_quotes` pass, driven by the language.

``content.smart_quotes`` is off by default, so an existing document is untouched.  Turned on,
straight quotes in the *prose* become the document language's typographic pair — German ``„…“``
and ``‚…‘``, English ``“…”`` and ``‘…’`` — while a quote inside an inline code span and inside a
fenced block stays exactly as written, ``--`` becomes a dash, and a language with no pair table
is left as written and reported on the render's warning list.

The same source is rendered three ways: ``lang: de``, ``lang: en`` and no language at all.
"""
from __future__ import annotations

import html as _html
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint import fields as F  # noqa: E402
from mdprint import geometry, mdrender, presets  # noqa: E402
from mdprint.styles import get_style  # noqa: E402

#: One source for every case: a paragraph with a double and a single quote and a ``--``, a
#: paragraph whose quotes are *inside* inline code spans, and a fenced block.  The three
#: placements have to end up different, and only the prose may change.
SRC = "\n".join([
    'Er sagte "Hallo" und \'Tschuess\' -- wirklich.',
    "",
    'Hier ist ein `"Code"` und `\'code\'` im Code.',
    "",
    "```text",
    '"Fence quote" and \'fence single\'',
    "```",
    "",
])

#: what the paragraph must read as in each language (double then single pair)
DE_PROSE = "\u201eHallo\u201c und \u201aTschuess\u2018"          # „Hallo“ und ‚Tschuess‘
EN_PROSE = "\u201cHallo\u201d und \u2018Tschuess\u2019"          # “Hallo” und ‘Tschuess’
DASH = "\u2013"                                                   # en dash

#: the straight-quote text that must survive untouched in the code span and the fence
CODE_SPAN = '"Code"'
SINGLE_CODE = "'code'"
FENCE = '"Fence quote" and \'fence single\''


def visible(markup: str) -> str:
    """The printed text of the markup: tags stripped, character references decoded."""
    return _html.unescape(re.sub(r"<[^>]+>", "", markup))


def inline_codes(markup: str) -> list[str]:
    """The text of every *inline* code span, in order (the fenced block is dropped first)."""
    without_fence = re.sub(r"<pre[^>]*>.*?</pre>", "", markup, flags=re.S)
    return [_html.unescape(re.sub(r"<[^>]+>", "", body))
            for body in re.findall(r"<code>(.*?)</code>", without_fence, re.S)]


def fence_body(markup: str) -> str:
    """The text of the fenced block."""
    match = re.search(r"<pre[^>]*><code>(.*?)</code></pre>", markup, re.S)
    return _html.unescape(re.sub(r"<[^>]+>", "", match.group(1))) if match else ""


def lang_source(lang: str | None) -> str:
    return SRC if lang is None else f"---\nlang: {lang}\n---\n\n{SRC}"


class LanguageTypographyTest(unittest.TestCase):
    def render(self, text: str, *, smart: bool = True, **content):
        job = presets.default_job()
        job.content.smart_quotes = smart
        for key, value in content.items():
            setattr(job.content, key, value)
        style = get_style(None)
        geom = geometry.resolve(job, style)
        return mdrender.build_html(text, geom, style, job, 10.0)

    # ---------------------------------------------------------------- the language decides
    def test_german_uses_the_german_pairs(self):
        markup, _body, _stats = self.render(lang_source("de"))
        text = visible(markup)
        self.assertIn(DE_PROSE, text)
        self.assertNotIn(EN_PROSE, text)
        self.assertNotIn('"Hallo"', text)

    def test_english_uses_the_english_pairs(self):
        markup, _body, _stats = self.render(lang_source("en"))
        text = visible(markup)
        self.assertIn(EN_PROSE, text)
        self.assertNotIn(DE_PROSE, text)

    def test_no_language_falls_back_to_english(self):
        markup, _body, stats = self.render(lang_source(None))
        self.assertEqual(stats["lang"], "en")
        self.assertIn(EN_PROSE, visible(markup))

    def test_a_regional_tag_shares_its_primary_language(self):
        markup, _body, _stats = self.render(lang_source("de-AT"))
        self.assertIn(DE_PROSE, visible(markup))

    # ---------------------------------------------------- the three placements differ
    def test_the_three_placements_behave_differently(self):
        de = self.render(lang_source("de"))[0]
        en = self.render(lang_source("en"))[0]
        # the prose differs by language …
        self.assertIn(DE_PROSE, visible(de))
        self.assertIn(EN_PROSE, visible(en))
        # … while the code spans and the fence are byte-for-byte the same in both, and straight
        self.assertEqual(inline_codes(de), inline_codes(en))
        self.assertEqual(inline_codes(de), [CODE_SPAN, SINGLE_CODE])
        self.assertEqual(fence_body(de), fence_body(en))
        self.assertEqual(fence_body(de), FENCE + "\n")

    def test_a_code_span_and_a_fence_keep_straight_quotes(self):
        for lang in ("de", "en", None):
            with self.subTest(lang=lang):
                markup = self.render(lang_source(lang))[0]
                self.assertEqual(inline_codes(markup), [CODE_SPAN, SINGLE_CODE])
                self.assertEqual(fence_body(markup), FENCE + "\n")

    def test_a_trailing_dash_becomes_a_dash(self):
        for lang in ("de", "en"):
            with self.subTest(lang=lang):
                text = visible(self.render(lang_source(lang))[0])
                self.assertIn("wirklich", text)
                self.assertIn(DASH + " wirklich", text)
                self.assertNotIn("--", text)

    def test_a_thematic_break_and_a_table_delimiter_are_not_a_dash_pass(self):
        source = ("Text -- mit Strich.\n"
                  "\n"
                  "---\n"
                  "\n"
                  "| a | b |\n"
                  "|:--|--:|\n"
                  "| 1 | 2 |\n")
        markup = self.render("---\nlang: de\n---\n\n" + source)[0]
        # the delimiter row and the thematic break are syntax and must stay reachable
        self.assertIn("<hr", markup)
        self.assertIn("<table", markup)
        self.assertIn("Text \u2013", visible(markup))       # the prose dash still converts

    # ------------------------------------------------- unknown language: no-op and report
    def test_a_language_without_a_pair_is_left_as_written_and_reported(self):
        markup, _body, stats = self.render(lang_source("fr"))
        text = visible(markup)
        self.assertIn('"Hallo"', text)                       # nothing guessed
        self.assertIn("'Tschuess'", text)
        self.assertNotIn(DE_PROSE, text)
        self.assertNotIn(EN_PROSE, text)
        self.assertTrue(
            any("no typographic quote pairs for language 'fr'" in w
                for w in stats["reference_warnings"]),
            stats["reference_warnings"])

    # ---------------------------------------------------------- off by default: a no-op
    def test_the_setting_is_a_document_bool_defaulting_to_off(self):
        field = F.FIELDS_BY_KEY["content.smart_quotes"]
        self.assertEqual(field.kind, "bool")
        self.assertEqual(field.tab, "Document")
        self.assertEqual(F.spec_default("content.smart_quotes"), "False")
        self.assertIn("off by default", field.help.lower())

    def test_the_default_job_has_it_off(self):
        self.assertFalse(presets.default_job().content.smart_quotes)

    def test_setting_off_is_byte_identical_to_a_tree_without_the_pass(self):
        """With the flag off the transform is *never run*, so the markup is unchanged.

        The pass is the only thing this feature does to the markup, so a tree where
        ``smart_quote_body`` is an identity — the tree before the feature existed — must
        produce byte-for-byte the same markup as the flag being off.  If those ever differ,
        the OFF path is doing something it should not.
        """
        off = self.render(SRC, smart=False)[0]
        with mock.patch.object(mdrender, "smart_quote_body",
                               lambda body, lang, stats: body):
            without_the_pass = self.render(SRC, smart=True)[0]
        self.assertEqual(off, without_the_pass)
        # and the OFF markup really is untouched: straight quotes, no typographic ones
        text = visible(off)
        self.assertIn('"Hallo"', text)
        self.assertIn("'Tschuess'", text)
        for glyph in ("\u201e", "\u201c", "\u201d", "\u201a", "\u2018", "\u2019"):
            self.assertNotIn(glyph, text, f"the OFF path introduced {glyph!r}")


class LanguageTypographyPrintTest(unittest.TestCase):
    """The claim has to hold on the *printed page*, not only in the markup."""

    def _build_text(self, lang: str) -> str:
        import pymupdf as fitz

        from mdprint import pipeline

        with tempfile.TemporaryDirectory(prefix="mdp-langtyp-") as tmp:
            src = Path(tmp) / "m.md"
            src.write_text(lang_source(lang), encoding="utf-8")
            job = presets.default_job()
            job.inputs = [str(src)]
            job.output_dir = tmp
            job.content.smart_quotes = True
            result = pipeline.build_job(job, progress=lambda *_a: None)[0]
            self.assertTrue(result.print_pdf, result.warnings)
            doc = fitz.open(result.print_pdf)
            try:
                return "\n".join(page.get_text() for page in doc)
            finally:
                doc.close()

    def test_the_german_pairs_print(self):
        text = self._build_text("de")
        self.assertIn(DE_PROSE, text)
        self.assertRegex(text, DASH + r"[ \n]wirklich")
        self.assertIn(CODE_SPAN, text)          # the code span printed straight
        self.assertIn(FENCE.splitlines()[0], text)

    def test_the_english_pairs_print(self):
        text = self._build_text("en")
        self.assertIn(EN_PROSE, text)
        self.assertRegex(text, DASH + r"[ \n]wirklich")
        self.assertIn(CODE_SPAN, text)


if __name__ == "__main__":
    unittest.main()
