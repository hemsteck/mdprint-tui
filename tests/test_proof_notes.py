"""Proof notes on build/print history: sidecar persistence, CLI and Qt dialog."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mdprint import presets, printlog
from mdprint.cli import main


def have_qt():
    try:
        return importlib.util.find_spec("PySide6.QtWidgets") is not None
    except ModuleNotFoundError:
        return False


def run_cli(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(list(argv))
    return code, out.getvalue()


class ProofNotesCoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self._old = os.environ.get(printlog.LOG_ENV)
        self.addCleanup(self._restore)
        os.environ[printlog.LOG_ENV] = str(self.dir / "printlog.jsonl")
        result = SimpleNamespace(
            source=str(self.dir / "doc.md"), mode="pages", style="s1",
            logical_pages=2, sheets=1, engine="chromium",
            print_pdf=str(self.dir / "proof.pdf"), reader_pdf="",
            job_path=str(self.dir / "job.json"))
        printlog.record_build(result, presets.default_job())
        self.record = printlog.read()[0]

    def _restore(self):
        if self._old is None:
            os.environ.pop(printlog.LOG_ENV, None)
        else:
            os.environ[printlog.LOG_ENV] = self._old

    def test_note_sidecar_roundtrip_clear_and_describe(self):
        self.assertEqual(printlog.notes_path(),
                         self.dir / "printlog-notes.json")
        self.assertEqual(printlog.record_note(self.record), "")
        printlog.set_note(self.record, "check the gutter on sheet 2")
        self.assertEqual(printlog.record_note(self.record), "check the gutter on sheet 2")
        with_note = printlog.read_with_notes()
        self.assertEqual(with_note[0]["note"], "check the gutter on sheet 2")
        self.assertIn("note: check the gutter", printlog.describe(with_note[0]))
        printlog.set_note(self.record, "")
        self.assertEqual(printlog.notes(), {})
        self.assertNotIn("note", printlog.read_with_notes()[0])

    def test_damaged_sidecar_reads_empty(self):
        printlog.notes_path().write_text("{broken", encoding="utf-8")
        self.assertEqual(printlog.notes(), {})
        printlog.set_note(self.record, "fresh")
        self.assertEqual(printlog.record_note(self.record), "fresh")

    def test_cli_notes_attach_clear_and_json(self):
        code, out = run_cli("printlog", "--note", "1", "gutter check")
        self.assertEqual(code, 0)
        self.assertIn("Note saved for history entry 1.", out)
        self.assertIn("note: gutter check", out)
        code, out = run_cli("printlog", "--json")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["records"][0]["note"], "gutter check")
        self.assertEqual(payload["notes_path"], str(printlog.notes_path()))
        code, out = run_cli("printlog", "--note", "1", "")
        self.assertEqual(code, 0)
        self.assertIn("Note cleared", out)
        self.assertEqual(printlog.notes(), {})
        code, out = run_cli("printlog", "--note", "9", "bad")
        self.assertEqual(code, 2)
        self.assertIn("out of range", out)


@unittest.skipUnless(have_qt(), "install mdprint[qt] for the Qt history tests")
class ProofNotesQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-notes-test"])

    def test_dialog_shows_edits_note_and_opens_job_json(self):
        from mdprint.qt_gui.history import HistoryDialog
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "proof.pdf"
            job = root / "job.json"
            pdf.write_bytes(b"%PDF-1.4\n")
            job.write_text("{}", encoding="utf-8")
            records = [{"timestamp": "2026-12-24T10:00:00", "kind": "build",
                        "input": "doc.md", "pdf": str(pdf), "job_path": str(job),
                        "mode": "pages", "style": "s1", "logical_pages": 1, "sheets": 1}]
            dialog = HistoryDialog(records=records)
            self.addCleanup(dialog.deleteLater)
            self.assertEqual(dialog.table.columnCount(), len(dialog.COLUMNS))
            dialog.table.selectRow(0)
            self.app.processEvents()
            self.assertTrue(dialog.note_button.isEnabled())
            self.assertTrue(dialog.job_button.isEnabled())
            with patch("mdprint.qt_gui.history.QInputDialog.getText",
                       return_value=("verify fold", True)):
                self.assertEqual(dialog.edit_note(), "verify fold")
            self.assertEqual(dialog.table.item(0, len(dialog.COLUMNS) - 1).text(), "verify fold")
            self.assertEqual(printlog.record_note(records[0]), "verify fold")
            self.assertEqual(dialog.status.text(), "Note saved.")
            with patch("mdprint.qt_gui.history.QDesktopServices.openUrl") as open_url:
                self.assertEqual(dialog.open_job(), job)
            open_url.assert_called_once()
            with patch("mdprint.qt_gui.history.QInputDialog.getText",
                       return_value=("", True)):
                self.assertEqual(dialog.edit_note(), "")
            self.assertEqual(dialog.status.text(), "Note cleared.")


if __name__ == "__main__":
    unittest.main()
