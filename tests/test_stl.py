"""Static offline STL mesh figures."""
from __future__ import annotations

import unittest

from mdprint import fields, geometry, mdrender, presets, stl
from mdprint.spec import Job
from mdprint.styles import get_style

STL = """solid tetra
facet normal 0 0 1
outer loop
vertex 0 0 0
vertex 10 0 0
vertex 0 10 0
endloop
endfacet
facet normal 0 0 1
outer loop
vertex 0 0 0
vertex 0 10 0
vertex 0 0 10
endloop
endfacet
facet normal 0 0 1
outer loop
vertex 10 0 0
vertex 0 10 0
vertex 0 0 10
endloop
endfacet
endsolid tetra
"""


class StlFigureTest(unittest.TestCase):
    def test_ascii_stl_projects_to_shaded_polygons(self):
        svg = stl.build_svg(STL)
        self.assertTrue(svg.startswith("<svg"))
        self.assertIn('class="mdp-stl"', svg)
        self.assertEqual(svg.count("<polygon"), 3)
        self.assertIn("fill=\"rgb(", svg)
        self.assertEqual(stl.caption_for(STL), "tetra")

    def test_invalid_stl_raises_readable_error(self):
        with self.assertRaises(stl.StlError):
            stl.build_svg("solid broken\nvertex 1 2 3\nendsolid broken")
        with self.assertRaises(stl.StlError):
            stl.build_svg("")

    def _build(self, source, rendering):
        job = presets.default_job()
        job.inputs = ["model.md"]
        job.content.stl_rendering = rendering
        style = get_style(job.effective_style_id())
        geom = geometry.resolve(job, style)
        return mdrender.build_html(source, geom, style, job, 10.0, mdrender.RenderStats())

    def test_mdrender_stl_fence_renders_or_falls_back(self):
        source = "```stl\n" + STL + "```\n"
        markup, _body, stats = self._build(source, "figure")
        self.assertIn('class="mdp-stl"', markup)
        self.assertIn("<figcaption>tetra</figcaption>", markup)
        self.assertEqual(stats["stl_models"], 1)
        self.assertNotIn('data-lang="stl"', markup)
        source_mode, _body, source_stats = self._build(source, "source")
        self.assertIn('data-lang="stl"', source_mode)
        self.assertEqual(source_stats["stl_models"], 0)
        bad, _body, bad_stats = self._build("```stl\nnot an stl\n```\n", "figure")
        self.assertIn('data-lang="stl"', bad)
        self.assertTrue(any("STL model unavailable" in warning
                            for warning in bad_stats["markdown_warnings"]))

    def test_stl_setting_is_editable(self):
        job = Job()
        self.assertEqual(fields.get_value(job, "content.stl_rendering"), "source")
        fields.set_value(job, "content.stl_rendering", "figure")
        self.assertEqual(job.content.stl_rendering, "figure")


if __name__ == "__main__":
    unittest.main()
