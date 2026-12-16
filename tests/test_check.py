"""`mdprint check`: measurements, the imposition proof, and the one-page report."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint import check, geometry, impose, marks, overlay, presets, render
from mdprint.spec import Job
from mdprint.styles import get_style

FIXTURES = Path(__file__).resolve().parent / "fixtures"
STYLE = get_style(None)
PT_PER_MM = 72.0 / 25.4


def have_renderer() -> bool:
    return render.find_browser() is not None


def synth(doc: fitz.Document, w_mm: float, h_mm: float, text: str):
    page = doc.new_page(width=w_mm * PT_PER_MM, height=h_mm * PT_PER_MM)
    page.insert_text((20, 40), text, fontsize=9)
    return page


class MeasurementTest(unittest.TestCase):
    def test_geometry_findings_describe_the_job(self):
        job = presets.default_job()
        geom = geometry.resolve(job, STYLE)
        found = check.geometry_findings(job, geom, STYLE)
        mt, mr, mb, ml = geom.margins
        self.assertEqual(found["mode"], "pages")
        self.assertIn("A4", found["sheet"])
        self.assertIn("(catalogue default)", found["style"], "no style chosen -> default")
        self.assertEqual(found["grid"], "1×1 = 1 cells")
        self.assertEqual(found["margins_mm"], f"{mt:g}/{mr:g}/{mb:g}/{ml:g}")
        usable = geom.page_w_mm - ml - mr
        expected_w = (usable - geom.column_gap_mm * (geom.content_columns - 1)) \
            / geom.content_columns
        self.assertAlmostEqual(found["column_width_mm"], round(expected_w, 2), places=2)
        self.assertEqual(found["scale"], round(geom.scale, 3))
        self.assertTrue(found["body_pt_setting"] > 0)

    def test_explicit_style_is_not_marked_as_default(self):
        job = presets.default_job()
        job.css.style_id = "09-swiss-minimal"
        geom = geometry.resolve(job, STYLE)
        found = check.geometry_findings(job, geom, STYLE)
        self.assertEqual(found["style"], "09-swiss-minimal")
        self.assertNotIn("catalogue default", found["style"])

    def test_column_width_accounts_for_the_gap(self):
        job = presets.get_preset("a4-3column")
        geom = geometry.resolve(job, STYLE)
        found = check.geometry_findings(job, geom, STYLE)
        expected = (geom.page_w_mm - geom.margins[3] - geom.margins[1]
                    - geom.column_gap_mm * 2) / 3
        self.assertAlmostEqual(found["column_width_mm"], round(expected, 2), places=2)
        self.assertIn("3 (gap", found["columns"])

    def test_analyse_pdf_measures_pages_and_type_sizes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "probe.pdf"
            doc = fitz.open()
            synth(doc, 210, 297, "Hallo Welt")
            synth(doc, 210, 297, "Zweite Seite")
            doc.save(path)
            doc.close()
            info = check.analyse_pdf(path)
            self.assertEqual(info["pages"], 2)
            self.assertTrue(info["uniform"])
            self.assertEqual(info["size"], "210.0x297.0mm")
            self.assertEqual(info["pt_median"], 9.0)
            self.assertEqual(info["spans"], 2)

    def test_analyse_pdf_flags_mixed_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mixed.pdf"
            doc = fitz.open()
            synth(doc, 210, 297, "A4")
            synth(doc, 148, 210, "A5")
            doc.save(path)
            doc.close()
            self.assertFalse(check.analyse_pdf(path)["uniform"])

    def test_signature_is_whitespace_and_case_insensitive(self):
        self.assertEqual(check.signature("Hallo   \n Welt"), check.signature("halloWelt"))
        self.assertEqual(check.norm("A  B"), "ab")


class VerifyCellsTest(unittest.TestCase):
    """The proof itself: a hand-imposed sheet that is right, and ones that are wrong."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.job = presets.get_preset("nup-4-handout")
        self.job.sheet.pages_per_sheet = 4
        self.geom = geometry.resolve(self.job, STYLE)
        self.reader = self.dir / "reader.pdf"
        doc = fitz.open()
        for n in (1, 2):
            synth(doc, self.geom.page_w_mm, self.geom.page_h_mm, f"SEITENANFANG Nummer {n}")
        doc.save(self.reader)
        doc.close()

    def tearDown(self):
        self._tmp.cleanup()

    def plan(self, padded: int = 4):
        return impose.build_plan(padded, self.geom, self.job)

    def placement_from_plan(self, plan, known: int = 2) -> dict:
        """{(face, row, col): page} for every slot the plan fills with a known page."""
        placement = {}
        for sheet in plan.sheets[:1]:
            for face_index, face in enumerate(sheet.faces):
                for row, line in enumerate(face):
                    for col, number in enumerate(line):
                        if number and number <= known:
                            placement[(face_index, row, col)] = number
        return placement

    def impose_into(self, path: Path, placement: dict) -> Path:
        """Place reader pages into the named cells by hand: {(face, row, col): page}."""
        src = fitz.open(str(self.reader))          # show_pdf_page wants the document
        doc = fitz.open()
        try:
            for face_index in range(2 if self.geom.duplex else 1):
                page = doc.new_page(width=self.geom.sheet_w_mm * PT_PER_MM,
                                    height=self.geom.sheet_h_mm * PT_PER_MM)
                for (face, row, col), number in placement.items():
                    if face != face_index:
                        continue
                    rect = impose._cell_rect(self.geom, face, row, col, self.job)
                    page.show_pdf_page(rect, src, number - 1)
            doc.save(path)
        finally:
            doc.close()
            src.close()
        return path

    def verify(self, placement: dict, padded: int = 4):
        plan = self.plan(padded)
        path = self.impose_into(self.dir / f"sheet-{len(placement)}-{padded}.pdf", placement)
        return check.verify_cells(self.job, self.geom, path, self.reader, plan)

    def test_plan_conform_sheet_passes(self):
        placement = self.placement_from_plan(self.plan())
        self.assertEqual(len(placement), 2, "both reader pages get a slot")
        rows = self.verify(placement)
        self.assertEqual(sum(1 for r in rows if r.verdict.startswith("match")), 2)
        self.assertEqual(sum(1 for r in rows if r.verdict == "FAIL"), 0)
        self.assertTrue(all(c.planned for c in rows), "4 logical pages fit one face here")

    def test_swapped_pages_fail(self):
        placement = self.placement_from_plan(self.plan())
        (a, b) = sorted(placement)                # two different slots
        placement[a], placement[b] = placement[b], placement[a]
        rows = self.verify(placement)
        self.assertEqual(sum(1 for r in rows if r.verdict.startswith("match")), 0)
        self.assertEqual(sum(1 for r in rows if r.verdict == "FAIL"), 2)

    def test_text_where_the_plan_wants_a_blank_page_fails(self):
        """The 6 padding slots of a 16-page booklet must stay empty."""
        plan = self.plan(16)
        placement = self.placement_from_plan(plan)
        blanks = [(face, r, c) for sheet in plan.sheets[:1]
                  for face, grid in enumerate(sheet.faces)
                  for r, line in enumerate(grid) for c, number in enumerate(line)
                  if not number or number > 2]
        self.assertTrue(blanks, "a 16-page plan must leave slots empty for a 2-page file")
        placement[blanks[0]] = 1                  # drop a page into a padding slot
        rows = self.verify(placement, padded=16)
        self.assertEqual(sum(1 for r in rows if r.verdict == "FAIL"), 1)
        self.assertGreater(sum(1 for r in rows if r.verdict == "empty"), 0)

    def test_padding_slots_count_as_blank(self):
        """A 2-page document padded to 16 must not look like 14 deviations."""
        rows = self.verify(self.placement_from_plan(self.plan(16)), padded=16)
        self.assertEqual(sum(1 for r in rows if r.verdict == "FAIL"), 0)
        blanks = [r for r in rows if r.verdict == "empty"]
        self.assertTrue(any(r.planned > 2 for r in blanks),
                        "slots pointing past the reader PDF are planned blanks")

    def test_missing_page_in_a_filled_slot_fails(self):
        placement = self.placement_from_plan(self.plan())
        placement.pop(sorted(placement)[0])       # its slot stays empty
        rows = self.verify(placement)
        self.assertEqual(sum(1 for r in rows if r.verdict == "FAIL"), 1)


