"""Tests for print-quality engine: margin note placement and hub helpers."""
from __future__ import annotations

import unittest

from mdprint import presets
from mdprint.geometry import Geometry
from mdprint.margin_notes import (
    annotate_sidenote_markup,
    can_use_outer_margin,
    estimate_note_height_mm,
    margin_note_css,
    placement_conflicts,
    plan_margin_notes,
    snap_to_baseline,
)


class MarginNotePlacementTest(unittest.TestCase):
    def test_baseline_snapping(self):
        self.assertEqual(snap_to_baseline(10.2, top_margin_mm=5.0, baseline_mm=4.0), (13.0, True))
        self.assertEqual(snap_to_baseline(9.1, top_margin_mm=0.0, baseline_mm=0.0), (9.1, False))

    def test_collision_avoidance_and_baseline(self):
        notes = [
            {'anchor_y_mm': 20, 'height_mm': 12, 'anchor': 'a'},
            {'anchor_y_mm': 22, 'height_mm': 10, 'anchor': 'b'},
            {'anchor_y_mm': 40, 'height_mm': 8, 'anchor': 'c'},
        ]
        placed = plan_margin_notes(notes, page_height_mm=297, top_margin_mm=10, bottom_margin_mm=15, baseline_mm=5.0)
        self.assertEqual([p['top_mm'] for p in placed], [20.0, 35.0, 50.0])
        self.assertTrue(placed[1]['collision'])
        self.assertTrue(placed[0]['baseline_aligned'])
        self.assertEqual(placement_conflicts(placed), [])

    def test_page_break_defers_whole_note_and_keeps_it_aligned(self):
        notes = [
            {'anchor_y_mm': 190, 'height_mm': 10, 'anchor': 'first'},
            {'anchor_y_mm': 195, 'height_mm': 15, 'anchor': 'overflow'},
        ]
        placed = plan_margin_notes(notes, page_height_mm=210, top_margin_mm=10, bottom_margin_mm=10, baseline_mm=4.0)
        self.assertEqual(placed[1]['page'], 1)
        self.assertTrue(placed[1]['deferred'])
        self.assertGreaterEqual(placed[1]['top_mm'], 10.0)
        self.assertEqual(placement_conflicts(placed), [])

    def test_note_height_estimate(self):
        self.assertGreaterEqual(estimate_note_height_mm('short note', 34, 8, 1.25), 3.0)
        self.assertGreater(estimate_note_height_mm('long note ' * 80, 34, 8, 1.25), estimate_note_height_mm('short', 34, 8, 1.25))

    def test_outer_margin_eligibility_css_and_markup_annotations(self):
        job = presets.default_job()
        job.content.sidenotes = True
        job.content.columns = 1
        job.content.sidenote_width_mm = 34.0
        job.content.sidenote_side = 'right'
        job.content.baseline_grid_mm = 5.0
        geom = Geometry(mode='a4', page_w_mm=210, page_h_mm=297, sheet_w_mm=210, sheet_h_mm=297, orientation='portrait', margins=(10, 45, 10, 10), content_columns=1)
        self.assertTrue(can_use_outer_margin(job, geom))
        css = margin_note_css(job, geom)
        self.assertIn('mdp-sidenotes-outer .mdp-sidenote', css)
        self.assertIn('break-inside: avoid', css)
        self.assertIn('line-height:', css)
        narrow = Geometry(mode='a4', page_w_mm=210, page_h_mm=297, sheet_w_mm=210, sheet_h_mm=297, orientation='portrait', margins=(10, 10, 10,10), content_columns=1)
        self.assertFalse(can_use_outer_margin(job, narrow))
        markup = markdown_sidenote = '<p>Text <span class="mdp-sidenote" style="width:34mm">A note</span> end.</p>'
        annotated = annotate_sidenote_markup(markup, side='left', width_mm=34)
        self.assertIn('mdp-sidenote-anchor', annotated)
        self.assertIn('data-mdp-sidenote="1"', annotated)
        self.assertIn('mdp-side-left', annotated)
        self.assertEqual(annotated.count('mdp-sidenote-anchor'), 1)


