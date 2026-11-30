"""Running heads: the tokens, the chapter map, and where the stamped text lands on the page.

A running head is stamped at the PDF stage, not styled in CSS, for one reason: "which chapter is
this page in?" is only answerable once the document has been typeset.  These tests check the
three things that can be wrong about that — the token filling, the page→chapter map, and the
geometry (outer placement mirrors, a footer is at the foot).
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint import pdfops, pipeline, presets  # noqa: E402

LONG = ("# One\n\n" + "Alpha text about the first chapter and its apparatus. " * 400
        + "\n\n## Two\n\n" + "Beta text about the second chapter and its apparatus. " * 400
        + "\n")


class RunningHeadTokenTest(unittest.TestCase):
    def test_every_token_is_filled(self):
        text = pdfops.format_running_head(
            "{title} / {chapter} / {page} of {pages} / {mode} / {style} / {date}",
            title="Doc", chapter="Two", page=7, pages=9, mode="booklet", style="swiss",
            date="2026-01-02")
        self.assertEqual(text, "Doc / Two / 7 of 9 / booklet / swiss / 2026-01-02")

    def test_an_unknown_token_survives_instead_of_vanishing(self):
        self.assertEqual(pdfops.format_running_head("{chapter} {typo}", chapter="One"),
                         "One {typo}")

    def test_an_empty_pattern_tokens_nothing(self):
        self.assertEqual(pdfops.format_running_head("", chapter="One"), "")


class ChapterMapTest(unittest.TestCase):
    """The map is what makes the head say the right thing on every page."""

    OUTLINE = [{"level": 1, "title": "One", "page": 1},
               {"level": 2, "title": "Two", "page": 3},
               {"level": 3, "title": "A subheading", "page": 4}]

    def test_a_chapter_runs_until_the_next_one(self):
        chapters = pdfops.chapters_by_page(self.OUTLINE, pages=6)
        self.assertEqual([chapters[i] for i in (1, 2, 3, 4, 5, 6)],
                         ["One", "One", "Two", "Two", "Two", "Two"])

    def test_a_subheading_does_not_become_the_running_head(self):
        self.assertEqual(pdfops.chapters_by_page(self.OUTLINE, pages=4)[4], "Two")

    def test_the_map_carries_past_the_last_heading(self):
        # the bug this test exists for: filling only up to the last heading left every page
        # after it with an empty chapter ("· 3/4")
        self.assertEqual(pdfops.chapters_by_page([self.OUTLINE[0]], pages=5)[5], "One")

    def test_no_outline_means_no_chapter(self):
        self.assertEqual(pdfops.chapters_by_page([], pages=3)[2], "")


class StampedHeadTest(unittest.TestCase):
    """One real build: the head has to be on the page, in the right place."""

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="mdp-heads-"))
        cls.src = cls.dir / "m.md"
        cls.src.write_text(LONG, encoding="utf-8")

    def build(self, **sheet):
        job = presets.default_job()
        job.inputs = [str(self.src)]
        job.output_dir = str(self.dir)
        for key, value in sheet.items():
            setattr(job.sheet, key, value)
        return pipeline.build_job(job, progress=lambda *_a: None)[0].print_pdf

    @staticmethod
    def edge_line(pdf, where="top"):
        """The text of the outermost line on each page, with its left edge."""
        import pymupdf as fitz
        doc = fitz.open(pdf)
        try:
            rows = []
            for page in doc:
                words = page.get_text("words")
                if not words:
                    rows.append((None, ""))
                    continue
                edge = min(w[1] for w in words) if where == "top" else max(w[3] for w in words)
                line = [w for w in words if abs(w[1] - edge) < 3] if where == "top" \
                    else [w for w in words if abs(w[3] - edge) < 3]
                rows.append((round(min(w[0] for w in line), 1),
                             " ".join(w[4] for w in sorted(line, key=lambda w: w[0]))))
            return rows
        finally:
            doc.close()

    def test_the_head_names_the_chapter_and_mirrors_on_facing_pages(self):
        rows = self.edge_line(self.build(running_head="{chapter} · {page}/{pages}",
                                         running_head_position="header-outer"))
        heads = [text for _x, text in rows]
        self.assertTrue(heads[0].startswith("One ·"), heads)
        self.assertTrue(any(text.startswith("Two ·") for text in heads), heads)
        # a chapter runs to the end of the document, so no page may lose it
        self.assertFalse([t for t in heads if t.startswith("·")], heads)
        lefts = [x for x, _t in rows]
        self.assertGreater(max(lefts), 500, "odd pages put the head on the outer right")
        self.assertLess(min(lefts), 40, "even pages put it on the outer left")

    def test_the_page_numbers_in_the_head_follow_the_offset(self):
        rows = self.edge_line(self.build(running_head="{page}", running_head_position="header-center",
                                         page_offset=5))
        self.assertEqual(rows[0][1], "5")

    def test_a_footer_goes_to_the_foot(self):
        rows = self.edge_line(self.build(running_head="{title}",
                                         running_head_position="footer-center"),
                              where="bottom")
        # the footer band holds the page number and the head together, which is what a footer
        # is for; the title is the file stem, since the test document has no front matter
        self.assertIn(self.src.stem, rows[0][1])

    def test_off_by_default(self):
        rows = self.edge_line(self.build())
        self.assertTrue(rows[0][1].startswith("Alpha"), rows[0][1][:40])

    def test_a_head_can_be_turned_off_again_by_position(self):
        rows = self.edge_line(self.build(running_head="{chapter}",
                                         running_head_position="off"))
        self.assertTrue(rows[0][1].startswith("Alpha"), rows[0][1][:40])


if __name__ == "__main__":
    unittest.main()
