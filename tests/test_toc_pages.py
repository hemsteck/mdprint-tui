"""TOC page numbers: the page column is filled in from the pages headings land on.

The pages are only known after a render, so the TOC is built in passes: first a
fixed-width placeholder (which keeps the TOC's height stable while the numbers are still
unknown), then the real numbers.  These tests cover what `mdrender` is responsible for;
`pipeline.build_file` supplies the numbers.
"""
from __future__ import annotations

import unittest

from mdprint import geometry, mdrender, presets
from mdprint.styles import get_style

SOURCE = """# Alpha
one

text to give the page some body

# Beta
two

## Beta Sub
three

# Gamma
four
"""

HEADINGS = ["Alpha", "Beta", "Beta Sub", "Gamma"]


def _markup(toc_pages=None, toc=None, **content):
    job = presets.default_job()
    job.content.toc = True
    for key, value in content.items():
        setattr(job.content, key, value)
    style = get_style(job.css.style_id or None)
    geom = geometry.resolve(job, style)
    markup, _raw, stats = mdrender.build_html(SOURCE, geom, style, job, 9.0,
                                              toc_pages=toc_pages, toc=toc)
    return markup, stats


class TocPageNumbersTest(unittest.TestCase):
    def test_the_column_is_absent_unless_asked_for(self):
        markup, _stats = _markup()
        self.assertIn('class="mdp-toc"', markup)
        self.assertNotIn("mdp-toc-page", markup)

    def test_an_unknown_page_gets_a_fixed_width_placeholder(self):
        markup, _stats = _markup(toc_page_numbers=True)
        self.assertEqual(markup.count('class="mdp-toc-page">00<'), len(HEADINGS),
                         "every entry needs a placeholder so the TOC keeps its height")
        self.assertNotIn("??", markup, "the placeholder is only for a real miss")

    def test_a_heading_that_could_not_be_found_is_marked(self):
        markup, _stats = _markup(toc_page_numbers=True, toc_pages={"Alpha": 1})
        self.assertEqual(markup.count('class="mdp-toc-page">??<'), len(HEADINGS) - 1)

    def test_the_real_numbers_are_printed(self):
        pages = {"Alpha": 1, "Beta": 2, "Beta Sub": 2, "Gamma": 7}
        markup, _stats = _markup(toc_page_numbers=True, toc_pages=pages)
        for label in HEADINGS:
            slug = label.lower().replace(" ", "-")
            self.assertIn(f'<a href="#{slug}">{label}</a>'
                          f'<span class="mdp-toc-page">{pages[label]}</span>', markup)
        self.assertNotIn(">00<", markup)

    def test_the_number_sits_after_the_link_so_it_can_be_pushed_right(self):
        markup, _stats = _markup(toc_page_numbers=True, toc_pages={"Alpha": 3})
        index_link = markup.index("</a>", markup.index('href="#alpha"'))
        index_page = markup.index('class="mdp-toc-page"')
        self.assertLess(index_link, index_page)

    def test_the_anchors_and_levels_survive(self):
        markup, _stats = _markup(toc_page_numbers=True, toc_pages={"Alpha": 1})
        self.assertIn('class="mdp-toc-l2"', markup)         # Beta Sub is an h2
        self.assertIn('id="beta-sub"', markup)
        self.assertEqual(markup.count('class="mdp-toc-l2"'), 1)

    def test_the_toc_can_be_suppressed_for_a_pass(self):
        markup, stats = _markup(toc=False, toc_page_numbers=True)
        self.assertNotIn("mdp-toc", markup)
        self.assertEqual(len(stats["outline"]), len(HEADINGS),
                         "the outline survives even when the TOC is not printed")

    def test_the_outline_carries_every_heading(self):
        markup, stats = _markup(toc_page_numbers=True)
        self.assertIn('class="mdp-toc"', markup)
        self.assertEqual([title for _level, title in stats["outline"]], HEADINGS)


class TocCssTest(unittest.TestCase):
    def test_the_page_column_is_styled_in_both_css_sources(self):
        """A rule that must survive --no-base-css belongs in the engine block too."""
        from pathlib import Path

        import mdprint
        from mdprint import cssbuild

        base = (Path(mdprint.__file__).parent / "styles" / "00_base.css").read_text(
            encoding="utf-8")
        self.assertIn(".mdp-toc-page", base)
        self.assertIn(".mdp-toc-page", cssbuild.ENGINE_BEHAVIOUR)
        self.assertIn("justify-content:space-between", cssbuild.ENGINE_BEHAVIOUR)


if __name__ == "__main__":
    unittest.main()
