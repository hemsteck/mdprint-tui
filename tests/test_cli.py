"""CLI tests: default job (A4, one page), preset listing and preset management."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from mdprint import presets, render
from mdprint.cli import main

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def render_ok() -> bool:
    return render.find_browser() is not None


def run_cli(*argv: str) -> tuple[int, str]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = main(list(argv))
    return code, buffer.getvalue()


class LaunchTest(unittest.TestCase):
    def desktop(self):
        run = mock.Mock(return_value=0)
        desktop = mock.patch.dict(sys.modules, {"mdprint.qt_gui.app": SimpleNamespace(run=run)})
        platform = mock.patch.dict(os.environ, QT_QPA_PLATFORM="offscreen")
        for context in (desktop, platform):
            context.start()
            self.addCleanup(context.stop)
        return run

    def test_bare_launch_opens_the_desktop(self):
        run = self.desktop()
        self.assertEqual(main([]), 0)
        run.assert_called_once_with(inputs=[], job_path=None, style_dir=None, theme_name=None)

    def test_explicit_launch_passes_the_document_and_options(self):
        run = self.desktop()
        for command in ("gui", "gui-qt"):
            self.assertEqual(main([command, "note.md", "--job", "job.json",
                                   "--theme", "dark", "--style-dir", "styles"]), 0)
        expected = mock.call(inputs=["note.md"], job_path="job.json", style_dir="styles", theme_name="dark")
        self.assertEqual(run.call_args_list, [expected, expected])

    def test_no_display_gives_actionable_help(self):
        with mock.patch.object(sys, "platform", "linux"), mock.patch.dict(os.environ, {}, clear=True):
            code, message = run_cli()
        self.assertEqual(code, 1)
        self.assertIn("no display", message)
        self.assertIn("mdprint --help", message)

    def test_automation_never_opens_a_window(self):
        run = self.desktop()
        for command in (("--version",), ("plan", "note.md"), ("settings",)):
            self.assertEqual(run_cli(*command)[0], 0)
        run.assert_not_called()


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.environ.get("MDPRINT_PRESETS")
        self._old_locks = os.environ.get("MDPRINT_LOCKS")
        os.environ["MDPRINT_PRESETS"] = str(Path(self._tmp.name) / "presets.json")
        os.environ["MDPRINT_LOCKS"] = str(Path(self._tmp.name) / "locks.json")

    def tearDown(self):
        for key, old in (("MDPRINT_PRESETS", self._old),
                         ("MDPRINT_LOCKS", self._old_locks)):
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old
        self._tmp.cleanup()

    # ------------------------------------------------------------------ defaults
    def test_default_build_targets_a4_single_page(self):
        code, out = run_cli("plan", "example.md")
        self.assertEqual(code, 0)
        self.assertIn("A4", out)
        self.assertIn("210.0", out)
        self.assertIn("pages", out)

    def test_imposition_flag_supplies_layout(self):
        code, out = run_cli("plan", "example.md", "--imposition", "a7-booklet-a4")
        self.assertEqual(code, 0)
        self.assertIn("booklet", out)
        self.assertIn("74.25", out)           # A7 width in mm

    def test_preset_flag_with_override(self):
        code, out = run_cli("plan", "example.md", "--imposition", "a4-1sheet",
                            "--columns", "3")
        self.assertEqual(code, 0)
        self.assertIn("3 columns", out)

    # ------------------------------------------------------------------ listing
    def test_presets_listing_marks_builtins(self):
        code, out = run_cli("presets")
        self.assertEqual(code, 0)
        self.assertIn("a4-1sheet", out)
        self.assertIn("built-in", out)
        self.assertIn("Preset file", out)

    def test_presets_json_round_trips(self):
        code, out = run_cli("presets", "--json")
        self.assertEqual(code, 0)
        blob = json.loads(out)
        self.assertIn("a4-1sheet", blob)
        self.assertNotIn("inputs", blob["a4-1sheet"])
        self.assertEqual(blob["a4-1sheet"]["sheet"]["paper"], "A4")

    # ------------------------------------------------------------------ management
    def test_preset_save_from_options(self):
        code, out = run_cli("preset-save", "cli-preset", "--kind", "style", "--columns", "3",
                            "--paper", "A5", "--body-size", "8.5")
        self.assertEqual(code, 0)
        self.assertIn("cli-preset", out)
        saved = presets.get_preset("cli-preset")
        self.assertEqual(saved.content.columns, 3)
        self.assertEqual(saved.content.body_size_pt, 8.5)
        self.assertEqual(saved.sheet.paper, "A4")
        self.assertEqual(saved.inputs, [])

    def test_guides_overlay_flag_reaches_the_job(self):
        code, out = run_cli("preset-save", "overlay-probe", "--kind", "imposition", "--guides-overlay")
        self.assertEqual(code, 0)
        self.assertEqual(presets.get_preset("overlay-probe").sheet.guides_overlay,
                         "area+columns+cells", "no value -> the useful default level")
        code, out = run_cli("preset-save", "overlay-all", "--kind", "imposition", "--guides-overlay", "all")
        self.assertEqual(code, 0)
        self.assertEqual(presets.get_preset("overlay-all").sheet.guides_overlay, "all")
        code, out = run_cli("preset-save", "overlay-area", "--kind", "imposition", "--guides-overlay", "area")
        self.assertEqual(code, 0)
        self.assertEqual(presets.get_preset("overlay-area").sheet.guides_overlay, "area")
        code, out = run_cli("preset-save", "plain-probe", "--kind", "imposition")
        self.assertEqual(code, 0)
        self.assertEqual(presets.get_preset("plain-probe").sheet.guides_overlay, "off")

    def test_preset_delete_and_protection(self):
        run_cli("preset-save", "cli-preset", "--kind", "style")
        code, out = run_cli("preset-delete", "cli-preset")
        self.assertEqual(code, 0)
        self.assertNotIn("cli-preset", presets.user_presets())
        code, out = run_cli("preset-delete", "a4-1sheet")
        self.assertEqual(code, 1, "built-ins must not be deletable")
        self.assertIn("built-in preset", out)

    def test_preset_export_and_import(self):
        run_cli("preset-save", "tour", "--kind", "style", "--columns", "2")
        share = Path(self._tmp.name) / "share.json"
        code, out = run_cli("preset-export", str(share))
        self.assertEqual(code, 0)
        self.assertTrue(share.is_file())
        presets.delete_preset("tour")
        code, out = run_cli("preset-import", str(share))
        self.assertEqual(code, 0)
        self.assertEqual(presets.get_preset("tour").content.columns, 2)

    def test_preset_export_selection(self):
        run_cli("preset-save", "eins", "--kind", "style", "--columns", "1")
        run_cli("preset-save", "zwei", "--kind", "style", "--columns", "2")
        share = Path(self._tmp.name) / "one.json"
        run_cli("preset-export", str(share), "--name", "zwei")
        blob = json.loads(share.read_text(encoding="utf-8"))
        self.assertEqual(list(blob["presets"]), ["zwei"])

    def test_styles_command_still_works(self):
        code, out = run_cli("styles")
        self.assertEqual(code, 0)
        self.assertGreater(len(out.splitlines()), 5)

    # ------------------------------------------------------------------ locks
    def test_locks_list_lock_unlock_clear(self):
        code, out = run_cli("locks")
        self.assertEqual(code, 0)
        self.assertIn("none", out)
        code, out = run_cli("locks", "--lock", "content.columns")
        self.assertEqual(code, 0)
        self.assertIn("content.columns", out)
        self.assertEqual(presets.load_locks(), {"content.columns"})
        code, out = run_cli("locks", "--lock", "sheet.paper", "--unlock", "content.columns")
        self.assertEqual(code, 0)
        self.assertEqual(presets.load_locks(), {"sheet.paper"})
        code, out = run_cli("locks", "--clear")
        self.assertEqual(code, 0)
        self.assertEqual(presets.load_locks(), set())

    def test_locks_rejects_unknown_field(self):
        code, out = run_cli("locks", "--lock", "gibts.nicht")
        self.assertEqual(code, 2)
        self.assertIn("unknown field", out)
        self.assertEqual(presets.load_locks(), set())

    @unittest.skipUnless(render_ok(), "no Chromium/Edge for rendering")
    def test_swatch_command_renders(self):
        out_dir = Path(self._tmp.name) / "sw"
        code, out = run_cli("swatch", "--style", "t-plain",
                            "--style-dir", str(FIXTURES / "styles"), "--out", str(out_dir))
        self.assertEqual(code, 0, out)
        pngs = list(out_dir.glob("swatch_*.png"))
        self.assertEqual(len(pngs), 1, out)
        self.assertIn("Style samples", out)
        # second run reuses the cache (no new file, no new render time line)
        code, out2 = run_cli("swatch", "--style", "t-plain",
                             "--style-dir", str(FIXTURES / "styles"), "--out", str(out_dir))
        self.assertEqual(code, 0)
        self.assertEqual(len(list(out_dir.glob("swatch_*.png"))), 1)

    def test_swatch_reports_unknown_style(self):
        code, out = run_cli("swatch", "--style", "gibtsnicht",
                            "--style-dir", str(FIXTURES / "styles"),
                            "--out", str(Path(self._tmp.name) / "sw2"))
        self.assertEqual(code, 2)
        self.assertIn("no matching style", out)


class SetLayerTest(unittest.TestCase):
    """`--set` must still apply when a preset or a job file supplies the base.

    The documented layers are defaults < preset < job file < ``--set`` < an explicit flag.
    The preset/job branches of `job_from_args` used to return before `apply_sets` ran, so
    every ``--set`` given together with ``--imposition``/``--job`` was silently dropped.
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.environ.get("MDPRINT_PRESETS")
        self._old_locks = os.environ.get("MDPRINT_LOCKS")
        os.environ["MDPRINT_PRESETS"] = str(Path(self._tmp.name) / "presets.json")
        os.environ["MDPRINT_LOCKS"] = str(Path(self._tmp.name) / "locks.json")

    def tearDown(self):
        for key, old in (("MDPRINT_PRESETS", self._old),
                         ("MDPRINT_LOCKS", self._old_locks)):
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old
        self._tmp.cleanup()

    def plan(self, *argv: str) -> tuple[int, str]:
        return run_cli("plan", "example.md", *argv)

    def job_file(self) -> Path:
        path = Path(self._tmp.name) / "job.json"
        presets.get_preset("a4-1sheet").save(path)
        return path

    def test_set_applies_on_top_of_a_preset(self):
        code, out = self.plan("--imposition", "a4-1sheet", "--set", "content.columns=3")
        self.assertEqual(code, 0, out)
        self.assertIn("(3 columns)", out)

    def test_set_applies_on_top_of_a_job_file(self):
        code, out = self.plan("--job", str(self.job_file()), "--set", "content.columns=3")
        self.assertEqual(code, 0, out)
        self.assertIn("(3 columns)", out)

    def test_an_explicit_flag_beats_set(self):
        code, out = self.plan("--imposition", "a4-1sheet", "--set", "content.columns=3",
                              "--columns", "2")
        self.assertEqual(code, 0, out)
        self.assertIn("(2 columns)", out)

    def test_an_explicit_flag_beats_set_on_a_job_file(self):
        code, out = self.plan("--job", str(self.job_file()), "--set", "content.columns=3",
                              "--columns", "2")
        self.assertEqual(code, 0, out)
        self.assertIn("(2 columns)", out)

    def test_a_typo_still_suggests_the_near_miss_with_a_preset(self):
        with self.assertRaises(SystemExit) as caught:
            self.plan("--imposition", "a4-1sheet", "--set", "content.table_rule=cols")
        self.assertIn("content.table_rules", str(caught.exception))

    def test_a_typo_still_suggests_the_near_miss_with_a_job_file(self):
        with self.assertRaises(SystemExit) as caught:
            self.plan("--job", str(self.job_file()), "--set", "content.table_rule=cols")
        self.assertIn("content.table_rules", str(caught.exception))


