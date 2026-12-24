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
        self.assertIn('<h1 data-mdp-role="heading" id="one" class="mdp-chapter-divider">One</h1><div class="mdp-break">',
                      markup)
        self.assertIn('<div class="mdp-break"></div><h1 data-mdp-role="heading" id="two" class="mdp-chapter-divider">',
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


class BaselineGridTest(unittest.TestCase):
    def test_baseline_grid_snaps_leading_and_gaps_to_whole_steps(self):
        from mdprint import cssbuild, geometry, presets
        from mdprint.styles import get_style
        from mdprint.units import PT_PER_MM, parse_mm

        job = presets.default_job()
        job.content.body_size_pt = 10
        job.content.baseline_grid_mm = 0
        style = get_style(job.effective_style_id())
        geom = geometry.resolve(job, style)
        plain = cssbuild.override_vars(job, style, geom)
        self.assertNotIn("--mdp-leading", plain)
        job.content.baseline_grid_mm = 5.0
        grid = cssbuild.override_vars(job, style, geom)
        grid_pt = 5.0 * PT_PER_MM
        leading_pt = float(grid["--mdp-leading"]) * 10
        self.assertAlmostEqual(leading_pt / grid_pt, round(leading_pt / grid_pt), places=4)
        self.assertGreaterEqual(leading_pt + 1e-6, 10 * 1.13)
        self.assertAlmostEqual(parse_mm(grid["--mdp-para-gap"]) / 5.0,
                               round(parse_mm(grid["--mdp-para-gap"]) / 5.0), places=4)
        self.assertGreater(parse_mm(grid["--mdp-para-gap"]), 0)
        self.assertAlmostEqual(parse_mm(grid["--mdp-block-gap"]) / 5.0,
                               round(parse_mm(grid["--mdp-block-gap"]) / 5.0), places=4)

    def test_baseline_grid_is_a_layout_setting(self):
        job = Job()
        self.assertEqual(job.content.baseline_grid_mm, 0.0)
        self.assertTrue(job.content.baseline_snap_headings)
        self.assertTrue(job.content.baseline_snap_floats)
        fields.set_value(job, "content.baseline_grid_mm", 4.5)
        self.assertEqual(job.content.baseline_grid_mm, 4.5)
        self.assertEqual(fields.FIELDS_BY_KEY["content.baseline_grid_mm"].label,
                         "Baseline grid (mm)")
        self.assertEqual(fields.FIELDS_BY_KEY["content.baseline_snap_headings"].label,
                         "Snap heading spacing to grid")
        self.assertEqual(fields.FIELDS_BY_KEY["content.baseline_snap_floats"].label,
                         "Snap float/block spacing to grid")

    def test_heading_and_float_grid_breaking_switches(self):
        from mdprint import cssbuild, geometry, presets
        from mdprint.styles import get_style
        from mdprint.units import parse_mm

        job = presets.default_job()
        job.content.baseline_grid_mm = 5.0
        style = get_style(job.effective_style_id())
        geom = geometry.resolve(job, style)
        snapped = cssbuild.override_vars(job, style, geom)
        for name in ("--mdp-heading-gap-above", "--mdp-heading-gap-below",
                     "--mdp-block-gap", "--mdp-para-gap"):
            value = parse_mm(snapped[name])
            self.assertAlmostEqual(value / 5.0, round(value / 5.0), places=4, msg=name)
            self.assertGreaterEqual(value, 0, msg=name)
        job.content.baseline_grid_mm = 0
        plain = cssbuild.override_vars(job, style, geom)
        job.content.baseline_grid_mm = 5.0
        job.content.baseline_snap_headings = False
        headings_break = cssbuild.override_vars(job, style, geom)
        self.assertEqual(headings_break["--mdp-heading-gap-above"],
                         plain["--mdp-heading-gap-above"])
        self.assertEqual(headings_break["--mdp-heading-gap-below"],
                         plain["--mdp-heading-gap-below"])
        self.assertIn("--mdp-block-gap", headings_break)
        job.content.baseline_snap_floats = False
        floats_break = cssbuild.override_vars(job, style, geom)
        self.assertEqual(floats_break["--mdp-block-gap"], plain["--mdp-block-gap"])
        self.assertIn("--mdp-para-gap", floats_break)
        self.assertEqual(floats_break["--mdp-para-gap"], "5mm")


class OversizedTableRowTest(unittest.TestCase):
    def test_row_taller_than_printable_area_is_marked_to_split_with_warning(self):
        import shutil
        import tempfile
        from pathlib import Path

        from mdprint import geometry, presets
        from mdprint.spec import Job
        from mdprint.styles import get_style
        from mdprint.typesetting import Document

        folder = Path(tempfile.mkdtemp(prefix="mdp-tall-row-"))
        self.addCleanup(lambda: shutil.rmtree(folder, ignore_errors=True))
        path = folder / "tall.md"
        words = " ".join("word" for _ in range(900))
        path.write_text("# T\n\n| Key | Text |\n|---|---|\n| 1 | " + words + " |\n", encoding="utf-8")
        job = presets.default_job()
        job.renderer = "vivliostyle"
        job.inputs = [str(path)]
        job.content.columns = 4
        job.content.span_wide_tables = False
        style = get_style(job.effective_style_id())
        geom = geometry.resolve(job, style)
        html, stats = Document(job, path, style, geom).typeset()
        self.assertIn("mdp-row-split", html)
        self.assertTrue(any("taller than" in warning and "row split allowed" in warning
                            for warning in stats["markdown_warnings"]))
        table = next(entry for entry in stats["block_layouts"] if entry["kind"] == "table")
        self.assertEqual(table["tall_rows"], [2])
        self.assertIn("split allowed", table["reason"])


if __name__ == "__main__":
    unittest.main()
