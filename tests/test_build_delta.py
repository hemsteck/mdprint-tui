"""The last-build delta: what changed since the previous build of the same input.

Each build writes `<stem>_<mode>_<style>.job.json`; the copy it replaces is kept as
`.job.prev.json` and the next build diffs against it.  The unit tests pin the diff rule
(cosmetic keys ignored, leaf names, the arrow); the integration test drives two real builds
and reads the line off the second one's warnings.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint import pipeline, presets, render  # noqa: E402
from mdprint.spec import ContentSpec, Job  # noqa: E402
from mdprint.styles import get_style  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SAMPLE = FIXTURES / "sample.md"


def render_ok() -> bool:
    return render.find_browser() is not None


class SettingsDeltaUnitTest(unittest.TestCase):
    def test_a_changed_setting_is_one_line_with_a_leaf_name(self):
        before = Job(content=ContentSpec(columns=2))
        after = Job(content=ContentSpec(columns=4))
        self.assertEqual(pipeline.settings_delta(before, after),
                         "changed since the last build: columns 2 → 4")

    def test_several_changes_are_comma_separated(self):
        before = Job(content=ContentSpec(columns=2, body_size_pt=8.0))
        after = Job(content=ContentSpec(columns=3, body_size_pt=9.0))
        line = pipeline.settings_delta(before, after)
        self.assertIn("columns 2 → 3", line)
        self.assertIn("body_size_pt 8.0 → 9.0", line)

    def test_cosmetic_keys_are_ignored(self):
        # the input path, the output folder and open-after say nothing about the setting
        before = Job(inputs=["a.md"], output_dir="one", open_after=False,
                     content=ContentSpec(columns=2))
        after = Job(inputs=["b.md"], output_dir="two", open_after=True,
                    content=ContentSpec(columns=2))
        self.assertEqual(pipeline.settings_delta(before, after), "")

    def test_nothing_changed_says_nothing(self):
        a = Job(content=ContentSpec(columns=2))
        b = Job(content=ContentSpec(columns=2))
        self.assertEqual(pipeline.settings_delta(a, b), "")


@unittest.skipUnless(render_ok(), "no Chromium/Edge for rendering")
class BuildDeltaIntegrationTest(unittest.TestCase):
    def _build(self, outdir: str, columns: int):
        job = presets.default_job()
        job.inputs = [str(SAMPLE)]
        job.output_dir = outdir
        job.content.columns = columns
        style = get_style(job.css.style_id or job.style_id, job.css.style_dir or None)
        return pipeline.build_file(job, SAMPLE, style=style)

    def test_the_second_build_reports_what_changed(self):
        with tempfile.TemporaryDirectory(prefix="mdp-delta-") as tmp:
            first = self._build(tmp, columns=2)
            self.assertFalse([w for w in first.warnings if w.startswith("changed since")],
                             "the first build has no previous file to diff against")
            job_name = Path(first.job_path).name
            self.assertTrue(job_name.endswith(".job.json"))

            second = self._build(tmp, columns=3)
            lines = [w for w in second.warnings if w.startswith("changed since the last build")]
            self.assertTrue(lines, second.warnings)
            self.assertIn("columns 2 → 3", lines[0])

            prev = Path(tmp) / job_name.replace(".job.json", ".job.prev.json")
            self.assertTrue(prev.is_file(), "the previous job JSON must be kept")

            # a third build with the same settings is silent again
            third = self._build(tmp, columns=3)
            self.assertFalse([w for w in third.warnings if w.startswith("changed since")])


if __name__ == "__main__":
    unittest.main()
