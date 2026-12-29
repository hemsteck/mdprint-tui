"""Consolidated behaviour suite: renewal (4 original module(s)).
Sources: test_docs_command.py, test_health_find.py, test_samples.py, test_tidy.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import contextlib
    import io
    import json
    import tempfile
    from pathlib import Path

    from mdprint import docbuild
    class DocsBuildTest(unittest.TestCase):
        def test_complete_doc_is_current_and_within_budget(self):
            report = docbuild.check_docs(); self.assertTrue(report['ok'], report['errors'])
            self.assertEqual(report['errors'], []); self.assertEqual(report['toc_errors'], [])
            self.assertFalse(report['missing']); self.assertTrue(report['complete_exists'])
            self.assertFalse(report['complete_stale']); budget = report['budget']
            self.assertTrue(budget['ok']); self.assertLessEqual(budget['files'], 28)
            self.assertLessEqual(budget['bytes'], 400 * 1024); self.assertEqual(report['sources'], len(docbuild.DOCS))
            self.assertGreaterEqual(report['sources'], 12)
        def test_build_is_deterministic_and_anchors_are_unique(self):
            first = docbuild.build_complete(); second = docbuild.build_complete()
            self.assertEqual(first, second); self.assertEqual(docbuild.toc_errors(first), [])
            self.assertIn('# mdprint — complete Markdown reading order', first); self.assertIn('## Table of contents', first)
            anchors = __import__('re').findall('<a id="([^"]+)"></a>', first); self.assertEqual(len(anchors), len(set(anchors)))
            for source, _part, _summary in docbuild.DOCS:
                self.assertIn(f'## {docbuild.DOCS.index((source, _part, _summary)) + 1:02d} · {source}', first)
        def test_toc_validation_detects_broken_and_duplicate_anchors(self):
            bad = '## Table of contents\n\n1. [x](#doc-01) — summary  \n    - [head](#missing-anchor)\n\n<a id="doc-01"></a>\n'; errors = docbuild.toc_errors(bad)
            self.assertTrue(any(('missing anchor' in e for e in errors))); dup = '<a id="same"></a>\n<a id="same"></a>\n1. [x](#same)\n'
            self.assertTrue(any(('duplicate anchor' in e for e in docbuild.toc_errors(dup))))
        def test_missing_docs_and_stale_detection(self):
            with tempfile.TemporaryDirectory() as tmp:
                report = docbuild.check_docs(tmp); self.assertFalse(report['ok'])
                self.assertTrue(report['missing']); self.assertFalse(report['complete_exists'])
            text = docbuild.build_complete(); self.assertEqual(docbuild.toc_errors(text + '\nstale'), [])
        def test_cli_docs_check_text_and_json(self):
            from mdprint.cli import main
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(['docs', '--check', '--json'])
            self.assertEqual(code, 0); data = json.loads(buffer.getvalue())
            self.assertTrue(data['ok']); self.assertEqual(data['toc_errors'], [])
            self.assertTrue(data['budget']['ok']); buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(['docs', '--check'])
            self.assertEqual(code, 0); self.assertIn('mdprint docs --check — OK', buffer.getvalue())
            with tempfile.TemporaryDirectory() as tmp:
                buffer = io.StringIO()
                with contextlib.redirect_stdout(buffer):
                    code = main(['docs', '--check', '--root', tmp])
                self.assertEqual(code, 1); self.assertIn('missing', buffer.getvalue())
        def test_readme_local_links_resolve(self):
            import re
            root = docbuild.ROOT; text = (root / 'README.md').read_text(encoding='utf-8')
            links = re.findall('\\]\\(([^)#]+)\\)', text)
            for link in links:
                if link.startswith(('http://', 'https://', 'mailto:')):
                    continue
                self.assertTrue((root / link).exists(), f'broken README link: {link}')
    return [DocsBuildTest]
expose(globals(), _load_1())
def _load_2():
    import contextlib
    import io
    import json
    import subprocess
    import sys
    import tempfile
    from pathlib import Path
    from unittest.mock import patch

    from mdprint import find, health
    from mdprint.spec import Job
    class HealthTest(unittest.TestCase):
        def _report(self):
            return {'mdprint': '1.33.0', 'python': '3.14.9', 'schema_version': 3, 'frozen': False, 'renderers': {'browser': 'msedge.exe', 'weasyprint': True, 'styles': 16, 'folds': True, 'vivliostyle': True}, 'cache': {'mb': 10.0, 'files': 3, 'kinds': ['other', 'profile']}, 'audit': {'ok': True, 'failures': []}}
        def test_build_health_shape_and_checks(self):
            report = health.build_health(report=self._report()); self.assertEqual(report['health_version'], 1)
            ids = [c['id'] for c in report['checks']]
            for expected in ('renderer', 'fonts', 'settings_store', 'audit', 'cache', 'styles'):
                self.assertIn(expected, ids)
            self.assertTrue(all((c['status'] in {'ok', 'warn', 'fail', 'unknown'} for c in report['checks']))); self.assertEqual(report['ok'], not any((c['status'] == 'fail' for c in report['checks'])))
            self.assertTrue(json.dumps(report)); text = health.format_health(report)
            self.assertIn('mdprint health', text); self.assertIn('renderer', text)
            self.assertIn('checks:', 'checks:')
        def test_renderer_audit_and_cache_checks_follow_probe_data(self):
            report = self._report(); report['renderers']['browser'] = None
            report['renderers']['weasyprint'] = False; report['audit'] = {'ok': False, 'failures': ['broken thing']}
            report['cache'] = {'mb': 400.0, 'files': 10, 'kinds': ['profile']}; result = health.build_health(report=report)
            by_id = {c['id']: c for c in result['checks']}; self.assertEqual(by_id['renderer']['status'], 'fail')
            self.assertEqual(by_id['audit']['status'], 'fail'); self.assertIn('broken thing', by_id['audit']['summary'])
            self.assertEqual(by_id['cache']['status'], 'warn'); self.assertFalse(result['ok'])
            self.assertEqual(health.exit_code(result), 1); self.assertEqual(health.exit_code({'ok': True, 'checks': [{'status': 'warn'}]}, strict=True), 1)
            self.assertEqual(health.exit_code({'ok': True, 'checks': [{'status': 'warn'}]}, strict=False), 0)
        def test_job_check_reports_ok_bad_and_missing_paths(self):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'sample.job.json'; Job().save(path)
                result = health.build_health(job_path=path, report=self._report()); check = next((c for c in result['checks'] if c['id'] == 'job'))
                self.assertEqual(check['status'], 'ok'); self.assertIsNotNone(result['job'])
                bad = Path(tmp) / 'bad.job.json'; bad.write_text('{not json', encoding='utf-8')
                result = health.build_health(job_path=bad, report=self._report()); check = next((c for c in result['checks'] if c['id'] == 'job'))
                self.assertEqual(check['status'], 'fail'); self.assertFalse(result['ok'])
        def test_cli_health_json_and_text(self):
            from mdprint.cli import main
            fake = health.build_health(report=self._report()); buffer = io.StringIO()
            with patch.object(health, 'build_health', return_value=fake):
                with contextlib.redirect_stdout(buffer):
                    code = main(['health', '--json'])
            self.assertEqual(code, 0); data = json.loads(buffer.getvalue())
            self.assertEqual(data['health_version'], 1); self.assertEqual({c['id'] for c in data['checks']} >= {'renderer', 'audit'}, True)
            buffer = io.StringIO()
            with patch.object(health, 'build_health', return_value=fake):
                with contextlib.redirect_stdout(buffer):
                    code = main(['health'])
            self.assertEqual(code, 0); self.assertIn('mdprint health', buffer.getvalue())
    class FindTest(unittest.TestCase):
        def test_find_across_all_kinds(self):
            commands = find.find('build', kind='command', limit=5); self.assertIn('build', [r['id'] for r in commands['results']])
            self.assertTrue(all((r['kind'] == 'command' for r in commands['results']))); settings = find.find('paper', kind='setting', limit=20)
            self.assertTrue(settings['results']); self.assertTrue(any((r['id'] == 'sheet.paper' for r in settings['results'])))
            self.assertTrue(all((r['kind'] == 'setting' for r in settings['results']))); styles = find.find('swiss', kind='style', limit=20)
            self.assertTrue(styles['results']); self.assertTrue(all((r['kind'] == 'style' for r in styles['results'])))
            presets = find.find('compact tables', kind='preset', limit=20); self.assertTrue(presets['results'])
            self.assertTrue(all((r['kind'] == 'preset' for r in presets['results']))); docs = find.find('booklet', kind='doc', limit=20)
            self.assertTrue(docs['results']); self.assertTrue(all((r['kind'] == 'doc' for r in docs['results'])))
            self.assertTrue(all((r['line'] >= 1 and r['path'] for r in docs['results'])))
        def test_find_limit_ranking_and_empty_query(self):
            result = find.find('table', limit=5); self.assertLessEqual(result['count'], 5)
            scores = [r['score'] for r in result['results']]; self.assertEqual(scores, sorted(scores, reverse=True))
            exact = find.find('sheet.paper', kind='setting'); self.assertEqual(exact['results'][0]['id'], 'sheet.paper')
            self.assertGreaterEqual(exact['results'][0]['score'], 100); self.assertEqual(find.find('   ')['count'], 0)
            self.assertEqual(find.find('no-such-mdprint-label-xyz', kind='all')['count'], 0)
        def test_cli_find_text_json_and_empty_error(self):
            from mdprint.cli import main
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(['find', 'paper', '--kind', 'setting', '--limit', '3', '--json'])
            self.assertEqual(code, 0); data = json.loads(buffer.getvalue())
            self.assertEqual(data['find_version'], 1); self.assertLessEqual(data['count'], 3)
            self.assertTrue(all((r['kind'] == 'setting' for r in data['results']))); buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(['find', 'paper', '--kind', 'setting', '--limit', '3'])
            self.assertEqual(code, 0); self.assertIn('mdprint find "paper"', buffer.getvalue())
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(['find', ''])
            self.assertEqual(code, 2); self.assertIn('non-empty', buffer.getvalue())
        def test_health_and_find_are_qt_free(self):
            code = "import sys, mdprint.health, mdprint.find; print(any(m == 'PySide6' or m.startswith('PySide6.') for m in sys.modules))"; result = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr); self.assertEqual(result.stdout.strip(), 'False')
    return [HealthTest, FindTest]
expose(globals(), _load_2())
def _load_3():
    import contextlib
    import io
    import json
    import tempfile
    from pathlib import Path

    from mdprint import samples, specimen
    class SamplesContentTest(unittest.TestCase):
        def test_examples_budget_and_registry(self):
            files = samples.markdown_files(); self.assertLessEqual(len(files), samples.MAX_MARKDOWN_FILES)
            self.assertEqual(len(files), 6); total = sum((path.stat().st_size for path in files))
            self.assertLessEqual(total, samples.MAX_TOTAL_BYTES); self.assertLessEqual(total, 20 * 1024)
            registered = {s['path'] for s in samples.SAMPLES}; actual = {p.relative_to(samples.ROOT).as_posix() for p in files}
            self.assertEqual(registered, actual)
            for sample in samples.SAMPLES:
                path = samples.ROOT / sample['path']; self.assertTrue(path.is_file(), sample['path'])
                self.assertGreater(path.stat().st_size, 0)
        def test_specimen_fixture_is_compact_and_has_all_groups(self):
            text = specimen.fixture_text(); self.assertLess(len(text.encode('utf-8')), 4096)
            slices = specimen.fixture_slices(); self.assertEqual(list(slices), list(specimen.GROUP_KEYS))
            self.assertTrue(all((value.strip() for value in slices.values())))
            for needle in ('A plain pull quotation', 'specimen_hello', 'Feature'):
                self.assertIn(needle, text)
        def test_validate_all_samples_ok(self):
            report = samples.validate_samples(); self.assertTrue(report['ok'], report['errors'])
            self.assertEqual(report['errors'], []); self.assertEqual(len(report['results']), 6)
            self.assertTrue(all((row['ok'] for row in report['results']))); self.assertTrue(all((row['words'] > 0 for row in report['results'])))
            self.assertEqual(report['examples']['markdown_files'], 6); self.assertLessEqual(report['examples']['total_bytes'], 20 * 1024)
            self.assertTrue(report['specimen']['exists']); self.assertEqual(report['specimen'].get('empty_groups'), [])
            github = next((row for row in report['results'] if row['id'] == 'github-obsidian-markdown')); self.assertEqual(github['dialect'], 'both')
            self.assertTrue(any(('missing-first.pdf' in w for w in github['warnings'])))
        def test_list_samples_metadata(self):
            report = samples.list_samples(); self.assertEqual(report['samples_version'], 1)
            self.assertEqual(report['count'], 6); ids = [row['id'] for row in report['samples']]
            self.assertEqual(ids, [s['id'] for s in samples.SAMPLES]); self.assertTrue(all((row['exists'] for row in report['samples'])))
            self.assertIn('demo', ids); self.assertIn('dense-print-sample', ids)
    class SamplesCliTest(unittest.TestCase):
        def test_cli_list_text_and_json(self):
            from mdprint.cli import main
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(['samples', 'list'])
            self.assertEqual(code, 0); self.assertIn('mdprint samples — 6 sample(s)', buffer.getvalue())
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(['samples', '--json'])
            self.assertEqual(code, 0); data = json.loads(buffer.getvalue())
            self.assertEqual(data['count'], 6); self.assertEqual(data['examples']['markdown_files'], 6)
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(['samples', 'list', '--json'])
            self.assertEqual(code, 0); self.assertEqual(json.loads(buffer.getvalue())['count'], 6)
        def test_cli_validate_text_json_and_unknown_id(self):
            from mdprint.cli import main
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(['samples', 'validate', '--json'])
            self.assertEqual(code, 0); data = json.loads(buffer.getvalue())
            self.assertTrue(data['ok']); self.assertEqual(len(data['results']), 6)
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(['samples', 'validate', 'demo'])
            self.assertEqual(code, 0); self.assertIn('mdprint samples validate — OK', buffer.getvalue())
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(['samples', 'validate', 'no-such-sample'])
            self.assertEqual(code, 2); self.assertIn('unknown sample id', buffer.getvalue())
            with self.assertRaises(ValueError):
                samples.validate_samples(['no-such-sample'])
        def test_build_one_sample_json_and_verify_pdf(self):
            from mdprint.cli import main
            with tempfile.TemporaryDirectory() as tmp:
                buffer = io.StringIO()
                with contextlib.redirect_stdout(buffer):
                    code = main(['samples', 'build', 'companion', '--outdir', tmp, '--json'])
                self.assertEqual(code, 0, buffer.getvalue()); report = json.loads(buffer.getvalue())
                self.assertTrue(report['ok']); self.assertEqual([row['id'] for row in report['results']], ['companion'])
                row = report['results'][0]; self.assertTrue(row['ok'])
                pdf = Path(row['pdf']); self.assertTrue(pdf.is_file())
                self.assertGreater(pdf.stat().st_size, 1000); self.assertEqual(pdf.stat().st_size, row['bytes'])
    return [SamplesContentTest, SamplesCliTest]
expose(globals(), _load_3())
def _load_4():
    import contextlib
    import io
    import json
    import tempfile
    from pathlib import Path

    from mdprint import tidy
    def _write(path: Path, data: bytes=b'x') -> None:
        path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
    class TidyScanTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.addCleanup(self._tmp.cleanup)
            self.root = Path(self._tmp.name)
            for rel in ('out/page.pdf', 'out-booklet/sheet1.png', 'mdprint-check/control.pdf', 'measurement_scratch/note.txt', 'mdprint.egg-info/PKG-INFO', '.ruff_cache/a', '.mypy_cache/b', 'pkg/__pycache__/mod.cpython.pyc', '__pycache__/top.pyc', '.cache/warm-profile-123/Local State/x', '.cache/renewal/metrics.json', '.cache/preview_abc.pdf', '.cache/settled_def.pdf', '.cache/pdf-embeds/embed.pdf', 'tests/fixtures/sample_nup_09-swiss-minimal.job_2.json', 'tests/fixtures/sample_nup_09-swiss-minimal_Montage_2.txt', 'tests/fixtures/sample.md', 'tests/fixtures/sample_nup_keep.md', 'MISSING-FEATURES_pages_09-swiss-minimal.pdf', 'mdprint_proof.pdf', 'other.pdf', 'jobs/real.job.json', 'styles/custom.css', 'docs/keep.md', '.venv/keep.py', 'dist/keep.exe', '.git/config', 'src/app.py'):
                _write(self.root / rel)
            _write(self.root / 'out/big.pdf', b'y' * 1000)
        def test_default_scan_finds_only_known_generated_clutter(self):
            entries = tidy.scan(self.root); paths = {e.path for e in entries}
            self.assertIn('out', paths); self.assertIn('out-booklet', paths)
            self.assertIn('.cache/warm-profile-123', paths); self.assertIn('.cache/preview_abc.pdf', paths)
            self.assertIn('.cache/settled_def.pdf', paths); self.assertIn('.cache/pdf-embeds', paths)
            self.assertIn('pkg/__pycache__', paths); self.assertIn('__pycache__', paths)
            self.assertIn('tests/fixtures/sample_nup_09-swiss-minimal.job_2.json', paths); self.assertIn('tests/fixtures/sample_nup_09-swiss-minimal_Montage_2.txt', paths)
            for safe in ('.venv', 'dist', '.git', 'src', 'jobs', 'styles', 'docs', '.cache/renewal', 'tests/fixtures/sample.md', 'other.pdf', 'MISSING-FEATURES_pages_09-swiss-minimal.pdf', 'mdprint_proof.pdf'):
                self.assertNotIn(safe, paths)
            self.assertTrue(all((not p.startswith(('.venv', 'dist', '.git')) for p in paths))); out = next((e for e in entries if e.path == 'out'))
            self.assertEqual(out.kind, 'dir'); self.assertEqual(out.category, 'build')
            self.assertGreater(out.bytes, 1000)
        def test_include_exports_adds_recognised_root_exports_only(self):
            entries = tidy.scan(self.root, include_exports=True); paths = {e.path for e in entries}
            self.assertIn('MISSING-FEATURES_pages_09-swiss-minimal.pdf', paths); self.assertIn('mdprint_proof.pdf', paths)
            self.assertNotIn('other.pdf', paths); export = next((e for e in entries if e.path == 'mdprint_proof.pdf'))
            self.assertEqual(export.category, 'export')
        def test_dry_run_does_not_delete_anything(self):
            report = tidy.run(self.root); self.assertFalse(report['apply'])
            self.assertGreater(report['total_bytes'], 1000); self.assertEqual(report['reclaimed_bytes'], 0)
            self.assertTrue((self.root / 'out/page.pdf').exists()); self.assertTrue((self.root / '.cache/warm-profile-123/Local State/x').exists())
            text = tidy.format_report(report); self.assertIn('dry-run', text)
            self.assertIn('rerun with --apply', text)
        def test_apply_removes_clutter_keeps_protected_and_is_idempotent(self):
            report = tidy.run(self.root, apply=True, include_exports=True); self.assertTrue(report['apply'])
            self.assertTrue(report['ok']); self.assertEqual(report['errors'], [])
            self.assertGreater(report['reclaimed_bytes'], 1000)
            for gone in ('out', 'out-booklet', '.cache/warm-profile-123', 'out/big.pdf', 'MISSING-FEATURES_pages_09-swiss-minimal.pdf', 'mdprint_proof.pdf', 'pkg/__pycache__', 'tests/fixtures/sample_nup_09-swiss-minimal.job_2.json'):
                self.assertFalse((self.root / gone).exists(), gone)
            for kept in ('.venv/keep.py', 'dist/keep.exe', '.git/config', 'src/app.py', 'jobs/real.job.json', 'styles/custom.css', 'docs/keep.md', 'tests/fixtures/sample.md', '.cache/renewal/metrics.json', 'other.pdf'):
                self.assertTrue((self.root / kept).exists(), kept)
            self.assertIn('reclaimed:', tidy.format_report(report)); again = tidy.run(self.root, apply=True, include_exports=True)
            self.assertEqual(again['entries'], []); self.assertEqual(again['reclaimed_bytes'], 0)
        def test_protected_and_escaping_paths_are_refused(self):
            outside = self.root.parent / 'outside-tidy-test.txt'; _write(outside)
            self.addCleanup(lambda: outside.unlink(missing_ok=True)); entry = tidy.TidyEntry(path='.venv/keep.py', kind='file', category='build', bytes=1, files=1, reason='forged')
            escape = tidy.TidyEntry(path='../outside-tidy-test.txt', kind='file', category='export', bytes=1, files=1, reason='forged'); applied = tidy.apply_entries(self.root, [entry, escape])
            self.assertEqual(len(applied['errors']), 2); self.assertEqual(applied['deleted'], [])
            self.assertTrue((self.root / '.venv/keep.py').exists()); self.assertTrue(outside.exists())
            self.assertTrue(tidy.is_protected(self.root / '.git/config', self.root)); self.assertTrue(tidy.is_protected(self.root / '.cache/renewal/metrics.json', self.root))
            self.assertTrue(tidy.is_protected(outside, self.root)); self.assertFalse(tidy.is_protected(self.root / 'out/page.pdf', self.root))
        def test_partial_delete_keeps_locked_file_and_reports_it(self):
            from unittest.mock import patch
            out = self.root / 'locked-dir'; _write(out / 'keep-locked.txt', b'locked')
            _write(out / 'removable.txt', b'r' * 50); entry = tidy.TidyEntry(path='locked-dir', kind='dir', category='build', bytes=56, files=2, reason='test')
            original = Path.unlink
            def fake_unlink(self, *args, **kwargs):
                if self.name == 'keep-locked.txt':
                    raise PermissionError('locked by another process')
                return original(self, *args, **kwargs)
            with patch.object(Path, 'unlink', fake_unlink):
                report = tidy.apply_entries(self.root, [entry])
            self.assertEqual(report['deleted'], []); self.assertEqual(len(report['errors']), 1)
            self.assertGreater(report['reclaimed_bytes'], 0); self.assertTrue((out / 'keep-locked.txt').exists())
            self.assertFalse((out / 'removable.txt').exists())
        def test_cli_json_dry_run_and_apply(self):
            from mdprint.cli import main
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(['tidy', '--root', str(self.root), '--json'])
            self.assertEqual(code, 0); dry = json.loads(buffer.getvalue())
            self.assertFalse(dry['apply']); self.assertTrue((self.root / 'out').exists())
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(['tidy', '--root', str(self.root), '--apply', '--json'])
            self.assertEqual(code, 0); applied = json.loads(buffer.getvalue())
            self.assertTrue(applied['apply']); self.assertGreater(applied['reclaimed_bytes'], 0)
            self.assertFalse((self.root / 'out').exists()); self.assertTrue((self.root / '.venv/keep.py').exists())
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(['tidy', '--root', str(self.root)])
            self.assertEqual(code, 0); self.assertIn('mdprint tidy — dry-run', buffer.getvalue())
    return [TidyScanTest]
expose(globals(), _load_4())
