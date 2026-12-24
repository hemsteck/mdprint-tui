"""Preflight: fonts that are not embedded and images placed larger than their pixels.

The font half is measured on real PDFs built here — one with a base-14 font (never embedded),
one with a font file added to the page (always embedded) — so the test exercises the same
`extract_info` the production path does, not a mock.  The dpi arithmetic and the two threshold
boundaries are pinned at known sizes, and one integration test builds a real document and runs
`mdprint preflight` on the file it wrote.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

import pymupdf as fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint import preflight, render  # noqa: E402
from mdprint.preflight import (  # noqa: E402
    IMAGE_DPI_FAIL,
    IMAGE_DPI_WARN,
    Face,
    Placement,
    Report,
    Stack,
    attribute,
    build_warnings,
    dpi,
    face_name,
    report_text,
    stacks_from_vars,
)
from mdprint.spec import Job  # noqa: E402
from mdprint.styles import get_style  # noqa: E402


# --------------------------------------------------------------------------- fixtures
def _png(path: Path, width: int = 50, height: int = 50) -> Path:
    """A valid RGB PNG of the given pixel size (a red/blue checker, so it is visibly soft)."""
    rows = b"".join(
        b"\x00" + b"".join(bytes([220, 40, 40]) if (x // 5 + y // 5) % 2 == 0
                           else bytes([40, 120, 200]) for x in range(width))
        for y in range(height))

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    path.write_bytes(b"\x89PNG\r\n\x1a\n"
                     + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows))
                     + chunk(b"IEND", b""))
    return path


def _system_ttf() -> Path | None:
    root = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for name in ("arial.ttf", "segoeui.ttf", "arialbd.ttf"):
        candidate = root / name
        if candidate.is_file():
            return candidate
    found = sorted(root.glob("*.ttf")) if root.is_dir() else []
    return found[0] if found else None


def _pdf_base14(path: Path) -> Path:
    """A PDF whose only font is Helvetica by name: a standard face, never embedded."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Page number 1", fontsize=12)
    doc.save(str(path))
    doc.close()
    return path


