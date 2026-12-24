"""Redacted shareable diagnostics (M01/M12)."""
from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from mdprint import cli, diagnostics, presets
from mdprint.spec import Job


class DiagnosticsTest(unittest.TestCase):
    def test_redaction_removes_paths_home_and_terms(self):
        home = os.path.expanduser("~")
        text = (f"failed in {home}\\Documents\\secret.md and "
                "D:\\work\\project\\file.md and \\\\server\\share\\out.pdf "
                "on OfficeLaserJet")
        redacted = diagnostics.redact_text(text, extra_terms=["OfficeLaserJet"])
        self.assertNotIn(home, redacted)
        self.assertNotIn("D:\\work", redacted)
        self.assertNotIn("server\\share", redacted)
        self.assertNotIn("OfficeLaserJet", redacted)
        self.assertIn("<home>", redacted)
        self.assertIn("file.md", redacted)
        self.assertIn("out.pdf", redacted)
        self.assertIn("<redacted>", redacted)
        self.assertEqual(diagnostics.redact_text(text, redact=False), text)

    def test_report_json_round_trip_and_job_findings(self):
        job = presets.default_job()
        job.sheet.paper = "A7"
        job.content.body_size_pt = 5.0
        job.mode = "booklet"
        report = diagnostics.build_report(job, extra_terms=["OfficeLaserJet"])
        encoded = json.dumps(report)
        decoded = json.loads(encoded)
        self.assertEqual(decoded["diagnostics_version"], 1)
        self.assertEqual(decoded["schema_version"], 3)
        self.assertEqual(decoded["token_count"], 285)
        self.assertEqual(len(decoded["registry_hash"]), 64)
        self.assertIn("renderers", decoded)
        self.assertIn("job", decoded)
        self.assertTrue(any(issue["code"] for issue in decoded["job"]["issues"]))
        self.assertNotIn(os.path.expanduser("~"), encoded)
        text = diagnostics.format_report(decoded)
        self.assertIn("mdprint diagnostics", text)
        self.assertIn("audit ok", text)

    def test_cli_diagnostics_redacts_and_writes_file(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["diagnostics", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["diagnostics_version"], 1)
        self.assertNotIn("browser_path", data["renderers"])
        self.assertEqual(data["renderers"]["browser"],
                         os.path.basename(data["renderers"]["browser"]))

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "diag.json"
            job = presets.default_job()
            job.mode = "booklet"
            job_path = Path(tmp) / "job.json"
            job.save(job_path)
            quiet = io.StringIO()
            with contextlib.redirect_stdout(quiet):
                code = cli.main(["diagnostics", "--json", "--job", str(job_path),
                                 "--redact-terms", "OfficeLaserJet", "-o", str(target),
                                 "--quiet"])
            self.assertEqual(code, 0)
            self.assertEqual(quiet.getvalue().strip(), f"Wrote {target}")
            saved = json.loads(target.read_text(encoding="utf-8"))
            self.assertIn("job", saved)
            self.assertNotIn(str(Path.home()), target.read_text(encoding="utf-8"))

            unredacted = io.StringIO()
            with contextlib.redirect_stdout(unredacted):
                code = cli.main(["diagnostics", "--json", "--no-redact"])
            self.assertEqual(code, 0)
            raw = json.loads(unredacted.getvalue())
            self.assertIn("browser_path", raw["renderers"])
            self.assertTrue(Path(raw["renderers"]["browser_path"]).is_absolute())

        code = cli.main(["diagnostics", "--job", str(Path(tmp) / "missing.json")])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
