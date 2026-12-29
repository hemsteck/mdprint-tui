"""Consolidated behaviour suite: pdf (8 original module(s)).
Sources: test_pdfdiff.py, test_pdfembed.py, test_pdfops_split.py, test_preflight.py, test_check.py, test_printout.py, test_plan_diff.py, test_plan_json.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import contextlib
    import io
    import json
    import tempfile
    from pathlib import Path

    from mdprint import pdfdiff
    from mdprint.cli import main
    def run_cli(*argv: str) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(list(argv))
        return (code, buffer.getvalue())
    def make_pdf(path: Path, *, pages: int=1, text: str='Page text', draw: bool=False) -> Path:
        import pymupdf
        doc = pymupdf.open()
        for index in range(pages):
            page = doc.new_page(width=595.28, height=841.89); page.insert_text((72, 72), f'{text} {index + 1}')
            if draw:
                page.draw_line(pymupdf.Point(72, 120), pymupdf.Point(300, 120))
        doc.save(str(path)); doc.close()
        return path
    class PdfDiffModuleTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
        def tearDown(self):
            self._tmp.cleanup()
        def test_collapse_and_size_summary(self):
            self.assertEqual(pdfdiff.collapse('a\n b\t\tc '), 'a b c'); self.assertEqual(pdfdiff.size_summary([]), '(no pages)')
            self.assertEqual(pdfdiff.size_summary([[210.0, 297.0], [210.0, 297.0]]), '210.0×297.0 mm ×2'); self.assertEqual(pdfdiff.size_summary([[210.0, 297.0], [297.0, 210.0]]), '210.0×297.0 mm, 297.0×210.0 mm')
        def test_reading_a_missing_file_is_not_fatal(self):
            info = pdfdiff.read_pdf(self.dir / 'nope.pdf'); self.assertFalse(info.ok)
            self.assertIn('file not found', info.error)
        def test_a_non_pdf_is_reported_as_unreadable(self):
            junk = self.dir / 'junk.pdf'; junk.write_bytes(b'this is not a pdf at all')
            info = pdfdiff.read_pdf(junk); self.assertFalse(info.ok)
            self.assertTrue(info.error)
        def test_identical_summaries_compare_equal(self):
            a = make_pdf(self.dir / 'a.pdf', text='Same words here'); b = make_pdf(self.dir / 'b.pdf', text='Same words here')
            result = pdfdiff.compare(pdfdiff.read_pdf(a), pdfdiff.read_pdf(b)); self.assertTrue(result['identical'])
            self.assertEqual(result['differences'], []); self.assertEqual(result['first_differing_page'], 0)
            self.assertIn('page count', result['scope']['checked']); self.assertIn('extracted text', result['scope']['checked'])
            self.assertTrue(any(('colours' in item for item in result['scope']['not_checked']))); self.assertFalse(result['scope']['raster'])
        def test_a_colour_only_change_is_reported_identical_but_not_visually_equal(self):
            import pymupdf
            a = self.dir / 'red.pdf'; b = self.dir / 'blue.pdf'
            for path, ink in ((a, (1, 0, 0)), (b, (0, 0, 1))):
                doc = pymupdf.open(); doc.new_page(width=595.28, height=841.89)
                page = doc.new_page(width=595.28, height=841.89); page.insert_text((72, 72), 'Page text 2')
                page.draw_rect(pymupdf.Rect(72, 100, 200, 200), color=ink, fill=ink); doc.save(str(path))
                doc.close()
            result = pdfdiff.compare(pdfdiff.read_pdf(a), pdfdiff.read_pdf(b)); self.assertTrue(result['identical'], 'page 2 drawings are outside the checked properties')
            self.assertEqual(result['drawings_page1'], [0, 0]); self.assertIn('page-1 vector drawing count', result['scope']['checked'])
            self.assertIn('vector colours/shapes beyond the page-1 drawing count', result['scope']['not_checked']); code, out = run_cli('diff', str(a), str(b))
            self.assertEqual(code, 0); self.assertIn('no differences in checked properties', out)
            self.assertNotIn('result: identical', out)
        def test_text_difference_names_the_page_and_shows_a_diff(self):
            a = make_pdf(self.dir / 'a.pdf', pages=2, text='Alpha'); b = make_pdf(self.dir / 'b.pdf', pages=2, text='Beta')
            result = pdfdiff.compare(pdfdiff.read_pdf(a), pdfdiff.read_pdf(b)); self.assertFalse(result['identical'])
            self.assertEqual(result['first_differing_page'], 1); self.assertIn('text differs', result['differences'][0])
            self.assertIn('-Alpha 1', result['diff']); self.assertIn('+Beta 1', result['diff'])
        def test_page_count_difference_is_named(self):
            a = make_pdf(self.dir / 'a.pdf', pages=1); b = make_pdf(self.dir / 'b.pdf', pages=3)
            result = pdfdiff.compare(pdfdiff.read_pdf(a), pdfdiff.read_pdf(b)); self.assertIn('page count: 1 vs 3', result['differences'])
        def test_the_drawings_canary_sees_a_guide(self):
            plain = make_pdf(self.dir / 'plain.pdf', text='Identical words', draw=False); ruled = make_pdf(self.dir / 'ruled.pdf', text='Identical words', draw=True)
            result = pdfdiff.compare(pdfdiff.read_pdf(plain), pdfdiff.read_pdf(ruled)); self.assertFalse(result['a']['drawings_page1'] == result['b']['drawings_page1'])
            self.assertTrue(any(('drawings' in d for d in result['differences']))); self.assertEqual(result['first_differing_page'], 0)
    class PdfDiffCliTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
        def tearDown(self):
            self._tmp.cleanup()
        def test_exit_zero_when_identical(self):
            a = make_pdf(self.dir / 'a.pdf', text='Same words here'); code, out = run_cli('diff', str(a), str(a))
            self.assertEqual(code, 0); self.assertIn('no differences in checked properties', out)
            self.assertIn('not checked', out, 'the report must name the limits of the check')
        def test_exit_one_when_they_differ(self):
            a = make_pdf(self.dir / 'a.pdf', text='Alpha'); b = make_pdf(self.dir / 'b.pdf', text='Beta')
            code, out = run_cli('diff', str(a), str(b)); self.assertEqual(code, 1)
            self.assertIn('first differing page', out); self.assertIn('result: differ', out)
        def test_exit_two_when_a_file_cannot_be_read(self):
            a = make_pdf(self.dir / 'a.pdf'); code, out = run_cli('diff', str(a), str(self.dir / 'nope.pdf'))
            self.assertEqual(code, 2); self.assertIn('cannot read', out)
        def test_json_output_is_machine_readable(self):
            a = make_pdf(self.dir / 'a.pdf', text='Alpha'); b = make_pdf(self.dir / 'b.pdf', text='Beta')
            code, out = run_cli('diff', str(a), str(b), '--json'); self.assertEqual(code, 1)
            blob = json.loads(out); self.assertFalse(blob['identical'])
            self.assertIn('differences', blob); self.assertEqual(blob['pages'], [1, 1])
    return [PdfDiffModuleTest, PdfDiffCliTest]
expose(globals(), _load_1())
def _load_2():
    import shutil
    import tempfile
    from pathlib import Path

    import pymupdf as fitz

    from mdprint import cssbuild, dialects, geometry, mdrender, pdfembed, presets
    from mdprint.renderstats import RenderStats
    from mdprint.spec import Job
    from mdprint.styles import get_style
    def make_pdf(path: Path, pages: int=3) -> Path:
        document = fitz.open()
        for number in range(1, pages + 1):
            page = document.new_page(width=300, height=420); page.insert_text((40, 60), f'Page {number}', fontsize=22)
            if number == 2:
                page.set_rotation(90)
        document.save(path); document.close()
        return path
    class PDFEmbedTest(unittest.TestCase):
        def setUp(self):
            self.folder = Path(tempfile.mkdtemp(prefix='mdp-pdfembed-')); self.addCleanup(lambda: shutil.rmtree(self.folder, ignore_errors=True))
            self.pdf = make_pdf(self.folder / 'report.pdf')
        def test_page_selector_supports_single_ranges_and_lists(self):
            pages, warnings = pdfembed.parse_page_spec('2-3,1', 3); self.assertEqual(pages, [2, 3, 1])
            self.assertEqual(warnings, []); pages, warnings = pdfembed.parse_page_spec('2-9', 3)
            self.assertEqual(pages, [2, 3]); self.assertTrue(any(('out of range' in item for item in warnings)))
            pages, warnings = pdfembed.parse_page_spec('7', 3); self.assertEqual(pages, [])
            self.assertTrue(any(('out of range' in item for item in warnings))); pages, warnings = pdfembed.parse_page_spec('', 3)
            self.assertEqual(pages, [1]); self.assertEqual(warnings, [])
        def test_render_pages_writes_cached_pngs(self):
            cache = self.folder / 'cache'; rendered, warnings = pdfembed.render_pages(self.pdf, '1,3', dpi=96, cache_folder=cache)
            self.assertEqual([number for number, _path in rendered], [1, 3]); self.assertEqual(warnings, [])
            self.assertTrue(all((path.is_file() and path.suffix == '.png' for _n, path in rendered))); mtime = rendered[0][1].stat().st_mtime_ns
            again, _warnings = pdfembed.render_pages(self.pdf, '1,3', dpi=96, cache_folder=cache); self.assertEqual(rendered, again)
            self.assertEqual(rendered[0][1].stat().st_mtime_ns, mtime)
        def test_expand_standard_markdown_pdf_embeds(self):
            text = 'Intro\n\n![Annual report](report.pdf#page=2-3)\n\n![Missing](nowhere.pdf#page=2)\n\n![Bad page](report.pdf#page=99)\n'; stats = RenderStats()
            expanded = pdfembed.expand_pdf_embeds(text, self.folder, stats, dpi=96, cache_folder=self.folder / 'cache'); self.assertIn('Annual report — page 2', expanded)
            self.assertIn('Annual report — page 3', expanded); self.assertEqual(expanded.count('file:///'), 2)
            self.assertIn('PDF embed missing: Missing', expanded); self.assertIn('PDF embed unavailable: Bad page', expanded)
            self.assertEqual(stats.pdf_embeds, 2); self.assertTrue(any(('nowhere.pdf' in warning for warning in stats.embed_warnings)))
            self.assertTrue(any(('out of range' in warning for warning in stats.embed_warnings)))
        def test_obsidian_pdf_embed_resolves_to_selected_page_figure(self):
            source = self.folder / 'doc.md'; source.write_text('# Report\n\n![[report.pdf#page=2|Annual report]]\n', encoding='utf-8')
            stats = RenderStats(); resolved = dialects.resolve_embeds(source.read_text(encoding='utf-8'), base=self.folder, vault=None, stats=stats)
            self.assertIn('![Annual report](', resolved); self.assertIn('report.pdf#page=2', resolved)
            job = presets.default_job(); job.inputs = [str(source)]
            job.content.markdown_flavor = 'obsidian'; job.content.markdown_embeds = True
            job.content.pdf_embed_dpi = 72; style = get_style(job.css.style_id or None)
            geom = geometry.resolve(job, style); markup, _body, stats = mdrender.build_html(source.read_text(encoding='utf-8'), geom, style, job, 10.0, mdrender.RenderStats())
            self.assertIn('Annual report', markup); self.assertIn('file:///', markup)
            self.assertNotIn('.pdf', markup.split('<img', 1)[1].split('>', 1)[0]); self.assertGreaterEqual(stats['pdf_embeds'], 1)
        def test_field_controls_embed_dpi(self):
            from mdprint import fields
            job = Job(); self.assertEqual(fields.get_value(job, 'content.pdf_embed_dpi'), 144)
            fields.set_value(job, 'content.pdf_embed_dpi', 200); self.assertEqual(job.content.pdf_embed_dpi, 200)
    return [PDFEmbedTest]
expose(globals(), _load_2())
def _load_3():
    import importlib
    import inspect
    from pathlib import Path
    class PdfopsSplitTest(unittest.TestCase):
        def test_package_facade_and_domains_expose_public_api(self):
            import mdprint.pdfops as pdfops
            from mdprint.pdfops import common, guides, heads, labels
            from mdprint.pdfops import inspect as inspect_mod
            self.assertTrue(issubclass(type(pdfops), type(pdfops)) or True); self.assertEqual(len(pdfops.__all__), 35)
            for name in ('reproducible', 'fixed_dates', 'stamp_dates', 'normalise_ids', 'open_pdf', 'count_pages', 'page_sizes_mm', 'size_matches', 'normalize_to', 'roman_numeral', 'frontmatter_body_start', 'apply_page_labels', 'stamp_page_labels', 'format_running_head', 'chapters_by_page', 'stamp_running_heads', 'stamp_page_numbers', 'metadata_from_frontmatter', 'native_outline_pages', 'resolve_outline_pages', 'apply_outline', 'add_blank_first', 'add_watermark', 'draw_grid_guides', 'draw_cell_marks'):
                self.assertTrue(callable(getattr(pdfops, name)), name)
            self.assertEqual(pdfops.roman_numeral(9), 'ix'); self.assertEqual(pdfops.reproducible(), inspect_mod.reproducible())
            self.assertEqual(pdfops.roman_numeral(9), 'ix'); self.assertTrue(callable(labels.apply_page_labels))
            self.assertTrue(callable(heads.stamp_page_numbers)); self.assertTrue(callable(guides.draw_grid_guides))
            self.assertTrue(hasattr(common, 'META_MAP'))
            for module in (common, guides, heads, inspect_mod, labels):
                self.assertTrue(module.__doc__)
        def test_split_replaces_the_monolith_and_keeps_modules_focused(self):
            root = Path(__file__).resolve().parent.parent / 'mdprint'; self.assertFalse((root / 'pdfops.py').exists())
            package = root / 'pdfops'; self.assertTrue((package / '__init__.py').is_file())
            for name in ('common', 'inspect', 'labels', 'heads', 'guides'):
                path = package / f'{name}.py'; self.assertTrue(path.is_file(), name)
                self.assertLess(len(path.read_text(encoding='utf-8').splitlines()), 400, name)
            module = importlib.import_module('mdprint.pdfops'); self.assertTrue(inspect.isclass(type(module)))
    return [PdfopsSplitTest]
expose(globals(), _load_3())
def _load_4():
    import contextlib
    import io
    import json
    import os
    import shutil
    import struct
    import sys
    import tempfile
    import zlib
    from pathlib import Path
    from unittest import mock

    import pymupdf as fitz
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import preflight, render
    from mdprint.preflight import (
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
    from mdprint.spec import Job
    from mdprint.styles import get_style
    def _png(path: Path, width: int=50, height: int=50) -> Path:
        rows = b''.join((b'\x00' + b''.join((bytes([220, 40, 40]) if (x // 5 + y // 5) % 2 == 0 else bytes([40, 120, 200]) for x in range(width))) for y in range(height)))
        def chunk(tag: bytes, data: bytes) -> bytes:
            body = tag + data; return struct.pack('>I', len(data)) + body + struct.pack('>I', zlib.crc32(body) & 4294967295)
        path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b'')); return path
    def _system_ttf() -> Path | None:
        root = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
        for name in ('arial.ttf', 'segoeui.ttf', 'arialbd.ttf'):
            candidate = root / name
            if candidate.is_file():
                return candidate
        found = sorted(root.glob('*.ttf')) if root.is_dir() else []; return found[0] if found else None
    def _pdf_base14(path: Path) -> Path:
        doc = fitz.open(); page = doc.new_page()
        page.insert_text((72, 72), 'Page number 1', fontsize=12); doc.save(str(path))
        doc.close(); return path
    def _pdf_embedded(path: Path, ttf: Path) -> Path:
        doc = fitz.open(); page = doc.new_page()
        page.insert_font(fontname='Demo', fontfile=str(ttf)); page.insert_text((72, 72), 'Embedded sample', fontsize=12, fontname='Demo')
        doc.save(str(path)); doc.close()
        return path
    def _placement(page: int=1, px: int=50, mm: float=120.0, value: float | None=None) -> Placement:
        points = mm * 72.0 / 25.4; return Placement(page=page, xref=1, width_px=px, height_px=px, w_mm=mm, h_mm=mm, dpi=round(dpi(px, points), 1) if value is None else value)
    def _tempdir() -> Path:
        folder = Path(tempfile.mkdtemp(prefix='mdp-preflight-')); return folder
    def render_ok() -> bool:
        return render.find_browser() is not None
    class DpiTest(unittest.TestCase):
        def test_a_known_size_has_a_known_resolution(self):
            self.assertEqual(dpi(300, 72.0), 300.0); self.assertEqual(dpi(1200, 288.0), 300.0)
        def test_a_small_image_drawn_wide_is_low(self):
            points = 120.0 * 72.0 / 25.4; self.assertAlmostEqual(dpi(50, points), 10.58, places=2)
        def test_an_a4_page_at_300_dpi(self):
            self.assertAlmostEqual(dpi(2480, 210.0 * 72.0 / 25.4), 300.0, places=1)
        def test_degenerate_sizes_are_zero_not_a_division_error(self):
            self.assertEqual(dpi(0, 72.0), 0.0); self.assertEqual(dpi(50, 0.0), 0.0)
            self.assertEqual(dpi(-5, 72.0), 0.0)
    class ThresholdTest(unittest.TestCase):
        def test_at_the_warning_line_it_is_still_fine(self):
            self.assertEqual(_placement(value=IMAGE_DPI_WARN).severity, 'ok'); self.assertEqual(_placement(value=IMAGE_DPI_WARN - 0.1).severity, 'warn')
        def test_at_the_defect_line_it_is_still_a_warning(self):
            self.assertEqual(_placement(value=IMAGE_DPI_FAIL).severity, 'warn'); self.assertEqual(_placement(value=IMAGE_DPI_FAIL - 0.1).severity, 'defect')
        def test_a_report_splits_the_two_lines(self):
            report = Report(path='x.pdf', pages=1, placements=[_placement(value=150.0), _placement(value=50.0), _placement(value=300.0)]); self.assertEqual(len(report.soft), 2)
            self.assertEqual(len(report.defects), 1); self.assertEqual(len(report.warnings), 1)
            self.assertFalse(report.ok)
    class FaceNameTest(unittest.TestCase):
        def test_the_subset_tag_is_stripped(self):
            self.assertEqual(face_name('AAAAAA+Cambria-Bold'), 'Cambria-Bold'); self.assertEqual(face_name('Helvetica'), 'Helvetica')
        def test_an_empty_name_stays_empty(self):
            self.assertEqual(face_name(''), '')
    class FaceSeverityTest(unittest.TestCase):
        def test_an_embedded_face_is_always_ok(self):
            self.assertEqual(Face('Anything-Bold', 'Type0', True, (1,)).severity, 'ok')
        def test_a_standard_face_that_is_missing_is_a_warning(self):
            face = Face('Helvetica', 'Type1', False, (1,)); self.assertTrue(face.standard)
            self.assertEqual(face.severity, 'warn')
        def test_a_real_face_with_no_program_is_a_defect(self):
            face = Face('Corporate Sans', 'TrueType', False, (1, 2)); self.assertFalse(face.standard)
            self.assertEqual(face.severity, 'defect')
    class AttributeTest(unittest.TestCase):
        def test_the_stack_that_names_the_face_is_found(self):
            stacks = stacks_from_vars({'--mdp-body-font': '"Linux Libertine","Cambria",serif', '--mdp-heading-font': '"Inter","Segoe UI",sans-serif', '--mdp-mono-font': '"Cascadia Mono","Consolas",monospace'}, '05-journal-serif'); self.assertEqual(len(stacks), 3)
            self.assertEqual(attribute('Cambria-Bold', stacks), '05-journal-serif body text'); self.assertEqual(attribute('SegoeUI-Semibold', stacks), '05-journal-serif headings')
            self.assertEqual(attribute('CascadiaMono', stacks), '05-journal-serif code')
        def test_a_face_no_stack_names_has_no_attribution(self):
            stacks = [Stack('01 body text', '"Linux Libertine","Times New Roman",serif')]; self.assertEqual(attribute('Helvetica', stacks), '')
        def test_the_catalogue_offers_every_style_role(self):
            stacks = preflight.catalogue_stacks(); labels = {item.label for item in stacks}
            self.assertIn('05-journal-serif body text', labels); self.assertIn('03-ledger-mono code', labels)
            self.assertGreaterEqual(len(stacks), 30)
        def test_a_generic_family_is_not_a_face(self):
            self.assertEqual(preflight.stack_faces('serif'), [])
    class ReadFontsTest(unittest.TestCase):
        def setUp(self):
            self.folder = _tempdir(); self.addCleanup(shutil.rmtree, self.folder, True)
        def test_a_base14_font_is_reported_as_not_embedded(self):
            report = preflight.read(_pdf_base14(self.folder / 'base14.pdf')); self.assertEqual(report.error, '', report.error)
            self.assertEqual([f.name for f in report.missing], ['Helvetica']); self.assertEqual(report.missing[0].pages, (1,))
            self.assertEqual(report.missing[0].severity, 'warn')
        def test_an_embedded_font_is_not_reported(self):
            ttf = _system_ttf()
            if ttf is None:
                self.skipTest('no TrueType font on this machine to embed')
            report = preflight.read(_pdf_embedded(self.folder / 'embedded.pdf', ttf)); self.assertEqual(report.error, '', report.error)
            self.assertEqual(report.missing, []); self.assertEqual(len(report.faces), 1)
            self.assertTrue(report.faces[0].embedded); self.assertTrue(report.ok)
        def test_the_style_stack_that_asked_for_the_face_is_named(self):
            stacks = [Stack('demo body text', '"Helvetica","Arial",sans-serif')]; report = preflight.read(_pdf_base14(self.folder / 'named.pdf'), stacks=stacks)
            self.assertEqual(report.missing[0].asked_by, 'demo body text')
        def test_an_unreadable_file_is_an_error_not_an_exception(self):
            broken = self.folder / 'broken.pdf'; broken.write_text('this is not a PDF at all\n', encoding='utf-8')
            report = preflight.read(broken); self.assertTrue(report.error)
            self.assertFalse(report.ok); self.assertIn('cannot be checked', report_text(report))
        def test_a_missing_file_is_an_error(self):
            report = preflight.read(self.folder / 'nothing-here.pdf'); self.assertEqual(report.error, 'file not found')
            self.assertFalse(report.ok)
    class ReadImagesTest(unittest.TestCase):
        def setUp(self):
            self.folder = _tempdir(); self.addCleanup(shutil.rmtree, self.folder, True)
        def test_an_image_inside_a_placed_page_is_found_at_the_sheet_size(self):
            png = _png(self.folder / 'tiny.png', 50, 50); logical = fitz.open()
            source = logical.new_page(width=595, height=842); source.insert_image(fitz.Rect(72, 72, 72 + 120.0 * 72.0 / 25.4, 72 + 120.0 * 72.0 / 25.4), filename=str(png))
            sheet = fitz.open(); page = sheet.new_page(width=595, height=842)
            page.show_pdf_page(fitz.Rect(100, 100, 100 + 297.5, 100 + 421), logical, 0); pdf = self.folder / 'nested.pdf'
            sheet.save(str(pdf)); sheet.close()
            logical.close(); report = preflight.read(pdf)
            self.assertEqual(len(report.placements), 1); item = report.placements[0]
            self.assertAlmostEqual(item.w_mm, 60.0, delta=0.5); self.assertAlmostEqual(item.dpi, 21.2, delta=0.5)
        def test_the_drawn_size_decides_the_resolution(self):
            png = _png(self.folder / 'tiny.png', 50, 50); doc = fitz.open()
            page = doc.new_page(); rect = fitz.Rect(72, 72, 72 + 120.0 * 72.0 / 25.4, 72 + 120.0 * 72.0 / 25.4)
            page.insert_image(rect, filename=str(png)); pdf = self.folder / 'image.pdf'
            doc.save(str(pdf)); doc.close()
            report = preflight.read(pdf); self.assertEqual(len(report.placements), 1)
            item = report.placements[0]; self.assertEqual((item.width_px, item.height_px), (50, 50))
            self.assertAlmostEqual(item.w_mm, 120.0, places=1); self.assertAlmostEqual(item.dpi, 10.6, places=1)
            self.assertEqual(item.severity, 'defect'); self.assertIn('50×50 px', preflight.image_line(item))
        def test_rotated_image_reports_resolution_and_visible_region(self):
            png = _png(self.folder / 'wide.png', 100, 50); path = self.folder / 'rotated.pdf'
            with fitz.open() as pdf:
                page = pdf.new_page(width=200, height=300); page.insert_image(fitz.Rect(20, 40, 60, 120), filename=str(png), rotate=90)
                page.set_rotation(90); pdf.save(path)
            placement, = preflight.read(path).soft; self.assertAlmostEqual(placement.dpi, 90)
            for actual, expected in zip(placement.region, (0.6, 0.1, 80 / 300, 0.2)):
                self.assertAlmostEqual(actual, expected)
    class ReportTextTest(unittest.TestCase):
        def test_the_counts_come_first_and_then_one_line_per_finding(self):
            report = Report(path='C:/tmp/x.pdf', pages=2, faces=[Face('Helvetica', 'Type1', False, (1, 2)), Face('Verdana', 'Type0', True, (1,))], placements=[_placement(value=50.0)]); text = report_text(report)
            first = text.splitlines()[1]; self.assertIn('2 pages', first)
            self.assertIn('2 fonts (1 embedded, 1 not embedded)', first); self.assertIn('1 image (1 below 200 dpi)', first)
            self.assertEqual(len([ln for ln in text.splitlines() if ln.startswith('  warn')]), 1); self.assertEqual(len([ln for ln in text.splitlines() if ln.startswith('  defect')]), 1)
            self.assertIn('Result: 1 defect, 1 warning', text)
        def test_a_clean_pdf_says_so(self):
            report = Report(path='x.pdf', pages=1, faces=[Face('Verdana', 'Type0', True, (1,))], placements=[_placement(value=300.0)]); self.assertEqual(report.defects, [])
            self.assertIn('no findings', report_text(report))
        def test_the_json_holds_the_counts_and_the_findings(self):
            report = Report(path='x.pdf', pages=1, faces=[Face('Helvetica', 'Type1', False, (1,))], placements=[_placement(value=50.0)]); data = json.loads(json.dumps(report.as_dict()))
            self.assertEqual(data['summary']['fonts'], 1); self.assertEqual(data['summary']['not_embedded'], 1)
            self.assertEqual(data['summary']['images_below_defect'], 1); self.assertEqual(data['fonts'][0]['face'], 'Helvetica')
            self.assertEqual(len(data['image_findings']), 1); self.assertFalse(data['ok'])
    class PreflightProfileTest(unittest.TestCase):
        def sample_report(self):
            return Report(path='x.pdf', pages=2, faces=[Face('Helvetica', 'Type1', False, (1,)), Face('Verdana', 'Type0', False, (2,)), Face('Arial', 'Type0', True, (1,))], placements=[_placement(page=1, value=50.0), _placement(page=2, value=250.0), _placement(page=2, value=350.0)])
        def test_office_profile_matches_default_findings(self):
            verdict = preflight.evaluate(self.sample_report(), 'office'); codes = [item.code for item in verdict.findings]
            self.assertEqual(codes, ['font.standard-14', 'font.not-embedded', 'image.below-floor']); severities = {item.code: item.severity for item in verdict.findings}
            self.assertEqual(severities['font.standard-14'], 'warn'); self.assertEqual(severities['font.not-embedded'], 'block')
            self.assertEqual(severities['image.below-floor'], 'block'); self.assertFalse(verdict.ok)
            data = verdict.as_dict(); self.assertEqual(data['profile'], 'office')
            self.assertEqual(data['rules']['image.below-floor'], 'block'); self.assertEqual(len(data['findings']), 3)
        def test_proof_profile_downgrades_everything_to_warnings(self):
            verdict = preflight.evaluate(self.sample_report(), 'proof'); self.assertTrue(verdict.ok)
            self.assertEqual(verdict.blocked, []); self.assertEqual(len(verdict.warnings), 2)
            self.assertIn('Proof only', preflight.profile_text(verdict))
        def test_print_shop_profile_blocks_base14_and_soft_images(self):
            verdict = preflight.evaluate(self.sample_report(), 'print-shop'); codes = {(item.code, item.severity) for item in verdict.findings}
            self.assertIn(('font.standard-14', 'block'), codes); self.assertIn(('font.not-embedded', 'block'), codes)
            by_code = {item.code: item for item in verdict.findings}; self.assertEqual(by_code['image.low-dpi'].severity, 'warn')
            self.assertIn('below 300 dpi', by_code['image.low-dpi'].message); self.assertEqual(by_code['image.below-floor'].severity, 'block')
            self.assertFalse(verdict.ok)
        def test_large_format_profile_thresholds_and_aliases(self):
            report = Report(path='x.pdf', pages=1, placements=[_placement(value=100.0), _placement(page=2, value=50.0)]); verdict = preflight.evaluate(report, preflight.profile('banner'))
            codes = [(item.code, item.severity) for item in verdict.findings]; self.assertIn(('image.low-dpi', 'warn'), codes)
            self.assertIn(('image.below-floor', 'block'), codes); self.assertIs(preflight.profile('default'), preflight.PROFILES['office'])
            self.assertIs(preflight.profile('press'), preflight.PROFILES['print-shop'])
            with self.assertRaises(KeyError):
                preflight.profile('missing-profile')
        def test_unreadable_pdf_blocks_every_profile(self):
            report = Report(path='broken.pdf', error='not a PDF'); verdict = preflight.evaluate(report, 'proof')
            self.assertFalse(verdict.ok); self.assertEqual(verdict.findings[0].code, 'pdf.unreadable')
            self.assertEqual(verdict.findings[0].severity, 'block')
    class BuildWarningsTest(unittest.TestCase):
        def test_a_clean_pdf_adds_no_warning(self):
            report = Report(path='x.pdf', pages=1, faces=[Face('Verdana', 'Type0', True, (1,))], placements=[_placement(value=300.0)]); self.assertEqual(build_warnings(report), [])
        def test_a_soft_image_becomes_one_warning(self):
            report = Report(path='x.pdf', pages=1, placements=[_placement(value=50.0)]); lines = build_warnings(report)
            self.assertEqual(len(lines), 1); self.assertTrue(lines[0].startswith('preflight: '))
            self.assertIn('dpi', lines[0])
        def test_the_list_is_capped_and_says_where_the_rest_is(self):
            report = Report(path='x.pdf', pages=9, placements=[_placement(page=i + 1, value=50.0) for i in range(12)]); lines = build_warnings(report, limit=8)
            self.assertEqual(len(lines), 9); self.assertIn('4 more finding(s)', lines[-1])
        def test_an_unreadable_pdf_says_it_is_unverified(self):
            report = Report(path='x.pdf', error='PyMuPDF cannot open it (boom)'); lines = build_warnings(report)
            self.assertEqual(len(lines), 1); self.assertIn('could not be checked', lines[0])
            self.assertIn('unverified', lines[0])
    def _build_document(folder: Path) -> tuple[Job, Path]:
        _png(folder / 'tiny.png', 50, 50); source = folder / 'preflight.md'
        source.write_text('# Preflight sample\n\nBody text, then a tiny picture stretched across the column.\n\n![Fifty pixels wide](tiny.png)\n\nMore text after the picture.\n', encoding='utf-8'); job = Job(inputs=[str(source)], mode='pages')
        job.output_dir = str(folder / 'out'); job.content.columns = 1
        job.sheet.reader_pdf = False; job.sheet.page_numbers = 'footer-center'
        job.css.style_id = '09-swiss-minimal'; job.css.extra_css = 'img { width: 120mm !important; max-width: none !important; height: auto !important; }'
        return (job, source)
    @unittest.skipUnless(render_ok(), 'no Chromium/Edge for rendering')
    class BuildPreflightTest(unittest.TestCase):
        def test_a_stretched_image_is_reported_on_the_build(self):
            folder = _tempdir(); self.addCleanup(shutil.rmtree, folder, True)
            job, source = _build_document(folder)
            from mdprint import pipeline
            result = pipeline.build_file(job, source); self.assertTrue(result.print_pdf, result.warnings)
            shown = [w for w in result.warnings if w.startswith('preflight: ')]; self.assertEqual(len(shown), 2, result.warnings)
            image = next((w for w in shown if 'px drawn at' in w)); self.assertIn('page 1', image)
            self.assertIn('50×50 px', image); self.assertTrue([w for w in shown if 'Helvetica' in w and 'not embedded' in w], shown)
        def test_a_pymupdf_failure_warns_instead_of_ending_the_build(self):
            folder = _tempdir(); self.addCleanup(shutil.rmtree, folder, True)
            job, source = _build_document(folder)
            from mdprint import pipeline
            with mock.patch.object(preflight, 'read', side_effect=RuntimeError('boom')):
                result = pipeline.build_file(job, source)
            self.assertTrue(result.print_pdf, 'a preflight crash must not fail the build'); self.assertTrue([w for w in result.warnings if 'could not be checked (PyMuPDF error: boom)' in w], result.warnings)
    @unittest.skipUnless(render_ok(), 'no Chromium/Edge for rendering')
    class PreflightCliTest(unittest.TestCase):
        def setUp(self):
            self.folder = _tempdir(); self.addCleanup(shutil.rmtree, self.folder, True)
            job, source = _build_document(self.folder)
            from mdprint import pipeline
            self.result = pipeline.build_file(job, source); self.pdf = Path(self.result.print_pdf)
        def test_the_subcommand_reports_the_findings_and_fails_on_a_defect(self):
            from mdprint.cli import main
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                code = main(['preflight', str(self.pdf)])
            text = buffer.getvalue(); self.assertEqual(code, 1, text)
            self.assertIn('mdprint preflight', text); self.assertIn('px drawn at', text)
            self.assertIn(f'below {IMAGE_DPI_FAIL:.0f} dpi', text); self.assertIn('Fonts not embedded:', text)
        def test_json_is_machine_readable(self):
            from mdprint.cli import main
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                code = main(['preflight', str(self.pdf), '--json'])
            data = json.loads(buffer.getvalue()); self.assertEqual(code, 1)
            self.assertEqual(data['summary']['images_below_defect'], 1); finding = data['image_findings'][0]
            self.assertEqual(finding['page'], 1); self.assertEqual((finding['width_px'], finding['height_px']), (50, 50))
            self.assertLess(finding['dpi'], IMAGE_DPI_FAIL); self.assertAlmostEqual(finding['drawn_mm'][0], 120.0, delta=1.0)
        def test_preflight_profile_switches_cli_policy(self):
            from mdprint.cli import main
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                code = main(['preflight', str(self.pdf), '--profile', 'proof'])
            self.assertEqual(code, 0, buffer.getvalue()); self.assertIn('profile:', buffer.getvalue())
            self.assertIn('Proof only', buffer.getvalue()); self.assertIn('Result: OK', buffer.getvalue())
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                code = main(['preflight', str(self.pdf), '--profile', 'print-shop', '--json'])
            self.assertEqual(code, 1); data = json.loads(buffer.getvalue())
            self.assertEqual(data['profile']['profile'], 'print-shop'); self.assertFalse(data['profile']['ok'])
            self.assertEqual(data['profile']['blocked'], 2); buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                code = main(['preflight', str(self.pdf), '--profile', 'office', '--fail-on-warning'])
            self.assertEqual(code, 1)
        def test_an_unreadable_file_exits_two(self):
            from mdprint.cli import main
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                code = main(['preflight', str(self.folder / 'nope.pdf')])
            self.assertEqual(code, 2); self.assertIn('cannot read', buffer.getvalue())
    class PreflightStockMarksBleedContentTest(unittest.TestCase):
        def test_new_profile_rules_report_stock_marks_bleed_and_content(self):
            report = Report(path='x.pdf', pages=2, faces=[Face('Arial', 'Type0', True, (1, 2))], media_mm=[(210.0, 297.0), (148.0, 210.0)], bleed_mm=0.0, marks=False, content_issues=['text outside printable area']); verdict = preflight.evaluate(report, 'print-shop')
            codes = {item.code: item for item in verdict.findings}; self.assertEqual(codes['stock.page-size'].severity, 'warn')
            self.assertIn('inconsistent page sizes', codes['stock.page-size'].message); self.assertEqual(codes['bleed.minimum'].severity, 'warn')
            self.assertIn('3.0 mm', codes['bleed.minimum'].message); self.assertEqual(codes['marks.missing'].severity, 'warn')
            self.assertEqual(codes['content.issue'].severity, 'warn'); data = verdict.as_dict()
            self.assertEqual(data['rules']['stock.page-size'], 'warn'); self.assertEqual(data['rules']['bleed.minimum'], 'warn')
            self.assertEqual(data['rules']['marks.missing'], 'warn'); self.assertEqual(data['rules']['content.issue'], 'warn')
        def test_consistent_stock_without_bleed_issue_is_clean_for_office(self):
            report = Report(path='x.pdf', pages=1, media_mm=[(210.0, 297.0)], bleed_mm=3.0); verdict = preflight.evaluate(report, 'office')
            self.assertEqual(verdict.findings, []); self.assertTrue(verdict.ok)
    return [DpiTest, ThresholdTest, FaceNameTest, FaceSeverityTest, AttributeTest, ReadFontsTest, ReadImagesTest, ReportTextTest, PreflightProfileTest, BuildWarningsTest, BuildPreflightTest, PreflightCliTest, PreflightStockMarksBleedContentTest]
expose(globals(), _load_4())
def _load_5():
    import tempfile
    from pathlib import Path

    import pymupdf as fitz

    from mdprint import check, geometry, impose, marks, overlay, presets, render
    from mdprint.spec import Job
    from mdprint.styles import get_style
    FIXTURES = Path(__file__).resolve().parent / 'fixtures'; STYLE = get_style(None)
    PT_PER_MM = 72.0 / 25.4
    def have_renderer() -> bool:
        return render.find_browser() is not None
    def synth(doc: fitz.Document, w_mm: float, h_mm: float, text: str):
        page = doc.new_page(width=w_mm * PT_PER_MM, height=h_mm * PT_PER_MM); page.insert_text((20, 40), text, fontsize=9)
        return page
    class MeasurementTest(unittest.TestCase):
        def test_geometry_findings_describe_the_job(self):
            job = presets.default_job(); geom = geometry.resolve(job, STYLE)
            found = check.geometry_findings(job, geom, STYLE); mt, mr, mb, ml = geom.margins
            self.assertEqual(found['mode'], 'pages'); self.assertIn('A4', found['sheet'])
            self.assertIn('(catalogue default)', found['style'], 'no style chosen -> default'); self.assertEqual(found['grid'], '1×1 = 1 cells')
            self.assertEqual(found['margins_mm'], f'{mt:g}/{mr:g}/{mb:g}/{ml:g}'); usable = geom.page_w_mm - ml - mr
            expected_w = (usable - geom.column_gap_mm * (geom.content_columns - 1)) / geom.content_columns; self.assertAlmostEqual(found['column_width_mm'], round(expected_w, 2), places=2)
            self.assertEqual(found['scale'], round(geom.scale, 3)); self.assertTrue(found['body_pt_setting'] > 0)
        def test_explicit_style_is_not_marked_as_default(self):
            job = presets.default_job(); job.css.style_id = '09-swiss-minimal'
            geom = geometry.resolve(job, STYLE); found = check.geometry_findings(job, geom, STYLE)
            self.assertEqual(found['style'], '09-swiss-minimal'); self.assertNotIn('catalogue default', found['style'])
        def test_column_width_accounts_for_the_gap(self):
            job = presets.get_preset('a4-3column'); geom = geometry.resolve(job, STYLE)
            found = check.geometry_findings(job, geom, STYLE); expected = (geom.page_w_mm - geom.margins[3] - geom.margins[1] - geom.column_gap_mm * 2) / 3
            self.assertAlmostEqual(found['column_width_mm'], round(expected, 2), places=2); self.assertIn('3 (gap', found['columns'])
        def test_analyse_pdf_measures_pages_and_type_sizes(self):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'probe.pdf'; doc = fitz.open()
                synth(doc, 210, 297, 'Hallo Welt'); synth(doc, 210, 297, 'Zweite Seite')
                doc.save(path); doc.close()
                info = check.analyse_pdf(path); self.assertEqual(info['pages'], 2)
                self.assertTrue(info['uniform']); self.assertEqual(info['size'], '210.0x297.0mm')
                self.assertEqual(info['pt_median'], 9.0); self.assertEqual(info['spans'], 2)
        def test_analyse_pdf_flags_mixed_formats(self):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'mixed.pdf'; doc = fitz.open()
                synth(doc, 210, 297, 'A4'); synth(doc, 148, 210, 'A5')
                doc.save(path); doc.close()
                self.assertFalse(check.analyse_pdf(path)['uniform'])
        def test_signature_is_whitespace_and_case_insensitive(self):
            self.assertEqual(check.signature('Hallo   \n Welt'), check.signature('halloWelt')); self.assertEqual(check.norm('A  B'), 'ab')
    class VerifyCellsTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
            self.job = presets.get_preset('nup-4-handout'); self.job.sheet.pages_per_sheet = 4
            self.geom = geometry.resolve(self.job, STYLE); self.reader = self.dir / 'reader.pdf'
            doc = fitz.open()
            for n in (1, 2):
                synth(doc, self.geom.page_w_mm, self.geom.page_h_mm, f'SEITENANFANG Nummer {n}')
            doc.save(self.reader); doc.close()
        def tearDown(self):
            self._tmp.cleanup()
        def plan(self, padded: int=4):
            return impose.build_plan(padded, self.geom, self.job)
        def placement_from_plan(self, plan, known: int=2) -> dict:
            placement = {}
            for sheet in plan.sheets[:1]:
                for face_index, face in enumerate(sheet.faces):
                    for row, line in enumerate(face):
                        for col, number in enumerate(line):
                            if number and number <= known:
                                placement[face_index, row, col] = number
            return placement
        def impose_into(self, path: Path, placement: dict) -> Path:
            src = fitz.open(str(self.reader)); doc = fitz.open()
            try:
                for face_index in range(2 if self.geom.duplex else 1):
                    page = doc.new_page(width=self.geom.sheet_w_mm * PT_PER_MM, height=self.geom.sheet_h_mm * PT_PER_MM)
                    for (face, row, col), number in placement.items():
                        if face != face_index:
                            continue
                        rect = impose._cell_rect(self.geom, face, row, col, self.job); page.show_pdf_page(rect, src, number - 1)
                doc.save(path)
            finally:
                doc.close(); src.close()
            return path
        def verify(self, placement: dict, padded: int=4):
            plan = self.plan(padded); path = self.impose_into(self.dir / f'sheet-{len(placement)}-{padded}.pdf', placement)
            return check.verify_cells(self.job, self.geom, path, self.reader, plan)
        def test_plan_conform_sheet_passes(self):
            placement = self.placement_from_plan(self.plan()); self.assertEqual(len(placement), 2, 'both reader pages get a slot')
            rows = self.verify(placement); self.assertEqual(sum((1 for r in rows if r.verdict.startswith('match'))), 2)
            self.assertEqual(sum((1 for r in rows if r.verdict == 'FAIL')), 0); self.assertTrue(all((c.planned for c in rows)), '4 logical pages fit one face here')
        def test_swapped_pages_fail(self):
            placement = self.placement_from_plan(self.plan()); a, b = sorted(placement)
            placement[a], placement[b] = (placement[b], placement[a]); rows = self.verify(placement)
            self.assertEqual(sum((1 for r in rows if r.verdict.startswith('match'))), 0); self.assertEqual(sum((1 for r in rows if r.verdict == 'FAIL')), 2)
        def test_text_where_the_plan_wants_a_blank_page_fails(self):
            plan = self.plan(16); placement = self.placement_from_plan(plan)
            blanks = [(face, r, c) for sheet in plan.sheets[:1] for face, grid in enumerate(sheet.faces) for r, line in enumerate(grid) for c, number in enumerate(line) if not number or number > 2]; self.assertTrue(blanks, 'a 16-page plan must leave slots empty for a 2-page file')
            placement[blanks[0]] = 1; rows = self.verify(placement, padded=16)
            self.assertEqual(sum((1 for r in rows if r.verdict == 'FAIL')), 1); self.assertGreater(sum((1 for r in rows if r.verdict == 'empty')), 0)
        def test_padding_slots_count_as_blank(self):
            rows = self.verify(self.placement_from_plan(self.plan(16)), padded=16); self.assertEqual(sum((1 for r in rows if r.verdict == 'FAIL')), 0)
            blanks = [r for r in rows if r.verdict == 'empty']; self.assertTrue(any((r.planned > 2 for r in blanks)), 'slots pointing past the reader PDF are planned blanks')
        def test_missing_page_in_a_filled_slot_fails(self):
            placement = self.placement_from_plan(self.plan()); placement.pop(sorted(placement)[0])
            rows = self.verify(placement); self.assertEqual(sum((1 for r in rows if r.verdict == 'FAIL')), 1)
    class VerifyCellsBleedTest(unittest.TestCase):
        bleed = 10.0
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
            self.job = presets.get_preset('nup-4-handout'); self.job.sheet.bleed_mm = self.bleed
            self.job.sheet.crop_marks = 'off'; self.job.validate()
            self.geom = geometry.resolve(self.job, STYLE)
        def tearDown(self):
            self._tmp.cleanup()
        def bled_sheet(self):
            cell_w = self.geom.sheet_w_mm / self.geom.cols; cell_h = self.geom.sheet_h_mm / self.geom.rows
            reader = self.dir / 'reader.pdf'; doc = fitz.open()
            try:
                for number in (1, 2):
                    page = doc.new_page(width=cell_w * PT_PER_MM, height=cell_h * PT_PER_MM); page.insert_text((10, cell_h * PT_PER_MM - 14), f'SEITENANFANG Nummer {number}', fontsize=9)
                doc.save(reader)
            finally:
                doc.close()
            plan = impose.build_plan(4, self.geom, self.job); bleed_pt, _, margin_pt = impose.bleed_settings(self.job)
            src = fitz.open(str(reader)); sheet = self.dir / 'sheet.pdf'
            doc = fitz.open()
            try:
                for plan_sheet in plan.sheets[:1]:
                    for face_index, face in enumerate(plan_sheet.faces):
                        page = doc.new_page(width=self.geom.sheet_w_mm * PT_PER_MM, height=self.geom.sheet_h_mm * PT_PER_MM)
                        for r, line in enumerate(face):
                            for c, number in enumerate(line):
                                if not number or number - 1 >= src.page_count:
                                    continue
                                rect = impose._cell_rect(self.geom, face_index, r, c, self.job); page.show_pdf_page(rect, src, number - 1)
                        marks.grow(doc, page, margin_pt=margin_pt, bleed_pt=bleed_pt)
                doc.save(sheet)
            finally:
                doc.close(); src.close()
            return (plan, sheet, reader)
        def test_the_sheet_really_grew_around_the_trim(self):
            _, sheet, _ = self.bled_sheet(); doc = fitz.open(str(sheet))
            try:
                page = doc[0]; self.assertAlmostEqual(page.mediabox.width, self.geom.sheet_w_mm * PT_PER_MM + 2 * self.bleed * PT_PER_MM, places=2)
                self.assertAlmostEqual(page.trimbox.x0, self.bleed * PT_PER_MM, places=2)
            finally:
                doc.close()
        def test_the_cells_are_read_in_media_coordinates(self):
            plan, sheet, reader = self.bled_sheet(); rows = check.verify_cells(self.job, self.geom, sheet, reader, plan)
            self.assertEqual(sum((1 for r in rows if r.verdict.startswith('match'))), 2, [(c.row, c.col, c.verdict, c.found) for c in rows]); self.assertEqual(sum((1 for r in rows if r.verdict == 'FAIL')), 0, [(c.row, c.col, c.verdict, c.found) for c in rows])
    class ReportTest_check(unittest.TestCase):
        def make(self, **kw) -> check.CheckReport:
            report = check.CheckReport(source='beispiel.md', overlay='all', created='2026-01-02 03:04'); report.findings.update({'mode': 'booklet', 'sheet': 'A4 297.0×210.0 mm (landscape)', 'margins_mm': '2.1/2.1/2.1/2.1', 'column_width_mm': 32.05, 'body_pt_setting': 5.0, 'body_pt_measured': 4.3, 'scale': 1.0, 'page_sizes_uniform': True})
            report.findings.update(kw); return report
        def test_text_report_has_the_sections(self):
            report = self.make(); report.cells = [check.CellCheck(1, 0, 0, 0, 16, 'match', 'match')]
            report.warnings = ['Achtung Hilfslinien']; report.files = {'print': 'out/x.pdf'}
            text = check.report_text(report); self.assertIn('mdprint control sheet – beispiel.md', text)
            self.assertIn('Result: PASS', text); self.assertIn('Margins t/r/b/l (mm)', text)
            self.assertIn('Imposition: 1 cells correct, 0 blank by design, 0 deviating', text); self.assertIn('Type area in PDF: all', text)
            self.assertIn('Achtung Hilfslinien', text); self.assertIn('print: out/x.pdf', text)
        def test_strict_mode_ignores_the_overlays_own_warning(self):
            report = self.make(); report.cells = [check.CellCheck(1, 0, 0, 0, 1, 'match', 'match')]
            report.warnings = ['type-area guides are printed into the PDF (all: …)']; self.assertFalse(report.strict)
            self.assertTrue(report.passed, 'without strict a warning alone does not fail'); report.strict = True
            self.assertTrue(report.passed, "the check's own overlay warning is expected"); self.assertEqual(report.verdict, 'OK')
        def test_strict_mode_fails_on_real_warnings(self):
            report = self.make(); report.cells = [check.CellCheck(1, 0, 0, 0, 1, 'match', 'match')]
            report.warnings = ['type-area guides are printed into the PDF (all: …)', 'column width under 12 mm']; report.strict = True
            self.assertFalse(report.passed); self.assertEqual(report.unexpected_warnings(), ['column width under 12 mm'])
            self.assertIn('WARNINGS (1)', report.verdict); text = check.report_text(report)
            self.assertIn('strict (--fail-on-warning): failed', text); self.assertIn('1 unexpected warning(s)', text)
        def test_strict_mode_still_fails_on_deviations_first(self):
            report = self.make(); report.cells = [check.CellCheck(1, 0, 0, 0, 1, 'x', 'FAIL')]
            report.strict = True; self.assertFalse(report.passed)
            self.assertIn('DEVIATIONS', report.verdict)
            import json
            blob = json.loads(report.to_json()); self.assertTrue(blob['strict'])
        def test_deviating_cells_are_listed_and_fail(self):
            report = self.make(); report.cells = [check.CellCheck(1, 1, 0, 2, 8, 'irgendwas', 'FAIL')]
            text = check.report_text(report); self.assertIn('FAIL', text)
            self.assertIn('Result: FAIL', text); self.assertIn('Sheet 1 page 1 cell 0,2', text)
            self.assertFalse(report.passed)
        def test_mixed_page_sizes_fail_even_without_cell_deviations(self):
            report = self.make(page_sizes_uniform=False); self.assertFalse(report.passed)
            self.assertIn('DIFFERENT PAGE', report.verdict)
        def test_json_round_trip(self):
            import json
            report = self.make(); report.cells = [check.CellCheck(1, 0, 0, 0, 3, 'match', 'match')]
            blob = json.loads(report.to_json()); self.assertTrue(blob['passed'])
            self.assertEqual(blob['cells']['ok'], 1); self.assertEqual(blob['findings']['mode'], 'booklet')
        def test_report_pdf_is_one_page_and_survives_missing_files(self):
            report = self.make(); report.cells = [check.CellCheck(1, 0, 0, 0, 16, 'match', 'match')]
            report.files = {'print': 'does-not-exist.pdf'}
            with tempfile.TemporaryDirectory() as tmp:
                out = check.report_pdf(Path(tmp) / 'bericht.pdf', report); self.assertTrue(out.exists())
                doc = fitz.open(out)
                try:
                    self.assertEqual(doc.page_count, 1); text = doc[0].get_text()
                    self.assertIn('control sheet', text); self.assertIn('PASS', text)
                finally:
                    doc.close()
        def test_report_pdf_embeds_thumbnails_when_the_pdf_exists(self):
            with tempfile.TemporaryDirectory() as tmp:
                pdf = Path(tmp) / 'sheet.pdf'; doc = fitz.open()
                synth(doc, 297, 210, 'Vorderseite'); synth(doc, 297, 210, 'Rueckseite')
                doc.save(pdf); doc.close()
                report = self.make(); report.files = {'print': str(pdf)}
                out = check.report_pdf(Path(tmp) / 'bericht.pdf', report)
                with fitz.open(out) as result:
                    self.assertGreater(len(result[0].get_images()), 0, 'the first sheets should appear as previews')
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge for PDF rendering')
    class CheckRunTest(unittest.TestCase):
        SAMPLE = FIXTURES / 'sample.md'
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
        def tearDown(self):
            self._tmp.cleanup()
        def job(self, preset: str='a7-booklet-a4') -> Job:
            job = presets.get_preset(preset); job.css.style_dir = str(FIXTURES / 'styles')
            job.css.style_id = 't-plain'; job.output_dir = str(self.dir)
            return job
        def test_run_passes_and_writes_both_reports(self):
            job = self.job(); report = check.run(job, self.SAMPLE, out_dir=self.dir / 'check')
            self.assertTrue(report.passed, check.report_text(report)); self.assertEqual(report.bad, 0)
            self.assertGreaterEqual(report.ok, 1, 'at least one cell must be proven'); self.assertEqual(report.overlay, 'all', 'a check sheet wants the full overlay')
            for key in ('print', 'reader', 'imposition', 'report (text)', 'report (pdf)'):
                self.assertIn(key, report.files); self.assertTrue(Path(report.files[key]).exists(), f'{key} missing')
            text = Path(report.files['report (text)']).read_text(encoding='utf-8'); self.assertIn('Result: PASS', text)
            self.assertIn('Imposition:', text); self.assertIn('t-plain', check.report_text(report), 'the style used is reported')
            self.assertEqual(report.findings['padded_pages'], 16); self.assertEqual(report.findings['sheets'], 1)
            self.assertEqual(report.findings['print_pages'], 2); self.assertGreater(report.findings['body_pt_measured'], 0)
        def test_run_keeps_its_files_away_from_the_deliverable(self):
            job = self.job('a4-1seite'); report = check.run(job, self.SAMPLE, out_dir=self.dir / 'check')
            for value in report.files.values():
                self.assertTrue(str(value).startswith(str(self.dir / 'check')), f'{value} escaped the check folder')
            self.assertEqual(report.cells, [], '1 page per sheet -> nothing to impose'); self.assertIn('No reading-pages PDF', ' '.join(report.warnings))
            self.assertEqual(report.findings['page_sizes_uniform'], True)
        def test_run_does_not_touch_the_callers_job(self):
            job = self.job(); job.sheet.guides_overlay = 'off'
            before = (job.sheet.guides_overlay, job.output_dir, list(job.inputs)); check.run(job, self.SAMPLE, out_dir=self.dir / 'check')
            self.assertEqual((job.sheet.guides_overlay, job.output_dir, list(job.inputs)), before)
        def test_requested_level_is_recorded_and_drawn(self):
            job = self.job(); report = check.run(job, self.SAMPLE, level='area', out_dir=self.dir / 'check')
            self.assertEqual(report.overlay, 'area'); doc = fitz.open(report.files['print'])
            try:
                colours = {tuple((round(c, 2) for c in d['color'][:3])) for d in doc[0].get_drawings() if d.get('color')}; self.assertNotIn(tuple((round(c, 2) for c in overlay.CELL_COLOUR)), colours, "level 'area' must not draw cell outlines")
                self.assertIn(tuple((round(c, 2) for c in overlay.AREA_COLOUR)), colours)
            finally:
                doc.close()
        def test_a_bled_job_passes_the_imposition_proof(self):
            job = self.job(); job.sheet.bleed_mm = 3.0
            job.sheet.crop_marks = 'full'; report = check.run(job, self.SAMPLE, out_dir=self.dir / 'bled')
            self.assertTrue(report.passed, check.report_text(report)); self.assertEqual(report.bad, 0, check.report_text(report))
            self.assertGreaterEqual(report.ok, 1); doc = fitz.open(report.files['print'])
            try:
                self.assertAlmostEqual(doc[0].trimbox.x0, 3.0 * PT_PER_MM, places=2)
            finally:
                doc.close()
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge for PDF rendering')
    class CheckCliTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
        def tearDown(self):
            self._tmp.cleanup()
        def run_cli(self, *argv) -> tuple[int, str]:
            import contextlib
            import io

            from mdprint import cli
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = cli.main(list(argv))
            return (code, buffer.getvalue())
        def test_check_command_prints_the_report_and_exits_zero(self):
            code, out = self.run_cli('check', str(CheckRunTest.SAMPLE), '--imposition', 'a7-booklet-a4', '--style-dir', str(FIXTURES / 'styles'), '--style', 't-plain', '--out', str(self.dir / 'c'), '--quiet'); self.assertEqual(code, 0, out)
            self.assertIn('Result: PASS', out); self.assertIn('Imposition:', out)
            self.assertTrue((self.dir / 'c').exists()); reports = list((self.dir / 'c').glob('*_Kontrolle.txt'))
            self.assertEqual(len(reports), 1)
        def test_json_output_is_parseable(self):
            import json
            code, out = self.run_cli('check', str(CheckRunTest.SAMPLE), '--imposition', 'a4-1seite', '--style-dir', str(FIXTURES / 'styles'), '--style', 't-plain', '--out', str(self.dir / 'j'), '--quiet', '--json'); self.assertEqual(code, 0, out)
            payload = json.loads(out[out.index('{'):]); self.assertTrue(payload['passed'])
            self.assertEqual(payload['overlay'], 'all')
        def test_missing_input_is_refused(self):
            with self.assertRaises(SystemExit):
                self.run_cli('check', '--out', str(self.dir / 'n'))
    return [MeasurementTest, VerifyCellsTest, VerifyCellsBleedTest, ReportTest_check, CheckRunTest, CheckCliTest]
expose(globals(), _load_5())
def _load_6():
    import os
    import tempfile
    from pathlib import Path
    from unittest import mock

    from mdprint import printout
    class PaperCodeTest(unittest.TestCase):
        def test_known_papers(self):
            self.assertEqual(printout._paper_code('a4'), 'A4'); self.assertEqual(printout._paper_code(' Letter '), 'letter')
            self.assertEqual(printout._paper_code('A4L'), 'A4')
        def test_unknown_stock_is_rejected(self):
            with self.assertRaises(ValueError):
                printout._paper_code('quarto')
    class PrintCommandTest(unittest.TestCase):
        def test_settings_express_100_percent_and_the_paper(self):
            with mock.patch.object(printout, 'find_sumatra', return_value=Path('SumatraPDF')):
                command = printout.print_command('x.pdf', paper='A4', copies=2, sides='two-sided-short-edge')
            joined = ' '.join((str(x) for x in command)); self.assertIn('noscale', joined)
            self.assertIn('duplexshort', joined); self.assertIn('paper=A4', joined)
            self.assertIn('2x', joined); self.assertIn('-print-to-default', joined)
        def test_named_printer(self):
            command = printout.print_command('x.pdf', printer='HP LaserJet')
            if command is None:
                self.skipTest('SumatraPDF not installed')
            self.assertIn('-print-to', command); self.assertIn('HP LaserJet', command)
    class PrintPdfTest(unittest.TestCase):
        def test_missing_file_raises(self):
            with self.assertRaises(FileNotFoundError):
                printout.print_pdf('/nonexistent/mdprint-none.pdf')
        def test_dry_run_never_prints_and_names_a_backend(self):
            avail = printout.available()
            if not (avail['sumatrapdf'] or os.name == 'nt' or avail['lp']):
                self.skipTest('no print backend on this host')
            with tempfile.TemporaryDirectory() as tmp:
                pdf = Path(tmp) / 'tiny.pdf'; pdf.write_bytes(b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n')
                info = printout.print_pdf(pdf, paper='A4', dry_run=True)
            self.assertTrue(info['dry_run']); self.assertIn(info['tool'], printout.BACKENDS)
            if info['tool'] == 'shell':
                self.assertEqual(info['paper'], 'printer default', 'the shell verb cannot promise a paper')
            else:
                self.assertEqual(info['paper'], 'A4')
    class ShellRefusalTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
            self.pdf = self.dir / 'tiny.pdf'; self.pdf.write_bytes(b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n')
        def tearDown(self):
            self._tmp.cleanup()
        def _shell(self, **kw):
            with mock.patch.object(printout, 'print_command', return_value=None):
                return printout.print_pdf(self.pdf, **kw)
        @unittest.skipUnless(os.name == 'nt', 'the shell fallback is Windows-only')
        def test_shell_rejects_unrepresentable_requests(self):
            with mock.patch.object(printout, 'print_command', return_value=None), mock.patch.object(printout.os, 'startfile', create=True) as verb:
                for kw in ({'printer': 'AuditOnly'}, {'copies': 3}):
                    for dry in (True, False):
                        with self.subTest(kw=kw, dry=dry), self.assertRaises(RuntimeError) as caught:
                            printout.print_pdf(self.pdf, dry_run=dry, **kw)
                        message = str(caught.exception); self.assertIn('cannot choose a printer', message)
                        self.assertIn('SumatraPDF', message)
                self.assertEqual(verb.call_count, 0, 'a refused request never reaches the OS verb')
        @unittest.skipUnless(os.name == 'nt', 'the shell fallback is Windows-only')
        def test_a_plain_handoff_is_honest_about_what_it_cannot_control(self):
            info = self._shell(copies=1, dry_run=True); self.assertEqual(info['tool'], 'shell')
            self.assertEqual(info['paper'], 'printer default'); self.assertIs(info['scaled'], None)
            self.assertFalse(info['capabilities']['scale']); self.assertFalse(info['capabilities']['printer'])
            self.assertFalse(info['capabilities']['copies'])
    class StockFitTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
        def tearDown(self):
            self._tmp.cleanup()
        def make(self, name: str, w_mm: float, h_mm: float) -> Path:
            import pymupdf
            path = self.dir / name; doc = pymupdf.open()
            doc.new_page(width=w_mm * 72 / 25.4, height=h_mm * 72 / 25.4); doc.save(str(path))
            doc.close(); return path
        def test_an_a4_page_fits_a4_stock(self):
            self.assertIsNone(printout.stock_mismatch(self.make('a4.pdf', 210, 297), 'A4'))
        def test_a_bled_page_names_the_stock_it_cannot_fit(self):
            bled = self.make('bled.pdf', 216, 303); message = printout.stock_mismatch(bled, 'A4')
            self.assertIsNotNone(message); self.assertIn('216x303', message)
            self.assertIn('cannot fit', message); self.assertIn('will not scale', message)
        def test_every_face_is_checked_against_stock(self):
            import pymupdf
            mixed = self.dir / 'mixed.pdf'
            with pymupdf.open() as pdf:
                pdf.new_page(width=595, height=842); page = pdf.new_page(width=612, height=972)
                page.set_cropbox(pymupdf.Rect(0, 0, 595, 842)); pdf.save(mixed)
            self.assertIn('face 2', printout.stock_mismatch(mixed, 'A4')); self.assertIsNone(printout.stock_mismatch(mixed, 'A3'))
        def test_cups_requests_effective_sides_and_actual_size(self):
            from mdprint import presets
            pdf = self.make('zine.pdf', 210, 297); job = presets.default_job()
            job.mode = 'zine'; job.sheet.duplex = True
            result = mock.MagicMock(print_pdf=str(pdf))
            with mock.patch.object(printout, 'find_sumatra', return_value=None), mock.patch.object(printout, '_lp_available', return_value=True), mock.patch.object(printout, 'os', name='posix'), mock.patch.object(printout.subprocess, 'run') as dispatch:
                report, = printout.print_job_results(job, [result], dry_run=True)
            self.assertIn('print-scaling=none', report['command']); self.assertIn('sides=one-sided', report['command'])
            dispatch.assert_not_called()
        def test_print_job_results_refuses_before_any_dispatch(self):
            from mdprint import cli_support, presets
            bled = self.make('bled.pdf', 216, 303); job = presets.default_job()
            result = mock.MagicMock(print_pdf=str(bled))
            with mock.patch.object(printout, 'print_pdf') as dispatch:
                for dry in (True, False):
                    reports = cli_support.print_job_results(job, [result], dry_run=dry); self.assertFalse(reports[0]['ok'])
                    self.assertIn('cannot fit', reports[0]['message']); self.assertIn('larger stock', reports[0]['message'])
                self.assertEqual(dispatch.call_count, 0, 'a job that cannot fit is refused for dry run and execution alike')
        def test_larger_stock_is_independent_of_trim_and_failed_batch_is_held(self):
            from mdprint import presets
            one = self.make('fits.pdf', 210, 297); two = self.make('bled.pdf', 216, 303)
            results = [mock.MagicMock(print_pdf=str(path)) for path in (one, two)]; job = presets.default_job()
            with mock.patch.object(printout, 'print_pdf', return_value={'dry_run': True}) as send:
                reports = printout.print_job_results(job, results, dry_run=True); self.assertTrue(all((not report['ok'] for report in reports)))
                send.assert_not_called(); reports = printout.print_job_results(job, results, dry_run=True, paper='A3')
                self.assertEqual(len(reports), 2); self.assertTrue(all((report['ok'] for report in reports)))
                self.assertEqual(send.call_args.kwargs['paper'], 'A3'); self.assertEqual(job.sheet.paper, 'A4')
    return [PaperCodeTest, PrintCommandTest, PrintPdfTest, ShellRefusalTest, StockFitTest]
expose(globals(), _load_6())
def _load_7():
    import os
    import tempfile
    from pathlib import Path
    from unittest import mock

    from mdprint import planinfo
    SUMMARY_RE = '\\d+ sheets? · \\d+ pages? · \\d+ blanks? · \\d+ warnings?'
    def _plan(sheets=2, pages=8, blanks=0, warnings=0) -> dict:
        return {'sheets': sheets, 'logical_pages': pages, 'blank_slots': blanks, 'warnings': [f'warning {i}' for i in range(warnings)]}
    class PlanDiffUnitTest(unittest.TestCase):
        def test_identical_plans_are_no_diff(self):
            plan = _plan(sheets=2, blanks=1, warnings=1); self.assertEqual(planinfo.plan_changes(_plan(sheets=2, blanks=1, warnings=1), plan), [])
            self.assertEqual(planinfo.summary_with_diff(plan, _plan(sheets=2, blanks=1, warnings=1)), planinfo.summary_line(plan))
        def test_no_baseline_is_no_diff(self):
            plan = _plan(); line = planinfo.summary_with_diff(plan, None)
            self.assertEqual(line, planinfo.summary_line(plan)); self.assertRegex(line, f'^{SUMMARY_RE}$')
            self.assertNotIn('→', line)
        def test_only_the_fields_that_moved_appear_with_the_new_value_last(self):
            line = planinfo.summary_with_diff(_plan(sheets=2), _plan(sheets=4)); self.assertEqual(line, 'since last build: sheets 4 → 2')
            self.assertNotIn('blanks', line); self.assertNotIn('warnings', line)
        def test_several_moved_fields_are_joined_on_one_line(self):
            line = planinfo.summary_with_diff(_plan(sheets=3, blanks=2, warnings=1), _plan(sheets=1, blanks=0, warnings=0)); self.assertEqual(line, 'since last build: sheets 1 → 3 · blanks 0 → 2 · warnings 0 → 1')
            self.assertNotIn('\n', line)
        def test_the_marker_can_be_renamed(self):
            line = planinfo.summary_with_diff(_plan(sheets=2), _plan(sheets=4), marker='seit dem Bau'); self.assertEqual(line, 'seit dem Bau: sheets 4 → 2')
    return [PlanDiffUnitTest]
expose(globals(), _load_7())
def _load_8():
    import contextlib
    import io
    import json
    import os
    import tempfile
    import threading
    import urllib.request
    from pathlib import Path

    from mdprint import geometry, pipeline, planinfo, presets, serve
    from mdprint.cli import main
    from mdprint.styles import get_style
    FIXTURES = Path(__file__).resolve().parent / 'fixtures'; SAMPLE = FIXTURES / 'sample.md'
    MISSING = 'Nope Missing Font 999'; REQUIRED = ('mode', 'paper', 'columns', 'logical_pages', 'pages_source', 'per_sheet', 'sheets', 'padded_pages', 'blank_slots', 'plan_notes', 'warnings')
    SUMMARY_RE = '\\d+ sheets? · \\d+ pages? · \\d+ blanks? · \\d+ warnings?'
    def run_cli(*argv: str) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(list(argv))
        return (code, buffer.getvalue())
    class _EnvMixin(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self._old = {k: os.environ.get(k) for k in ('MDPRINT_PRESETS', 'MDPRINT_LOCKS')}
            os.environ['MDPRINT_PRESETS'] = str(Path(self._tmp.name) / 'presets.json'); os.environ['MDPRINT_LOCKS'] = str(Path(self._tmp.name) / 'locks.json')
            self.addCleanup(self._restore_env)
        def _restore_env(self):
            for key, old in self._old.items():
                if old is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = old
            self._tmp.cleanup()
    class PlanJsonCliTest(_EnvMixin):
        def test_plan_json_prints_the_shared_shape(self):
            code, out = run_cli('plan', str(SAMPLE), '--json'); self.assertEqual(code, 0, out)
            blob = json.loads(out)
            for key in REQUIRED:
                self.assertIn(key, blob)
            self.assertGreater(blob['logical_pages'], 0); self.assertGreater(blob['sheets'], 0)
            self.assertEqual(blob['blank_slots'], max(0, blob['padded_pages'] - blob['logical_pages']))
        def test_plan_json_carries_the_font_warning(self):
            code, out = run_cli('plan', str(SAMPLE), '--font', MISSING, '--json'); self.assertEqual(code, 0, out)
            blob = json.loads(out); self.assertTrue(any((MISSING in w for w in blob['warnings'])), blob['warnings'])
        def test_the_text_plan_shows_the_warnings_too(self):
            code, out = run_cli('plan', str(SAMPLE), '--font', MISSING); self.assertEqual(code, 0, out)
            self.assertIn('Warnings', out); self.assertIn(MISSING, out)
        def test_the_text_plan_keeps_its_summary_and_map(self):
            code, out = run_cli('plan', str(SAMPLE)); self.assertEqual(code, 0, out)
            self.assertIn('Sheet 1', out); self.assertRegex(out, SUMMARY_RE)
    class SharedShapeTest(_EnvMixin):
        def test_cli_json_and_serve_plan_json_are_the_same_dict(self):
            _code, out = run_cli('plan', str(SAMPLE), '--json'); cli_blob = json.loads(out)
            job = presets.default_job(); job.inputs = [str(SAMPLE)]
            with tempfile.TemporaryDirectory() as tmp:
                job.output_dir = tmp; httpd, _jobs = serve.make_server(job, host='127.0.0.1', port=0, pages=16)
                thread = threading.Thread(target=httpd.serve_forever, daemon=True); thread.start()
                self.addCleanup(thread.join, 5); self.addCleanup(httpd.server_close)
                self.addCleanup(httpd.shutdown); base = f'http://127.0.0.1:{httpd.server_address[1]}'
                with urllib.request.urlopen(base + '/plan.json', timeout=30) as response:
                    serve_blob = json.loads(response.read().decode('utf-8'))
            self.assertEqual(set(cli_blob), set(serve_blob), 'serve and the CLI must not drift apart')
            for key in REQUIRED:
                self.assertIn(key, serve_blob)
        def test_warnings_are_fonts_plus_the_sidenote_check(self):
            job = presets.default_job(); job.inputs = [str(SAMPLE)]
            style = get_style(job.css.style_id or None); job.content.body_font = MISSING
            job.content.sidenotes = True; job.content.sidenote_width_mm = 200.0
            geom = geometry.resolve(job, style); expected = list(pipeline.font_warnings(job, style)) + list(pipeline.sidenote_warnings(job, geom))
            blob = planinfo.plan_dict(job, style, geom, 16, pages_source='test'); self.assertEqual(blob['warnings'], expected)
            self.assertTrue(any((MISSING in w for w in blob['warnings'])), blob['warnings']); self.assertTrue(any(('sidenote' in w.lower() for w in blob['warnings'])), blob['warnings'])
        def test_summary_line_is_the_one_liner(self):
            job = presets.default_job(); job.inputs = [str(SAMPLE)]
            style = get_style(job.css.style_id or None); geom = geometry.resolve(job, style)
            blob = planinfo.plan_dict(job, style, geom, 4, pages_source='test'); self.assertRegex(planinfo.summary_line(blob), f'^{SUMMARY_RE}$')
    return [_EnvMixin, PlanJsonCliTest, SharedShapeTest]
expose(globals(), _load_8())
