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
from unittest import mock

from mdprint import printout


class PaperCodeTest(unittest.TestCase):
    def test_known_papers(self):
        self.assertEqual(printout._paper_code("a4"), "A4")
        self.assertEqual(printout._paper_code(" Letter "), "letter")
        self.assertEqual(printout._paper_code("A4L"), "A4")

    def test_unknown_stock_is_rejected(self):
        with self.assertRaises(ValueError):
            printout._paper_code("quarto")


class PrintCommandTest(unittest.TestCase):
    def test_settings_express_100_percent_and_the_paper(self):
        with mock.patch.object(printout, "find_sumatra", return_value=Path("SumatraPDF")):
            command = printout.print_command("x.pdf", paper="A4", copies=2, sides="two-sided-short-edge")
        joined = " ".join(str(x) for x in command)
        self.assertIn("noscale", joined)
        self.assertIn("duplexshort", joined)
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
        if info["tool"] == "shell":
            self.assertEqual(info["paper"], "printer default",
                             "the shell verb cannot promise a paper")
        else:
            self.assertEqual(info["paper"], "A4")


class ShellRefusalTest(unittest.TestCase):
    """R4: the Windows shell verb cannot choose a printer or a copy count — refuse, don't hope."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.pdf = self.dir / "tiny.pdf"
        self.pdf.write_bytes(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n")

    def tearDown(self):
        self._tmp.cleanup()

    def _shell(self, **kw):
        with mock.patch.object(printout, "print_command", return_value=None):
            return printout.print_pdf(self.pdf, **kw)

    @unittest.skipUnless(os.name == "nt", "the shell fallback is Windows-only")
    def test_shell_rejects_unrepresentable_requests(self):
        with mock.patch.object(printout, "print_command", return_value=None), \
                mock.patch.object(printout.os, "startfile", create=True) as verb:
            for kw in ({"printer": "AuditOnly"}, {"copies": 3}):
                for dry in (True, False):
                    with self.subTest(kw=kw, dry=dry), self.assertRaises(RuntimeError) as caught:
                        printout.print_pdf(self.pdf, dry_run=dry, **kw)
                    message = str(caught.exception)
                    self.assertIn("cannot choose a printer", message)
                    self.assertIn("SumatraPDF", message)
            self.assertEqual(verb.call_count, 0, "a refused request never reaches the OS verb")

    @unittest.skipUnless(os.name == "nt", "the shell fallback is Windows-only")
    def test_a_plain_handoff_is_honest_about_what_it_cannot_control(self):
        info = self._shell(copies=1, dry_run=True)
        self.assertEqual(info["tool"], "shell")
        self.assertEqual(info["paper"], "printer default")
        self.assertIs(info["scaled"], None)
        self.assertFalse(info["capabilities"]["scale"])
        self.assertFalse(info["capabilities"]["printer"])
        self.assertFalse(info["capabilities"]["copies"])


class StockFitTest(unittest.TestCase):
    """R4: a bled or mark-grown sheet must not be silently scaled to the paper."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def make(self, name: str, w_mm: float, h_mm: float) -> Path:
        import pymupdf

        path = self.dir / name
        doc = pymupdf.open()
        doc.new_page(width=w_mm * 72 / 25.4, height=h_mm * 72 / 25.4)
        doc.save(str(path))
        doc.close()
        return path

    def test_an_a4_page_fits_a4_stock(self):
        self.assertIsNone(printout.stock_mismatch(self.make("a4.pdf", 210, 297), "A4"))

    def test_a_bled_page_names_the_stock_it_cannot_fit(self):
        bled = self.make("bled.pdf", 216, 303)
        message = printout.stock_mismatch(bled, "A4")
        self.assertIsNotNone(message)
        self.assertIn("216x303", message)
        self.assertIn("cannot fit", message)
        self.assertIn("will not scale", message)

    def test_every_face_is_checked_against_stock(self):
        import pymupdf

        mixed = self.dir / "mixed.pdf"
        with pymupdf.open() as pdf:
            pdf.new_page(width=595, height=842)
            page = pdf.new_page(width=612, height=972)
            page.set_cropbox(pymupdf.Rect(0, 0, 595, 842))
            pdf.save(mixed)
        self.assertIn("face 2", printout.stock_mismatch(mixed, "A4"))
        self.assertIsNone(printout.stock_mismatch(mixed, "A3"))

    def test_cups_requests_effective_sides_and_actual_size(self):
        from mdprint import presets

        pdf = self.make("zine.pdf", 210, 297)
        job = presets.default_job()
        job.mode = "zine"
        job.sheet.duplex = True
        result = mock.MagicMock(print_pdf=str(pdf))
        with mock.patch.object(printout, "find_sumatra", return_value=None), \
                mock.patch.object(printout, "_lp_available", return_value=True), \
                mock.patch.object(printout, "os", name="posix"), \
                mock.patch.object(printout.subprocess, "run") as dispatch:
            report, = printout.print_job_results(job, [result], dry_run=True)
        self.assertIn("print-scaling=none", report["command"])
        self.assertIn("sides=one-sided", report["command"])
        dispatch.assert_not_called()

    def test_print_job_results_refuses_before_any_dispatch(self):
        from mdprint import cli_support, presets

        bled = self.make("bled.pdf", 216, 303)
        job = presets.default_job()                 # A4
        result = mock.MagicMock(print_pdf=str(bled))
        with mock.patch.object(printout, "print_pdf") as dispatch:
            for dry in (True, False):
                reports = cli_support.print_job_results(job, [result], dry_run=dry)
                self.assertFalse(reports[0]["ok"])
                self.assertIn("cannot fit", reports[0]["message"])
                self.assertIn("larger stock", reports[0]["message"])
            self.assertEqual(dispatch.call_count, 0,
                             "a job that cannot fit is refused for dry run and execution alike")

    def test_larger_stock_is_independent_of_trim_and_failed_batch_is_held(self):
        from mdprint import presets

        one = self.make("fits.pdf", 210, 297)
        two = self.make("bled.pdf", 216, 303)
        results = [mock.MagicMock(print_pdf=str(path)) for path in (one, two)]
        job = presets.default_job()
        with mock.patch.object(printout, "print_pdf", return_value={"dry_run": True}) as send:
            reports = printout.print_job_results(job, results, dry_run=True)
            self.assertTrue(all(not report["ok"] for report in reports))
            send.assert_not_called()
            reports = printout.print_job_results(job, results, dry_run=True, paper="A3")
            self.assertEqual(len(reports), 2)
            self.assertTrue(all(report["ok"] for report in reports))
            self.assertEqual(send.call_args.kwargs["paper"], "A3")
            self.assertEqual(job.sheet.paper, "A4")


if __name__ == "__main__":
    unittest.main()
