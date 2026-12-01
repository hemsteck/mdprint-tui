"""The print-run log: records, the read-back command, and \"never break a build\".

MDPRINT_PRINTLOG redirects the file, so no test touches the user's own log.  The last test
proves the guarantee that matters: when the log cannot be written, the build still succeeds.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from mdprint import presets, printlog, render
from mdprint.cli import main

ROOT = Path(__file__).resolve().parents[1]
STYLES = ROOT / "tests" / "fixtures" / "styles"


def run_cli(*argv: str) -> tuple[int, str]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = main(list(argv))
    return code, buffer.getvalue()


def render_ok() -> bool:
    return render.find_browser() is not None


class PrintLogTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self._old = os.environ.get(printlog.LOG_ENV)
        os.environ[printlog.LOG_ENV] = str(self.dir / "printlog.jsonl")

    def tearDown(self):
        if self._old is None:
            os.environ.pop(printlog.LOG_ENV, None)
        else:
            os.environ[printlog.LOG_ENV] = self._old
        self._tmp.cleanup()

    def _result(self, **over):
        base = dict(source=str(self.dir / "doc.md"), mode="pages", style="01-ieee-compact",
                    logical_pages=3, sheets=2, engine="msedge.exe (exit 0)")
        base.update(over)
        return SimpleNamespace(**base)

    # ------------------------------------------------------------------ path + records
    def test_log_path_follows_the_env_var(self):
        self.assertEqual(printlog.log_path(), Path(os.environ[printlog.LOG_ENV]))

    def test_a_build_record_carries_the_run_and_a_digest(self):
        job = presets.default_job()
        printlog.record_build(self._result(), job)
        records = printlog.read()
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["kind"], "build")
        self.assertEqual(record["input"], "doc.md")
        self.assertEqual(record["mode"], "pages")
        self.assertEqual(record["style"], "01-ieee-compact")
        self.assertEqual(record["logical_pages"], 3)
        self.assertEqual(record["sheets"], 2)
        self.assertEqual(record["engine"], "msedge.exe (exit 0)")
        self.assertEqual(record["digest"], printlog.settings_digest(job))
        self.assertTrue(record["timestamp"])

    def test_the_digest_is_stable_and_setting_sensitive(self):
        job = presets.default_job()
        same = presets.default_job()
        self.assertEqual(printlog.settings_digest(job), printlog.settings_digest(same))
        job.content.columns = 4
        self.assertNotEqual(printlog.settings_digest(job), printlog.settings_digest(same))
        # the session fields (input list, output folder) must not move the digest
        job2 = presets.default_job()
        job2.inputs = ["C:/somewhere/other.md"]
        job2.output_dir = "C:/somewhere"
        self.assertEqual(printlog.settings_digest(job2), printlog.settings_digest(same))

    def test_a_print_record_says_what_and_where(self):
        report = {"pdf": "doc_pages_x.pdf", "printer": "HP LaserJet",
                  "tool": "sumatrapdf", "paper": "A4", "command": "SumatraPDF -print-to HP"}
        printlog.record_print(report)
        record = printlog.read()[-1]
        self.assertEqual(record["kind"], "print")
        self.assertEqual(record["pdf"], "doc_pages_x.pdf")
        self.assertEqual(record["printer"], "HP LaserJet")
        self.assertEqual(record["tool"], "sumatrapdf")

    def test_tail_keeps_the_newest(self):
        job = presets.default_job()
        for index in range(5):
            printlog.record_build(self._result(logical_pages=index), job)
        self.assertEqual(len(printlog.read()), 5)
        tail = printlog.read(tail=2)
        self.assertEqual([r["logical_pages"] for r in tail], [3, 4])

    def test_a_torn_line_is_skipped_not_fatal(self):
        job = presets.default_job()
        printlog.record_build(self._result(), job)
        with printlog.log_path().open("a", encoding="utf-8") as handle:
            handle.write('{"kind": "build", "ts"\n')      # a half-written line
        printlog.record_build(self._result(), job)
        self.assertEqual(len(printlog.read()), 2)

    # ------------------------------------------------------------------ CLI
    def test_the_command_reads_the_log_back(self):
        printlog.record_build(self._result(), presets.default_job())
        code, out = run_cli("printlog")
        self.assertEqual(code, 0)
        self.assertIn("build", out)             # a build row is printed
        self.assertIn("doc.md", out)

    def test_the_command_json_round_trips(self):
        printlog.record_build(self._result(), presets.default_job())
        code, out = run_cli("printlog", "--json")
        self.assertEqual(code, 0)
        blob = json.loads(out)
        self.assertEqual(len(blob["records"]), 1)
        self.assertEqual(blob["records"][0]["kind"], "build")

    def test_an_empty_log_says_so(self):
        code, out = run_cli("printlog")
        self.assertEqual(code, 0)
        self.assertIn("no entries yet", out)

    # ------------------------------------------------------------------ never break a build
    def test_an_unwritable_log_raises_oserror(self):
        blocker = self.dir / "blocker"
        blocker.write_text("x", encoding="utf-8")
        os.environ[printlog.LOG_ENV] = str(blocker / "printlog.jsonl")
        with self.assertRaises(OSError):
            printlog.record_build(self._result(), presets.default_job())

    @unittest.skipUnless(render_ok(), "no Chromium/Edge for rendering")
    def test_a_broken_log_path_warns_but_the_build_still_succeeds(self):
        blocker = self.dir / "blocker"
        blocker.write_text("x", encoding="utf-8")
        os.environ[printlog.LOG_ENV] = str(blocker / "printlog.jsonl")   # cannot be created
        md = self.dir / "doc.md"
        md.write_text("# Title\n\nSome body text.\n", encoding="utf-8")
        code, out = run_cli("build", str(md), "--out", str(self.dir / "out"),
                            "--style-dir", str(STYLES), "--style", "t-plain",
                            "--no-reader-pdf", "--quiet")
        self.assertEqual(code, 0, out)
        self.assertIn("print-run log not written", out)
        pdfs = list((self.dir / "out").glob("*.pdf"))
        self.assertTrue(pdfs, "the build must still have produced a PDF")


if __name__ == "__main__":
    unittest.main()
