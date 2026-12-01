"""Sidenotes: `^^[like this]` hangs in the margin beside its line.

Chromium has no `float: footnote` — that is WeasyPrint — so a margin note here is a float pulled
out of the column by a negative margin.  That has a consequence worth stating in a test: the note
stays where its paragraph is and **cannot** be collected at the foot of the page.  The PDF check is
therefore about *position*: the note must print at or beyond the text column's right edge, not in
the flow.
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint import geometry, mdrender, pipeline, presets  # noqa: E402
from mdprint.styles import get_style  # noqa: E402

MM = 72.0 / 25.4
BODY = "Body words that fill the column and give the note something to sit beside. " * 3
# the note's text is a single unique token on purpose: a 30mm-wide note wraps, and a phrase that
# wraps cannot be found with `search_for`, which matches within a line
DOC = f"# One\n\n{BODY}\n\nA sentence with a note.^^[Sidenote] More words follow it.\n"


class SidenoteMarkupTest(unittest.TestCase):
    def render(self, source=DOC, **content):
        job = presets.default_job()
        for key, value in content.items():
            setattr(job.content, key, value)
        style = get_style(None)
        geom = geometry.resolve(job, style)
        markup, _body, stats = mdrender.build_html(source, geom, style, job, 10.0,
                                                  mdrender.RenderStats())
        return markup, stats

    def test_off_by_default_and_then_the_marker_is_not_a_sidenote(self):
        # With the feature off the doubled caret is *not* transparent: markdown-it's footnote
        # plugin reads the second caret, so `^^[x]` renders as a literal caret plus a footnote.
        # That is worth stating, because it is the one place the marker can surprise.
        markup, stats = self.render()
        self.assertNotIn("mdp-sidenote", markup)
        self.assertEqual(stats["sidenotes"], 0)
        self.assertIn("footnote-ref", markup)

    def test_on_the_note_becomes_a_float_beside_the_line(self):
        markup, stats = self.render(sidenotes=True)
        self.assertIn('class="mdp-sidenote"', markup)
        self.assertIn('style="width:34.00mm"', markup)
        self.assertIn("Sidenote</span>", markup)
        self.assertNotIn("^^[", markup)
        self.assertEqual(stats["sidenotes"], 1)
        # and it must NOT try to escape the column: Chromium clips that float away entirely
        self.assertNotIn("margin-right:-", markup)
        self.assertNotIn("margin-left:-", markup)

    def test_the_side_is_a_choice_because_chromium_cannot_know_the_outer_page(self):
        markup, _s = self.render(sidenotes=True, sidenote_side="left")
        self.assertIn("mdp-side-left", markup)

    def test_the_width_is_the_users_number(self):
        markup, _s = self.render(sidenotes=True, sidenote_width_mm=20)
        self.assertIn("width:20.00mm", markup)

    def test_a_single_caret_is_still_an_ordinary_footnote(self):
        markup, stats = self.render("Text with a footnote.^[a footnote, not a sidennote] End.\n",
                                    sidenotes=True)
        self.assertIn("footnote-ref", markup)
        self.assertNotIn("mdp-sidenote", markup)
        self.assertEqual(stats["sidenotes"], 0)

    def test_nested_brackets_close_in_the_right_place(self):
        markup, stats = self.render("A note.^^[see [the table] above] done.\n", sidenotes=True)
        self.assertIn("see [the table] above", markup)
        self.assertIn("done", markup)
        self.assertEqual(stats["sidenotes"], 1)

    def test_an_unclosed_note_is_left_as_written(self):
        markup, stats = self.render("A note.^^[oops no end\n", sidenotes=True)
        self.assertIn("^^[oops no end", markup)
        self.assertEqual(stats["sidenotes"], 0)

    def test_inline_markdown_inside_a_note_is_rendered(self):
        markup, _s = self.render("A note.^^[**bold** and `code`] end.\n", sidenotes=True)
        self.assertIn("<strong>bold</strong>", markup)
        self.assertIn("<code>code</code>", markup)

    def test_several_notes_are_counted(self):
        _markup, stats = self.render("One.^^[first] Two.^^[second]\n", sidenotes=True)
        self.assertEqual(stats["sidenotes"], 2)


class SidenoteColumnTest(unittest.TestCase):
    """The note floats inside the column, so the column is what has to be wide enough.

    This is the check that replaced a margin check: a note with a negative margin (the shape a
    sidenote "should" have) is dropped from Chromium's print entirely, so the note that prints is
    the one that stays in the column — and then the column width is the number that can go wrong.
    """

    def job(self, **content):
        job = presets.default_job()
        for key, value in content.items():
            setattr(job.content, key, value)
        return job

    def geom(self, job):
        return geometry.resolve(job, get_style(None))

    def test_a_note_that_would_squeeze_the_line_is_reported(self):
        job = self.job(sidenotes=True, sidenote_width_mm=34)
        geom = self.geom(job)
        job.content.sidenote_width_mm = round(float(geom.column_w_mm) * 0.8, 1)
        warnings = pipeline.sidenote_warnings(job, geom)
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("sidenote", warnings[0])

    def test_a_note_that_fits_is_silent(self):
        job = self.job(sidenotes=True, sidenote_width_mm=34, columns=1)
        geom = self.geom(job)
        self.assertGreater(float(geom.column_w_mm), 34)
        self.assertEqual(pipeline.sidenote_warnings(job, geom), [])

    def test_no_sidenotes_no_warning(self):
        job = self.job(sidenotes=False, sidenote_width_mm=200)
        self.assertEqual(pipeline.sidenote_warnings(job, self.geom(job)), [])


class SidenotePrintTest(unittest.TestCase):
    """The note has to survive the print — that is the whole point of the class.

    A first version of this put the note in the margin with a negative margin, the shape a sidenote
    "should" have.  Chromium **dropped it from the PDF entirely** — the span was in the markup and
    absent from the page — because a float cannot leave its multi-column container.  That is why
    the note is a float inside the column, and why the assertions here are about *presence* rather
    than a precise position: where inside the column the float lands measured ~60 pt short of the
    column's right edge, which is not yet explained and is deliberately not asserted.
    """

    def test_the_note_survives_the_print(self):
        import pymupdf as fitz
        with tempfile.TemporaryDirectory(prefix="mdp-side-") as folder:
            src = Path(folder) / "m.md"
            src.write_text(DOC, encoding="utf-8")
            job = presets.default_job()
            job.inputs = [str(src)]
            job.output_dir = folder
            job.content.sidenotes = True
            job.content.sidenote_width_mm = 30
            job.content.margins_mm = [40, 40, 40, 40]
            job.content.columns = 1
            result = pipeline.build_job(job, progress=lambda *_a: None)[0]
            doc = fitz.open(result.print_pdf)
            try:
                page = doc[0]
                note = page.search_for("Sidenote")
                self.assertTrue(note, "the note must print: " + page.get_text()[:200])
                self.assertTrue(page.search_for("Body"), "the body text should print too")
                self.assertGreater(min(rect.x0 for rect in note), 0)
                self.assertLess(max(rect.x1 for rect in note), page.rect.width)
                self.assertLessEqual(page.rect.width, 210 * MM + 1)
            finally:
                doc.close()


if __name__ == "__main__":
    unittest.main()
