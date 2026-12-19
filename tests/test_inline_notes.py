"""Inline footnote endnote/margin placement with width fallback."""
from __future__ import annotations

import unittest

from mdprint import dialects, fields, geometry, mdrender, presets
from mdprint.spec import Job
from mdprint.styles import get_style

SOURCE = ("Text with ^[a margin note] and `^[literal]` and an escaped \\^[escape].\n\n"
          "```\n^[code]\n```\n")


class InlineFootnoteTest(unittest.TestCase):
    def build(self, style="endnote", **content):
        job = presets.default_job()
        job.inputs = ["notes.md"]
        job.content.inline_footnote_style = style
        for key, value in content.items():
            setattr(job.content, key, value)
        style_obj = get_style(job.effective_style_id())
        geom = geometry.resolve(job, style_obj)
        markup, _body, stats = mdrender.build_html(
            SOURCE, geom, style_obj, job, 10.0, mdrender.RenderStats())
        return markup, stats

    def test_default_keeps_inline_footnote_as_endnote(self):
        markup, stats = self.build()
        self.assertIn('class="footnote-item"', markup)
        self.assertNotIn("mdp-sidenote", markup)
        self.assertEqual(stats["sidenotes"], 0)

    def test_margin_style_renders_sidenote_and_protects_code(self):
        markup, stats = self.build("margin")
        self.assertIn('class="mdp-sidenote"', markup)
        self.assertIn("a margin note", markup)
        self.assertNotIn('class="footnote-item"', markup)
        self.assertEqual(stats["sidenotes"], 1)
        self.assertIn("<code>^[literal]</code>", markup)
        self.assertIn("^[code]", markup)
        self.assertIn("^[escape]", markup.replace("\\^[", "^["))

    def test_width_that_does_not_fit_column_falls_back_to_endnotes_with_warning(self):
        markup, stats = self.build("margin", columns=12, sidenote_width_mm=70.0)
        self.assertIn('class="footnote-item"', markup)
        self.assertNotIn("mdp-sidenote", markup)
        self.assertTrue(any("kept as endnotes" in warning
                            for warning in stats["markdown_warnings"]))

    def test_converter_handles_markers_inside_inline_code(self):
        converted = dialects.convert_inline_notes("a ^[one] `^[code]` ^^[already] \\^[esc]")
        self.assertIn("^^[one]", converted)
        self.assertIn("`^[code]`", converted)
        self.assertIn("^^[already]", converted)
        self.assertIn("\\^[esc]", converted)

    def test_setting_is_editable(self):
        job = Job()
        self.assertEqual(fields.get_value(job, "content.inline_footnote_style"), "endnote")
        fields.set_value(job, "content.inline_footnote_style", "margin")
        self.assertEqual(job.content.inline_footnote_style, "margin")


if __name__ == "__main__":
    unittest.main()
