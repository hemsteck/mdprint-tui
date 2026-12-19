"""Static offline GeoJSON map figures."""
from __future__ import annotations

import json
import unittest

from mdprint import fields, geomap, geometry, mdrender, presets
from mdprint.spec import Job
from mdprint.styles import get_style

GEOJSON = json.dumps({
    "type": "FeatureCollection",
    "features": [
        {"type": "Feature", "properties": {"name": "Area"},
         "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]]}},
        {"type": "Feature", "properties": {},
         "geometry": {"type": "LineString", "coordinates": [[0, 0], [5, 8], [10, 4]]}},
        {"type": "Feature", "properties": {},
         "geometry": {"type": "Point", "coordinates": [5, 5]}},
    ],
})


class GeoMapTest(unittest.TestCase):
    def test_geojson_builds_svg_with_polygon_line_and_point(self):
        svg = geomap.build_svg(GEOJSON)
        self.assertTrue(svg.startswith("<svg"))
        self.assertIn('class="mdp-geomap"', svg)
        self.assertIn("<polygon", svg)
        self.assertIn("<polyline", svg)
        self.assertIn("<circle", svg)
        self.assertIn("viewBox=", svg)
        self.assertEqual(geomap.caption_for(GEOJSON), "GeoJSON map")

    def test_invalid_or_empty_geojson_raises_map_error(self):
        with self.assertRaises(geomap.MapError):
            geomap.build_svg("{not json")
        with self.assertRaises(geomap.MapError):
            geomap.build_svg('{"type": "FeatureCollection", "features": []}')
        with self.assertRaises(geomap.MapError):
            geomap.build_svg('{"type": "Topology", "objects": {}}')

    def _build(self, source, rendering):
        job = presets.default_job()
        job.inputs = ["map.md"]
        job.content.geojson_rendering = rendering
        style = get_style(job.effective_style_id())
        geom = geometry.resolve(job, style)
        return mdrender.build_html(source, geom, style, job, 10.0, mdrender.RenderStats())

    def test_mdrender_geojson_fence_renders_map_or_falls_back(self):
        source = "```geojson\n" + GEOJSON + "\n```\n"
        markup, _body, stats = self._build(source, "map")
        self.assertIn('class="mdp-map"', markup)
        self.assertIn("<svg", markup)
        self.assertIn("<figcaption>GeoJSON map</figcaption>", markup)
        self.assertNotIn('data-lang="geojson"', markup)
        self.assertEqual(stats["geojson_maps"], 1)
        source_mode, _body, source_stats = self._build(source, "source")
        self.assertIn('data-lang="geojson"', source_mode)
        self.assertEqual(source_stats["geojson_maps"], 0)
        bad = "```geojson\n{bad\n```\n"
        fallback, _body, bad_stats = self._build(bad, "map")
        self.assertIn('data-lang="geojson"', fallback)
        self.assertTrue(any("GeoJSON map unavailable" in warning
                            for warning in bad_stats["markdown_warnings"]))

    def test_geojson_rendering_setting_is_editable(self):
        job = Job()
        self.assertEqual(fields.get_value(job, "content.geojson_rendering"), "source")
        fields.set_value(job, "content.geojson_rendering", "map")
        self.assertEqual(job.content.geojson_rendering, "map")


if __name__ == "__main__":
    unittest.main()
