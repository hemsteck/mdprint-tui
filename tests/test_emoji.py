"""GitHub emoji shortcode handling in print markup."""
from __future__ import annotations

import unittest

from mdprint import dialects, fields, geometry, mdrender, presets
from mdprint.renderstats import RenderStats
from mdprint.spec import Job
from mdprint.styles import get_style


class EmojiShortcodeTest(unittest.TestCase):
    def build(self, source, *, flavor="gfm", emoji=True):
        job = presets.default_job()
        job.inputs = ["doc.md"]
        job.content.markdown_flavor = flavor
        job.content.markdown_emoji = emoji
        style = get_style(job.effective_style_id())
        geom = geometry.resolve(job, style)
        return mdrender.build_html(source, geom, style, job, 10.0, mdrender.RenderStats())

    def test_known_shortcodes_render_and_unknown_or_code_stays_literal(self):
        source = ("Ship it :rocket: :+1: and :not_a_real_emoji: and `:smile:`.\n\n"
                  "```\n:heart:\n```\n")
        _markup, _body, stats = self.build(source)
        markup = _markup
        self.assertIn("🚀", markup)
        self.assertIn("👍", markup)
        self.assertIn(":not_a_real_emoji:", markup)
        self.assertIn("<code>:smile:</code>", markup)
        self.assertIn(":heart:", markup)
        self.assertNotIn("😄", markup)
        self.assertEqual(stats["emojis"], 2)

    def test_emoji_setting_disables_conversion(self):
        markup, _body, stats = self.build("Ship it :rocket:", emoji=False)
        self.assertIn(":rocket:", markup)
        self.assertNotIn("🚀", markup)
        self.assertEqual(stats["emojis"], 0)
        self.assertTrue(fields.get_value(Job(), "content.markdown_emoji"))

    def test_commonmark_keeps_shortcodes_literal(self):
        markup, _body, stats = self.build("Ship it :rocket:", flavor="commonmark")
        self.assertIn(":rocket:", markup)
        self.assertEqual(stats["emojis"], 0)

    def test_auto_detection_sees_shortcodes_but_not_inside_code_spans(self):
        self.assertIn("gfm", dialects.detect_flavors("Release :tada:"))
        self.assertEqual(dialects.detect_flavors("Use `:tada:` literally"), set())


if __name__ == "__main__":
    unittest.main()
