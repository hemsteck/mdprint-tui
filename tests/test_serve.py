"""`mdprint serve` — the third front end, over HTTP, on whatever screen is at hand.

The server is started on port 0 (the OS picks a free port) in a thread, so the test drives the
real HTTP surface, not a mock of it: the plan as text, the plan as JSON, a setting changed from
a URL, a build, and the PDF back.
"""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint import pipeline, presets, printout, serve  # noqa: E402

DOC = """# One

Text with a table.

Table: Bench values
| id | value |
|:--:|------:|
| a | 1 |

## Two

More text.
"""


class ServeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="mdp-serve-"))
        cls.src = cls.dir / "m.md"
        cls.src.write_text(DOC, encoding="utf-8")
        job = presets.default_job()
        job.inputs = [str(cls.src)]
        job.output_dir = str(cls.dir)
        cls.httpd, cls.jobs = serve.make_server(job, host="127.0.0.1", port=0)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=5)

    # ---- helpers -----------------------------------------------------------------------
    def get(self, path, want_status=200):
        try:
            with urllib.request.urlopen(self.base + path, timeout=120) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, want_status, f"{path} → {exc.code}")
            try:
                return exc.code, exc.read()
            finally:
                exc.close()

    def json(self, path, want_status=200):
        status, body = self.get(path, want_status)
        self.assertEqual(status, want_status)
        return json.loads(body.decode("utf-8"))

    # ---- the plan ----------------------------------------------------------------------
    def test_the_text_page_names_the_job(self):
        status, body = self.get("/")
        text = body.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertIn("mdprint —", text)
        self.assertIn("m.md", text)
        self.assertIn("/build", text)

    def test_the_plan_is_json_and_instant(self):
        plan = self.json("/plan.json")
        for key in ("mode", "paper", "columns", "sheets", "per_sheet", "logical_pages",
                    "pages_source", "style", "font_notes"):
            self.assertIn(key, plan)
        self.assertTrue(plan["pages_source"])       # the plan always says where its count came from

    def test_an_unknown_route_is_a_404(self):
        status, body = self.get("/nope", want_status=404)
        self.assertIn("not found", body.decode("utf-8"))

    # ---- settings from a URL -----------------------------------------------------------
    def test_a_setting_can_be_changed_from_the_url(self):
        before = self.jobs.job.content.table_rules
        payload = self.json("/set?content.table_rules=cols")
        self.assertTrue(payload["ok"])
        self.assertIn("content.table_rules=cols", payload["applied"])
        self.assertEqual(self.jobs.job.content.table_rules, "cols")
        self.assertNotEqual(before, self.jobs.job.content.table_rules)

    def test_a_bad_setting_is_a_clear_400_not_a_crash(self):
        status, body = self.get("/set?content.table_rulez=cols", want_status=400)
        self.assertEqual(status, 400)
        self.assertIn("table_rules", body.decode("utf-8"))     # the near miss, not a traceback

    def test_invalid_queries_leave_the_previous_settings_intact(self):
        before = self.jobs.job.content.columns
        for bad in ("sheet.paper=invalid", "content.columns=inf", "content.margins_explicit=2,3"):
            with self.subTest(bad=bad):
                self.get(f"/set?content.columns=5&{bad}", want_status=400)
                self.assertEqual(self.jobs.job.content.columns, before)

    def test_set_with_nothing_to_set_says_so(self):
        status, body = self.get("/set", want_status=400)
        self.assertIn("nothing to set", body.decode("utf-8"))

    def test_a_running_head_with_a_brace_survives_the_query_string(self):
        payload = self.json("/set?sheet.running_head=%7Bchapter%7D+%C2%B7+%7Bpage%7D%2F%7Bpages%7D")
        self.assertTrue(payload["ok"])
        self.assertEqual(self.jobs.job.sheet.running_head, "{chapter} · {page}/{pages}")

    # ---- building ----------------------------------------------------------------------
    def test_build_reports_what_came_out(self):
        report = self.json("/build")
        self.assertTrue(report["ok"], report)
        self.assertTrue(report["pdf"].endswith(".pdf"))
        self.assertGreater(report["logical_pages"], 0)
        self.assertGreaterEqual(report["sheets"], 1)
        self.assertTrue(report["engine"], "the report says which engine rendered it")

    def test_preflight_profile_endpoint(self):
        report = self.json("/build")
        self.assertTrue(report["ok"], report)
        payload = self.json("/preflight?profile=proof")
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["profile"]["profile"], "proof")
        status, body = self.get("/preflight?profile=missing", want_status=400)
        self.assertEqual(status, 400)
        self.assertIn("Unknown preflight profile", body.decode("utf-8"))

    def test_the_pdf_comes_back(self):
        status, body = self.get("/pdf")
        self.assertEqual(status, 200)
        self.assertTrue(body.startswith(b"%PDF"), body[:20])

    def test_the_plan_now_knows_the_page_count(self):
        plan = self.json("/plan.json")
        self.assertEqual(plan["pages_source"], "from the build")
        self.assertGreater(plan["logical_pages"], 0)
        self.assertEqual(plan["blank_slots"], plan["padded_pages"] - plan["logical_pages"])


