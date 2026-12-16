"""Bleed and crop marks: the sheet grows, the trimmed page does not.

Everything here is measured on a real PDF rather than inferred from the settings: the media
box must be paper plus twice the bleed, the trim box must still be the paper, the printed
content must land on the trim exactly as it did without a bleed, and the mark paths must be
new, countable, and — asserted, not eyeballed — never intersect the trim rectangle.

A job that leaves both settings alone must produce exactly the sheet it produced before they
existed, which is why the default case checks the boxes *and* the path count.
"""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pymupdf as fitz  # noqa: E402

from mdprint import geometry, impose, marks, pipeline, presets  # noqa: E402
from mdprint import render as render_mod  # noqa: E402  (the local `render` helper shadows it)
from mdprint.paper import PT_PER_MM  # noqa: E402
from mdprint.spec import CROP_MARKS, Job, SheetSpec  # noqa: E402
from mdprint.styles import get_style  # noqa: E402

PAPER = "a7-booklet-a4"          # A4 landscape, 16 pages per sheet, guides=fold
PAGES = 16


def job_for(preset: str = PAPER, **sheet):
    job = presets.get_preset(preset)
    job.inputs = []
    for key, value in sheet.items():
        setattr(job.sheet, key, value)
    job.validate()
    return job


def source_pdf(path: Path, geom, pages: int = PAGES, link: bool = False) -> Path:
    """A synthetic logical document: page N carries PAGE<N> at 10 mm / 10 mm."""
    doc = fitz.open()
    for number in range(1, pages + 1):
        page = doc.new_page(width=geom.page_w_mm * PT_PER_MM,
                            height=geom.page_h_mm * PT_PER_MM)
        page.insert_text((10 * PT_PER_MM, 10 * PT_PER_MM), f"PAGE{number}", fontsize=6)
        if link:
            page.insert_link({"kind": fitz.LINK_URI, "uri": f"https://example.com/{number}",
                              "from": fitz.Rect(8 * PT_PER_MM, 6 * PT_PER_MM,
                                                30 * PT_PER_MM, 14 * PT_PER_MM)})
    doc.save(path)
    doc.close()
    return path


def render(out: Path, preset: str = PAPER, pages: int = PAGES, link: bool = False, **sheet):
    job = job_for(preset, **sheet)
    geom = geometry.resolve(job, get_style(job.css.style_id or None))
    plan = impose.build_plan(pages, geom, job)
    src = source_pdf(out.with_suffix(".src.pdf"), geom, pages=pages, link=link)
    impose.render_plan(plan, src, out, job)
    return job, geom, out


def word(pdf: Path, needle: str, page_index: int = 0):
    doc = fitz.open(str(pdf))
    try:
        for found in doc[page_index].get_text("words"):
            if found[4] == needle:
                return found
    finally:
        doc.close()
    return None


def hits(rect, trim) -> bool:
    """Does a drawing rectangle reach into ``trim``?

    A straight line's bounding box has zero height or width, and PyMuPDF's ``Rect.intersects``
    answers False for any empty rectangle — so a mark drawn *inside* the paper would slip
    through a naive check.  Inflating by a hair makes a degenerate path testable.
    """
    return fitz.Rect(rect.x0 - 0.01, rect.y0 - 0.01,
                     rect.x1 + 0.01, rect.y1 + 0.01).intersects(trim)


class DefaultsTest(unittest.TestCase):
    def test_both_settings_are_off_by_default(self):
        sheet = SheetSpec()
        self.assertEqual(sheet.bleed_mm, 0.0)
        self.assertEqual(sheet.crop_marks, "off")
        self.assertEqual(job_for().sheet.bleed_mm, 0.0)
        self.assertEqual(job_for().sheet.crop_marks, "off")

    def test_the_crop_mark_styles_are_a_public_tuple(self):
        self.assertEqual(CROP_MARKS, ("off", "corner", "full"))
        self.assertEqual(marks.margin_mm(0.0, "off"), 0.0)

    def test_a_default_job_adds_no_pdf_boxes_and_no_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            job, geom, pdf = render(Path(tmp) / "plain.pdf")
            doc = fitz.open(str(pdf))
            try:
                page = doc[0]
                paper_w, paper_h = geom.sheet_w_mm * PT_PER_MM, geom.sheet_h_mm * PT_PER_MM
                self.assertAlmostEqual(page.mediabox.width, paper_w, places=2)
                self.assertAlmostEqual(page.mediabox.height, paper_h, places=2)
                self.assertEqual(page.trimbox, page.mediabox)
                self.assertEqual(page.cropbox, page.mediabox)
                # the boxes are not merely equal — nothing was written at all
                self.assertEqual(doc.xref_get_key(page.xref, "TrimBox"), ("null", "null"))
                self.assertEqual(doc.xref_get_key(page.xref, "BleedBox"), ("null", "null"))
                self.assertEqual(len(page.get_drawings()), 6, "only the fold/cut guides")
            finally:
                doc.close()


