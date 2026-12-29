"""Consolidated behaviour suite: geometry (3 original module(s)).
Sources: test_geometry.py, test_geomap.py, test_units.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import math
    from pathlib import Path

    from mdprint.geometry import A_ASPECT, resolve, split_grid
    from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
    from mdprint.styles import get_style
    FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'styles'
    def geom_for(mode: str='booklet', **kw):
        style = get_style(kw.pop('style', 't-plain'), FIXTURES); sheet = kw.pop('sheet', SheetSpec())
        content = kw.pop('content', ContentSpec())
        for k, v in kw.items():
            if not hasattr(sheet, k):
                raise TypeError(f'SheetSpec has no field {k}')
            setattr(sheet, k, v)
        job = Job(mode=mode, style_id=style.id, content=content, css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)), sheet=sheet); return (job, style, resolve(job, style))
    class TestGeometry(unittest.TestCase):
        def test_a7_booklet_on_a4_landscape(self):
            job, style, g = geom_for(mode='booklet', pages_per_sheet=16, paper='A4'); self.assertEqual(g.orientation, 'landscape')
            self.assertEqual((g.cols, g.rows), (4, 2)); self.assertAlmostEqual(g.page_w_mm, 74.25, places=2)
            self.assertAlmostEqual(g.page_h_mm, 105.0, places=2); self.assertEqual((g.pages_per_face, g.pages_per_sheet), (8, 16))
        def test_a6_booklet_on_a4_portrait(self):
            job, style, g = geom_for(mode='booklet', pages_per_sheet=8, paper='A4'); self.assertEqual(g.orientation, 'portrait')
            self.assertEqual((g.cols, g.rows), (2, 2)); self.assertAlmostEqual(g.page_w_mm, 105.0, places=2)
            self.assertAlmostEqual(g.page_h_mm, 148.5, places=2)
        def test_a5_booklet_on_a4(self):
            job, style, g = geom_for(mode='booklet', pages_per_sheet=4, paper='A4'); self.assertEqual((g.cols, g.rows), (2, 1))
            self.assertAlmostEqual(g.page_w_mm, 148.5, places=2); self.assertAlmostEqual(g.page_h_mm, 210.0, places=2)
        def test_booklet_columns_are_even(self):
            for n in (4, 8, 16, 32):
                job, style, g = geom_for(mode='booklet', pages_per_sheet=n, paper='A4'); self.assertEqual(g.cols % 2, 0, f'grid {g.cols}x{g.rows} for {n} pages')
                self.assertEqual(g.cols * g.rows * 2, n)
        def test_plain_a4_three_columns(self):
            from mdprint.spec import ContentSpec
            job, style, g = geom_for(mode='pages', paper='A4', orientation='portrait', content=ContentSpec(columns=3, column_gap_mm=4.0, margins_mm=[10, 10, 10, 10])); self.assertEqual((g.page_w_mm, g.page_h_mm), (210.0, 297.0))
            self.assertEqual((g.cols, g.rows), (1, 1)); self.assertEqual(g.content_columns, 3)
            self.assertAlmostEqual(g.usable_w_mm, 190.0, places=6); self.assertAlmostEqual(g.column_w_mm, (190.0 - 2 * 4.0) / 3, places=6)
        def test_nup_four_up(self):
            job, style, g = geom_for(mode='nup', paper='A4', pages_per_sheet=4, orientation='portrait', duplex=False); self.assertEqual((g.cols, g.rows), (2, 2))
            self.assertAlmostEqual(g.page_w_mm, 105.0, places=2); self.assertAlmostEqual(g.page_h_mm, 148.5, places=2)
        def test_auto_scale_matches_area_exponent(self):
            job, style, g_a7 = geom_for(mode='pages', paper='A7', orientation='portrait'); self.assertAlmostEqual(g_a7.scale, 1.0, places=6)
            job, style, g_a4 = geom_for(mode='pages', paper='A4', orientation='portrait'); expected = (210.0 * 297.0 / (74.25 * 105.0)) ** 0.25
            self.assertAlmostEqual(g_a4.scale, expected, places=6); self.assertAlmostEqual(g_a4.scale, 1.6818, places=3)
        def test_columns_are_clamped_on_narrow_pages(self):
            from mdprint.spec import ContentSpec
            job, style, g = geom_for(mode='pages', paper='A7', orientation='portrait', content=ContentSpec(columns=8)); self.assertLess(g.content_columns, 8)
            self.assertTrue(any(('columns' in n for n in g.notes)))
        def test_margins_from_spec(self):
            from mdprint.spec import ContentSpec
            job, style, g = geom_for(mode='pages', paper='A4', orientation='portrait', content=ContentSpec(margins_mm=[12, 8, 12, 8])); self.assertEqual(g.margins, (12.0, 8.0, 12.0, 8.0))
        def test_split_grid_prefers_portrait_cells(self):
            cols, rows, _ = split_grid(8, 297.0, 210.0, even_cols=True); self.assertEqual((cols, rows), (4, 2))
            self.assertAlmostEqual(297.0 / cols / (210.0 / rows), A_ASPECT, places=3); cols, rows, _ = split_grid(8, 210.0, 297.0, even_cols=True)
            self.assertLess(210.0 / cols / (297.0 / rows), 1.0)
        def test_letter_booklet(self):
            job, style, g = geom_for(mode='booklet', pages_per_sheet=16, paper='LETTER'); self.assertEqual(g.cols * g.rows * 2, 16)
            self.assertAlmostEqual(g.page_h_mm / g.page_w_mm, g.sheet_h_mm / g.sheet_w_mm * g.cols / g.rows, places=2); self.assertGreater(g.page_w_mm, 60)
            self.assertLess(g.page_w_mm, 110)
    return [TestGeometry]
expose(globals(), _load_1())
def _load_2():
    import json

    from mdprint import fields, geomap, geometry, mdrender, presets
    from mdprint.spec import Job
    from mdprint.styles import get_style
    GEOJSON = json.dumps({'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {'name': 'Area'}, 'geometry': {'type': 'Polygon', 'coordinates': [[[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]]}}, {'type': 'Feature', 'properties': {}, 'geometry': {'type': 'LineString', 'coordinates': [[0, 0], [5, 8], [10, 4]]}}, {'type': 'Feature', 'properties': {}, 'geometry': {'type': 'Point', 'coordinates': [5, 5]}}]})
    class GeoMapTest(unittest.TestCase):
        def test_geojson_builds_svg_with_polygon_line_and_point(self):
            svg = geomap.build_svg(GEOJSON); self.assertTrue(svg.startswith('<svg'))
            self.assertIn('class="mdp-geomap"', svg); self.assertIn('<polygon', svg)
            self.assertIn('<polyline', svg); self.assertIn('<circle', svg)
            self.assertIn('viewBox=', svg); self.assertEqual(geomap.caption_for(GEOJSON), 'GeoJSON map')
        def test_invalid_or_empty_geojson_raises_map_error(self):
            with self.assertRaises(geomap.MapError):
                geomap.build_svg('{not json')
            with self.assertRaises(geomap.MapError):
                geomap.build_svg('{"type": "FeatureCollection", "features": []}')
            with self.assertRaises(geomap.MapError):
                geomap.build_svg('{"type": "Topology", "objects": {}}')
        def _build(self, source, rendering):
            job = presets.default_job(); job.inputs = ['map.md']
            job.content.geojson_rendering = rendering; style = get_style(job.effective_style_id())
            geom = geometry.resolve(job, style); return mdrender.build_html(source, geom, style, job, 10.0, mdrender.RenderStats())
        def test_mdrender_geojson_fence_renders_map_or_falls_back(self):
            source = '```geojson\n' + GEOJSON + '\n```\n'; markup, _body, stats = self._build(source, 'map')
            self.assertIn('class="mdp-map"', markup); self.assertIn('<svg', markup)
            self.assertIn('<figcaption>GeoJSON map</figcaption>', markup); self.assertNotIn('data-lang="geojson"', markup)
            self.assertEqual(stats['geojson_maps'], 1); source_mode, _body, source_stats = self._build(source, 'source')
            self.assertIn('data-lang="geojson"', source_mode); self.assertEqual(source_stats['geojson_maps'], 0)
            bad = '```geojson\n{bad\n```\n'; fallback, _body, bad_stats = self._build(bad, 'map')
            self.assertIn('data-lang="geojson"', fallback); self.assertTrue(any(('GeoJSON map unavailable' in warning for warning in bad_stats['markdown_warnings'])))
        def test_geojson_rendering_setting_is_editable(self):
            job = Job(); self.assertEqual(fields.get_value(job, 'content.geojson_rendering'), 'source')
            fields.set_value(job, 'content.geojson_rendering', 'map'); self.assertEqual(job.content.geojson_rendering, 'map')
    return [GeoMapTest]
expose(globals(), _load_2())
def _load_3():
    import inspect

    from mdprint import cssbuild, geometry, paper, units
    class ParseMmTest(unittest.TestCase):
        def test_bare_number_is_millimetres(self):
            self.assertEqual(units.parse_mm('5'), 5.0); self.assertEqual(units.parse_mm(5), 5.0)
        def test_units(self):
            self.assertAlmostEqual(units.parse_mm('0.2in'), 5.08, places=6); self.assertAlmostEqual(units.parse_mm('1,5cm'), 15.0, places=6)
            self.assertAlmostEqual(units.parse_mm('72pt'), 25.4, places=6)
        def test_default_and_errors(self):
            self.assertEqual(units.parse_mm(None, 7.0), 7.0); self.assertEqual(units.parse_mm('', 7.0), 7.0)
            with self.assertRaises(ValueError):
                units.parse_mm('wide')
            with self.assertRaises(ValueError):
                units.parse_mm(None)
        def test_paper_reexports_the_same_function(self):
            self.assertIs(paper.parse_mm, units.parse_mm); self.assertEqual(paper.PT_PER_MM, units.PT_PER_MM)
            self.assertEqual(paper.MM_PER_IN, units.MM_PER_IN)
    class LengthVarTest(unittest.TestCase):
        def test_unitless_means_mm_and_bad_input_falls_back(self):
            self.assertEqual(units.length_var_mm('2', 1.0), 2.0); self.assertEqual(units.length_var_mm('2mm', 1.0), 2.0)
            self.assertEqual(units.length_var_mm('0.5cm', 1.0), 5.0); self.assertEqual(units.length_var_mm('wide', 1.0), 1.0)
            self.assertEqual(units.length_var_mm(None, 1.0), 1.0); self.assertEqual(units.length_var_mm('', 1.0), 1.0)
        def test_geometry_keeps_its_private_name(self):
            self.assertEqual(geometry._length_var('3mm', 1.0), 3.0); self.assertEqual(geometry._length_var('junk', 2.0), 2.0)
    class CssLenTest(unittest.TestCase):
        def test_bare_number_is_points(self):
            self.assertEqual(units.css_len('3'), (3.0, 'pt'))
        def test_absolute_units_pass_through(self):
            self.assertEqual(units.css_len('12pt'), (12.0, 'pt')); self.assertEqual(units.css_len('1.5mm'), (1.5, 'mm'))
        def test_relative_and_empty_are_none(self):
            for value in ('1.5em', '2rem', '3ch', '', None):
                self.assertIsNone(units.css_len(value))
        def test_garbage_is_none_not_an_error(self):
            self.assertIsNone(units.css_len('var(--mdp-body-size)'))
        def test_relative_values(self):
            self.assertEqual(units.css_relative('0.88em'), (0.88, 'em')); self.assertEqual(units.css_relative('84%'), (84.0, '%'))
            self.assertEqual(units.css_relative('1.2'), (1.2, '')); self.assertIsNone(units.css_relative('#fff'))
        def test_cssbuild_aliases_point_at_units(self):
            self.assertIs(cssbuild.parse_len, units.css_len); self.assertIs(cssbuild.parse_relative, units.css_relative)
    class NoDuplicateTablesTest(unittest.TestCase):
        def test_no_other_module_declares_the_table(self):
            for module in (geometry, paper, cssbuild):
                source = inspect.getsource(module)
                with self.subTest(module=module.__name__):
                    self.assertNotIn('"pt": 25.4 / 72', source, f'{module.__name__} duplicates the unit table')
    return [ParseMmTest, LengthVarTest, CssLenTest, NoDuplicateTablesTest]
expose(globals(), _load_3())
