"""Speed-tier helpers: the load gate must actually gate on modern Windows.

`wmic` no longer ships with current Windows builds, so a probe that only asked
wmic returned None and the timing tests never skipped under load — they failed
instead.  The helper must fall back to PowerShell's CIM query.
"""
from __future__ import annotations

import os
import unittest
from unittest import mock

import tests.speed as speed


class CpuLoadTest(unittest.TestCase):
    @mock.patch("tests.speed.subprocess.run")
    def test_wmic_result_wins_when_available(self, run):
        run.return_value.stdout = "LoadPercentage\n  42\n"
        self.assertEqual(speed._cpu_load(), 42.0)

    @mock.patch("tests.speed.subprocess.run")
    def test_powershell_fallback_when_wmic_is_gone(self, run):
        # wmic missing (FileNotFoundError) → fall back to the CIM query
        def side_effect(cmd, **kw):
            if cmd[0] == "wmic":
                raise FileNotFoundError(cmd[0])
            run.called_with_ps = True
            return mock.Mock(stdout="79")

        run.side_effect = side_effect
        self.assertEqual(speed._cpu_load(), 79.0)
        self.assertTrue(getattr(run, "called_with_ps", False),
                        "the PowerShell fallback must have been tried")

    @mock.patch("tests.speed.subprocess.run")
    def test_load_over_the_threshold_counts_as_heavy(self, run):
        run.return_value.stdout = "80"
        self.assertTrue(speed._heavy(threshold=65.0))

    @mock.patch("tests.speed.subprocess.run")
    def test_unknown_load_is_not_heavy(self, run):
        run.return_value.stdout = ""     # no numbers → None → never "heavy"
        self.assertFalse(speed._heavy())

    def test_needs_idle_skips_under_load(self):
        old = os.environ.pop("MDPRINT_ALWAYS_TIMING", None)
        try:
            with mock.patch("tests.speed._heavy", return_value=True):
                deco = speed.needs_idle()
                fn = deco(lambda: None)
        finally:
            if old is not None:
                os.environ["MDPRINT_ALWAYS_TIMING"] = old
        self.assertTrue(hasattr(fn, "__unittest_skip__"),
                        "a loaded machine must skip the timing test")


if __name__ == "__main__":
    unittest.main()
