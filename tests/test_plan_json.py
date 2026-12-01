"""The plan in every front end — `plan --json`, the served `/plan.json`, the GUI summary line
and the TUI one-liner — all produced by one implementation (`mdprint.planinfo`).

The point of the plan is that it needs no render: seeing how many sheets, which cells, how
many blank slots and, above all, which warnings a setting would cause must not cost seconds
of Chromium.  These tests pin that: the CLI and `serve` share one dict shape, the plan carries
the same warnings a build would report, and the GUI/TUI show the one-line summary under the map.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from mdprint import geometry, pipeline, planinfo, presets, serve
from mdprint.cli import main
from mdprint.styles import get_style

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SAMPLE = FIXTURES / "sample.md"

#: a stack nothing on any machine has installed — used to force a font warning deterministically
MISSING = "Nope Missing Font 999"

#: the keys the task says every front end must agree on where they overlap
REQUIRED = ("mode", "paper", "columns", "logical_pages", "pages_source", "per_sheet",
            "sheets", "padded_pages", "blank_slots", "plan_notes", "warnings")

SUMMARY_RE = r"\d+ sheets? · \d+ pages? · \d+ blanks? · \d+ warnings?"


def run_cli(*argv: str) -> tuple[int, str]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = main(list(argv))
    return code, buffer.getvalue()


class _EnvMixin(unittest.TestCase):
    """Never touch the real preset/lock files while planning."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = {k: os.environ.get(k) for k in ("MDPRINT_PRESETS", "MDPRINT_LOCKS")}
        os.environ["MDPRINT_PRESETS"] = str(Path(self._tmp.name) / "presets.json")
        os.environ["MDPRINT_LOCKS"] = str(Path(self._tmp.name) / "locks.json")
        self.addCleanup(self._restore_env)

    def _restore_env(self):
        for key, old in self._old.items():
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old
        self._tmp.cleanup()


# --------------------------------------------------------------------------- the CLI
class PlanJsonCliTest(_EnvMixin):
    def test_plan_json_prints_the_shared_shape(self):
        code, out = run_cli("plan", str(SAMPLE), "--json")
        self.assertEqual(code, 0, out)
        blob = json.loads(out)
        for key in REQUIRED:
            self.assertIn(key, blob)
        self.assertGreater(blob["logical_pages"], 0)
        self.assertGreater(blob["sheets"], 0)
        self.assertEqual(blob["blank_slots"], max(0, blob["padded_pages"] - blob["logical_pages"]))

    def test_plan_json_carries_the_font_warning(self):
        code, out = run_cli("plan", str(SAMPLE), "--font", MISSING, "--json")
        self.assertEqual(code, 0, out)
        blob = json.loads(out)
        self.assertTrue(any(MISSING in w for w in blob["warnings"]), blob["warnings"])

    def test_the_text_plan_shows_the_warnings_too(self):
        code, out = run_cli("plan", str(SAMPLE), "--font", MISSING)
        self.assertEqual(code, 0, out)
        self.assertIn("Warnings", out)
        self.assertIn(MISSING, out)

    def test_the_text_plan_keeps_its_summary_and_map(self):
        code, out = run_cli("plan", str(SAMPLE))
        self.assertEqual(code, 0, out)
        self.assertIn("Sheet 1", out)                # the map is still the default
        self.assertRegex(out, SUMMARY_RE)            # and the one-liner sits above it


