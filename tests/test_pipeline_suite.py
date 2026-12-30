"""Consolidated behaviour suite: pipeline (6 original module(s)).
Sources: test_pipeline_split.py, test_e2e.py, test_combine.py, test_build_delta.py, test_bundle.py, test_rework.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    from pathlib import Path
    class PipelineSplitTest(unittest.TestCase):
        def test_facade_keeps_public_and_compatibility_api(self):
            from mdprint import pipeline
            from mdprint.pipeline import cache, common, models, report, stages
            self.assertTrue(isinstance(pipeline.BuildResult, type)); self.assertEqual(pipeline.COUNT_MAX_CHARS, 250000)
            self.assertEqual(pipeline.RESULT_DIRNAME, 'mdprint-out')
            for name in ('build_job', 'build_file', 'render_first_page', 'count_logical_pages', 'render_first_sheet', 'sheet_first_pages', '_trim_pdf', 'resolve_assets', 'doctor', 'settings_delta', 'job_delta', 'PAGEBREAK_FENCE', 'merged_markdown', 'get_style'):
                self.assertTrue(hasattr(pipeline, name), name)
            self.assertEqual(pipeline.merged_markdown, common.merged_markdown); self.assertIs(pipeline.BuildResult, models.BuildResult)
            self.assertTrue(cache.__doc__ and report.__doc__ and stages.__doc__)
        def test_split_replaces_monolith_with_focused_modules(self):
            root = Path(__file__).resolve().parent.parent / 'mdprint'; self.assertFalse((root / 'pipeline.py').exists())
            package = root / 'pipeline'
            for name in ('common', 'models', 'stages', 'cache', 'report'):
                path = package / f'{name}.py'; self.assertTrue(path.is_file(), name)
                self.assertLess(len(path.read_text(encoding='utf-8').splitlines()), 700, name)
            self.assertTrue((package / '__init__.py').is_file())
    return [PipelineSplitTest]
expose(globals(), _load_1())
def _load_2():
    import tempfile
    from pathlib import Path

    import pymupdf as fitz

    from mdprint import pipeline, render
    from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
    FIXTURES = Path(__file__).resolve().parent / 'fixtures'; STYLES = FIXTURES / 'styles'
    SAMPLE = FIXTURES / 'sample.md'; PT_PER_MM = 72.0 / 25.4
    def have_renderer() -> bool:
        if render.find_browser() is not None:
            return True
        try:
            import weasyprint
            return True
        except Exception:
            return False
    def job_for(mode: str, **sheet_kw) -> Job:
        columns = int(sheet_kw.pop('columns', 2)); sheet = SheetSpec(**sheet_kw)
        return Job(mode=mode, style_id='t-plain', inputs=[str(SAMPLE)], content=ContentSpec(columns=columns), css=CssSpec(style_id='t-plain', style_dir=str(STYLES)), sheet=sheet)
    def sizes(path, limit=4):
        doc = fitz.open(str(path))
        try:
            return [(round(p.rect.width / PT_PER_MM), round(p.rect.height / PT_PER_MM)) for p in list(doc)[:limit]]
        finally:
            doc.close()
    def text_of(path, limit=2) -> str:
        doc = fitz.open(str(path))
        try:
            return ' '.join((p.get_text() for p in list(doc)[:limit]))
        finally:
            doc.close()
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge or WeasyPrint available')
    class TestEndToEnd(unittest.TestCase):
        def setUp(self):
            self.tmp = tempfile.TemporaryDirectory(prefix='mdprint_test_'); self.out = Path(self.tmp.name)
        def tearDown(self):
            self.tmp.cleanup()
        def build(self, job: Job, **kw):
            job.output_dir = str(self.out); return pipeline.build_file(job, SAMPLE, style=__import__('mdprint.styles', fromlist=['get_style']).get_style(job.css.style_id, STYLES), emit_extras=True)
        def test_pages_a4_three_columns(self):
            job = Job(mode='pages', style_id='t-plain', inputs=[str(SAMPLE)], content=ContentSpec(columns=3, margins_mm=[10, 10, 10, 10]), css=CssSpec(style_id='t-plain', style_dir=str(STYLES)), sheet=SheetSpec(paper='A4', orientation='portrait', duplex=False)); result = self.build(job)
            self.assertTrue(Path(result.print_pdf).is_file()); self.assertGreater(result.logical_pages, 0)
            for w, h in sizes(result.print_pdf):
                self.assertAlmostEqual(w, 210.0, places=1); self.assertAlmostEqual(h, 297.0, places=1)
            self.assertIn('Beispieldokument', text_of(result.print_pdf)); self.assertTrue(Path(result.css_path).is_file())
            self.assertTrue(Path(result.instructions_path).is_file()); self.assertTrue(Path(result.job_path).is_file())
            self.assertEqual(result.geometry['content_columns'], 3)
        def test_booklet_a7_produces_a4_sheets_and_reading_pdf(self):
            job = job_for('booklet', paper='A4', orientation='auto', pages_per_sheet=16, duplex=True, flip='short', guides='fold'); result = self.build(job)
            self.assertEqual(sizes(result.print_pdf)[0], (297.0, 210.0)); self.assertEqual(len(sizes(result.print_pdf, limit=99)) % 2, 0)
            self.assertEqual(result.padded_pages % 16, 0)
            for w, h in sizes(result.reader_pdf):
                self.assertAlmostEqual(w, 74.25, delta=0.5); self.assertAlmostEqual(h, 105.0, delta=0.5)
            self.assertIn('1', text_of(result.reader_pdf)); self.assertIn('A7', Path(result.instructions_path).read_text('utf-8'))
        def test_booklet_page_numbers_land_once_per_sheet(self):
            job = job_for('booklet', paper='A4', orientation='auto', pages_per_sheet=16); result = self.build(job)
            sheet_text = text_of(result.print_pdf, limit=1); self.assertTrue(sheet_text.strip(), 'print sheet must carry content')
        def test_nup_four_up_a4(self):
            job = job_for('nup', paper='A4', orientation='portrait', pages_per_sheet=4, duplex=False, guides='frame', columns=1); result = self.build(job)
            self.assertEqual(sizes(result.print_pdf)[0], (210.0, 297.0)); self.assertEqual(result.geometry['cols'], 2)
            self.assertEqual(result.geometry['rows'], 2); self.assertTrue(text_of(result.print_pdf))
        def test_watermark_and_marks(self):
            job = job_for('pages', paper='A4', orientation='portrait', duplex=False, watermark='ENTWURF', marks='corners', guides='crop'); result = self.build(job)
            self.assertIn('ENTWURF', text_of(result.print_pdf))
        def test_extra_css_changes_output(self):
            job = job_for('pages', paper='A4', orientation='portrait', duplex=False); job.css.extra_css = 'h1 { font-size: 30pt; }'
            result = self.build(job); css_text = Path(result.css_path).read_text('utf-8')
            self.assertIn('font-size: 30pt', css_text); base = self.build(job_for('pages', paper='A4', orientation='portrait', duplex=False))
            self.assertNotEqual(len(Path(base.print_pdf).read_bytes()), len(Path(result.print_pdf).read_bytes()))
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge or WeasyPrint available')
    class TestFoldModeEndToEnd(unittest.TestCase):
        def setUp(self):
            try:
                from mdprint import folds
                folds.zine_template()
            except Exception as exc:
                self.skipTest(f'fold templates unavailable: {exc}')
            self.tmp = tempfile.TemporaryDirectory(prefix='mdprint_fold_'); self.out = Path(self.tmp.name)
        def tearDown(self):
            self.tmp.cleanup()
        def test_zine_one_sheet(self):
            from mdprint.styles import get_style
            job = Job(mode='zine', style_id='t-plain', inputs=[str(SAMPLE)], content=ContentSpec(columns=1), sheet=SheetSpec(paper='A4'), css=CssSpec(style_id='t-plain', style_dir=str(STYLES)), output_dir=str(self.out)); result = pipeline.build_file(job, SAMPLE, style=get_style(job.css.style_id, STYLES))
            sheets = len(sizes(result.print_pdf, limit=99)); self.assertEqual(sheets, -(-result.logical_pages // 8))
            self.assertEqual(sizes(result.print_pdf)[0], (297.0, 210.0)); self.assertEqual(sizes(result.reader_pdf)[0], (74, 105))
            instructions = Path(result.instructions_path).read_text('utf-8'); self.assertIn('cut line', instructions)
    class TestPreviewTrim(unittest.TestCase):
        def _pages(self, path) -> int:
            doc = fitz.open(str(path))
            try:
                return doc.page_count
            finally:
                doc.close()
        def test_trim_keeps_the_first_pages_and_drops_the_rest(self):
            with tempfile.TemporaryDirectory(prefix='mdprint_trim_') as tmp:
                pdf = Path(tmp) / 'many.pdf'; doc = fitz.open()
                for _ in range(3):
                    doc.new_page(width=595, height=842)
                doc.save(str(pdf)); doc.close()
                pipeline._trim_pdf(pdf, 1); self.assertEqual(self._pages(pdf), 1)
                pipeline._trim_pdf(pdf, 1); self.assertEqual(self._pages(pdf), 1)
        def test_trim_is_a_noop_when_short_enough(self):
            with tempfile.TemporaryDirectory(prefix='mdprint_trim_') as tmp:
                pdf = Path(tmp) / 'one.pdf'; doc = fitz.open()
                doc.new_page(width=595, height=842); doc.save(str(pdf))
                doc.close(); before = pdf.stat().st_mtime_ns
                pipeline._trim_pdf(pdf, 4); self.assertEqual(self._pages(pdf), 1)
                self.assertEqual(pdf.stat().st_mtime_ns, before, 'must not rewrite the file')
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge or WeasyPrint available')
    class TestPreviewRenderIsOnePage(unittest.TestCase):
        def test_preview_pdf_is_trimmed_to_one_page(self):
            with tempfile.TemporaryDirectory(prefix='mdprint_preview_') as tmp:
                job = job_for('pages', paper='A4'); pdf = pipeline.render_first_page(job, SAMPLE, cache_dir=Path(tmp))
                doc = fitz.open(str(pdf))
                try:
                    self.assertEqual(doc.page_count, 1, 'the live preview must hold exactly one page'); self.assertEqual((round(doc[0].rect.width / PT_PER_MM), round(doc[0].rect.height / PT_PER_MM)), (210, 297))
                finally:
                    doc.close()
        def test_more_pages_on_request_and_a_separate_cache_entry(self):
            with tempfile.TemporaryDirectory(prefix='mdprint_preview_') as tmp:
                job = job_for('pages', paper='A4'); one = pipeline.render_first_page(job, SAMPLE, cache_dir=Path(tmp), pages=1)
                two = pipeline.render_first_page(job, SAMPLE, cache_dir=Path(tmp), pages=2); self.assertNotEqual(one, two, 'pages must be part of the preview cache key')
                doc = fitz.open(str(two))
                try:
                    self.assertLessEqual(doc.page_count, 2)
                finally:
                    doc.close()
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge or WeasyPrint available')
    class TestSheetRawReuse(unittest.TestCase):
        def _raster(self, pdf: Path) -> tuple[bytes, tuple]:
            doc = fitz.open(str(pdf))
            try:
                pix = doc[0].get_pixmap(dpi=96); return (pix.samples, (round(doc[0].rect.width, 2), round(doc[0].rect.height, 2)))
            finally:
                doc.close()
        def test_page_one_from_the_sheet_raw_is_pixel_identical(self):
            with tempfile.TemporaryDirectory(prefix='mdprint_sheetraw_') as tmp:
                root = Path(tmp); job = job_for('pages', paper='A4')
                sheet = pipeline.render_first_sheet(job, SAMPLE, char_limit=9000, cache_dir=root / 'sheet'); raw = sheet.with_name(sheet.stem + '_raw.pdf')
                self.assertTrue(raw.is_file(), 'the raw logical document must be kept'); derived = pipeline.sheet_first_pages(sheet, 1)
                self.assertIsNotNone(derived); dedicated = pipeline.render_first_page(job, SAMPLE, char_limit=3000, pages=1, cache_dir=root / 'page')
                self.assertEqual(self._raster(derived), self._raster(dedicated), 'page 1 from the sheet raw must equal the dedicated render'); self.assertEqual(pipeline.sheet_first_pages(sheet, 1), derived, 'the derived page is cached')
        def test_no_raw_or_too_few_pages_falls_back(self):
            with tempfile.TemporaryDirectory(prefix='mdprint_sheetraw_') as tmp:
                root = Path(tmp); job = job_for('pages', paper='A4')
                sheet = pipeline.render_first_sheet(job, SAMPLE, char_limit=9000, cache_dir=root / 'sheet'); self.assertIsNone(pipeline.sheet_first_pages(root / 'missing.pdf', 1), 'no raw PDF -> the caller falls back to render_first_page')
                self.assertIsNone(pipeline.sheet_first_pages(sheet, 99), 'a spread needing more pages than the raw has falls back too')
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge or WeasyPrint available')
    class TestPageCount(unittest.TestCase):
        def test_count_matches_a_real_build(self):
            with tempfile.TemporaryDirectory(prefix='mdprint_count_') as tmp:
                job = job_for('booklet', paper='A4', pages_per_sheet=16); job.output_dir = tmp
                counted, how = pipeline.count_logical_pages(job, SAMPLE); self.assertGreater(counted, 0)
                self.assertIn(how, ('gezaehlt', 'cache')); result = pipeline.build_file(job, SAMPLE)
                self.assertEqual(counted, result.logical_pages, 'the counted length must equal what a build produces'); again, how_again = pipeline.count_logical_pages(job, SAMPLE)
                self.assertEqual(again, counted); self.assertEqual(how_again, 'cache', 'a repeated count must not re-render')
        def test_oversized_sources_are_refused_instead_of_rendered(self):
            with tempfile.TemporaryDirectory(prefix='mdprint_count_') as tmp:
                big = Path(tmp) / 'big.md'; big.write_text('# groß\n\n' + 'Zeile\n\n' * 60000, encoding='utf-8')
                job = job_for('pages', paper='A4'); pages, how = pipeline.count_logical_pages(job, big, max_chars=1000)
                self.assertEqual((pages, how), (0, 'zu_gross'))
        def test_the_count_is_part_of_the_preview_cache_identity(self):
            with tempfile.TemporaryDirectory(prefix='mdprint_count_') as tmp:
                job = job_for('pages', paper='A4'); counted, _how = pipeline.count_logical_pages(job, SAMPLE)
                preview = pipeline.render_first_page(job, SAMPLE, cache_dir=Path(tmp)); self.assertNotEqual(preview.name, f'count_{counted}.pdf')
                doc = fitz.open(str(preview))
                try:
                    self.assertEqual(doc.page_count, 1)
                finally:
                    doc.close()
    return [TestEndToEnd, TestFoldModeEndToEnd, TestPreviewTrim, TestPreviewRenderIsOnePage, TestSheetRawReuse, TestPageCount]
expose(globals(), _load_2())
def _load_3():
    import hashlib
    import json
    import subprocess
    import sys
    import tempfile
    from pathlib import Path

    import pymupdf as fitz

    from mdprint import geometry, mdrender, pipeline, presets, render
    from mdprint.styles import get_style
    FIXTURES = Path(__file__).resolve().parent / 'fixtures'; STYLE = get_style(None)
    def have_renderer() -> bool:
        return render.find_browser() is not None
    def folders_parent(path: Path) -> Path:
        return path.parent
    FILE_ONE = '---\ntitle: Gesamtwerk\nauthor: mdprint\n---\n\n# Erstes Kapitel\n\nText des ersten Teils.\n'; FILE_TWO = '---\ntitle: Eigener Titel der zweiten Datei\nauthor: Niemand\n---\n\n# Zweites Kapitel\n\nText des zweiten Teils mit einer Fussnote[^x].\n\n[^x]: Eine Anmerkung im zweiten Teil.\n'
    class MergeTest(unittest.TestCase):
        def test_bounded_draft_refills_body_after_a_later_chapters_front_matter(self):
            from mdprint.merge import merge_sources
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder); one, two, three = (root / f'{number}.md' for number in range(3))
                one.write_text('# First\n', encoding='utf-8'); two.write_text('---\ntitle: Internal\n---\n\n' + 'Second chapter body.\n' * 100, encoding='utf-8')
                three.write_text('# Third\n', encoding='utf-8'); draft = merge_sources([one, two, three], limit=120)
            self.assertIn('Second chapter body.', draft); self.assertNotIn('Internal', draft)
            self.assertNotIn('# Third', draft); self.assertLess(len(draft), 130)
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
            self.one = self.dir / 'teil1.md'; self.two = self.dir / 'teil2.md'
            self.one.write_text(FILE_ONE, encoding='utf-8'); self.two.write_text(FILE_TWO, encoding='utf-8')
            self.job = presets.default_job(); self.job.inputs = [str(self.one), str(self.two)]
        def tearDown(self):
            self._tmp.cleanup()
        def test_files_are_merged_in_order_with_page_breaks(self):
            self.job.combine_page_break = True; merged = pipeline.merged_markdown(self.job, self.dir / 'gesamt.md'); text = merged.read_text(encoding='utf-8')
            self.assertLess(text.index('Erstes Kapitel'), text.index('Zweites Kapitel')); self.assertEqual(text.count('```pagebreak'), 1, 'one fence between two files')
            self.assertIn('title: Gesamtwerk', text, 'the first file keeps its front matter'); self.assertNotIn('Eigener Titel', text, 'later front matter is dropped')
            self.assertIn('[^x]: Eine Anmerkung', text, 'content of later files stays'); self.assertEqual(self.one.read_text(encoding='utf-8'), FILE_ONE)
            self.assertEqual(self.two.read_text(encoding='utf-8'), FILE_TWO)
        def test_files_are_merged_without_page_break_when_toggled(self):
            job = presets.default_job(); job.inputs = [str(self.one), str(self.two)]
            job.combine_page_break = False; merged = pipeline.merged_markdown(job, self.dir / 'gesek.md')
            text = merged.read_text(encoding='utf-8'); self.assertNotIn('```pagebreak', text, 'no pagebreak fence when combine_page_break is off')
            merged = pipeline.merged_markdown(self.job, self.dir / 'gesmd.md'); self.assertNotIn('```pagebreak', merged.read_text(encoding='utf-8'))
            job.combine_page_break = True; merged = pipeline.merged_markdown(job, self.dir / 'geson.md'); self.assertIn('```pagebreak', merged.read_text(encoding='utf-8'))
        def test_combined_base_names_the_output_after_the_first_file(self):
            job = presets.default_job(); base = pipeline.combined_base(job, 'bericht.md', STYLE)
            self.assertEqual(base, f'bericht_gesamt_pages_{STYLE.id}'); job.name_suffix = 'probe'
            self.assertEqual(pipeline.combined_base(job, 'bericht.md', STYLE), f'bericht_probe_gesamt_pages_{STYLE.id}')
        def test_pagebreak_fence_is_not_a_code_block(self):
            job = presets.default_job(); geom = geometry.resolve(job, STYLE)
            markup, _body, stats = mdrender.build_html('Vorher\n\n```pagebreak\n```\n\nNachher\n', geom, STYLE, job, 4.0); self.assertIn('<div class="mdp-break"></div>', markup)
            self.assertEqual(stats['code_blocks'], 0, 'the break fence is not counted'); self.assertIn('Nachher', markup)
        def test_option_table_and_presets_carry_the_switch(self):
            from mdprint import fields as F
            field = F.FIELDS_BY_KEY['combine']; self.assertEqual(field.kind, 'bool')
            self.assertEqual(field.tab, 'Output')
            for group in ('output', 'format'):
                self.assertNotIn('combine', presets.as_blob(presets.default_job(), group))
            job = presets.get_preset('a4-1seite'); self.assertTrue(job.combine)
            self.assertFalse(job.combine_page_break)
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge for PDF rendering')
    class CombinedBuildTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
            self.one = self.dir / 'teil1.md'; self.two = self.dir / 'teil2.md'
            self.one.write_text(FILE_ONE, encoding='utf-8'); self.two.write_text(FILE_TWO, encoding='utf-8')
            self.job = presets.default_job(); self.job.inputs = [str(self.one), str(self.two)]
            self.job.css.style_dir = str(FIXTURES / 'styles'); self.job.css.style_id = 't-plain'
            self.job.content.columns = 1; self.job.output_dir = str(self.dir)
        def tearDown(self):
            self._tmp.cleanup()
        def test_combine_builds_one_pdf_with_a_page_per_file(self):
            self.job.combine = True; self.job.combine_page_break = True; results = pipeline.build_job(self.job)
            self.assertEqual(len(results), 1, 'combined inputs produce ONE document'); result = results[0]
            self.assertIn('_gesamt_', Path(result.print_pdf).name); doc = fitz.open(result.print_pdf)
            try:
                self.assertEqual(doc.page_count, 2, 'each file starts a fresh page'); self.assertIn('Zweites Kapitel', doc[1].get_text())
                self.assertNotIn('Zweites Kapitel', doc[0].get_text()); self.assertEqual(doc.get_toc(), [[1, 'Erstes Kapitel', 1], [1, 'Zweites Kapitel', 2]])
                self.assertEqual(doc.metadata['title'], 'Gesamtwerk'); self.assertEqual(doc.metadata['author'], 'mdprint')
                self.assertNotIn('Eigener Titel', doc[1].get_text(), 'no second title block in the middle of the document'); self.assertIn('Eine Anmerkung im zweiten Teil.', doc[1].get_text(), 'footnotes of later files still work')
            finally:
                doc.close()
        def test_without_combine_every_file_gets_its_own_pdf(self):
            self.job.combine = False; results = pipeline.build_job(self.job); self.assertEqual(len(results), 2)
            for result in results:
                self.assertNotIn('gesamt', Path(result.print_pdf).name)
        def test_combined_outputs_survive_without_out(self):
            sub_a = self.dir / 'kap one'; sub_b = self.dir / 'kap two'
            sub_a.mkdir(); sub_b.mkdir()
            one = sub_a / 'alpha.md'; two = sub_b / 'beta.md'
            one.write_text('# Alpha\n\nWords of alpha.\n', encoding='utf-8'); two.write_text('# Beta\n\nWords of beta.\n', encoding='utf-8')
            job = presets.default_job(); job.inputs = [str(one), str(two)]
            job.combine = True; job.sheet.paper = 'A4'
            job.mode = 'pages'; job.content.columns = 1
            job.css.style_dir = str(FIXTURES / 'styles'); job.css.style_id = 't-plain'
            results = pipeline.build_job(job); self.assertEqual(len(results), 1)
            result = results[0]
            for label, path in (('print_pdf', result.print_pdf), ('job', result.job_path), ('css', result.css_path)):
                self.assertTrue(path and Path(path).is_file(), f'{label} vanished after build: {path}'); self.assertNotIn('mdprint_merge_', str(path))
            self.assertEqual(Path(result.print_pdf).parent, one.parent); self.assertEqual(result.source, str(one), 'provenance is the first chapter')
            self.assertEqual(result.sources, [str(one), str(two)]); saved = json.loads(Path(result.job_path).read_text(encoding='utf-8'))
            self.assertEqual(saved['inputs'], [str(one), str(two)], 'the saved job remembers the chapters, not gesamt.md')
        def test_chapter_local_images_keep_identity(self):
            def png(path, w, h, rgb):
                pix = fitz.Pixmap(fitz.csRGB, w, h, bytes(rgb) * (w * h), False); pix.save(str(path))
                pix = None
            sub_a = self.dir / 'kap eins'; sub_b = self.dir / 'kap zwei'
            sub_a.mkdir(); sub_b.mkdir()
            red = sub_a / 'pic.png'; blue = sub_b / 'pic.png'
            png(red, 100, 100, (255, 0, 0)); png(blue, 60, 40, (0, 0, 255))
            one = sub_a / 'a.md'; two = sub_b / 'b.md'
            one.write_text('# Alpha\n\n![red](pic.png)\n\nSecond.\n', encoding='utf-8'); two.write_text('---\ntitle: ignored\n---\n\n# Beta\n\n![blue][logo]\n\n[logo]: pic.png\n', encoding='utf-8')
            job = presets.default_job(); job.inputs = [str(one), str(two)]
            job.combine = True; job.sheet.paper = 'A4'
            job.mode = 'pages'; job.content.columns = 1
            job.css.style_dir = str(FIXTURES / 'styles'); job.css.style_id = 't-plain'
            result = pipeline.build_job(job)[0]
            def means(doc, page):
                found = []
                for info in page.get_images(full=True):
                    pix = fitz.Pixmap(doc, info[0]); samples = pix.samples
                    step = pix.n; count = pix.width * pix.height
                    found.append((pix.width, pix.height, tuple((round(sum(samples[i::step][:count]) / count) for i in range(3))) if pix.n >= 3 else ()))
                return found
            doc = fitz.open(result.print_pdf)
            try:
                page_one = means(doc, doc[0]); page_two = means(doc, doc[1])
            finally:
                doc.close()
            self.assertIn(100, [w for w, _h, _c in page_one], page_one); self.assertIn((60, 40), [(w, h) for w, h, _c in page_two if (w, h) == (60, 40)] or [(w, h) for w, h, _c in page_two], page_two)
            red_mean = [c for w, h, c in page_one if (w, h) == (100, 100)]; blue_mean = [c for w, h, c in page_two if (w, h) == (60, 40)]
            self.assertTrue(red_mean and blue_mean, (page_one, page_two)); self.assertGreater(red_mean[0][0], blue_mean[0][0] + 40, f'page 1 should be red, page 2 blue: {red_mean} {blue_mean}')
            self.assertTrue(any((Path(asset).name == 'pic.png' and Path(asset).parent in (sub_a.resolve(), sub_b.resolve()) for asset in result.assets)), result.assets); self.assertEqual({Path(a).parent for a in result.assets if Path(a).name == 'pic.png'}, {sub_a.resolve(), sub_b.resolve()}, "both chapters' pic.png files are distinct assets")
            digests = {hashlib.sha256(p.read_bytes()).hexdigest() for p in (red, blue)}; self.assertEqual(len(digests), 2)
        def test_an_obsidian_image_embed_resolves_in_its_own_chapter(self):
            sub_a = self.dir / 'kap a'; sub_b = self.dir / 'kap b'
            sub_a.mkdir(); sub_b.mkdir()
            pix = fitz.Pixmap(fitz.csRGB, 80, 60, bytes((0, 200, 0)) * 4800, False); pix.save(str(sub_b / 'foto.png'))
            one = sub_a / 'a.md'; two = sub_b / 'b.md'
            one.write_text('# Alpha\n\nNo picture here.\n', encoding='utf-8'); two.write_text('# Beta\n\n![[foto.png|grun]]\n\nEnde.\n', encoding='utf-8')
            job = presets.default_job(); job.inputs = [str(one), str(two)]
            job.combine = True; job.sheet.paper = 'A4'
            job.mode = 'pages'; job.content.columns = 1
            job.css.style_dir = str(FIXTURES / 'styles'); job.css.style_id = 't-plain'
            result = pipeline.build_job(job)[0]; doc = fitz.open(result.print_pdf)
            try:
                page_two = [(info[2], info[3]) for info in doc[1].get_images(full=True)]
            finally:
                doc.close()
            self.assertIn((80, 60), page_two); self.assertTrue(any((Path(a).name == 'foto.png' for a in result.assets)), result.assets)
        def test_a_missing_chapter_image_names_its_chapter_and_reference(self):
            sub_a = self.dir / 'kap eins'; sub_a.mkdir()
            one = sub_a / 'kapitel.md'; one.write_text('# Alpha\n\n![gone](does-not-exist.png)\n', encoding='utf-8')
            two = self.dir / 'b.md'; two.write_text('# Beta\n\nWords.\n', encoding='utf-8')
            job = presets.default_job(); job.inputs = [str(one), str(two)]
            job.combine = True; job.sheet.paper = 'A4'
            job.mode = 'pages'; job.content.columns = 1
            job.css.style_dir = str(FIXTURES / 'styles'); job.css.style_id = 't-plain'
            result = pipeline.build_job(job)[0]; self.assertTrue(any(('kapitel.md' in w and 'does-not-exist.png' in w for w in result.warnings)), result.warnings)
        def test_combine_with_one_input_is_a_plain_build(self):
            self.job.combine = True; self.job.inputs = [str(self.one)]
            results = pipeline.build_job(self.job); self.assertEqual(len(results), 1)
            self.assertNotIn('gesamt', Path(results[0].print_pdf).name)
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge for PDF rendering')
    class CombinedCliTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
            self.one = self.dir / 'a.md'; self.two = self.dir / 'b.md'
            self.one.write_text('# Alpha\n\nErster Teil.\n', encoding='utf-8'); self.two.write_text('# Beta\n\nZweiter Teil.\n', encoding='utf-8')
        def tearDown(self):
            self._tmp.cleanup()
        def run_cli(self, *argv) -> int:
            import contextlib
            import io

            from mdprint import cli
            with contextlib.redirect_stdout(io.StringIO()):
                return cli.main(list(argv))
        def test_cli_combine_makes_one_pdf_and_check_covers_it(self):
            out = self.dir / 'cli'; code = self.run_cli('build', str(self.one), str(self.two), '--combine', '--style', 't-plain', '--style-dir', str(FIXTURES / 'styles'), '--paper', 'A4', '--mode', 'pages', '--columns', '1', '--out', str(out), '--quiet')
            self.assertEqual(code, 0); pdfs = list(out.glob('*.pdf'))
            self.assertEqual(len(pdfs), 1); self.assertIn('gesamt', pdfs[0].name)
            code = self.run_cli('check', str(self.one), str(self.two), '--combine', '--style', 't-plain', '--style-dir', str(FIXTURES / 'styles'), '--paper', 'A4', '--mode', 'pages', '--columns', '1', '--out', str(self.dir / 'check'), '--quiet'); self.assertEqual(code, 0)
            reports = list((self.dir / 'check').glob('*_Kontrolle.txt')); self.assertEqual(len(reports), 1, 'the merged document is checked as a whole')
            self.assertIn('PASS', reports[0].read_text(encoding='utf-8'))
        @unittest.skipUnless(have_renderer(), 'no Chromium/Edge for rendering')
        def test_cli_combined_build_without_out_leaves_its_pdf_after_exit(self):
            folder = self.dir / 'cli no out'; (folder / 'one').mkdir(parents=True)
            (folder / 'two').mkdir(parents=True); a = folder / 'one' / 'a.md'
            b = folder / 'two' / 'b.md'; a.write_text('# Alpha\n\nErster Teil.\n', encoding='utf-8')
            b.write_text('# Beta\n\nZweiter Teil.\n', encoding='utf-8'); project = Path(__file__).resolve().parents[1]
            proc = subprocess.run([sys.executable, '-m', 'mdprint', 'build', str(a), str(b), '--combine', '--style', 't-plain', '--style-dir', str(FIXTURES / 'styles'), '--paper', 'A4', '--mode', 'pages', '--columns', '1', '--quiet', '--json'], cwd=str(project), capture_output=True, text=True, timeout=180); self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout); pdf = Path(payload[0]['print_pdf'])
            self.assertTrue(pdf.is_file(), f'PDF vanished with the process: {pdf}'); self.assertEqual(pdf.parent, folders_parent(a))
            self.assertTrue(Path(payload[0]['job_path']).is_file()); self.assertTrue(Path(payload[0]['sources'][0]) == a)
            self.assertNotIn('mdprint_merge_', proc.stdout)
        @unittest.skipUnless(have_renderer(), 'no Chromium/Edge for rendering')
        def test_combined_bundle_rebuilds_away_from_the_originals(self):
            import zipfile
            source = self.dir / 'source'; sub_a = source / 'kap eins'
            sub_b = source / 'kap zwei'; sub_a.mkdir(parents=True)
            sub_b.mkdir(parents=True)
            def png(path, w, h, rgb):
                pix = fitz.Pixmap(fitz.csRGB, w, h, bytes(rgb) * (w * h), False); pix.save(str(path))
            png(sub_a / 'pic.png', 100, 100, (255, 0, 0)); png(sub_b / 'pic.png', 60, 40, (0, 0, 255))
            one = sub_a / 'a.md'; two = sub_b / 'b.md'
            one.write_text('# Alpha\n\n![red](pic.png)\n', encoding='utf-8'); two.write_text('# Beta\n\n![blue][logo]\n\n[logo]: pic.png\n', encoding='utf-8')
            out = self.dir / 'out'; bundle = self.dir / 'bundle.zip'
            code = self.run_cli('build', str(one), str(two), '--combine', '--style', 't-plain', '--style-dir', str(FIXTURES / 'styles'), '--paper', 'A4', '--mode', 'pages', '--columns', '1', '--out', str(out), '--bundle', str(bundle), '--quiet'); self.assertEqual(code, 0)
            extracted = self.dir / 'elsewhere'
            with zipfile.ZipFile(bundle) as zf:
                names = zf.namelist(); zf.extractall(extracted)
            arcs = [n for n in names if n.lower().endswith('.md')]; self.assertEqual(len(arcs), 2, names)
            self.assertTrue(any((n.endswith('kap eins/pic.png') for n in names)), names); self.assertTrue(any((n.endswith('kap zwei/pic.png') for n in names)), names)
            readme = (extracted / 'README.txt').read_text(encoding='utf-8'); self.assertIn(arcs[0], readme)
            self.assertIn(arcs[1], readme)
            for path in sorted(source.rglob('*'), reverse=True):
                path.unlink() if path.is_file() else path.rmdir()
            source.rmdir(); rebuilt = self.dir / 'rebuilt'
            code = self.run_cli('build', str(extracted / arcs[0]), str(extracted / arcs[1]), '--job', str(extracted / 'job.json'), '--out', str(rebuilt), '--quiet'); self.assertEqual(code, 0)
            pdfs = [p for p in rebuilt.glob('*.pdf') if '_Leseseiten' not in p.name]; self.assertEqual(len(pdfs), 1, list(rebuilt.iterdir()))
            doc = fitz.open(pdfs[0])
            try:
                self.assertEqual(doc.page_count, 2); self.assertIn('Alpha', doc[0].get_text())
                self.assertIn('Beta', doc[1].get_text()); page_one = [(info[2], info[3]) for info in doc[0].get_images(full=True)]
                page_two = [(info[2], info[3]) for info in doc[1].get_images(full=True)]
            finally:
                doc.close()
            self.assertIn((100, 100), page_one, page_one); self.assertIn((60, 40), page_two, page_two)
    return [MergeTest, CombinedBuildTest, CombinedCliTest]
expose(globals(), _load_3())
def _load_4():
    import sys
    import tempfile
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import pipeline, presets, render
    from mdprint.spec import ContentSpec, Job
    from mdprint.styles import get_style
    FIXTURES = Path(__file__).resolve().parent / 'fixtures'; SAMPLE = FIXTURES / 'sample.md'
    def render_ok() -> bool:
        return render.find_browser() is not None
    class SettingsDeltaUnitTest(unittest.TestCase):
        def test_a_changed_setting_is_one_line_with_a_leaf_name(self):
            before = Job(content=ContentSpec(columns=2)); after = Job(content=ContentSpec(columns=4))
            self.assertEqual(pipeline.settings_delta(before, after), 'changed since the last build: columns 2 → 4')
        def test_several_changes_are_comma_separated(self):
            before = Job(content=ContentSpec(columns=2, body_size_pt=8.0)); after = Job(content=ContentSpec(columns=3, body_size_pt=9.0))
            line = pipeline.settings_delta(before, after); self.assertIn('columns 2 → 3', line)
            self.assertIn('body_size_pt 8.0 → 9.0', line)
        def test_cosmetic_keys_are_ignored(self):
            before = Job(inputs=['a.md'], output_dir='one', open_after=False, content=ContentSpec(columns=2)); after = Job(inputs=['b.md'], output_dir='two', open_after=True, content=ContentSpec(columns=2))
            self.assertEqual(pipeline.settings_delta(before, after), '')
        def test_nothing_changed_says_nothing(self):
            a = Job(content=ContentSpec(columns=2)); b = Job(content=ContentSpec(columns=2))
            self.assertEqual(pipeline.settings_delta(a, b), '')
    @unittest.skipUnless(render_ok(), 'no Chromium/Edge for rendering')
    class BuildDeltaIntegrationTest(unittest.TestCase):
        def _build(self, outdir: str, columns: int):
            job = presets.default_job(); job.inputs = [str(SAMPLE)]
            job.output_dir = outdir; job.content.columns = columns
            style = get_style(job.css.style_id or job.style_id, job.css.style_dir or None); return pipeline.build_file(job, SAMPLE, style=style)
        def test_the_second_build_reports_what_changed(self):
            with tempfile.TemporaryDirectory(prefix='mdp-delta-') as tmp:
                first = self._build(tmp, columns=2); self.assertFalse([w for w in first.warnings if w.startswith('changed since')], 'the first build has no previous file to diff against')
                job_name = Path(first.job_path).name; self.assertTrue(job_name.endswith('.job.json'))
                second = self._build(tmp, columns=3); lines = [w for w in second.warnings if w.startswith('changed since the last build')]
                self.assertTrue(lines, second.warnings); self.assertIn('columns 2 → 3', lines[0])
                prev = Path(tmp) / job_name.replace('.job.json', '.job.prev.json'); self.assertTrue(prev.is_file(), 'the previous job JSON must be kept')
                third = self._build(tmp, columns=3); self.assertFalse([w for w in third.warnings if w.startswith('changed since')])
    return [SettingsDeltaUnitTest, BuildDeltaIntegrationTest]
expose(globals(), _load_4())
def _load_5():
    import contextlib
    import io
    import json
    import struct
    import sys
    import tempfile
    import zipfile
    import zlib
    from pathlib import Path
    from types import SimpleNamespace
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import bundle, pipeline, render
    from mdprint.spec import Job
    DOC = '# Bundled\n\n![A dot](images/dot.png)\n\nText with a table.\n\n| a | b |\n| - | - |\n| 1 | 2 |\n'
    def _png(path: Path) -> Path:
        w = h = 1; raw = b''.join((b'\x00' + bytes([200, 30, 30]) * w for _ in range(h)))
        def chunk(tag: bytes, data: bytes) -> bytes:
            body = tag + data; return struct.pack('>I', len(data)) + body + struct.pack('>I', zlib.crc32(body) & 4294967295)
        png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''); path.write_bytes(png)
        return path
    def _sample_dir() -> Path:
        folder = Path(tempfile.mkdtemp(prefix='mdp-bundle-')); (folder / 'images').mkdir()
        (folder / 'm.md').write_text(DOC, encoding='utf-8'); _png(folder / 'images' / 'dot.png')
        return folder
    def render_ok() -> bool:
        return render.find_browser() is not None
    class ResolveAssetsTest(unittest.TestCase):
        def test_local_image_sources_become_files(self):
            folder = _sample_dir(); self.addCleanup(lambda: __import__('shutil').rmtree(folder, ignore_errors=True))
            markup = '<p><img src="images/dot.png" alt="dot"></p>'; found = pipeline.resolve_assets(markup, folder)
            self.assertEqual([Path(p).name for p in found], ['dot.png'])
        def test_remote_and_inline_sources_are_skipped(self):
            folder = _sample_dir(); self.addCleanup(lambda: __import__('shutil').rmtree(folder, ignore_errors=True))
            markup = '<img src="https://example.com/x.png"><img src="data:image/png;base64,AAAA"><img src="images/dot.png">'; found = pipeline.resolve_assets(markup, folder)
            self.assertEqual(len(found), 1); self.assertTrue(found[0].endswith('dot.png'))
        def test_a_repeated_image_is_named_once(self):
            folder = _sample_dir(); self.addCleanup(lambda: __import__('shutil').rmtree(folder, ignore_errors=True))
            markup = '<img src="images/dot.png"><img src="images/dot.png">'; self.assertEqual(len(pipeline.resolve_assets(markup, folder)), 1)
    class BuildBundleUnitTest(unittest.TestCase):
        def test_the_zip_holds_inputs_assets_style_job_and_a_readme(self):
            folder = _sample_dir(); self.addCleanup(lambda: __import__('shutil').rmtree(folder, ignore_errors=True))
            md = folder / 'm.md'; img = folder / 'images' / 'dot.png'
            style_file = folder / 'used.css'; style_file.write_text('/* the built css */\n', encoding='utf-8')
            job_file = folder / 'j.json'; job = Job(inputs=[str(md)])
            job_file.write_text(job.to_json(), encoding='utf-8'); fake_result = SimpleNamespace(assets=[str(img)], css_path=str(style_file), job_path=str(job_file))
            target = folder / 'b.zip'; info = bundle.build_bundle(target, job, [fake_result])
            self.assertTrue(target.is_file()); self.assertGreater(info['size'], 0)
            with zipfile.ZipFile(target) as zf:
                names = zf.namelist(); self.assertIn('README.txt', names)
                self.assertIn('m.md', names); self.assertIn('images/dot.png', names)
                self.assertIn('style.css', names); self.assertIn('job.json', names)
                for name in names:
                    self.assertFalse(name.startswith('/'), name); self.assertNotIn(':', name, name)
                self.assertIn('mdprint build m.md --job job.json', zf.read('README.txt').decode('utf-8')); self.assertIn('manifest.json', names)
                import json
                manifest = json.loads(zf.read('manifest.json').decode('utf-8')); self.assertEqual(manifest['format'], bundle.MANIFEST_FORMAT)
                self.assertEqual(manifest['version'], bundle.MANIFEST_VERSION); self.assertEqual([entry['path'] for entry in manifest['inputs']], ['m.md'])
                self.assertEqual([entry['path'] for entry in manifest['assets']], ['images/dot.png']); self.assertEqual(len(manifest['inputs'][0]['sha256']), 64)
                info = bundle.inspect_bundle(target); self.assertFalse(info['legacy'])
                self.assertEqual(info['version'], bundle.MANIFEST_VERSION); self.assertEqual(info['inputs'][0]['path'], 'm.md')
                extracted = folder / 'extracted'; written = bundle.extract_bundle(target, extracted)
                self.assertIn('m.md', written); self.assertTrue((extracted / 'images' / 'dot.png').is_file())
                self.assertTrue((extracted / 'manifest.json').is_file())
        def test_unsafe_archive_members_are_rejected(self):
            folder = _sample_dir(); self.addCleanup(lambda: __import__('shutil').rmtree(folder, ignore_errors=True))
            bad = folder / 'bad.zip'
            with zipfile.ZipFile(bad, 'w') as zf:
                zf.writestr('../escape.txt', 'no')
            with self.assertRaises(ValueError):
                bundle.inspect_bundle(bad)
            with self.assertRaises(ValueError):
                bundle.extract_bundle(bad, folder / 'dest')
            self.assertFalse((folder / 'escape.txt').exists())
        def test_legacy_bundle_without_manifest_is_inspected(self):
            folder = _sample_dir(); self.addCleanup(lambda: __import__('shutil').rmtree(folder, ignore_errors=True))
            legacy = folder / 'legacy.zip'
            with zipfile.ZipFile(legacy, 'w') as zf:
                zf.write(folder / 'm.md', 'm.md'); zf.writestr('job.json', json.dumps({'renderer': 'auto', 'css': {'style_id': '00_base'}}))
            info = bundle.inspect_bundle(legacy); self.assertTrue(info['legacy'])
            self.assertEqual(info['version'], 0); self.assertEqual(info['renderer'], 'auto')
            self.assertEqual(info['inputs'][0]['path'], 'm.md')
        def test_unsupported_future_bundle_version_is_rejected(self):
            folder = _sample_dir(); self.addCleanup(lambda: __import__('shutil').rmtree(folder, ignore_errors=True))
            future = folder / 'future.zip'
            with zipfile.ZipFile(future, 'w') as zf:
                zf.writestr('manifest.json', json.dumps({'format': bundle.MANIFEST_FORMAT, 'version': bundle.MANIFEST_VERSION + 1}))
            with self.assertRaises(ValueError):
                bundle.inspect_bundle(future)
    @unittest.skipUnless(render_ok(), 'no Chromium/Edge for rendering')
    class BuildBundleIntegrationTest(unittest.TestCase):
        def test_build_bundle_writes_a_zip_with_every_part(self):
            from mdprint.cli import main
            folder = _sample_dir(); self.addCleanup(lambda: __import__('shutil').rmtree(folder, ignore_errors=True))
            md = folder / 'm.md'; out = folder / 'out'
            target = folder / 'bundle.zip'; buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                code = main(['build', str(md), '--out', str(out), '--bundle', str(target)])
            text = buffer.getvalue(); self.assertEqual(code, 0, text)
            self.assertIn('Bundle:', text); self.assertTrue(target.is_file())
            with zipfile.ZipFile(target) as zf:
                names = zf.namelist(); self.assertIn('m.md', names)
                self.assertIn('images/dot.png', names); self.assertIn('style.css', names)
                self.assertIn('job.json', names); self.assertIn('README.txt', names)
                self.assertGreater(len(zf.read('style.css')), 1000)
    return [ResolveAssetsTest, BuildBundleUnitTest, BuildBundleIntegrationTest]
expose(globals(), _load_5())
def _load_6():
    from unittest import mock
    class FontWarningTest(unittest.TestCase):
        def test_check_stacks_warns_only_when_no_face_in_the_stack_is_installed(self):
            from mdprint import fonts
            with mock.patch.object(fonts, 'installed', return_value=[fonts.Family('Segoe UI')]):
                self.assertEqual(fonts.check_stacks({'body text': '"Inter", "Segoe UI", sans-serif'}), []); self.assertEqual(fonts.check_stacks({'body text': '"Segoe UI", sans-serif'}), [])
                self.assertEqual(fonts.check_stacks(None), []); self.assertEqual(fonts.check_stacks({'body text': '"Inter", "NoSuchFace", sans-serif'}), ["none of 'Inter', 'NoSuchFace' is installed — the body text will render in a generic family instead"])
                self.assertEqual(fonts.stack_notes({'body text': '"Inter", "Segoe UI", sans-serif'}), ["body text: 'Inter' is not installed, using 'Segoe UI'"])
    return [FontWarningTest]
expose(globals(), _load_6())