class ValidationTest(unittest.TestCase):
    def test_bleed_accepts_its_range(self):
        for value in (0.0, 3.0, 10.0):
            with self.subTest(value=value):
                job_for(bleed_mm=value)

    def test_bleed_outside_the_range_is_refused(self):
        for value in (-0.1, 10.5):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    job_for(bleed_mm=value)

    def test_an_unknown_crop_mark_style_is_refused(self):
        with self.assertRaises(ValueError):
            job_for(crop_marks="bleed")
        for style in CROP_MARKS:
            with self.subTest(style=style):
                job_for(crop_marks=style)

    def test_the_renderer_refuses_an_unknown_style_as_well(self):
        """`render_plan` can be called without `job.validate()`: the rule holds there too."""
        with self.assertRaises(ValueError):
            marks.margin_mm(3.0, "brutal")
        with self.assertRaises(ValueError):
            marks.mark_segments(fitz.Rect(0, 0, 10, 10), "brutal", 1.0, 2.0)

    def test_a_spec_loads_with_the_defaults_from_json(self):
        job = Job.from_dict({"mode": "booklet", "sheet": {"paper": "A4"}})
        self.assertEqual(job.sheet.bleed_mm, 0.0)
        self.assertEqual(job.sheet.crop_marks, "off")


class MarkGeometryTest(unittest.TestCase):
    trim = fitz.Rect(0, 0, 400, 600)
    gap, arm = 3.0, 5.0

    def test_corner_is_four_l_marks_and_full_adds_four_ticks(self):
        self.assertEqual(len(marks.mark_segments(self.trim, "corner", self.gap, self.arm)), 8)
        self.assertEqual(len(marks.mark_segments(self.trim, "full", self.gap, self.arm)), 12)
        self.assertEqual(marks.mark_segments(self.trim, "off", self.gap, self.arm), [])

    def test_no_mark_touches_the_trimmed_page(self):
        for style in ("corner", "full"):
            for start, end in marks.mark_segments(self.trim, style, self.gap, self.arm):
                with self.subTest(style=style, start=start, end=end):
                    segment = fitz.Rect(start, end)
                    self.assertFalse(hits(segment, self.trim),
                                     f"{style} mark {segment} reaches into the trim box")

    def test_the_check_would_notice_a_mark_inside_the_page(self):
        """Guard on the guard: a degenerate line inside the trim must read as a hit."""
        self.assertTrue(hits(fitz.Rect(10, 20, 60, 20), self.trim))
        self.assertTrue(hits(fitz.Rect(50, 10, 50, 90), self.trim))
        self.assertFalse(hits(fitz.Rect(10, -8, 60, -8), self.trim))

    def test_every_mark_stays_inside_the_margin(self):
        outer = fitz.Rect(self.trim.x0 - self.gap - self.arm, self.trim.y0 - self.gap - self.arm,
                          self.trim.x1 + self.gap + self.arm, self.trim.y1 + self.gap + self.arm)
        for start, end in marks.mark_segments(self.trim, "full", self.gap, self.arm):
            for point in (start, end):
                with self.subTest(point=point):
                    self.assertTrue(outer.x0 <= point.x <= outer.x1
                                    and outer.y0 <= point.y <= outer.y1,
                                    f"{point} is outside the mark margin {outer}")


