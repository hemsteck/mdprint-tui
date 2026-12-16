"""Labels/cards mode: the same page in every cell, as many times as asked.

A label sheet is not an imposition of a document — it is one *card* repeated across a bought grid
(3 x 7 on A4), so the number that decides the sheet count is how many labels were asked for, not
how many pages the document has.  These tests hold both halves: the plan's arithmetic and the
printed PDF.
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint import geometry, impose, pipeline, presets, spec  # noqa: E402
from mdprint.styles import get_style  # noqa: E402

DOC = """# A card

Name: Ada Lovelace
Role: mathematician
"""


def make_job(**sheet):
    job = presets.default_job()
    job.mode = "labels"
    job.sheet.pages_per_sheet = sheet.pop("pages_per_sheet", 21)
    for key, value in sheet.items():
        setattr(job.sheet, key, value)
    return job


def plan_for(job, pages=1):
    style = get_style(None)
    return impose.build_plan(pages, geometry.resolve(job, style), job), style


class LabelPlanTest(unittest.TestCase):
    def test_the_mode_and_its_aliases_are_known(self):
        self.assertIn("labels", spec.MODES)
        self.assertEqual(spec.MODE_ALIASES.get("cards"), "labels")
        self.assertEqual(spec.MODE_ALIASES.get("badges"), "labels")

    def test_seventy_labels_are_four_sheets_of_twenty_one(self):
        job = make_job(label_count=70)
        plan, _style = plan_for(job)
        self.assertEqual(plan.mode, "labels")
        self.assertEqual(plan.page_count, 70)
        self.assertEqual(plan.padded, 84)              # rounded up to whole sheets
        self.assertEqual(len(plan.sheets), 4)
        self.assertEqual(plan.per_sheet, 21)

    def test_every_cell_holds_the_same_page(self):
        job = make_job(label_count=70)
        plan, _style = plan_for(job)
        for sheet in plan.sheets:
            front = sheet.faces[0]
            for row in front:
                for cell in row:
                    if cell is not None:
                        self.assertEqual(cell, 1)      # always the card, never page 5

    def test_sequential_labels_can_skip_used_positions_on_the_first_sheet(self):
        job = make_job(label_count=70)
        job.sheet.label_fill = "sequential"
        job.sheet.label_start_slot = 21
        plan, _style = plan_for(job, pages=3)
        self.assertEqual(plan.sheet_count, 2)
        self.assertEqual(plan.sheets[0].page_numbers(), [1])
        self.assertEqual(plan.sheets[1].page_numbers(), [2, 3])

    def test_the_last_sheet_is_partly_empty_rather_than_cut_off(self):
        job = make_job(label_count=70)
        plan, _style = plan_for(job)
        last = [cell for row in plan.sheets[-1].faces[0] for cell in row]
        self.assertEqual(sum(1 for cell in last if cell == 1), 7)      # 70 - 3 * 21
        self.assertEqual(sum(1 for cell in last if cell is None), 14)

    def test_the_grid_is_reported_in_the_plan_notes(self):
        job = make_job(label_count=21)
        plan, _style = plan_for(job)
        self.assertTrue(any("label" in note for note in plan.notes), plan.notes)

    def test_no_count_means_exactly_one_sheet(self):
        job = make_job()                                # label_count unset
        plan, _style = plan_for(job)
        self.assertEqual(len(plan.sheets), 1)
        self.assertEqual(plan.page_count, 21)

    def test_the_default_grid_for_a_label_sheet_is_twenty_one(self):
        job = make_job(pages_per_sheet=None)
        self.assertEqual(pipeline.default_pages_per_sheet(job), 21)
        self.assertEqual(geometry.resolve(job, get_style(job.effective_style_id())).pages_per_sheet, 21)

    def test_the_grid_produces_one_cut_line_per_cell_boundary(self):
        job = make_job(label_count=21)
        plan, style = plan_for(job)
        geom = geometry.resolve(job, style)
        vertical = [c for c in plan.cut_lines if c["orientation"] == "v"]
        horizontal = [c for c in plan.cut_lines if c["orientation"] == "h"]
        # between the cells, never at the edges of the sheet
        self.assertEqual(len(vertical), geom.cols - 1)
        self.assertEqual(len(horizontal), geom.rows - 1)
        self.assertTrue(all(0.0 < c["at"] < 1.0 for c in plan.cut_lines), plan.cut_lines)
        self.assertTrue(all(c["kind"] == "cut" for c in plan.cut_lines))


class LabelPrintTest(unittest.TestCase):
    def test_the_card_prints_on_every_sheet(self):
        import pymupdf as fitz
        with tempfile.TemporaryDirectory(prefix="mdp-labels-") as folder:
            src = Path(folder) / "card.md"
            src.write_text(DOC, encoding="utf-8")
            job = make_job(label_count=20)              # one sheet, 20 of 21 cells
            job.inputs = [str(src)]
            job.output_dir = folder
            result = pipeline.build_job(job, progress=lambda *_a: None)[0]
            doc = fitz.open(result.print_pdf)
            try:
                self.assertEqual(doc.page_count, 1)     # one sheet, not one per label
                text = doc[0].get_text()
                self.assertGreaterEqual(text.count("Ada Lovelace"), 20,
                                        "the card should fill every cell of the sheet")
            finally:
                doc.close()

    def test_four_sheets_of_labels_print_four_pages(self):
        import pymupdf as fitz
        with tempfile.TemporaryDirectory(prefix="mdp-labels-") as folder:
            src = Path(folder) / "card.md"
            src.write_text(DOC, encoding="utf-8")
            job = make_job(label_count=70)
            job.inputs = [str(src)]
            job.output_dir = folder
            result = pipeline.build_job(job, progress=lambda *_a: None)[0]
            doc = fitz.open(result.print_pdf)
            try:
                self.assertEqual(doc.page_count, 4)
                self.assertEqual(doc[0].get_text().count("Ada Lovelace"), 21)
                self.assertEqual(doc[3].get_text().count("Ada Lovelace"), 7)   # the last is part-full
            finally:
                doc.close()


    def test_the_cut_grid_reaches_the_sheet(self):
        """Guides are what make the grid usable, so they are checked on the PDF, not in the plan."""
        import pymupdf as fitz

        def drawings(guides):
            with tempfile.TemporaryDirectory(prefix="mdp-cuts-") as folder:
                src = Path(folder) / "card.md"
                src.write_text(DOC, encoding="utf-8")
                job = make_job(label_count=21)
                job.inputs = [str(src)]
                job.output_dir = folder
                job.sheet.guides = guides
                result = pipeline.build_job(job, progress=lambda *_a: None)[0]
                doc = fitz.open(result.print_pdf)
                try:
                    return len(doc[0].get_drawings())
                finally:
                    doc.close()

        with_guides = drawings("fold+cut")
        without = drawings("none")
        # the labels' own content draws too (21 of them on this sheet), so this is a comparison
        # rather than "nothing at all" — the guides are what the extra paths are
        self.assertGreater(with_guides, without,
                           f"the cut grid should add paths to the sheet ({with_guides} vs "
                           f"{without})")


if __name__ == "__main__":
    unittest.main()
