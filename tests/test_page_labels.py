"""PDF page labels: front matter i, ii, iii, and a body that restarts at 1.

mdprint stamped no ``/PageLabels`` at all, so every reader — and every page number a reader
cites — counted from the physical page.  These tests build real PDFs and read the labels back
out of the *finished* file (PyMuPDF's ``Document.get_page_labels()``), because a text-level
test cannot see a number tree, and the running-head token has to agree with it.

The setting is ``sheet.page_labels`` and it is ``off`` by default, so no existing job's output
changes; the golden-PDF suite is the guard for that.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pymupdf as fitz  # noqa: E402

from mdprint import pdfops, pipeline, presets, spec  # noqa: E402

#: A title block, three front-matter pages (each forced onto its own page with a
#: ```pagebreak fence) and a two-chapter body.  The chapter headings have to be the *first*
#: h1s, so the body boundary is unambiguous.
WITH_FRONTMATTER = (
    "---\ntitle: Field Notes\nauthor: Ada Byron\ndate: 2026-12-01\n---\n\n"
    "```pagebreak\n```\n\n"
    "A preface paragraph on the second front-matter page, before any chapter heading.\n\n"
    "```pagebreak\n```\n\n"
    "```pagebreak\n```\n\n"
    "# Alpha\n\nAlpha opens the body with a line of prose for the first chapter.\n\n"
    "# Beta\n\nBeta continues the body with a line of prose for the second chapter.\n"
)

#: No front matter at all: the body's first chapter is on page 1.
NO_FRONTMATTER = (
    "# Alpha\n\nAlpha opens the body on the very first page, with no front matter.\n"
    "\n# Beta\n\nBeta continues the body on a later page.\n"
)


class RomanNumeralTest(unittest.TestCase):
    def test_the_first_pages_read_i_ii_iii(self):
        self.assertEqual([pdfops.roman_numeral(n) for n in range(1, 6)],
                         ["i", "ii", "iii", "iv", "v"])

    def test_longer_front_matter_still_reads(self):
        self.assertEqual(pdfops.roman_numeral(9), "ix")
        self.assertEqual(pdfops.roman_numeral(14), "xiv")
        self.assertEqual(pdfops.roman_numeral(40), "xl")
        self.assertEqual(pdfops.roman_numeral(0), "i", "a nonsense page still reads i")


class BodyBoundaryTest(unittest.TestCase):
    """The body starts at the first chapter heading the TOC machinery resolves."""

    def test_the_first_h1_is_the_boundary(self):
        outline = [{"level": 2, "title": "Pre", "page": 2},
                   {"level": 1, "title": "One", "page": 4},
                   {"level": 1, "title": "Two", "page": 9}]
        self.assertEqual(pdfops.frontmatter_body_start(outline), 4)

    def test_a_body_already_on_page_one_has_no_front_matter(self):
        self.assertIsNone(
            pdfops.frontmatter_body_start([{"level": 1, "title": "One", "page": 1}]))

    def test_no_headings_is_no_boundary(self):
        self.assertIsNone(pdfops.frontmatter_body_start([]))
        self.assertIsNone(pdfops.frontmatter_body_start(None))

    def test_a_book_written_in_h2_falls_back_to_its_first_heading(self):
        self.assertEqual(pdfops.frontmatter_body_start([[2, "One", 3], [2, "Two", 7]]), 3)


class PageLabelPdfTest(unittest.TestCase):
    """Read the labels back from the finished PDF — the number tree, not the plan."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="mdp-labels-"))

    def build(self, name: str, source: str, **sheet):
        src = self.dir / f"{name}.md"
        src.write_text(source, encoding="utf-8")
        job = presets.default_job()
        job.inputs = [str(src)]
        job.output_dir = str(self.dir / name)      # a fresh output dir: no build delta
        for key, value in sheet.items():
            setattr(job.sheet, key, value)
        result = pipeline.build_job(job, progress=lambda *_a: None)[0]
        self.assertTrue(result.print_pdf, f"{name}: build produced no PDF ({result.warnings})")
        return result

    @staticmethod
    def labels(path: str) -> list:
        doc = fitz.open(path)
        try:
            return doc.get_page_labels()
        finally:
            doc.close()

    @staticmethod
    def header(path: str, page_index: int) -> str:
        """The text of the topmost line on a logical page (the running head)."""
        doc = fitz.open(path)
        try:
            words = doc[page_index].get_text("words")
        finally:
            doc.close()
        top = min((w[1] for w in words), default=None)
        line = [w for w in words if top is not None and abs(w[1] - top) < 3]
        return " ".join(w[4] for w in sorted(line, key=lambda w: w[0]))

    @staticmethod
    def page_labels_from_tree(ranges: list, count: int) -> list:
        """Expand /PageLabels ranges into one label per page, the way a reader reads them.

        A small independent reading of the number tree: each range starts at ``startpage``
        (0-based) and numbers from ``firstpagenum`` in the given style (``D`` = decimal,
        ``r`` = lowercase roman, ``""`` = the prefix alone).
        """
        def number(n: int, style: str) -> str:
            if style == "D":
                return str(n)
            if style == "r":
                return pdfops.roman_numeral(n)
            return ""

        out = []
        for index in range(count):
            start, first, style = 0, 1, ""
            for row in ranges:
                if row["startpage"] <= index:
                    start = row["startpage"]
                    first = row.get("firstpagenum", 1)
                    style = row.get("style", "")
            out.append(number(index - start + first, style))
        return out

    # ------------------------------------------------------------------ the label tree
    def test_front_matter_is_roman_and_the_body_restarts_at_one(self):
        result = self.build("fm", WITH_FRONTMATTER, page_labels="frontmatter", page_numbers="off")
        # the /PageLabels number tree, read straight from the finished PDF
        labels = self.labels(result.print_pdf)
        self.assertEqual(
            labels,
            [{"startpage": 0, "prefix": "", "firstpagenum": 1, "style": "r"},
             {"startpage": 3, "prefix": "", "firstpagenum": 1, "style": "D"}],
            "the finished PDF does not carry the front-matter/body label split")
        # three front-matter pages (i, ii, iii) then the body from 1
        self.assertEqual(self.page_labels_from_tree(labels, count=4), ["i", "ii", "iii", "1"])

    def test_the_label_tree_is_really_in_the_file(self):
        result = self.build("fm2", WITH_FRONTMATTER, page_labels="frontmatter")
        self.assertIn(b"/PageLabels", Path(result.print_pdf).read_bytes(),
                      "no /PageLabels in the finished file — the labels never reached the PDF")

    # ------------------------------------------------------------------ the running head
    def test_the_running_head_on_a_front_matter_page_shows_the_roman_label(self):
        result = self.build("head", WITH_FRONTMATTER, page_labels="frontmatter",
                            running_head="{page}", running_head_position="header-center",
                            page_numbers="off")
        self.assertEqual(self.header(result.print_pdf, 0), "i")
        self.assertEqual(self.header(result.print_pdf, 1), "ii")
        # the first body page restarts at 1, not at the physical page 4
        self.assertEqual(self.header(result.print_pdf, 3), "1")

    def test_off_leaves_the_running_head_physical(self):
        """`{page}` is the physical number unless labels are on — the pre-existing behaviour."""
        result = self.build("headoff", WITH_FRONTMATTER,
                            running_head="{page}", running_head_position="header-center",
                            page_numbers="off")
        self.assertEqual(self.header(result.print_pdf, 0), "1")
        self.assertEqual(self.header(result.print_pdf, 3), "4")

    # ------------------------------------------------------------------ the honest failure
    def test_no_front_matter_means_no_labels_and_a_warning(self):
        result = self.build("none", NO_FRONTMATTER, page_labels="frontmatter")
        self.assertEqual(self.labels(result.print_pdf), [],
                         "a document with no front matter must not be labelled")
        self.assertNotIn(b"/PageLabels", Path(result.print_pdf).read_bytes())
        self.assertTrue(
            any("page labels" in w and "nothing was labelled" in w for w in result.warnings),
            f"the build did not say the labels were skipped: {result.warnings}")

    def test_a_blank_cover_is_left_unnumbered(self):
        """A cover is inserted after the tree is written; it must stay blank, not shift it."""
        result = self.build("cover", WITH_FRONTMATTER, page_labels="frontmatter",
                            cover_page=True)
        labels = self.labels(result.print_pdf)
        self.assertEqual(
            labels,
            # PyMuPDF omits the style key when it is empty (an unnumbered range)
            [{"startpage": 0, "prefix": "", "firstpagenum": 1},
             {"startpage": 1, "prefix": "", "firstpagenum": 1, "style": "r"},
             {"startpage": 4, "prefix": "", "firstpagenum": 1, "style": "D"}],
            "the cover shifted the label tree instead of being left unnumbered")
        # cover unnumbered, then i, ii, iii, then the body at 1
        self.assertEqual(self.page_labels_from_tree(labels, count=5),
                         ["", "i", "ii", "iii", "1"])

    # ------------------------------------------------------------------ the default is off
    def test_off_is_the_default_and_writes_no_labels(self):
        result = self.build("off", WITH_FRONTMATTER)     # no page_labels set at all
        self.assertEqual(self.labels(result.print_pdf), [])
        self.assertNotIn(b"/PageLabels", Path(result.print_pdf).read_bytes())

    def test_the_spec_default_is_off(self):
        self.assertEqual(spec.SheetSpec().page_labels, "off")
        self.assertIn("frontmatter", spec.PAGE_LABELS)

    def test_the_build_reports_a_bad_value(self):
        job = presets.default_job()
        job.sheet.page_labels = "nonsense"
        with self.assertRaises(ValueError):
            job.validate()


if __name__ == "__main__":
    unittest.main()
