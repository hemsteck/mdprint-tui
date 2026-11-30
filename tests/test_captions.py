"""Caption numbers and the references to them: `Figure 3.2`, `Table 1`, `@fig:flow`.

Three modes have to behave: `document` counts through the file, `section` numbers by chapter,
`off` leaves captions as written — and a reference resolves in the first two, prints `?` and is
reported in the third (a wrong number that looks right is worse than a visible blank).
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

DOC = """# One

Table: Bench values {#tbl:bench}
| id | value |
|:--:|------:|
| a | 1 |

See @tbl:bench and @fig:flow, a missing @fig:nope, and mail a@fig.example.

![A picture](shot.png)
Figure: The flow of the thing {#fig:flow}

## Two

Table: Second table
| x | y |
|---|---|
| 1 | 2 |

Again: @figure:flow and `@fig:flow` in code.
"""


class CaptionTestBase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="mdp-caps-"))
        (self.dir / "shot.png").write_bytes(PNG)
        self.src = self.dir / "m.md"
        self.src.write_text(DOC, encoding="utf-8")

    def render(self, **content):
        job = presets.default_job()
        job.inputs = [str(self.src)]
        job.output_dir = str(self.dir)
        for key, value in content.items():
            setattr(job.content, key, value)
        style = get_style(None)
        geom = geometry.resolve(job, style)
        markup, _body, stats = mdrender.build_html(self.src.read_text(encoding="utf-8"),
                                                  geom, style, job, 10.0,
                                                  mdrender.RenderStats())
        return markup, stats

    @staticmethod
    def text(markup):
        return " ".join(re.sub(r"<[^>]+>", " ", markup).split())

    @staticmethod
    def numbers(markup):
        return re.findall(r'<span class="mdp-caption-number">([^<]*)</span>', markup)


class NumberingTest(CaptionTestBase):
    def test_section_mode_counts_by_chapter(self):
        markup, _s = self.render(caption_numbers="section")
        self.assertEqual(self.numbers(markup), ["Table 1.1.", "Figure 1.1.", "Table 1.2."])

    def test_document_mode_counts_through_the_file(self):
        markup, _s = self.render(caption_numbers="document")
        self.assertEqual(self.numbers(markup), ["Table 1.", "Figure 1.", "Table 2."])

    def test_off_leaves_the_captions_alone(self):
        markup, _s = self.render()
        self.assertEqual(self.numbers(markup), [])
        self.assertIn("Table: Bench values", self.text(markup))

    def test_a_numbered_caption_does_not_repeat_the_word_table(self):
        markup, _s = self.render(caption_numbers="document")
        # the number carries the word, so the caption line's own prefix goes
        self.assertIn("Table 1. Bench values", self.text(markup))
        self.assertNotIn("Table: Bench values", self.text(markup))

    def test_a_caption_is_printed_once(self):
        for mode in ("off", "document", "section"):
            with self.subTest(mode=mode):
                markup, _s = self.render(caption_numbers=mode)
                self.assertEqual(markup.count("Bench values"), 1)

    def test_a_figure_line_wins_over_the_alt_text(self):
        markup, _s = self.render(caption_numbers="document")
        self.assertIn("The flow of the thing", self.text(markup))
        self.assertNotIn("A picture", self.text(markup))


class ReferenceTest(CaptionTestBase):
    def test_a_reference_resolves_to_the_number(self):
        markup, stats = self.render(caption_numbers="section")
        self.assertIn("See Table 1.1 and Figure 1.1", self.text(markup))
        self.assertEqual(stats["references"], 4)
        self.assertEqual(stats["references_found"], 2)

    def test_fig_and_figure_are_the_same_target(self):
        markup, _s = self.render(caption_numbers="section")
        body = self.text(markup)
        self.assertIn("Figure 1.1", body)
        self.assertNotIn("Figure 1.1", body.split("Again:")[1].replace("Figure 1.1", "", 1))

    def test_an_unresolved_reference_is_visible_and_reported(self):
        markup, stats = self.render(caption_numbers="section")
        self.assertIn("a missing ?", self.text(markup))
        self.assertEqual(stats["reference_warnings"], ["reference not found: @figure:nope"])

    def test_a_reference_with_numbering_off_says_so(self):
        markup, stats = self.render()
        self.assertIn("See ? and ?", self.text(markup))
        self.assertTrue(all("caption numbers are off" in w for w in stats["reference_warnings"][:2]),
                        stats["reference_warnings"])

    def test_an_email_address_is_not_a_reference(self):
        markup, _s = self.render(caption_numbers="section")
        self.assertIn("a@fig.example", self.text(markup))

    def test_a_reference_inside_code_stays_code(self):
        markup, _s = self.render(caption_numbers="section")
        self.assertIn("<code>@fig:flow</code>", markup)

    def test_the_label_is_not_printed(self):
        markup, _s = self.render(caption_numbers="section")
        self.assertNotIn("{#", markup)


class CaptionPrintTest(CaptionTestBase):
    def test_the_numbers_and_references_print(self):
        import pymupdf as fitz

        from mdprint import pipeline
        job = presets.default_job()
        job.inputs = [str(self.src)]
        job.output_dir = str(self.dir)
        job.content.caption_numbers = "section"
        result = pipeline.build_job(job, progress=lambda *_a: None)[0]
        doc = fitz.open(result.print_pdf)
        try:
            text = "\n".join(page.get_text() for page in doc)
        finally:
            doc.close()
        self.assertIn("Table 1.1. Bench values", text)
        self.assertIn("Figure 1.1. The flow of the thing", text)
        self.assertIn("See Table 1.1 and Figure 1.1", text)
        self.assertEqual(text.count("Bench values"), 1)


if __name__ == "__main__":
    unittest.main()