class BleedRenderTest(unittest.TestCase):
    """One render per setting, measured back from the file."""

    bleed = 3.0
    bleed_pt = bleed * PT_PER_MM

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.job, cls.geom, cls.plain = render(root / "plain.pdf")
        cls.bleed_pdf = render(root / "bleed.pdf", bleed_mm=cls.bleed)[2]
        cls.corner_pdf = render(root / "corner.pdf", bleed_mm=cls.bleed,
                                crop_marks="corner")[2]
        cls.full_pdf = render(root / "full.pdf", bleed_mm=cls.bleed,
                              crop_marks="full")[2]
        cls.full_no_bleed = render(root / "full_no_bleed.pdf", crop_marks="full")[2]
        cls.bleed_only = render(root / "bleed_only.pdf", bleed_mm=cls.bleed)[2]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def open(self, path: Path):
        return fitz.open(str(path))

    def test_media_box_is_paper_plus_two_bleeds(self):
        doc = self.open(self.full_pdf)
        try:
            page = doc[0]
            paper_w = self.geom.sheet_w_mm * PT_PER_MM
            paper_h = self.geom.sheet_h_mm * PT_PER_MM
            self.assertAlmostEqual(page.mediabox.width, paper_w + 2 * self.bleed_pt, places=2)
            self.assertAlmostEqual(page.mediabox.height, paper_h + 2 * self.bleed_pt, places=2)
            self.assertEqual((page.mediabox.x0, page.mediabox.y0), (0.0, 0.0))
        finally:
            doc.close()

    def test_trim_box_is_still_the_requested_paper(self):
        doc = self.open(self.full_pdf)
        try:
            for index in range(doc.page_count):
                page = doc[index]
                with self.subTest(page=index):
                    self.assertAlmostEqual(page.trimbox.width,
                                           self.geom.sheet_w_mm * PT_PER_MM, places=2)
                    self.assertAlmostEqual(page.trimbox.height,
                                           self.geom.sheet_h_mm * PT_PER_MM, places=2)
                    self.assertAlmostEqual(page.trimbox.x0, self.bleed_pt, places=2)
                    self.assertAlmostEqual(page.trimbox.y0, self.bleed_pt, places=2)
                    # the trimmed page sits centred in the grown sheet
                    self.assertAlmostEqual(page.mediabox.width - page.trimbox.x1,
                                           self.bleed_pt, places=2)
        finally:
            doc.close()

    def test_bleed_box_is_the_trim_plus_the_bleed(self):
        doc = self.open(self.full_pdf)
        try:
            page = doc[0]
            self.assertAlmostEqual(page.bleedbox.width,
                                   page.trimbox.width + 2 * self.bleed_pt, places=2)
            self.assertAlmostEqual(page.bleedbox.height,
                                   page.trimbox.height + 2 * self.bleed_pt, places=2)
        finally:
            doc.close()

    def test_the_printed_page_still_lands_on_the_trim(self):
        """Content moves out with the media box, so it sits on the trim as before."""
        for needle, page_index in (("PAGE16", 0), ("PAGE2", 1)):
            with self.subTest(needle=needle):
                before = word(self.plain, needle, page_index)
                after = word(self.full_pdf, needle, page_index)
                self.assertIsNotNone(before)
                self.assertIsNotNone(after)
                self.assertAlmostEqual(after[0] - before[0], self.bleed_pt, delta=0.02)
                self.assertAlmostEqual(after[1] - before[1], self.bleed_pt, delta=0.02)

    def test_the_drawing_count_rises_by_the_number_of_marks(self):
        def paths(path):
            doc = self.open(path)
            try:
                return len(doc[0].get_drawings())
            finally:
                doc.close()

        plain = paths(self.plain)
        corner, full = paths(self.corner_pdf), paths(self.full_pdf)
        self.assertEqual(corner, plain + 8,
                         f"corner marks: {plain} paths without, {corner} with")
        self.assertEqual(full, plain + 12,
                         f"full marks: {plain} paths without, {full} with")
        self.assertEqual(paths(self.bleed_only), plain,
                         "a bleed alone draws nothing extra")

    def test_no_mark_path_intersects_the_trim(self):
        for path, count in ((self.corner_pdf, 8), (self.full_pdf, 12),
                            (self.full_no_bleed, 12)):
            doc = self.open(path)
            try:
                page = doc[0]
                trim = page.trimbox
                drawings = page.get_drawings()
                added = drawings[-count:]
                with self.subTest(pdf=path.name):
                    self.assertEqual(len(added), count)
                    for item in added:
                        self.assertFalse(hits(item["rect"], trim),
                                         f"{path.name}: mark {item['rect']} hits the trim {trim}")
            finally:
                doc.close()

    def test_no_new_path_lands_inside_the_trim(self):
        """The count of paths that reach into the page is the same with and without marks."""
        def inside(pdf) -> int:
            doc = self.open(pdf)
            try:
                page = doc[0]
                trim = page.trimbox
                return sum(1 for item in page.get_drawings() if hits(item["rect"], trim))
            finally:
                doc.close()

        plain = inside(self.plain)
        self.assertEqual(inside(self.corner_pdf), plain, "corner marks add no path inside")
        self.assertEqual(inside(self.full_pdf), plain, "full marks add no path inside")
        self.assertEqual(inside(self.full_no_bleed), plain, "and not without a bleed either")

    def test_marks_alone_grow_the_sheet_enough_to_hold_them(self):
        doc = self.open(self.full_no_bleed)
        try:
            page = doc[0]
            self.assertAlmostEqual(page.mediabox.width,
                                   self.geom.sheet_w_mm * PT_PER_MM
                                   + 2 * marks.MARK_MIN_MM * PT_PER_MM, places=2)
            self.assertAlmostEqual(page.trimbox.width,
                                   self.geom.sheet_w_mm * PT_PER_MM, places=2)
            self.assertAlmostEqual(page.bleedbox.width, page.trimbox.width, places=2)
        finally:
            doc.close()

    def test_a_bleed_alone_does_not_move_the_trim(self):
        doc = self.open(self.bleed_pdf)
        try:
            self.assertAlmostEqual(doc[0].trimbox.width,
                                   self.geom.sheet_w_mm * PT_PER_MM, places=2)
            self.assertEqual(len(doc[0].get_drawings()), 6)
        finally:
            doc.close()