if __name__ == '__main__':
    unittest.main()


class VivliostyleHardeningTest(unittest.TestCase):
    def test_bookmarks_nested_sizing_and_merged_cells(self):
        from mdprint import vivliostyle_hardening as vh
        bookmarks = vh.audit_bookmarks('<h1 id="one">One</h1><h2 id="two">Two</h2>')
        self.assertEqual(bookmarks[0]['severity'], 'pass')
        missing = vh.audit_bookmarks('<h1>One without id</h1>')
        self.assertEqual(missing[0]['severity'], 'warning')
        nested = vh.audit_nested_sizing('<div data-mdp-sized="true"><div data-mdp-sized="true">x</div></div>')
        self.assertEqual(nested[0]['severity'], 'warning')
        clean = vh.audit_nested_sizing('<div data-mdp-sized="true">x</div>')
        self.assertEqual(clean[0]['severity'], 'pass')
        valid = vh.audit_merged_cells('<table><tr><td colspan="2">A</td></tr><tr><td>B</td><td>C</td></tr></table>')
        self.assertEqual(valid[0]['severity'], 'pass')
        overlap = vh.audit_merged_cells('<table><tr><td colspan="0">A</td></tr></table>')
        self.assertEqual(overlap[0]['severity'], 'warning')

    def test_imposed_faces_code_lines_baseline_and_sidenotes(self):
        from types import SimpleNamespace

        from mdprint import vivliostyle_hardening as vh
        plan = SimpleNamespace(page_count=4, sheets=[SimpleNamespace(index=0, faces=[[[1, 3], [2, 4]]])])
        self.assertEqual(vh.audit_imposed_faces(plan)[0]['severity'], 'pass')
        bad = SimpleNamespace(page_count=4, sheets=[SimpleNamespace(index=0, faces=[[[1, 1], [2, 0]]])])
        findings = vh.audit_imposed_faces(bad)
        self.assertTrue(any(item['severity'] in {'error', 'warning'} for item in findings))
        job = presets.default_job()
        job.content.code_wrap = False
        job.content.code_block_pt = 8.0
        job.content.code_scale = 1.0
        geom = Geometry(mode='a4', page_w_mm=210, page_h_mm=297, sheet_w_mm=210, sheet_h_mm=297, orientation='portrait', margins=(10, 10, 10, 10), content_columns=1)
        long_line = '<pre class="mdp-code">' + ('x' * 200) + '</pre>'
        self.assertEqual(vh.audit_code_lines(long_line, job, geom)[0]['severity'], 'warning')
        job.content.code_wrap = True
        self.assertEqual(vh.audit_code_lines(long_line, job, geom)[0]['severity'], 'pass')
        job.content.baseline_grid_mm = 5.0
        job.content.body_size_pt = 9.0
        job.content.leading = 1.13
        self.assertEqual(vh.audit_baseline(job, geom)[0]['severity'], 'warning')
        job.content.baseline_grid_mm = 3.586
        self.assertEqual(vh.audit_baseline(job, geom)[0]['severity'], 'pass')
        job.content.sidenotes = True
        job.content.columns = 1
        job.content.sidenote_width_mm = 34.0
        job.content.sidenote_side = 'right'
        wide = Geometry(mode='a4', page_w_mm=210, page_h_mm=297, sheet_w_mm=210, sheet_h_mm=297, orientation='portrait', margins=(10, 45, 10, 10), content_columns=1)
        markup = '<main class="mdp-sidenotes-outer"><span class="mdp-sidenote-anchor"><span class="mdp-sidenote">note</span></span></main>'
        self.assertEqual(vh.audit_sidenotes(markup, job, wide)[0]['severity'], 'pass')
        narrow = Geometry(mode='a4', page_w_mm=210, page_h_mm=297, sheet_w_mm=210, sheet_h_mm=297, orientation='portrait', margins=(10, 10, 10, 10), content_columns=1)
        self.assertEqual(vh.audit_sidenotes(markup, job, narrow)[0]['severity'], 'warning')

    def test_combined_audit_report_summary_and_warnings(self):
        from mdprint import vivliostyle_hardening as vh
        job = presets.default_job()
        findings = vh.audit_vivliostyle('<h1 id="a">A</h1><p>Text</p>', job=job)
        self.assertTrue(findings)
        summary = vh.hardening_summary(findings)
        self.assertEqual(sum(summary.values()), len(findings))
        self.assertIn('Vivliostyle hardening', vh.hardening_warnings([{'code': 'x', 'severity': 'warning', 'message': 'm'}])[0])
        self.assertIn('[WARNING] x: m', vh.format_report([{'code': 'x', 'severity': 'warning', 'message': 'm'}]))


