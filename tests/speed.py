"""Speed tiers: which tests measure time, and which are too expensive to run by default.

A timing test must be *visible*.  `needs_idle` used to skip its test at import time when
the CPU load was above 65 %, which meant the test simply vanished from the run: the
collected total changed with the machine's mood, and a skip in a summary line is
indistinguishable from a pass.  The two tests that carried it are safe without a gate —
one asserts against a budget calibrated at test time against a fixed workload
(`tests.test_gui._machine_factor`), the other waits up to 120 s for a real build — so
under load they fail visibly, which is the honest outcome, instead of disappearing.
"""
from __future__ import annotations

import os
import unittest


def needs_idle():
    """Mark a test as timing-sensitive.  The test still always runs.

    Kept as a decorator so the call sites say *why* the test is careful about time; it no
    longer consults the machine.  Do not reintroduce an import-time load gate here: a test
    that skips itself because the box is busy is a test that cannot report a regression on
    a busy box (see the module docstring).
    """
    return lambda fn: fn


def slow():
    """Opt-in for a test that is right but expensive (it renders a long document for real).

    Run them with MDPRINT_SLOW_TESTS=1.  The point is to keep them *runnable* rather than to
    delete them: a stub renderer proves the wiring, but only a real one proves the wiring
    produces a spread — and the fast counterpart of this pair asserts exactly the stubbed
    half, so the suite still catches a regression in the common case.
    """
    if os.environ.get("MDPRINT_SLOW_TESTS"):
        return lambda fn: fn
    return unittest.skip("slow: set MDPRINT_SLOW_TESTS=1 to run (renders a long document)")
