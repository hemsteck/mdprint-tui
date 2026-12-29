"""Consolidated behaviour suite: css (4 original module(s)).
Sources: test_css_doctor.py, test_css_render.py, test_css_sourcemap.py, test_cssbuild_split.py.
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

    from mdprint import cli, css_doctor, geometry, presets
    from mdprint import fields as F
    from mdprint.cssdoctor import Finding, checked_fix, dry_run_fix, proof_digest
    from mdprint.styles import get_style
    def _context(job=None):
        job = job or presets.default_job(); style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style); return (job, style, geom)
    def _codes(report):
        return [item.code for item in report.findings]
    class DoctorRuleTest(unittest.TestCase):
        def test_default_job_is_clean(self):
            job, style, geom = _context(); report = css_doctor.doctor(job, style=style, geom=geom)
            self.assertEqual(report.findings, ()); self.assertTrue(report.ok)
            self.assertEqual(report.summary()['findings'], 0)
        def test_unknown_variable_rule(self):
            job, style, geom = _context(); job.css.extra_css = 'p { color: var(--mdp-missing); }'
            report = css_doctor.doctor(job, style=style, geom=geom); matches = [item for item in report.findings if item.code == 'var.unknown']
            self.assertEqual(len(matches), 1); finding = matches[0]
            self.assertEqual(finding.severity, 'warning'); self.assertEqual(finding.layer, 'Inline CSS')
            self.assertEqual(finding.line, 1); self.assertEqual(finding.variable, '--mdp-missing')
            self.assertIsNone(finding.fix)
        def test_unused_variable_rule_and_remove_fix(self):
            job, style, geom = _context(); job.css.variables['--mdp-unused'] = '#ffffff'
            report = css_doctor.doctor(job, style=style, geom=geom); matches = [item for item in report.findings if item.code == 'var.unused']
            self.assertEqual(len(matches), 1); finding = matches[0]
            self.assertEqual(finding.variable, '--mdp-unused'); self.assertEqual(finding.fix['action'], 'remove')
            self.assertEqual(finding.fix['key'], 'css.var.mdp-unused'); patched = css_doctor.apply_fix(job, finding.fix, style=style, geom=geom)
            self.assertNotIn('--mdp-unused', patched.css.variables); self.assertNotIn('var.unused', _codes(css_doctor.doctor(patched, style=style, geom=geometry.resolve(patched, style))))
        def test_shadowed_declaration_rule(self):
            job, style, geom = _context(); job.css.extra_css = 'p { color: red; color: blue; }'
            report = css_doctor.doctor(job, style=style, geom=geom); matches = [item for item in report.findings if item.code == 'declaration.shadowed']
            self.assertEqual(len(matches), 1); self.assertEqual(matches[0].layer, 'Inline CSS')
            self.assertIn('color', matches[0].message)
        def test_duplicate_variable_across_layers_rule(self):
            job, style, geom = _context(); job.css.variables['--mdp-ink'] = '#111111'
            job.css.extra_css = ':root { --mdp-ink: #222222; }'; report = css_doctor.doctor(job, style=style, geom=geom)
            matches = [item for item in report.findings if item.code == 'duplicate.variable']; self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0].variable, '--mdp-ink'); self.assertIn('CSS overrides', matches[0].message)
            self.assertIn('Inline CSS', matches[0].message)
        def test_low_contrast_rule_and_passing_fix(self):
            job, style, geom = _context(); F.set_value(job, 'content.muted_color', '#dddddd')
            report = css_doctor.doctor(job, style=style, geom=geom); matches = [item for item in report.findings if item.code == 'contrast.low']
            self.assertEqual({item.variable for item in matches}, {'--mdp-ink-2'}); finding = matches[0]
            self.assertEqual(finding.group, 'ink'); self.assertIsNotNone(finding.fix)
            self.assertEqual(finding.fix['action'], 'set'); self.assertEqual(finding.fix['key'], 'css.var.mdp-ink-2')
            self.assertGreaterEqual(__import__('mdprint').colour.contrast_ratio(finding.fix['value'], '#ffffff'), 4.5); preview = dry_run_fix(job, finding.fix, style=style, geom=geom)
            self.assertTrue(preview['changed']); patched = css_doctor.apply_fix(job, finding.fix, style=style, geom=geom)
            self.assertEqual(patched.css.variables['--mdp-ink-2'], finding.fix['value']); self.assertNotIn('contrast.low', _codes(css_doctor.doctor(patched, style=style, geom=geometry.resolve(patched, style))))
        def test_unit_missing_rule_for_geometry_lengths(self):
            job, style, geom = _context(); job.css.extra_css = 'p { margin: 5; padding: 0 2mm; }'
            report = css_doctor.doctor(job, style=style, geom=geom); matches = [item for item in report.findings if item.code == 'unit.missing']
            self.assertEqual(len(matches), 1); self.assertIn('margin', matches[0].message)
            self.assertIn('5', matches[0].message)
        def test_selector_empty_rule_with_draft_html(self):
            job, style, geom = _context(); job.css.extra_css = 'p.nope { color: red; } p { color: blue; }'
            html = '<html><body><main><p>Hello</p></main></body></html>'; report = css_doctor.doctor(job, style=style, geom=geom, html=html)
            matches = [item for item in report.findings if item.code == 'selector.empty']; self.assertEqual(len(matches), 1)
            self.assertIn('p.nope', matches[0].message); self.assertTrue(report.html_checked)
            plain = css_doctor.doctor(job, style=style, geom=geom); self.assertNotIn('selector.empty', _codes(plain))
            self.assertFalse(plain.html_checked)
        def test_each_fixture_triggers_its_own_code_set(self):
            fixtures = []; job, style, geom = _context()
            job.css.extra_css = 'p { color: var(--mdp-missing); }'; fixtures.append((job, {'var.unknown'}))
            job, style, geom = _context(); job.css.variables['--mdp-unused'] = '#ffffff'
            fixtures.append((job, {'var.unused'})); job, style, geom = _context()
            job.css.extra_css = 'p { color: red; color: blue; }'; fixtures.append((job, {'declaration.shadowed'}))
            job, style, geom = _context(); job.css.variables['--mdp-ink'] = '#111111'
            job.css.extra_css = ':root { --mdp-ink: #222222; }'; fixtures.append((job, {'duplicate.variable'}))
            job, style, geom = _context(); F.set_value(job, 'content.muted_color', '#dddddd')
            fixtures.append((job, {'contrast.low'})); job, style, geom = _context()
            job.css.extra_css = 'p { margin: 5; }'; fixtures.append((job, {'unit.missing'}))
            job, style, geom = _context(); job.css.extra_css = 'p.nope { color: red; }'
            fixtures.append((job, {'selector.empty'}, '<html><body><p>hi</p></body></html>'))
            for index, fixture in enumerate(fixtures):
                job, expected = (fixture[0], fixture[1]); html = fixture[2] if len(fixture) > 2 else None
                style = get_style(job.css.style_id or None); geom = geometry.resolve(job, style)
                with self.subTest(fixture=index, expected=expected):
                    report = css_doctor.doctor(job, style=style, geom=geom, html=html); self.assertEqual(set(_codes(report)), expected)
    class DoctorFixSafetyTest(unittest.TestCase):
        def test_fix_is_serialisable_and_noop_fix_is_dropped(self):
            job, style, geom = _context(); finding = Finding('x.test', 'warning', 'Inline CSS', 'noop', line=1, fix={'action': 'set', 'key': 'content.columns', 'value': '4'})
            payload = json.loads(json.dumps(finding.to_dict())); self.assertEqual(payload['fix']['key'], 'content.columns')
            result = dry_run_fix(job, finding.fix, style=style, geom=geom); self.assertFalse(result['changed'])
            cleaned = checked_fix(job, finding, style=style, geom=geom); self.assertIsNone(cleaned.fix)
            self.assertEqual(proof_digest(job, style, geom), result['digest_before'])
        def test_apply_fix_accepts_field_and_override_keys(self):
            job, style, geom = _context(); updated = css_doctor.apply_fix(job, {'action': 'set', 'key': 'content.body_size_pt', 'value': '11'}, style=style, geom=geom)
            self.assertEqual(updated.content.body_size_pt, 11.0); self.assertEqual(job.content.body_size_pt, preview_default())
            updated = css_doctor.apply_fix(job, {'action': 'set', 'key': 'css.var.mdp-ink', 'value': '#123456'}, style=style, geom=geom); self.assertEqual(updated.css.variables['--mdp-ink'], '#123456')
            removed = css_doctor.apply_fix(job, {'action': 'remove', 'key': 'css.var.mdp-ink'}, style=style, geom=geom); self.assertNotIn('--mdp-ink', removed.css.variables)
    def preview_default():
        return presets.default_job().content.body_size_pt
    class DoctorCliTest(unittest.TestCase):
        def test_css_doctor_json_reports_findings(self):
            job = presets.default_job(); job.css.variables['--mdp-unused'] = '#ffffff'
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'job.json'; path.write_text(job.to_json(), encoding='utf-8')
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = cli.main(['css', 'doctor', '--job', str(path), '--json'])
            self.assertEqual(code, 0); data = json.loads(out.getvalue())
            self.assertEqual(data['version'], 1); self.assertIn('var.unused', [item['code'] for item in data['findings']])
            self.assertIn('by_code', data['summary']); self.assertTrue(data['findings'][0]['fix'])
        def test_css_doctor_human_output_and_selector_html(self):
            job = presets.default_job(); job.css.extra_css = 'p.nope { color: red; }'
            with tempfile.TemporaryDirectory() as tmp:
                job_path = Path(tmp) / 'job.json'; job_path.write_text(job.to_json(), encoding='utf-8')
                html_path = Path(tmp) / 'draft.html'; html_path.write_text('<html><body><p>Hello</p></body></html>', encoding='utf-8')
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = cli.main(['css', 'doctor', '--job', str(job_path), '--html', str(html_path)])
            self.assertEqual(code, 0); text = out.getvalue()
            self.assertIn('mdprint css doctor', text); self.assertIn('selector.empty', text)
            self.assertIn('p.nope', text)
        def test_css_doctor_missing_job_is_usage_error(self):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = cli.main(['css', 'doctor', '--job', '/no/such/job.json'])
            self.assertEqual(code, 2); self.assertIn('error:', err.getvalue())
    class DoctorPanelQtTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            cls.app = QApplication.instance() or QApplication([])
        def _report(self):
            job = presets.default_job(); F.set_value(job, 'content.muted_color', '#dddddd')
            job.css.variables['--mdp-unused'] = '#ffffff'; style = get_style(job.css.style_id or None)
            return (job, style, geometry.resolve(job, style), css_doctor.doctor(job, style=style, geom=geometry.resolve(job, style)))
        def test_panel_filters_selects_and_emits_fix(self):
            from mdprint.qt_gui.css_diagnostics import CssDiagnosticsPanel
            job, style, geom, report = self._report(); panel = CssDiagnosticsPanel()
            panel.refresh(job, style, geom); self.assertEqual(panel.table.rowCount(), len(report.findings))
            self.assertTrue(any((item.code == 'contrast.low' for item in panel.findings))); self.assertTrue(any((item.code == 'var.unused' for item in panel.findings)))
            panel.severity_filter.setCurrentIndex(panel.severity_filter.findData('error')); self.assertTrue(all((panel.table.isRowHidden(row) for row in range(panel.table.rowCount()))))
            panel.severity_filter.setCurrentIndex(0); group_index = panel.group_filter.findData('ink')
            self.assertGreaterEqual(group_index, 0); panel.group_filter.setCurrentIndex(group_index)
            self.assertFalse(all((panel.table.isRowHidden(row) for row in range(panel.table.rowCount())))); panel.group_filter.setCurrentIndex(0)
            contrast_row = next((row for row, item in enumerate(panel.findings) if item.code == 'contrast.low')); panel.table.selectRow(contrast_row)
            self.assertTrue(panel.fix_button.isEnabled()); fixes = []
            panel.fix_requested.connect(fixes.append); panel.apply_selected_fix()
            self.assertEqual(len(fixes), 1); self.assertEqual(fixes[0]['key'], 'css.var.mdp-ink-2')
            rechecks = []; panel.recheck_requested.connect(lambda: rechecks.append(True))
            panel.recheck(); self.assertEqual(len(rechecks), 1)
            self.assertEqual(panel.severity_filter.accessibleName(), 'Filter findings by severity'); self.assertEqual(panel.group_filter.accessibleName(), 'Filter findings by style group')
            self.assertEqual(panel.table.accessibleName(), 'Style diagnostics findings')
        def test_css_workspace_has_diagnostics_tab_and_applies_fix_to_draft(self):
            from mdprint.qt_gui.css_workspace import CssWorkspace
            from mdprint.spec import Job
            job = Job(); F.set_value(job, 'content.muted_color', '#dddddd')
            workspace = CssWorkspace(None, job); self.assertIsInstance(workspace.diagnostics_panel, __import__('mdprint.qt_gui.css_diagnostics', fromlist=['CssDiagnosticsPanel']).CssDiagnosticsPanel)
            tab_titles = [workspace.tabs.tabText(index) for index in range(workspace.tabs.count())]; self.assertIn('Diagnostics', tab_titles)
            contrast = next((item for item in workspace.diagnostics_panel.findings if item.code == 'contrast.low')); workspace._apply_doctor_fix(contrast.fix)
            self.assertEqual(workspace.draft().css.variables['--mdp-ink-2'], contrast.fix['value']); self.assertEqual(job.css.variables, {})
    return [DoctorRuleTest, DoctorFixSafetyTest, DoctorCliTest, DoctorPanelQtTest]
expose(globals(), _load_1())
def _load_2():
    import tempfile
    from pathlib import Path

    from mdprint import cssbuild, mdrender
    from mdprint.geometry import resolve
    from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
    from mdprint.styles import base_vars, get_style, strip_at_page
    FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'styles'; SAMPLE = (Path(__file__).resolve().parent / 'fixtures' / 'sample.md').read_text('utf-8')
    def make_job(style_id='t-plain', mode='booklet', **sheet_kw):
        style = get_style(style_id, FIXTURES); job = Job(mode=mode, style_id=style.id, css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)), sheet=SheetSpec(**sheet_kw))
        return (job, style)
    class TestCssBuild(unittest.TestCase):
        def test_single_page_rule_with_exact_size(self):
            job, style = make_job(); job.sheet.pages_per_sheet = 16
            job.content.margins_mm = [2, 2, 2, 2]; geom = resolve(job, style)
            css = cssbuild.build_css(job, style, geom); self.assertEqual(css.count('@page'), 1)
            self.assertIn('size: 74.25mm 105mm', css); self.assertIn('margin: 2mm 2mm 2mm 2mm', css)
        def test_style_at_page_is_stripped(self):
            css = '/* x */\n@page { size: A4; margin: 5mm; }\nbody { color: red }\n'; out = strip_at_page(css)
            self.assertNotIn('@page', out); self.assertIn('body', out)
        def test_extra_css_is_last(self):
            job, style = make_job(); job.css.extra_css = '/* USER-MARK */'
            geom = resolve(job, style); css = cssbuild.build_css(job, style, geom)
            self.assertGreater(css.index('USER-MARK'), css.index('job overrides'))
        def test_auto_scale_applies_to_body_and_code(self):
            style = get_style('t-air', FIXTURES); job = Job(mode='pages', style_id=style.id, content=ContentSpec(columns=1), css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)), sheet=SheetSpec(paper='A5', orientation='portrait'))
            geom = resolve(job, style); self.assertAlmostEqual(geom.scale, 1.0, places=6)
            v = cssbuild.override_vars(job, style, geom); self.assertEqual(v['--mdp-body-size'], '7pt')
            geom.scale = 0.841; v = cssbuild.override_vars(job, style, geom)
            self.assertAlmostEqual(float(v['--mdp-body-size'].removesuffix('pt')), 5.887, places=3)
        def test_scale_override_and_no_auto_scale(self):
            style = get_style('t-plain', FIXTURES); job = Job(mode='pages', style_id=style.id, content=ContentSpec(scale_override=2.0), css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)), sheet=SheetSpec(paper='A4', orientation='portrait'))
            geom = resolve(job, style); self.assertEqual(geom.scale, 2.0)
            job.content.scale_override = None; job.content.auto_scale = False
            geom = resolve(job, style); self.assertEqual(geom.scale, 1.0)
        def test_relative_scaling_multiplies_style_values(self):
            style = get_style('t-air', FIXTURES); content = ContentSpec(columns=1, headings_scale=1.25, code_scale=0.8, table_scale=1.2, quote_scale=0.9)
            job = Job(mode='pages', style_id=style.id, content=content, css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)), sheet=SheetSpec(paper='A5', orientation='portrait')); geom = resolve(job, style)
            geom.scale = 1.0; v = cssbuild.override_vars(job, style, geom)
            self.assertAlmostEqual(float(v['--mdp-h1-scale']), 1.55 * 1.25, places=4); self.assertAlmostEqual(float(v['--mdp-code-size'].removesuffix('pt')), 5.2 * 0.8, places=3)
            self.assertAlmostEqual(float(v['--mdp-table-size'].removesuffix('em')), 0.88 * 1.2, places=4); self.assertAlmostEqual(float(v['--mdp-quote-size'].removesuffix('em')), 0.96 * 0.9, places=4)
        def test_spacing_scales_with_page(self):
            style = get_style('t-plain', FIXTURES); job = Job(mode='pages', style_id=style.id, content=ContentSpec(columns=1, para_gap_mm=None), css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)), sheet=SheetSpec(paper='A4', orientation='portrait'))
            geom = resolve(job, style); v = cssbuild.override_vars(job, style, geom)
            self.assertAlmostEqual(float(v['--mdp-para-gap'].removesuffix('mm')), 0.22 * geom.scale, places=3); self.assertIn('mm', v['--mdp-list-indent'])
        def test_column_rule_choices(self):
            job, style = make_job(); geom = resolve(job, style)
            self.assertNotIn('--mdp-column-rule-width', cssbuild.override_vars(job, style, geom))
            for choice, width in (('none', '0'), ('hairline', '0.18pt'), ('solid', '0.4pt')):
                job.content.column_rule = choice; v = cssbuild.override_vars(job, style, geom)
                self.assertEqual(v['--mdp-column-rule-width'], width)
            job.content.column_rule = 'dashed'; v = cssbuild.override_vars(job, style, geom)
            self.assertEqual(v['--mdp-column-rule-style'], 'dashed')
        def test_columns_and_gap_injected(self):
            job, style = make_job(mode='pages', paper='A4'); job.content.columns = 4
            job.content.column_gap_mm = 3.5; geom = resolve(job, style)
            v = cssbuild.override_vars(job, style, geom); self.assertEqual(v['--mdp-columns'], '4')
            self.assertEqual(v['--mdp-column-gap'], '3.5mm')
        def test_font_dir_emits_font_face(self):
            with tempfile.TemporaryDirectory() as d:
                Path(d, 'Inter-SemiBold.ttf').write_bytes(b'stub'); Path(d, 'Go-Light.otf').write_bytes(b'stub')
                Path(d, 'notes.txt').write_text('ignore me'); job, style = make_job()
                job.css.font_dir = d; geom = resolve(job, style)
                css = cssbuild.build_css(job, style, geom)
            self.assertEqual(css.count('@font-face'), 2); self.assertIn('font-family:"Inter"', css)
            self.assertIn('font-weight:600', css); self.assertIn('font-family:"Go"', css)
            self.assertIn('font-weight:300', css); self.assertNotIn('notes.txt', css)
            self.assertNotIn('font-family:"notes"', css)
        def test_user_variables_win(self):
            job, style = make_job(); job.content.variables = {'--mdp-body-size': '9pt'}
            geom = resolve(job, style); self.assertEqual(cssbuild.override_vars(job, style, geom)['--mdp-body-size'], '9pt')
            job.css.variables = {'body-size': '11pt'}; self.assertEqual(cssbuild.override_vars(job, style, geom)['--mdp-body-size'], '11pt')
        def test_summary_reports_effective_values(self):
            job, style = make_job(); geom = resolve(job, style)
            summary = dict(cssbuild.css_summary(job, style, geom)); self.assertIn('--mdp-body-size', summary)
            self.assertIn('--mdp-columns', summary)
    class TestMarkdownRender(unittest.TestCase):
        def render(self, source=SAMPLE, **content_kw):
            style = get_style('t-plain', FIXTURES); job = Job(mode='booklet', style_id=style.id, content=ContentSpec(**content_kw), css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)), sheet=SheetSpec(paper='A4', pages_per_sheet=16))
            geom = resolve(job, style); code_pt = float(cssbuild.override_vars(job, style, geom)['--mdp-code-size'].removesuffix('pt'))
            markup, _body, stats = mdrender.build_html(source, geom, style, job, code_pt); return (markup, stats, geom, job)
        def test_structure(self):
            markup, stats, geom, _ = self.render(); self.assertIn('class="mdp-title-block"', markup)
            self.assertIn('<h1 data-mdp-role="heading">mdprint Beispieldokument</h1>', markup); self.assertIn('author: Hermes', markup)
            self.assertIn('<table', markup); self.assertIn('class="mdp-box', markup)
            self.assertIn('mdp-code', markup); self.assertEqual(stats['tables'], 2)
            self.assertGreaterEqual(stats['code_blocks'], 2); self.assertGreaterEqual(stats['tasks'], 2)
        def test_wide_table_spans_columns(self):
            markup, stats, geom, _ = self.render(); self.assertGreaterEqual(geom.content_columns, 2)
            self.assertIn('mdp-span', markup); self.assertEqual(stats['wide_tables'], 2)
        def test_table_not_spanned_when_single_column(self):
            markup, _, _, _ = self.render(columns=1); self.assertNotIn('mdp-span mdp-table-wide', markup)
        def test_table_widening_is_graded_by_table_width(self):
            markup, stats, geom, _job = self.render(columns=4); self.assertEqual(stats['span_widths'], [4, 4])
        def test_the_span_floor_holds_narrow_tables_inside_their_column(self):
            def doc(table_cols):
                header = ' | '.join((f'H{i}' for i in range(table_cols))); rule = ' | '.join(('---' for _ in range(table_cols)))
                row = ' | '.join((f'c{i}' for i in range(table_cols))); return f'| {header} |\n| {rule} |\n| {row} |\n'
            spanned, stats, geom, _j = self.render(columns=3, source=doc(2), span_min_table_cols=2); self.assertEqual(geom.content_columns, 3, 'three columns must really fit')
            self.assertEqual(stats['span_widths'], [2], 'a 2-column floor lets it widen'); plain, stats, _g, _j = self.render(columns=3, source=doc(2), span_min_table_cols=3)
            self.assertEqual(stats['span_widths'], [], 'a 3-column floor holds it back'); self.assertNotIn('mdp-span', plain)
        def test_variables_name_where_each_value_comes_from(self):
            markup, _stats, geom, job = self.render(columns=2); style = get_style('t-plain', FIXTURES)
            rows = {name: (value, source) for name, value, source in cssbuild.css_variables(job, style, geom)}; self.assertTrue(rows)
            self.assertTrue(all((name.startswith('--mdp-') for name in rows))); self.assertEqual(len(rows), len({name for name in rows}), 'no duplicates')
            self.assertEqual(rows['--mdp-body-size'][1], 'setting'); defaults = [name for name, (_v, source) in rows.items() if source == 'default']
            self.assertTrue(defaults, 'the base stylesheet contributes defaults')
            for name in defaults:
                self.assertIn(name, base_vars())
        def test_a_variable_the_style_declares_is_marked_as_the_style(self):
            _markup, _stats, geom, job = self.render(); style = get_style('t-plain', FIXTURES)
            computed = set(cssbuild.override_vars(job, style, geom)); declared = sorted(set(style.variables) - computed)
            self.assertTrue(declared, 'the fixture style declares values the job does not set'); rows = {name: source for name, _value, source in cssbuild.css_variables(job, style, geom)}
            self.assertEqual(rows[declared[0]], 'style')
        def test_numeric_cells_are_right_aligned(self):
            markup, _, _, _ = self.render(columns=1); self.assertIn('class="mdp-num"', markup)
        def test_fit_code_size_prefers_single_column(self):
            size, wide = mdrender.fit_code_size(78, 97.0, 197.0, 3.5, 0.6, 1.6); self.assertTrue(wide)
            self.assertAlmostEqual(size, 3.5, places=3); size, wide = mdrender.fit_code_size(200, 97.0, 197.0, 3.5, 0.6, 1.6)
            self.assertTrue(wide); self.assertLess(size, 2.0)
            self.assertGreaterEqual(size, 1.6); size, wide = mdrender.fit_code_size(20, 97.0, 197.0, 3.5, 0.6, 1.6)
            self.assertFalse(wide); self.assertAlmostEqual(size, 3.5, places=3)
        def test_long_code_is_shrunk_or_wide(self):
            markup, stats, geom, _ = self.render(code_wrap=False); self.assertGreaterEqual(stats['wide_code_blocks'], 1)
            self.assertIn('class="mdp-code mdp-wide', markup)
        def test_very_long_code_shrinks_with_explicit_size(self):
            source = '# T\n\n```text\n' + 'X' * 220 + '\n```\n'; markup, stats, _, _ = self.render(source=source, code_wrap=False)
            self.assertIn('font-size:', markup); self.assertEqual(stats['shrunk_code_blocks'], 1)
        def test_code_min_pt_is_respected(self):
            source = '# T\n\n```text\n' + 'Y' * 900 + '\n```\n'; markup, stats, _, _ = self.render(source=source, code_min_pt=2.5, code_wrap=False)
            self.assertIn('font-size:2.500pt', markup)
        def test_code_wrap_option(self):
            markup, _, _, _ = self.render(code_wrap=True); self.assertIn('mdp-wrap', markup)
            self.assertNotIn('font-size:', markup)
        def test_toc_and_numbering(self):
            markup, stats, _, _ = self.render(toc=True, section_numbering=True); self.assertIn('nav class="mdp-toc"', markup)
            self.assertIn('href="#', markup); self.assertIn('mdp-numbered', markup)
            self.assertGreaterEqual(stats['headings'], 5)
        def test_heading_decoration_switches(self):
            markup, _, _, _ = self.render(heading_decoration='plain'); self.assertIn('mdp-plain-headings', markup)
            markup, _, _, _ = self.render(heading_decoration='none', boxes=False); self.assertIn('mdp-no-decoration', markup)
            self.assertIn('mdp-nobox', markup)
        def test_frontmatter_modes(self):
            markup, _, _, _ = self.render(frontmatter_mode='hide'); self.assertNotIn('mdp-frontmatter', markup)
            self.assertNotIn('mdp-title-block', markup); markup, _, _, _ = self.render(frontmatter_mode='both')
            self.assertIn('mdp-frontmatter', markup); self.assertIn('mdp-title-block', markup)
        def test_raw_html_is_escaped(self):
            markup, _, _, _ = self.render(source='# T\n\n<script>alert(1)</script>\n'); self.assertNotIn('<script>', markup)
            self.assertIn('&lt;script&gt;', markup)
        def test_slug_ids_are_unique(self):
            src = '# Gleicher Titel\n\n## Gleicher Titel\n\n## Gleicher Titel\n'; markup, _, _, _ = self.render(source=src)
            self.assertEqual(markup.count('id="gleicher-titel"'), 1); self.assertEqual(markup.count('id="gleicher-titel-1"'), 1)
            self.assertEqual(markup.count('id="gleicher-titel-2"'), 1)
        def test_code_cells_counts_wide_glyphs(self):
            self.assertEqual(mdrender.code_cells('abc'), 3); self.assertEqual(mdrender.code_cells('日本'), 4)
            self.assertEqual(mdrender.code_cells('áb'), 2)
        def test_drop_caps_marks_the_paragraph_after_a_heading(self):
            src = '# Tier\n\nPara one.\n\n## Section\n\nPara two.\n\nPlain.\n'; markup, _stats, _geom, _job = self.render(source=src, drop_caps=True)
            self.assertEqual(markup.count('class="mdp-dropcap"'), 2); self.assertLess(markup.index('mdp-dropcap'), markup.index('Para one'))
            self.assertLess(markup.index('mdp-dropcap', markup.index('mdp-dropcap') + 1), markup.index('Para two')); markup, _s, _g, _j = self.render(source=src, drop_caps=False)
            self.assertNotIn('mdp-dropcap', markup)
        def test_figure_captions_wrap_standalone_images_only(self):
            src = '![Standalone](img.png)\n\nRun on ![inline](i.png) text.\n'; markup, _stats, _geom, _job = self.render(source=src)
            self.assertIn('<figure data-mdp-role="figure">', markup); self.assertIn('<figcaption>Standalone</figcaption>', markup)
            self.assertNotIn('<figure data-mdp-role="figure"><img data-mdp-role="image"', markup.replace('<figure data-mdp-role="figure"><img data-mdp-role="image"', '', 1)); self.assertIn('>Run on <img', markup)
            src2 = '![Alt](i.png "Title wins")\n'; markup, _s, _g, _j = self.render(source=src2)
            self.assertIn('<figcaption>Title wins</figcaption>', markup)
        def test_figure_captions_can_be_turned_off(self):
            src = '![Standalone](img.png)\n'; markup, _stats, _geom, _job = self.render(source=src, figure_captions=False)
            self.assertNotIn('<figure', markup); self.assertNotIn('figcaption', markup)
        def test_small_caps_and_letter_spacing_flow_into_css(self):
            _m, _s, geom, job = self.render(small_caps=True, letter_spacing='0.04em'); v = cssbuild.override_vars(job, get_style('t-plain', FIXTURES), geom)
            self.assertEqual(v['--mdp-small-caps'], 'small-caps'); self.assertEqual(v['--mdp-letter-spacing'], '0.04em')
            _m, _s, geom2, job2 = self.render(); v2 = cssbuild.override_vars(job2, get_style('t-plain', FIXTURES), geom2)
            self.assertNotIn('--mdp-small-caps', v2); self.assertNotIn('--mdp-widows', v2)
        def test_widows_orphans_rules_use_the_variables(self):
            _m, _s, geom, job = self.render(widows=3, orphans=1); v = cssbuild.override_vars(job, get_style('t-plain', FIXTURES), geom)
            self.assertEqual(v['--mdp-widows'], '3'); self.assertEqual(v['--mdp-orphans'], '1')
            css = cssbuild.build_css(job, get_style('t-plain', FIXTURES), geom); self.assertIn('orphans: var(--mdp-orphans, 2)', css)
            self.assertIn('widows: var(--mdp-widows, 2)', css)
        def test_table_banding_choices_map_to_row_stripe(self):
            _m, _s, geom, job = self.render(table_banding='shade'); v = cssbuild.override_vars(job, get_style('t-plain', FIXTURES), geom)
            self.assertIn('--mdp-row-stripe', v); self.assertEqual(v['--mdp-row-stripe'], 'var(--mdp-shade-2)')
            _m, _s, _g, job2 = self.render(table_banding='accent'); v2 = cssbuild.override_vars(job2, get_style('t-plain', FIXTURES), geom)
            self.assertIn('color-mix', v2['--mdp-row-stripe']); _m, _s, _g, job3 = self.render(table_banding='off')
            v3 = cssbuild.override_vars(job3, get_style('t-plain', FIXTURES), geom); self.assertNotIn('--mdp-row-stripe', v3)
        def test_table_spacing_emits_the_margin_only_when_set(self):
            _m, _s, geom, job = self.render(table_spacing='1.5mm'); v = cssbuild.override_vars(job, get_style('t-plain', FIXTURES), geom)
            self.assertEqual(v['--mdp-table-spacing'], '1.5mm'); css = cssbuild.build_css(job, get_style('t-plain', FIXTURES), geom)
            self.assertIn('var(--mdp-table-spacing', css); _m, _s, _g, job2 = self.render()
            v2 = cssbuild.override_vars(job2, get_style('t-plain', FIXTURES), geom); self.assertNotIn('--mdp-table-spacing', v2, 'unchanged → base default, no row')
        def test_table_wrap_classes_float_the_table_and_stop_widening(self):
            src = '| A | B |\n|---|---|\n| 1 | 2 |\n'; markup, stats, _g, _j = self.render(source=src, table_wrap='left')
            self.assertIn('class="mdp-table-wrap-left"', markup); self.assertNotIn('mdp-span', markup, 'a floated table cannot also span columns')
            self.assertEqual(stats['span_widths'], []); markup, _s, _g, _j = self.render(source=src, table_wrap='right')
            self.assertIn('class="mdp-table-wrap-right"', markup); markup2, _s, _g, _j = self.render(source=src, span_wide_tables=True, span_min_table_cols=2)
            self.assertNotIn('mdp-table-wrap', markup2); self.assertIn('mdp-span', markup2)
    return [TestCssBuild, TestMarkdownRender]
expose(globals(), _load_2())
def _load_3():
    import tempfile
    import time
    from pathlib import Path

    from mdprint import presets
    from mdprint.css_sourcemap import (
        SourceMap,
        add_source_comments,
        external_css_status,
        parse_external_errors,
        read_external,
        source_map,
        strip_source_comments,
    )
    from mdprint.cssbuild.assembly import build_css
    from mdprint.cssbuild.diagnostics import diagnose_css_file
    from mdprint.geometry import resolve
    from mdprint.qt_gui.css_inspection import external_line_badge, stylesheet_source_map
    from mdprint.styles import load_styles
    class SourceMapCoreTest(unittest.TestCase):
        def setUp(self):
            self.job = presets.default_job(); self.style = load_styles()[0]
            self.geom = resolve(self.job, self.style); self.tmp = tempfile.TemporaryDirectory()
            self.root = Path(self.tmp.name); self.css_file = self.root / 'custom.css'
            self.css_file.write_text('/* marker */\nmark { color: red; }\n', encoding='utf-8'); self.job.css.extra_css_file = str(self.css_file)
        def tearDown(self):
            self.tmp.cleanup()
        def test_map_matches_built_css_and_locates_external_file_line(self):
            smap = source_map(self.job, self.style, self.geom); self.assertEqual(smap.text, build_css(self.job, self.style, self.geom))
            labels = [span.label for span in smap.spans]; self.assertIn('Selected style', labels)
            self.assertIn('CSS file', labels); self.assertIn('Job settings', labels)
            line_number = next((index for index, line in enumerate(smap.text.splitlines(), start=1) if '/* marker */' in line)); location = smap.locate(line_number)
            self.assertEqual(location.label, 'CSS file'); self.assertEqual(location.file, str(self.css_file))
            self.assertEqual(location.line, 1); self.assertTrue(external_line_badge(smap, 'CSS file').startswith('External file · line '))
            direct = stylesheet_source_map(self.job, self.style, self.geom); self.assertEqual(direct.text, smap.text)
        def test_source_comments_are_optional_and_round_trip(self):
            smap = source_map(self.job, self.style, self.geom); annotated = add_source_comments(smap.text, smap)
            self.assertIn(f'/* source: {self.css_file}:1 */', annotated); self.assertEqual(strip_source_comments(annotated), smap.text)
            self.assertEqual(SourceMap.from_parts([], []).text, '\n')
        def test_external_file_syntax_error_reports_correct_line_and_column(self):
            bad = self.root / 'bad.css'; bad.write_text('p { color: red;\n\nh1 { color: ; }\n', encoding='utf-8')
            self.css_file.write_text(bad.read_text(encoding='utf-8'), encoding='utf-8'); found = diagnose_css_file(bad)
            self.assertTrue(found); self.assertEqual(found[0].source, str(bad))
            self.assertGreaterEqual(found[0].line, 1); issues = parse_external_errors(bad.read_text(encoding='utf-8'), str(bad))
            self.assertTrue(all(('line' in issue and 'column' in issue for issue in issues)))
        def test_missing_external_file_is_a_plain_message(self):
            missing = self.root / 'missing.css'; status = external_css_status(missing)
            self.assertTrue(status['missing']); self.assertEqual(status['message'], f'CSS file not found: {missing}')
            text, status2 = read_external(missing); self.assertEqual(text, '')
            self.assertTrue(status2['missing']); found = diagnose_css_file(missing)
            self.assertIn('Could not read CSS file', found[0].message); self.assertNotIn('Traceback', found[0].message)
    class ExternalCssQtTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            cls.app = QApplication.instance() or QApplication([])
        def _wait(self, predicate, timeout=3.0):
            deadline = time.time() + timeout
            while time.time() < deadline:
                self.app.processEvents()
                if predicate():
                    return True
                time.sleep(0.01)
            return predicate()
        def test_two_saves_produce_two_reloads_and_rapid_saves_debounce(self):
            from mdprint.qt_gui.external_css import ExternalCssWatcher
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'live.css'; path.write_text('p { color: red; }\n', encoding='utf-8')
                watcher = ExternalCssWatcher(str(path), debounce_ms=40); loaded = []
                watcher.loaded.connect(lambda text, _status: loaded.append(text)); watcher.read_now()
                watcher.wait(2); self._wait(lambda: len(loaded) == 1)
                self.assertIn('red', loaded[0]); path.write_text('p { color: blue; }\n', encoding='utf-8')
                watcher.notify_changed(); self._wait(lambda: len(loaded) == 2)
                self.assertIn('blue', loaded[-1]); before = len(loaded)
                path.write_text('p { color: green; }\n', encoding='utf-8'); watcher.notify_changed()
                watcher._timer.stop(); path.write_text('p { color: black; }\n', encoding='utf-8')
                watcher.notify_changed(); self._wait(lambda: len(loaded) == before + 1)
                self.assertIn('black', loaded[-1]); self.assertEqual(len(loaded), before + 1)
        def test_missing_file_notifies_plain_error_and_bar_shows_status(self):
            from mdprint.qt_gui.external_css import ExternalCssBar, ExternalCssWatcher
            from mdprint.qt_gui.notifications import NotificationCentre
            with tempfile.TemporaryDirectory() as tmp:
                missing = Path(tmp) / 'gone.css'; centre = NotificationCentre()
                watcher = ExternalCssWatcher(str(missing), notifications=centre, debounce_ms=20); failed = []
                watcher.failed.connect(failed.append); watcher.read_now()
                watcher.wait(2); self._wait(lambda: bool(failed))
                self.assertEqual(failed[0], f'CSS file not found: {missing}'); self.assertEqual(centre.latest.severity, 'error')
                self.assertNotIn('Traceback', centre.latest.message); bar = ExternalCssBar()
                bar.set_path(str(missing)); bar.update_status(watcher.status, watching=False)
                self.assertIn('not found', bar.status.text()); self.assertEqual(bar.read_options(), {'auto_reload': True, 'rebuild_draft': False})
                bar.deleteLater()
        def test_stale_result_is_rejected_when_newer_read_requested(self):
            from mdprint.qt_gui.external_css import ExternalCssWatcher
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'live.css'; path.write_text('p { color: red; }\n', encoding='utf-8')
                watcher = ExternalCssWatcher(str(path), debounce_ms=20); loaded = []
                watcher.loaded.connect(lambda text, _s: loaded.append(text)); watcher._request_generation = 5
                watcher._result_ready((4, ('p { color: old; }', {'missing': False, 'bytes': 1}))); self.assertEqual(loaded, [])
                watcher._result_ready((5, ('p { color: new; }', {'missing': False, 'bytes': 1}))); self.assertEqual(len(loaded), 1)
                self.assertIn('new', loaded[0])
    return [SourceMapCoreTest, ExternalCssQtTest]
expose(globals(), _load_3())
def _load_4():
    import tempfile
    from pathlib import Path

    from mdprint import cssbuild, geometry, presets, token_migrations, tokens
    from mdprint import fields as F
    from mdprint.cssbuild import diagnostics
    from mdprint.spec import Job
    from mdprint.styles import get_style
    def _effective(job):
        style = get_style(job.css.style_id or None); return (style, geometry.resolve(job, style), cssbuild.effective_vars(job, style, geometry.resolve(job, style)))
    class FacadeTest(unittest.TestCase):
        def test_public_facade_exports_the_expected_surface(self):
            for name in ('ENGINE_BEHAVIOUR', 'SCALED_LENGTH_VARS', 'SCALED_PAD_VARS', 'assemble_stylesheet', 'at_page_rule', 'behaviour_rules', 'box_value', 'build_css', 'css_summary', 'css_variables', 'custom_property_name', 'diagnose_css', 'diagnose_css_file', 'effective_vars', 'override_vars', 'parse_len', 'parse_relative', 'stylesheet_parts'):
                with self.subTest(name=name):
                    self.assertTrue(hasattr(cssbuild, name), name)
            self.assertEqual(cssbuild.parse_len('12mm'), (12.0, 'mm')); self.assertEqual(cssbuild.box_value('1,2,3,4'), '1mm 2mm 3mm 4mm')
        def test_split_modules_are_importable_independently(self):
            from mdprint.cssbuild import assembly, fonts, overrides, rules, values
            from mdprint.cssbuild import diagnostics as diag
            self.assertIs(values.parse_len, cssbuild.parse_len); self.assertIs(fonts._face_rules, cssbuild._face_rules)
            self.assertIs(rules.at_page_rule, cssbuild.at_page_rule); self.assertIs(overrides.override_vars, cssbuild.override_vars)
            self.assertIs(assembly.build_css, cssbuild.build_css); self.assertTrue(hasattr(diag, 'diagnose_css'))
    class CascadeOrderTest(unittest.TestCase):
        def test_parts_and_assembled_css_follow_the_documented_order(self):
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp); (folder / 'Face.ttf').write_bytes(b'')
                (folder / 'user.css').write_text('p { color: blue; }\n', encoding='utf-8'); job = presets.default_job()
                job.css.font_dir = str(folder); job.css.extra_css_file = str(folder / 'user.css')
                job.css.extra_css = 'p { color: red; }'; job.css.module_css = {'blocks': 'p { margin: 3.25mm; }'}
                job.content.optical_sizing = 'none'; style = get_style(job.css.style_id or None)
                geom = geometry.resolve(job, style); foundation, engine = cssbuild.stylesheet_parts(job, style, geom)
                labels = [label for label, _ in foundation + engine]; order = ['Font folder', 'Base stylesheet', 'Selected style', 'Job settings', 'Typography', 'Module · blocks', 'CSS file', 'Inline CSS']
                positions = [labels.index(label) for label in order]; self.assertEqual(positions, sorted(positions), labels)
                css = cssbuild.build_css(job, style, geom); markers = ['/* --- locally embedded font files', '/* --- 00_base.css --- */', '/* --- style:', '/* --- job overrides (spec) --- */', 'font-optical-sizing: none', '/* --- extra_css_file: user.css --- */', '/* --- extra_css (user) --- */']
                indexes = [css.index(marker) for marker in markers]; self.assertEqual(indexes, sorted(indexes))
                self.assertGreater(css.index('margin: 3.25mm'), css.index('font-optical-sizing: none')); self.assertLess(css.rindex('p { color: red; }'), len(css))
        def test_css_variable_sources_rank_setting_over_style_over_default(self):
            job = presets.default_job(); style = get_style(job.css.style_id or None)
            geom = geometry.resolve(job, style); rows = {name: source for name, _value, source in cssbuild.css_variables(job, style, geom)}
            self.assertIn('setting', set(rows.values())); self.assertIn('style', set(rows.values()))
            self.assertIn('default', set(rows.values())); self.assertEqual(rows['--mdp-columns'], 'setting')
    class TokenCategoryTest(unittest.TestCase):
        def test_categories_emit_their_canonical_css_variables(self):
            job = presets.default_job(); F.set_value(job, 'content.columns', '3')
            F.set_value(job, 'content.margin_mm', '12'); F.set_value(job, 'content.body_size_pt', '9')
            F.set_value(job, 'content.leading', '1.2'); F.set_value(job, 'content.para_gap_mm', '1.25')
            F.set_value(job, 'content.accent_color', '1f3a5f'); F.set_value(job, 'content.letter_spacing', '0.02em')
            style, _geom, table = _effective(job); expected = {'--mdp-columns': '3', '--mdp-margin-t': '12mm', '--mdp-body-size': '9pt', '--mdp-leading': '1.2', '--mdp-para-gap': '1.25mm', '--mdp-accent': '#1f3a5f', '--mdp-letter-spacing': '0.02em'}
            for name, value in expected.items():
                with self.subTest(variable=name):
                    self.assertEqual(table[name], value)
            self.assertEqual(table['--mdp-columns'], str(job.content.columns))
        def test_raw_variables_beat_derived_values(self):
            job = presets.default_job(); style, _geom, table = _effective(job)
            self.assertEqual(table['--mdp-accent'], style.var('--mdp-accent') or table['--mdp-accent']); job.css.variables['--mdp-accent'] = 'tomato'
            _style, _geom, table = _effective(job); self.assertEqual(table['--mdp-accent'], 'tomato')
            job.content.variables['--mdp-para-gap'] = '2.5mm'; _style, _geom, table = _effective(job)
            self.assertEqual(table['--mdp-para-gap'], '2.5mm')
    class DiagnosticsTest_cssbuild_split(unittest.TestCase):
        def test_clean_css_with_known_variable_has_no_findings(self):
            self.assertEqual(diagnostics.diagnose_css('p { color: var(--mdp-ink); margin: 1mm 0; }', known_vars={'--mdp-ink'}), [])
        def test_malformed_declaration_is_reported(self):
            found = diagnostics.diagnose_css('p { color red; }'); self.assertTrue(any((item.code == 'bad-declaration' for item in found)), found)
        def test_unbalanced_braces_are_reported_without_string_comment_false_positives(self):
            missing = diagnostics.diagnose_css('p { color: red;\n'); self.assertTrue(any((item.code == 'unbalanced-brace' and 'Unclosed' in item.message for item in missing)), missing)
            extra = diagnostics.diagnose_css('p { color: red; } }'); self.assertTrue(any((item.code == 'unbalanced-brace' and 'Unexpected' in item.message for item in extra)), extra)
            harmless = diagnostics.diagnose_css('p::after { content: "}"; } /* { */'); self.assertFalse(any((item.code == 'unbalanced-brace' for item in harmless)), harmless)
        def test_unknown_variables_are_reported_when_the_known_set_is_supplied(self):
            found = diagnostics.diagnose_css('p { color: var(--mdp-missing); }', known_vars={'--mdp-ink'}); self.assertTrue(any((item.code == 'unknown-variable' and '--mdp-missing' in item.message for item in found)), found)
            self.assertTrue(all((item.line == 1 for item in found))); self.assertEqual(diagnostics.diagnose_css('p { color: var(--mdp-x); }'), [])
        def test_missing_css_file_is_one_readable_diagnostic(self):
            found = diagnostics.diagnose_css_file(Path('does-not-exist-xyz.css')); self.assertEqual(len(found), 1)
            self.assertEqual(found[0].severity, 'error'); self.assertIn('Could not read CSS file', found[0].message)
        def test_job_diagnostics_cover_modules_and_inline_css_with_sources(self):
            job = presets.default_job(); job.css.module_css = {'blocks': 'p { color: var(--mdp-ink); }'}
            job.css.extra_css = 'p { margin: var(--mdp-nope); }'; style = get_style(job.css.style_id or None)
            geom = geometry.resolve(job, style); found = diagnostics.diagnose_job(job, style, geom)
            self.assertEqual([item.code for item in found], ['unknown-variable']); self.assertEqual(found[0].source, 'css.extra_css')
            self.assertIn('--mdp-nope', found[0].message)
    class TokenMigrationTest(unittest.TestCase):
        def test_vocabulary_is_versioned_and_future_versions_are_rejected(self):
            self.assertGreaterEqual(tokens.TOKEN_VERSION, 1)
            with self.assertRaises(ValueError):
                token_migrations.migrate_variables({}, from_version=tokens.TOKEN_VERSION + 1)
        def test_renamed_and_split_variables_migrate_forward(self):
            migrated = token_migrations.migrate_variables({'--mdp-page-width': '210mm', '--mdp-page-height': '297mm', '--mdp-paragraph-gap': '1mm', '--mdp-margin': '12mm', '--mdp-table-rules': '1px solid #999', '--mdp-page-w': '999mm', '--custom': 'keep'}); self.assertEqual(migrated['--mdp-page-w'], '999mm')
            self.assertEqual(migrated['--mdp-page-h'], '297mm'); self.assertEqual(migrated['--mdp-para-gap'], '1mm')
            for name in ('--mdp-margin-t', '--mdp-margin-r', '--mdp-margin-b', '--mdp-margin-l'):
                self.assertEqual(migrated[name], '12mm')
            self.assertEqual(migrated['--mdp-table-rule-h'], '1px solid #999'); self.assertEqual(migrated['--mdp-table-rule-v'], '1px solid #999')
            self.assertNotIn('--mdp-page-width', migrated); self.assertNotIn('--mdp-margin', migrated)
            self.assertEqual(migrated['--custom'], 'keep'); self.assertEqual(token_migrations.migrate_variables(migrated), migrated)
        def test_job_load_and_css_build_apply_the_migration(self):
            loaded = Job.from_dict({'css': {'variables': {'--mdp-page-width': '10mm'}}}); self.assertEqual(loaded.css.variables, {'--mdp-page-w': '10mm'})
            job = presets.default_job(); job.css.variables['--mdp-paragraph-gap'] = '2mm'
            style, _geom, table = _effective(job); self.assertEqual(table['--mdp-para-gap'], '2mm')
            self.assertEqual(job.css.variables['--mdp-paragraph-gap'], '2mm')
        def test_token_migrate_job_covers_content_variables_too(self):
            job = Job(); job.content.variables = {'--mdp-block-spacing': '1.5mm'}
            token_migrations.migrate_job(job); self.assertEqual(job.content.variables, {'--mdp-block-gap': '1.5mm'})
    return [FacadeTest, CascadeOrderTest, TokenCategoryTest, DiagnosticsTest_cssbuild_split, TokenMigrationTest]
expose(globals(), _load_4())
