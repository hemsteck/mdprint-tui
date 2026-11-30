"""The print path: paper mapping, the SumatraPDF command, and the dry run.

mdprint prints a PDF that is already imposed and already sized, so the guarantee the
printer needs is "100 %, this paper, no booklet mode".  These tests pin the settings
string that expresses it and the failure modes around it.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from mdprint import printout


class PaperCodeTest(unittest.TestCase):
    def test_known_papers(self):
        self.assertEqual(printout._paper_code("a4"), "A4")
        self.assertEqual(printout._paper_code(" Letter "), "letter")
        self.assertEqual(printout._paper_code("A4L"), "A4")

    def test_unknown_falls_back_to_a4(self):
        self.assertEqual(printout._paper_code("quarto"), "A4")


class PrintCommandTest(unittest.TestCase):
    def test_settings_express_100_percent_and_the_paper(self):
        command = printout.print_command("x.pdf", paper="A4", copies=2)
        if command is None:
            self.skipTest("SumatraPDF not installed")
        joined = " ".join(str(x) for x in command)
        self.assertIn("100%", joined)
        self.assertIn("paper=A4", joined)
        self.assertIn("2x", joined)
        self.assertIn("-print-to-default", joined)

    def test_named_printer(self):
        command = printout.print_command("x.pdf", printer="HP LaserJet")
        if command is None:
            self.skipTest("SumatraPDF not installed")
        self.assertIn("-print-to", command)
        self.assertIn("HP LaserJet", command)


class PrintPdfTest(unittest.TestCase):
    def test_missing_file_raises(self):
        with self.assertRaises(FileNotFoundError):
            printout.print_pdf("/nonexistent/mdprint-none.pdf")

    def test_dry_run_never_prints_and_names_a_backend(self):
        avail = printout.available()
        if not (avail["sumatrapdf"] or os.name == "nt" or avail["lp"]):
            self.skipTest("no print backend on this host")
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "tiny.pdf"
            pdf.write_bytes(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n")
            info = printout.print_pdf(pdf, paper="A4", dry_run=True)
        self.assertTrue(info["dry_run"])
        self.assertIn(info["tool"], printout.BACKENDS)
        self.assertEqual(info["paper"], "A4")


if __name__ == "__main__":
    unittest.main()
