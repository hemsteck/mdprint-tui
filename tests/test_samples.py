"""Tests for the rewritten bundled samples and `mdprint samples`."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from mdprint import samples, specimen


class SamplesContentTest(unittest.TestCase):
    def test_examples_budget_and_registry(self):
        files = samples.markdown_files()
        self.assertLessEqual(len(files), samples.MAX_MARKDOWN_FILES)
        self.assertEqual(len(files), 6)
        total = sum(path.stat().st_size for path in files)
        self.assertLessEqual(total, samples.MAX_TOTAL_BYTES)
        self.assertLessEqual(total, 20 * 1024)
        registered = {s["path"] for s in samples.SAMPLES}
        actual = {p.relative_to(samples.ROOT).as_posix() for p in files}
        self.assertEqual(registered, actual)
        for sample in samples.SAMPLES:
            path = samples.ROOT / sample["path"]
            self.assertTrue(path.is_file(), sample["path"])
            self.assertGreater(path.stat().st_size, 0)

    def test_specimen_fixture_is_compact_and_has_all_groups(self):
        text = specimen.fixture_text()
        self.assertLess(len(text.encode("utf-8")), 4096)
        slices = specimen.fixture_slices()
        self.assertEqual(list(slices), list(specimen.GROUP_KEYS))
        self.assertTrue(all(value.strip() for value in slices.values()))
        for needle in ("A plain pull quotation", "specimen_hello", "Feature"):
            self.assertIn(needle, text)

    def test_validate_all_samples_ok(self):
        report = samples.validate_samples()
        self.assertTrue(report["ok"], report["errors"])
        self.assertEqual(report["errors"], [])
        self.assertEqual(len(report["results"]), 6)
        self.assertTrue(all(row["ok"] for row in report["results"]))
        self.assertTrue(all(row["words"] > 0 for row in report["results"]))
        self.assertEqual(report["examples"]["markdown_files"], 6)
        self.assertLessEqual(report["examples"]["total_bytes"], 20 * 1024)
        self.assertTrue(report["specimen"]["exists"])
        self.assertEqual(report["specimen"].get("empty_groups"), [])
        github = next(row for row in report["results"] if row["id"] == "github-obsidian-markdown")
        self.assertEqual(github["dialect"], "both")
        self.assertTrue(any("missing-first.pdf" in w for w in github["warnings"]))

    def test_list_samples_metadata(self):
        report = samples.list_samples()
        self.assertEqual(report["samples_version"], 1)
        self.assertEqual(report["count"], 6)
        ids = [row["id"] for row in report["samples"]]
        self.assertEqual(ids, [s["id"] for s in samples.SAMPLES])
        self.assertTrue(all(row["exists"] for row in report["samples"]))
        self.assertIn("demo", ids)
        self.assertIn("dense-print-sample", ids)


class SamplesCliTest(unittest.TestCase):
    def test_cli_list_text_and_json(self):
        from mdprint.cli import main
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["samples", "list"])
        self.assertEqual(code, 0)
        self.assertIn("mdprint samples — 6 sample(s)", buffer.getvalue())
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["samples", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(buffer.getvalue())
        self.assertEqual(data["count"], 6)
        self.assertEqual(data["examples"]["markdown_files"], 6)
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["samples", "list", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buffer.getvalue())["count"], 6)

    def test_cli_validate_text_json_and_unknown_id(self):
        from mdprint.cli import main
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["samples", "validate", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(buffer.getvalue())
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["results"]), 6)
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["samples", "validate", "demo"])
        self.assertEqual(code, 0)
        self.assertIn("mdprint samples validate — OK", buffer.getvalue())
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["samples", "validate", "no-such-sample"])
        self.assertEqual(code, 2)
        self.assertIn("unknown sample id", buffer.getvalue())
        with self.assertRaises(ValueError):
            samples.validate_samples(["no-such-sample"])

    def test_build_one_sample_json_and_verify_pdf(self):
        from mdprint.cli import main
        with tempfile.TemporaryDirectory() as tmp:
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(["samples", "build", "companion", "--outdir", tmp, "--json"])
            self.assertEqual(code, 0, buffer.getvalue())
            report = json.loads(buffer.getvalue())
            self.assertTrue(report["ok"])
            self.assertEqual([row["id"] for row in report["results"]], ["companion"])
            row = report["results"][0]
            self.assertTrue(row["ok"])
            pdf = Path(row["pdf"])
            self.assertTrue(pdf.is_file())
            self.assertGreater(pdf.stat().st_size, 1000)
            self.assertEqual(pdf.stat().st_size, row["bytes"])


if __name__ == "__main__":
    unittest.main()
