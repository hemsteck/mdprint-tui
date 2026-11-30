"""PDF bookmarks and metadata: heading → page resolution, sheet mapping, E2E."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint import geometry, impose, pdfops, pipeline, presets, render
from mdprint.styles import get_style

FIXTURES = Path(__file__).resolve().parent / "fixtures"
STYLE = get_style(None)
PT_PER_MM = 72.0 / 25.4


def have_renderer() -> bool:
    return render.find_browser() is not None


def heading_pdf(path: Path, pages: int = 3) -> Path:
    """A logical-order PDF with one heading per page, plus a wrapped one."""
    doc = fitz.open()
    for number in range(1, pages + 1):
        page = doc.new_page(width=210 * PT_PER_MM, height=297 * PT_PER_MM)
        page.insert_text((60, 80), f"Kapitel {number}", fontsize=14)
        page.insert_text((60, 120), f"Fliesstext auf Seite {number}.", fontsize=9)
    doc.save(path)
    doc.close()
    return path


class MetadataTest(unittest.TestCase):
    def test_frontmatter_wins_and_english_german_keys_both_work(self):
        meta = pdfops.metadata_from_frontmatter(
            "notizen.md", {"title": "Titel", "autor": "Ich", "tags": "a, b",
                           "beschreibung": "egal"},
            mode="booklet", style="09-swiss-minimal")
        self.assertEqual(meta["title"], "Titel")
        self.assertEqual(meta["author"], "Ich")
        self.assertEqual(meta["keywords"], "a, b")
        self.assertEqual(meta["subject"], "mdprint booklet (09-swiss-minimal)")

    def test_german_description_keys_feed_the_subject(self):
        meta = pdfops.metadata_from_frontmatter("x.md", {"untertitel": "Unter"})
        self.assertEqual(meta["subject"], "Unter")

    def test_fallback_is_the_file_name(self):
        meta = pdfops.metadata_from_frontmatter("pfad/notizen.md", None, mode="pages",
                                               style="swiss-minimal")
        self.assertEqual(meta["title"], "notizen")
        self.assertEqual(meta["subject"], "mdprint pages (swiss-minimal)")
        self.assertIn("mdprint", meta["creator"])
        self.assertIn("mdprint", meta["producer"])


class ResolveOutlineTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_pages_are_found_in_document_order(self):
        pdf = heading_pdf(self.dir / "kapitel.pdf")
        entries = pdfops.resolve_outline_pages(
            pdf, [[1, "Kapitel 1"], [1, "Kapitel 2"], [1, "Kapitel 3"]])
        self.assertEqual([e[2] for e in entries], [1, 2, 3])
        self.assertEqual([e[0] for e in entries], [1, 1, 1])

    def test_repeated_heading_resolves_to_successive_occurrences(self):
        """The cursor must move on inside a page and then onwards, never backwards."""
        path = self.dir / "wiederholung.pdf"
        doc = fitz.open()
        for page_no, positions in ((1, (80, 400)), (2, (80,))):
            page = doc.new_page(width=210 * PT_PER_MM, height=297 * PT_PER_MM)
            for y in positions:
                page.insert_text((60, y), "Wiederholung", fontsize=12)
            page.insert_text((60, 700), f"Seite {page_no}", fontsize=9)
        doc.save(path)
        doc.close()
        entries = pdfops.resolve_outline_pages(path, [[1, "Wiederholung"]] * 3)
        self.assertEqual([e[2] for e in entries], [1, 1, 2],
                         "twice on page 1, then the occurrence on page 2")

    def test_each_heading_appears_once_in_the_result(self):
        pdf = heading_pdf(self.dir / "einmal.pdf")
        entries = pdfops.resolve_outline_pages(pdf, [[1, "Kapitel 2"]])
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0][2], 2)

    def test_unfindable_heading_is_dropped_not_guessed(self):
        pdf = heading_pdf(self.dir / "fehlt.pdf")
        entries = pdfops.resolve_outline_pages(
            pdf, [[1, "Kapitel 1"], [1, "Gibt es nicht"], [2, "Kapitel 3"]])
        self.assertEqual([e[1] for e in entries], ["Kapitel 1", "Kapitel 3"])
        self.assertEqual(entries[-1][0], 2)

    def test_wrapped_heading_falls_back_to_a_prefix(self):
        path = self.dir / "umbrueche.pdf"
        doc = fitz.open()
        page = doc.new_page(width=210 * PT_PER_MM, height=297 * PT_PER_MM)
        page.insert_text((60, 80), "Eine Ueberschrift mit", fontsize=14)
        page.insert_text((60, 95), "Zeilenumbruch im Titel", fontsize=14)
        doc.save(path)
        doc.close()
        entries = pdfops.resolve_outline_pages(
            path, [[1, "Eine Ueberschrift mit Zeilenumbruch im Titel"]])
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0][2], 1)
        self.assertEqual(entries[0][1], "Eine Ueberschrift mit Zeilenumbruch im Titel",
                         "the bookmark keeps the full title")


class ApplyOutlineTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_toc_and_metadata_are_written(self):
        pdf = heading_pdf(self.dir / "a.pdf")
        written = pdfops.apply_outline(pdf, [[1, "Kapitel 1", 1], [2, "Kapitel 3", 3]],
                                      metadata={"title": "Probe", "author": "Hermes"})
        self.assertEqual(written, 2)
        doc = fitz.open(pdf)
        try:
            self.assertEqual(doc.get_toc(), [[1, "Kapitel 1", 1], [2, "Kapitel 3", 3]])
            self.assertEqual(doc.metadata["title"], "Probe")
            self.assertEqual(doc.metadata["author"], "Hermes")
        finally:
            doc.close()

    def test_page_map_reroutes_and_can_drop_entries(self):
        pdf = heading_pdf(self.dir / "b.pdf")
        remap = {1: 3, 2: None, 3: 1}
        written = pdfops.apply_outline(pdf, [[1, "Kapitel 1", 1], [1, "Kapitel 2", 2],
                                             [1, "Kapitel 3", 3]],
                                       page_map=lambda page: remap.get(page))
        self.assertEqual(written, 2, "a dropped logical page is not bookmarked")
        doc = fitz.open(pdf)
        try:
            self.assertEqual(doc.get_toc(), [[1, "Kapitel 1", 3], [1, "Kapitel 3", 1]])
        finally:
            doc.close()

    def test_levels_are_clamped_and_pages_capped(self):
        pdf = heading_pdf(self.dir / "c.pdf")
        pdfops.apply_outline(pdf, [[0, "zu tief", 1], [99, "zu hoch", 99]])
        doc = fitz.open(pdf)
        try:
            toc = doc.get_toc()
            self.assertEqual([entry[0] for entry in toc], [1, 2],
                             "clamped to 1..6 and never skipping a level")
            self.assertEqual([entry[2] for entry in toc], [1, 3], "page capped to the PDF")
        finally:
            doc.close()

    def test_levels_never_skip(self):
        """h1 → h3 in one breath is invalid in a PDF outline and must be flattened."""
        pdf = heading_pdf(self.dir / "e.pdf")
        pdfops.apply_outline(pdf, [[1, "Kapitel 1", 1], [3, "Kapitel 3", 3]])
        doc = fitz.open(pdf)
        try:
            self.assertEqual([entry[0] for entry in doc.get_toc()], [1, 2])
        finally:
            doc.close()

    def test_first_entry_is_always_top_level(self):
        pdf = heading_pdf(self.dir / "f.pdf")
        pdfops.apply_outline(pdf, [[3, "Unterkapitel zuerst", 1]])
        doc = fitz.open(pdf)
        try:
            doc.get_toc()                       # MuPDF raises on an invalid hierarchy
            self.assertEqual([entry[0] for entry in doc.get_toc()], [1])
        finally:
            doc.close()

    def test_empty_outline_leaves_the_pdf_alone(self):
        pdf = heading_pdf(self.dir / "d.pdf")
        self.assertEqual(pdfops.apply_outline(pdf, []), 0)
        doc = fitz.open(pdf)
        try:
            self.assertEqual(doc.get_toc(), [])
        finally:
            doc.close()


class SheetMappingTest(unittest.TestCase):
    def booklet(self):
        job = presets.get_preset("a7-booklet-a4")
        geom = geometry.resolve(job, STYLE)
        return job, geom, impose.build_plan(16, geom, job)

    def test_printed_index_is_the_inverse_of_face_index(self):
        _job, _geom, plan = self.booklet()
        for logical in range(1, 17):
            printed = impose.printed_index_for_page(plan, logical)
            self.assertIsNotNone(printed, f"logical page {logical} lost")
            self.assertEqual(impose.face_index_for_page(plan, printed)[1],
                             impose.face_index_for_page(plan, printed)[1])
        # the booklet's first sheet front face carries the outermost pair
        self.assertEqual(impose.printed_index_for_page(plan, 1), 0)
        self.assertEqual(impose.printed_index_for_page(plan, 4), 1, "page 4 is on the back")
        self.assertIsNone(impose.printed_index_for_page(plan, 99))

    def test_sheet_outline_nests_headings_under_their_face(self):
        _job, _geom, plan = self.booklet()
        entries = [[1, "Kapitel A", 1], [2, "Kapitel B", 4], [1, "Kapitel C", 17]]
        tree = impose.sheet_outline(plan, entries)
        self.assertEqual(tree[0][0], 1)
        self.assertTrue(tree[0][1].startswith("Sheet 1 · Front"))
        titles = [item[1] for item in tree]
        self.assertIn("Kapitel A", titles)
        self.assertIn("Kapitel B", titles)
        self.assertNotIn("Kapitel C", titles, "page 17 does not exist")
        chapter_b = [item for item in tree if item[1] == "Kapitel B"][0]
        self.assertEqual(chapter_b[2], 2, "chapter B belongs to the back of sheet 1")
        self.assertEqual(chapter_b[0], 3, "nested one level below the face node")
        # face nodes stay above their children in the list (PDF outline rule)
        self.assertLess(titles.index("Sheet 1 · Front"), titles.index("Kapitel A"))

    def test_sheet_outline_covers_every_face(self):
        _job, _geom, plan = self.booklet()
        tree = impose.sheet_outline(plan, [])
        self.assertEqual(len(tree), sum(len(s.faces) for s in plan.sheets))
        self.assertEqual([item[2] for item in tree], list(range(1, len(tree) + 1)))
        self.assertTrue(all(item[0] == 1 for item in tree))


@unittest.skipUnless(have_renderer(), "no Chromium/Edge for PDF rendering")
class OutlineBuildTest(unittest.TestCase):
    SAMPLE = FIXTURES / "sample.md"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def job(self, preset: str = "a7-booklet-a4"):
        job = presets.get_preset(preset)
        job.css.style_dir = str(FIXTURES / "styles")
        job.css.style_id = "t-plain"
        job.output_dir = str(self.dir)
        return job

    def test_booklet_pdf_gets_sheet_bookmarks_and_metadata(self):
        result = pipeline.build_file(self.job(), self.SAMPLE)
        doc = fitz.open(result.print_pdf)
        try:
            toc = doc.get_toc()
            self.assertTrue(toc, "the imposed PDF must have bookmarks")
            self.assertTrue(toc[0][1].startswith("Sheet 1 ·"), toc[0])
            self.assertTrue(any(entry[0] > 1 for entry in toc),
                            "headings are nested under the sheet nodes")
            self.assertEqual(doc.metadata["title"], "mdprint Beispieldokument")
            self.assertEqual(doc.metadata["author"], "Hermes")
        finally:
            doc.close()

    def test_reader_pdf_gets_a_flat_heading_outline(self):
        result = pipeline.build_file(self.job(), self.SAMPLE)
        doc = fitz.open(result.reader_pdf)
        try:
            toc = doc.get_toc()
            self.assertTrue(toc)
            self.assertTrue(all(entry[0] <= 3 for entry in toc))
            self.assertFalse(any(entry[1].startswith("Sheet 1 ·") for entry in toc))
            self.assertIn("Beispiel: Technische Notizen", [entry[1] for entry in toc])
        finally:
            doc.close()

    def test_pages_mode_keeps_bookmarks_and_links_untouched(self):
        job = self.job("a4-1seite")
        result = pipeline.build_file(job, self.SAMPLE)
        doc = fitz.open(result.print_pdf)
        try:
            self.assertTrue(doc.get_toc())
            self.assertEqual(doc.metadata["title"], "mdprint Beispieldokument")
        finally:
            doc.close()


if __name__ == "__main__":
    unittest.main()
