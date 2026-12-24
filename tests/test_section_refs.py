"""Section labels and @sec: cross-references."""
from __future__ import annotations

import unittest

from mdprint import geometry, mdrender, presets
from mdprint.styles import get_style

SOURCE = """# Guide

See @sec:methods, @sec:details and @sec:missing.

## Methods {#sec:methods}

Body.

### Details {#sec:details}

More.

## Other

Ignored.
"""


class SectionReferenceTest(unittest.TestCase):
    def build(self, **content):
        job = presets.default_job()
        job.inputs = ["guide.md"]
        for key, value in content.items():
            setattr(job.content, key, value)
        style = get_style(job.effective_style_id())
        geom = geometry.resolve(job, style)
        markup, _body, stats = mdrender.build_html(
            SOURCE, geom, style, job, 10.0, mdrender.RenderStats())
        return markup, stats

    def test_section_references_resolve_to_numbers_and_labels_are_stripped(self):
        markup, stats = self.build(section_numbering=True)
        self.assertIn("See Section 1, Section 1.1 and ?.", markup)
        self.assertIn('<h2 data-mdp-role="heading" id="methods">Methods</h2>', markup)
        self.assertIn('<h3 data-mdp-role="heading" id="details">Details</h3>', markup)
        self.assertNotIn("{#sec:", markup)
        self.assertNotIn("sec:methods", markup)
        self.assertEqual(stats["references"], 3)
        self.assertTrue(any("@section:missing" in warning
                            for warning in stats["reference_warnings"]))

    def test_section_refs_work_with_caption_numbers_off(self):
        markup, _stats = self.build(caption_numbers="off")
        self.assertIn("Section 1", markup)
        self.assertIn("Section 1.1", markup)

    def test_section_refs_survive_section_numbering_off(self):
        markup, _stats = self.build(section_numbering=False)
        self.assertIn("Section 1", markup)
        self.assertIn('<h2 data-mdp-role="heading" id="methods">Methods</h2>', markup)


if __name__ == "__main__":
    unittest.main()
