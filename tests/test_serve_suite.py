"""Consolidated behaviour suite: serve (2 original module(s)).
Sources: test_serve.py, test_serve_print.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import json
    import sys
    import tempfile
    import threading
    import urllib.error
    import urllib.request
    from pathlib import Path
    from unittest.mock import patch
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import pipeline, presets, printout, serve
    DOC = '# One\n\nText with a table.\n\nTable: Bench values\n| id | value |\n|:--:|------:|\n| a | 1 |\n\n## Two\n\nMore text.\n'
    class ServeTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            cls.dir = Path(tempfile.mkdtemp(prefix='mdp-serve-')); cls.src = cls.dir / 'm.md'
            cls.src.write_text(DOC, encoding='utf-8'); job = presets.default_job()
            job.inputs = [str(cls.src)]; job.output_dir = str(cls.dir)
            cls.httpd, cls.jobs = serve.make_server(job, host='127.0.0.1', port=0); cls.base = f'http://127.0.0.1:{cls.httpd.server_address[1]}'
            cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True); cls.thread.start()
        @classmethod
        def tearDownClass(cls):
            cls.httpd.shutdown(); cls.httpd.server_close()
            cls.thread.join(timeout=5)
        def get(self, path, want_status=200):
            try:
                with urllib.request.urlopen(self.base + path, timeout=120) as response:
                    return (response.status, response.read())
            except urllib.error.HTTPError as exc:
                self.assertEqual(exc.code, want_status, f'{path} → {exc.code}')
                try:
                    return (exc.code, exc.read())
                finally:
                    exc.close()
        def json(self, path, want_status=200):
            status, body = self.get(path, want_status); self.assertEqual(status, want_status)
            return json.loads(body.decode('utf-8'))
        def test_the_text_page_names_the_job(self):
            status, body = self.get('/'); text = body.decode('utf-8')
            self.assertEqual(status, 200); self.assertIn('mdprint —', text)
            self.assertIn('m.md', text); self.assertIn('/build', text)
        def test_the_plan_is_json_and_instant(self):
            plan = self.json('/plan.json')
            for key in ('mode', 'paper', 'columns', 'sheets', 'per_sheet', 'logical_pages', 'pages_source', 'style', 'font_notes'):
                self.assertIn(key, plan)
            self.assertTrue(plan['pages_source'])
        def test_an_unknown_route_is_a_404(self):
            status, body = self.get('/nope', want_status=404); self.assertIn('not found', body.decode('utf-8'))
        def test_a_setting_can_be_changed_from_the_url(self):
            before = self.jobs.job.content.table_rules; payload = self.json('/set?content.table_rules=cols')
            self.assertTrue(payload['ok']); self.assertIn('content.table_rules=cols', payload['applied'])
            self.assertEqual(self.jobs.job.content.table_rules, 'cols'); self.assertNotEqual(before, self.jobs.job.content.table_rules)
        def test_a_bad_setting_is_a_clear_400_not_a_crash(self):
            status, body = self.get('/set?content.table_rulez=cols', want_status=400); self.assertEqual(status, 400)
            self.assertIn('table_rules', body.decode('utf-8'))
        def test_invalid_queries_leave_the_previous_settings_intact(self):
            before = self.jobs.job.content.columns
            for bad in ('sheet.paper=invalid', 'content.columns=inf', 'content.margins_explicit=2,3'):
                with self.subTest(bad=bad):
                    self.get(f'/set?content.columns=5&{bad}', want_status=400); self.assertEqual(self.jobs.job.content.columns, before)
        def test_set_with_nothing_to_set_says_so(self):
            status, body = self.get('/set', want_status=400); self.assertIn('nothing to set', body.decode('utf-8'))
        def test_a_running_head_with_a_brace_survives_the_query_string(self):
            payload = self.json('/set?sheet.running_head=%7Bchapter%7D+%C2%B7+%7Bpage%7D%2F%7Bpages%7D'); self.assertTrue(payload['ok'])
            self.assertEqual(self.jobs.job.sheet.running_head, '{chapter} · {page}/{pages}')
        def test_build_reports_what_came_out(self):
            report = self.json('/build'); self.assertTrue(report['ok'], report)
            self.assertTrue(report['pdf'].endswith('.pdf')); self.assertGreater(report['logical_pages'], 0)
            self.assertGreaterEqual(report['sheets'], 1); self.assertTrue(report['engine'], 'the report says which engine rendered it')
        def test_preflight_profile_endpoint(self):
            report = self.json('/build'); self.assertTrue(report['ok'], report)
            payload = self.json('/preflight?profile=proof'); self.assertTrue(payload['ok'])
            self.assertEqual(payload['profile']['profile'], 'proof'); status, body = self.get('/preflight?profile=missing', want_status=400)
            self.assertEqual(status, 400); self.assertIn('Unknown preflight profile', body.decode('utf-8'))
        def test_the_pdf_comes_back(self):
            status, body = self.get('/pdf'); self.assertEqual(status, 200)
            self.assertTrue(body.startswith(b'%PDF'), body[:20])
        def test_the_plan_now_knows_the_page_count(self):
            plan = self.json('/plan.json'); self.assertEqual(plan['pages_source'], 'from the build')
            self.assertGreater(plan['logical_pages'], 0); self.assertEqual(plan['blank_slots'], plan['padded_pages'] - plan['logical_pages'])
    class FreshPlanTest(unittest.TestCase):
        def server(self, **kwargs):
            folder = tempfile.TemporaryDirectory(prefix='mdp-serve-fresh-'); self.addCleanup(folder.cleanup)
            src = Path(folder.name) / 'm.md'; src.write_text(DOC, encoding='utf-8')
            job = presets.default_job(); job.inputs = [str(src)]
            job.output_dir = folder.name; httpd, _jobs = serve.make_server(job, host='127.0.0.1', port=0, **kwargs)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True); thread.start()
            self.addCleanup(thread.join, 5); self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown); return f'http://127.0.0.1:{httpd.server_address[1]}'
        def plan(self, base):
            with urllib.request.urlopen(base + '/plan.json', timeout=60) as response:
                return json.loads(response.read().decode('utf-8'))
        def test_an_unbuilt_plan_says_its_page_count_is_a_guess(self):
            plan = self.plan(self.server()); self.assertIn('assumed', plan['pages_source'])
            self.assertIn('/build', plan['pages_source']); self.assertGreater(plan['sheets'], 0)
        def test_a_page_count_from_the_command_line_is_labelled_as_such(self):
            plan = self.plan(self.server(pages=16)); self.assertEqual(plan['logical_pages'], 16)
            self.assertIn('from the command line', plan['pages_source']); self.assertGreater(plan['sheets'], 0)
        def test_pdf_before_a_build_is_a_404(self):
            base = self.server()
            try:
                urllib.request.urlopen(base + '/pdf', timeout=60); self.fail('/pdf should not answer before anything is built')
            except urllib.error.HTTPError as exc:
                self.assertEqual(exc.code, 404)
                try:
                    self.assertIn('nothing built yet', exc.read().decode('utf-8'))
                finally:
                    exc.close()
    class ServeCliTest(unittest.TestCase):
        def test_the_subcommand_exists_and_takes_a_file(self):
            from mdprint import cli
            parser = cli.build_parser(); args = parser.parse_args(['serve', 'a.md', '--port', '0', '--host', '127.0.0.1'])
            self.assertEqual(args.command, 'serve'); self.assertEqual(args.port, '0')
            self.assertEqual(args.func.__name__, 'cmd_serve')
        def test_changed_job_source_or_pdf_cannot_print_the_old_proof(self):
            with tempfile.TemporaryDirectory() as folder:
                source = Path(folder) / 'document.md'; source.write_text(DOC)
                pdf = source.with_suffix('.pdf'); pdf.write_bytes(b'finished')
                job = presets.default_job(); job.inputs = [str(source)]
                server = serve.JobServer(job); result = pipeline.BuildResult(str(source), 'pages', '', '', str(pdf), logical_pages=1)
                with patch.object(pipeline, 'build_job', return_value=[result]), patch.object(printout, 'print_job_results', return_value=[{'ok': True}]) as dispatch:
                    self.assertTrue(server.build()['ok']); self.assertEqual(server.print_now(dry_run=True)[0], 200)
                    dispatch.reset_mock(); server.apply(['content.columns=2'])
                    self.assertEqual(server.print_now(dry_run=True)[0], 409); self.assertIsNone(server.pdf_bytes())
                    self.assertTrue(server.build()['ok']); source.write_text(DOC + '\nChanged.')
                    self.assertEqual(server.print_now(dry_run=True)[0], 409); self.assertTrue(server.build()['ok'])
                    pdf.write_bytes(b'replaced artifact'); self.assertEqual(server.print_now(dry_run=True)[0], 409)
                    dispatch.assert_not_called()
    return [ServeTest, FreshPlanTest, ServeCliTest]
expose(globals(), _load_1())
def _load_2():
    import json
    import os
    import sys
    import tempfile
    import threading
    import urllib.error
    import urllib.request
    from pathlib import Path
    from unittest import mock
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import presets, serve
    DOC = '# One\n\nJust a line of text.\n'
    def _server(printer='Test Printer'):
        folder = tempfile.TemporaryDirectory(prefix='mdp-serve-print-'); src = Path(folder.name) / 'm.md'
        src.write_text(DOC, encoding='utf-8'); job = presets.default_job()
        job.inputs = [str(src)]; job.output_dir = folder.name
        httpd, jobs = serve.make_server(job, host='127.0.0.1', port=0, printer=printer); thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start(); return (folder, httpd, jobs, thread, f'http://127.0.0.1:{httpd.server_address[1]}')
    def _get(base, path):
        try:
            with urllib.request.urlopen(base + path, timeout=180) as response:
                return (response.status, response.read())
        except urllib.error.HTTPError as exc:
            try:
                return (exc.code, exc.read())
            finally:
                exc.close()
    class PrintBeforeBuildTest(unittest.TestCase):
        def setUp(self):
            self._folder, self.httpd, self.jobs, self.thread, self.base = _server(); self.addCleanup(self.thread.join, 5)
            self.addCleanup(self.httpd.server_close); self.addCleanup(self.httpd.shutdown)
            self.addCleanup(self._folder.cleanup)
        def test_print_before_a_build_is_404_with_a_clear_line(self):
            status, body = _get(self.base, '/print'); self.assertEqual(status, 404)
            self.assertIn('nothing built yet', body.decode('utf-8'))
        def test_print_before_a_build_never_prints(self):
            with mock.patch('mdprint.printout.print_pdf') as stub:
                status, _body = _get(self.base, '/print')
            self.assertEqual(status, 404); stub.assert_not_called()
    class PrintAfterBuildTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            cls._folder, cls.httpd, cls.jobs, cls.thread, cls.base = _server(); report = cls.jobs.build()
            assert report['ok'], report
        @classmethod
        def tearDownClass(cls):
            cls.httpd.shutdown(); cls.httpd.server_close()
            cls.thread.join(timeout=5); cls._folder.cleanup()
        def test_print_reports_the_printer_name_and_the_exit_status(self):
            fake = {'tool': 'sumatrapdf', 'paper': 'A4', 'printer': 'Test Printer', 'command': ['SumatraPDF.exe', '-print-to', 'Test Printer', 'x.pdf'], 'dry_run': False, 'exit': 0}
            with mock.patch('mdprint.printout.print_pdf', return_value=fake) as stub:
                status, body = _get(self.base, '/print')
            self.assertEqual(status, 200); payload = json.loads(body.decode('utf-8'))
            self.assertTrue(payload['ok'], payload); self.assertEqual(payload['printer'], 'Test Printer')
            self.assertEqual(payload['status'], 'exit 0'); self.assertEqual(payload['tool'], 'sumatrapdf')
            self.assertTrue(stub.called, 'the endpoint must go through printout.print_pdf'); _args, kwargs = stub.call_args
            self.assertEqual(kwargs.get('printer'), 'Test Printer'); self.assertEqual(kwargs.get('paper'), 'A4')
        def test_a_failing_printer_is_a_500_not_a_traceback(self):
            with mock.patch('mdprint.printout.print_pdf', side_effect=RuntimeError('printer jammed')):
                status, body = _get(self.base, '/print')
            self.assertEqual(status, 500); payload = json.loads(body.decode('utf-8'))
            self.assertFalse(payload['ok']); self.assertIn('printer jammed', payload['error'])
            self.assertNotIn('Traceback', body.decode('utf-8'))
        def test_serve_uses_the_one_print_path_of_the_cli(self):
            report = {'ok': True, 'pdf': 'x.pdf', 'tool': 'sumatrapdf', 'printer': 'Test Printer', 'paper': 'A4', 'command': 'sumatra -print-to Test Printer', 'dry_run': False, 'status': 'exit 0', 'message': 'sent'}
            with mock.patch('mdprint.printout.print_job_results', return_value=[report]) as stub:
                status, body = _get(self.base, '/print')
            self.assertEqual(status, 200); self.assertTrue(stub.called, 'serve must call printout.print_job_results, not its own copy')
            self.assertEqual(json.loads(body.decode('utf-8'))['status'], 'exit 0')
        def test_dry_run_previews_the_command_without_printing(self):
            with mock.patch('mdprint.printout.find_sumatra', return_value=Path('SumatraPDF.exe')), mock.patch('mdprint.printout.subprocess.run') as send:
                status, body = _get(self.base, '/print?dry=1')
            send.assert_not_called(); self.assertEqual(status, 200)
            payload = json.loads(body.decode('utf-8')); self.assertTrue(payload['ok'], payload)
            self.assertIn('dry run', payload['status']); self.assertIn('noscale', payload['results'][0]['command'])
            self.assertIn('simplex', payload['results'][0]['command'])
        @unittest.skipUnless(os.name == 'nt', 'Windows shell print backend')
        def test_a_named_printer_is_refused_by_the_shell_backend_here(self):
            from mdprint import printout
            if printout.find_sumatra() is not None:
                self.skipTest('SumatraPDF is installed — the request is representable')
            status, body = _get(self.base, '/print?dry=1'); self.assertEqual(status, 500)
            payload = json.loads(body.decode('utf-8')); self.assertFalse(payload['ok'])
            self.assertIn('cannot choose a printer', payload['error']); self.assertNotIn('Traceback', body.decode('utf-8'))
    class ServePrintCliTest(unittest.TestCase):
        def test_the_serve_parser_takes_a_printer(self):
            from mdprint import cli
            args = cli.build_parser().parse_args(['serve', 'a.md', '--port', '0', '--printer', 'ACME LJ']); self.assertEqual(args.printer, 'ACME LJ')
            self.assertEqual(args.copies, 1)
    return [PrintBeforeBuildTest, PrintAfterBuildTest, ServePrintCliTest]
expose(globals(), _load_2())
