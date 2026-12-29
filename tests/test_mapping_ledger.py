"""Mapping ledger integrity and new-command coverage for the consolidated suite."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "tests" / "BASELINE-TEST-MAP.json"


class MappingLedgerTest(unittest.TestCase):
    def _ledger(self) -> dict:
        return json.loads(LEDGER.read_text(encoding="utf-8"))

    def test_every_baseline_test_is_mapped_to_a_suite(self):
        data = self._ledger()
        mapping = data["mapping"]
        self.assertEqual(data["baseline_tag"], "pre-renewal-2026-12-29")
        self.assertGreaterEqual(data["baseline_discovered"], 1481)
        self.assertEqual(data["mapped_total"], len(mapping))
        self.assertEqual(data["suite_modules"], 26)
        self.assertEqual(data["old_modules"], 138)
        self.assertEqual(data["new_tests_since_baseline"], 28)
        self.assertEqual(len(set(mapping.values())), len(mapping))
        for old, new in mapping.items():
            self.assertTrue(old.startswith("tests.test_"), old)
            self.assertTrue(new.startswith("tests.test_"), new)
            stem = new.split(".")[1]
            path = ROOT / "tests" / f"{stem}.py"
            self.assertTrue(path.is_file(), stem)
            method = new.rsplit(".", 1)[1]
            self.assertIn(f"def {method}", path.read_text(encoding="utf-8"))

    def test_mapping_targets_are_discovered_by_unittest(self):
        from tests.suite_helpers import walk_tests

        suite = unittest.defaultTestLoader.discover("tests", pattern="test_*_suite.py")
        discovered = {"tests." + test.id() for test in walk_tests(suite)}
        mapping = self._ledger()["mapping"]
        missing = sorted(set(mapping.values()) - discovered)
        self.assertEqual(missing, [])
        self.assertEqual(len(discovered), 1521)

    def test_new_command_behaviours_are_covered(self):
        mapping = self._ledger()["mapping"]
        for module in ("test_tidy", "test_health_find", "test_samples", "test_docs_command"):
            targets = [v for k, v in mapping.items() if k.startswith(f"tests.{module}.")]
            self.assertTrue(targets, module)
            self.assertTrue(all("_suite." in target for target in targets))

    def test_suite_line_and_module_budget(self):
        suites = sorted((ROOT / "tests").glob("test_*_suite.py"))
        self.assertLessEqual(len(suites), 70)
        lines = sum(len(p.read_text(encoding="utf-8").splitlines()) for p in suites)
        self.assertLessEqual(lines, 18000)
        self.assertLessEqual(len(list((ROOT / "tests").glob("test_*.py"))), 70)


if __name__ == "__main__":
    unittest.main()