class LinkFollowsTheBleedTest(unittest.TestCase):
    """A link is an annotation: its rectangle must be translated with the content."""

    def test_the_link_rectangle_moves_with_its_text(self):
        bleed = 3.0
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plain = render(root / "plain.pdf", "nup-4-handout", pages=4, link=True)[2]
            bled = render(root / "bled.pdf", "nup-4-handout", pages=4, link=True,
                          bleed_mm=bleed)[2]

            def first_link(path):
                doc = fitz.open(str(path))
                try:
                    links = doc[0].get_links()
                    self.assertTrue(links)
                    return links[0]["from"]
                finally:
                    doc.close()

            before, after = first_link(plain), first_link(bled)
            self.assertAlmostEqual(after.x0 - before.x0, bleed * PT_PER_MM, delta=0.05)
            self.assertAlmostEqual(after.y0 - before.y0, bleed * PT_PER_MM, delta=0.05)
            # and it still frames the word it belongs to
            found = word(bled, "PAGE1")
            self.assertIsNotNone(found)
            self.assertLess(after.x0, found[0])
            self.assertGreater(after.x1, found[0])


class EdgeCaseTest(unittest.TestCase):
    """The paths that have no content to move, or a rotation on top of the boxes."""

    def test_a_blank_face_still_grows_and_carries_its_marks(self):
        # a 2-page booklet: one sheet, and a face with nothing placed on it
        with tempfile.TemporaryDirectory() as tmp:
            job, geom, pdf = render(Path(tmp) / "tiny.pdf", "a5-booklet-a4", pages=2,
                                    bleed_mm=3.0, crop_marks="full")
            doc = fitz.open(str(pdf))
            try:
                self.assertEqual(doc.page_count, 2)
                paper = geom.sheet_w_mm * PT_PER_MM
                for page in doc:
                    self.assertAlmostEqual(page.mediabox.width, paper + 6 * PT_PER_MM, places=2)
                    self.assertAlmostEqual(page.trimbox.width, paper, places=2)
                    outside = [d for d in page.get_drawings()
                               if not hits(d["rect"], page.trimbox)]
                    self.assertEqual(len(outside), 12, "the marks are drawn on a blank face too")
            finally:
                doc.close()

    def test_a_half_turned_back_face_keeps_its_boxes(self):
        # nup on the long edge: odd pages carry /Rotate 180
        with tempfile.TemporaryDirectory() as tmp:
            job, geom, pdf = render(Path(tmp) / "nup.pdf", "nup-4-handout", pages=8,
                                    bleed_mm=3.0, crop_marks="full", flip="long",
                                    duplex=True)
            doc = fitz.open(str(pdf))
            try:
                paper = geom.sheet_w_mm * PT_PER_MM
                self.assertEqual({page.rotation for page in doc}, {0, 180})
                for page in doc:
                    self.assertAlmostEqual(page.mediabox.width, paper + 6 * PT_PER_MM, places=2)
                    self.assertAlmostEqual(page.trimbox.width, paper, places=2)
            finally:
                doc.close()


def render_ok() -> bool:
    """Is there a Chromium/Edge for a real end-to-end build?"""
    return render_mod.find_browser() is not None


