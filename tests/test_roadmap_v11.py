"""Roadmap v11 tests: dense-table trials, layout comparison, proof kit, runtimes."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mdprint import layout_compare, proof_kit, table_trials


class TableTrialsTest(unittest.TestCase):
    def test_gap_fix_trials_budget_ranking_rejected_traces(self):
        font = table_trials._default_font()
        rows = [['ID', 'Notes'], ['1', 'A much longer note that needs much more room and wraps awkwardly']]
        trials, base = table_trials.trial_gap_fixes(rows, font, 9.0, 160.0, dash_weights=[1, 4])
        self.assertGreater(base.score, 0)
        self.assertGreaterEqual(len(trials), 5)
        ranked = table_trials.rank_budget(trials)
        self.assertTrue(any(trial.accepted for trial in ranked))
        self.assertTrue(any(not trial.accepted for trial in ranked))
        self.assertEqual([trial.settings['budget_rank'] for trial in ranked], list(range(1, len(ranked) + 1)))
        report = table_trials.trial_report(trials, base)
        self.assertIn('accepted', report['summary'])
        self.assertEqual(len(report['rejected']), len(trials) - len(report['accepted']))
        for rejected in report['rejected']:
            self.assertTrue(rejected['trace'])
            self.assertIn('rejected', rejected['reason'])
        self.assertTrue(any('before' in item['trace'] for item in report['rejected']))

    def test_additional_tuning_cases_are_measured(self):
        results = table_trials.run_tuning_cases()
        self.assertEqual(len(results), 6)
        self.assertEqual({item['case'] for item in results}, {case['name'] for case in table_trials.tuning_cases()})
        for item in results:
            self.assertGreaterEqual(item['fill_ratio'], 0.9)
            self.assertTrue(all(width > 0 for width in item['widths']))
            self.assertGreaterEqual(item['score'], 0)
        narrow = next(item for item in results if item['case'] == 'many-fields-narrow')
        self.assertEqual(len(narrow['widths']), 7)


class LayoutComparisonTest(unittest.TestCase):
    def test_compare_layout_statuses_and_summary(self):
        planned = [
            {'id': 'p1', 'box': {'x': 0, 'y': 0, 'w': 100, 'h': 50}},
            {'id': 'p2', 'box': {'x0': 0, 'y0': 60, 'x1': 100, 'y1': 110}},
            {'id': 'p3', 'box': {'x': 0, 'y': 120, 'w': 100, 'h': 50}},
            {'id': 'p4', 'box': {'x': 0, 'y': 180, 'w': 100, 'h': 50}},
        ]
        rendered = [
            {'id': 'p1', 'box': {'x': 0, 'y': 0, 'w': 100, 'h': 50}},
            {'id': 'p2', 'box': {'x': 5, 'y': 60, 'w': 100, 'h': 50}},
            {'id': 'p3', 'box': {'x': 0, 'y': 120, 'w': 120, 'h': 50}},
            {'id': 'extra', 'box': {'x': 0, 'y': 240, 'w': 10, 'h': 10}},
        ]
        results = layout_compare.compare_layout(planned, rendered, tolerance_mm=1.5)
        by_id = {item.id: item for item in results}
        self.assertEqual(by_id['p1'].status, 'pass')
        self.assertEqual(by_id['p2'].status, 'moved')
        self.assertEqual(by_id['p3'].status, 'resized')
        self.assertEqual(by_id['p4'].status, 'missing')
        self.assertEqual(by_id['extra'].status, 'extra')
        summary = layout_compare.comparison_summary(results)
        self.assertEqual(summary['total'], 5)
        self.assertEqual(summary['mismatches'], 4)
        self.assertIn('Moved', layout_compare.format_comparison(results))


class ProofKitRuntimeTest(unittest.TestCase):
    def test_write_proof_kit_and_checklist(self):
        with tempfile.TemporaryDirectory() as folder:
            kit = proof_kit.write_proof_kit(folder)
            self.assertEqual(len(kit['files']), 3)
            calibration = (Path(folder) / 'calibration.md').read_text(encoding='utf-8')
            self.assertIn('100 mm', calibration)
            self.assertIn('Duplex registration', calibration)
            self.assertIn('Thin-rule visibility', calibration)
            checklist = (Path(folder) / 'checklist.md').read_text(encoding='utf-8')
            self.assertIn('Print calibration PDF at 100%', checklist)
            profile = proof_kit.proof_profile_template()
            self.assertEqual(profile['scale_percent'], 100)
            self.assertEqual(profile['result'], 'pending')
            self.assertTrue((Path(folder) / 'printer-profile.json').is_file())

    def test_runtime_report_has_honest_structure(self):
        report = proof_kit.runtime_report()
        self.assertEqual({item['name'] for item in report['renderers']}, {'chromium', 'vivliostyle', 'weasyprint'})
        self.assertEqual(set(report['available']) | set(report['missing']), {'chromium', 'vivliostyle', 'weasyprint'})
        self.assertIn('chromium:', report['summary'])
        for item in report['renderers']:
            self.assertIn('available', item)
            self.assertTrue(item['detail'])


class LayoutComparisonOverlayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls.storage = tempfile.TemporaryDirectory(); cls.addClassCleanup(cls.storage.cleanup)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.storage.name)

    def test_inspector_shows_planned_vs_rendered_mismatches(self):
        from PySide6.QtWidgets import QApplication

        from mdprint import presets
        from mdprint.qt_gui.window import MainWindow
        window = MainWindow(presets.default_job()); self.addCleanup(window.close)
        window.resize(1600, 900); window.show(); QApplication.processEvents()
        planned = [{'id': 'tbl', 'box': {'x': 20, 'y': 20, 'w': 100, 'h': 40}}]
        rendered = [{'id': 'tbl', 'box': {'x': 40, 'y': 20, 'w': 100, 'h': 40}}]
        results = window.show_layout_comparison(planned, rendered)
        self.assertEqual(results[0].status, 'moved')
        self.assertTrue(window.layout_inspector_overlay.isVisible())
        self.assertEqual(len(window.layout_inspector_overlay.comparison), 1)
        self.assertEqual(window._layout_comparison_summary['mismatches'], 1)
        self.assertFalse(window.layout_inspector_overlay.grab().isNull())


if __name__ == '__main__':
    unittest.main()


class VivliostyleRealRuntimeTest(unittest.TestCase):
    def test_real_vivliostyle_build_runs_hardening_and_verifies_bookmarks(self):
        import shutil
        if not shutil.which('vivliostyle'):
            self.skipTest('Vivliostyle runtime not installed')
        from mdprint import pipeline, presets
        with tempfile.TemporaryDirectory() as folder:
            md = Path(folder) / 'doc.md'
            md.write_text('# Hardening proof\n\n## Section\n\nBody text with margin note.^^[A margin note.]\n\n```python\nprint("' + 'x' * 80 + '")\n```\n', encoding='utf-8')
            job = presets.default_job(); job.renderer = 'vivliostyle'; job.inputs = [str(md)]; job.out = str(Path(folder) / 'out')
            job.content.sidenotes = True; job.content.columns = 1; job.content.sidenote_width_mm = 30.0
            job.content.baseline_grid_mm = 3.586; job.content.body_size_pt = 9.0; job.content.leading = 1.13
            job.content.margins_mm = [25.0, 45.0, 25.0, 45.0]
            results = pipeline.build_job(job)
            result = results[0]
            hardening = result.stats.get('vivliostyle_hardening') or {}
            self.assertTrue(hardening.get('findings'))
            by_code = {item['code']: item for item in hardening['findings']}
            self.assertEqual(by_code['bookmarks']['severity'], 'pass')
            self.assertEqual(by_code['sidenote-margins']['severity'], 'pass')
            self.assertEqual(by_code['baseline']['severity'], 'pass')
            self.assertGreaterEqual(by_code['bookmarks']['detail'].get('bookmarks', 0), 2)
            self.assertNotIn('Vivliostyle hardening [bookmarks]', ' '.join(result.warnings))


class VivliostyleRealFixtureTest(unittest.TestCase):
    def test_real_vivliostyle_html_fixture_checks_merged_cells_and_nested_sizing(self):
        import shutil
        if not shutil.which('vivliostyle'):
            self.skipTest('Vivliostyle runtime not installed')
        from mdprint import vivliostyle
        from mdprint import vivliostyle_hardening as vh
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); html = root / 'fixture.html'; pdf = root / 'fixture.pdf'
            html.write_text('''<!doctype html><html><head><meta charset="utf-8"><title>Fixture</title><style>@page{size:148mm 210mm;margin:15mm}</style></head><body>
<h1 id="top">Hardening fixture</h1>
<div data-mdp-sized="true"><p>Outer</p><div data-mdp-sized="true"><p>Nested</p></div></div>
<table><thead><tr><th>Group</th><th>Value</th></tr></thead><tbody><tr><td rowspan="2">A</td><td>one</td></tr><tr><td>two</td></tr><tr><td rowspan="9">Overflow</td><td>three</td></tr></tbody></table>
<pre class="mdp-code">print("''' + 'x' * 90 + '")</pre></body></html>', encoding='utf-8')
            out = vivliostyle.render_pdf(html, pdf, timeout=120)
            self.assertTrue(Path(out.get('path', pdf)).is_file())
            findings = vh.audit_vivliostyle(html.read_text(encoding='utf-8'), pdf_path=Path(out.get('path', pdf)))
            by_code = {item['code']: item for item in findings}
            self.assertEqual(by_code['nested-sizing']['severity'], 'warning')
            self.assertEqual(by_code['merged-cells']['severity'], 'warning')
            self.assertIn('extends past the table end', by_code['merged-cells']['message'])
            self.assertEqual(by_code['code-lines']['severity'], 'info')
