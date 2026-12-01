"""A `Figure:` line that belongs to no image is text, and it says so.

`Figure: …` is lifted out of the flow only when an image sits on the line directly above it.
A bare `Figure:` line is a caption for nothing: it stays a literal paragraph (it is the user's
own text), but a `@fig:` reference to its label then has no number to resolve to and prints
`?`.  That half-rendered state used to pass in silence; it is now reported on the same
reference-warning list the unresolved references use.  A `Figure:` line *under* an image, and
a `Table:` line above a table, must not be reported — the convention must still be consumed.
"""
import base64
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint import geometry, mdrender, presets  # noqa: E402
from mdprint.styles import get_style  # noqa: E402

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg==")


class FigureLineTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="mdp-figline-"))
        (self.dir / "shot.png").write_bytes(PNG)

    def render(self, source: str, **content):
        job = presets.default_job()
        job.inputs = [str(self.dir / "m.md")]
        job.output_dir = str(self.dir)
        for key, value in content.items():
            setattr(job.content, key, value)
        style = get_style(None)
        geom = geometry.resolve(job, style)
        markup, _body, stats = mdrender.build_html(source, geom, style, job, 10.0)
        return markup, stats

    @staticmethod
    def text(markup):
        return " ".join(re.sub(r"<[^>]+>", " ", markup).split())

    @staticmethod
    def figure_warnings(stats):
        return [w for w in stats["reference_warnings"] if "no image above it" in w]

    def test_a_bare_figure_line_stays_text_and_is_reported(self):
        src = ("# Head\n\n"
               "Figure: A lone caption {#fig:lonely}\n\n"
               "See @fig:lonely.\n")
        markup, stats = self.render(src, caption_numbers="document")
        # it belongs to nothing, so it is not consumed — the words survive as a paragraph
        self.assertIn("A lone caption", self.text(markup))
        # and the dangling reference says its piece: it prints `?` …
        self.assertIn("See ?", self.text(markup))
        # … and the line that caused it is named on the reference-warning list
        warnings = self.figure_warnings(stats)
        self.assertEqual(len(warnings), 1, stats["reference_warnings"])
        self.assertIn("no image above it", warnings[0])

    def test_a_figure_line_under_an_image_does_not_report(self):
        src = ("# Head\n\n"
               "![A picture](shot.png)\n"
               "Figure: A proper caption {#fig:ok}\n\n"
               "See @fig:ok.\n")
        markup, stats = self.render(src, caption_numbers="document")
        # the caption was consumed: the image's alt text gives way to the caption words
        self.assertIn("A proper caption", self.text(markup))
        self.assertNotIn("A picture", self.text(markup))
        # the reference resolves, and nothing is reported as a bare line
        self.assertIn("See Figure 1.", self.text(markup))
        self.assertEqual(self.figure_warnings(stats), [], stats["reference_warnings"])

    def test_a_table_caption_above_a_table_is_unaffected(self):
        src = ("# Head\n\n"
               "Table: Bench values {#tbl:bench}\n"
               "| id | value |\n"
               "|:--:|------:|\n"
               "| a | 1 |\n")
        markup, stats = self.render(src, caption_numbers="document")
        # the caption is consumed by the table, exactly as before
        self.assertIn("Bench values", self.text(markup))
        self.assertNotIn("Table: Bench values", self.text(markup))
        self.assertEqual(self.figure_warnings(stats), [], stats["reference_warnings"])


if __name__ == "__main__":
    unittest.main()
