"""Build/print history: linked proof PDFs, CLI reopen, and the Qt history dialog."""
from __future__ import annotations

import contextlib
import importlib.util
import io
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


class HistoryCoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self._old = os.environ.get(printlog.LOG_ENV)
        self.addCleanup(self._restore_env)
        os.environ[printlog.LOG_ENV] = str(self.dir / "printlog.jsonl")

    def _restore_env(self):
        if self._old is None:
            os.environ.pop(printlog.LOG_ENV, None)
        else:
            os.environ[printlog.LOG_ENV] = self._old

    def _record(self, pdf: Path, **over):
        result = SimpleNamespace(
            source=str(self.dir / "doc.md"), mode="pages", style="01-ieee-compact",
            logical_pages=3, sheets=2, engine="msedge.exe (exit 0)",
            print_pdf=str(pdf), reader_pdf="", job_path=str(self.dir / "job.json"))
        printlog.record_build(result, presets.default_job())
        record = printlog.read()[-1]
        record.update(over)
        return record

    def test_build_record_keeps_proof_paths_and_resolves_existing_pdf(self):
        pdf = self.dir / "proof.pdf"
        pdf.write_bytes(b"%PDF-1.4\n")
        record = self._record(pdf)
        self.assertEqual(record["pdf"], str(pdf))
        self.assertEqual(record["job_path"], str(self.dir / "job.json"))
        self.assertEqual(printlog.record_pdf(record), pdf)
        missing = self.dir / "gone.pdf"
        self.assertIsNone(printlog.record_pdf({"pdf": str(missing)}))
        launched = []
        opened = printlog.open_record(record, launcher=launched.append)
        self.assertEqual(opened, pdf)
        self.assertEqual(launched, [pdf])
        with self.assertRaises(FileNotFoundError):
            printlog.open_record({"pdf": str(missing)}, launcher=launched.append)

    def test_cli_printlog_open_launches_linked_pdf_and_rejects_bad_index(self):
        pdf = self.dir / "proof.pdf"
        pdf.write_bytes(b"%PDF-1.4\n")
        self._record(pdf)
        launched = []
        out = io.StringIO()
        with patch.object(printlog, "_launch", launched.append), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(["printlog", "--open", "1"])
        self.assertEqual(code, 0)
        self.assertEqual(launched, [pdf])
        self.assertIn("Opened proof PDF", out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            bad = main(["printlog", "--open", "9"])
        self.assertEqual(bad, 2)


@unittest.skipUnless(have_qt(), "install mdprint[qt] for the Qt history tests")
class HistoryDialogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication

        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-history-test"])

    def test_dialog_lists_newest_first_and_opens_linked_proof(self):
        from mdprint.qt_gui.history import HistoryDialog

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_pdf = root / "old.pdf"
            new_pdf = root / "new.pdf"
            old_pdf.write_bytes(b"%PDF-1.4\n")
            new_pdf.write_bytes(b"%PDF-1.4\n")
            records = [
                {"timestamp": "2026-12-19T10:00:00", "kind": "build", "input": "old.md",
                 "pdf": str(old_pdf), "mode": "pages", "style": "s1",
                 "logical_pages": 2, "sheets": 1, "engine": "chromium"},
                {"timestamp": "2026-12-19T11:00:00", "kind": "print", "pdf": str(new_pdf),
                 "printer": "LaserJet", "paper": "A4"},
                {"timestamp": "2026-12-19T11:05:00", "kind": "build", "input": "gone.md",
                 "pdf": str(root / "gone.pdf")},
            ]
            dialog = HistoryDialog(records=records)
            self.addCleanup(dialog.deleteLater)
            self.assertEqual(dialog.table.rowCount(), 3)
            self.assertEqual(dialog.table.item(0, 1).text(), "build")
            self.assertEqual(dialog.table.item(0, 2).text(), "gone.md")
            self.assertEqual(dialog.table.item(1, 1).text(), "print")
            self.assertEqual(dialog.table.item(1, 2).text(), "new.pdf")
            dialog.table.selectRow(0)
            self.app.processEvents()
            self.assertFalse(dialog.open_button.isEnabled())
            dialog.table.selectRow(1)
            self.app.processEvents()
            self.assertTrue(dialog.open_button.isEnabled())
            with patch("mdprint.qt_gui.history.QDesktopServices.openUrl") as open_url:
                opened = dialog.open_selected()
            self.assertEqual(opened, new_pdf)
            open_url.assert_called_once()
            dialog.table.selectRow(2)
            self.app.processEvents()
            self.assertTrue(dialog.open_button.isEnabled())
            with patch("mdprint.qt_gui.history.QDesktopServices.openUrl") as open_url:
                opened = dialog.open_selected()
            self.assertEqual(opened, old_pdf)
            open_url.assert_called_once()


if __name__ == "__main__":
    unittest.main()
