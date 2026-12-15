"""`GET /print` on `mdprint serve`: refuse honestly before a build, print after one.

The HTTP surface is real — a server on port 0 in a thread — and the print runs through the
same `cli.print_job_results` path `mdprint print` uses, so the two front ends cannot drift.
Only the OS-level print call is stubbed (a unit test must not put paper through a printer);
the backend choice, the paper and the reported status all come from the real code.
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint import presets, serve  # noqa: E402

DOC = "# One\n\nJust a line of text.\n"


def _server(printer="Test Printer"):
    """A real server on a free port; the caller tears it down."""
    folder = tempfile.TemporaryDirectory(prefix="mdp-serve-print-")
    src = Path(folder.name) / "m.md"
    src.write_text(DOC, encoding="utf-8")
    job = presets.default_job()
    job.inputs = [str(src)]
    job.output_dir = folder.name
    httpd, jobs = serve.make_server(job, host="127.0.0.1", port=0, printer=printer)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return folder, httpd, jobs, thread, f"http://127.0.0.1:{httpd.server_address[1]}"


def _get(base, path):
    """(status, body) for a GET, turning an HTTP error into a status too."""
    try:
        with urllib.request.urlopen(base + path, timeout=180) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, exc.read()
        finally:
            exc.close()


class PrintBeforeBuildTest(unittest.TestCase):
    """Nothing built yet: there is nothing to print, and it has to say so."""

    def setUp(self):
        self._folder, self.httpd, self.jobs, self.thread, self.base = _server()
        self.addCleanup(self.thread.join, 5)
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.addCleanup(self._folder.cleanup)

    def test_print_before_a_build_is_404_with_a_clear_line(self):
        status, body = _get(self.base, "/print")
        self.assertEqual(status, 404)
        self.assertIn("nothing built yet", body.decode("utf-8"))

    def test_print_before_a_build_never_prints(self):
        with mock.patch("mdprint.printout.print_pdf") as stub:
            status, _body = _get(self.base, "/print")
        self.assertEqual(status, 404)
        stub.assert_not_called()


class PrintAfterBuildTest(unittest.TestCase):
    """A build is present: `/print` reports the printer and the command's status."""

    @classmethod
    def setUpClass(cls):
        cls._folder, cls.httpd, cls.jobs, cls.thread, cls.base = _server()
        # build once through the real job (no HTTP needed here; the endpoint reads last_result)
        report = cls.jobs.build()
        assert report["ok"], report

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=5)
        cls._folder.cleanup()

    def test_print_reports_the_printer_name_and_the_exit_status(self):
        fake = {"tool": "sumatrapdf", "paper": "A4", "printer": "Test Printer",
                "command": ["SumatraPDF.exe", "-print-to", "Test Printer", "x.pdf"],
                "dry_run": False, "exit": 0}
        with mock.patch("mdprint.printout.print_pdf", return_value=fake) as stub:
            status, body = _get(self.base, "/print")
        self.assertEqual(status, 200)
        payload = json.loads(body.decode("utf-8"))
        self.assertTrue(payload["ok"], payload)
        self.assertEqual(payload["printer"], "Test Printer")
        self.assertEqual(payload["status"], "exit 0")
        self.assertEqual(payload["tool"], "sumatrapdf")
        # it asked the shared backend to print the PDF the build produced, at 100 % on A4
        self.assertTrue(stub.called, "the endpoint must go through printout.print_pdf")
        _args, kwargs = stub.call_args
        self.assertEqual(kwargs.get("printer"), "Test Printer")
        self.assertEqual(kwargs.get("paper"), "A4")

    def test_a_failing_printer_is_a_500_not_a_traceback(self):
        with mock.patch("mdprint.printout.print_pdf",
                        side_effect=RuntimeError("printer jammed")):
            status, body = _get(self.base, "/print")
        self.assertEqual(status, 500)
        payload = json.loads(body.decode("utf-8"))
        self.assertFalse(payload["ok"])
        self.assertIn("printer jammed", payload["error"])
        self.assertNotIn("Traceback", body.decode("utf-8"))

    def test_serve_uses_the_one_print_path_of_the_cli(self):
        report = {"ok": True, "pdf": "x.pdf", "tool": "sumatrapdf", "printer": "Test Printer",
                  "paper": "A4", "command": "sumatra -print-to Test Printer", "dry_run": False,
                  "status": "exit 0", "message": "sent"}
        with mock.patch("mdprint.cli.print_job_results", return_value=[report]) as stub:
            status, body = _get(self.base, "/print")
        self.assertEqual(status, 200)
        self.assertTrue(stub.called, "serve must call cli.print_job_results, not its own copy")
        self.assertEqual(json.loads(body.decode("utf-8"))["status"], "exit 0")

    def test_dry_run_previews_the_command_without_printing(self):
        fake = {"tool": "sumatrapdf", "paper": "A4", "printer": "Test Printer",
                "command": ["SumatraPDF.exe", "-print-to", "Test Printer", "-silent",
                            "-print-settings", "1x,100%,paper=A4", "x.pdf"],
                "scaled": False, "dry_run": True,
                "capabilities": {"printer": True, "copies": True, "paper": True,
                                 "scale": True}}
        with mock.patch("mdprint.printout.print_pdf", return_value=fake):
            status, body = _get(self.base, "/print?dry=1")
        self.assertEqual(status, 200)
        payload = json.loads(body.decode("utf-8"))
        self.assertTrue(payload["ok"], payload)
        self.assertIn("dry run", payload["status"])
        self.assertIn("100%", payload["results"][0]["command"])

    def test_a_named_printer_is_refused_by_the_shell_backend_here(self):
        """R4's policy is shared with serve: no SumatraPDF, no named printer."""
        from mdprint import printout

        if printout.find_sumatra() is not None:
            self.skipTest("SumatraPDF is installed — the request is representable")
        status, body = _get(self.base, "/print?dry=1")
        self.assertEqual(status, 500)
        payload = json.loads(body.decode("utf-8"))
        self.assertFalse(payload["ok"])
        self.assertIn("cannot choose a printer", payload["error"])
        self.assertNotIn("Traceback", body.decode("utf-8"))


class ServePrintCliTest(unittest.TestCase):
    def test_the_serve_parser_takes_a_printer(self):
        from mdprint import cli
        args = cli.build_parser().parse_args(
            ["serve", "a.md", "--port", "0", "--printer", "ACME LJ"])
        self.assertEqual(args.printer, "ACME LJ")
        self.assertEqual(args.copies, 1)


if __name__ == "__main__":
    unittest.main()