def _pdf_embedded(path: Path, ttf: Path) -> Path:
    """A PDF with a real font program inside, so it must come back as embedded."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_font(fontname="Demo", fontfile=str(ttf))
    page.insert_text((72, 72), "Embedded sample", fontsize=12, fontname="Demo")
    doc.save(str(path))
    doc.close()
    return path


def _placement(page: int = 1, px: int = 50, mm: float = 120.0, value: float | None = None) -> Placement:
    points = mm * 72.0 / 25.4
    return Placement(page=page, xref=1, width_px=px, height_px=px, w_mm=mm, h_mm=mm,
                     dpi=round(dpi(px, points), 1) if value is None else value)


def _tempdir() -> Path:
    folder = Path(tempfile.mkdtemp(prefix="mdp-preflight-"))
    return folder


def render_ok() -> bool:
    return render.find_browser() is not None


# --------------------------------------------------------------------------- arithmetic
class DpiTest(unittest.TestCase):
    def test_a_known_size_has_a_known_resolution(self):
        # 300 px across one inch (72 pt) is 300 dpi by definition
        self.assertEqual(dpi(300, 72.0), 300.0)
        self.assertEqual(dpi(1200, 288.0), 300.0)

    def test_a_small_image_drawn_wide_is_low(self):
        # 50 px across 120 mm: 120 mm = 340.16 pt = 4.724 in → 10.6 dpi
        points = 120.0 * 72.0 / 25.4
        self.assertAlmostEqual(dpi(50, points), 10.58, places=2)

    def test_an_a4_page_at_300_dpi(self):
        # 300 dpi across a DIN A4 width (210 mm = 595.28 pt) needs 2480 px
        self.assertAlmostEqual(dpi(2480, 210.0 * 72.0 / 25.4), 300.0, places=1)

    def test_degenerate_sizes_are_zero_not_a_division_error(self):
        self.assertEqual(dpi(0, 72.0), 0.0)
        self.assertEqual(dpi(50, 0.0), 0.0)
        self.assertEqual(dpi(-5, 72.0), 0.0)


class ThresholdTest(unittest.TestCase):
    """The two lines are 200 dpi (a warning) and 100 dpi (a defect); both are inclusive."""

    def test_at_the_warning_line_it_is_still_fine(self):
        self.assertEqual(_placement(value=IMAGE_DPI_WARN).severity, "ok")
        self.assertEqual(_placement(value=IMAGE_DPI_WARN - 0.1).severity, "warn")

    def test_at_the_defect_line_it_is_still_a_warning(self):
        self.assertEqual(_placement(value=IMAGE_DPI_FAIL).severity, "warn")
        self.assertEqual(_placement(value=IMAGE_DPI_FAIL - 0.1).severity, "defect")

    def test_a_report_splits_the_two_lines(self):
        report = Report(path="x.pdf", pages=1,
                        placements=[_placement(value=150.0), _placement(value=50.0),
                                    _placement(value=300.0)])
        self.assertEqual(len(report.soft), 2)
        self.assertEqual(len(report.defects), 1)
        self.assertEqual(len(report.warnings), 1)
        self.assertFalse(report.ok)


# --------------------------------------------------------------------------- names
class FaceNameTest(unittest.TestCase):
    def test_the_subset_tag_is_stripped(self):
        self.assertEqual(face_name("AAAAAA+Cambria-Bold"), "Cambria-Bold")
        self.assertEqual(face_name("Helvetica"), "Helvetica")

    def test_an_empty_name_stays_empty(self):
        self.assertEqual(face_name(""), "")


class FaceSeverityTest(unittest.TestCase):
    def test_an_embedded_face_is_always_ok(self):
        self.assertEqual(Face("Anything-Bold", "Type0", True, (1,)).severity, "ok")

    def test_a_standard_face_that_is_missing_is_a_warning(self):
        face = Face("Helvetica", "Type1", False, (1,))
        self.assertTrue(face.standard)
        self.assertEqual(face.severity, "warn")

    def test_a_real_face_with_no_program_is_a_defect(self):
        face = Face("Corporate Sans", "TrueType", False, (1, 2))
        self.assertFalse(face.standard)
        self.assertEqual(face.severity, "defect")


class AttributeTest(unittest.TestCase):
    def test_the_stack_that_names_the_face_is_found(self):
        stacks = stacks_from_vars(
            {"--mdp-body-font": '"Linux Libertine","Cambria",serif',
             "--mdp-heading-font": '"Inter","Segoe UI",sans-serif',
             "--mdp-mono-font": '"Cascadia Mono","Consolas",monospace'},
            "05-journal-serif")
        self.assertEqual(len(stacks), 3)
        self.assertEqual(attribute("Cambria-Bold", stacks), "05-journal-serif body text")
        self.assertEqual(attribute("SegoeUI-Semibold", stacks), "05-journal-serif headings")
        self.assertEqual(attribute("CascadiaMono", stacks), "05-journal-serif code")

    def test_a_face_no_stack_names_has_no_attribution(self):
        stacks = [Stack("01 body text", '"Linux Libertine","Times New Roman",serif')]
        self.assertEqual(attribute("Helvetica", stacks), "")

    def test_the_catalogue_offers_every_style_role(self):
        stacks = preflight.catalogue_stacks()
        labels = {item.label for item in stacks}
        self.assertIn("05-journal-serif body text", labels)
        self.assertIn("03-ledger-mono code", labels)
        self.assertGreaterEqual(len(stacks), 30)

    def test_a_generic_family_is_not_a_face(self):
        self.assertEqual(preflight.stack_faces("serif"), [])


# --------------------------------------------------------------------------- real PDFs
class ReadFontsTest(unittest.TestCase):
    def setUp(self):
        self.folder = _tempdir()
        self.addCleanup(shutil.rmtree, self.folder, True)

    def test_a_base14_font_is_reported_as_not_embedded(self):
        report = preflight.read(_pdf_base14(self.folder / "base14.pdf"))
        self.assertEqual(report.error, "", report.error)
        self.assertEqual([f.name for f in report.missing], ["Helvetica"])
        self.assertEqual(report.missing[0].pages, (1,))
        self.assertEqual(report.missing[0].severity, "warn")

    def test_an_embedded_font_is_not_reported(self):
        ttf = _system_ttf()
        if ttf is None:
            self.skipTest("no TrueType font on this machine to embed")
        report = preflight.read(_pdf_embedded(self.folder / "embedded.pdf", ttf))
        self.assertEqual(report.error, "", report.error)
        self.assertEqual(report.missing, [])
        self.assertEqual(len(report.faces), 1)
        self.assertTrue(report.faces[0].embedded)
        self.assertTrue(report.ok)

    def test_the_style_stack_that_asked_for_the_face_is_named(self):
        stacks = [Stack("demo body text", '"Helvetica","Arial",sans-serif')]
        report = preflight.read(_pdf_base14(self.folder / "named.pdf"), stacks=stacks)
        self.assertEqual(report.missing[0].asked_by, "demo body text")

    def test_an_unreadable_file_is_an_error_not_an_exception(self):
        broken = self.folder / "broken.pdf"
        broken.write_text("this is not a PDF at all\n", encoding="utf-8")
        report = preflight.read(broken)
        self.assertTrue(report.error)
        self.assertFalse(report.ok)
        self.assertIn("cannot be checked", report_text(report))

    def test_a_missing_file_is_an_error(self):
        report = preflight.read(self.folder / "nothing-here.pdf")
        self.assertEqual(report.error, "file not found")
        self.assertFalse(report.ok)


class ReadImagesTest(unittest.TestCase):
    def setUp(self):
        self.folder = _tempdir()
        self.addCleanup(shutil.rmtree, self.folder, True)

    def test_an_image_inside_a_placed_page_is_found_at_the_sheet_size(self):
        """The imposition places each logical page as a form XObject scaled into its cell;
        the resolution that matters is the one on the *sheet*, not on the logical page."""
        png = _png(self.folder / "tiny.png", 50, 50)
        logical = fitz.open()
        source = logical.new_page(width=595, height=842)
        source.insert_image(fitz.Rect(72, 72, 72 + 120.0 * 72.0 / 25.4,
                                      72 + 120.0 * 72.0 / 25.4), filename=str(png))
        sheet = fitz.open()
        page = sheet.new_page(width=595, height=842)
        # half the page into the same aspect: the cell scale is exactly 0.5
        page.show_pdf_page(fitz.Rect(100, 100, 100 + 297.5, 100 + 421), logical, 0)
        pdf = self.folder / "nested.pdf"
        sheet.save(str(pdf))
        sheet.close()
        logical.close()

        report = preflight.read(pdf)
        self.assertEqual(len(report.placements), 1)
        item = report.placements[0]
        # half the drawn size is twice the resolution: 50 px across 60 mm
        self.assertAlmostEqual(item.w_mm, 60.0, delta=0.5)
        self.assertAlmostEqual(item.dpi, 21.2, delta=0.5)

    def test_the_drawn_size_decides_the_resolution(self):
        png = _png(self.folder / "tiny.png", 50, 50)
        doc = fitz.open()
        page = doc.new_page()                       # A4 in points
        # 120 mm wide = 340.16 pt; the 50 px file has to cover it
        rect = fitz.Rect(72, 72, 72 + 120.0 * 72.0 / 25.4, 72 + 120.0 * 72.0 / 25.4)
        page.insert_image(rect, filename=str(png))
        pdf = self.folder / "image.pdf"
        doc.save(str(pdf))
        doc.close()

        report = preflight.read(pdf)
        self.assertEqual(len(report.placements), 1)
        item = report.placements[0]
        self.assertEqual((item.width_px, item.height_px), (50, 50))
        self.assertAlmostEqual(item.w_mm, 120.0, places=1)
        self.assertAlmostEqual(item.dpi, 10.6, places=1)
        self.assertEqual(item.severity, "defect")
        self.assertIn("50\u00d750 px", preflight.image_line(item))

    def test_rotated_image_reports_resolution_and_visible_region(self):
        png = _png(self.folder / "wide.png", 100, 50)
        path = self.folder / "rotated.pdf"
        with fitz.open() as pdf:
            page = pdf.new_page(width=200, height=300)
            page.insert_image(fitz.Rect(20, 40, 60, 120), filename=str(png), rotate=90)
            page.set_rotation(90)
            pdf.save(path)
        placement, = preflight.read(path).soft
        self.assertAlmostEqual(placement.dpi, 90)
        for actual, expected in zip(placement.region, (0.6, 0.1, 80 / 300, 0.2)):
            self.assertAlmostEqual(actual, expected)


# --------------------------------------------------------------------------- reporting
class ReportTextTest(unittest.TestCase):
    def test_the_counts_come_first_and_then_one_line_per_finding(self):
        report = Report(path="C:/tmp/x.pdf", pages=2,
                        faces=[Face("Helvetica", "Type1", False, (1, 2)),
                               Face("Verdana", "Type0", True, (1,))],
                        placements=[_placement(value=50.0)])
        text = report_text(report)
        first = text.splitlines()[1]
        self.assertIn("2 pages", first)
        self.assertIn("2 fonts (1 embedded, 1 not embedded)", first)
        self.assertIn("1 image (1 below 200 dpi)", first)
        self.assertEqual(len([ln for ln in text.splitlines() if ln.startswith("  warn")]), 1)
        self.assertEqual(len([ln for ln in text.splitlines() if ln.startswith("  defect")]), 1)
        self.assertIn("Result: 1 defect, 1 warning", text)

    def test_a_clean_pdf_says_so(self):
        report = Report(path="x.pdf", pages=1,
                        faces=[Face("Verdana", "Type0", True, (1,))],
                        placements=[_placement(value=300.0)])
        self.assertEqual(report.defects, [])
        self.assertIn("no findings", report_text(report))

    def test_the_json_holds_the_counts_and_the_findings(self):
        report = Report(path="x.pdf", pages=1,
                        faces=[Face("Helvetica", "Type1", False, (1,))],
                        placements=[_placement(value=50.0)])
        data = json.loads(json.dumps(report.as_dict()))
        self.assertEqual(data["summary"]["fonts"], 1)
        self.assertEqual(data["summary"]["not_embedded"], 1)
        self.assertEqual(data["summary"]["images_below_defect"], 1)
        self.assertEqual(data["fonts"][0]["face"], "Helvetica")
        self.assertEqual(len(data["image_findings"]), 1)
        self.assertFalse(data["ok"])


class PreflightProfileTest(unittest.TestCase):
    def sample_report(self):
        return Report(
            path="x.pdf", pages=2,
            faces=[Face("Helvetica", "Type1", False, (1,)),
                   Face("Verdana", "Type0", False, (2,)),
                   Face("Arial", "Type0", True, (1,))],
            placements=[_placement(page=1, value=50.0),
                        _placement(page=2, value=250.0),
                        _placement(page=2, value=350.0)])

    def test_office_profile_matches_default_findings(self):
        verdict = preflight.evaluate(self.sample_report(), "office")
        codes = [item.code for item in verdict.findings]
        self.assertEqual(codes, ["font.standard-14", "font.not-embedded",
                                 "image.below-floor"])
        severities = {item.code: item.severity for item in verdict.findings}
        self.assertEqual(severities["font.standard-14"], "warn")
        self.assertEqual(severities["font.not-embedded"], "block")
        self.assertEqual(severities["image.below-floor"], "block")
        self.assertFalse(verdict.ok)
        data = verdict.as_dict()
        self.assertEqual(data["profile"], "office")
        self.assertEqual(data["rules"]["image.below-floor"], "block")
        self.assertEqual(len(data["findings"]), 3)

    def test_proof_profile_downgrades_everything_to_warnings(self):
        verdict = preflight.evaluate(self.sample_report(), "proof")
        self.assertTrue(verdict.ok)
        self.assertEqual(verdict.blocked, [])
        self.assertEqual(len(verdict.warnings), 2)
        self.assertIn("Proof only", preflight.profile_text(verdict))

    def test_print_shop_profile_blocks_base14_and_soft_images(self):
        verdict = preflight.evaluate(self.sample_report(), "print-shop")
        codes = {(item.code, item.severity) for item in verdict.findings}
        self.assertIn(("font.standard-14", "block"), codes)
        self.assertIn(("font.not-embedded", "block"), codes)
        by_code = {item.code: item for item in verdict.findings}
        self.assertEqual(by_code["image.low-dpi"].severity, "warn")
        self.assertIn("below 300 dpi", by_code["image.low-dpi"].message)
        self.assertEqual(by_code["image.below-floor"].severity, "block")
        self.assertFalse(verdict.ok)

    def test_large_format_profile_thresholds_and_aliases(self):
        report = Report(path="x.pdf", pages=1,
                        placements=[_placement(value=100.0), _placement(page=2, value=50.0)])
        verdict = preflight.evaluate(report, preflight.profile("banner"))
        codes = [(item.code, item.severity) for item in verdict.findings]
        self.assertIn(("image.low-dpi", "warn"), codes)
        self.assertIn(("image.below-floor", "block"), codes)
        self.assertIs(preflight.profile("default"), preflight.PROFILES["office"])
        self.assertIs(preflight.profile("press"), preflight.PROFILES["print-shop"])
        with self.assertRaises(KeyError):
            preflight.profile("missing-profile")

    def test_unreadable_pdf_blocks_every_profile(self):
        report = Report(path="broken.pdf", error="not a PDF")
        verdict = preflight.evaluate(report, "proof")
        self.assertFalse(verdict.ok)
        self.assertEqual(verdict.findings[0].code, "pdf.unreadable")
        self.assertEqual(verdict.findings[0].severity, "block")


class BuildWarningsTest(unittest.TestCase):
    def test_a_clean_pdf_adds_no_warning(self):
        report = Report(path="x.pdf", pages=1,
                        faces=[Face("Verdana", "Type0", True, (1,))],
                        placements=[_placement(value=300.0)])
        self.assertEqual(build_warnings(report), [])

    def test_a_soft_image_becomes_one_warning(self):
        report = Report(path="x.pdf", pages=1, placements=[_placement(value=50.0)])
        lines = build_warnings(report)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("preflight: "))
        self.assertIn("dpi", lines[0])

    def test_the_list_is_capped_and_says_where_the_rest_is(self):
        report = Report(path="x.pdf", pages=9,
                        placements=[_placement(page=i + 1, value=50.0) for i in range(12)])
        lines = build_warnings(report, limit=8)
        self.assertEqual(len(lines), 9)                 # 8 findings + the pointer
        self.assertIn("4 more finding(s)", lines[-1])

    def test_an_unreadable_pdf_says_it_is_unverified(self):
        report = Report(path="x.pdf", error="PyMuPDF cannot open it (boom)")
        lines = build_warnings(report)
        self.assertEqual(len(lines), 1)
        self.assertIn("could not be checked", lines[0])
        self.assertIn("unverified", lines[0])


# --------------------------------------------------------------------------- build + CLI
def _build_document(folder: Path) -> tuple[Job, Path]:
    """A document with a 50 px image forced to 120 mm wide, built into `folder`."""
    _png(folder / "tiny.png", 50, 50)
    source = folder / "preflight.md"
    source.write_text(
        "# Preflight sample\n\n"
        "Body text, then a tiny picture stretched across the column.\n\n"
        "![Fifty pixels wide](tiny.png)\n\n"
        "More text after the picture.\n", encoding="utf-8")
    job = Job(inputs=[str(source)], mode="pages")
    job.output_dir = str(folder / "out")
    job.content.columns = 1
    job.sheet.reader_pdf = False
    job.sheet.page_numbers = "footer-center"
    job.css.style_id = "09-swiss-minimal"
    job.css.extra_css = ("img { width: 120mm !important; max-width: none !important;"
                         " height: auto !important; }")
    return job, source


@unittest.skipUnless(render_ok(), "no Chromium/Edge for rendering")
class BuildPreflightTest(unittest.TestCase):
    """`pipeline.build_file` reads its own output back and warns — without ever failing."""

    def test_a_stretched_image_is_reported_on_the_build(self):
        folder = _tempdir()
        self.addCleanup(shutil.rmtree, folder, True)
        job, source = _build_document(folder)
        from mdprint import pipeline
        result = pipeline.build_file(job, source)
        self.assertTrue(result.print_pdf, result.warnings)
        shown = [w for w in result.warnings if w.startswith("preflight: ")]
        self.assertEqual(len(shown), 2, result.warnings)
        image = next(w for w in shown if "px drawn at" in w)
        self.assertIn("page 1", image)
        self.assertIn("50\u00d750 px", image)
        # the page number is set in a PDF standard face, which is never embedded
        self.assertTrue([w for w in shown if "Helvetica" in w and "not embedded" in w], shown)

    def test_a_pymupdf_failure_warns_instead_of_ending_the_build(self):
        folder = _tempdir()
        self.addCleanup(shutil.rmtree, folder, True)
        job, source = _build_document(folder)
        from mdprint import pipeline
        with mock.patch.object(preflight, "read", side_effect=RuntimeError("boom")):
            result = pipeline.build_file(job, source)
        self.assertTrue(result.print_pdf, "a preflight crash must not fail the build")
        self.assertTrue([w for w in result.warnings
                         if "could not be checked (PyMuPDF error: boom)" in w],
                        result.warnings)


@unittest.skipUnless(render_ok(), "no Chromium/Edge for rendering")
class PreflightCliTest(unittest.TestCase):
    def setUp(self):
        self.folder = _tempdir()
        self.addCleanup(shutil.rmtree, self.folder, True)
        job, source = _build_document(self.folder)
        from mdprint import pipeline
        self.result = pipeline.build_file(job, source)
        self.pdf = Path(self.result.print_pdf)

    def test_the_subcommand_reports_the_findings_and_fails_on_a_defect(self):
        from mdprint.cli import main
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(["preflight", str(self.pdf)])
        text = buffer.getvalue()
        self.assertEqual(code, 1, text)
        self.assertIn("mdprint preflight", text)
        self.assertIn("px drawn at", text)
        self.assertIn(f"below {IMAGE_DPI_FAIL:.0f} dpi", text)
        self.assertIn("Fonts not embedded:", text)

    def test_json_is_machine_readable(self):
        from mdprint.cli import main
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(["preflight", str(self.pdf), "--json"])
        data = json.loads(buffer.getvalue())
        self.assertEqual(code, 1)
        self.assertEqual(data["summary"]["images_below_defect"], 1)
        finding = data["image_findings"][0]
        self.assertEqual(finding["page"], 1)
        self.assertEqual((finding["width_px"], finding["height_px"]), (50, 50))
        self.assertLess(finding["dpi"], IMAGE_DPI_FAIL)
        self.assertAlmostEqual(finding["drawn_mm"][0], 120.0, delta=1.0)

    def test_preflight_profile_switches_cli_policy(self):
        from mdprint.cli import main
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(["preflight", str(self.pdf), "--profile", "proof"])
        self.assertEqual(code, 0, buffer.getvalue())
        self.assertIn("profile:", buffer.getvalue())
        self.assertIn("Proof only", buffer.getvalue())
        self.assertIn("Result: OK", buffer.getvalue())
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(["preflight", str(self.pdf), "--profile", "print-shop", "--json"])
        self.assertEqual(code, 1)
        data = json.loads(buffer.getvalue())
        self.assertEqual(data["profile"]["profile"], "print-shop")
        self.assertFalse(data["profile"]["ok"])
        self.assertEqual(data["profile"]["blocked"], 2)
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(["preflight", str(self.pdf), "--profile", "office", "--fail-on-warning"])
        self.assertEqual(code, 1)

    def test_an_unreadable_file_exits_two(self):
        from mdprint.cli import main
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(["preflight", str(self.folder / "nope.pdf")])
        self.assertEqual(code, 2)
        self.assertIn("cannot read", buffer.getvalue())


class PreflightStockMarksBleedContentTest(unittest.TestCase):
    def test_new_profile_rules_report_stock_marks_bleed_and_content(self):
        report = Report(path="x.pdf", pages=2,
                        faces=[Face("Arial", "Type0", True, (1, 2))],
                        media_mm=[(210.0, 297.0), (148.0, 210.0)],
                        bleed_mm=0.0, marks=False,
                        content_issues=["text outside printable area"])
        verdict = preflight.evaluate(report, "print-shop")
        codes = {item.code: item for item in verdict.findings}
        self.assertEqual(codes["stock.page-size"].severity, "warn")
        self.assertIn("inconsistent page sizes", codes["stock.page-size"].message)
        self.assertEqual(codes["bleed.minimum"].severity, "warn")
        self.assertIn("3.0 mm", codes["bleed.minimum"].message)
        self.assertEqual(codes["marks.missing"].severity, "warn")
        self.assertEqual(codes["content.issue"].severity, "warn")
        data = verdict.as_dict()
        self.assertEqual(data["rules"]["stock.page-size"], "warn")
        self.assertEqual(data["rules"]["bleed.minimum"], "warn")
        self.assertEqual(data["rules"]["marks.missing"], "warn")
        self.assertEqual(data["rules"]["content.issue"], "warn")

    def test_consistent_stock_without_bleed_issue_is_clean_for_office(self):
        report = Report(path="x.pdf", pages=1, media_mm=[(210.0, 297.0)], bleed_mm=3.0)
        verdict = preflight.evaluate(report, "office")
        self.assertEqual(verdict.findings, [])
        self.assertTrue(verdict.ok)


if __name__ == "__main__":
    unittest.main()
