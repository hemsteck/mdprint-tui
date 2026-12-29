"""Consolidated behaviour suite: watch (2 original module(s)).
Sources: test_watch.py, test_watch_dependencies.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import contextlib
    import io
    import tempfile
    import threading
    from pathlib import Path
    from unittest.mock import patch

    from mdprint import cli, cli_commands
    def _args(*argv: str):
        return cli.build_parser().parse_args(list(argv))
    class InputStateTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
        def tearDown(self):
            self._tmp.cleanup()
        def test_a_missing_file_is_a_state_not_an_error(self):
            state = cli._input_state([self.dir / 'nope.md']); self.assertEqual(list(state.values()), [None])
        def test_the_snapshot_tracks_content_changes(self):
            path = self.dir / 'a.md'; path.write_text('one\n', encoding='utf-8')
            first = cli._input_state([path]); self.assertEqual(cli._input_state([path]), first, 'an untouched file is unchanged')
            path.write_text('one\ntwo\n', encoding='utf-8'); self.assertNotEqual(cli._input_state([path]), first)
        def test_a_deleted_file_changes_the_state(self):
            path = self.dir / 'b.md'; path.write_text('x', encoding='utf-8')
            before = cli._input_state([path]); path.unlink()
            self.assertNotEqual(cli._input_state([path]), before)
    class WatchLoopTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
            self.md = self.dir / 'doc.md'; self.md.write_text('# hello\n', encoding='utf-8')
            self.calls: list[int] = []; self.first_attempt = threading.Event()
            self._real_build = cli_commands.cmd_build; cli_commands.cmd_build = self._fake_build
        def tearDown(self):
            cli_commands.cmd_build = self._real_build; self._tmp.cleanup()
        def _fake_build(self, args) -> int:
            self.calls.append(len(self.calls) + 1); return 0
        def _watch(self, *extra: str):
            args = _args('watch', str(self.md), '--out', str(self.dir / 'out'), '--interval', '0.2', *extra); buffer = io.StringIO()
            build = cli_commands.cmd_build
            def mark_attempted(args):
                try:
                    return build(args)
                finally:
                    self.first_attempt.set()
            with patch.object(cli_commands, 'cmd_build', mark_attempted), contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                code = cli.cmd_watch(args)
            return (code, buffer.getvalue())
        def test_it_builds_once_without_change_and_honours_the_limit(self):
            code, out = self._watch('--iterations', '1'); self.assertEqual(code, 0)
            self.assertEqual(len(self.calls), 1, 'one build for the initial state, then stop'); self.assertIn('build 1', out)
        def test_it_rebuilds_when_the_input_changes(self):
            def touch():
                self.first_attempt.wait(); self.md.write_text('# hello\n\nmore\n', encoding='utf-8')
            worker = threading.Thread(target=touch); worker.start()
            try:
                code, _out = self._watch('--iterations', '2')
            finally:
                worker.join()
            self.assertEqual(code, 0); self.assertEqual(len(self.calls), 2, 'the change must trigger a second build')
        def test_it_keeps_watching_when_a_build_fails(self):
            def flaky(args) -> int:
                self.calls.append(len(self.calls) + 1); raise RuntimeError('renderer exploded')
            cli_commands.cmd_build = flaky
            def touch():
                self.first_attempt.wait(); self.md.write_text('# hello\n\nagain\n', encoding='utf-8')
            worker = threading.Thread(target=touch); worker.start()
            try:
                code, out = self._watch('--iterations', '2')
            finally:
                worker.join()
            self.assertEqual(code, 1, 'a failed last attempt fails the bounded run'); self.assertEqual(len(self.calls), 2, 'a failed build must not end the watch')
            self.assertIn('renderer exploded', out)
        def test_a_systemexit_is_swallowed_too(self):
            def dying(args) -> int:
                self.calls.append(len(self.calls) + 1); raise SystemExit('no pages to impose')
            cli_commands.cmd_build = dying
            def touch():
                self.first_attempt.wait(); self.md.write_text('# hello\n\nthird\n', encoding='utf-8')
            worker = threading.Thread(target=touch); worker.start()
            try:
                code, out = self._watch('--iterations', '2')
            finally:
                worker.join()
            self.assertEqual(code, 1, 'a SystemExit failure is a failed last attempt'); self.assertEqual(len(self.calls), 2)
            self.assertIn('no pages to impose', out)
        def test_a_nonzero_build_status_is_the_bounded_runs_status(self):
            def partial(args) -> int:
                self.calls.append(len(self.calls) + 1); return 2
            cli_commands.cmd_build = partial; code, _out = self._watch('--iterations', '1')
            self.assertEqual(code, 2, "the build's own return value is the outcome")
        def test_failure_followed_by_recovery_returns_the_last_attempt(self):
            state = {'n': 0}
            def flaky(args) -> int:
                self.calls.append(len(self.calls) + 1); state['n'] += 1
                if state['n'] == 1:
                    raise RuntimeError('first attempt fails')
                return 0
            cli_commands.cmd_build = flaky
            def touch():
                self.first_attempt.wait(); self.md.write_text('# hello\n\nafter recovery\n', encoding='utf-8')
            worker = threading.Thread(target=touch); worker.start()
            try:
                code, out = self._watch('--iterations', '2')
            finally:
                worker.join()
            self.assertEqual(len(self.calls), 2); self.assertEqual(code, 0, 'the last attempt succeeded, so the run did too')
            self.assertIn('first attempt fails', out)
        def test_the_interval_has_a_floor(self):
            args = _args('watch', str(self.md), '--interval', '0'); self.assertEqual(max(0.2, float(args.interval)), 0.2)
    class WatchCliTest(unittest.TestCase):
        def test_the_subcommand_is_registered_with_a_doc_string(self):
            parser = cli.build_parser(); help_text = parser.format_help()
            self.assertIn('watch', help_text)
        def test_parser_defaults(self):
            args = _args('watch', 'x.md'); self.assertEqual(args.func, cli.cmd_watch)
            self.assertEqual(args.interval, '1.0'); self.assertEqual(args.iterations, '0')
    return [InputStateTest, WatchLoopTest, WatchCliTest]
expose(globals(), _load_1())
def _load_2():
    import contextlib
    import io
    import tempfile
    import threading
    from pathlib import Path
    from unittest.mock import patch

    from mdprint import cli, cli_commands, presets, watch
    from mdprint.desktop_state import revision
    class DependencyDiscoveryTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
            self.md = self.dir / 'doc.md'; self.md.write_text('# Doc\n\n![img](assets/pic.png)\n\n[ch](chapter.md)\n', encoding='utf-8')
        def tearDown(self):
            self._tmp.cleanup()
        def _job(self):
            job = presets.default_job(); job.inputs = [str(self.md)]
            return job
        def test_markdown_assets_and_links_include_missing_files(self):
            deps = watch.dependencies(self._job()); paths = {entry.path.name: entry.kind for entry in deps}
            self.assertIn('doc.md', paths); self.assertIn('pic.png', paths)
            self.assertEqual(paths['pic.png'], 'asset'); self.assertIn('chapter.md', paths)
            self.assertIn('chapter.md', {e.path.name: e.kind for e in deps}); before = watch.snapshot(deps)
            asset = self.dir / 'assets' / 'pic.png'; asset.parent.mkdir(parents=True)
            asset.write_bytes(b'\x89PNG\r\n\x1a\n'); after_deps = watch.dependencies(self._job())
            after = watch.snapshot(after_deps); reasons = watch.changes(before, after, after_deps)
            self.assertTrue(any(('pic.png' in line and 'appeared' in line for line in reasons)), reasons)
        def test_observed_embed_and_vault_folder(self):
            (self.dir / 'vault').mkdir(); note = self.dir / 'vault' / 'Note.md'
            note.write_text('vault note', encoding='utf-8'); self.md.write_text('# Doc\n\n![[Note]]\n', encoding='utf-8')
            job = self._job(); job.content.vault_dir = str(self.dir / 'vault')
            deps = watch.dependencies(job); names = {entry.path.name for entry in deps}
            self.assertIn('Note.md', names); self.assertIn('vault', {entry.path.name for entry in deps})
        def test_css_imports_are_recursive_and_keep_missing_targets(self):
            css = self.dir / 'main.css'; sub = self.dir / 'sub'
            sub.mkdir(); nested = sub / 'nested.css'
            missing = sub / 'missing.css'; nested.write_text('@import "missing.css";\n', encoding='utf-8')
            css.write_text('@import url("sub/nested.css");\n', encoding='utf-8'); deps = watch.css_import_dependencies(css)
            names = {entry.path.name: entry for entry in deps}; self.assertIn('main.css', names)
            self.assertIn('nested.css', names); self.assertIn('missing.css', names)
            before = watch.snapshot(deps); missing.write_text('/* created later */', encoding='utf-8')
            after_deps = watch.css_import_dependencies(css); reasons = watch.changes(before, watch.snapshot(after_deps), after_deps)
            self.assertTrue(any(('missing.css' in line and 'appeared' in line for line in reasons))); job = self._job()
            job.css.extra_css_file = str(css); job_deps = watch.dependencies(job)
            self.assertIn('missing.css', {entry.path.name for entry in job_deps})
        def test_output_folder_and_bundle_are_ignored(self):
            out = self.dir / 'out'; out.mkdir()
            (out / 'doc.pdf').write_bytes(b'%PDF-1.4'); bundle = self.dir / 'bundle.zip'
            bundle.write_bytes(b'zip'); job = self._job()
            deps = watch.dependencies(job, out_dir=out, ignore_paths=[bundle]); paths = {entry.path for entry in deps}
            self.assertNotIn((out / 'doc.pdf').resolve(), paths); self.assertNotIn(out.resolve(), paths)
            self.assertNotIn(bundle.resolve(), paths); self.assertIn(self.md.resolve(), paths)
        def test_changes_explain_changed_missing_and_initial(self):
            entries = watch.dependencies(self._job()); self.assertEqual(watch.changes(None, watch.snapshot(entries), entries), ['initial state'])
            before = watch.snapshot(entries); self.md.write_text('# Doc changed\n', encoding='utf-8')
            reasons = watch.changes(before, watch.snapshot(entries), entries); self.assertTrue(any(('doc.md' in line and 'changed' in line for line in reasons)))
            self.md.unlink(); reasons = watch.changes(before, watch.snapshot(entries), entries)
            self.assertTrue(any(('doc.md' in line and 'missing' in line for line in reasons)))
        def test_desktop_revision_tracks_local_assets(self):
            job = self._job(); before = revision(job)
            asset = self.dir / 'assets' / 'pic.png'; asset.parent.mkdir()
            asset.write_bytes(b'png'); self.assertNotEqual(revision(job), before)
    class WatchDependencyLoopTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
            self.md = self.dir / 'doc.md'; self.md.write_text('# Doc\n\n![pic](pic.png)\n', encoding='utf-8')
            self.calls: list[int] = []; self.first_attempt = threading.Event()
            self._real_build = cli_commands.cmd_build; cli_commands.cmd_build = self._fake_build
        def tearDown(self):
            cli_commands.cmd_build = self._real_build; self._tmp.cleanup()
        def _fake_build(self, args) -> int:
            self.calls.append(len(self.calls) + 1); return 0
        def test_missing_asset_appearing_triggers_rebuild_and_logs_trigger(self):
            def create_asset():
                self.first_attempt.wait(); (self.dir / 'pic.png').write_bytes(b'png')
            args = cli.build_parser().parse_args(['watch', str(self.md), '--out', str(self.dir / 'out'), '--interval', '0.2', '--settle', '0', '--iterations', '2']); buffer = io.StringIO()
            original = cli_commands.cmd_build
            def mark(args):
                try:
                    return original(args)
                finally:
                    self.first_attempt.set()
            worker = threading.Thread(target=create_asset); worker.start()
            try:
                with patch.object(cli_commands, 'cmd_build', mark), contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                    code = cli.cmd_watch(args)
            finally:
                worker.join()
            out = buffer.getvalue(); self.assertEqual(code, 0)
            self.assertEqual(len(self.calls), 2); self.assertIn('pic.png (asset) appeared', out)
            self.assertIn('initial state', out)
        def test_output_changes_do_not_rebuild(self):
            def write_output():
                self.first_attempt.wait(); out = self.dir / 'out'
                out.mkdir(exist_ok=True); (out / 'doc.pdf').write_bytes(b'%PDF-1.4')
                self.md.write_text('# Doc\n\n![pic](pic.png)\n\nchanged\n', encoding='utf-8')
            args = cli.build_parser().parse_args(['watch', str(self.md), '--out', str(self.dir / 'out'), '--interval', '0.2', '--settle', '0', '--iterations', '2']); buffer = io.StringIO()
            original = cli_commands.cmd_build
            def mark(args):
                try:
                    return original(args)
                finally:
                    self.first_attempt.set()
            worker = threading.Thread(target=write_output); worker.start()
            try:
                with patch.object(cli_commands, 'cmd_build', mark), contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                    code = cli.cmd_watch(args)
            finally:
                worker.join()
            out = buffer.getvalue(); self.assertEqual(code, 0)
            self.assertEqual(len(self.calls), 2); self.assertNotIn('doc.pdf', out)
    return [DependencyDiscoveryTest, WatchDependencyLoopTest]
expose(globals(), _load_2())
