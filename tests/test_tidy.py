"""Tests for `mdprint tidy`: safe dry-run/apply cleanup of generated clutter."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from mdprint import tidy


def _write(path: Path, data: bytes = b"x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class TidyScanTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        for rel in (
            "out/page.pdf", "out-booklet/sheet1.png", "mdprint-check/control.pdf",
            "measurement_scratch/note.txt", "mdprint.egg-info/PKG-INFO",
            ".ruff_cache/a", ".mypy_cache/b",
            "pkg/__pycache__/mod.cpython.pyc", "__pycache__/top.pyc",
            ".cache/warm-profile-123/Local State/x", ".cache/renewal/metrics.json",
            ".cache/preview_abc.pdf", ".cache/settled_def.pdf",
            ".cache/pdf-embeds/embed.pdf",
            "tests/fixtures/sample_nup_09-swiss-minimal.job_2.json",
            "tests/fixtures/sample_nup_09-swiss-minimal_Montage_2.txt",
            "tests/fixtures/sample.md", "tests/fixtures/sample_nup_keep.md",
            "MISSING-FEATURES_pages_09-swiss-minimal.pdf", "mdprint_proof.pdf",
            "other.pdf", "jobs/real.job.json", "styles/custom.css", "docs/keep.md",
            ".venv/keep.py", "dist/keep.exe", ".git/config", "src/app.py",
        ):
            _write(self.root / rel)
        # A large-ish generated file for a deterministic byte count.
        _write(self.root / "out/big.pdf", b"y" * 1000)

    def test_default_scan_finds_only_known_generated_clutter(self):
        entries = tidy.scan(self.root)
        paths = {e.path for e in entries}
        self.assertIn("out", paths)
        self.assertIn("out-booklet", paths)
        self.assertIn(".cache/warm-profile-123", paths)
        self.assertIn(".cache/preview_abc.pdf", paths)
        self.assertIn(".cache/settled_def.pdf", paths)
        self.assertIn(".cache/pdf-embeds", paths)
        self.assertIn("pkg/__pycache__", paths)
        self.assertIn("__pycache__", paths)
        self.assertIn("tests/fixtures/sample_nup_09-swiss-minimal.job_2.json", paths)
        self.assertIn("tests/fixtures/sample_nup_09-swiss-minimal_Montage_2.txt", paths)
        # Protected, unknown, user and root-export files are not included by default.
        for safe in (".venv", "dist", ".git", "src", "jobs", "styles", "docs",
                     ".cache/renewal", "tests/fixtures/sample.md", "other.pdf",
                     "MISSING-FEATURES_pages_09-swiss-minimal.pdf", "mdprint_proof.pdf"):
            self.assertNotIn(safe, paths)
        self.assertTrue(all(not p.startswith((".venv", "dist", ".git"))
                            for p in paths))
        out = next(e for e in entries if e.path == "out")
        self.assertEqual(out.kind, "dir")
        self.assertEqual(out.category, "build")
        self.assertGreater(out.bytes, 1000)

    def test_include_exports_adds_recognised_root_exports_only(self):
        entries = tidy.scan(self.root, include_exports=True)
        paths = {e.path for e in entries}
        self.assertIn("MISSING-FEATURES_pages_09-swiss-minimal.pdf", paths)
        self.assertIn("mdprint_proof.pdf", paths)
        self.assertNotIn("other.pdf", paths)
        export = next(e for e in entries if e.path == "mdprint_proof.pdf")
        self.assertEqual(export.category, "export")

    def test_dry_run_does_not_delete_anything(self):
        report = tidy.run(self.root)
        self.assertFalse(report["apply"])
        self.assertGreater(report["total_bytes"], 1000)
        self.assertEqual(report["reclaimed_bytes"], 0)
        self.assertTrue((self.root / "out/page.pdf").exists())
        self.assertTrue((self.root / ".cache/warm-profile-123/Local State/x").exists())
        text = tidy.format_report(report)
        self.assertIn("dry-run", text)
        self.assertIn("rerun with --apply", text)

    def test_apply_removes_clutter_keeps_protected_and_is_idempotent(self):
        report = tidy.run(self.root, apply=True, include_exports=True)
        self.assertTrue(report["apply"])
        self.assertTrue(report["ok"])
        self.assertEqual(report["errors"], [])
        self.assertGreater(report["reclaimed_bytes"], 1000)
        for gone in ("out", "out-booklet", ".cache/warm-profile-123", "out/big.pdf",
                     "MISSING-FEATURES_pages_09-swiss-minimal.pdf", "mdprint_proof.pdf",
                     "pkg/__pycache__", "tests/fixtures/sample_nup_09-swiss-minimal.job_2.json"):
            self.assertFalse((self.root / gone).exists(), gone)
        for kept in (".venv/keep.py", "dist/keep.exe", ".git/config", "src/app.py",
                     "jobs/real.job.json", "styles/custom.css", "docs/keep.md",
                     "tests/fixtures/sample.md", ".cache/renewal/metrics.json",
                     "other.pdf"):
            self.assertTrue((self.root / kept).exists(), kept)
        self.assertIn("reclaimed:", tidy.format_report(report))
        again = tidy.run(self.root, apply=True, include_exports=True)
        self.assertEqual(again["entries"], [])
        self.assertEqual(again["reclaimed_bytes"], 0)

    def test_protected_and_escaping_paths_are_refused(self):
        outside = self.root.parent / "outside-tidy-test.txt"
        _write(outside)
        self.addCleanup(lambda: outside.unlink(missing_ok=True))
        entry = tidy.TidyEntry(path=".venv/keep.py", kind="file", category="build",
                               bytes=1, files=1, reason="forged")
        escape = tidy.TidyEntry(path="../outside-tidy-test.txt", kind="file",
                                category="export", bytes=1, files=1, reason="forged")
        applied = tidy.apply_entries(self.root, [entry, escape])
        self.assertEqual(len(applied["errors"]), 2)
        self.assertEqual(applied["deleted"], [])
        self.assertTrue((self.root / ".venv/keep.py").exists())
        self.assertTrue(outside.exists())
        self.assertTrue(tidy.is_protected(self.root / ".git/config", self.root))
        self.assertTrue(tidy.is_protected(self.root / ".cache/renewal/metrics.json", self.root))
        self.assertTrue(tidy.is_protected(outside, self.root))
        self.assertFalse(tidy.is_protected(self.root / "out/page.pdf", self.root))

    def test_partial_delete_keeps_locked_file_and_reports_it(self):
        from unittest.mock import patch

        out = self.root / "locked-dir"
        _write(out / "keep-locked.txt", b"locked")
        _write(out / "removable.txt", b"r" * 50)
        entry = tidy.TidyEntry(path="locked-dir", kind="dir", category="build",
                               bytes=56, files=2, reason="test")
        original = Path.unlink

        def fake_unlink(self, *args, **kwargs):
            if self.name == "keep-locked.txt":
                raise PermissionError("locked by another process")
            return original(self, *args, **kwargs)

        with patch.object(Path, "unlink", fake_unlink):
            report = tidy.apply_entries(self.root, [entry])
        self.assertEqual(report["deleted"], [])
        self.assertEqual(len(report["errors"]), 1)
        self.assertGreater(report["reclaimed_bytes"], 0)
        self.assertTrue((out / "keep-locked.txt").exists())
        self.assertFalse((out / "removable.txt").exists())

    def test_cli_json_dry_run_and_apply(self):
        from mdprint.cli import main

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["tidy", "--root", str(self.root), "--json"])
        self.assertEqual(code, 0)
        dry = json.loads(buffer.getvalue())
        self.assertFalse(dry["apply"])
        self.assertTrue((self.root / "out").exists())
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["tidy", "--root", str(self.root), "--apply", "--json"])
        self.assertEqual(code, 0)
        applied = json.loads(buffer.getvalue())
        self.assertTrue(applied["apply"])
        self.assertGreater(applied["reclaimed_bytes"], 0)
        self.assertFalse((self.root / "out").exists())
        self.assertTrue((self.root / ".venv/keep.py").exists())
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["tidy", "--root", str(self.root)])
        self.assertEqual(code, 0)
        self.assertIn("mdprint tidy — dry-run", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