class VerifyCellsBleedTest(unittest.TestCase):
    """A bled sheet is measured in the media box it actually has.

    `marks.grow` enlarges the media box by the margin and translates the content with it, so a
    clip rect in trim coordinates lands one margin off: every cell of a bled sheet read as a
    deviation before this test existed.  The reader text sits in the bottom band the wrong clip
    cuts away, which makes the failure unambiguous rather than a matter of margins.
    """

    bleed = 10.0

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.job = presets.get_preset("nup-4-handout")
        self.job.sheet.bleed_mm = self.bleed
        self.job.sheet.crop_marks = "off"
        self.job.validate()
        self.geom = geometry.resolve(self.job, STYLE)

    def tearDown(self):
        self._tmp.cleanup()

    def bled_sheet(self):
        """(plan, sheet pdf, reader pdf): the plan imposed by hand into a grown A4 sheet."""
        cell_w = self.geom.sheet_w_mm / self.geom.cols
        cell_h = self.geom.sheet_h_mm / self.geom.rows
        reader = self.dir / "reader.pdf"
        doc = fitz.open()
        try:
            for number in (1, 2):
                page = doc.new_page(width=cell_w * PT_PER_MM, height=cell_h * PT_PER_MM)
                page.insert_text((10, cell_h * PT_PER_MM - 14),
                                 f"SEITENANFANG Nummer {number}", fontsize=9)
            doc.save(reader)
        finally:
            doc.close()

        plan = impose.build_plan(4, self.geom, self.job)
        bleed_pt, _, margin_pt = impose.bleed_settings(self.job)
        src = fitz.open(str(reader))
        sheet = self.dir / "sheet.pdf"
        doc = fitz.open()
        try:
            for plan_sheet in plan.sheets[:1]:
                for face_index, face in enumerate(plan_sheet.faces):
                    page = doc.new_page(width=self.geom.sheet_w_mm * PT_PER_MM,
                                        height=self.geom.sheet_h_mm * PT_PER_MM)
                    for r, line in enumerate(face):
                        for c, number in enumerate(line):
                            if not number or number - 1 >= src.page_count:
                                continue
                            rect = impose._cell_rect(self.geom, face_index, r, c, self.job)
                            page.show_pdf_page(rect, src, number - 1)
                    marks.grow(doc, page, margin_pt=margin_pt, bleed_pt=bleed_pt)
            doc.save(sheet)
        finally:
            doc.close()
            src.close()
        return plan, sheet, reader

    def test_the_sheet_really_grew_around_the_trim(self):
        _, sheet, _ = self.bled_sheet()
        doc = fitz.open(str(sheet))
        try:
            page = doc[0]
            self.assertAlmostEqual(page.mediabox.width,
                                   self.geom.sheet_w_mm * PT_PER_MM
                                   + 2 * self.bleed * PT_PER_MM, places=2)
            self.assertAlmostEqual(page.trimbox.x0, self.bleed * PT_PER_MM, places=2)
        finally:
            doc.close()

    def test_the_cells_are_read_in_media_coordinates(self):
        plan, sheet, reader = self.bled_sheet()
        rows = check.verify_cells(self.job, self.geom, sheet, reader, plan)
        self.assertEqual(sum(1 for r in rows if r.verdict.startswith("match")), 2,
                         [(c.row, c.col, c.verdict, c.found) for c in rows])
        self.assertEqual(sum(1 for r in rows if r.verdict == "FAIL"), 0,
                         [(c.row, c.col, c.verdict, c.found) for c in rows])


