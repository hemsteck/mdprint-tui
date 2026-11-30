"""Cache keys must be stable across processes.

Python salts the hash of str/bytes per process (PYTHONHASHSEED), so the old
``abs(hash(...))`` cache keys changed on every start: the style-sample, preview and
page-count caches never hit across runs and only ever grew.  A single-process test
cannot catch that, so this one spawns a second interpreter.
"""
from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class StableKeyTest(unittest.TestCase):
    def test_digest_is_deterministic_and_sized(self):
        from mdprint.keys import stable_digest, stable_key
        self.assertEqual(stable_digest("a", 1, 2.5), stable_digest("a", 1, 2.5))
        self.assertNotEqual(stable_digest("a"), stable_digest("b"))
        self.assertEqual(len(stable_digest("x", digits=8)), 8)
        self.assertEqual(len(stable_digest("x")), 10)
        self.assertEqual(stable_key("x"), stable_key("x"))
        self.assertNotEqual(stable_key("x"), stable_key("y"))

    def test_swatch_key_is_equal_across_processes(self):
        code = (
            "import sys; sys.path.insert(0, %r)\n"
            "from mdprint import presets, swatch\n"
            "print(swatch.swatch_key(presets.default_job(), '09-swiss-minimal'))\n"
        ) % str(ROOT)
        env = dict(os.environ, PYTHONHASHSEED="random")
        runs = []
        for _ in range(2):
            proc = subprocess.run([sys.executable, "-c", code], capture_output=True,
                                  text=True, env=env, timeout=180)
            self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
            runs.append(proc.stdout.strip())
        self.assertTrue(runs[0], "no key printed")
        self.assertEqual(runs[0], runs[1],
                         f"the cache key changed between processes: {runs}")

    def test_swatch_key_still_varies_with_the_settings(self):
        from mdprint import presets, swatch
        job = presets.default_job()
        base = swatch.swatch_key(job, "t-plain")
        job.sheet.paper = "A5"
        self.assertNotEqual(base, swatch.swatch_key(job, "t-plain"))


if __name__ == "__main__":
    unittest.main()
