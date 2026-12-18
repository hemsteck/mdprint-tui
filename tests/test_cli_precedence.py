"""R3: an explicit flag beats the base it is applied to — on every base, not on some.

The fixture changes the same setting through a saved job, scoped presets, --set,
and an explicit flag. Tests cover precedence and make sure omitted flags leave
the underlying recipe intact.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path

from mdprint import cli, geometry, planinfo, presets
from mdprint.cli_support import OVERRIDES, job_from_args, supplied
from mdprint.spec import Job
from mdprint.styles import get_style

#: The three bases the roadmap measured: nothing, a loaded job, a preset.
BASES = ("defaults", "job", "preset")

#: Dests of the build subparser that are not job settings at all (they drive the command, not
#: the job), or that the shared step handles outside `OVERRIDES` (``--open`` is forced off on a
#: replay by design, so it cannot be "only when supplied").  ``--browser`` names a renderer
#: binary on *this* machine and is not part of the saved spec, so no stored job can lose it.
NOT_A_SETTING = {"inputs", "sets", "job", "imposition", "format_preset", "style_module",
                 "save_job", "json", "quiet", "proof", "bundle", "func", "help", "browser"}
HANDLED_ELSEWHERE = {"open_after"}


class PrecedenceTest(unittest.TestCase):
    """One command line, three bases, one answer."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._env = {key: os.environ.get(key)
                     for key in ("MDPRINT_PRESETS", "MDPRINT_LOCKS")}
        for key in self._env:
            os.environ[key] = str(Path(self._tmp.name) / f"{key.lower()}.json")
        self.addCleanup(self._restore_env)
        self.a4_job = self.save(self.a4_job_recipe(), "a4.job.json")
        self.a5_job = self.save(self.a5_job_recipe(), "a5.job.json")

    def _restore_env(self):
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    # ------------------------------------------------------------------ fixtures
    @staticmethod
    def a4_job_recipe() -> Job:
        return presets.get_preset("a4-1sheet")

    def a5_job_recipe(self) -> Job:
        """A saved job whose stored values are the ones a flag has to be able to beat."""
        job = presets.get_preset("a4-1sheet")
        job.sheet.paper = "A5"
        job.content.columns = 2
        job.sheet.orientation = "landscape"
        job.renderer = "weasyprint"
        job.content.variables["--mdp-ink"] = "#aa0000"
        return job

    def save(self, job: Job, name: str) -> Path:
        path = Path(self._tmp.name) / name
        job.save(path)
        return path

    def base_args(self, base: str) -> list[str]:
        return {"defaults": [],
                "job": ["--job", str(self.a4_job)],
                "preset": ["--imposition", "a7-booklet-a4"]}[base]

    def parse(self, base: str = "defaults", *argv: str):
        return cli.build_parser().parse_args(
            ["build", "example.md", *self.base_args(base), *argv])

    def job(self, base: str = "defaults", *argv: str) -> Job:
        return job_from_args(self.parse(base, *argv))

    # --------------------------------------------------------------- the matrix
    def test_each_base_stores_a_value_the_flags_have_to_beat(self):
        """Guard on the matrix: if a base already held A5/3 the next test would prove nothing."""
        for base in BASES:
            with self.subTest(base=base):
                job = self.job(base)
                self.assertNotEqual(str(job.sheet.paper).upper(), "A5")
                self.assertNotEqual(job.content.columns, 3)

    def test_explicit_flags_win_on_every_base(self):
        """The measured table: A5 in 3 columns, whichever base the command starts from."""
        for base in BASES:
            with self.subTest(base=base):
                job = self.job(base, "--paper", "a5", "--columns", "3",
                               "--set", "content.columns=2")
                self.assertEqual(str(job.sheet.paper).upper(), "A5")
                self.assertEqual(job.content.columns, 3)

    def test_the_set_still_beats_the_base_it_is_applied_to(self):
        """The inverse of the bug: with no flag, ``--set`` must win over preset and job."""
        for base in ("job", "preset"):
            with self.subTest(base=base):
                self.assertEqual(self.job(base, "--set", "content.columns=3").content.columns, 3)
                self.assertEqual(self.job(base, "--set", "sheet.paper=A5").sheet.paper, "A5")

    def test_an_absent_flag_leaves_the_stored_value_alone(self):
        """The other half of presence: nothing typed means nothing written."""
        job = job_from_args(self.parse("defaults", *["--job", str(self.a5_job)]))
        self.assertEqual(str(job.sheet.paper).upper(), "A5")
        self.assertEqual(job.content.columns, 2)
        self.assertEqual(job.sheet.orientation, "landscape")
        self.assertEqual(job.renderer, "weasyprint")

    def test_an_explicit_default_value_overrides_the_stored_one(self):
        """``--paper A4`` is a decision even though A4 is also the parser's default."""
        job = job_from_args(self.parse("defaults", *["--job", str(self.a5_job)], "--paper", "A4"))
        self.assertEqual(str(job.sheet.paper).upper(), "A4")
        self.assertEqual(job.content.columns, 2, "the columns were not mentioned")

    def test_zero_is_a_value_when_it_is_typed(self):
        """``--columns 0`` (the style's own column count) must not read as "no flag"."""
        for base in BASES:
            with self.subTest(base=base):
                job = self.job(base, "--columns", "0", "--set", "content.columns=3")
                self.assertEqual(job.content.columns, 0)

    def test_orientation_renderer_style_and_a_css_variable_follow_the_same_rule(self):
        stored = self.a5_job_recipe()
        style_id = stored.css.style_id or "a4-1sheet"
        other = "a4-2seiten" if style_id != "a4-2seiten" else "a4-1sheet"
        for base in BASES:
            with self.subTest(base=base):
                job = self.job(base, "--orientation", "portrait", "--renderer", "chromium",
                               "--style", other, "--css-var", "ink=#123456")
                self.assertEqual(job.sheet.orientation, "portrait")
                self.assertEqual(job.renderer, "chromium")
                self.assertEqual(job.css.style_id, other)
                self.assertEqual(job.style_id, other, "both places the style id lives")
                self.assertEqual(job.content.variables.get("--mdp-ink"), "#123456")

    def test_the_css_variable_does_not_erase_the_values_already_stored(self):
        job = job_from_args(self.parse("defaults", *["--job", str(self.a5_job)],
                                      "--css-var", "rule=#00ff00"))
        self.assertEqual(job.content.variables.get("--mdp-ink"), "#aa0000",
                         "the stored variable survives an unrelated --css-var")
        self.assertEqual(job.content.variables.get("--mdp-rule"), "#00ff00")

    # ------------------------------------------------------------- one base, once
    def test_a_scoped_preset_overlays_a_job_file(self):
        job = job_from_args(self.parse("defaults", "--imposition", "a7-booklet-a4",
                                       "--job", str(self.a5_job)))
        self.assertEqual(str(job.sheet.paper).upper(), "A4")
        self.assertEqual(job.mode, "booklet")
        self.assertEqual(job.content.columns, 2)
        self.assertEqual(job.renderer, "weasyprint")

    def test_the_job_and_preset_precedence_is_documented(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), self.assertRaises(SystemExit):
            cli.build_parser().parse_args(["build", "--help"])
        help_text = buffer.getvalue()
        self.assertIn("--job", help_text)
        self.assertIn("before applying preset", help_text)

    def test_style_modules_overlay_style_and_explicit_settings_win(self):
        job = self.job("preset", "--format-preset", "a4-3column",
                       "--style-module", "Compact tables", "--style-module", "Ruled tables",
                       "--set", "content.table_banding=accent")
        self.assertEqual(job.mode, "booklet")
        self.assertEqual(job.content.columns, 3)
        self.assertEqual(job.content.table_scale, 0.9)
        self.assertEqual(job.content.table_rules, "all")
        self.assertEqual(job.content.table_banding, "accent")

    def test_the_positional_inputs_still_replace_the_stored_ones(self):
        for base in BASES:
            with self.subTest(base=base):
                job = self.job(base)
                self.assertEqual(job.inputs, ["example.md"])
        # …but a job file replayed with no positional keeps its own inputs
        recipe = self.a5_job_recipe()
        recipe.inputs = ["from-the-job.md"]
        path = self.save(recipe, "inputs.job.json")
        args = cli.build_parser().parse_args(["build", "--job", str(path)])
        self.assertEqual(job_from_args(args).inputs, ["from-the-job.md"])

    # ------------------------------------------------------- plan, save, reload
    def test_the_plan_and_a_reloaded_job_agree_with_the_flag(self):
        """What the plan says, what the page will be, and what the saved job remembers."""
        style = get_style(None)
        for base in BASES:
            with self.subTest(base=base):
                job = self.job(base, "--paper", "a5", "--columns", "3",
                               "--set", "content.columns=2")
                geom = geometry.resolve(job, style)
                self.assertAlmostEqual(min(geom.sheet_w_mm, geom.sheet_h_mm), 148.0, delta=0.5)
                self.assertAlmostEqual(max(geom.sheet_w_mm, geom.sheet_h_mm), 210.0, delta=0.5)
                info = planinfo.plan_dict(job, style, geom, 4, pages_source="a test")
                self.assertEqual(info["trim_mm"],
                                 [round(geom.sheet_w_mm, 1), round(geom.sheet_h_mm, 1)])
                saved = self.save(job, f"{base}.saved.job.json")
                again = Job.load(saved)
                self.assertEqual(again.content.columns, 3, "the flag survives a save/load")
                self.assertEqual(str(again.sheet.paper).upper(), "A5")

    # ----------------------------------------------------------- the one table
    def test_every_build_flag_is_in_the_conversion_table(self):
        """A new flag must not be silently ignored on a preset: it needs an OVERRIDES entry."""
        parser = cli.build_parser()
        subparsers = [action for action in parser._actions
                      if isinstance(action, argparse._SubParsersAction)]
        self.assertEqual(len(subparsers), 1)
        build = subparsers[0].choices["build"]
        dests = {action.dest for action in build._actions
                 if action.dest not in (argparse.SUPPRESS, "help")}
        unmapped = dests - NOT_A_SETTING - HANDLED_ELSEWHERE - set(OVERRIDES)
        self.assertEqual(sorted(unmapped), [],
                         "these build flags have no entry in cli_support.OVERRIDES")
        stale = set(OVERRIDES) - dests
        self.assertEqual(sorted(stale), [], "OVERRIDES entries that are not flags any more")

    def test_the_parser_records_presence_rather_than_comparing_to_defaults(self):
        args = self.parse("defaults", "--columns", "0", "--paper=a5", "--single-sided",
                          "--css-var", "ink=#000", "--no-hyphenate")
        for dest in ("columns", "paper", "duplex", "css_var", "hyphenate"):
            self.assertTrue(supplied(args, dest), dest)
        for dest in ("style", "orientation", "renderer", "toc"):
            self.assertFalse(supplied(args, dest), dest)
        # `--single-sided` writes the `duplex` dest, and `--no-hyphenate` writes `hyphenate`:
        # a presence record keyed on the dest catches both without a second flags table.
        self.assertFalse(args.duplex)
        self.assertFalse(args.hyphenate)
        # `--set` is not a flag: it must not mark the settings it names as supplied
        self.assertFalse(supplied(self.parse("defaults", "--set", "content.columns=2"),
                                  "columns"))


if __name__ == "__main__":
    unittest.main()
