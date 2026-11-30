"""Speed-tier helpers: timing-sensitive tests skip when the host is too loaded.

The full suite shares the machine with other renders (and the user's own browsers) and
can take 12-20 min; a timing test that passes at 0.6 s when idle fails a 1.5 s budget at
82 % CPU.  These tests are the *tier*, not a code change: under load they skip instead
of failing, and the budgets themselves are never loosened.
"""
from __future__ import annotations

import os
import subprocess
import unittest


def _cpu_load() -> float | None:
    """Current CPU busy percent (portable: wmic / loadavg), or None when unknown."""
    if os.name == "nt":
        for cmd in (("wmic", "cpu", "get", "loadpercentage"),
                    ("powershell", "-NoProfile", "-Command",
                     "(Get-CimInstance Win32_Processor).LoadPercentage")):
            try:
                out = subprocess.run(cmd, capture_output=True, text=True,
                                     timeout=8).stdout
                values = [int(tok) for line in out.splitlines() for tok in line.split()
                          if tok.strip().isdigit()]
                if values:
                    return float(max(values))
            except Exception:
                continue
        return None
    try:
        with open("/proc/loadavg", encoding="utf-8") as f:
            load = float(f.read().split()[0])
        return round(load / max(1, os.cpu_count() or 1) * 100.0, 1)
    except OSError:
        return None


def _heavy(threshold: float = 65.0) -> bool:
    return bool(_cpu_load() is not None and _cpu_load() > threshold)


def needs_idle():
    """Skip a timing-sensitive test when the machine is too loaded to trust it.

    The decision is made at import time.  MDPRINT_ALWAYS_TIMING=1 forces the tests to
    run anyway (used when you want them regardless, e.g. on an idle runner).
    """
    skip = not os.environ.get("MDPRINT_ALWAYS_TIMING") and _heavy()

    def decorator(fn):
        if skip:
            return unittest.skip(f"system too loaded to time ({_cpu_load() or 0}% CPU)")(fn)
        return fn

    return decorator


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
