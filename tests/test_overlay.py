"""Type-area overlay tests: shared geometry, PDF stamp, preview/PDF agreement."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint import geometry, impose, overlay, presets, render
from mdprint.spec import ContentSpec, Job, SheetSpec
from mdprint.styles import get_style

STYLE = get_style(None)


def have_renderer() -> bool:
    return render.find_browser() is not None


def dashed_drawings(page) -> int:
    return sum(1 for item in page.get_drawings()
               if item.get("dashes") not in (None, "[] 0"))


def by_colour(page, colour, tol: float = 0.02) -> list:
    """Strokes of one overlay colour: PyMuPDF reports floats, not the tuple we passed."""
    found = []
    for item in page.get_drawings():
        stroke = item.get("color")
        if stroke and all(abs(float(c) - r) < tol for c, r in zip(stroke[:3], colour)):
            found.append(item)
    return found


class GuideGeometryTest(unittest.TestCase):
    def test_page_guides_cover_the_type_area(self):
        geom = geometry.resolve(presets.default_job(), STYLE)
        boxes = overlay.page_guides(geom)
        self.assertEqual(len(boxes), 1)
        box = boxes[0]
        self.assertEqual(box.cell, (0.0, 0.0, geom.page_w_mm, geom.page_h_mm))
        mt, mr, mb, ml = geom.margins
        self.assertAlmostEqual(box.area[0], ml, places=3)
        self.assertAlmostEqual(box.area[1], mt, places=3)
        self.assertAlmostEqual(box.area[2], geom.page_w_mm - mr, places=3)
        self.assertAlmostEqual(box.area[3], geom.page_h_mm - mb, places=3)
        self.assertFalse(box.rotated)
        # the default job is four columns, so three rules sit between them
        self.assertEqual(len(box.rules), 3, "four columns get three rules")
        single_job = presets.apply_to_job(presets.default_job(),
                                          presets.get_preset("a4-1seite"))
        single_job.content.columns = 1
        self.assertEqual(overlay.page_guides(geometry.resolve(single_job, STYLE))[0].rules,
                         [], "one column has no rule")

    def test_column_rules_are_vertical_without_rotation(self):
        job = presets.default_job()
        job.content.columns = 3
        geom = geometry.resolve(job, STYLE)
        box = overlay.page_guides(geom)[0]
        self.assertEqual(len(box.rules), 2)
        for (ax, ay), (bx, by) in box.rules:
            self.assertAlmostEqual(ax, bx, places=3, msg="rule is not vertical")
            self.assertAlmostEqual(ay, box.area[1], places=3)
            self.assertAlmostEqual(by, box.area[3], places=3)

    def test_sheet_guides_cover_every_cell_of_a_booklet_sheet(self):
        geom = geometry.resolve(presets.get_preset("a7-booklet-a4"), STYLE)
        boxes = overlay.sheet_guides(geom)
        self.assertEqual(len(boxes), geom.cols * geom.rows)
        self.assertEqual(geom.cols, 4)
        self.assertEqual(geom.rows, 2)
        # A7 cells lie the same way round as the A7 page: nothing is rotated
        self.assertFalse(any(box.rotated for box in boxes))
        self.assertTrue(all(len(box.rules) == 1 for box in boxes), "2 columns → 1 rule")
        first = boxes[0]
        self.assertAlmostEqual(first.cell[2] - first.cell[0], geom.cell_w_mm, places=2)
        self.assertAlmostEqual(first.cell[3] - first.cell[1], geom.cell_h_mm, places=2)
        # neighbours tile the sheet: next column starts where the previous ends, and the
        # second row starts below the first (boxes are row-major)
        self.assertAlmostEqual(boxes[1].cell[0], boxes[0].cell[2], places=3)
        self.assertAlmostEqual(boxes[geom.cols].cell[1], boxes[0].cell[3], places=3)
        self.assertAlmostEqual(boxes[-1].cell[2], geom.sheet_w_mm, places=3)
        self.assertAlmostEqual(boxes[-1].cell[3], geom.sheet_h_mm, places=3)

    def test_gap_shrinks_the_cells(self):
        geom = geometry.resolve(presets.get_preset("a7-booklet-a4"), STYLE)
        with_gap = overlay.sheet_guides(geom, 4.0)
        plain = overlay.sheet_guides(geom, 0.0)
        gap_w = with_gap[0].cell[2] - with_gap[0].cell[0]
        plain_w = plain[0].cell[2] - plain[0].cell[0]
        self.assertLess(gap_w, plain_w)
        self.assertAlmostEqual(plain_w - gap_w, 4.0 * (geom.cols - 1) / geom.cols, places=2)

    def test_rotated_cell_turns_the_column_rules(self):
        """A page lying crosswise in its cell gets horizontal rules.

        Geometry normally sizes the logical page to its cell, so this case is built by
        hand: portrait page (210x297) inside landscape cells (210x148.5).
        """
        geom = geometry.Geometry(mode="nup", page_w_mm=210.0, page_h_mm=297.0,
                                 sheet_w_mm=210.0, sheet_h_mm=297.0,
                                 orientation="portrait", cols=1, rows=2,
                                 margins=(10.0, 10.0, 10.0, 10.0), content_columns=2,
                                 column_gap_mm=5.0)
        boxes = overlay.sheet_guides(geom)
        self.assertEqual(len(boxes), 2)
        self.assertGreater(boxes[0].cell[2] - boxes[0].cell[0],
                           boxes[0].cell[3] - boxes[0].cell[1], "cell should be landscape")
        self.assertTrue(all(box.rotated for box in boxes))
        (ax, ay), (bx, by) = boxes[0].rules[0]
        self.assertAlmostEqual(ay, by, places=3, msg="rotated rule is not horizontal")
        self.assertGreater(abs(bx - ax), 0)
        # the rotated type area swaps the horizontal/vertical margins
        area = boxes[0].area
        self.assertAlmostEqual(area[0] - boxes[0].cell[0], 10.0, places=3)
        self.assertAlmostEqual(area[1] - boxes[0].cell[1], 10.0, places=3)

    def test_note_names_what_is_drawn(self):
        geom = geometry.resolve(presets.get_preset("a7-booklet-a4"), STYLE)
        self.assertIn("reading page (exact)", overlay.guide_note(geom, reader=True))
        sheet = overlay.guide_note(geom, reader=False)
        self.assertIn("4×2 cells", sheet)
        self.assertIn("sheet", sheet)
        single = overlay.guide_note(geometry.resolve(presets.default_job(), STYLE),
                                    reader=False)
        self.assertNotIn("cells", single)

    def test_colours_convert_to_tk_hex(self):
        self.assertEqual(overlay.hex_colour((1.0, 0.0, 0.0)), "#ff0000")
        self.assertEqual(overlay.hex_colour((0.5, 0.5, 0.5)), "#808080")


class OverlayLevelTest(unittest.TestCase):
    """The level selector: tolerant parsing, and one drawing per selected part."""

    def test_levels_parse_from_anything_a_job_may_hold(self):
        self.assertEqual(overlay.parts("off"), ())
        self.assertEqual(overlay.parts(False), ())
        self.assertEqual(overlay.parts(None), ())
        self.assertEqual(overlay.parts(True), overlay.LEVELS["area+columns+cells"])
        self.assertEqual(overlay.parts("area"), ("area",))
        self.assertEqual(overlay.parts("all"), overlay.PARTS)
        self.assertEqual(overlay.parts("area+columns+cells"), ("area", "columns", "cells"))
        # free combinations, commas, other spellings and case are accepted
        self.assertEqual(overlay.parts("columns+area"), ("area", "columns"))
        self.assertEqual(overlay.parts("Rulers, AREA"), ("area", "rulers"))
        self.assertEqual(overlay.parts("ja"), overlay.LEVELS["area+columns+cells"])
        self.assertEqual(overlay.parts("quatsch"), ())

    def test_level_names_round_trip(self):
        for name in overlay.OVERLAY_CHOICES:
            self.assertEqual(overlay.level(name), name)
        self.assertEqual(overlay.level(True), "area+columns+cells")
        self.assertEqual(overlay.level(""), "off")
        self.assertEqual(overlay.level("rulers+area"), "area+rulers")

    def test_choices_match_the_option_table(self):
        """The GUI/TUI option list must offer exactly the levels the module knows."""
        from mdprint.tui import fields as F
        field = F.FIELDS_BY_KEY["sheet.guides_overlay"]
        self.assertEqual(field.kind, "enum")
        self.assertEqual(tuple(field.choices), overlay.OVERLAY_CHOICES)

    def blank_sheet(self, geom) -> tuple:
        doc = fitz.open()
        page = doc.new_page(width=geom.sheet_w_mm * 72 / 25.4,
                            height=geom.sheet_h_mm * 72 / 25.4)
        return doc, page

    def test_each_level_draws_only_its_parts(self):
        geom = geometry.resolve(presets.get_preset("a7-booklet-a4"), STYLE)
        seen = {}
        for level in overlay.OVERLAY_CHOICES:
            doc = fitz.open()
            try:
                page = doc.new_page(width=geom.sheet_w_mm * 72 / 25.4,
                                    height=geom.sheet_h_mm * 72 / 25.4)
                # sheet view: cell outlines live here, the stamped logical page is
                # simulated by drawing its own overlay first
                overlay.draw_page_overlay(page, geom, parts=level)
                overlay.draw_sheet_cells(page, geom, parts=level)
                seen[level] = {"dashed": dashed_drawings(page),
                               "ticks": len(by_colour(page, overlay.RULER_COLOUR)),
                               "cells": len(by_colour(page, overlay.CELL_COLOUR)),
                               "areas": len(by_colour(page, overlay.AREA_COLOUR))}
            finally:
                doc.close()
        self.assertEqual(seen["off"]["dashed"], 0)
        self.assertEqual(seen["off"]["ticks"], 0)
        self.assertEqual(seen["off"]["cells"], 0)
        # "area": one type area for the stamped page + one per sheet cell
        self.assertEqual(seen["area"]["dashed"], 1 + 8)
        self.assertEqual(seen["area"]["cells"], 0, "area alone draws no cell outlines")
        self.assertEqual(seen["area"]["ticks"], 0)
        # "area+columns": the same areas plus one dashed rule per column boundary
        self.assertEqual(seen["area+columns"]["dashed"], 1 + 8 + 1 + 8)
        self.assertEqual(seen["area+columns"]["cells"], 0)
        self.assertEqual(seen["area+columns"]["ticks"], 0)
        # "+cells": eight blue cell outlines, still no rulers
        self.assertEqual(seen["area+columns+cells"]["cells"], 8)
        self.assertEqual(seen["area+columns+cells"]["ticks"], 0)
        # "all": rulers add solid ticks only, the dashed set stays as it was
        self.assertEqual(seen["all"]["cells"], 8)
        self.assertEqual(seen["all"]["dashed"], seen["area+columns+cells"]["dashed"])
        self.assertGreater(seen["all"]["ticks"], 20)

    def test_overlay_never_adds_text(self):
        """Invariant: guides are strokes only — margin numbers would poison text proofs.

        `mdprint check` identifies a cell by the text inside it, so any text the
        overlay leaves behind would be read as page content.
        """
        geom = geometry.resolve(presets.get_preset("a7-booklet-a4"), STYLE)
        for level in overlay.OVERLAY_CHOICES:
            doc = fitz.open()
            try:
                page = doc.new_page(width=geom.sheet_w_mm * 72 / 25.4,
                                    height=geom.sheet_h_mm * 72 / 25.4)
                overlay.draw_page_overlay(page, geom, parts=level)
                overlay.draw_sheet_cells(page, geom, parts=level)
                self.assertEqual(page.get_text().strip(), "",
                                 f"level {level!r} wrote text into the page")
            finally:
                doc.close()

    def test_ruler_ticks_step_by_five_mm_and_label_every_twenty(self):
        geom = geometry.resolve(presets.default_job(), STYLE)
        ticks = overlay.ruler_ticks(geom, reader=True)
        top = [seg for seg, _label in ticks if seg[0][1] == 0.0]
        self.assertTrue(top, "no ticks along the top edge")
        values = [seg[0][0] for seg in top]
        self.assertAlmostEqual(values[0], 5.0, places=3)
        self.assertAlmostEqual(values[1] - values[0], 5.0, places=3)
        self.assertLess(values[-1], geom.page_w_mm)
        labels = [label for seg, label in ticks if label]
        self.assertIn("20", labels)
        self.assertNotIn("5", labels, "only whole twenty mm steps carry a number")
        left = [seg for seg, _label in ticks if seg[0][0] == 0.0]
        self.assertTrue(left, "no ticks along the left edge")

    def test_fold_templates_agree_with_the_overlay(self):
        """Option 3: the overlay must not invent rotations the templates do not have.

        `folds` only ever uses 0/180, a half-turn leaves the type area where it was, so
        the derived orientation has to say "not rotated" for every template cell — and
        an explicit 90° has to turn the rules, so the plumbing is really connected.
        """
        for mode, preset_name in (("zine", "zine-a4"),
                                  ("pocketfold", "pocketfold-a4")):
            job = presets.get_preset(preset_name)
            geom = geometry.resolve(job, STYLE)
            plan = impose.build_plan(geom.pages_per_sheet or 8, geom, job)
            rotations = impose.slot_rotations(plan, job)
            self.assertTrue(rotations, f"{mode}: no rotations found")
            self.assertTrue(all(angle in (0, 180) for angle in rotations.values()),
                            f"{mode}: templates must stay 0/180")
            boxes = overlay.sheet_guides(geom, rotations=rotations, face_index=0)
            self.assertFalse(any(box.rotated for box in boxes),
                             f"{mode}: a 180° panel must not turn the type area")
            forced = {(0, 0, 0): 90}
            turned = overlay.sheet_guides(geom, rotations=forced, face_index=0)
            self.assertTrue(turned[0].rotated)
            # the visible effect is the column rule direction (the insets only differ
            # when the margins are asymmetric, which the A7 booklet's are not)
            twocol = presets.get_preset(preset_name)
            twocol.content.columns = 2
            two_geom = geometry.resolve(twocol, STYLE)
            plain = overlay.sheet_guides(two_geom, rotations=rotations, face_index=0)
            turned = overlay.sheet_guides(two_geom, rotations=forced, face_index=0)
            self.assertTrue(plain[0].rules and turned[0].rules)
            self.assertAlmostEqual(plain[0].rules[0][0][0], plain[0].rules[0][1][0],
                                   places=3, msg="0° rule must stand vertically")
            self.assertAlmostEqual(turned[0].rules[0][0][1], turned[0].rules[0][1][1],
                                   places=3, msg="90° rule must lie horizontally")

    def test_face_index_walks_the_plan(self):
        for mode, preset_name, faces in (("booklet", "a7-booklet-a4", 2),
                                         ("pocketfold", "pocketfold-a4", 1)):
            job = presets.get_preset(preset_name)
            geom = geometry.resolve(job, STYLE)
            plan = impose.build_plan(geom.pages_per_sheet or 8, geom, job)
            self.assertEqual(len(plan.sheets[0].faces), faces)
            self.assertEqual(impose.face_index_for_page(plan, 0), (0, 0))
            self.assertEqual(impose.face_index_for_page(plan, faces - 1), (0, faces - 1))
            if len(plan.sheets) > 1:
                self.assertEqual(impose.face_index_for_page(plan, faces), (1, 0))
            total = sum(len(s.faces) for s in plan.sheets)
            self.assertLessEqual(impose.face_index_for_page(plan, total - 1)[0],
                                 plan.sheets[-1].index)


class OverlayPdfTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def synth(self, pages: int = 2, w: float = 210.0, h: float = 297.0) -> Path:
        path = self.dir / f"synth-{pages}.pdf"
        doc = fitz.open()
        for n in range(pages):
            page = doc.new_page(width=w * 72 / 25.4, height=h * 72 / 25.4)
            page.insert_text((40, 60), f"Seite {n + 1}")
        doc.save(path)
        doc.close()
        return path

    def test_page_overlay_draws_area_and_rules(self):
        job = presets.default_job()
        job.content.columns = 2
        geom = geometry.resolve(job, STYLE)
        src = self.synth(1)
        out = self.dir / "stamped.pdf"
        self.assertEqual(overlay.stamp_type_area(str(src), str(out), geom), 1)
        doc = fitz.open(out)
        try:
            page = doc[0]
            items = [d for d in page.get_drawings() if d.get("dashes") not in (None, "[] 0")]
            self.assertEqual(len(items), 2, "expected the type area plus one column rule")
            rect = fitz.Rect(*[v * 72 / 25.4 for v in overlay.page_guides(geom)[0].area])
            self.assertLess(abs(items[0]["rect"].x0 - rect.x0), 1.5)
            self.assertLess(abs(items[0]["rect"].width - rect.width), 1.5)
        finally:
            doc.close()

    def test_stamp_is_idempotent_in_size(self):
        geom = geometry.resolve(presets.default_job(), STYLE)
        src = self.synth(2)
        out = self.dir / "stamped.pdf"
        overlay.stamp_type_area(str(src), str(out), geom)
        doc = fitz.open(out)
        try:
            self.assertEqual(doc.page_count, 2)
            for page in doc:
                self.assertLess(abs(page.rect.width - 210 * 72 / 25.4), 1.0)
        finally:
            doc.close()

    def test_sheet_cells_only_for_multi_cell_sheets(self):
        booklet = geometry.resolve(presets.get_preset("a7-booklet-a4"), STYLE)
        single = geometry.resolve(presets.default_job(), STYLE)
        doc = fitz.open()
        try:
            page = doc.new_page(width=booklet.sheet_w_mm * 72 / 25.4,
                                height=booklet.sheet_h_mm * 72 / 25.4)
            self.assertEqual(overlay.draw_sheet_cells(page, booklet), 8)
            self.assertEqual(len(by_colour(page, overlay.CELL_COLOUR)), 8,
                             "cell outlines are blue and one per cell")
            page2 = doc.new_page(width=single.sheet_w_mm * 72 / 25.4,
                                 height=single.sheet_h_mm * 72 / 25.4)
            self.assertEqual(overlay.draw_sheet_cells(page2, single), 0)
            self.assertEqual(by_colour(page2, overlay.CELL_COLOUR), [])
        finally:
            doc.close()


@unittest.skipUnless(have_renderer(), "no Chromium/Edge for PDF rendering")
class OverlayBuildTest(unittest.TestCase):
    """The flag must reach the built PDFs — and only when it is switched on."""

    SAMPLE = Path(__file__).resolve().parent / "fixtures" / "sample.md"

    def build(self, tmp: Path, **sheet) -> tuple[Path, Path, list[str]]:
        from mdprint import pipeline
        job = presets.default_job()
        job.css.style_dir = str(Path(__file__).resolve().parent / "fixtures" / "styles")
        job.css.style_id = "t-plain"
        job.output_dir = str(tmp)
        for key, value in sheet.items():
            setattr(job.sheet, key, value)
        result = pipeline.build_file(job, str(self.SAMPLE))
        return Path(result.print_pdf), Path(result.reader_pdf), list(result.warnings)

    def test_flag_stamps_both_pdfs(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain_pdf, _plain_reader, warnings = self.build(Path(tmp))
            doc = fitz.open(plain_pdf)
            try:
                self.assertEqual(dashed_drawings(doc[0]), 0, "unexpected guides in the plain PDF")
            finally:
                doc.close()
            self.assertFalse([w for w in warnings if "type-area guides" in w])

        with tempfile.TemporaryDirectory() as tmp:
            job_pdf, _reader, warnings = self.build(Path(tmp), guides_overlay=True,
                                                    guides="none")
            self.assertTrue([w for w in warnings if "type-area guides" in w],
                            "the build must warn that the overlay is only for checking")
            print_doc = fitz.open(job_pdf)
            try:
                self.assertGreaterEqual(dashed_drawings(print_doc[0]), 1,
                                        "the built PDF lost the overlay")
            finally:
                print_doc.close()

    def test_booklet_build_stamps_print_and_reading_pdf(self):
        """Booklet: cells on the sheet, type area on the reading pages (both PDFs)."""
        with tempfile.TemporaryDirectory() as tmp:
            job = presets.get_preset("a7-booklet-a4")
            job.css.style_dir = str(Path(__file__).resolve().parent / "fixtures" / "styles")
            job.css.style_id = "t-plain"
            job.output_dir = tmp
            job.sheet.pages_per_sheet = 16
            from mdprint import pipeline
            plain = pipeline.build_file(job, str(self.SAMPLE))
            plain_doc = fitz.open(plain.print_pdf)
            plain_sheet = dashed_drawings(plain_doc[0])
            plain_reader = dashed_drawings(fitz.open(plain.reader_pdf)[0])
            plain_doc.close()
            self.assertTrue(plain.reader_pdf, "booklet must emit a reading PDF")
            self.assertEqual(plain_reader, 0)

            job.sheet.guides_overlay = True
            job.output_dir = str(Path(tmp) / "overlay")
            stamped = pipeline.build_file(job, str(self.SAMPLE))
            geom = geometry.resolve(job, STYLE)
            reader_doc = fitz.open(stamped.reader_pdf)
            try:
                # the A7 reading page is 2 columns → type area + 1 rule
                self.assertGreaterEqual(dashed_drawings(reader_doc[0]), 2,
                                        "reading pages lost the type area")
            finally:
                reader_doc.close()
            sheet_doc = fitz.open(stamped.print_pdf)
            try:
                self.assertGreaterEqual(dashed_drawings(sheet_doc[0]),
                                        plain_sheet + geom.cols * geom.rows,
                                        "sheet cells were not drawn")
            finally:
                sheet_doc.close()


if __name__ == "__main__":
    unittest.main()