@unittest.skipUnless(render_ok(), "no Chromium/Edge for PDF rendering")
class PagesModeBleedTest(unittest.TestCase):
    """`pages` mode copies the logical PDF — a bleed must send it through the imposition.

    The copy is the fast path that keeps the links, and it is only correct while the sheet is
    not grown.  Before this class existed a pages-mode job with a bleed produced a file
    *identical* to the same job without one: an unbled sheet, with no warning.
    """

    SAMPLE = ROOT / "tests" / "fixtures" / "sample.md"
    bleed = 3.0
    bleed_pt = bleed * PT_PER_MM

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.plain = cls.build(root / "plain", 0.0, "off")
        cls.bled = cls.build(root / "bled", cls.bleed, "full")
        # the paper the plan imposes on — the plain copy can sit a fraction of a point off it
        # when the browser rounds the A4 page, which is why it is measured from geometry
        cls.geom = geometry.resolve(presets.get_preset("a4-1seite"), get_style(None))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def build(cls, outdir: Path, bleed: float, crop: str) -> Path:
        job = presets.get_preset("a4-1seite")
        job.inputs = [str(cls.SAMPLE)]
        job.output_dir = str(outdir)
        job.sheet.bleed_mm = bleed
        job.sheet.crop_marks = crop
        result = pipeline.build_file(job, cls.SAMPLE, style=get_style(None),
                                     emit_extras=False, base="pages-mode")
        return Path(result.print_pdf)

    @staticmethod
    def boxes(pdf: Path) -> dict:
        doc = fitz.open(str(pdf))
        try:
            page = doc[0]
            return {"media": page.mediabox, "trim": page.trimbox,
                    "trim_box": doc.xref_get_key(page.xref, "TrimBox")[0],
                    "pages": doc.page_count}
        finally:
            doc.close()

    @staticmethod
    def digest(pdf: Path) -> str:
        """Page boxes, text and path count: the silent copy would give the same digest."""
        doc = fitz.open(str(pdf))
        h = hashlib.sha256()
        try:
            for page in doc:
                h.update(repr((tuple(round(v, 2) for v in page.mediabox),
                               tuple(round(v, 2) for v in page.trimbox))).encode())
                h.update(page.get_text("text").encode("utf-8"))
                h.update(repr(len(page.get_drawings())).encode())
        finally:
            doc.close()
        return h.hexdigest()

    @staticmethod
    def toc(pdf: Path) -> list:
        doc = fitz.open(str(pdf))
        try:
            return doc.get_toc()
        finally:
            doc.close()

    def test_the_bled_sheet_is_the_paper_plus_two_bleeds(self):
        bled = self.boxes(self.bled)
        paper_w = self.geom.sheet_w_mm * PT_PER_MM
        paper_h = self.geom.sheet_h_mm * PT_PER_MM
        self.assertAlmostEqual(bled["media"].width, paper_w + 2 * self.bleed_pt, places=2)
        self.assertAlmostEqual(bled["media"].height, paper_h + 2 * self.bleed_pt, places=2)
        self.assertEqual((bled["media"].x0, bled["media"].y0), (0.0, 0.0))
        plain = self.boxes(self.plain)
        # the copy the fast path writes is that same paper (within the renderer's rounding)
        self.assertAlmostEqual(plain["media"].width, paper_w, delta=0.5)
        self.assertAlmostEqual(plain["media"].height, paper_h, delta=0.5)

    def test_the_trim_box_is_the_paper_at_the_bleed_offset(self):
        bled = self.boxes(self.bled)
        self.assertAlmostEqual(bled["trim"].width, self.geom.sheet_w_mm * PT_PER_MM, places=2)
        self.assertAlmostEqual(bled["trim"].height, self.geom.sheet_h_mm * PT_PER_MM, places=2)
        self.assertAlmostEqual(bled["trim"].x0, self.bleed_pt, places=2)
        self.assertAlmostEqual(bled["trim"].y0, self.bleed_pt, places=2)
        self.assertAlmostEqual(bled["media"].width - bled["trim"].x1,
                               self.bleed_pt, places=2)

    def test_a_default_pages_job_has_no_bleed_inset(self):
        plain = self.boxes(self.plain)
        # Some engines already write an explicit TrimBox for an unbled page.
        for trimmed, media in zip(plain["trim"], plain["media"]):
            self.assertAlmostEqual(trimmed, media, places=2)

    def test_the_bled_build_is_not_the_unbled_copy(self):
        """Guard on the guard: a regression to the fast path yields the same document."""
        self.assertNotEqual(self.digest(self.plain), self.digest(self.bled))
        self.assertEqual(self.boxes(self.plain)["pages"], self.boxes(self.bled)["pages"])

    def test_only_the_bled_build_goes_through_the_imposition(self):
        """The copy keeps chapter bookmarks flat; an imposed sheet nests them under its face."""
        plain, bled = self.toc(self.plain), self.toc(self.bled)
        self.assertTrue(plain and bled)
        self.assertFalse(any("Sheet" in entry[1] for entry in plain),
                         [entry[1] for entry in plain])
        self.assertTrue(any("Sheet" in entry[1] for entry in bled),
                        [entry[1] for entry in bled])


if __name__ == "__main__":
    unittest.main()
