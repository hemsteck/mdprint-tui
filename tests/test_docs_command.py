"""Tests for the rewritten docs set and `mdprint docs`."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from mdprint import docbuild


class DocsBuildTest(unittest.TestCase):
    def test_complete_doc_is_current_and_within_budget(self):
        report = docbuild.check_docs()
        self.assertTrue(report["ok"], report["errors"])
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["toc_errors"], [])
        self.assertFalse(report["missing"])
        self.assertTrue(report["complete_exists"])
        self.assertFalse(report["complete_stale"])
        budget = report["budget"]
        self.assertTrue(budget["ok"])
        self.assertLessEqual(budget["files"], 28)
        self.assertLessEqual(budget["bytes"], 400 * 1024)
        self.assertEqual(report["sources"], len(docbuild.DOCS))
        self.assertGreaterEqual(report["sources"], 12)

    def test_build_is_deterministic_and_anchors_are_unique(self):
        first = docbuild.build_complete()
        second = docbuild.build_complete()
        self.assertEqual(first, second)
        self.assertEqual(docbuild.toc_errors(first), [])
        self.assertIn("# mdprint — complete Markdown reading order", first)
        self.assertIn("## Table of contents", first)
        anchors = __import__("re").findall(r'<a id="([^"]+)"></a>', first)
        self.assertEqual(len(anchors), len(set(anchors)))
        for source, _part, _summary in docbuild.DOCS:
            self.assertIn(f"## {docbuild.DOCS.index((source, _part, _summary)) + 1:02d} · {source}", first)

    def test_toc_validation_detects_broken_and_duplicate_anchors(self):
        bad = ('## Table of contents\n\n1. [x](#doc-01) — summary  \n'
               '    - [head](#missing-anchor)\n\n<a id="doc-01"></a>\n')
        errors = docbuild.toc_errors(bad)
        self.assertTrue(any("missing anchor" in e for e in errors))
        dup = '<a id="same"></a>\n<a id="same"></a>\n1. [x](#same)\n'
        self.assertTrue(any("duplicate anchor" in e for e in docbuild.toc_errors(dup)))

    def test_missing_docs_and_stale_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = docbuild.check_docs(tmp)
            self.assertFalse(report["ok"])
            self.assertTrue(report["missing"])
            self.assertFalse(report["complete_exists"])
        text = docbuild.build_complete()
        self.assertEqual(docbuild.toc_errors(text + "\nstale"), [])

    def test_cli_docs_check_text_and_json(self):
        from mdprint.cli import main
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["docs", "--check", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(buffer.getvalue())
        self.assertTrue(data["ok"])
        self.assertEqual(data["toc_errors"], [])
        self.assertTrue(data["budget"]["ok"])
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["docs", "--check"])
        self.assertEqual(code, 0)
        self.assertIn("mdprint docs --check — OK", buffer.getvalue())
        with tempfile.TemporaryDirectory() as tmp:
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(["docs", "--check", "--root", tmp])
            self.assertEqual(code, 1)
            self.assertIn("missing", buffer.getvalue())

    def test_readme_local_links_resolve(self):
        import re
        root = docbuild.ROOT
        text = (root / "README.md").read_text(encoding="utf-8")
        links = re.findall(r"\]\(([^)#]+)\)", text)
        for link in links:
            if link.startswith(("http://", "https://", "mailto:")):
                continue
            self.assertTrue((root / link).exists(), f"broken README link: {link}")


if __name__ == "__main__":
    unittest.main()
