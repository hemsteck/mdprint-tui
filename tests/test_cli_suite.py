"""Consolidated behaviour suite: cli (7 original module(s)).
Sources: test_cli.py, test_cli_integrations.py, test_cli_precedence.py, test_explain.py, test_lint.py, test_printlog.py, test_workflow.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import contextlib
    import io
    import json
    import os
    import sys
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from unittest import mock

    from mdprint import presets, render
    from mdprint.cli import main
    FIXTURES = Path(__file__).resolve().parent / 'fixtures'
    def render_ok() -> bool:
        return render.find_browser() is not None
    def run_cli(*argv: str) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(list(argv))
        return (code, buffer.getvalue())
    class LaunchTest(unittest.TestCase):
        def desktop(self):
            run = mock.Mock(return_value=0); desktop = mock.patch.dict(sys.modules, {'mdprint.qt_gui.app': SimpleNamespace(run=run)})
            platform = mock.patch.dict(os.environ, QT_QPA_PLATFORM='offscreen')
            for context in (desktop, platform):
                context.start(); self.addCleanup(context.stop)
            return run
        def test_bare_launch_opens_the_desktop(self):
            run = self.desktop(); self.assertEqual(main([]), 0)
            run.assert_called_once_with(inputs=[], job_path=None, style_dir=None, theme_name=None)
        def test_explicit_launch_passes_the_document_and_options(self):
            run = self.desktop()
            for command in ('gui', 'gui-qt'):
                self.assertEqual(main([command, 'note.md', '--job', 'job.json', '--theme', 'dark', '--style-dir', 'styles']), 0)
            expected = mock.call(inputs=['note.md'], job_path='job.json', style_dir='styles', theme_name='dark'); self.assertEqual(run.call_args_list, [expected, expected])
        def test_no_display_gives_actionable_help(self):
            with mock.patch.object(sys, 'platform', 'linux'), mock.patch.dict(os.environ, {}, clear=True):
                code, message = run_cli()
            self.assertEqual(code, 1); self.assertIn('no display', message)
            self.assertIn('mdprint --help', message)
        def test_automation_never_opens_a_window(self):
            run = self.desktop()
            for command in (('--version',), ('plan', 'note.md'), ('settings',)):
                self.assertEqual(run_cli(*command)[0], 0)
            run.assert_not_called()
    class CliTest_cli(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self._old = os.environ.get('MDPRINT_PRESETS')
            self._old_locks = os.environ.get('MDPRINT_LOCKS'); os.environ['MDPRINT_PRESETS'] = str(Path(self._tmp.name) / 'presets.json')
            os.environ['MDPRINT_LOCKS'] = str(Path(self._tmp.name) / 'locks.json')
        def tearDown(self):
            for key, old in (('MDPRINT_PRESETS', self._old), ('MDPRINT_LOCKS', self._old_locks)):
                if old is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = old
            self._tmp.cleanup()
        def test_default_build_targets_a4_single_page(self):
            code, out = run_cli('plan', 'example.md'); self.assertEqual(code, 0)
            self.assertIn('A4', out); self.assertIn('210.0', out)
            self.assertIn('pages', out)
        def test_imposition_flag_supplies_layout(self):
            code, out = run_cli('plan', 'example.md', '--imposition', 'a7-booklet-a4'); self.assertEqual(code, 0)
            self.assertIn('booklet', out); self.assertIn('74.25', out)
        def test_preset_flag_with_override(self):
            code, out = run_cli('plan', 'example.md', '--imposition', 'a4-1sheet', '--columns', '3'); self.assertEqual(code, 0)
            self.assertIn('3 columns', out)
        def test_presets_listing_marks_builtins(self):
            code, out = run_cli('presets'); self.assertEqual(code, 0)
            self.assertIn('a4-1sheet', out); self.assertIn('built-in', out)
            self.assertIn('Preset file', out)
        def test_presets_json_round_trips(self):
            code, out = run_cli('presets', '--json'); self.assertEqual(code, 0)
            blob = json.loads(out); self.assertIn('a4-1sheet', blob)
            self.assertNotIn('inputs', blob['a4-1sheet']); self.assertEqual(blob['a4-1sheet']['sheet']['paper'], 'A4')
        def test_preset_save_from_options(self):
            code, out = run_cli('preset-save', 'cli-preset', '--kind', 'style', '--columns', '3', '--paper', 'A5', '--body-size', '8.5'); self.assertEqual(code, 0)
            self.assertIn('cli-preset', out); saved = presets.get_preset('cli-preset')
            self.assertEqual(saved.content.columns, 3); self.assertEqual(saved.content.body_size_pt, 8.5)
            self.assertEqual(saved.sheet.paper, 'A4'); self.assertEqual(saved.inputs, [])
        def test_guides_overlay_flag_reaches_the_job(self):
            code, out = run_cli('preset-save', 'overlay-probe', '--kind', 'imposition', '--guides-overlay'); self.assertEqual(code, 0)
            self.assertEqual(presets.get_preset('overlay-probe').sheet.guides_overlay, 'area+columns+cells', 'no value -> the useful default level'); code, out = run_cli('preset-save', 'overlay-all', '--kind', 'imposition', '--guides-overlay', 'all')
            self.assertEqual(code, 0); self.assertEqual(presets.get_preset('overlay-all').sheet.guides_overlay, 'all')
            code, out = run_cli('preset-save', 'overlay-area', '--kind', 'imposition', '--guides-overlay', 'area'); self.assertEqual(code, 0)
            self.assertEqual(presets.get_preset('overlay-area').sheet.guides_overlay, 'area'); code, out = run_cli('preset-save', 'plain-probe', '--kind', 'imposition')
            self.assertEqual(code, 0); self.assertEqual(presets.get_preset('plain-probe').sheet.guides_overlay, 'off')
        def test_preset_delete_and_protection(self):
            run_cli('preset-save', 'cli-preset', '--kind', 'style'); code, out = run_cli('preset-delete', 'cli-preset')
            self.assertEqual(code, 0); self.assertNotIn('cli-preset', presets.user_presets())
            code, out = run_cli('preset-delete', 'a4-1sheet'); self.assertEqual(code, 1, 'built-ins must not be deletable')
            self.assertIn('built-in preset', out)
        def test_preset_export_and_import(self):
            run_cli('preset-save', 'tour', '--kind', 'style', '--columns', '2'); share = Path(self._tmp.name) / 'share.json'
            code, out = run_cli('preset-export', str(share)); self.assertEqual(code, 0)
            self.assertTrue(share.is_file()); presets.delete_preset('tour')
            code, out = run_cli('preset-import', str(share)); self.assertEqual(code, 0)
            self.assertEqual(presets.get_preset('tour').content.columns, 2)
        def test_preset_export_selection(self):
            run_cli('preset-save', 'eins', '--kind', 'style', '--columns', '1'); run_cli('preset-save', 'zwei', '--kind', 'style', '--columns', '2')
            share = Path(self._tmp.name) / 'one.json'; run_cli('preset-export', str(share), '--name', 'zwei')
            blob = json.loads(share.read_text(encoding='utf-8')); self.assertEqual(list(blob['presets']), ['zwei'])
        def test_styles_command_still_works(self):
            code, out = run_cli('styles'); self.assertEqual(code, 0)
            self.assertGreater(len(out.splitlines()), 5)
        def test_locks_list_lock_unlock_clear(self):
            code, out = run_cli('locks'); self.assertEqual(code, 0)
            self.assertIn('none', out); code, out = run_cli('locks', '--lock', 'content.columns')
            self.assertEqual(code, 0); self.assertIn('content.columns', out)
            self.assertEqual(presets.load_locks(), {'content.columns'}); code, out = run_cli('locks', '--lock', 'sheet.paper', '--unlock', 'content.columns')
            self.assertEqual(code, 0); self.assertEqual(presets.load_locks(), {'sheet.paper'})
            code, out = run_cli('locks', '--clear'); self.assertEqual(code, 0)
            self.assertEqual(presets.load_locks(), set())
        def test_locks_rejects_unknown_field(self):
            code, out = run_cli('locks', '--lock', 'gibts.nicht'); self.assertEqual(code, 2)
            self.assertIn('unknown field', out); self.assertEqual(presets.load_locks(), set())
        @unittest.skipUnless(render_ok(), 'no Chromium/Edge for rendering')
        def test_swatch_command_renders(self):
            out_dir = Path(self._tmp.name) / 'sw'; code, out = run_cli('swatch', '--style', 't-plain', '--style-dir', str(FIXTURES / 'styles'), '--out', str(out_dir))
            self.assertEqual(code, 0, out); pngs = list(out_dir.glob('swatch_*.png'))
            self.assertEqual(len(pngs), 1, out); self.assertIn('Style samples', out)
            code, out2 = run_cli('swatch', '--style', 't-plain', '--style-dir', str(FIXTURES / 'styles'), '--out', str(out_dir)); self.assertEqual(code, 0)
            self.assertEqual(len(list(out_dir.glob('swatch_*.png'))), 1)
        def test_swatch_reports_unknown_style(self):
            code, out = run_cli('swatch', '--style', 'gibtsnicht', '--style-dir', str(FIXTURES / 'styles'), '--out', str(Path(self._tmp.name) / 'sw2')); self.assertEqual(code, 2)
            self.assertIn('no matching style', out)
    class SetLayerTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self._old = os.environ.get('MDPRINT_PRESETS')
            self._old_locks = os.environ.get('MDPRINT_LOCKS'); os.environ['MDPRINT_PRESETS'] = str(Path(self._tmp.name) / 'presets.json')
            os.environ['MDPRINT_LOCKS'] = str(Path(self._tmp.name) / 'locks.json')
        def tearDown(self):
            for key, old in (('MDPRINT_PRESETS', self._old), ('MDPRINT_LOCKS', self._old_locks)):
                if old is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = old
            self._tmp.cleanup()
        def plan(self, *argv: str) -> tuple[int, str]:
            return run_cli('plan', 'example.md', *argv)
        def job_file(self) -> Path:
            path = Path(self._tmp.name) / 'job.json'; presets.get_preset('a4-1sheet').save(path)
            return path
        def test_set_applies_on_top_of_a_preset(self):
            code, out = self.plan('--imposition', 'a4-1sheet', '--set', 'content.columns=3'); self.assertEqual(code, 0, out)
            self.assertIn('(3 columns)', out)
        def test_set_applies_on_top_of_a_job_file(self):
            code, out = self.plan('--job', str(self.job_file()), '--set', 'content.columns=3'); self.assertEqual(code, 0, out)
            self.assertIn('(3 columns)', out)
        def test_an_explicit_flag_beats_set(self):
            code, out = self.plan('--imposition', 'a4-1sheet', '--set', 'content.columns=3', '--columns', '2'); self.assertEqual(code, 0, out)
            self.assertIn('(2 columns)', out)
        def test_an_explicit_flag_beats_set_on_a_job_file(self):
            code, out = self.plan('--job', str(self.job_file()), '--set', 'content.columns=3', '--columns', '2'); self.assertEqual(code, 0, out)
            self.assertIn('(2 columns)', out)
        def test_a_typo_still_suggests_the_near_miss_with_a_preset(self):
            with self.assertRaises(SystemExit) as caught:
                self.plan('--imposition', 'a4-1sheet', '--set', 'content.table_rule=cols')
            self.assertIn('content.table_rules', str(caught.exception))
        def test_a_typo_still_suggests_the_near_miss_with_a_job_file(self):
            with self.assertRaises(SystemExit) as caught:
                self.plan('--job', str(self.job_file()), '--set', 'content.table_rule=cols')
            self.assertIn('content.table_rules', str(caught.exception))
    class OutputContractTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
            self.md = self.dir / 'a.md'; self.md.write_text('# Title\n\nSome words for the page.\n', encoding='utf-8')
        def tearDown(self):
            self._tmp.cleanup()
        def run_split(self, *argv: str) -> tuple[int, str, str]:
            out, err = (io.StringIO(), io.StringIO())
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(list(argv))
            return (code, out.getvalue(), err.getvalue())
        def common(self, *extra: str) -> list[str]:
            return ['build', str(self.md), '--style', 't-plain', '--style-dir', str(FIXTURES / 'styles'), '--paper', 'A4', '--mode', 'pages', '--columns', '1', '--out', str(self.dir / 'out'), *extra]
        @unittest.skipUnless(render_ok(), 'no Chromium/Edge for rendering')
        def test_build_json_is_one_document(self):
            for extra in (('--json',), ('--json', '--quiet'), ('--json', '--proof', '--bundle', str(self.dir / 'b.zip'))):
                with self.subTest(extra=extra):
                    code, out, err = self.run_split(*self.common(*extra)); self.assertEqual(code, 0, err)
                    payload = json.loads(out); self.assertIsInstance(payload, list)
                    self.assertTrue(payload[0]['print_pdf']); self.assertTrue(Path(payload[0]['print_pdf']).is_file())
        @unittest.skipUnless(render_ok(), 'no Chromium/Edge for rendering')
        def test_mixed_batch_names_failed_source(self):
            missing = self.dir / 'missing.md'; argv = ['build', str(self.md), str(missing), '--no-combine', '--style', 't-plain', '--style-dir', str(FIXTURES / 'styles'), '--paper', 'A4', '--mode', 'pages', '--columns', '1', '--quiet', '--json', '--out', str(self.dir / 'out2')]
            code, out, err = self.run_split(*argv); self.assertEqual(code, 1)
            self.assertIn('missing.md', err); self.assertIn('FAILED', err)
            payload = json.loads(out); self.assertEqual(len(payload), 2)
            ok = [p for p in payload if p['print_pdf']]; bad = [p for p in payload if not p['print_pdf']]
            self.assertEqual(len(ok), 1); self.assertTrue(Path(ok[0]['print_pdf']).is_file())
            self.assertIn('missing.md', bad[0]['source']); self.assertTrue(any(('ERROR' in w for w in bad[0]['warnings'])))
    return [LaunchTest, CliTest_cli, SetLayerTest, OutputContractTest]
expose(globals(), _load_1())
def _load_2():
    import contextlib
    import io
    import os
    import tempfile
    from pathlib import Path
    from unittest.mock import patch

    from mdprint import ai_styles, github_import, presets
    from mdprint.cli import main
    def run_cli(*argv: str) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(list(argv))
        return (code, buffer.getvalue())
    class CliGithubTest(unittest.TestCase):
        def test_search_prints_numbered_results_and_json(self):
            results = [{'full_name': 'hemsteck/mdprint-tui', 'description': 'Markdown printer', 'stargazers_count': 7}]
            with patch.object(github_import, 'search_repositories', return_value=results):
                code, out = run_cli('github', '--search', 'mdprint'); self.assertEqual(code, 0)
                self.assertIn('1. hemsteck/mdprint-tui', out); self.assertIn('Markdown printer', out)
                code, out = run_cli('github', '--search', 'mdprint', '--json'); self.assertEqual(code, 0)
                self.assertIn('"full_name": "hemsteck/mdprint-tui"', out)
        def test_fetch_defaults_to_readme_and_all_flag_requests_all(self):
            fetched = {'owner': 'o', 'repo': 'r', 'branch': 'main', 'commit': 'abcdef1234567890', 'root': '/tmp/r', 'files': ['/tmp/r/README.md'], 'assets': [], 'paths': ['README.md'], 'readme': 'README.md', 'mode': 'readme'}; calls = []
            def fake_fetch(reference, mode='readme', **kwargs):
                calls.append((reference, mode, kwargs)); return fetched
            with patch.object(github_import, 'fetch_repository', side_effect=fake_fetch):
                code, out = run_cli('github', 'owner/repo', '--dest', '/tmp/r'); self.assertEqual(code, 0)
                self.assertIn('Fetched 1 Markdown file', out); self.assertEqual(calls[-1][1], 'readme')
                code, _out = run_cli('github', 'https://github.com/o/r/tree/dev/docs', '--all', '--branch', 'dev', '--subdir', 'docs'); self.assertEqual(code, 0)
                self.assertEqual(calls[-1][1], 'all'); self.assertEqual(calls[-1][2]['branch'], 'dev')
                self.assertEqual(calls[-1][2]['subdir'], 'docs')
        def test_build_flag_combines_fetched_markdown_and_builds_into_outdir(self):
            from types import SimpleNamespace
            from unittest.mock import patch as mock_patch

            from mdprint import pipeline
            with tempfile.TemporaryDirectory() as tmp:
                first = Path(tmp) / 'fetched' / 'README.md'; second = Path(tmp) / 'fetched' / 'docs' / 'b.md'
                fetched = {'owner': 'o', 'repo': 'r', 'branch': 'main', 'commit': 'abc12345', 'root': str(first.parent), 'files': [str(first), str(second)], 'assets': [], 'paths': ['README.md', 'docs/b.md']}; seen = {}
                def fake_build(job, style=None):
                    seen['job'] = job; seen['style'] = style
                    result = SimpleNamespace(source=str(first), print_pdf=str(Path(tmp) / 'out.pdf'), warnings=[], summary=lambda: '2 pages'); return [result]
                with patch.object(github_import, 'fetch_repository', return_value=fetched), mock_patch.object(pipeline, 'build_job', side_effect=fake_build):
                    code, out = run_cli('github', 'owner/repo', '--all', '--build', tmp, '--style', '01-ieee-compact')
                self.assertEqual(code, 0); self.assertTrue(seen['job'].combine)
                self.assertEqual(seen['job'].inputs, [str(first), str(second)]); self.assertEqual(seen['job'].output_dir, tmp)
                self.assertEqual(seen['job'].css.style_id, '01-ieee-compact'); self.assertIn('2 pages', out)
        def test_multiple_repositories_are_fetched_combined_and_built(self):
            from types import SimpleNamespace
            from unittest.mock import patch as mock_patch

            from mdprint import pipeline
            with tempfile.TemporaryDirectory() as tmp:
                first = Path(tmp) / 'a' / 'README.md'; second = Path(tmp) / 'b' / 'docs.md'
                combined = {'repositories': [{'owner': 'one', 'repo': 'alpha', 'branch': 'main', 'commit': 'abc12345', 'root': str(first.parent), 'files': [str(first)], 'assets': []}, {'owner': 'two', 'repo': 'beta', 'branch': 'main', 'commit': 'def67890', 'root': str(second.parent), 'files': [str(second)], 'assets': []}], 'files': [str(first), str(second)], 'assets': [], 'paths': ['README.md'], 'mode': 'all'}; seen = {}
                def fake_build(job, style=None):
                    seen['job'] = job; return [SimpleNamespace(source=str(first), print_pdf=str(Path(tmp) / 'out.pdf'), warnings=[], summary=lambda: 'ok')]
                with patch.object(github_import, 'fetch_repositories', return_value=combined), mock_patch.object(pipeline, 'build_job', side_effect=fake_build):
                    code, out = run_cli('github', 'one/alpha', 'two/beta', '--all', '--build', tmp)
                self.assertEqual(code, 0); self.assertTrue(seen['job'].combine)
                self.assertEqual(seen['job'].inputs, [str(first), str(second)]); self.assertIn('from 2 repositories', out)
                self.assertIn('one/alpha', out); self.assertIn('two/beta', out)
        def test_errors_and_missing_argument_return_two(self):
            code, out = run_cli('github'); self.assertEqual(code, 2)
            self.assertIn('Give a repository link', out)
            with patch.object(github_import, 'fetch_repository', side_effect=github_import.GitHubError('not found')):
                code, out = run_cli('github', 'owner/missing'); self.assertEqual(code, 2)
                self.assertIn('GitHub import failed: not found', out)
    class CliAIStyleTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.addCleanup(self._tmp.cleanup)
            self._old = os.environ.get('MDPRINT_PRESETS'); self._old_history = os.environ.get('MDPRINT_AI_HISTORY')
            self._old_providers = os.environ.get('MDPRINT_AI_PROVIDERS'); self.addCleanup(self._restore)
            os.environ['MDPRINT_PRESETS'] = str(Path(self._tmp.name) / 'presets.json'); os.environ['MDPRINT_AI_HISTORY'] = str(Path(self._tmp.name) / 'ai-history.json')
            os.environ['MDPRINT_AI_PROVIDERS'] = str(Path(self._tmp.name) / 'ai-providers.json')
        def _restore(self):
            if self._old is None:
                os.environ.pop('MDPRINT_PRESETS', None)
            else:
                os.environ['MDPRINT_PRESETS'] = self._old
            if self._old_history is None:
                os.environ.pop('MDPRINT_AI_HISTORY', None)
            else:
                os.environ['MDPRINT_AI_HISTORY'] = self._old_history
            if self._old_providers is None:
                os.environ.pop('MDPRINT_AI_PROVIDERS', None)
            else:
                os.environ['MDPRINT_AI_PROVIDERS'] = self._old_providers
        def _result(self):
            return {'name': 'Warm Handout', 'description': 'Warm academic handout', 'rationale': 'Serif body', 'request': 'warm academic handout', 'settings': {'content.body_size_pt': '11'}, 'warnings': [], 'job': presets.default_job(), 'model': 'test-model', 'base_url': 'http://localhost'}
        def test_preview_then_save_creates_format_preset(self):
            calls = []
            def fake_generate(description, **kwargs):
                calls.append((description, kwargs)); return self._result()
            with patch.object(ai_styles, 'generate_style_preset', side_effect=fake_generate):
                code, out = run_cli('ai-style', 'warm', 'academic', 'handout'); self.assertEqual(code, 0)
                self.assertEqual(calls[0][0], 'warm academic handout'); self.assertIn('Name: Warm Handout', out)
                self.assertIn('Nothing saved yet', out); self.assertNotIn('Warm Handout', presets.all_presets())
                code, out = run_cli('ai-style', 'warm academic handout', '--save', '--name', 'My Warm Style'); self.assertEqual(code, 0)
                self.assertIn('Saved style preset: My Warm Style', out); self.assertIn('My Warm Style', presets.all_presets())
                self.assertIn('My Warm Style', presets.presets_of_kind('format')); code, out = run_cli('ai-style', 'warm academic handout', '--save', '--name', 'My Warm Style')
                self.assertEqual(code, 2); self.assertIn('use --force', out)
                code, out = run_cli('ai-style', 'warm academic handout', '--save', '--name', 'My Warm Style', '--force'); self.assertEqual(code, 0)
        def test_refine_flag_calls_refinement_after_generation(self):
            calls = []
            def fake_generate(description, **kwargs):
                calls.append(('generate', description)); return self._result()
            def fake_refine(previous, feedback, **kwargs):
                calls.append(('refine', feedback)); refined = self._result()
                refined['name'] = 'Refined Handout'; refined['feedback'] = feedback
                refined['revision'] = 1; return refined
            with patch.object(ai_styles, 'generate_style_preset', side_effect=fake_generate), patch.object(ai_styles, 'refine_style_preset', side_effect=fake_refine):
                code, out = run_cli('ai-style', 'warm handout', '--refine', 'more contrast')
            self.assertEqual(code, 0); self.assertEqual([kind for kind, _text in calls], ['generate', 'generate', 'generate', 'refine'])
            self.assertEqual(calls[0], ('generate', 'warm handout')); self.assertEqual(calls[-1], ('refine', 'more contrast'))
            self.assertIn('Candidate 1:', out); self.assertIn('Candidate 3:', out)
            self.assertIn('Name: Refined Handout', out); self.assertIn('Refinement 1: more contrast', out)
        def test_candidates_compare_and_pick(self):
            def fake_candidates(description, count=2, **kwargs):
                first = self._result(); second = self._result()
                second['name'] = 'Cool Handout'; second['settings'] = {'css.var.body-size': '12pt'}
                first['candidate'], second['candidate'] = (1, 2); return [first, second]
            with patch.object(ai_styles, 'generate_style_candidates', side_effect=fake_candidates):
                code, out = run_cli('ai-style', 'warm handout', '--candidates', '2', '--pick', '2'); self.assertEqual(code, 0)
                self.assertIn('Candidate 1: Warm Handout', out); self.assertIn('Candidate 2: Cool Handout', out)
                self.assertIn('Name: Cool Handout', out); code, out = run_cli('ai-style', 'warm handout', '--candidates', '2', '--pick', '3')
                self.assertEqual(code, 2); self.assertIn('out of range', out)
                code, out = run_cli('ai-style', 'warm handout', '--candidates', '2', '--json'); self.assertEqual(code, 0)
                self.assertIn('"picked": 1', out); self.assertIn('"candidates"', out)
        def test_prompt_presets_history_and_restore(self):
            preset = ai_styles.prompt_preset('warm-academic'); calls = []
            def fake_generate(description, **kwargs):
                calls.append(description); return self._result()
            with patch.object(ai_styles, 'generate_style_preset', side_effect=fake_generate):
                code, out = run_cli('ai-style', '--list-prompts'); self.assertEqual(code, 0)
                self.assertIn('warm-academic', out); code, out = run_cli('ai-style', '--prompt-preset', 'warm-academic')
                self.assertEqual(code, 0); self.assertEqual(calls[0], preset['description'])
                code, out = run_cli('ai-style', '--prompt-preset', 'missing'); self.assertEqual(code, 2)
                self.assertIn('Unknown prompt preset', out); code, out = run_cli('ai-style', '--history')
                self.assertEqual(code, 0); self.assertIn('Warm Handout', out)
                code, out = run_cli('ai-style', '--restore', '1', '--json'); self.assertEqual(code, 0)
                self.assertIn('"name": "Warm Handout"', out); self.assertIn('"content.body_size_pt"', out)
                self.assertIn('11.0', out); code, out = run_cli('ai-style', '--restore', '9')
                self.assertEqual(code, 2); self.assertIn('out of range', out)
                code, out = run_cli('ai-style', '--restore', '1', '--save', '--name', 'Restored Style'); self.assertEqual(code, 0)
                self.assertIn('Saved style preset: Restored Style', out)
        def test_provider_save_list_fetch_models_and_delete(self):
            from mdprint import ai_providers
            code, out = run_cli('ai-style', '--save-provider', 'OpenAI', '--base-url', 'https://api.openai.com/v1', '--model', 'gpt-4o-mini', '--api-key', 'sk-secret'); self.assertEqual(code, 0)
            self.assertIn('Saved provider: OpenAI', out); self.assertNotIn('sk-secret', out)
            saved = ai_providers.get_provider('OpenAI'); self.assertEqual(saved['api_key'], 'sk-secret')
            self.assertEqual(saved['model'], 'gpt-4o-mini'); code, out = run_cli('ai-style', '--list-providers')
            self.assertEqual(code, 0); self.assertIn('OpenAI', out)
            self.assertIn('API key saved', out); self.assertNotIn('sk-secret', out)
            seen = []
            def fake_models(**kwargs):
                seen.append(kwargs); return ['gpt-4o-mini', 'gpt-4o']
            with patch.object(ai_styles, 'list_models', side_effect=fake_models):
                code, out = run_cli('ai-style', '--provider', 'OpenAI', '--list-models'); self.assertEqual(code, 0)
                self.assertIn('1. gpt-4o-mini', out); self.assertEqual(seen[-1]['api_key'], 'sk-secret')
                code, out = run_cli('ai-style', '--provider', 'OpenAI', '--list-models', '--json'); self.assertEqual(code, 0)
                self.assertIn('"gpt-4o"', out)
            code, out = run_cli('ai-style', '--provider', 'missing'); self.assertEqual(code, 2)
            self.assertIn('Unknown provider', out); code, out = run_cli('ai-style', '--delete-provider', 'OpenAI')
            self.assertEqual(code, 0); self.assertIn('Deleted provider: OpenAI', out)
            self.assertIsNone(ai_providers.get_provider('OpenAI'))
        def test_json_and_errors(self):
            with patch.object(ai_styles, 'generate_style_preset', side_effect=ai_styles.AIUnavailable('no endpoint')):
                code, out = run_cli('ai-style', 'modern report'); self.assertEqual(code, 2)
                self.assertIn('AI style failed: no endpoint', out)
            with patch.object(ai_styles, 'generate_style_preset', return_value=self._result()):
                code, out = run_cli('ai-style', 'modern report', '--json'); self.assertEqual(code, 0)
                self.assertIn('"name": "Warm Handout"', out); self.assertNotIn('"job"', out)
    return [CliGithubTest, CliAIStyleTest]
expose(globals(), _load_2())
def _load_3():
    import argparse
    import contextlib
    import io
    import os
    import tempfile
    from pathlib import Path

    from mdprint import cli, geometry, planinfo, presets
    from mdprint.cli_support import OVERRIDES, job_from_args, supplied
    from mdprint.spec import Job
    from mdprint.styles import get_style
    BASES = ('defaults', 'job', 'preset'); NOT_A_SETTING = {'inputs', 'sets', 'job', 'imposition', 'format_preset', 'style_module', 'save_job', 'json', 'quiet', 'proof', 'bundle', 'func', 'help', 'browser'}
    HANDLED_ELSEWHERE = {'open_after'}
    class PrecedenceTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.addCleanup(self._tmp.cleanup)
            self._env = {key: os.environ.get(key) for key in ('MDPRINT_PRESETS', 'MDPRINT_LOCKS')}
            for key in self._env:
                os.environ[key] = str(Path(self._tmp.name) / f'{key.lower()}.json')
            self.addCleanup(self._restore_env); self.a4_job = self.save(self.a4_job_recipe(), 'a4.job.json')
            self.a5_job = self.save(self.a5_job_recipe(), 'a5.job.json')
        def _restore_env(self):
            for key, value in self._env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        @staticmethod
        def a4_job_recipe() -> Job:
            return presets.get_preset('a4-1sheet')
        def a5_job_recipe(self) -> Job:
            job = presets.get_preset('a4-1sheet'); job.sheet.paper = 'A5'
            job.content.columns = 2; job.sheet.orientation = 'landscape'
            job.renderer = 'weasyprint'; job.content.variables['--mdp-ink'] = '#aa0000'
            return job
        def save(self, job: Job, name: str) -> Path:
            path = Path(self._tmp.name) / name; job.save(path)
            return path
        def base_args(self, base: str) -> list[str]:
            return {'defaults': [], 'job': ['--job', str(self.a4_job)], 'preset': ['--imposition', 'a7-booklet-a4']}[base]
        def parse(self, base: str='defaults', *argv: str):
            return cli.build_parser().parse_args(['build', 'example.md', *self.base_args(base), *argv])
        def job(self, base: str='defaults', *argv: str) -> Job:
            return job_from_args(self.parse(base, *argv))
        def test_each_base_stores_a_value_the_flags_have_to_beat(self):
            for base in BASES:
                with self.subTest(base=base):
                    job = self.job(base); self.assertNotEqual(str(job.sheet.paper).upper(), 'A5')
                    self.assertNotEqual(job.content.columns, 3)
        def test_explicit_flags_win_on_every_base(self):
            for base in BASES:
                with self.subTest(base=base):
                    job = self.job(base, '--paper', 'a5', '--columns', '3', '--set', 'content.columns=2'); self.assertEqual(str(job.sheet.paper).upper(), 'A5')
                    self.assertEqual(job.content.columns, 3)
        def test_the_set_still_beats_the_base_it_is_applied_to(self):
            for base in ('job', 'preset'):
                with self.subTest(base=base):
                    self.assertEqual(self.job(base, '--set', 'content.columns=3').content.columns, 3); self.assertEqual(self.job(base, '--set', 'sheet.paper=A5').sheet.paper, 'A5')
        def test_an_absent_flag_leaves_the_stored_value_alone(self):
            job = job_from_args(self.parse('defaults', *['--job', str(self.a5_job)])); self.assertEqual(str(job.sheet.paper).upper(), 'A5')
            self.assertEqual(job.content.columns, 2); self.assertEqual(job.sheet.orientation, 'landscape')
            self.assertEqual(job.renderer, 'weasyprint')
        def test_an_explicit_default_value_overrides_the_stored_one(self):
            job = job_from_args(self.parse('defaults', *['--job', str(self.a5_job)], '--paper', 'A4')); self.assertEqual(str(job.sheet.paper).upper(), 'A4')
            self.assertEqual(job.content.columns, 2, 'the columns were not mentioned')
        def test_zero_is_a_value_when_it_is_typed(self):
            for base in BASES:
                with self.subTest(base=base):
                    job = self.job(base, '--columns', '0', '--set', 'content.columns=3'); self.assertEqual(job.content.columns, 0)
        def test_orientation_renderer_style_and_a_css_variable_follow_the_same_rule(self):
            stored = self.a5_job_recipe(); style_id = stored.css.style_id or 'a4-1sheet'
            other = 'a4-2seiten' if style_id != 'a4-2seiten' else 'a4-1sheet'
            for base in BASES:
                with self.subTest(base=base):
                    job = self.job(base, '--orientation', 'portrait', '--renderer', 'chromium', '--style', other, '--css-var', 'ink=#123456'); self.assertEqual(job.sheet.orientation, 'portrait')
                    self.assertEqual(job.renderer, 'chromium'); self.assertEqual(job.css.style_id, other)
                    self.assertEqual(job.style_id, other, 'both places the style id lives'); self.assertEqual(job.content.variables.get('--mdp-ink'), '#123456')
        def test_the_css_variable_does_not_erase_the_values_already_stored(self):
            job = job_from_args(self.parse('defaults', *['--job', str(self.a5_job)], '--css-var', 'rule=#00ff00')); self.assertEqual(job.content.variables.get('--mdp-ink'), '#aa0000', 'the stored variable survives an unrelated --css-var')
            self.assertEqual(job.content.variables.get('--mdp-rule'), '#00ff00')
        def test_a_scoped_preset_overlays_a_job_file(self):
            job = job_from_args(self.parse('defaults', '--imposition', 'a7-booklet-a4', '--job', str(self.a5_job))); self.assertEqual(str(job.sheet.paper).upper(), 'A4')
            self.assertEqual(job.mode, 'booklet'); self.assertEqual(job.content.columns, 2)
            self.assertEqual(job.renderer, 'weasyprint')
        def test_the_job_and_preset_precedence_is_documented(self):
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer), self.assertRaises(SystemExit):
                cli.build_parser().parse_args(['build', '--help'])
            help_text = buffer.getvalue(); self.assertIn('--job', help_text)
            self.assertIn('before applying preset', help_text)
        def test_style_modules_overlay_style_and_explicit_settings_win(self):
            job = self.job('preset', '--format-preset', 'a4-3column', '--style-module', 'Compact tables', '--style-module', 'Ruled tables', '--set', 'content.table_banding=accent'); self.assertEqual(job.mode, 'booklet')
            self.assertEqual(job.content.columns, 3); self.assertEqual(job.content.table_scale, 0.9)
            self.assertEqual(job.content.table_rules, 'all'); self.assertEqual(job.content.table_banding, 'accent')
        def test_the_positional_inputs_still_replace_the_stored_ones(self):
            for base in BASES:
                with self.subTest(base=base):
                    job = self.job(base); self.assertEqual(job.inputs, ['example.md'])
            recipe = self.a5_job_recipe(); recipe.inputs = ['from-the-job.md']
            path = self.save(recipe, 'inputs.job.json'); args = cli.build_parser().parse_args(['build', '--job', str(path)])
            self.assertEqual(job_from_args(args).inputs, ['from-the-job.md'])
        def test_the_plan_and_a_reloaded_job_agree_with_the_flag(self):
            style = get_style(None)
            for base in BASES:
                with self.subTest(base=base):
                    job = self.job(base, '--paper', 'a5', '--columns', '3', '--set', 'content.columns=2'); geom = geometry.resolve(job, style)
                    self.assertAlmostEqual(min(geom.sheet_w_mm, geom.sheet_h_mm), 148.0, delta=0.5); self.assertAlmostEqual(max(geom.sheet_w_mm, geom.sheet_h_mm), 210.0, delta=0.5)
                    info = planinfo.plan_dict(job, style, geom, 4, pages_source='a test'); self.assertEqual(info['trim_mm'], [round(geom.sheet_w_mm, 1), round(geom.sheet_h_mm, 1)])
                    saved = self.save(job, f'{base}.saved.job.json'); again = Job.load(saved)
                    self.assertEqual(again.content.columns, 3, 'the flag survives a save/load'); self.assertEqual(str(again.sheet.paper).upper(), 'A5')
        def test_every_build_flag_is_in_the_conversion_table(self):
            parser = cli.build_parser(); subparsers = [action for action in parser._actions if isinstance(action, argparse._SubParsersAction)]
            self.assertEqual(len(subparsers), 1); build = subparsers[0].choices['build']
            dests = {action.dest for action in build._actions if action.dest not in (argparse.SUPPRESS, 'help')}; unmapped = dests - NOT_A_SETTING - HANDLED_ELSEWHERE - set(OVERRIDES)
            self.assertEqual(sorted(unmapped), [], 'these build flags have no entry in cli_support.OVERRIDES'); stale = set(OVERRIDES) - dests
            self.assertEqual(sorted(stale), [], 'OVERRIDES entries that are not flags any more')
        def test_the_parser_records_presence_rather_than_comparing_to_defaults(self):
            args = self.parse('defaults', '--columns', '0', '--paper=a5', '--single-sided', '--css-var', 'ink=#000', '--no-hyphenate')
            for dest in ('columns', 'paper', 'duplex', 'css_var', 'hyphenate'):
                self.assertTrue(supplied(args, dest), dest)
            for dest in ('style', 'orientation', 'renderer', 'toc'):
                self.assertFalse(supplied(args, dest), dest)
            self.assertFalse(args.duplex); self.assertFalse(args.hyphenate)
            self.assertFalse(supplied(self.parse('defaults', '--set', 'content.columns=2'), 'columns'))
    return [PrecedenceTest]
expose(globals(), _load_3())
def _load_4():
    import contextlib
    import io
    import os
    import sys
    import tempfile
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint.cli import main
    def run_cli(*argv: str) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(list(argv))
        return (code, buffer.getvalue())
    class ExplainTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self._old = {key: os.environ.get(key) for key in ('MDPRINT_PRESETS', 'MDPRINT_LOCKS')}
            os.environ['MDPRINT_PRESETS'] = str(Path(self._tmp.name) / 'presets.json'); os.environ['MDPRINT_LOCKS'] = str(Path(self._tmp.name) / 'locks.json')
        def tearDown(self):
            for key, old in self._old.items():
                if old is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = old
            self._tmp.cleanup()
        def test_a_preset_that_sets_the_value_is_named_as_the_layer(self):
            code, out = run_cli('explain', 'content.columns', '--format-preset', 'a4-2column'); self.assertEqual(code, 0, out)
            self.assertIn('value in force   2', out); self.assertIn('decided by       preset a4-2column', out)
            self.assertIn('--mdp-columns', out)
        def test_a_value_only_a_style_sets_names_the_style(self):
            code, out = run_cli('explain', 'content.leading'); self.assertEqual(code, 0, out)
            self.assertIn('decided by       the style (', out)
        def test_a_value_nobody_sets_names_the_base_default(self):
            code, out = run_cli('explain', 'content.widows'); self.assertEqual(code, 0, out)
            self.assertIn('value in force   3', out); self.assertIn('decided by       the base default (00_base.css)', out)
        def test_every_other_style_is_shown(self):
            code, out = run_cli('explain', 'content.columns'); self.assertEqual(code, 0, out)
            self.assertIn('what each catalogue style would give', out); self.assertIn('01-ieee-compact', out)
            self.assertIn('06-gazette-four', out); self.assertIn('← current', out)
        def test_it_names_the_front_ends_that_expose_the_setting(self):
            code, out = run_cli('explain', 'content.columns'); self.assertEqual(code, 0, out)
            self.assertIn('--set content.columns=', out); self.assertIn('serve', out)
            self.assertIn('GUI', out)
        def test_a_virtual_key_admits_it_has_no_single_source(self):
            code, out = run_cli('explain', 'content.scale_mode'); self.assertEqual(code, 0, out)
            self.assertIn('no single source', out)
        def test_an_unknown_key_says_so_and_suggests_a_near_miss(self):
            code, out = run_cli('explain', 'content.columnz'); self.assertEqual(code, 2)
            self.assertIn('no such setting', out); self.assertIn('content.columns', out)
    return [ExplainTest]
expose(globals(), _load_4())
def _load_5():
    import contextlib
    import io
    import json
    import tempfile
    from pathlib import Path

    from mdprint import lint, presets
    from mdprint.cli import main
    from mdprint.styles import get_style
    def run_cli(*argv: str) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(list(argv))
        return (code, buffer.getvalue())
    BROKEN = '# Overview\n\nIntro body.\n\n### Deep start\n\nA dangling reference to @fig:missing.\n\n## Overview\n\nA reference that dangles[^nope].\n\nTable: Labelled {#tbl:bench}\n| id | value |\n|:--:|------:|\n| a | 1 |\n\n## Orphan\n\n### Child\n\nChild body.\n\n![](pic.png)\n\n## Tables\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n![A diagram](d.png "Diagram title")\nFigure: The flow diagram {#fig:flow}\n\nSee @fig:flow for the flow.\n\n[^unused]: never referenced.\n'
    def codes(findings) -> set[str]:
        return {f.code for f in findings}
    class LintTextTest(unittest.TestCase):
        def test_every_source_level_defect_is_found(self):
            found = lint.lint_text(BROKEN, 'broken.md', caption_numbers='document'); self.assertIn('heading-jump', codes(found))
            self.assertIn('duplicate-heading', codes(found)); self.assertIn('empty-section', codes(found))
            self.assertIn('table-uncaptioned', codes(found)); self.assertIn('image-no-alt', codes(found))
            self.assertIn('footnote-undefined', codes(found)); self.assertIn('footnote-unused', codes(found))
            self.assertIn('caption-unreferenced', codes(found))
        def test_error_and_note_classes(self):
            found = lint.lint_text(BROKEN, 'broken.md', caption_numbers='document'); by_code = {f.code: f for f in found}
            self.assertEqual(by_code['heading-jump'].severity, 'error'); self.assertEqual(by_code['duplicate-heading'].severity, 'error')
            self.assertEqual(by_code['footnote-undefined'].severity, 'error'); self.assertEqual(by_code['caption-unreferenced'].severity, 'note')
            self.assertEqual(by_code['footnote-unused'].severity, 'note'); notes = [f for f in found if f.severity == 'note']
            self.assertFalse(lint.has_errors(notes)); self.assertTrue(lint.has_errors(found))
        def test_line_numbers_point_at_the_source(self):
            found = lint.lint_text(BROKEN, 'broken.md', caption_numbers='document'); jump = next((f for f in found if f.code == 'heading-jump'))
            self.assertEqual(BROKEN.splitlines()[jump.line - 1].strip(), '### Deep start'); dup = next((f for f in found if f.code == 'duplicate-heading'))
            self.assertIn('Overview', dup.message); self.assertIn('first at line', dup.message)
        def test_table_caption_check_only_when_numbering_is_on(self):
            off = lint.lint_text(BROKEN, 'x.md', caption_numbers='off'); self.assertNotIn('table-uncaptioned', codes(off))
            on = lint.lint_text(BROKEN, 'x.md', caption_numbers='document'); self.assertIn('table-uncaptioned', codes(on))
        def test_footnote_checks_respect_the_footnotes_switch(self):
            off = lint.lint_text(BROKEN, 'x.md', footnotes=False); self.assertNotIn('footnote-undefined', codes(off))
            self.assertNotIn('footnote-unused', codes(off))
        def test_a_clean_document_has_no_findings(self):
            clean = '# Title\n\nOne body paragraph.\n\n## Next\n\nAnother paragraph.\n'; self.assertEqual(lint.lint_text(clean, 'clean.md'), [])
        def test_markup_inside_a_code_fence_is_not_read(self):
            source = '# Title\n\nBody\n\n```\n# not a heading\n![](x.png)\n| a | b |\n|---|--|\n```\n'; found = lint.lint_text(source, 'f.md', caption_numbers='document')
            self.assertEqual(found, [])
    class LintReferenceTest(unittest.TestCase):
        def setUp(self):
            self.job = presets.default_job(); self.style = get_style(None)
        def test_a_dangling_reference_is_an_error_and_a_real_one_is_not(self):
            found = lint.reference_findings(BROKEN, 'broken.md', self.job, self.style); dangling = {f.message for f in found if f.code == 'dangling-reference'}
            self.assertTrue(any(('@figure:missing' in m for m in dangling))); self.assertFalse(any(('@figure:flow' in m for m in dangling)))
            self.assertTrue(all((f.severity == 'error' for f in found)))
    class LintCliTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
            self.broken = self.dir / 'broken.md'; self.broken.write_text(BROKEN, encoding='utf-8')
        def tearDown(self):
            self._tmp.cleanup()
        def test_exit_one_on_an_error_class_finding(self):
            code, out = run_cli('lint', str(self.broken), '--set', 'content.caption_numbers=document'); self.assertEqual(code, 1)
            self.assertIn('error(s)', out); self.assertIn('broken.md', out)
        def test_exit_zero_when_clean(self):
            clean = self.dir / 'clean.md'; clean.write_text('# Title\n\nBody.\n\n## Next\n\nMore body.\n', encoding='utf-8')
            code, out = run_cli('lint', str(clean)); self.assertEqual(code, 0)
            self.assertIn('no findings', out)
        def test_json_shape(self):
            code, out = run_cli('lint', str(self.broken), '--json'); self.assertEqual(code, 1)
            blob = json.loads(out); self.assertTrue(all(({'file', 'line', 'severity', 'code', 'message'} <= set(row) for row in blob)))
            self.assertTrue(any((row['severity'] == 'note' for row in blob)))
        def test_a_missing_file_is_reported(self):
            code, out = run_cli('lint', str(self.dir / 'nope.md')); self.assertEqual(code, 1)
            self.assertIn('file not found', out)
    return [LintTextTest, LintReferenceTest, LintCliTest]
expose(globals(), _load_5())
def _load_6():
    import contextlib
    import io
    import json
    import os
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace

    from mdprint import presets, printlog, render
    from mdprint.cli import main
    ROOT = Path(__file__).resolve().parents[1]; STYLES = ROOT / 'tests' / 'fixtures' / 'styles'
    def run_cli(*argv: str) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(list(argv))
        return (code, buffer.getvalue())
    def render_ok() -> bool:
        return render.find_browser() is not None
    class PrintLogTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
            self._old = os.environ.get(printlog.LOG_ENV); os.environ[printlog.LOG_ENV] = str(self.dir / 'printlog.jsonl')
        def tearDown(self):
            if self._old is None:
                os.environ.pop(printlog.LOG_ENV, None)
            else:
                os.environ[printlog.LOG_ENV] = self._old
            self._tmp.cleanup()
        def _result(self, **over):
            base = dict(source=str(self.dir / 'doc.md'), mode='pages', style='01-ieee-compact', logical_pages=3, sheets=2, engine='msedge.exe (exit 0)'); base.update(over)
            return SimpleNamespace(**base)
        def test_log_path_follows_the_env_var(self):
            self.assertEqual(printlog.log_path(), Path(os.environ[printlog.LOG_ENV]))
        def test_a_build_record_carries_the_run_and_a_digest(self):
            job = presets.default_job(); printlog.record_build(self._result(), job)
            records = printlog.read(); self.assertEqual(len(records), 1)
            record = records[0]; self.assertEqual(record['kind'], 'build')
            self.assertEqual(record['input'], 'doc.md'); self.assertEqual(record['mode'], 'pages')
            self.assertEqual(record['style'], '01-ieee-compact'); self.assertEqual(record['logical_pages'], 3)
            self.assertEqual(record['sheets'], 2); self.assertEqual(record['engine'], 'msedge.exe (exit 0)')
            self.assertEqual(record['digest'], printlog.settings_digest(job)); self.assertTrue(record['timestamp'])
        def test_the_digest_is_stable_and_setting_sensitive(self):
            job = presets.default_job(); same = presets.default_job()
            self.assertEqual(printlog.settings_digest(job), printlog.settings_digest(same)); job.content.columns = 3
            self.assertNotEqual(printlog.settings_digest(job), printlog.settings_digest(same)); job2 = presets.default_job()
            job2.inputs = ['C:/somewhere/other.md']; job2.output_dir = 'C:/somewhere'
            self.assertEqual(printlog.settings_digest(job2), printlog.settings_digest(same))
        def test_a_print_record_says_what_and_where(self):
            report = {'pdf': 'doc_pages_x.pdf', 'printer': 'HP LaserJet', 'tool': 'sumatrapdf', 'paper': 'A4', 'command': 'SumatraPDF -print-to HP'}; printlog.record_print(report)
            record = printlog.read()[-1]; self.assertEqual(record['kind'], 'print')
            self.assertEqual(record['pdf'], 'doc_pages_x.pdf'); self.assertEqual(record['printer'], 'HP LaserJet')
            self.assertEqual(record['tool'], 'sumatrapdf')
        def test_tail_keeps_the_newest(self):
            job = presets.default_job()
            for index in range(5):
                printlog.record_build(self._result(logical_pages=index), job)
            self.assertEqual(len(printlog.read()), 5); tail = printlog.read(tail=2)
            self.assertEqual([r['logical_pages'] for r in tail], [3, 4])
        def test_a_torn_line_is_skipped_not_fatal(self):
            job = presets.default_job(); printlog.record_build(self._result(), job)
            with printlog.log_path().open('a', encoding='utf-8') as handle:
                handle.write('{"kind": "build", "ts"\n')
            printlog.record_build(self._result(), job); self.assertEqual(len(printlog.read()), 2)
        def test_the_command_reads_the_log_back(self):
            printlog.record_build(self._result(), presets.default_job()); code, out = run_cli('printlog')
            self.assertEqual(code, 0); self.assertIn('build', out)
            self.assertIn('doc.md', out)
        def test_the_command_json_round_trips(self):
            printlog.record_build(self._result(), presets.default_job()); code, out = run_cli('printlog', '--json')
            self.assertEqual(code, 0); blob = json.loads(out)
            self.assertEqual(len(blob['records']), 1); self.assertEqual(blob['records'][0]['kind'], 'build')
        def test_an_empty_log_says_so(self):
            code, out = run_cli('printlog'); self.assertEqual(code, 0)
            self.assertIn('no entries yet', out)
        def test_an_unwritable_log_raises_oserror(self):
            blocker = self.dir / 'blocker'; blocker.write_text('x', encoding='utf-8')
            os.environ[printlog.LOG_ENV] = str(blocker / 'printlog.jsonl')
            with self.assertRaises(OSError):
                printlog.record_build(self._result(), presets.default_job())
        @unittest.skipUnless(render_ok(), 'no Chromium/Edge for rendering')
        def test_a_broken_log_path_warns_but_the_build_still_succeeds(self):
            blocker = self.dir / 'blocker'; blocker.write_text('x', encoding='utf-8')
            os.environ[printlog.LOG_ENV] = str(blocker / 'printlog.jsonl'); md = self.dir / 'doc.md'
            md.write_text('# Title\n\nSome body text.\n', encoding='utf-8'); code, out = run_cli('build', str(md), '--out', str(self.dir / 'out'), '--style-dir', str(STYLES), '--style', 't-plain', '--no-reader-pdf', '--quiet')
            self.assertEqual(code, 0, out); self.assertIn('print-run log not written', out)
            pdfs = list((self.dir / 'out').glob('*.pdf')); self.assertTrue(pdfs, 'the build must still have produced a PDF')
    return [PrintLogTest]
expose(globals(), _load_6())
def _load_7():
    import contextlib
    import io
    import json
    import os
    import tempfile
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path
    from unittest.mock import patch

    from mdprint import pipeline, presets, printout, render
    from mdprint.cli import build_parser, job_from_args
    from mdprint.desktop_state import Finished, revision
    from mdprint.preset_scope import compose, entries, project
    from mdprint.styles import get_style
    from mdprint.typesetting import local_resource_stamps, render_key, render_raw
    class ScopeTests(unittest.TestCase):
        def test_scopes_commute_and_neither_controls_files(self):
            base = presets.default_job(); base.css.font_dir = '/my/fonts'
            base.renderer = 'weasyprint'; base.name_suffix = 'personal'
            base.sheet.reader_pdf = False; base.combine = True
            source = presets.default_job(); source.content.columns = 4
            source.sheet.paper = 'A5'; source.sheet.running_head = '{title}'
            left = dict(entries(project(source, 'output'))); right = dict(entries(project(source, 'format')))
            self.assertFalse(left.keys() & right.keys()); self.assertIn('sheet.running_head', right)
            self.assertIn('sheet.paper', left)
            for key in ('css.font_dir', 'sheet.reader_pdf', 'renderer', 'name_suffix', 'combine'):
                self.assertNotIn(key, left | right)
            def pair(a, b):
                return compose(compose(base, source, a)[0], source, b)[0]
            job = pair('output', 'format'); self.assertEqual(job, pair('format', 'output'))
            self.assertEqual(job.sheet.running_head, '{title}'); self.assertEqual(job.sheet.paper, 'A5')
            self.assertEqual(job.content.columns, 4); self.assertEqual(job.renderer, 'weasyprint')
            self.assertTrue(job.combine)
        def test_mixed_entry_survives_read_and_independent_save(self):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'presets.json'; original = {'mode': 'nup', 'sheet': {'paper': 'A5', 'running_head': 'chapter'}, 'content': {'columns': 5}, 'renderer': 'chromium'}
                path.write_text(json.dumps({'presets': {'old': original}})); before = path.read_bytes()
                with patch.dict(os.environ, MDPRINT_PRESETS=str(path)):
                    job = presets.default_job(); layout = presets.apply_to_job(job, presets.all_presets('output')['old'])
                    style = presets.apply_to_job(job, presets.all_presets('format')['old']); self.assertEqual((layout.sheet.paper, layout.content.columns), ('A5', 4))
                    self.assertEqual((style.sheet.paper, style.content.columns), ('A4', 5)); self.assertEqual(style.sheet.running_head, 'chapter')
                    self.assertEqual(style.content.body_size_pt, job.content.body_size_pt); self.assertEqual(layout.renderer, 'auto')
                    self.assertEqual(path.read_bytes(), before); presets.save_preset('new', layout, 'output')
                    self.assertEqual(json.loads(path.read_text())['presets']['old'], original)
        def test_legacy_imposition_with_headers_exposes_the_style_values(self):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'presets.json'; original = {'kind': 'output', 'mode': 'nup', 'sheet': {'paper': 'A5', 'running_head': '{title}'}}
                path.write_text(json.dumps({'version': 2, 'presets': {'old': original}}))
                with patch.dict(os.environ, MDPRINT_PRESETS=str(path)):
                    base = presets.default_job(); style = presets.all_presets('format')['old']
                    applied = presets.apply_to_job(base, style); self.assertEqual(applied.content, base.content)
                    self.assertEqual(applied.sheet.paper, base.sheet.paper); self.assertEqual(applied.sheet.running_head, '{title}')
                    presets.save_preset('new', base, 'output'); self.assertEqual(json.loads(path.read_text())['presets']['old'], original)
        def test_cli_groups_override_saved_job_then_explicit_flags_win(self):
            parser = build_parser()
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'saved.json'; job = presets.default_job()
                job.combine = True; job.save(path)
                args = parser.parse_args(['plan', '--job', str(path), '--imposition', 'a7-booklet-a4', '--format-preset', 'a4-3column', '--single-sided', '--columns', '0', '--renderer', 'weasyprint']); result = job_from_args(args)
                self.assertEqual((result.mode, result.content.body_size_pt), ('booklet', 6.0)); self.assertEqual(result.content.columns, 0)
                self.assertTrue(result.combine); self.assertFalse(result.sheet.duplex)
                self.assertEqual(result.renderer, 'weasyprint')
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    parser.parse_args(['plan', '--preset', 'a4-1sheet'])
                with self.assertRaises(SystemExit):
                    job_from_args(parser.parse_args(['plan', '--imposition', 'a4-2column']))
    class RenderTests(unittest.TestCase):
        def test_style_file_edits_refresh_the_loaded_style_and_job_revision(self):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'draft.css'; path.write_text(':root { --mdp-body-size: 4pt; }')
                job = presets.default_job(); job.css.style_dir, job.css.style_id = (folder, 'draft')
                old_revision = revision(job); self.assertEqual(get_style('draft', folder).var('--mdp-body-size'), '4pt')
                path.write_text(':root { --mdp-body-size: 12pt; }'); self.assertNotEqual(revision(job), old_revision)
                self.assertEqual(get_style('draft', folder).var('--mdp-body-size'), '12pt')
        def test_linked_font_in_an_imported_stylesheet_invalidates_the_proof(self):
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder); sheet, font, pdf = (root / name for name in ('extra.css', 'local.woff', 'proof.pdf'))
                sheet.write_text('@font-face { src: url(local.woff) }'); font.write_bytes(b'font version 1')
                pdf.write_bytes(b'printed content'); result = pipeline.BuildResult(str(root / 'source.md'), 'pages', '', '', str(pdf), dependency_stamps=local_resource_stamps('@import "extra.css";', root.as_uri() + '/'))
                proof = Finished.capture(result); self.assertTrue(proof.files_current())
                font.write_bytes(b'font version 2 longer'); self.assertFalse(proof.files_current())
        def test_concurrent_requests_use_one_render_and_independent_pdf_copies(self):
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder); html = str(root)
                key = render_key(html, root / 'x.md', 'weasyprint')
                def fake(src, dst, renderer):
                    dst.write_bytes(b'raw'); return {'engine': 'test'}
                def request(i):
                    return render_raw(html, key, 'weasyprint', root / f'{i}.html', root / f'{i}.pdf')
                with patch.object(render, 'render_html_to_pdf', side_effect=fake) as run:
                    with ThreadPoolExecutor(2) as pool:
                        self.assertEqual(list(pool.map(request, [1, 2])), ['test', 'test'])
                    (root / '1.pdf').write_bytes(b'trimmed'); request(3)
                    self.assertEqual((root / '3.pdf').read_bytes(), b'raw'); self.assertEqual(run.call_count, 1)
        def test_assets_and_dynamic_sources_invalidate_reuse(self):
            with tempfile.TemporaryDirectory() as folder:
                source = Path(folder) / 'x.md'; html = '<img src="diagram.png">'
                before = render_key(html, source, 'weasyprint'); source.with_name('diagram.png').write_bytes(b'different')
                self.assertNotEqual(before, render_key(html, source, 'weasyprint'))
                for html in ('<img src="https://example.org/a.png">', '<script>now()</script>'):
                    self.assertNotEqual(render_key(html, source, 'weasyprint'), render_key(html, source, 'weasyprint'))
        def test_truncated_preview_cannot_replace_complete_combined_build(self):
            try:
                import weasyprint
            except ImportError:
                self.skipTest('requires WeasyPrint')
            with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, MDPRINT_CACHE=folder):
                root = Path(folder); job = presets.default_job()
                job.combine = True; job.combine_page_break = True; job.renderer = 'weasyprint'
                for name in ('first', 'second'):
                    path = root / f'{name}.md'; path.write_text(f'# {name}\n\nText of the {name} chapter.')
                    job.inputs.append(str(path))
                first = job.inputs[0]
                with patch.object(render, 'render_html_to_pdf', wraps=render.render_html_to_pdf) as run:
                    pipeline.render_first_sheet(job, first, char_limit=10); count, _ = pipeline.count_logical_pages(job, first)
                    result, = pipeline.build_job(job); self.assertEqual(run.call_count, 2)
                self.assertEqual(count, 2); self.assertEqual(result.logical_pages, count)
                self.assertTrue(Path(result.print_pdf).is_file()); self.assertEqual(Path(result.print_pdf).parent, root)
    return [ScopeTests, RenderTests]
expose(globals(), _load_7())
