"""Consolidated behaviour suite: flow (6 original module(s)).
Sources: test_flow_continuation.py, test_flow_retry.py, test_budget_ranking.py, test_gaps.py, test_gaptrials.py, test_mdreport.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import os
    import tempfile
    from pathlib import Path

    import pymupdf as fitz

    from mdprint import flow, presets
    from mdprint.geometry import resolve
    from mdprint.measure import DocumentParser, Element, Settings, elements
    from mdprint.styles import get_style
    def _children(markup: str):
        parser = DocumentParser(); parser.feed(f'<main>{markup}</main>')
        parser.close(); main = next(elements(parser.root, {'main'}))
        return main.children
    class AdjacentFlowSplitTest(unittest.TestCase):
        def setUp(self):
            self.job = presets.default_job(); self.job.renderer = 'vivliostyle'
            self.job.content.columns = 4; self.style = get_style(self.job.effective_style_id())
            self.settings = Settings.from_job(self.job, resolve(self.job, self.style)); self.font = fitz.Font('hebo')
        def test_long_paragraph_splits_at_measured_line_and_tail_stays_in_flow(self):
            words = ' '.join((f'word{i}' for i in range(1, 160))); children = _children(f'<p>{words}</p>')
            height = 28.0; companion, used = flow.adjacent_flow(children, 0, 1, height, self.settings, self.font)
            self.assertEqual(used, 0); self.assertTrue(companion)
            self.assertIn('word1 ', companion + ' '); self.assertEqual(len(children), 1)
            self.assertIsInstance(children[0], Element); tail_text = children[0].text()
            self.assertTrue(tail_text.startswith('word')); combined_words = flow.re.sub('<[^>]+>', ' ', companion).split() + tail_text.split()
            self.assertEqual(combined_words, words.split()); self.assertGreater(len(tail_text.split()), 1)
        def test_heading_and_lead_stay_together_when_they_do_not_fit(self):
            children = _children('<h2>Next section</h2><p>Lead paragraph stays with the heading.</p>'); companion, used = flow.adjacent_flow(children, 0, 1, 6.0, self.settings, self.font)
            self.assertEqual((companion, used), ('', 0)); self.assertEqual(len(children), 2)
            self.assertEqual(children[0].text(), 'Next section')
        def test_heading_and_lead_move_as_one_group_when_they_fit(self):
            children = _children('<h2>Next section</h2><p>Short lead.</p><p>Later prose stays.</p>'); height = flow.measure_prose_height(children[0], self.settings, self.font) + flow.measure_prose_height(children[1], self.settings, self.font) + 0.5
            companion, used = flow.adjacent_flow(children, 0, 1, height, self.settings, self.font); self.assertEqual(used, 2)
            self.assertIn('mdp-fluid-section', companion); self.assertIn('Next section', companion)
            self.assertIn('Short lead.', companion); self.assertEqual(children[2].text(), 'Later prose stays.')
        def test_forced_page_break_stops_companion_prose(self):
            children = _children('<div class="mdp-break"></div><p>Next page prose must stay in the full flow.</p>'); companion, used = flow.adjacent_flow(children, 0, 2, 200.0, self.settings, self.font)
            self.assertEqual((companion, used), ('', 0)); self.assertEqual(len(children), 2)
        def test_chapter_divider_stops_companion_prose(self):
            children = _children('<h1 class="mdp-chapter-divider">Chapter</h1><p>Lead of the next chapter.</p>'); companion, used = flow.adjacent_flow(children, 0, 2, 200.0, self.settings, self.font)
            self.assertEqual((companion, used), ('', 0)); self.assertEqual(len(children), 2)
        def test_horizontal_rule_stops_companion_prose(self):
            children = _children('<hr><p>Prose below the rule stays in the flow.</p>'); companion, used = flow.adjacent_flow(children, 0, 2, 200.0, self.settings, self.font)
            self.assertEqual((companion, used), ('', 0))
        def test_plain_prose_before_a_break_can_still_be_moved(self):
            children = _children('<p>Same-page prose may fill the free columns.</p><div class="mdp-break"></div><p>Next page prose.</p>'); height = flow.measure_prose_height(children[0], self.settings, self.font) + 0.5
            companion, used = flow.adjacent_flow(children, 0, 1, height, self.settings, self.font); self.assertEqual(used, 1)
            self.assertIn('Same-page prose', companion)
        @unittest.skipUnless(os.environ.get('MDPRINT_RUN_VIVLIOSTYLE_TESTS'), 'requires a local Vivliostyle runtime')
        def test_long_table_last_fragment_keeps_companion_text_in_order(self):
            from mdprint import pipeline
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); rows = '\n'.join((f'| Evidence {i:03} | Follow-up needed after review |' for i in range(1, 81)))
                prose = '\n\n'.join((f'Companion note {i} carries one more detail for approval.' for i in range(1, 11))); source = root / 'doc.md'
                source.write_text('# Review\n\n<!-- mdprint:span=3 -->\n\n| Item | Status |\n| --- | --- |\n' + rows + '\n\n## Next section\n\n' + prose + '\n', encoding='utf-8'); result = pipeline.build_file(self.job, source, style=self.style, outdir=root, log_build=False)
                self.assertFalse(result.content_findings)
                with fitz.open(result.print_pdf) as pdf:
                    last_page = pdf[-1]; table_x = last_page.search_for('Evidence 080')[0].x0
                    hits = [last_page.search_for(f'Companion note {i}') for i in range(1, 11)]; present = [hit[0] for hit in hits if hit]
                    self.assertTrue(present, 'companion prose must accompany the last fragment'); self.assertTrue(all((hit.x0 > table_x for hit in present)))
                    text = ''.join((page.get_text() for page in pdf))
                    for i in range(1, 11):
                        self.assertEqual(text.count(f'Companion note {i} '), 1)
    return [AdjacentFlowSplitTest]
expose(globals(), _load_1())
def _load_2():
    import os
    import re
    import tempfile
    from pathlib import Path

    import pymupdf as fitz

    from mdprint import flow, pipeline, presets
    from mdprint.geometry import resolve
    from mdprint.source_map import TableCell, TableHit
    from mdprint.styles import get_style
    from mdprint.typesetting import Document
    class TailMeasurementTest(unittest.TestCase):
        def test_measure_table_tails_groups_pages_and_measures_last_fragment(self):
            hits = [TableHit(0, (20, 50, 100, 70), TableCell('a.md', 1, 1, 1)), TableHit(1, (20, 40, 100, 65), TableCell('a.md', 40, 1, 1)), TableHit(1, (20, 65, 100, 80), TableCell('a.md', 41, 1, 1)), TableHit(0, (20, 90, 100, 110), TableCell('a.md', 100, 1, 2))]; tails = flow.measure_table_tails(hits)
            self.assertEqual(tails[1]['pages'], [0, 1]); self.assertEqual(tails[1]['page'], 1)
            self.assertEqual(tails[1]['rows'], 2); self.assertEqual(tails[1]['height'], 40.0)
            self.assertEqual(tails[2]['pages'], [0]); self.assertEqual(tails[2]['height'], 20.0)
        def test_measured_tail_override_changes_companion_plan_without_losing_prose(self):
            job = presets.default_job(); job.renderer = 'vivliostyle'
            job.content.columns = 4; style = get_style(job.effective_style_id())
            rows = '\n'.join((f'| Evidence {i:03} | Follow-up needed after review |' for i in range(1, 17))); prose = '\n\n'.join((f'Companion note {i} has one detail to check before approval.' for i in range(1, 7)))
            with tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / 'doc.md'; source.write_text('# Review\n\n<!-- mdprint:span=3 -->\n\n| Item | Status |\n| --- | --- |\n' + rows + '\n\n## Next section\n\n' + prose + '\n', encoding='utf-8')
                document = Document(job, source, style, resolve(job, style)); normal, _ = document.typeset()
                document.job._flow_measured_tails = {1: 12.0}; retry, _ = document.typeset()
                document.job.__dict__.pop('_flow_measured_tails', None)
            def companion(html):
                match = re.search('<div class="mdp-fluid-companion"[^>]*>(.*?)</div>', html, re.S)
                return match.group(1) if match else ''
            normal_companion, retry_companion = (companion(normal), companion(retry)); self.assertGreater(len(normal_companion), len(retry_companion))
            for i in range(1, 7):
                self.assertIn(f'Companion note {i}', normal); self.assertIn(f'Companion note {i}', retry)
        @unittest.skipUnless(os.environ.get('MDPRINT_RUN_VIVLIOSTYLE_TESTS'), 'requires a local Vivliostyle runtime')
        def test_bounded_retry_runs_for_multipage_table_and_keeps_verified_content(self):
            job = presets.default_job(); job.renderer = 'vivliostyle'
            job.content.columns = 4; job.content.body_size_pt = 7.5
            style = get_style(job.effective_style_id())
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); rows = '\n'.join((f'| Evidence {i:03} | Follow-up needed after review |' for i in range(1, 81)))
                prose = '\n\n'.join((f'Companion note {i} carries one more detail for approval.' for i in range(1, 11))); source = root / 'doc.md'
                source.write_text('# Review\n\n<!-- mdprint:span=3 -->\n\n| Item | Status |\n| --- | --- |\n' + rows + '\n\n## Next section\n\n' + prose + '\n', encoding='utf-8'); result = pipeline.build_file(job, source, style=style, outdir=root, log_build=False, track_table_sources=True)
                info = result.stats.get('flow_retry') or {}; self.assertTrue(info.get('attempted'), info)
                self.assertIn(info.get('kept'), {'initial', 'retry'}); self.assertIn('measured_tails', info)
                self.assertFalse(result.content_findings)
                with fitz.open(result.print_pdf) as pdf:
                    text = ''.join((page.get_text() for page in pdf))
                for i in range(1, 81):
                    self.assertIn(f'Evidence {i:03}', text)
                for i in range(1, 11):
                    self.assertEqual(text.count(f'Companion note {i} '), 1)
    return [TailMeasurementTest]
expose(globals(), _load_2())
def _load_3():
    from types import SimpleNamespace

    from mdprint.qt_gui import budget
    def trial(columns, body, gap, sheets, warnings=0, findings=0, current=False, tighter=False):
        result = SimpleNamespace(stats={'markdown_warnings': [f'w{i}' for i in range(warnings)]}, content_findings=[('p', f'f{i}') for i in range(findings)], sheets=sheets); return budget.Trial(columns, body, gap, SimpleNamespace(result=result), tuple(range(sheets)), tuple(range(sheets)), current, tighter)
    class BudgetRankingTest(unittest.TestCase):
        def test_ranking_presets_pick_distinct_winners(self):
            dense = trial(4, 7.5, 0.8, 3, warnings=0); readable = trial(3, 8.0, 0.8, 4, warnings=0)
            fragmented = trial(3, 8.0, 0.8, 3, warnings=8, findings=2); options = [fragmented, readable, dense]
            def first(ranking):
                limits = budget.Budget(3, 8.0, 8.0, 0.8, 0.8, ranking); return budget.rank_trials(options, limits)[0]
            self.assertIs(first('Density first'), dense); self.assertIs(first('Readability first'), readable)
            self.assertIs(first('Fragmentation first'), dense); self.assertIs(first('Balanced'), dense)
        def test_ranking_penalises_out_of_limits_and_tighter_candidates(self):
            inside = trial(4, 8.0, 0.8, 3); outside = trial(4, 7.0, 0.8, 3)
            limits = budget.Budget(3, 8.0, 8.0, 0.8, 0.8, 'Balanced'); self.assertLess(budget.trial_score(inside, limits), budget.trial_score(outside, limits))
            tighter = trial(4, 8.0, 0.8, 3, tighter=True); self.assertGreater(budget.trial_score(tighter, limits), budget.trial_score(inside, limits))
        def test_ranking_is_sorted_lower_score_and_stable_on_ties(self):
            a = trial(4, 8.0, 0.8, 2); b = trial(3, 8.0, 0.8, 2)
            limits = budget.Budget(2, 8.0, 8.0, 0.8, 0.8, 'Balanced'); ordered = budget.rank_trials([a, b], limits)
            self.assertEqual([item.sheets for item in ordered], [2, 2]); self.assertEqual(ordered[0].columns + ordered[1].columns, 7)
            self.assertTrue(all((score >= 0 for score in (budget.trial_score(item, limits) for item in ordered))))
    return [BudgetRankingTest]
expose(globals(), _load_3())
def _load_4():
    import pymupdf as fitz

    from mdprint import gaps, geometry, presets
    from mdprint.styles import get_style
    from mdprint.units import PT_PER_MM
    class GapClassificationTest(unittest.TestCase):
        def test_classify_empty_keep_oversized_and_bottom_gaps(self):
            column = fitz.Rect(0, 50, 150, 750); reason, _explanation, suggestion = gaps.classify_gap(fitz.Rect(0, 50, 150, 200), column, [], has_content_in_column=False, page_has_text=True)
            self.assertEqual(reason, 'empty column'); self.assertTrue(suggestion)
            following = [fitz.Rect(0, 260, 150, 300)]; reason, _explanation, _suggestion = gaps.classify_gap(fitz.Rect(0, 50, 150, 260), column, following, has_content_in_column=True, page_has_text=True)
            self.assertEqual(reason, 'keep rule'); oversized = [fitz.Rect(0, 50, 150, 450), fitz.Rect(0, 620, 150, 650)]
            reason, _explanation, suggestion = gaps.classify_gap(fitz.Rect(0, 450, 150, 620), column, oversized, has_content_in_column=True, page_has_text=True); self.assertEqual(reason, 'oversized block')
            self.assertIn('wider', suggestion.lower()); bottom = [fitz.Rect(0, 50, 150, 300)]
            reason, _explanation, _suggestion = gaps.classify_gap(fitz.Rect(0, 300, 150, 750), column, bottom, has_content_in_column=True, page_has_text=True); self.assertEqual(reason, 'short continuation / balance')
    class GapProofTest(unittest.TestCase):
        def test_analyze_pdf_ranks_bands_largest_first_and_reports_page_column(self):
            job = presets.default_job(); style = get_style(job.effective_style_id())
            geom = geometry.resolve(job, style); document = fitz.open()
            page = document.new_page(width=geom.page_w_mm * PT_PER_MM, height=geom.page_h_mm * PT_PER_MM); left = geom.margins[3] * PT_PER_MM
            top = geom.margins[0] * PT_PER_MM; bottom = geom.page_h_mm * PT_PER_MM - geom.margins[2] * PT_PER_MM
            page.insert_text((left + 2, top + 18), 'Top line of column one', fontsize=9); page.insert_text((left + 2, bottom - 4), 'Bottom line of column one', fontsize=9)
            findings = gaps.analyze_pdf(document, geom); document.close()
            self.assertTrue(findings); self.assertEqual([f.area_mm2 for f in findings], sorted((f.area_mm2 for f in findings), reverse=True))
            column_one = [f for f in findings if f.page == 1 and f.column == 1]; self.assertTrue(column_one)
            self.assertTrue(any((f.reason for f in column_one))); self.assertTrue(column_one[0].detail().startswith('page 1') is False)
            self.assertIn('page 1', column_one[0].detail()); self.assertIn('Suggestion:', column_one[0].detail())
    return [GapClassificationTest, GapProofTest]
expose(globals(), _load_4())
def _load_5():
    import os
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import patch

    from mdprint import gaptrials, presets
    from mdprint.gaptrials import GapFix
    def finding(reason: str, *, page=2, column=3, area=18.5):
        return SimpleNamespace(page=page, column=column, area_mm2=area, reason=reason)
    class GapTrialCoreTest(unittest.TestCase):
        def test_keep_rule_offers_relevant_fixes_and_applies_to_a_clone(self):
            job = presets.default_job(); job.content.keep_tables_together = True
            job.content.keep_figures_together = True; job.content.keep_quotes_together = True
            job.content.keep_headings_with_next = True; job.content.table_row_break = 'avoid'
            job.content.balance_columns = True; fixes = gaptrials.candidate_fixes(finding('keep rule'), job)
            labels = [fix.label for fix in fixes]; self.assertIn('Allow tables to split', labels)
            self.assertIn('Allow figures to split', labels); self.assertIn('Allow quotes to split', labels)
            self.assertIn('Release headings', labels); self.assertIn('Allow table rows to split', labels)
            self.assertIn('Stop balancing columns', labels); split = next((fix for fix in fixes if fix.label == 'Allow tables to split'))
            self.assertEqual(split.changes, {'content.keep_tables_together': False}); updated = split.apply(job)
            self.assertFalse(updated.content.keep_tables_together); self.assertTrue(job.content.keep_tables_together)
            self.assertIn('content.keep_tables_together = off', split.change_text()); text = gaptrials.describe_gap_fix(finding('keep rule'), split)
            self.assertIn('18.5 mm²', text); self.assertIn('page 2, column 3', text)
        def test_oversized_block_offers_scale_wrap_span_and_row_split(self):
            job = presets.default_job(); job.content.span_wide_tables = False
            job.content.table_scale = 1.0; job.content.code_wrap = False
            job.content.table_row_break = 'avoid'; fixes = gaptrials.candidate_fixes(finding('oversized block'), job)
            by_label = {fix.label: fix for fix in fixes}; self.assertEqual(by_label['Widen tables across columns'].changes, {'content.span_wide_tables': True})
            self.assertEqual(by_label['Shrink tables 10%'].changes, {'content.table_scale': 0.9}); self.assertEqual(by_label['Wrap long code'].changes, {'content.code_wrap': True})
            self.assertEqual(by_label['Allow table rows to split'].changes, {'content.table_row_break': 'auto'}); updated = by_label['Shrink tables 10%'].apply(job)
            self.assertEqual(updated.content.table_scale, 0.9); self.assertEqual(job.content.table_scale, 1.0)
        def test_settings_already_at_target_are_omitted_and_noop_gaps_can_be_empty(self):
            job = presets.default_job(); job.content.span_wide_tables = True
            job.content.table_scale = 0.4; job.content.code_wrap = True
            job.content.table_row_break = 'auto'; job.content.keep_tables_together = False
            fixes = gaptrials.candidate_fixes(finding('oversized block'), job); self.assertEqual(fixes, [])
            job2 = presets.default_job(); job2.content.balance_columns = False
            job2.content.chapter_breaks = False; self.assertEqual(gaptrials.candidate_fixes(finding('hard break'), job2), [])
            job.content.keep_tables_together = True; fixes = gaptrials.candidate_fixes(finding('keep rule'), job)
            self.assertEqual(len({tuple(sorted(f.changes.items())) for f in fixes}), len(fixes)); manual = GapFix('Test', 'desc', {'content.balance_columns': False})
            self.assertFalse(manual.apply(presets.default_job()).content.balance_columns)
    def _have_qt():
        import importlib.util
        try:
            return importlib.util.find_spec('PySide6.QtWidgets') is not None
        except ModuleNotFoundError:
            return False
    @unittest.skipUnless(_have_qt(), 'install mdprint[qt] for the flow-preview gap trial tests')
    class GapTrialFlowPreviewTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-gap-test'])
        def test_selecting_a_gap_shows_fix_buttons_and_one_click_applies(self):
            import pymupdf as fitz
            from PySide6.QtWidgets import QPushButton

            from mdprint.qt_gui.flow_preview import FlowPreview
            from mdprint.qt_gui.work import geometry_for
            from mdprint.units import PT_PER_MM
            job = presets.default_job(); geometry = geometry_for(job)
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'gap.pdf'
                with fitz.open() as pdf:
                    page = pdf.new_page(width=geometry.page_w_mm * PT_PER_MM, height=geometry.page_h_mm * PT_PER_MM); left = geometry.margins[3] * PT_PER_MM
                    top = geometry.margins[0] * PT_PER_MM; page.insert_text((left + 4, top + 40), 'A short line of text')
                    pdf.save(path)
                with fitz.open(path) as pdf:
                    applied = []
                    def apply_fix(fix, gap):
                        applied.append((fix, gap)); return f'Applied {fix.label}'
                    dialog = FlowPreview(None, pdf, geometry, 0, 'Gaps', job=job, apply_fix=apply_fix); self.addCleanup(dialog.deleteLater)
                    self.assertGreater(len(dialog.gap_findings), 0); item = next(iter((dialog.gap_list.item(i) for i in range(dialog.gap_list.count()) if dialog.gap_list.item(i).data(256) not in (None, -1))), None)
                    self.assertIsNotNone(item); dialog._gap_clicked(item)
                    self.assertFalse(dialog.fix_bar.isHidden()); buttons = dialog.fix_bar.findChildren(QPushButton)
                    self.assertGreater(len(buttons), 0); self.assertTrue(any(('split' in button.text().lower() or 'balanc' in button.text().lower() or 'widen' in button.text().lower() for button in buttons)))
                    buttons[0].click(); self.assertEqual(len(applied), 1)
                    self.assertEqual(applied[0][1].page, dialog.gap_findings[0].page); self.assertEqual(dialog.result(), dialog.DialogCode.Accepted)
    return [GapTrialCoreTest, GapTrialFlowPreviewTest]
expose(globals(), _load_5())
def _load_6():
    import shutil
    import tempfile
    from pathlib import Path

    from mdprint import mdreport, presets
    SAMPLE = '# Heading\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n- [x] task\n\n> [!note] Alert\n\n[[Wiki]] and ==highlight== and #tag and :rocket:\n\n%%\nhidden comment\n%%\n\nA footnote[^1] and $x+1$.\n\n![[missing-note]]\n\n```mermaid\ngraph TD\n```\n\n```python\nprint(1)\n```\n\n<div>raw</div>\n'
    class MarkdownReportTest(unittest.TestCase):
        def make_job(self, **content):
            job = presets.default_job(); job.content.markdown_flavor = 'obsidian'
            job.content.markdown_math = 'report'; job.content.markdown_mermaid = 'report'
            for key, value in content.items():
                setattr(job.content, key, value)
            return job
        def rows(self, **content):
            return {row.feature: row for row in mdreport.scan(SAMPLE, self.make_job(**content))}
        def test_present_features_have_statuses_and_source_lines(self):
            rows = self.rows(); self.assertEqual(rows['Heading'].status, mdreport.PARSED)
            self.assertEqual(rows['Heading'].lines, (1,)); self.assertEqual(rows['Table'].status, mdreport.PARSED)
            self.assertEqual(rows['Table'].lines, (4,)); self.assertEqual(rows['Task item'].status, mdreport.PARSED)
            self.assertEqual(rows['Alert / callout'].status, mdreport.PARSED); self.assertEqual(rows['Wikilink'].status, mdreport.PARSED)
            self.assertEqual(rows['Highlight'].status, mdreport.PARSED); self.assertEqual(rows['Tag'].status, mdreport.PARSED)
            self.assertEqual(rows['Comment'].status, mdreport.HIDDEN); self.assertEqual(rows['Math'].status, mdreport.REPORTED)
            self.assertEqual(rows['Mermaid diagram'].status, mdreport.REPORTED); self.assertEqual(rows['Code fence'].status, mdreport.PARSED)
            self.assertEqual(rows['Emoji shortcode'].status, mdreport.PARSED); self.assertEqual(rows['Raw HTML'].status, mdreport.PRESERVED)
            for row in rows.values():
                self.assertTrue(row.lines)
        def test_disabled_or_hidden_settings_change_statuses(self):
            rows = self.rows(markdown_tables=False, markdown_comments=False, markdown_mermaid='hide', markdown_emoji=False); self.assertEqual(rows['Table'].status, mdreport.PRESERVED)
            self.assertEqual(rows['Comment'].status, mdreport.PRESERVED); self.assertEqual(rows['Mermaid diagram'].status, mdreport.HIDDEN)
            self.assertEqual(rows['Emoji shortcode'].status, mdreport.PRESERVED)
        def test_missing_embed_target_is_reported_as_unresolved(self):
            folder = Path(tempfile.mkdtemp(prefix='mdp-report-')); self.addCleanup(lambda: shutil.rmtree(folder, ignore_errors=True))
            rows = {row.feature: row for row in mdreport.scan(SAMPLE, self.make_job(), base_dir=folder)}; self.assertIn('Unresolved embed', rows)
            self.assertEqual(rows['Unresolved embed'].status, mdreport.UNRESOLVED); self.assertIn('missing-note', rows['Unresolved embed'].note)
        def test_report_text_lists_feature_status_lines_and_notes(self):
            text = mdreport.report_text(SAMPLE, self.make_job(), path='sample.md'); self.assertIn('sample.md', text)
            self.assertIn('Dialect: obsidian', text); self.assertIn('Mermaid diagram · reported', text)
            self.assertIn('lines:', text); self.assertIn('Math handling: report', text)
    return [MarkdownReportTest]
expose(globals(), _load_6())
