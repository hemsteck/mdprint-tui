"""Formatting controls for task lists and table continuation policies."""
from __future__ import annotations

import unittest

from mdprint import fields
from mdprint.mdpasses import _tasks
from mdprint.renderstats import RenderStats
from mdprint.spec import Job

SAMPLE = "<ul><li>[x] done</li><li>[ ] todo</li><li>[?] ask</li></ul>"


class TaskFormattingTest(unittest.TestCase):
    def test_task_style_controls_are_editable_job_settings(self):
        job = Job()
        self.assertEqual(fields.get_value(job, "content.task_style"), "box")
        self.assertEqual(fields.get_value(job, "content.task_visibility"), "all")
        fields.set_value(job, "content.task_style", "glyph")
        fields.set_value(job, "content.task_visibility", "hide-checked")
        self.assertEqual(job.content.task_style, "glyph")
        self.assertEqual(job.content.task_visibility, "hide-checked")

    def test_task_styles_render_box_glyph_and_plain_marks(self):
        box = _tasks(SAMPLE, RenderStats(), style="box")
        self.assertIn('class="mdp-box mdp-done"', box)
        glyph = _tasks(SAMPLE, RenderStats(), style="glyph")
        self.assertIn("☑", glyph)
        self.assertIn("☐", glyph)
        plain = _tasks(SAMPLE, RenderStats(), style="plain")
        self.assertIn("[x]", plain)
        self.assertIn("[ ]", plain)
        self.assertIn("[?]", plain)

    def test_hidden_task_states_mark_the_list_item_hidden(self):
        hidden = _tasks(SAMPLE, RenderStats(), style="box", visibility="hide-checked")
        self.assertIn('class="mdp-task mdp-done-item mdp-task-hidden"', hidden)
        unchecked = _tasks(SAMPLE, RenderStats(), style="box", visibility="hide-unchecked")
        self.assertEqual(unchecked.count("mdp-task-hidden"), 1)
        self.assertIn('<li class="mdp-task mdp-task-hidden">', unchecked)
        stats = RenderStats()
        _tasks(SAMPLE, stats, style="glyph")
        self.assertEqual(stats.tasks, 3)


class ChapterDividerTest(unittest.TestCase):
    def _build(self, divider):
        from mdprint import geometry, mdrender, presets
        from mdprint.spec import Job
        from mdprint.styles import get_style

        source = "# One\n\nfirst body\n\n# Two\n\nsecond body\n"
        job = presets.default_job()
        job.inputs = ["chapter.md"]
        job.content.chapter_dividers = divider
        style = get_style(job.effective_style_id())
        geom = geometry.resolve(job, style)
        markup, _body, _stats = mdrender.build_html(
            source, geom, style, job, 10.0, mdrender.RenderStats())
        return markup

    def test_chapter_dividers_put_each_h1_on_its_own_page(self):
        markup = self._build(True)
        self.assertEqual(markup.count('class="mdp-chapter-divider"'), 2)
        self.assertIn('<h1 id="one" class="mdp-chapter-divider">One</h1><div class="mdp-break">',
                      markup)
        self.assertIn('<div class="mdp-break"></div><h1 id="two" class="mdp-chapter-divider">',
                      markup)
        self.assertGreaterEqual(markup.count('class="mdp-break"'), 3)
        self.assertNotIn('class="mdp-chapter-divider"', self._build(False))

    def test_chapter_dividers_field_and_css_exist(self):
        job = Job()
        self.assertFalse(job.content.chapter_dividers)
        fields.set_value(job, "content.chapter_dividers", True)
        self.assertTrue(job.content.chapter_dividers)
        self.assertEqual(fields.FIELDS_BY_KEY["content.chapter_dividers"].label,
                         "Chapter divider pages")


if __name__ == "__main__":
    unittest.main()
