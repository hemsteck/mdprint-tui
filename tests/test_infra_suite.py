"""Consolidated behaviour suite: infra (8 original module(s)).
Sources: test_architecture_layers.py, test_audit.py, test_inventory.py, test_diagnostics.py, test_packaging.py, test_portable_runtime.py, test_startup.py, test_speed_tier.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import ast
    import subprocess
    import sys
    from pathlib import Path
    ROOT = Path(__file__).resolve().parent.parent; PKG = ROOT / 'mdprint'
    STYLE_CORE = ('cssbuild/', 'style_registry/', 'proof_inspection.py', 'css_doctor.py', 'cssdoctor/', 'css_keys.py', 'styles.py', 'typography.py', 'setting_info.py', 'colour.py', 'fields.py', 'fields_access.py', 'spec.py', 'presets/'); QT_NAMESPACE = 'PySide6'
    GUI_LAUNCHER = ('cli.py', 'mdprint.qt_gui.app')
    def _module_name(path: Path) -> str:
        return '.'.join(path.relative_to(ROOT).with_suffix('').parts)
    def _resolve_imports(nodes, package_parts: list[str]) -> set[str]:
        found: set[str] = set()
        for node in nodes:
            if isinstance(node, ast.Import):
                found.update((alias.name for alias in node.names))
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    keep = len(package_parts) - (node.level - 1); base = package_parts[:max(0, keep)]
                    if node.module:
                        found.add('.'.join(base + node.module.split('.')))
                    else:
                        found.update(('.'.join(base + [alias.name]) for alias in node.names))
                elif node.module:
                    found.add(node.module)
        return found
    def _imports(path: Path) -> set[str]:
        package_parts = _module_name(path).split('.')[:-1]; tree = ast.parse(path.read_text(encoding='utf-8'))
        return _resolve_imports(ast.walk(tree), package_parts)
    def _top_level_imports(path: Path) -> set[str]:
        package_parts = _module_name(path).split('.')[:-1]; tree = ast.parse(path.read_text(encoding='utf-8'))
        return _resolve_imports(tree.body, package_parts)
    def _style_core_files(name: str) -> list[Path]:
        path = PKG / name.rstrip('/')
        if path.is_dir():
            return sorted(path.rglob('*.py'))
        return [path]
    def _is_forbidden(target: str) -> bool:
        return target == QT_NAMESPACE or target.startswith(QT_NAMESPACE + '.') or target == 'mdprint.qt_gui' or target.startswith('mdprint.qt_gui.')
    class StylingEngineLayeringTest(unittest.TestCase):
        def test_non_gui_modules_never_import_qt_or_qt_gui(self):
            offenders: list[str] = []
            for path in sorted(PKG.rglob('*.py')):
                rel = path.relative_to(PKG)
                if rel.parts and rel.parts[0] == 'qt_gui':
                    continue
                top_level = _top_level_imports(path)
                for target in sorted(_imports(path)):
                    if not _is_forbidden(target):
                        continue
                    allowed = rel.as_posix() == GUI_LAUNCHER[0] and target == GUI_LAUNCHER[1] and (target not in top_level)
                    if not allowed:
                        offenders.append(f'{rel}: imports {target}')
            self.assertEqual(offenders, [], 'core/CLI/HTTP code must not depend on Qt/GUI')
        def test_style_core_has_no_ui_dependencies(self):
            offenders: list[str] = []
            for name in STYLE_CORE:
                for path in _style_core_files(name):
                    for target in sorted(_imports(path)):
                        if _is_forbidden(target) or target.startswith('mdprint.tui') or target.startswith('mdprint.gui'):
                            offenders.append(f'{path.relative_to(PKG)}: imports {target}')
            self.assertEqual(offenders, [])
        def test_style_core_imports_without_loading_qt(self):
            command = 'import sys; ' + '; '.join((f"import mdprint.{(name[:-3] if name.endswith('.py') else name.rstrip('/'))}" for name in STYLE_CORE)) + "; assert 'PySide6' not in sys.modules, sorted(m for m in sys.modules if m.startswith('PySide6'))"; proc = subprocess.run([sys.executable, '-c', command], cwd=ROOT, capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
    class ProductSurfaceTest(unittest.TestCase):
        def test_no_tui_package_or_dependency(self):
            self.assertFalse((PKG / 'tui').exists(), 'mdprint must not ship a terminal UI package')
            for name in ('requirements.txt', 'pyproject.toml'):
                text = (ROOT / name).read_text(encoding='utf-8').lower(); self.assertNotIn('textual', text, f'{name} must not declare the Textual TUI framework')
    class QtPackageLayeringTest(unittest.TestCase):
        def test_qt_gui_does_not_import_legacy_tui_or_gui(self):
            offenders: list[str] = []
            for path in sorted((PKG / 'qt_gui').rglob('*.py')):
                for target in sorted(_imports(path)):
                    if target.startswith('mdprint.tui') or target.startswith('mdprint.gui'):
                        offenders.append(f'{path.name}: imports {target}')
            self.assertEqual(offenders, [], 'Qt workbench must use core services, not legacy UI surfaces')
    return [StylingEngineLayeringTest, ProductSurfaceTest, QtPackageLayeringTest]
expose(globals(), _load_1())
def _load_2():
    import ast
    import contextlib
    import io
    import json
    import re
    from pathlib import Path
    from unittest import mock

    from mdprint import audit
    from mdprint.cli import main
    ROOT = Path(__file__).resolve().parents[1]; PKG = ROOT / 'mdprint'
    _SILENT_EXCEPT = re.compile('^[ \\t]*except\\b[^\\n]*:[ \\t]*\\n[ \\t]*pass[ \\t]*(?:\\n|$)', re.M)
    def run_cli(*argv: str) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(list(argv))
        return (code, buffer.getvalue())
    class SilentExceptTest(unittest.TestCase):
        def test_regex_count_matches_the_audit(self):
            per: dict[str, int] = {}
            for path in sorted(PKG.rglob('*.py')):
                n = len(_SILENT_EXCEPT.findall(path.read_text(encoding='utf-8', errors='ignore')))
                if n:
                    per[path.relative_to(ROOT).as_posix()] = n
            data = audit.silent_excepts(); self.assertEqual(data['count'], sum(per.values()))
            self.assertEqual({p: len(v) for p, v in data['by_file'].items()}, per)
        def test_every_listed_line_really_is_a_bare_pass(self):
            for path, lines in audit.silent_excepts()['by_file'].items():
                tree = ast.parse((ROOT / path).read_text(encoding='utf-8')); bare = {node.lineno for node in ast.walk(tree) if isinstance(node, ast.ExceptHandler) and len(node.body) == 1 and isinstance(node.body[0], ast.Pass)}
                self.assertEqual(set(lines), bare, path)
        def test_the_budget_is_a_threshold(self):
            data = audit.silent_excepts(); self.assertEqual(data['ok'], data['count'] <= data['budget'])
    class BigModuleTest(unittest.TestCase):
        def test_the_flagged_modules_are_independently_measured(self):
            expected = []
            for path in sorted(PKG.rglob('*.py')):
                lines = len(path.read_text(encoding='utf-8', errors='ignore').splitlines())
                if lines > audit.BIG_MODULE_LINES:
                    expected.append((path.relative_to(ROOT).as_posix(), lines))
            expected.sort(key=lambda row: -row[1]); data = audit.big_modules()
            self.assertEqual([(r['path'], r['lines']) for r in data['modules']], expected)
            for row in data['modules']:
                self.assertGreater(row['lines'], data['threshold'])
    class SpecDriftTest(unittest.TestCase):
        def test_reported_fields_have_no_row(self):
            import dataclasses

            from mdprint import fields as F
            from mdprint import spec
            keys = set(F.FIELDS_BY_KEY) | set(F.VIRTUAL_KEYS); owners = {'content': spec.ContentSpec, 'sheet': spec.SheetSpec, 'css': spec.CssSpec}
            for key in audit.spec_table_drift()['items']:
                self.assertNotIn(key, keys, f'{key} already has a row'); prefix, _dot, leaf = key.partition('.')
                names = {f.name for f in dataclasses.fields(owners[prefix])}; self.assertIn(leaf, names, key)
    class UnreadSettingsTest(unittest.TestCase):
        def test_reported_keys_are_read_by_nothing(self):
            from mdprint import fields as F
            sources = {p: p.read_text(encoding='utf-8', errors='ignore') for p in PKG.rglob('*.py') if p.name not in ('spec.py', 'fields.py')}
            for key in audit.unread_settings()['items']:
                self.assertNotIn(key, F.VIRTUAL_KEYS, f'{key} is a virtual row, not unread'); leaf = key.rpartition('.')[2]
                hits = sum((len(re.findall(f'\\b{re.escape(leaf)}\\b', text)) for text in sources.values())); self.assertEqual(hits, 0, key)
    class StyleFontTest(unittest.TestCase):
        def test_first_face_and_installation_are_read_independently(self):
            from mdprint import fonts
            from mdprint.styles import parse_root_vars
            files = sorted((PKG / 'styles').glob('*.css')); data = audit.style_fonts()
            self.assertEqual(data['total'], len(files)); self.assertEqual(data['total'], 17, "the catalogue's 16 styles plus 00_base.css")
            by_file = {row['file']: row for row in data['items']}
            for path in files:
                stack = parse_root_vars(path.read_text(encoding='utf-8')).get('--mdp-body-font', ''); face = stack.split(',')[0].strip().strip('"\'') if stack else ''
                self.assertEqual(by_file[path.name]['face'], face, path.name); self.assertEqual(by_file[path.name]['installed'], bool(face) and fonts.is_installed(face), path.name)
    class GuideTest(unittest.TestCase):
        def test_a_reported_mode_emits_cuts_the_rule_undersells(self):
            from mdprint import impose
            for item in audit.guide_drift()['modes']:
                plan, geom = audit._plan_for_mode(item['mode']); self.assertTrue(plan.cut_lines, item['mode'])
                self.assertNotEqual(impose.resolve_style_guides(plan, geom), 'fold+cut')
        def test_no_mode_with_cuts_resolves_to_none(self):
            from mdprint import impose, spec
            for mode in spec.MODES:
                plan, geom = audit._plan_for_mode(mode)
                if plan.cut_lines:
                    self.assertNotEqual(impose.resolve_style_guides(plan, geom), 'none', mode)
    class ReportTest_audit(unittest.TestCase):
        def test_ok_agrees_with_the_failures(self):
            data = audit.run(); self.assertEqual(data['failures'], audit.hard_failures(data))
            self.assertEqual(data['ok'], not data['failures'])
        def test_the_report_stays_short(self):
            text = audit.text_report(audit.run()); self.assertLessEqual(len(text.splitlines()), 60)
        def test_run_is_json_serialisable(self):
            json.dumps(audit.run())
    class AuditCliTest(unittest.TestCase):
        def test_exit_code_follows_the_thresholds(self):
            code, out = run_cli('audit'); self.assertEqual(code, 0 if audit.run()['ok'] else 1)
            self.assertIn('mdprint audit', out)
        def test_json_output_has_every_measure(self):
            code, out = run_cli('audit', '--json'); self.assertEqual(code, 0 if audit.run()['ok'] else 1)
            blob = json.loads(out)
            for key in ('silent_excepts', 'big_modules', 'spec_drift', 'unread_settings', 'styles', 'guides', 'failures', 'ok'):
                self.assertIn(key, blob)
    class SettingsDocsTest(unittest.TestCase):
        def test_one_row_per_setting_grouped_by_section(self):
            from mdprint import fields as F
            code, out = run_cli('settings', '--docs'); self.assertEqual(code, 0)
            self.assertIn('SETTINGS.md', out); text = (ROOT / 'docs' / 'SETTINGS.md').read_text(encoding='utf-8')
            for field in F.FIELDS:
                self.assertIn(f'`{field.key}`', text, field.key)
            for section in F.SECTIONS:
                if F.fields_of_section(section):
                    self.assertIn(f'## {section}', text)
            rows = [line for line in text.splitlines() if line.startswith('| `')]; self.assertEqual(len(rows), len(F.FIELDS))
    class DoctorTest(unittest.TestCase):
        def test_health_line_covers_the_four_checks(self):
            from mdprint.cli import _health_line
            line = _health_line({'browser': 'C:/x/msedge.exe', 'weasyprint': True, 'styles': 16}, {'failures': []}); self.assertIn('renderer', line)
            self.assertIn('msedge.exe', line); self.assertIn('fonts', line)
            self.assertIn('settings store', line); self.assertIn('audit', line)
            self.assertIn('clean', line)
        def test_an_unanswerable_check_prints_unknown(self):
            from mdprint.cli import _health_line
            with mock.patch('mdprint.styles.get_style', side_effect=RuntimeError('boom')):
                line = _health_line({'browser': None}, {'failures': None})
            self.assertIn('unknown', line); self.assertIn('no — no Edge/Chrome', line)
        def test_the_doctor_command_prints_the_health_block(self):
            code, out = run_cli('doctor'); self.assertIn('health:', out)
            self.assertIn('renderer', out); self.assertIn('settings store', out)
    return [SilentExceptTest, BigModuleTest, SpecDriftTest, UnreadSettingsTest, StyleFontTest, GuideTest, ReportTest_audit, AuditCliTest, SettingsDocsTest, DoctorTest]
expose(globals(), _load_2())
def _load_3():
    import contextlib
    import io
    import json
    import tempfile
    from pathlib import Path

    from mdprint import __version__, cli, inventory
    class InventoryTest(unittest.TestCase):
        def test_inventory_has_components_licences_and_renderers(self):
            data = inventory.build_inventory(); encoded = json.dumps(data, ensure_ascii=False)
            self.assertEqual(data['inventory_version'], 1); self.assertEqual(data['mdprint']['version'], __version__)
            self.assertEqual(data['mdprint']['schema_version'], 3); self.assertEqual(data['mdprint']['token_count'], 289)
            self.assertEqual(len(data['mdprint']['registry_hash']), 64); rows = {row['name']: row for row in data['components']}
            self.assertIn('mdprint', rows); self.assertIn('pymupdf', rows)
            self.assertTrue(rows['pymupdf']['installed']); self.assertTrue(rows['pymupdf']['version'])
            self.assertTrue(rows['pymupdf']['license']); self.assertIn('PySide6-Essentials', rows)
            self.assertTrue(rows['PySide6-Essentials']['installed'])
            for key in ('chromium', 'weasyprint', 'vivliostyle'):
                self.assertIn(key, data['renderers']); self.assertIn('available', data['renderers'][key])
            self.assertTrue(data['renderers']['weasyprint']['version']); self.assertNotIn(str(Path.home()), encoded)
        def test_format_inventory_is_readable(self):
            text = inventory.format_inventory(inventory.build_inventory()); self.assertIn('mdprint inventory', text)
            self.assertIn('Components:', text); self.assertIn('Renderers:', text)
            self.assertIn('pymupdf', text)
        def test_cli_inventory_json_and_output_file(self):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(['inventory', '--json'])
            self.assertEqual(code, 0); data = json.loads(out.getvalue())
            self.assertEqual(data['mdprint']['version'], __version__)
            with tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / 'inventory.json'; quiet = io.StringIO()
                with contextlib.redirect_stdout(quiet):
                    code = cli.main(['inventory', '--json', '-o', str(target), '--quiet'])
                self.assertEqual(code, 0); self.assertIn('Wrote', quiet.getvalue())
                saved = json.loads(target.read_text(encoding='utf-8')); self.assertEqual(saved['inventory_version'], 1)
            text = io.StringIO()
            with contextlib.redirect_stdout(text):
                self.assertEqual(cli.main(['inventory']), 0)
            self.assertIn('mdprint inventory', text.getvalue())
    return [InventoryTest]
expose(globals(), _load_3())
def _load_4():
    import contextlib
    import io
    import json
    import os
    import tempfile
    from pathlib import Path

    from mdprint import cli, diagnostics, presets
    from mdprint.spec import Job
    class DiagnosticsTest_diagnostics(unittest.TestCase):
        def test_redaction_removes_paths_home_and_terms(self):
            home = os.path.expanduser('~'); text = f'failed in {home}\\Documents\\secret.md and D:\\work\\project\\file.md and \\\\server\\share\\out.pdf on OfficeLaserJet'
            redacted = diagnostics.redact_text(text, extra_terms=['OfficeLaserJet']); self.assertNotIn(home, redacted)
            self.assertNotIn('D:\\work', redacted); self.assertNotIn('server\\share', redacted)
            self.assertNotIn('OfficeLaserJet', redacted); self.assertIn('<home>', redacted)
            self.assertIn('file.md', redacted); self.assertIn('out.pdf', redacted)
            self.assertIn('<redacted>', redacted); self.assertEqual(diagnostics.redact_text(text, redact=False), text)
        def test_report_json_round_trip_and_job_findings(self):
            job = presets.default_job(); job.sheet.paper = 'A7'
            job.content.body_size_pt = 5.0; job.mode = 'booklet'
            report = diagnostics.build_report(job, extra_terms=['OfficeLaserJet']); encoded = json.dumps(report)
            decoded = json.loads(encoded); self.assertEqual(decoded['diagnostics_version'], 1)
            self.assertEqual(decoded['schema_version'], 3); self.assertEqual(decoded['token_count'], 289)
            self.assertEqual(len(decoded['registry_hash']), 64); self.assertIn('renderers', decoded)
            self.assertIn('job', decoded); self.assertTrue(any((issue['code'] for issue in decoded['job']['issues'])))
            self.assertNotIn(os.path.expanduser('~'), encoded); text = diagnostics.format_report(decoded)
            self.assertIn('mdprint diagnostics', text); self.assertIn('audit ok', text)
        def test_cli_diagnostics_redacts_and_writes_file(self):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(['diagnostics', '--json'])
            self.assertEqual(code, 0); data = json.loads(out.getvalue())
            self.assertEqual(data['diagnostics_version'], 1); self.assertNotIn('browser_path', data['renderers'])
            self.assertEqual(data['renderers']['browser'], os.path.basename(data['renderers']['browser']))
            with tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / 'diag.json'; job = presets.default_job()
                job.mode = 'booklet'; job_path = Path(tmp) / 'job.json'
                job.save(job_path); quiet = io.StringIO()
                with contextlib.redirect_stdout(quiet):
                    code = cli.main(['diagnostics', '--json', '--job', str(job_path), '--redact-terms', 'OfficeLaserJet', '-o', str(target), '--quiet'])
                self.assertEqual(code, 0); self.assertEqual(quiet.getvalue().strip(), f'Wrote {target}')
                saved = json.loads(target.read_text(encoding='utf-8')); self.assertIn('job', saved)
                self.assertNotIn(str(Path.home()), target.read_text(encoding='utf-8')); unredacted = io.StringIO()
                with contextlib.redirect_stdout(unredacted):
                    code = cli.main(['diagnostics', '--json', '--no-redact'])
                self.assertEqual(code, 0); raw = json.loads(unredacted.getvalue())
                self.assertIn('browser_path', raw['renderers']); self.assertTrue(Path(raw['renderers']['browser_path']).is_absolute())
            code = cli.main(['diagnostics', '--job', str(Path(tmp) / 'missing.json')]); self.assertEqual(code, 2)
    return [DiagnosticsTest_diagnostics]
expose(globals(), _load_4())
def _load_5():
    import ast
    import importlib
    import subprocess
    import sys
    from pathlib import Path
    ROOT = Path(__file__).resolve().parent.parent; PKG = ROOT / 'mdprint'
    THIRD_PARTY = {'markdown_it': 'markdown-it-py', 'mdit_py_plugins': 'mdit-py-plugins', 'fitz': 'PyMuPDF', 'pymupdf': 'PyMuPDF', 'pygments': 'pygments'}
    def _modules():
        for path in sorted(PKG.rglob('*.py')):
            name = '.'.join(path.relative_to(ROOT).with_suffix('').parts); yield (name, path)
    class ImportAllTest(unittest.TestCase):
        def test_every_module_imports(self):
            qt_installed = importlib.util.find_spec('PySide6') is not None
            for name, _path in _modules():
                if name.startswith('mdprint.qt_gui.') and (not qt_installed):
                    continue
                with self.subTest(module=name):
                    importlib.import_module(name)
        def test_desktop_and_cli_import(self):
            importlib.import_module('mdprint.qt_gui'); importlib.import_module('mdprint.cli')
        def test_cli_is_independent_of_desktop_toolkits(self):
            command = "import sys; import mdprint.cli; mdprint.cli.build_parser(); assert 'tkinter' not in sys.modules and 'PySide6' not in sys.modules"; subprocess.run([sys.executable, '-c', command], cwd=ROOT, check=True, timeout=30)
    class RequirementsTest(unittest.TestCase):
        def test_third_party_imports_are_declared(self):
            req = (ROOT / 'requirements.txt').read_text(encoding='utf-8').lower(); used: set[str] = set()
            for _name, path in _modules():
                tree = ast.parse(path.read_text(encoding='utf-8'))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        names = [alias.name.split('.')[0] for alias in node.names]
                    elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                        names = [node.module.split('.')[0]]
                    else:
                        continue
                    used.update((n for n in names if n in THIRD_PARTY))
            missing = sorted({THIRD_PARTY[n] for n in used if THIRD_PARTY[n].lower() not in req}); self.assertEqual(missing, [], f'imported but not in requirements.txt: {missing}')
    class Python310SyntaxTest(unittest.TestCase):
        def test_every_module_parses_as_python_310(self):
            failures = []
            for path in sorted(PKG.rglob('*.py')):
                try:
                    ast.parse(path.read_text(encoding='utf-8'), filename=str(path), feature_version=(3, 10))
                except SyntaxError as exc:
                    failures.append(f'{path.name}:{exc.lineno}: {exc.msg}')
            self.assertEqual(failures, [], 'these modules do not parse on Python 3.10')
    return [ImportAllTest, RequirementsTest, Python310SyntaxTest]
expose(globals(), _load_5())
def _load_6():
    import os
    import tempfile
    from pathlib import Path
    from unittest import mock

    from mdprint import paths, render, vivliostyle
    class BundledBrowserTest(unittest.TestCase):
        def setUp(self):
            self.addCleanup(setattr, render, '_FOUND_BROWSER', render._FOUND_BROWSER); render._FOUND_BROWSER = None
            scratch = tempfile.TemporaryDirectory(); self.addCleanup(scratch.cleanup)
            self.root = Path(scratch.name)
        def test_bundled_browser_is_the_vivliostyle_chrome(self):
            chrome = self.root / 'vivliostyle' / 'browser' / 'chrome.exe'; chrome.parent.mkdir(parents=True)
            chrome.write_bytes(b'MZ')
            with mock.patch('mdprint.paths.data_root', return_value=self.root):
                self.assertEqual(render._bundled_browser(), chrome); self.assertEqual(render.find_browser(), chrome)
                self.assertTrue(render.is_bundled_browser(chrome)); self.assertFalse(render.is_bundled_browser(self.root / 'other.exe'))
        def test_runtime_browser_dir_is_also_discovered(self):
            chrome = self.root / 'runtime' / 'chromium' / 'chrome.exe'; chrome.parent.mkdir(parents=True)
            chrome.write_bytes(b'MZ')
            with mock.patch('mdprint.paths.data_root', return_value=self.root):
                self.assertEqual(render._bundled_browser(), chrome)
        def test_missing_bundled_browser_falls_back_to_system(self):
            system = self.root / 'msedge.exe'; system.write_bytes(b'MZ')
            with mock.patch('mdprint.paths.data_root', return_value=self.root), mock.patch.object(render, '_bundled_browser', return_value=None), mock.patch.object(render.shutil, 'which', side_effect=lambda name: str(system) if name == 'msedge' else None):
                self.assertEqual(render.find_browser(), system)
        def test_env_browser_override_wins(self):
            chrome = self.root / 'my-chrome.exe'; chrome.write_bytes(b'MZ')
            with mock.patch.dict(os.environ, {'MDPRINT_BROWSER': str(chrome)}):
                self.assertEqual(render.find_browser(), chrome)
        def test_staged_vivliostyle_bundle_is_used_from_env(self):
            bundle = self.root / 'vivliostyle'; (bundle / 'browser').mkdir(parents=True)
            (bundle / 'node_modules' / '@vivliostyle' / 'cli' / 'dist').mkdir(parents=True); (bundle / 'node.exe').write_bytes(b'MZ')
            (bundle / 'browser' / 'chrome.exe').write_bytes(b'MZ'); (bundle / 'node_modules' / '@vivliostyle' / 'cli' / 'dist' / 'cli.js').write_text('')
            with mock.patch.dict(os.environ, {'MDPRINT_VIVLIOSTYLE_BUNDLE': str(bundle)}):
                command, browser = vivliostyle.runtime()
            self.assertEqual(command, [str(bundle / 'node.exe'), str(bundle / 'node_modules' / '@vivliostyle' / 'cli' / 'dist' / 'cli.js')]); self.assertEqual(browser, bundle / 'browser' / 'chrome.exe')
    class PortableConfigTest(unittest.TestCase):
        def test_frozen_build_keeps_settings_beside_the_exe(self):
            scratch = tempfile.TemporaryDirectory(); self.addCleanup(scratch.cleanup)
            exe = Path(scratch.name) / 'mdprint.exe'; exe.write_bytes(b'MZ')
            with mock.patch.object(paths, 'is_frozen', return_value=True), mock.patch.object(paths.sys, 'executable', str(exe)), mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop('MDPRINT_DATA_DIR', None); expected = Path(scratch.name).resolve() / 'mdprint-data'
                self.assertEqual(paths.config_dir(), expected); self.assertTrue(expected.is_dir())
        def test_source_checkout_uses_per_user_appdata(self):
            with mock.patch.object(paths, 'is_frozen', return_value=False), mock.patch.dict(os.environ, {'LOCALAPPDATA': 'C:/Users/Test'}, clear=False):
                os.environ.pop('MDPRINT_DATA_DIR', None); os.environ.pop('XDG_CONFIG_HOME', None)
                self.assertEqual(paths.config_dir(), Path('C:/Users/Test') / 'mdprint')
        def test_data_dir_env_override(self):
            with mock.patch.dict(os.environ, {'MDPRINT_DATA_DIR': 'D:/portable-settings'}):
                self.assertEqual(paths.config_dir(), Path('D:/portable-settings'))
        def test_prepare_weasyprint_exposes_bundled_fonts(self):
            scratch = tempfile.TemporaryDirectory(); self.addCleanup(scratch.cleanup)
            root = Path(scratch.name); conf = root / 'etc' / 'fonts' / 'fonts.conf'
            conf.parent.mkdir(parents=True); conf.write_text('<fontconfig/>', encoding='utf-8')
            with mock.patch.object(paths, 'data_root', return_value=root), mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop('FONTCONFIG_FILE', None); os.environ.pop('MDPRINT_GTK_RUNTIME', None)
                render._prepare_weasyprint(); self.assertEqual(os.environ.get('FONTCONFIG_FILE'), str(conf))
    return [BundledBrowserTest, PortableConfigTest]
expose(globals(), _load_6())
def _load_7():
    from types import SimpleNamespace
    from unittest.mock import patch
    class DesktopStartupTest(unittest.TestCase):
        def test_gui_run_uses_single_qapplication(self):
            calls: list[tuple] = []
            class FakeApplication:
                def __init__(self, args):
                    calls.append(('init', list(args)))
                def setApplicationName(self, name):
                    calls.append(('name', name))
                def setWindowIcon(self, icon):
                    calls.append(('icon',))
                def setStyle(self, style):
                    calls.append(('style', style))
                def setPalette(self, palette):
                    calls.append(('palette',))
                def setStyleSheet(self, sheet):
                    calls.append(('stylesheet',))
                def exec(self):
                    calls.append(('exec',)); return 0
            class FakeWindow:
                def __init__(self, job):
                    self.job = job; self.worker = SimpleNamespace(shutdown=lambda: calls.append(('shutdown',)))
                def show(self):
                    calls.append(('show',))
            class FakeSettings:
                def __init__(self, *args, **kwargs):
                    pass
                def value(self, key, default=None):
                    return default
                def setValue(self, key, value):
                    pass
            from mdprint.qt_gui import app as app_module
            with patch.object(app_module, 'QApplication', FakeApplication), patch.object(app_module, 'QIcon', lambda *a: object()), patch.object(app_module, 'QSettings', FakeSettings), patch.object(app_module, 'apply_theme', lambda *a, **k: 'compact'), patch.object(app_module, 'MainWindow', FakeWindow), patch.object(app_module.render, 'stop_warm', lambda: None):
                result = app_module.run()
            self.assertEqual(result, 0); self.assertIn(('init', ['mdprint']), calls)
            self.assertIn(('name', 'mdprint'), calls); self.assertIn(('show',), calls)
            self.assertIn(('exec',), calls)
        def test_setting_row_pin_is_parented_before_it_is_shown(self):
            from PySide6.QtWidgets import QApplication, QToolButton

            from mdprint import fields
            from mdprint.qt_gui.settings_widgets import SettingRow
            self.assertIsNotNone(QApplication.instance() or QApplication(['test-startup'])); field = next((f for f in fields.FIELDS if f.group == 'format'))
            original = QToolButton.setVisible; seen: list[tuple[bool, bool]] = []
            def spy(button, visible):
                seen.append((button.isWindow(), bool(visible))); return original(button, visible)
            with patch.object(QToolButton, 'setVisible', spy):
                row = SettingRow(field)
            self.assertFalse(any((is_window and visible for is_window, visible in seen))); self.assertFalse(row.pin.isWindow())
            self.assertTrue(row.isAncestorOf(row.pin))
        def test_cli_gui_dispatches_to_app_run_without_subprocess(self):
            from mdprint import cli
            args = SimpleNamespace(inputs=[], job='', style_dir=None, theme=None)
            with patch.dict('sys.modules', {'mdprint.qt_gui.app': SimpleNamespace(run=lambda **kw: 0)}):
                self.assertEqual(cli.cmd_gui(args), 0)
    return [DesktopStartupTest]
expose(globals(), _load_7())
def _load_8():
    from tests import speed
    def _names(suite) -> set[str]:
        found: set[str] = set()
        for item in suite:
            if isinstance(item, unittest.TestSuite):
                found |= _names(item)
            else:
                found.add(item.id())
        return found
    class SpeedTierTest(unittest.TestCase):
        def test_the_decorator_never_skips_a_test(self):
            def sample():
                return 'ran'
            marked = speed.needs_idle()(sample); self.assertIs(marked, sample, 'the decorator must return the test unchanged')
            self.assertFalse(getattr(marked, '__unittest_skip__', False), "a timing test must never be hidden by the machine's load")
        def test_the_desktop_workflows_are_in_the_suite(self):
            from tests import test_qt_core_suite
            collected = _names(unittest.defaultTestLoader.loadTestsFromModule(test_qt_core_suite))
            for test_id in ('tests.test_qt_core_suite.TestQtWorkbench.test_draft_only_opens_the_reading_pane', 'tests.test_qt_core_suite.TestQtWorkbench.test_build_scope_and_opt_in_extras'):
                self.assertIn(test_id, collected, 'a timing test disappeared from the collected suite')
    return [SpeedTierTest]
expose(globals(), _load_8())