class ReportTest(unittest.TestCase):
    def make(self, **kw) -> check.CheckReport:
        report = check.CheckReport(source="beispiel.md", overlay="all",
                                   created="2026-01-02 03:04")
        report.findings.update({"mode": "booklet", "sheet": "A4 297.0×210.0 mm (landscape)",
                                "margins_mm": "2.1/2.1/2.1/2.1", "column_width_mm": 32.05,
                                "body_pt_setting": 5.0, "body_pt_measured": 4.3,
                                "scale": 1.0, "page_sizes_uniform": True})
        report.findings.update(kw)
        return report

    def test_text_report_has_the_sections(self):
        report = self.make()
        report.cells = [check.CellCheck(1, 0, 0, 0, 16, "match", "match")]
        report.warnings = ["Achtung Hilfslinien"]
        report.files = {"print": "out/x.pdf"}
        text = check.report_text(report)
        self.assertIn("mdprint control sheet – beispiel.md", text)
        self.assertIn("Result: PASS", text)
        self.assertIn("Margins t/r/b/l (mm)", text)
        self.assertIn("Imposition: 1 cells correct, 0 blank by design, 0 deviating", text)
        self.assertIn("Type area in PDF: all", text)
        self.assertIn("Achtung Hilfslinien", text)
        self.assertIn("print: out/x.pdf", text)

    def test_strict_mode_ignores_the_overlays_own_warning(self):
        """--fail-on-warning must not fail on the warning the check itself causes."""
        report = self.make()
        report.cells = [check.CellCheck(1, 0, 0, 0, 1, "match", "match")]
        report.warnings = ["type-area guides are printed into the PDF (all: …)"]
        self.assertFalse(report.strict)
        self.assertTrue(report.passed, "without strict a warning alone does not fail")
        report.strict = True
        self.assertTrue(report.passed, "the check's own overlay warning is expected")
        self.assertEqual(report.verdict, "OK")

    def test_strict_mode_fails_on_real_warnings(self):
        report = self.make()
        report.cells = [check.CellCheck(1, 0, 0, 0, 1, "match", "match")]
        report.warnings = ["type-area guides are printed into the PDF (all: …)",
                           "column width under 12 mm"]
        report.strict = True
        self.assertFalse(report.passed)
        self.assertEqual(report.unexpected_warnings(), ["column width under 12 mm"])
        self.assertIn("WARNINGS (1)", report.verdict)
        text = check.report_text(report)
        self.assertIn("strict (--fail-on-warning): failed", text)
        self.assertIn("1 unexpected warning(s)", text)

    def test_strict_mode_still_fails_on_deviations_first(self):
        report = self.make()
        report.cells = [check.CellCheck(1, 0, 0, 0, 1, "x", "FAIL")]
        report.strict = True
        self.assertFalse(report.passed)
        self.assertIn("DEVIATIONS", report.verdict)
        import json
        blob = json.loads(report.to_json())
        self.assertTrue(blob["strict"])

    def test_deviating_cells_are_listed_and_fail(self):
        report = self.make()
        report.cells = [check.CellCheck(1, 1, 0, 2, 8, "irgendwas", "FAIL")]
        text = check.report_text(report)
        self.assertIn("FAIL", text)
        self.assertIn("Result: FAIL", text)
        self.assertIn("Sheet 1 page 1 cell 0,2", text)
        self.assertFalse(report.passed)

    def test_mixed_page_sizes_fail_even_without_cell_deviations(self):
        report = self.make(page_sizes_uniform=False)
        self.assertFalse(report.passed)
        self.assertIn("DIFFERENT PAGE", report.verdict)

    def test_json_round_trip(self):
        import json
        report = self.make()
        report.cells = [check.CellCheck(1, 0, 0, 0, 3, "match", "match")]
        blob = json.loads(report.to_json())
        self.assertTrue(blob["passed"])
        self.assertEqual(blob["cells"]["ok"], 1)
        self.assertEqual(blob["findings"]["mode"], "booklet")

    def test_report_pdf_is_one_page_and_survives_missing_files(self):
        report = self.make()
        report.cells = [check.CellCheck(1, 0, 0, 0, 16, "match", "match")]
        report.files = {"print": "does-not-exist.pdf"}
        with tempfile.TemporaryDirectory() as tmp:
            out = check.report_pdf(Path(tmp) / "bericht.pdf", report)
            self.assertTrue(out.exists())
            doc = fitz.open(out)
            try:
                self.assertEqual(doc.page_count, 1)
                text = doc[0].get_text()
                self.assertIn("control sheet", text)
                self.assertIn("PASS", text)
            finally:
                doc.close()

    def test_report_pdf_embeds_thumbnails_when_the_pdf_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "sheet.pdf"
            doc = fitz.open()
            synth(doc, 297, 210, "Vorderseite")
            synth(doc, 297, 210, "Rueckseite")
            doc.save(pdf)
            doc.close()
            report = self.make()
            report.files = {"print": str(pdf)}
            out = check.report_pdf(Path(tmp) / "bericht.pdf", report)
            with fitz.open(out) as result:
                self.assertGreater(len(result[0].get_images()), 0,
                                   "the first sheets should appear as previews")