# --------------------------------------------------------------------- share one shape
class SharedShapeTest(_EnvMixin):
    def test_cli_json_and_serve_plan_json_are_the_same_dict(self):
        _code, out = run_cli("plan", str(SAMPLE), "--json")
        cli_blob = json.loads(out)

        job = presets.default_job()
        job.inputs = [str(SAMPLE)]
        with tempfile.TemporaryDirectory() as tmp:
            job.output_dir = tmp
            httpd, _jobs = serve.make_server(job, host="127.0.0.1", port=0, pages=16)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(thread.join, 5)
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            base = f"http://127.0.0.1:{httpd.server_address[1]}"
            with urllib.request.urlopen(base + "/plan.json", timeout=30) as response:
                serve_blob = json.loads(response.read().decode("utf-8"))

        self.assertEqual(set(cli_blob), set(serve_blob),
                         "serve and the CLI must not drift apart")
        for key in REQUIRED:
            self.assertIn(key, serve_blob)

    def test_warnings_are_fonts_plus_the_sidenote_check(self):
        job = presets.default_job()
        job.inputs = [str(SAMPLE)]
        style = get_style(job.css.style_id or None)
        job.content.body_font = MISSING
        job.content.sidenotes = True
        job.content.sidenote_width_mm = 200.0        # wider than any column this job has
        geom = geometry.resolve(job, style)
        expected = (list(pipeline.font_warnings(job, style))
                    + list(pipeline.sidenote_warnings(job, geom)))
        blob = planinfo.plan_dict(job, style, geom, 16, pages_source="test")
        self.assertEqual(blob["warnings"], expected)
        self.assertTrue(any(MISSING in w for w in blob["warnings"]), blob["warnings"])
        self.assertTrue(any("sidenote" in w.lower() for w in blob["warnings"]), blob["warnings"])

    def test_summary_line_is_the_one_liner(self):
        job = presets.default_job()
        job.inputs = [str(SAMPLE)]
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        blob = planinfo.plan_dict(job, style, geom, 4, pages_source="test")
        self.assertRegex(planinfo.summary_line(blob), f"^{SUMMARY_RE}$")


# --------------------------------------------------------------------------- the GUI
def _have_display() -> bool:
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        root.destroy()
        return True
    except Exception:
        return False


@unittest.skipUnless(_have_display(), "no display for Tk")
class GuiPlanSummaryTest(_EnvMixin):
    def setUp(self):
        super().setUp()
        from mdprint.gui.app import MdprintGui
        self.app = MdprintGui()
        self.app.var_auto.set(False)
        self.app.withdraw()
        self.app.update()
        self.addCleanup(self._destroy)

    def _destroy(self):
        try:
            if self.app.winfo_exists():
                self.app.destroy()
        except Exception:
            pass

    def _set_body_font(self, value: str) -> bool:
        for form in self.app.forms.values():
            if "content.body_font" in form.vars:
                form.vars["content.body_font"].set(value)
                return True
        return False

    def test_the_summary_label_shows_the_plan_one_liner(self):
        self.app.refresh_plan()
        self.assertIsNotNone(self.app.plan)
        info = planinfo.plan_dict(self.app.job, self.app.style, self.app.plan.geom,
                                  self.app.plan.page_count,
                                  pages_source=self.app.session.pages_source or "estimated",
                                  plan=self.app.plan)
        self.assertEqual(self.app.var_plan_summary.get(), planinfo.summary_line(info))
        self.assertRegex(self.app.var_plan_summary.get(), f"^{SUMMARY_RE}$")

    def test_a_bad_font_is_listed_under_the_summary(self):
        self.assertTrue(self._set_body_font(MISSING))
        self.app.refresh_plan()
        self.assertTrue(any(MISSING in w for w in self.app._plan_warnings),
                        self.app._plan_warnings)
        labels = self.app.frm_plan_warnings.winfo_children()
        self.assertTrue(labels, "the warnings must be visible under the summary")
        text = " ".join(str(lbl.cget("text")) for lbl in labels)
        self.assertIn(MISSING, text)


# --------------------------------------------------------------------------- the TUI
def _have_textual() -> bool:
    try:
        import textual  # noqa: F401
        return True
    except Exception:
        return False


@unittest.skipUnless(_have_textual(), "textual not installed")
class TuiPlanSummaryTest(_EnvMixin, unittest.IsolatedAsyncioTestCase):
    async def test_the_map_carries_the_one_liner(self):
        from mdprint.tui.app import MdprintApp
        app = MdprintApp(inputs=[str(SAMPLE)])
        async with app.run_test(size=(200, 60)) as pilot:
            await pilot.pause()
            self.assertRegex(app.summary_text, f"^{SUMMARY_RE}$")
            self.assertIn(app.summary_text, app.map_text)

    async def test_a_bad_font_is_listed_with_the_map(self):
        from mdprint.tui.app import MdprintApp, _wid
        app = MdprintApp(inputs=[str(SAMPLE)])
        async with app.run_test(size=(200, 60)) as pilot:
            await pilot.pause()
            app.query_one("#" + _wid("content.body_font")).value = MISSING
            await pilot.pause(0.4)             # let the debounced replan fire
            self.assertIn(MISSING, app.map_text)


if __name__ == "__main__":
    unittest.main()