class DenseTableContinuationTest(unittest.TestCase):
    def _markdown(self):
        rows = '\n'.join(f'| Row {i} | Value {i} |' for i in range(1, 9))
        return '# Guide\n\nTable: Dense reference\n| Name | Value |\n| --- | --- |\n' + rows + '\n\nAfter table.\n'

    def test_parse_tables_bands_caption_and_mixed_width(self):
        from mdprint import table_continuation as tc
        tables = tc.parse_pipe_tables(self._markdown())
        self.assertEqual(len(tables), 1)
        self.assertEqual(tables[0]['columns'], 2)
        self.assertEqual(len(tables[0]['rows']), 8)
        self.assertEqual(tables[0]['caption'], 'Dense reference')
        self.assertFalse(tables[0]['mixed_width'])
        mixed = '| A | B |\n| --- | --- |\n| 1 | 2 |\n| 1 | 2 | 3 |\n'
        bands = tc.parse_pipe_tables(mixed)[0]['bands']
        self.assertEqual(len(bands), 2)
        self.assertEqual([b['columns'] for b in bands], [2, 3])

    def test_plan_dense_tables_chunks_markers_and_companion_prose(self):
        from mdprint import table_continuation as tc
        plan = tc.plan_dense_tables(self._markdown(), rows_per_page=3)
        self.assertEqual(plan['dense_tables'], [1])
        self.assertEqual(len(plan['tables'][0]['chunks']), 3)
        self.assertEqual(plan['marker_count'], 2)
        self.assertEqual(plan['continuations'][0]['marker'], 'Table 1. Dense reference (continued)')
        self.assertIn('rows 4–6 of 8', plan['continuations'][0]['companion_prose'])
        self.assertIn('dense table', tc.continuation_summary(plan))
        small = tc.plan_dense_tables(self._markdown(), rows_per_page=20)
        self.assertEqual(small['continuations'], [])

    def test_rewrite_dense_tables_repeats_headers_and_inserts_companion_prose(self):
        from mdprint import table_continuation as tc
        source = self._markdown()
        rewritten = tc.rewrite_dense_tables(source, tc.plan_dense_tables(source, rows_per_page=3))
        self.assertEqual(rewritten.count('| Name | Value |'), 3)
        self.assertEqual(rewritten.count('| --- | --- |'), 3)
        self.assertEqual(rewritten.count('(continued)'), 2)
        self.assertIn('rows 4–6 of 8', rewritten)
        self.assertIn('After table.', rewritten)
        parsed = tc.parse_pipe_tables(rewritten)
        self.assertEqual(len(parsed), 3)
        self.assertEqual([len(t['rows']) for t in parsed], [3, 3, 2])
        unchanged = '# No tables\n\nText only.\n'
        self.assertEqual(tc.rewrite_dense_tables(unchanged), unchanged)
