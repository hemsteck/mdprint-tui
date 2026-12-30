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
