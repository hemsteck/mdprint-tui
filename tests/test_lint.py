"""`mdprint lint` — the structure checks, their error/note classes, and the exit code.

The source-level checks are pure and tested directly; the cross-reference check runs the real
renderer's caption pass (no browser needed — that is the MarkdownIt/pygments path), so it asserts
the same warnings a build would print.
"""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from mdprint import lint, presets
from mdprint.cli import main
from mdprint.styles import get_style


def run_cli(*argv: str) -> tuple[int, str]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = main(list(argv))
    return code, buffer.getvalue()


BROKEN = """# Overview

Intro body.

### Deep start

A dangling reference to @fig:missing.

## Overview

A reference that dangles[^nope].

Table: Labelled {#tbl:bench}
| id | value |
|:--:|------:|
| a | 1 |

## Orphan

### Child

Child body.

![](pic.png)

## Tables

| a | b |
|---|---|
| 1 | 2 |

![A diagram](d.png "Diagram title")
Figure: The flow diagram {#fig:flow}

See @fig:flow for the flow.

[^unused]: never referenced.
"""


def codes(findings) -> set[str]:
    return {f.code for f in findings}


class LintTextTest(unittest.TestCase):
    def test_every_source_level_defect_is_found(self):
        found = lint.lint_text(BROKEN, "broken.md", caption_numbers="document")
        self.assertIn("heading-jump", codes(found))
        self.assertIn("duplicate-heading", codes(found))
        self.assertIn("empty-section", codes(found))
        self.assertIn("table-uncaptioned", codes(found))
        self.assertIn("image-no-alt", codes(found))
        self.assertIn("footnote-undefined", codes(found))
        self.assertIn("footnote-unused", codes(found))
        self.assertIn("caption-unreferenced", codes(found))

    def test_error_and_note_classes(self):
        found = lint.lint_text(BROKEN, "broken.md", caption_numbers="document")
        by_code = {f.code: f for f in found}
        self.assertEqual(by_code["heading-jump"].severity, "error")
        self.assertEqual(by_code["duplicate-heading"].severity, "error")
        self.assertEqual(by_code["footnote-undefined"].severity, "error")
        self.assertEqual(by_code["caption-unreferenced"].severity, "note")
        self.assertEqual(by_code["footnote-unused"].severity, "note")
        # a note must not, on its own, be an error
        notes = [f for f in found if f.severity == "note"]
        self.assertFalse(lint.has_errors(notes))
        self.assertTrue(lint.has_errors(found))

    def test_line_numbers_point_at_the_source(self):
        found = lint.lint_text(BROKEN, "broken.md", caption_numbers="document")
        jump = next(f for f in found if f.code == "heading-jump")
        self.assertEqual(BROKEN.splitlines()[jump.line - 1].strip(), "### Deep start")
        dup = next(f for f in found if f.code == "duplicate-heading")
        self.assertIn("Overview", dup.message)
        self.assertIn("first at line", dup.message)

    def test_table_caption_check_only_when_numbering_is_on(self):
        off = lint.lint_text(BROKEN, "x.md", caption_numbers="off")
        self.assertNotIn("table-uncaptioned", codes(off))
        on = lint.lint_text(BROKEN, "x.md", caption_numbers="document")
        self.assertIn("table-uncaptioned", codes(on))

    def test_footnote_checks_respect_the_footnotes_switch(self):
        off = lint.lint_text(BROKEN, "x.md", footnotes=False)
        self.assertNotIn("footnote-undefined", codes(off))
        self.assertNotIn("footnote-unused", codes(off))

    def test_a_clean_document_has_no_findings(self):
        clean = "# Title\n\nOne body paragraph.\n\n## Next\n\nAnother paragraph.\n"
        self.assertEqual(lint.lint_text(clean, "clean.md"), [])

    def test_markup_inside_a_code_fence_is_not_read(self):
        source = "# Title\n\nBody\n\n```\n# not a heading\n![](x.png)\n| a | b |\n|---|--|\n```\n"
        found = lint.lint_text(source, "f.md", caption_numbers="document")
        self.assertEqual(found, [])


class LintReferenceTest(unittest.TestCase):
    def setUp(self):
        self.job = presets.default_job()
        self.style = get_style(None)

    def test_a_dangling_reference_is_an_error_and_a_real_one_is_not(self):
        found = lint.reference_findings(BROKEN, "broken.md", self.job, self.style)
        dangling = {f.message for f in found if f.code == "dangling-reference"}
        self.assertTrue(any("@figure:missing" in m for m in dangling))
        # @fig:flow resolves to the labelled caption above it — it must not be flagged
        self.assertFalse(any("@figure:flow" in m for m in dangling))
        self.assertTrue(all(f.severity == "error" for f in found))


class LintCliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.broken = self.dir / "broken.md"
        self.broken.write_text(BROKEN, encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_exit_one_on_an_error_class_finding(self):
        code, out = run_cli("lint", str(self.broken), "--set", "content.caption_numbers=document")
        self.assertEqual(code, 1)
        self.assertIn("error(s)", out)
        self.assertIn("broken.md", out)

    def test_exit_zero_when_clean(self):
        clean = self.dir / "clean.md"
        clean.write_text("# Title\n\nBody.\n\n## Next\n\nMore body.\n", encoding="utf-8")
        code, out = run_cli("lint", str(clean))
        self.assertEqual(code, 0)
        self.assertIn("no findings", out)

    def test_json_shape(self):
        code, out = run_cli("lint", str(self.broken), "--json")
        self.assertEqual(code, 1)
        blob = json.loads(out)
        self.assertTrue(all({"file", "line", "severity", "code", "message"} <= set(row)
                            for row in blob))
        self.assertTrue(any(row["severity"] == "note" for row in blob))

    def test_a_missing_file_is_reported(self):
        code, out = run_cli("lint", str(self.dir / "nope.md"))
        self.assertEqual(code, 1)
        self.assertIn("file not found", out)


if __name__ == "__main__":
    unittest.main()
