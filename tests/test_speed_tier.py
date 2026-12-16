"""Speed tier: a timed test stays visible instead of vanishing when the box is busy.

`needs_idle` used to read CPU load at import time and skip its test, so a run on a busy
machine silently held fewer tests — a skip in a summary line is indistinguishable from a
pass.  These tests pin the invariant that replaced it: the decorator never hides a test,
and desktop workflow tests are part of the collected suite.
"""
from __future__ import annotations

import unittest

from tests import speed


def _names(suite) -> set[str]:
    found: set[str] = set()
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            found |= _names(item)
        else:
            found.add(item.id())
    return found


class SpeedTierTest(unittest.TestCase):
    def test_the_decorator_never_skips_a_test(self):
        def sample():
            return "ran"

        marked = speed.needs_idle()(sample)
        self.assertIs(marked, sample, "the decorator must return the test unchanged")
        self.assertFalse(getattr(marked, "__unittest_skip__", False),
                         "a timing test must never be hidden by the machine's load")

    def test_the_desktop_workflows_are_in_the_suite(self):
        from tests import test_qt_gui

        collected = _names(unittest.defaultTestLoader.loadTestsFromModule(test_qt_gui))
        for test_id in ("tests.test_qt_gui.TestQtWorkbench.test_draft_only_opens_the_reading_pane",
                        "tests.test_qt_gui.TestQtWorkbench.test_build_scope_and_opt_in_extras"):
            self.assertIn(test_id, collected,
                          "a timing test disappeared from the collected suite")


if __name__ == "__main__":
    unittest.main()