@unittest.skipUnless(have_renderer(), "no Chromium/Edge for PDF rendering")
class CheckRunTest(unittest.TestCase):
    """A real end-to-end check: build with overlay, prove it, write the report."""

    SAMPLE = FIXTURES / "sample.md"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def job(self, preset: str = "a7-booklet-a4") -> Job:
        job = presets.get_preset(preset)
        job.css.style_dir = str(FIXTURES / "styles")
        job.css.style_id = "t-plain"
        job.output_dir = str(self.dir)
        return job

    def test_run_passes_and_writes_both_reports(self):
        job = self.job()
        report = check.run(job, self.SAMPLE, out_dir=self.dir / "check")
        self.assertTrue(report.passed, check.report_text(report))
        self.assertEqual(report.bad, 0)
        self.assertGreaterEqual(report.ok, 1, "at least one cell must be proven")
        self.assertEqual(report.overlay, "all", "a check sheet wants the full overlay")
        for key in ("print", "reader", "imposition", "report (text)", "report (pdf)"):
            self.assertIn(key, report.files)
            self.assertTrue(Path(report.files[key]).exists(), f"{key} missing")
        text = Path(report.files["report (text)"]).read_text(encoding="utf-8")
        self.assertIn("Result: PASS", text)
        self.assertIn("Imposition:", text)
        self.assertIn("t-plain", check.report_text(report), "the style used is reported")
        self.assertEqual(report.findings["padded_pages"], 16)
        self.assertEqual(report.findings["sheets"], 1)
        self.assertEqual(report.findings["print_pages"], 2)
        self.assertGreater(report.findings["body_pt_measured"], 0)

    def test_run_keeps_its_files_away_from_the_deliverable(self):
        job = self.job("a4-1seite")
        report = check.run(job, self.SAMPLE, out_dir=self.dir / "check")
        for value in report.files.values():
            self.assertTrue(str(value).startswith(str(self.dir / "check")),
                            f"{value} escaped the check folder")
        self.assertEqual(report.cells, [], "1 page per sheet -> nothing to impose")
        self.assertIn("No reading-pages PDF", " ".join(report.warnings))
        self.assertEqual(report.findings["page_sizes_uniform"], True)

    def test_run_does_not_touch_the_callers_job(self):
        job = self.job()
        job.sheet.guides_overlay = "off"
        before = (job.sheet.guides_overlay, job.output_dir, list(job.inputs))
        check.run(job, self.SAMPLE, out_dir=self.dir / "check")
        self.assertEqual((job.sheet.guides_overlay, job.output_dir, list(job.inputs)), before)

    def test_requested_level_is_recorded_and_drawn(self):
        job = self.job()
        report = check.run(job, self.SAMPLE, level="area", out_dir=self.dir / "check")
        self.assertEqual(report.overlay, "area")
        doc = fitz.open(report.files["print"])
        try:
            colours = {tuple(round(c, 2) for c in d["color"][:3])
                       for d in doc[0].get_drawings() if d.get("color")}
            self.assertNotIn(tuple(round(c, 2) for c in overlay.CELL_COLOUR), colours,
                             "level 'area' must not draw cell outlines")
            self.assertIn(tuple(round(c, 2) for c in overlay.AREA_COLOUR), colours)
        finally:
            doc.close()

    def test_a_bled_job_passes_the_imposition_proof(self):
        """The clip rects follow the grown media box; without that every cell deviated."""
        job = self.job()
        job.sheet.bleed_mm = 3.0
        job.sheet.crop_marks = "full"
        report = check.run(job, self.SAMPLE, out_dir=self.dir / "bled")
        self.assertTrue(report.passed, check.report_text(report))
        self.assertEqual(report.bad, 0, check.report_text(report))
        self.assertGreaterEqual(report.ok, 1)
        doc = fitz.open(report.files["print"])
        try:
            self.assertAlmostEqual(doc[0].trimbox.x0, 3.0 * PT_PER_MM, places=2)
        finally:
            doc.close()


