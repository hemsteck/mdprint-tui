"""`mdprint preset diff` — which settings two presets disagree about.

Every case the feature has to answer: two built-ins, a built-in against a custom one, an
unknown name (the near-miss message, not a traceback), and the JSON shape.  The user preset
file is redirected with MDPRINT_PRESETS so no test touches the real store.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from mdprint import presets
from mdprint.cli import main


def run_cli(*argv: str) -> tuple[int, str]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = main(list(argv))
    return code, buffer.getvalue()


class PresetDiffTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.environ.get("MDPRINT_PRESETS")
        os.environ["MDPRINT_PRESETS"] = str(Path(self._tmp.name) / "presets.json")

    def tearDown(self):
        if self._old is None:
            os.environ.pop("MDPRINT_PRESETS", None)
        else:
            os.environ["MDPRINT_PRESETS"] = self._old
        self._tmp.cleanup()

    def test_two_builtins_show_both_values(self):
        code, out = run_cli("preset", "diff", "a7-booklet-a4", "zine-a4")
        self.assertEqual(code, 0)
        self.assertIn("sheet.pages_per_sheet", out)
        self.assertIn("16", out)
        self.assertIn("vs", out)
        # a real disagreement is named, and the presets' kinds are labelled
        self.assertIn("print set-up", out)

    def test_builtin_against_a_custom_preset(self):
        job = presets.default_job()
        job.content.columns = 3
        job.content.body_size_pt = 8.0
        presets.save_preset("mine", job, "format")
        code, out = run_cli("preset", "diff", "a4-2column", "mine")
        self.assertEqual(code, 0)
        self.assertIn("content.columns", out)
        self.assertIn("own", out)               # the custom preset is marked as your own

    def test_identical_presets_disagree_about_nothing(self):
        code, out = run_cli("preset", "diff", "a4-2column", "a4-2column")
        self.assertEqual(code, 0)
        self.assertIn("no setting differs", out)

    def test_unknown_preset_gets_a_near_miss_not_a_traceback(self):
        code, out = run_cli("preset", "diff", "a7-booklet", "zine-a4")
        self.assertEqual(code, 2)
        self.assertIn("no such preset: a7-booklet", out)
        self.assertIn("did you mean", out)
        self.assertIn("a7-booklet-a4", out)

    def test_json_shape(self):
        code, out = run_cli("preset", "diff", "a4-2column", "a4-3column", "--json")
        self.assertEqual(code, 0)
        blob = json.loads(out)
        self.assertEqual(blob["a"], "a4-2column")
        self.assertEqual(blob["b"], "a4-3column")
        self.assertEqual(blob["kinds"], ["format", "format"])
        keys = {d["key"] for d in blob["differences"]}
        self.assertIn("content.columns", keys)
        self.assertIn("content.body_size_pt", keys)
        columns = next(d for d in blob["differences"] if d["key"] == "content.columns")
        self.assertEqual((columns["a"], columns["b"]), ("2", "3"))

    def test_driven_off_the_field_table(self):
        """Every difference names a key the field table knows — no second list."""
        from mdprint import fields as F
        code, out = run_cli("preset", "diff", "a7-booklet-a4", "zine-a4", "--json")
        self.assertEqual(code, 0)
        for item in json.loads(out)["differences"]:
            self.assertIn(item["key"], F.FIELDS_BY_KEY)

    def test_preset_without_a_subcommand_is_a_clear_error(self):
        code, out = run_cli("preset")
        self.assertEqual(code, 2)
        self.assertIn("needs a subcommand", out)


if __name__ == "__main__":
    unittest.main()
