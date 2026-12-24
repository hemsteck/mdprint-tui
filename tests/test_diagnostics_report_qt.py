"""Qt diagnostics report dialog: preview, redaction terms, clipboard and save."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mdprint import diagnostics, presets


def have_qt():
    try:
        from PySide6.QtWidgets import QApplication  # noqa: F401
        return True
    except Exception:
        return False


@unittest.skipUnless(have_qt(), "install mdprint[qt] for diagnostics dialog tests")
class DiagnosticsReportDialogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-diag-dialog-test"])

    def test_preview_copy_save_and_include_job_toggle(self):
        from mdprint.qt_gui.diagnostics_report import DiagnosticsReportDialog

        def fake_report(job=None, **kwargs):
            report = {"mdprint": "1.0", "python": "3.14",
                      "renderers": {"browser": "chrome.exe"}}
            if job is not None:
                report["job"] = {"mode": "booklet", "paper": "A4", "renderer": "auto",
                                 "inputs": 1, "issues": []}
            return report

        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(diagnostics, "build_report", side_effect=fake_report):
            job = presets.default_job()
            dialog = DiagnosticsReportDialog(job)
            self.addCleanup(dialog.deleteLater)
            self.assertTrue(dialog.redact.isChecked())
            self.assertTrue(dialog.include_job.isChecked())
            text = dialog.refresh()
            self.assertIn("mdprint diagnostics", text)
            self.assertIn("job", text)
            dialog.include_job.setChecked(False)
            self.assertNotIn("  job\n", dialog.preview.toPlainText())
            dialog.as_json.setChecked(True)
            blob = json.loads(dialog.preview.toPlainText())
            self.assertIn("renderers", blob)
            self.assertNotIn("job", blob)
            dialog.as_json.setChecked(False)
            dialog.terms.setText("Secret Printer")
            dialog.terms.editingFinished.emit()
            dialog.include_cache.setChecked(False)
            copied = dialog.copy_report()
            self.assertEqual(self.app.clipboard().text(), copied)
            self.assertIn("copied to the clipboard", dialog.status.text())
            target = dialog.save_report(Path(tmp) / "diag.txt")
            self.assertEqual(target, Path(tmp) / "diag.txt")
            self.assertEqual(target.read_text(encoding="utf-8"), copied)
            self.assertIn("Saved diagnostics report", dialog.status.text())

    def test_printer_name_is_redacted_in_preview(self):
        from mdprint.qt_gui.diagnostics_report import DiagnosticsReportDialog
        report = {"mdprint": "1.0", "renderers": {"browser": "Secret Printer path"}}
        with patch.object(diagnostics, "build_report", return_value=report) as build:
            dialog = DiagnosticsReportDialog(None)
            self.addCleanup(dialog.deleteLater)
            dialog.terms.setText("Secret Printer")
            dialog.redact.setChecked(True)
            dialog.refresh()
        kwargs = build.call_args.kwargs
        self.assertTrue(kwargs["redact"])
        self.assertIn("Secret Printer", kwargs["extra_terms"])
        self.assertIn("Secret Printer", dialog.preview.toPlainText())

    def test_redaction_disabled_when_unchecked(self):
        from mdprint.qt_gui.diagnostics_report import DiagnosticsReportDialog
        job = presets.default_job()
        with patch.object(diagnostics, "build_report",
                          return_value={"mdprint": "1.0", "renderers": {}}) as build:
            dialog = DiagnosticsReportDialog(job)
            self.addCleanup(dialog.deleteLater)
            dialog.redact.setChecked(False)
            dialog.refresh()
        self.assertFalse(build.call_args.kwargs["redact"])
        self.assertIn("mdprint diagnostics", dialog.preview.toPlainText())


if __name__ == "__main__":
    unittest.main()
