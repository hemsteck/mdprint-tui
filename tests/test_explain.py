"""`mdprint explain <key>`: the value in force, the layer behind it, the styles, the front ends.

The value and its source come from `cssbuild.css_variables`, so these tests pin that the
command tells the truth for the three interesting cases — a preset sets a value, a style
alone sets one, and nobody sets one — and that a virtual key admits it has no single source.
"""
from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint.cli import main  # noqa: E402


def run_cli(*argv: str) -> tuple[int, str]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = main(list(argv))
    return code, buffer.getvalue()


class ExplainTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = {key: os.environ.get(key) for key in ("MDPRINT_PRESETS", "MDPRINT_LOCKS")}
        os.environ["MDPRINT_PRESETS"] = str(Path(self._tmp.name) / "presets.json")
        os.environ["MDPRINT_LOCKS"] = str(Path(self._tmp.name) / "locks.json")

    def tearDown(self):
        for key, old in self._old.items():
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old
        self._tmp.cleanup()

    # ---- the three layers -------------------------------------------------------------
    def test_a_preset_that_sets_the_value_is_named_as_the_layer(self):
        code, out = run_cli("explain", "content.columns", "--preset", "a7-booklet-a4")
        self.assertEqual(code, 0, out)
        self.assertIn("value in force   2", out)
        self.assertIn("decided by       preset a7-booklet-a4", out)
        self.assertIn("--mdp-columns", out)

    def test_a_value_only_a_style_sets_names_the_style(self):
        # --mdp-leading is declared by every catalogue style and no job/preset sets `leading`
        code, out = run_cli("explain", "content.leading")
        self.assertEqual(code, 0, out)
        self.assertIn("decided by       the style (", out)

    def test_a_value_nobody_sets_names_the_base_default(self):
        # no style declares --mdp-widows and the job leaves `widows` empty
        code, out = run_cli("explain", "content.widows")
        self.assertEqual(code, 0, out)
        self.assertIn("value in force   3", out)
        self.assertIn("decided by       the base default (00_base.css)", out)

    # ---- the catalogue ----------------------------------------------------------------
    def test_every_other_style_is_shown(self):
        code, out = run_cli("explain", "content.columns")
        self.assertEqual(code, 0, out)
        self.assertIn("what each catalogue style would give", out)
        self.assertIn("01-ieee-compact", out)
        self.assertIn("06-gazette-four", out)
        self.assertIn("← current", out)

    def test_it_names_the_front_ends_that_expose_the_setting(self):
        code, out = run_cli("explain", "content.columns")
        self.assertEqual(code, 0, out)
        self.assertIn("--set content.columns=", out)
        self.assertIn("serve", out)
        self.assertIn("TUI", out)
        self.assertIn("GUI", out)

    # ---- honesty ----------------------------------------------------------------------
    def test_a_virtual_key_admits_it_has_no_single_source(self):
        code, out = run_cli("explain", "content.scale_mode")
        self.assertEqual(code, 0, out)
        self.assertIn("no single source", out)

    def test_an_unknown_key_says_so_and_suggests_a_near_miss(self):
        code, out = run_cli("explain", "content.columnz")
        self.assertEqual(code, 2)
        self.assertIn("no such setting", out)
        self.assertIn("content.columns", out)


if __name__ == "__main__":
    unittest.main()
