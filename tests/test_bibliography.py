"""References section generated from external links in the source."""
from __future__ import annotations

import unittest

from mdprint import fields, geometry, mdrender, presets
from mdprint.spec import Job
from mdprint.styles import get_style


class BibliographyTest(unittest.TestCase):
    def build(self, source, enabled=True):
        job = presets.default_job()
        job.inputs = ["links.md"]
        job.content.bibliography = enabled
        style = get_style(job.effective_style_id())
        geom = geometry.resolve(job, style)
        markup, _body, _stats = mdrender.build_html(
            source, geom, style, job, 10.0, mdrender.RenderStats())
        return markup

    def test_external_links_become_unique_ordered_references(self):
        source = ("# Links\n\n"
                  "[First](https://example.com/a) and [Local](#links) and "
                  "[Mail](mailto:a@b.c).\n\n"
                  "[Again](https://example.com/a) and [Second <<x>>](https://example.org/b?q=1&x=2)\n")
        markup = self.build(source)
        self.assertIn('class="mdp-bibliography"', markup)
        self.assertIn('<h2 data-mdp-role="heading" id="references">References</h2>', markup)
        self.assertEqual(markup.count("mdp-bibliography-list"), 1)
        self.assertEqual(markup.count("<li>"), 2)
        first = markup.find("https://example.com/a")
        second = markup.find("https://example.org/b?q=1&amp;x=2")
        self.assertGreaterEqual(first, 0)
        self.assertGreater(second, first)
        self.assertNotIn("mailto:a@b.c</span>", markup)
        self.assertNotIn("#links</span>", markup)
        self.assertIn("Second &lt;&lt;x&gt;&gt;", markup)

    def test_setting_off_or_no_external_links_omits_section(self):
        self.assertNotIn("mdp-bibliography", self.build("[A](https://example.com)", enabled=False))
        self.assertNotIn("mdp-bibliography", self.build("[A](#anchor)"))

    def test_references_can_appear_in_toc_when_toc_enabled(self):
        job = presets.default_job()
        job.inputs = ["links.md"]
        job.content.bibliography = True
        job.content.toc = True
        style = get_style(job.effective_style_id())
        geom = geometry.resolve(job, style)
        markup, _body, stats = mdrender.build_html(
            "[A](https://example.com)\n", geom, style, job, 10.0, mdrender.RenderStats())
        self.assertIn('href="#references"', markup)
        self.assertIn("References", markup)
        self.assertTrue(any("References" in str(entry) for entry in stats["outline"]) or
                        "References" in markup)

    def test_field_is_editable_and_print_css_exists(self):
        from pathlib import Path

        import mdprint

        job = Job()
        self.assertFalse(job.content.bibliography)
        fields.set_value(job, "content.bibliography", True)
        self.assertTrue(job.content.bibliography)
        css = (Path(mdprint.__file__).parent / "styles" / "00_base.css").read_text(encoding="utf-8")
        self.assertIn(".mdp-bibliography", css)


if __name__ == "__main__":
    unittest.main()