class OutputContractTest(unittest.TestCase):
    """R5/R6: JSON stdout is exactly one document; a failed input is never silent."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.md = self.dir / "a.md"
        self.md.write_text("# Title\n\nSome words for the page.\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def run_split(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def common(self, *extra: str) -> list[str]:
        return ["build", str(self.md), "--style", "t-plain",
                "--style-dir", str(FIXTURES / "styles"), "--paper", "A4",
                "--mode", "pages", "--columns", "1",
                "--out", str(self.dir / "out"), *extra]

    @unittest.skipUnless(render_ok(), "no Chromium/Edge for rendering")
    def test_build_json_is_one_document(self):
        for extra in (("--json",), ("--json", "--quiet"),
                      ("--json", "--proof", "--bundle", str(self.dir / "b.zip"))):
            with self.subTest(extra=extra):
                code, out, err = self.run_split(*self.common(*extra))
                self.assertEqual(code, 0, err)
                payload = json.loads(out)          # no slicing: stdout is one JSON document
                self.assertIsInstance(payload, list)
                self.assertTrue(payload[0]["print_pdf"])
                self.assertTrue(Path(payload[0]["print_pdf"]).is_file())

    @unittest.skipUnless(render_ok(), "no Chromium/Edge for rendering")
    def test_mixed_batch_names_failed_source(self):
        missing = self.dir / "missing.md"
        argv = ["build", str(self.md), str(missing), "--style", "t-plain",
                "--style-dir", str(FIXTURES / "styles"), "--paper", "A4",
                "--mode", "pages", "--columns", "1", "--quiet", "--json",
                "--out", str(self.dir / "out2")]
        code, out, err = self.run_split(*argv)
        self.assertEqual(code, 1)
        self.assertIn("missing.md", err)
        self.assertIn("FAILED", err)
        payload = json.loads(out)
        self.assertEqual(len(payload), 2)
        ok = [p for p in payload if p["print_pdf"]]
        bad = [p for p in payload if not p["print_pdf"]]
        self.assertEqual(len(ok), 1)
        self.assertTrue(Path(ok[0]["print_pdf"]).is_file())
        self.assertIn("missing.md", bad[0]["source"])
        self.assertTrue(any("ERROR" in w for w in bad[0]["warnings"]))


if __name__ == "__main__":
    unittest.main()