class FreshPlanTest(unittest.TestCase):
    """A server that has never built: the plan is an estimate and has to say so, and there is no
    PDF to hand back yet."""

    def server(self, **kwargs):
        """A real server on a free port, with the temporaries it needs, cleaned up by the caller."""
        folder = tempfile.TemporaryDirectory(prefix="mdp-serve-fresh-")
        self.addCleanup(folder.cleanup)
        src = Path(folder.name) / "m.md"
        src.write_text(DOC, encoding="utf-8")
        job = presets.default_job()
        job.inputs = [str(src)]
        job.output_dir = folder.name
        httpd, _jobs = serve.make_server(job, host="127.0.0.1", port=0, **kwargs)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        return f"http://127.0.0.1:{httpd.server_address[1]}"

    def plan(self, base):
        with urllib.request.urlopen(base + "/plan.json", timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))

    def test_an_unbuilt_plan_says_its_page_count_is_a_guess(self):
        plan = self.plan(self.server())
        self.assertIn("assumed", plan["pages_source"])
        self.assertIn("/build", plan["pages_source"])
        self.assertGreater(plan["sheets"], 0)      # a plan is still offered, from the guess

    def test_a_page_count_from_the_command_line_is_labelled_as_such(self):
        plan = self.plan(self.server(pages=16))
        self.assertEqual(plan["logical_pages"], 16)
        self.assertIn("from the command line", plan["pages_source"])
        self.assertGreater(plan["sheets"], 0)

    def test_pdf_before_a_build_is_a_404(self):
        base = self.server()
        try:
            urllib.request.urlopen(base + "/pdf", timeout=60)
            self.fail("/pdf should not answer before anything is built")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 404)
            try:
                self.assertIn("nothing built yet", exc.read().decode("utf-8"))
            finally:
                exc.close()


class ServeCliTest(unittest.TestCase):
    def test_the_subcommand_exists_and_takes_a_file(self):
        from mdprint import cli
        parser = cli.build_parser()
        args = parser.parse_args(["serve", "a.md", "--port", "0", "--host", "127.0.0.1"])
        self.assertEqual(args.command, "serve")
        self.assertEqual(args.port, "0")
        self.assertEqual(args.func.__name__, "cmd_serve")

    def test_changed_job_source_or_pdf_cannot_print_the_old_proof(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "document.md"
            source.write_text(DOC)
            pdf = source.with_suffix(".pdf")
            pdf.write_bytes(b"finished")
            job = presets.default_job()
            job.inputs = [str(source)]
            server = serve.JobServer(job)
            result = pipeline.BuildResult(str(source), "pages", "", "", str(pdf), logical_pages=1)
            with patch.object(pipeline, "build_job", return_value=[result]), \
                    patch.object(printout, "print_job_results", return_value=[{"ok": True}]) as dispatch:
                self.assertTrue(server.build()["ok"])
                self.assertEqual(server.print_now(dry_run=True)[0], 200)
                dispatch.reset_mock()
                server.apply(["content.columns=2"])
                self.assertEqual(server.print_now(dry_run=True)[0], 409)
                self.assertIsNone(server.pdf_bytes())
                self.assertTrue(server.build()["ok"])
                source.write_text(DOC + "\nChanged.")
                self.assertEqual(server.print_now(dry_run=True)[0], 409)
                self.assertTrue(server.build()["ok"])
                pdf.write_bytes(b"replaced artifact")
                self.assertEqual(server.print_now(dry_run=True)[0], 409)
                dispatch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