@unittest.skipUnless(have_renderer(), "no Chromium/Edge for PDF rendering")
class CheckCliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def run_cli(self, *argv) -> tuple[int, str]:
        import contextlib
        import io

        from mdprint import cli
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = cli.main(list(argv))
        return code, buffer.getvalue()

    def test_check_command_prints_the_report_and_exits_zero(self):
        code, out = self.run_cli("check", str(CheckRunTest.SAMPLE), "--imposition", "a7-booklet-a4",
                                 "--style-dir", str(FIXTURES / "styles"), "--style", "t-plain",
                                 "--out", str(self.dir / "c"), "--quiet")
        self.assertEqual(code, 0, out)
        self.assertIn("Result: PASS", out)
        self.assertIn("Imposition:", out)
        self.assertTrue((self.dir / "c").exists())
        reports = list((self.dir / "c").glob("*_Kontrolle.txt"))
        self.assertEqual(len(reports), 1)

    def test_json_output_is_parseable(self):
        import json
        code, out = self.run_cli("check", str(CheckRunTest.SAMPLE), "--imposition", "a4-1seite",
                                 "--style-dir", str(FIXTURES / "styles"), "--style", "t-plain",
                                 "--out", str(self.dir / "j"), "--quiet", "--json")
        self.assertEqual(code, 0, out)
        payload = json.loads(out[out.index("{"):])
        self.assertTrue(payload["passed"])
        self.assertEqual(payload["overlay"], "all")

    def test_missing_input_is_refused(self):
        with self.assertRaises(SystemExit):
            self.run_cli("check", "--out", str(self.dir / "n"))


if __name__ == "__main__":
    unittest.main()
