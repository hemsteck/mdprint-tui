"""Tests for mdprint.warmbrowser — the shared CDP renderer and its fallbacks.

Run:  cd <project root> && .venv/Scripts/python.exe -m unittest tests.test_warmbrowser -v
These tests launch a real headless browser and are skipped when none is installed.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mdprint import render, warmbrowser

HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
@page { size: 100mm 50mm; margin: 4mm }
body { font-family: sans-serif; font-size: 9pt }
</style></head><body><h1>Warm</h1><p>Renderer probe 4711</p></body></html>"""


def browser() -> Path | None:
    return render.find_browser()


@unittest.skipUnless(browser(), "no Chromium/Edge available")
class WarmBrowserTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="mdprint_warm_")
        self.root = Path(self.tmp.name)
        self.html = self.root / "page.html"
        self.html.write_text(HTML, encoding="utf-8")
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(warmbrowser.stop_warm)

    def _size_mm(self, pdf: Path) -> tuple[int, int]:
        import pymupdf as fitz
        doc = fitz.open(str(pdf))
        try:
            return (round(doc[0].rect.width / 72 * 25.4),
                    round(doc[0].rect.height / 72 * 25.4))
        finally:
            doc.close()

    def test_free_port_is_usable(self):
        port = warmbrowser.free_port()
        self.assertIsInstance(port, int)
        self.assertGreater(port, 1024)

    def test_warm_render_matches_the_one_shot_path(self):
        cold = self.root / "cold.pdf"
        render.render_pdf(self.html, cold)
        warm = self.root / "warm.pdf"
        browser_obj = warmbrowser.get_warm()
        browser_obj.print_pdf(self.html, warm)
        self.assertEqual(self._size_mm(cold), (100, 50), "cold: @page size honoured")
        self.assertEqual(self._size_mm(warm), (100, 50), "warm: @page size honoured")
        import pymupdf as fitz
        for pdf in (cold, warm):
            doc = fitz.open(str(pdf))
            try:
                self.assertIn("Renderer probe 4711", doc[0].get_text())
            finally:
                doc.close()

    def test_browser_is_started_once_and_reused(self):
        browser_obj = warmbrowser.get_warm()
        for i in range(3):
            browser_obj.print_pdf(self.html, self.root / f"out{i}.pdf")
        self.assertEqual(browser_obj.starts, 1, "one browser must serve every render")
        self.assertEqual(browser_obj.renders, 3)
        self.assertTrue(browser_obj.alive())
        stats = warmbrowser.stats()
        self.assertTrue(stats["running"])
        self.assertEqual(stats["starts"], 1)
        self.assertEqual(stats["renders"], 3)

    def test_stop_releases_the_browser(self):
        browser_obj = warmbrowser.get_warm()
        browser_obj.print_pdf(self.html, self.root / "a.pdf")
        warmbrowser.stop_warm()
        self.assertFalse(browser_obj.alive(), "the process must be gone after stop")
        self.assertFalse(warmbrowser.stats()["running"])
        # a fresh render starts a new browser instead of reusing a dead one
        browser_obj.print_pdf(self.html, self.root / "b.pdf")
        self.assertEqual(browser_obj.starts, 2)

    def test_render_html_to_pdf_uses_the_warm_browser(self):
        out = self.root / "via_api.pdf"
        info = render.render_html_to_pdf(self.html, out)
        self.assertIn("warm", info["engine"], info["engine"])
        self.assertTrue(out.is_file())

    def test_disabled_env_falls_back_to_one_shot(self):
        out = self.root / "cold_api.pdf"
        os.environ[warmbrowser.DISABLE_ENV] = "0"
        self.addCleanup(lambda: os.environ.pop(warmbrowser.DISABLE_ENV, None))
        info = render.render_html_to_pdf(self.html, out)
        self.assertNotIn("warm", info["engine"], info["engine"])
        self.assertFalse(warmbrowser.stats()["running"])
        self.assertTrue(out.is_file())

    def test_a_broken_warm_browser_never_costs_the_render(self):
        """A warm-browser failure must fall back, not raise: builds must still work."""
        out = self.root / "fallback.pdf"
        with mock.patch.object(warmbrowser, "get_warm",
                               side_effect=warmbrowser.CdpError("no browser for you")):
            info = render.render_html_to_pdf(self.html, out)
        self.assertIn("exit", info["engine"], info["engine"])
        self.assertTrue(out.is_file(), "the one-shot path must have produced the PDF")

    def test_print_pdf_reports_a_usable_file(self):
        out = self.root / "reported.pdf"
        info = warmbrowser.get_warm().print_pdf(self.html, out)
        # Windows may hand back the 8.3 short form of the temp path, so compare names
        self.assertEqual(Path(info["path"]).name, out.name)
        self.assertTrue(Path(info["path"]).is_file())
        self.assertGreater(info["bytes"], 600)
        self.assertIn("warm", info["engine"])

    def test_a_non_browser_executable_fails_with_a_message(self):
        """A wrong/pinned binary must produce a diagnosable error, not a hang."""
        shell = os.environ.get("COMSPEC") or "/bin/false"
        broken = warmbrowser.WarmBrowser(Path(shell), self.root / "profile2",
                                         start_timeout=8.0)
        try:
            broken.start()
            self.fail("a shell must not expose a CDP endpoint")
        except warmbrowser.CdpError as exc:
            self.assertTrue(str(exc).strip(), "the error must carry a message")
        finally:
            broken.stop()


if __name__ == "__main__":
    unittest.main()
