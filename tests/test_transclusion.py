"""Obsidian block transclusion and heading-range embeds."""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from mdprint import dialects, geometry, mdrender, presets
from mdprint.renderstats import RenderStats
from mdprint.styles import get_style

NOTE = """---
title: Hidden frontmatter
---
# Intro

A first paragraph with two lines
that belongs to one block. ^para

- [ ] A task item ^item

Standalone block paragraph one.
Standalone block paragraph two.

^standalone

## Start

Start body with **bold**.

### Nested

Nested body.

## End

End body.

## After

After body should not be included.
"""


class TransclusionTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="mdp-embed-"))
        self.addCleanup(lambda: shutil.rmtree(self.folder, ignore_errors=True))
        (self.folder / "Note.md").write_text(NOTE, encoding="utf-8")

    def resolve(self, text):
        stats = RenderStats()
        result = dialects.resolve_embeds(text, base=self.folder, vault=None, stats=stats)
        return result, stats

    def test_block_id_inlines_paragraph_without_marker(self):
        result, stats = self.resolve("![[Note#^para]]\n")
        self.assertIn("A first paragraph with two lines", result)
        self.assertIn("that belongs to one block.", result)
        self.assertNotIn("^para", result)
        self.assertNotIn("Hidden frontmatter", result)
        self.assertEqual(stats.embed_warnings, [])
        self.assertEqual(stats.embeds, 1)

    def test_block_id_on_list_item_and_standalone_block(self):
        result, _stats = self.resolve("![[Note#^item]]\n")
        self.assertIn("A task item", result)
        self.assertNotIn("^item", result)
        result, _stats = self.resolve("![[Note#^standalone]]\n")
        self.assertIn("Standalone block paragraph one.", result)
        self.assertIn("Standalone block paragraph two.", result)
        self.assertNotIn("^standalone", result)

    def test_missing_block_is_visible_and_reported(self):
        result, stats = self.resolve("![[Note#^missing]]\n")
        self.assertIn("[embed: Note#^missing]", result)
        self.assertTrue(any("block not found" in item for item in stats.embed_warnings))

    def test_heading_range_includes_start_through_end_section(self):
        result, stats = self.resolve("![[Note#Start#End]]\n")
        self.assertIn("## Start", result)
        self.assertIn("Start body", result)
        self.assertIn("### Nested", result)
        self.assertIn("Nested body", result)
        self.assertIn("## End", result)
        self.assertIn("End body", result)
        self.assertNotIn("After body", result)
        self.assertNotIn("A first paragraph", result)
        self.assertEqual(stats.embed_warnings, [])
        self.assertEqual(stats.embeds, 1)

    def test_heading_range_missing_endpoint_reports_section_warning(self):
        result, stats = self.resolve("![[Note#Start#Nowhere]]\n")
        self.assertIn("[embed: Note#Start#Nowhere]", result)
        self.assertTrue(any("section not found" in item for item in stats.embed_warnings))

    def test_rendered_html_contains_transcluded_block(self):
        source = self.folder / "doc.md"
        source.write_text("# Packet\n\n![[Note#Start#End]]\n\n![[Note#^para]]\n",
                          encoding="utf-8")
        job = presets.default_job()
        job.inputs = [str(source)]
        job.content.markdown_flavor = "obsidian"
        job.content.markdown_embeds = True
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        markup, _body, stats = mdrender.build_html(
            source.read_text(encoding="utf-8"), geom, style, job, 10.0, mdrender.RenderStats())
        self.assertIn("Start body", markup)
        self.assertIn("End body", markup)
        self.assertIn("A first paragraph with two lines", markup)
        self.assertNotIn("After body", markup)
        self.assertNotIn("^para", markup)
        self.assertGreaterEqual(stats["embeds"], 2)


if __name__ == "__main__":
    unittest.main()
