"""Tests for the net-new `mdprint health` and `mdprint find` commands."""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mdprint import find, health
from mdprint.spec import Job


class HealthTest(unittest.TestCase):
    def _report(self):
        return {
            "mdprint": "1.33.0", "python": "3.14.9", "schema_version": 3, "frozen": False,
            "renderers": {"browser": "msedge.exe", "weasyprint": True, "styles": 16,
                          "folds": True, "vivliostyle": True},
            "cache": {"mb": 10.0, "files": 3, "kinds": ["other", "profile"]},
            "audit": {"ok": True, "failures": []},
        }

    def test_build_health_shape_and_checks(self):
        report = health.build_health(report=self._report())
        self.assertEqual(report["health_version"], 1)
        ids = [c["id"] for c in report["checks"]]
        for expected in ("renderer", "fonts", "settings_store", "audit", "cache", "styles"):
            self.assertIn(expected, ids)
        self.assertTrue(all(c["status"] in {"ok", "warn", "fail", "unknown"}
                            for c in report["checks"]))
        self.assertEqual(report["ok"],
                         not any(c["status"] == "fail" for c in report["checks"]))
        self.assertTrue(json.dumps(report))
        text = health.format_health(report)
        self.assertIn("mdprint health", text)
        self.assertIn("renderer", text)
        self.assertIn("checks:", "checks:")

    def test_renderer_audit_and_cache_checks_follow_probe_data(self):
        report = self._report()
        report["renderers"]["browser"] = None
        report["renderers"]["weasyprint"] = False
        report["audit"] = {"ok": False, "failures": ["broken thing"]}
        report["cache"] = {"mb": 400.0, "files": 10, "kinds": ["profile"]}
        result = health.build_health(report=report)
        by_id = {c["id"]: c for c in result["checks"]}
        self.assertEqual(by_id["renderer"]["status"], "fail")
        self.assertEqual(by_id["audit"]["status"], "fail")
        self.assertIn("broken thing", by_id["audit"]["summary"])
        self.assertEqual(by_id["cache"]["status"], "warn")
        self.assertFalse(result["ok"])
        self.assertEqual(health.exit_code(result), 1)
        self.assertEqual(health.exit_code({"ok": True, "checks": [{"status": "warn"}]}, strict=True), 1)
        self.assertEqual(health.exit_code({"ok": True, "checks": [{"status": "warn"}]}, strict=False), 0)

    def test_job_check_reports_ok_bad_and_missing_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.job.json"
            Job().save(path)
            result = health.build_health(job_path=path, report=self._report())
            check = next(c for c in result["checks"] if c["id"] == "job")
            self.assertEqual(check["status"], "ok")
            self.assertIsNotNone(result["job"])
            bad = Path(tmp) / "bad.job.json"
            bad.write_text("{not json", encoding="utf-8")
            result = health.build_health(job_path=bad, report=self._report())
            check = next(c for c in result["checks"] if c["id"] == "job")
            self.assertEqual(check["status"], "fail")
            self.assertFalse(result["ok"])

    def test_cli_health_json_and_text(self):
        from mdprint.cli import main
        fake = health.build_health(report=self._report())
        buffer = io.StringIO()
        with patch.object(health, "build_health", return_value=fake):
            with contextlib.redirect_stdout(buffer):
                code = main(["health", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(buffer.getvalue())
        self.assertEqual(data["health_version"], 1)
        self.assertEqual({c["id"] for c in data["checks"]} >= {"renderer", "audit"}, True)
        buffer = io.StringIO()
        with patch.object(health, "build_health", return_value=fake):
            with contextlib.redirect_stdout(buffer):
                code = main(["health"])
        self.assertEqual(code, 0)
        self.assertIn("mdprint health", buffer.getvalue())


class FindTest(unittest.TestCase):
    def test_find_across_all_kinds(self):
        commands = find.find("build", kind="command", limit=5)
        self.assertIn("build", [r["id"] for r in commands["results"]])
        self.assertTrue(all(r["kind"] == "command" for r in commands["results"]))

        settings = find.find("paper", kind="setting", limit=20)
        self.assertTrue(settings["results"])
        self.assertTrue(any(r["id"] == "sheet.paper" for r in settings["results"]))
        self.assertTrue(all(r["kind"] == "setting" for r in settings["results"]))

        styles = find.find("swiss", kind="style", limit=20)
        self.assertTrue(styles["results"])
        self.assertTrue(all(r["kind"] == "style" for r in styles["results"]))

        presets = find.find("compact tables", kind="preset", limit=20)
        self.assertTrue(presets["results"])
        self.assertTrue(all(r["kind"] == "preset" for r in presets["results"]))

        docs = find.find("booklet", kind="doc", limit=20)
        self.assertTrue(docs["results"])
        self.assertTrue(all(r["kind"] == "doc" for r in docs["results"]))
        self.assertTrue(all(r["line"] >= 1 and r["path"] for r in docs["results"]))

    def test_find_limit_ranking_and_empty_query(self):
        result = find.find("table", limit=5)
        self.assertLessEqual(result["count"], 5)
        scores = [r["score"] for r in result["results"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        exact = find.find("sheet.paper", kind="setting")
        self.assertEqual(exact["results"][0]["id"], "sheet.paper")
        self.assertGreaterEqual(exact["results"][0]["score"], 100)
        self.assertEqual(find.find("   ")["count"], 0)
        self.assertEqual(find.find("no-such-mdprint-label-xyz", kind="all")["count"], 0)

    def test_cli_find_text_json_and_empty_error(self):
        from mdprint.cli import main
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["find", "paper", "--kind", "setting", "--limit", "3", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(buffer.getvalue())
        self.assertEqual(data["find_version"], 1)
        self.assertLessEqual(data["count"], 3)
        self.assertTrue(all(r["kind"] == "setting" for r in data["results"]))
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["find", "paper", "--kind", "setting", "--limit", "3"])
        self.assertEqual(code, 0)
        self.assertIn('mdprint find "paper"', buffer.getvalue())
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["find", ""])
        self.assertEqual(code, 2)
        self.assertIn("non-empty", buffer.getvalue())

    def test_health_and_find_are_qt_free(self):
        code = ("import sys, mdprint.health, mdprint.find; "
                "print(any(m == 'PySide6' or m.startswith('PySide6.') for m in sys.modules))")
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                                timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "False")


if __name__ == "__main__":
    unittest.main()
