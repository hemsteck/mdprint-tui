"""Consolidated behaviour suite: render (7 original module(s)).
Sources: test_cache.py, test_cache_keys.py, test_golden_pdfs.py, test_reproducible.py, test_settled_render.py, test_warmbrowser.py, test_vivliostyle.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import os
    import tempfile
    import time
    from pathlib import Path

    from mdprint import cache
    def touch(path: Path, size: int=1024, age_s: float=0.0) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(b'x' * size)
        if age_s:
            stamp = time.time() - age_s; os.utime(path, (stamp, stamp))
        return path
    class CacheRootTest(unittest.TestCase):
        def setUp(self):
            self.tmp = tempfile.TemporaryDirectory(prefix='mdprint_cache_'); self.root = Path(self.tmp.name)
            self.addCleanup(self.tmp.cleanup)
        def test_env_override(self):
            old = os.environ.get(cache.CACHE_ENV); os.environ[cache.CACHE_ENV] = str(self.root)
            self.addCleanup(lambda: os.environ.__setitem__(cache.CACHE_ENV, old) if old is not None else os.environ.pop(cache.CACHE_ENV, None)); self.assertEqual(cache.cache_dir(), self.root)
        def test_explicit_wins(self):
            self.assertEqual(cache.cache_dir(self.root / 'sub'), self.root / 'sub')
        def test_default_is_the_project_scratch(self):
            old = os.environ.pop(cache.CACHE_ENV, None); self.addCleanup(lambda: os.environ.__setitem__(cache.CACHE_ENV, old) if old is not None else None)
            self.assertEqual(cache.cache_dir().name, '.cache')
    class ClassifyTest(unittest.TestCase):
        def test_families(self):
            cases = {'swatch_123.png': 'swatch', 'swatch_123.pdf': 'swatch', 'preview_123.html': 'preview', 'preview_123.pdf': 'preview', 'preview_doc_3_138.png': 'raster', 'count_123.html': 'count', 'count_123.pdf': 'count', 'warm-profile-4711': 'profile', 'stilprobe.md': 'other'}
            for name, want in cases.items():
                self.assertEqual(cache.classify(Path(name)), want, name)
        def test_folder_counts_as_content(self):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); (root / 'swatches').mkdir()
                touch(root / 'swatches' / 'swatch_9.png'); self.assertEqual(cache.classify(root / 'swatches'), 'swatch')
                empty = root / 'leer'; empty.mkdir()
                self.assertEqual(cache.classify(empty), 'other')
    class StatsTest(unittest.TestCase):
        def test_stats_counts_every_family(self):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); touch(root / 'preview_a.html', 1000)
                touch(root / 'preview_a.pdf', 2000); touch(root / 'swatches' / 'swatch_a.png', 500)
                info = cache.stats(root); self.assertEqual(info['files'], 3)
                self.assertAlmostEqual(info['bytes'], 3500, delta=5); self.assertIn('preview', info['kinds'])
                self.assertIn('swatch', info['kinds']); self.assertEqual(info['kinds']['swatch']['files'], 1)
        def test_missing_folder_is_empty_not_an_error(self):
            info = cache.stats(Path('does-not-exist-4711')); self.assertEqual(info['files'], 0)
            self.assertEqual(info['mb'], 0.0)
    class PruneTest(unittest.TestCase):
        def setUp(self):
            self.tmp = tempfile.TemporaryDirectory(prefix='mdprint_cache_'); self.root = Path(self.tmp.name)
            self.addCleanup(self.tmp.cleanup)
        def _tree(self):
            touch(self.root / 'preview_old.html', 2 * cache.MB, age_s=3600); touch(self.root / 'swatches' / 'swatch_old.png', 2 * cache.MB, age_s=1800)
            touch(self.root / 'preview_fresh.html', 2 * cache.MB, age_s=5); touch(self.root / f'warm-profile-{os.getpid()}' / 'lock', 1024, age_s=3600)
        def test_nothing_deleted_below_budget(self):
            self._tree(); report = cache.prune(self.root, budget_mb=1000)
            self.assertEqual(report['deleted'], 0); self.assertTrue((self.root / 'preview_old.html').is_file())
        def test_oldest_goes_first_and_not_one_file_more(self):
            self._tree(); report = cache.prune(self.root, budget_mb=5)
            self.assertEqual(report['deleted'], 1); self.assertFalse((self.root / 'preview_old.html').is_file(), 'the oldest entry must be the first to go')
            self.assertTrue((self.root / 'swatches' / 'swatch_old.png').is_file(), 'a second file must only go when the budget demands it'); self.assertTrue((self.root / 'preview_fresh.html').is_file(), 'a file inside the grace period must survive')
        def test_prunes_until_it_fits(self):
            self._tree(); report = cache.prune(self.root, budget_mb=3.5)
            self.assertEqual(report['deleted'], 2, '6 MB must shrink to under 3.5 MB'); self.assertLessEqual(report['kept_mb'], 3.5)
            self.assertTrue((self.root / 'preview_fresh.html').is_file())
        def test_live_profile_is_never_deleted(self):
            self._tree(); cache.prune(self.root, budget_mb=1)
            self.assertTrue((self.root / f'warm-profile-{os.getpid()}').is_dir(), "the running process's browser profile must survive")
        def test_foreign_profile_survives_the_grace_period_then_goes(self):
            touch(self.root / 'warm-profile-999999' / 'lock', 2 * cache.MB, age_s=60); cache.prune(self.root, budget_mb=0.5)
            self.assertTrue((self.root / 'warm-profile-999999').is_dir(), 'a recent profile may still have a live owner'); os.utime(self.root / 'warm-profile-999999', (time.time() - cache.PROFILE_GRACE_S - 60,) * 2)
            report = cache.prune(self.root, budget_mb=0.5); self.assertEqual(report['deleted'], 1)
            self.assertFalse((self.root / 'warm-profile-999999').is_dir(), 'a stale profile must be reclaimed')
        def test_report_is_describable(self):
            self._tree(); text = cache.describe(cache.prune(self.root, budget_mb=100))
            self.assertIn('Cache:', text); self.assertIn('MB', text)
    class ClearTest(unittest.TestCase):
        def test_clear_removes_everything_but_live_profiles(self):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); touch(root / 'preview_a.pdf', 1024)
                touch(root / 'swatches' / 'swatch_a.png', 1024); touch(root / f'warm-profile-{os.getpid()}' / 'lock', 1024)
                report = cache.clear(root); self.assertEqual(report['deleted'], 2)
                self.assertFalse((root / 'preview_a.pdf').exists()); self.assertFalse((root / 'swatches').exists())
                self.assertTrue((root / f'warm-profile-{os.getpid()}').exists())
        def test_clear_on_missing_folder_is_a_noop(self):
            with tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(cache.clear(Path(tmp) / 'nope')['deleted'], 0)
    return [CacheRootTest, ClassifyTest, StatsTest, PruneTest, ClearTest]
expose(globals(), _load_1())
def _load_2():
    import os
    import subprocess
    import sys
    from pathlib import Path
    ROOT = Path(__file__).resolve().parent.parent
    class StableKeyTest(unittest.TestCase):
        def test_digest_is_deterministic_and_sized(self):
            from mdprint.keys import stable_digest, stable_key
            self.assertEqual(stable_digest('a', 1, 2.5), stable_digest('a', 1, 2.5)); self.assertNotEqual(stable_digest('a'), stable_digest('b'))
            self.assertEqual(len(stable_digest('x', digits=8)), 8); self.assertEqual(len(stable_digest('x')), 10)
            self.assertEqual(stable_key('x'), stable_key('x')); self.assertNotEqual(stable_key('x'), stable_key('y'))
        def test_swatch_key_is_equal_across_processes(self):
            code = "import sys; sys.path.insert(0, %r)\nfrom mdprint import presets, swatch\nprint(swatch.swatch_key(presets.default_job(), '09-swiss-minimal'))\n" % str(ROOT); env = dict(os.environ, PYTHONHASHSEED='random')
            runs = []
            for _ in range(2):
                proc = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=env, timeout=180); self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
                runs.append(proc.stdout.strip())
            self.assertTrue(runs[0], 'no key printed'); self.assertEqual(runs[0], runs[1], f'the cache key changed between processes: {runs}')
        def test_swatch_key_still_varies_with_the_settings(self):
            from mdprint import presets, swatch
            job = presets.default_job(); base = swatch.swatch_key(job, 't-plain')
            job.sheet.paper = 'A5'; self.assertNotEqual(base, swatch.swatch_key(job, 't-plain'))
    return [StableKeyTest]
expose(globals(), _load_2())
def _load_3():
    import difflib
    import json
    import os
    import re
    import sys
    import tempfile
    import textwrap
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    GOLDEN = Path(__file__).resolve().parent / 'golden'; EXPECTED = GOLDEN / 'expected'
    UPDATE = os.environ.get('MDPRINT_UPDATE_GOLDEN') == '1'; TEXT_LIMIT = 2000
    DIFF_WIDTH = 100; FIXTURES: dict[str, dict] = {'01_plain': {'word': 'Nimbuswalk'}, '02_table_caption': {'word': 'NEBULA-7'}, '03_code_lines': {'word': 'SCANFENCE', 'content': {'code_line_numbers': True}}, '04_image_caption': {'word': 'RIDGEMARK'}, '05_footnotes': {'word': 'FOOTMINT'}, '06_figrefs': {'word': 'BENCHMARK47', 'content': {'caption_numbers': 'document'}}, '07_frontmatter': {'word': 'TITLEBANNER'}, '08_running_head': {'word': 'HEADMARK', 'content': {'caption_numbers': 'section', 'chapter_breaks': True}, 'content_pages': {'body_size_pt': 24.0, 'margins_mm': [40, 40, 40, 40]}, 'sheet': {'running_head': '{chapter} · {page}/{pages}', 'running_head_position': 'header-center'}}}
    MODES: tuple[tuple[str, dict], ...] = (('pages', {}), ('labels', {'pages_per_sheet': 8}))
    def collapse(text: str) -> str:
        return re.sub('\\s+', ' ', text).strip()
    def summarise(pdf_path: str | Path, word: str) -> dict:
        import pymupdf as fitz
        doc = fitz.open(pdf_path)
        try:
            pages = doc.page_count; raw = '\n'.join((page.get_text() for page in doc))
            drawings = len(doc[0].get_drawings()) if pages else 0
        finally:
            doc.close()
        return {'pages': pages, 'drawings': drawings, 'word_count': raw.lower().count(word.lower()), 'text': collapse(raw)[:TEXT_LIMIT]}
    def build(stem: str, spec: dict, mode: str, sheet_extra: dict, outdir: str) -> str:
        from mdprint import pipeline, presets
        job = presets.default_job(); job.content.columns = 2
        job.renderer = 'chromium'; job.mode = mode
        settings = dict(spec.get('content') or {}); settings.update(spec.get(f'content_{mode}') or {})
        for key, value in settings.items():
            setattr(job.content, key, value)
        sheet = {'sheet_identify': 'off', **(spec.get('sheet') or {})}; sheet.update(sheet_extra)
        for key, value in sheet.items():
            setattr(job.sheet, key, value)
        job.inputs = [str(GOLDEN / f'{stem}.md')]; job.output_dir = outdir
        result = pipeline.build_job(job, progress=lambda *_a: None)[0]
        if not result.print_pdf:
            raise AssertionError(f'{stem}/{mode}: build produced no PDF ({result.warnings})')
        return result.print_pdf
    def _wrapped(text: str) -> list[str]:
        return textwrap.wrap(text, width=DIFF_WIDTH) or ['']
    def text_diff(expected: str, got: str) -> str:
        left, right = (_wrapped(expected), _wrapped(got))
        for index, (a, b) in enumerate(zip(left, right)):
            if a != b:
                head = f'first differing line {index + 1}:\n  expected: {a}\n       got: {b}'; break
        else:
            head = f'texts share every wrapped line but differ in length: expected {len(expected)} chars, got {len(got)}'
        diff = difflib.unified_diff(left, right, fromfile='expected', tofile='got', lineterm='', n=1); return head + '\n--- unified diff ---\n' + '\n'.join(list(diff)[:24])
    class GoldenPdfTest(unittest.TestCase):
        def test_every_golden_matches_its_expectation(self):
            from mdprint import render
            if render.find_browser() is None:
                self.skipTest('golden PDFs require Chromium/Edge')
            sources = sorted((p.stem for p in GOLDEN.glob('*.md'))); self.assertEqual(sources, sorted(FIXTURES), 'tests/golden/*.md and the FIXTURES table have drifted apart — every golden needs an entry (with its distinctive word) or it is silently untested')
            for stem in sources:
                spec = FIXTURES[stem]
                with self.subTest(fixture=stem):
                    self._check_one(stem, spec)
        def _check_one(self, stem: str, spec: dict) -> None:
            got: dict[str, dict] = {}
            with tempfile.TemporaryDirectory(prefix=f'mdp-golden-{stem}-') as tmp:
                for mode, sheet_extra in MODES:
                    got[mode] = summarise(build(stem, spec, mode, sheet_extra, tmp), spec['word'])
            path = EXPECTED / f'{stem}.json'
            if UPDATE:
                EXPECTED.mkdir(parents=True, exist_ok=True); payload = {'word': spec['word'], 'modes': got}
                path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + '\n', encoding='utf-8'); return
            if not path.is_file():
                self.fail(f'no expectation for {stem} at {path}: generate it with MDPRINT_UPDATE_GOLDEN=1 python -m unittest tests.test_golden_pdfs')
            expected = json.loads(path.read_text(encoding='utf-8')); self.assertEqual(expected.get('word'), spec['word'], f'{stem}: the stored expectation was written for a different word')
            self._compare(stem, spec['word'], expected.get('modes') or {}, got)
        def _compare(self, stem: str, word: str, expected: dict, got: dict) -> None:
            for mode, _extra in MODES:
                exp = expected.get(mode); self.assertIsNotNone(exp, f'{stem}/{mode}: expectation for this mode is missing')
                cur = got[mode]; self.assertEqual(exp['pages'], cur['pages'], f"{stem}/{mode}: page count changed ({exp['pages']} → {cur['pages']})")
                self.assertEqual(exp['drawings'], cur['drawings'], f"{stem}/{mode}: vector drawings on page 1 changed ({exp['drawings']} → {cur['drawings']}) — a guide or rule was added or dropped"); self.assertEqual(exp['word_count'], cur['word_count'], f"{stem}/{mode}: {word!r} appears {exp['word_count']} times in the expectation but {cur['word_count']} now — a caption, note or span is printed twice (or was lost)")
                if exp['text'] != cur['text']:
                    self.fail(f'{stem}/{mode}: extracted text changed\n' + text_diff(exp['text'], cur['text']))
    return [GoldenPdfTest]
expose(globals(), _load_3())
def _load_4():
    import os
    import re
    import tempfile
    from pathlib import Path
    from unittest import mock

    import pymupdf as fitz

    from mdprint import pdfops
    from mdprint.paper import PT_PER_MM
    _ID_RE = re.compile(b'/ID\\s*\\[\\s*<([0-9A-Fa-f]*)>\\s*<([0-9A-Fa-f]*)>\\s*\\]')
    def _small_pdf(path: Path, label: str='x') -> Path:
        doc = fitz.open(); page = doc.new_page(width=210 * PT_PER_MM, height=297 * PT_PER_MM)
        page.insert_text((60, 80), label); doc.save(path)
        doc.close(); return path
    class EnvSwitchTest(unittest.TestCase):
        def setUp(self):
            self._env = mock.patch.dict(os.environ, {}, clear=False); self._env.start()
            self.addCleanup(self._env.stop)
            for key in ('MDPRINT_REPRODUCIBLE', 'SOURCE_DATE_EPOCH'):
                os.environ.pop(key, None)
        def test_off_by_default(self):
            self.assertFalse(pdfops.reproducible()); self.assertEqual(pdfops.fixed_dates(), {})
        def test_flag_on(self):
            os.environ['MDPRINT_REPRODUCIBLE'] = '1'; self.assertTrue(pdfops.reproducible())
            self.assertEqual(pdfops.fixed_dates()['creationDate'], pdfops.REPRO_DATE)
        def test_source_date_epoch(self):
            os.environ['SOURCE_DATE_EPOCH'] = '1700000000'; self.assertTrue(pdfops.reproducible())
            self.assertEqual(pdfops.fixed_dates()['modDate'], 'D:20231114221320Z')
        def test_garbage_epoch_does_not_switch_it_on(self):
            os.environ['SOURCE_DATE_EPOCH'] = 'yesterday'; self.assertFalse(pdfops.reproducible())
    class NormaliseIdsTest(unittest.TestCase):
        def setUp(self):
            self._env = mock.patch.dict(os.environ, {'MDPRINT_REPRODUCIBLE': '1'}); self._env.start()
            self.addCleanup(self._env.stop); os.environ.pop('SOURCE_DATE_EPOCH', None)
        def test_two_runs_of_the_same_document_become_identical(self):
            with tempfile.TemporaryDirectory() as tmp:
                a = _small_pdf(Path(tmp) / 'a.pdf'); b = _small_pdf(Path(tmp) / 'b.pdf')
                self.assertNotEqual(a.read_bytes(), b.read_bytes(), 'MuPDF must randomise /ID'); pdfops.normalise_ids(a)
                pdfops.normalise_ids(b); self.assertEqual(a.read_bytes(), b.read_bytes())
        def test_rewrite_keeps_the_file_size_and_validity(self):
            with tempfile.TemporaryDirectory() as tmp:
                pdf = _small_pdf(Path(tmp) / 'c.pdf'); self.assertRegex(pdf.read_bytes(), b'/ID\\s*\\[', 'MuPDF wrote no /ID for this file to normalise')
                before_ids = _ID_RE.findall(pdf.read_bytes()); before_len = len(pdf.read_bytes())
                pdfops.normalise_ids(pdf); self.assertNotEqual(before_ids, _ID_RE.findall(pdf.read_bytes()), 'the trailer /ID was not rewritten')
                self.assertEqual(len(pdf.read_bytes()), before_len, 'the /ID rewrite must not shift any xref offset'); doc = fitz.open(pdf)
                try:
                    self.assertEqual(doc.page_count, 1); self.assertEqual(doc[0].get_text().strip(), 'x')
                finally:
                    doc.close()
        def test_idempotent(self):
            with tempfile.TemporaryDirectory() as tmp:
                pdf = _small_pdf(Path(tmp) / 'd.pdf'); self.assertTrue(pdfops.normalise_ids(pdf))
                self.assertFalse(pdfops.normalise_ids(pdf), 'a second pass has nothing to do')
        def test_off_leaves_the_file_alone(self):
            with mock.patch.dict(os.environ, {'MDPRINT_REPRODUCIBLE': '0'}):
                with tempfile.TemporaryDirectory() as tmp:
                    pdf = _small_pdf(Path(tmp) / 'e.pdf'); before = pdf.read_bytes()
                    self.assertFalse(pdfops.normalise_ids(pdf)); self.assertEqual(pdf.read_bytes(), before)
    return [EnvSwitchTest, NormaliseIdsTest]
expose(globals(), _load_4())
def _load_5():
    import tempfile
    from pathlib import Path
    from unittest.mock import patch

    import pymupdf as fitz

    from mdprint import pipeline, presets
    from mdprint.geometry import resolve
    class SettledRenderTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.addCleanup(self._tmp.cleanup)
            self.root = Path(self._tmp.name); self.md = self.root / 'doc.md'
            self.md.write_text('# Title\n\nSome text.\n', encoding='utf-8'); self.job = presets.default_job()
            self.cache = self.root / 'cache'; self.renders = []
        def fake_typeset(self, job, md, style, char_limit, dependencies=None):
            key = (job.content.columns, job.content.body_font, job.effective_style_id(), tuple(sorted(job.css.variables.items())), char_limit); return (f'<html>{key}</html>', resolve(job, style))
        def fake_render(self, html, key, renderer, html_path, pdf_path, **kwargs):
            self.renders.append(key)
            with fitz.open() as pdf:
                for _ in range(3):
                    pdf.new_page()
                pdf.save(pdf_path)
            return {'engine': 'fake'}
        def test_count_preview_and_1_1_share_one_settled_render(self):
            with patch.object(pipeline.cache, '_typeset_html', side_effect=self.fake_typeset), patch.object(pipeline.cache, 'render_raw', side_effect=self.fake_render):
                pages, how = pipeline.count_logical_pages(self.job, self.md, cache_dir=self.cache); self.assertEqual((pages, how), (3, 'gezaehlt'))
                self.assertEqual(len(self.renders), 1); pages2, how2 = pipeline.count_logical_pages(self.job, self.md, cache_dir=self.cache)
                self.assertEqual((pages2, how2), (3, 'cache')); preview = pipeline.render_first_page(self.job, self.md, cache_dir=self.cache, pages=1)
                self.assertEqual(len(self.renders), 1, 'preview derives from the settled render'); self.assertNotEqual(preview.name, 'count_3.pdf')
                with fitz.open(preview) as pdf:
                    self.assertEqual(pdf.page_count, 1)
                sheet = pipeline.render_first_sheet(self.job, self.md, cache_dir=self.cache); self.assertTrue(sheet.is_file())
        def test_document_css_and_dimension_changes_invalidate_settled_render(self):
            with patch.object(pipeline.cache, '_typeset_html', side_effect=self.fake_typeset), patch.object(pipeline.cache, 'render_raw', side_effect=self.fake_render):
                pipeline.count_logical_pages(self.job, self.md, cache_dir=self.cache); self.assertEqual(len(self.renders), 1)
                self.job.content.columns = 2; _pages, how = pipeline.count_logical_pages(self.job, self.md, cache_dir=self.cache)
                self.assertEqual(how, 'gezaehlt'); self.assertEqual(len(self.renders), 2)
                self.job.css.variables = {'--mdp-body-size': '9pt'}; _pages, how = pipeline.count_logical_pages(self.job, self.md, cache_dir=self.cache)
                self.assertEqual(how, 'gezaehlt'); self.assertEqual(len(self.renders), 3)
                self.job.content.body_font = 'Other Font'; _pages, how = pipeline.count_logical_pages(self.job, self.md, cache_dir=self.cache)
                self.assertEqual(how, 'gezaehlt'); self.assertEqual(len(self.renders), 4)
        def test_register_settled_copies_raw_pdf_for_matching_html(self):
            raw = self.root / 'raw.pdf'
            with fitz.open() as pdf:
                pdf.new_page(); pdf.save(raw)
            style = pipeline.get_style(self.job.effective_style_id()); target = pipeline.register_settled(self.job, self.md, style, '<html>same</html>', raw, cache_dir=self.cache)
            self.assertIsNotNone(target); self.assertTrue(Path(target).is_file())
            self.assertEqual(Path(target).read_bytes(), raw.read_bytes())
    return [SettledRenderTest]
expose(globals(), _load_5())
def _load_6():
    import os
    import tempfile
    from pathlib import Path
    from unittest import mock

    from mdprint import render, warmbrowser
    HTML = '<!doctype html><html><head><meta charset="utf-8"><style>\n@page { size: 100mm 50mm; margin: 4mm }\nbody { font-family: sans-serif; font-size: 9pt }\n</style></head><body><h1>Warm</h1><p>Renderer probe 4711</p></body></html>'
    def browser() -> Path | None:
        return render.find_browser()
    @unittest.skipUnless(browser(), 'no Chromium/Edge available')
    class WarmBrowserTest(unittest.TestCase):
        def setUp(self):
            self.tmp = tempfile.TemporaryDirectory(prefix='mdprint_warm_'); self.root = Path(self.tmp.name)
            self.html = self.root / 'page.html'; self.html.write_text(HTML, encoding='utf-8')
            self.addCleanup(self.tmp.cleanup); self.addCleanup(warmbrowser.stop_warm)
        def _size_mm(self, pdf: Path) -> tuple[int, int]:
            import pymupdf as fitz
            doc = fitz.open(str(pdf))
            try:
                return (round(doc[0].rect.width / 72 * 25.4), round(doc[0].rect.height / 72 * 25.4))
            finally:
                doc.close()
        def test_free_port_is_usable(self):
            port = warmbrowser.free_port(); self.assertIsInstance(port, int)
            self.assertGreater(port, 1024)
        def test_warm_render_matches_the_one_shot_path(self):
            cold = self.root / 'cold.pdf'; render.render_pdf(self.html, cold)
            warm = self.root / 'warm.pdf'; browser_obj = warmbrowser.get_warm()
            browser_obj.print_pdf(self.html, warm); self.assertEqual(self._size_mm(cold), (100, 50), 'cold: @page size honoured')
            self.assertEqual(self._size_mm(warm), (100, 50), 'warm: @page size honoured')
            import pymupdf as fitz
            for pdf in (cold, warm):
                doc = fitz.open(str(pdf))
                try:
                    self.assertIn('Renderer probe 4711', doc[0].get_text())
                finally:
                    doc.close()
        def test_browser_is_started_once_and_reused(self):
            browser_obj = warmbrowser.get_warm()
            for i in range(3):
                browser_obj.print_pdf(self.html, self.root / f'out{i}.pdf')
            self.assertEqual(browser_obj.starts, 1, 'one browser must serve every render'); self.assertEqual(browser_obj.renders, 3)
            self.assertTrue(browser_obj.alive()); stats = warmbrowser.stats()
            self.assertTrue(stats['running']); self.assertEqual(stats['starts'], 1)
            self.assertEqual(stats['renders'], 3)
        def test_stop_releases_the_browser(self):
            browser_obj = warmbrowser.get_warm(); browser_obj.print_pdf(self.html, self.root / 'a.pdf')
            warmbrowser.stop_warm(); self.assertFalse(browser_obj.alive(), 'the process must be gone after stop')
            self.assertFalse(warmbrowser.stats()['running']); browser_obj.print_pdf(self.html, self.root / 'b.pdf')
            self.assertEqual(browser_obj.starts, 2)
        def test_render_html_to_pdf_uses_the_warm_browser(self):
            out = self.root / 'via_api.pdf'; info = render.render_html_to_pdf(self.html, out)
            self.assertIn('warm', info['engine'], info['engine']); self.assertTrue(out.is_file())
        def test_disabled_env_falls_back_to_one_shot(self):
            out = self.root / 'cold_api.pdf'; os.environ[warmbrowser.DISABLE_ENV] = '0'
            self.addCleanup(lambda: os.environ.pop(warmbrowser.DISABLE_ENV, None)); info = render.render_html_to_pdf(self.html, out)
            self.assertNotIn('warm', info['engine'], info['engine']); self.assertFalse(warmbrowser.stats()['running'])
            self.assertTrue(out.is_file())
        def test_a_broken_warm_browser_never_costs_the_render(self):
            out = self.root / 'fallback.pdf'
            with mock.patch.object(warmbrowser, 'get_warm', side_effect=warmbrowser.CdpError('no browser for you')):
                info = render.render_html_to_pdf(self.html, out)
            self.assertIn('exit', info['engine'], info['engine']); self.assertTrue(out.is_file(), 'the one-shot path must have produced the PDF')
        def test_print_pdf_reports_a_usable_file(self):
            out = self.root / 'reported.pdf'; info = warmbrowser.get_warm().print_pdf(self.html, out)
            self.assertEqual(Path(info['path']).name, out.name); self.assertTrue(Path(info['path']).is_file())
            self.assertGreater(info['bytes'], 600); self.assertIn('warm', info['engine'])
        def test_a_non_browser_executable_fails_with_a_message(self):
            shell = os.environ.get('COMSPEC') or '/bin/false'; broken = warmbrowser.WarmBrowser(Path(shell), self.root / 'profile2', start_timeout=8.0)
            try:
                broken.start(); self.fail('a shell must not expose a CDP endpoint')
            except warmbrowser.CdpError as exc:
                self.assertTrue(str(exc).strip(), 'the error must carry a message')
            finally:
                broken.stop()
    return [WarmBrowserTest]
expose(globals(), _load_6())
def _load_7():
    import os
    import re
    import tempfile
    from pathlib import Path

    import pymupdf as fitz

    from mdprint import pipeline, presets
    from mdprint.flow import FLOAT_LINK
    from mdprint.geometry import resolve
    from mdprint.source_map import TABLE_SOURCE_PREFIX
    from mdprint.styles import get_style
    from mdprint.typesetting import Document
    from mdprint.vivliostyle import check_float_pages
    SAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'dense-print-sample.md'
    class VivliostyleTest(unittest.TestCase):
        def setUp(self):
            scratch = tempfile.TemporaryDirectory(); self.addCleanup(scratch.cleanup)
            self.path = Path(scratch.name); self.job = presets.default_job()
            self.job.renderer = 'vivliostyle'; self.job.content.columns = 4
            self.job.content.body_size_pt = 7.5; self.style = get_style(self.job.effective_style_id())
        def test_explicit_markdown_span_reaches_the_layout(self):
            source = self.path / 'span.md'; source.write_text('# Test\n\n<!-- mdprint:span=3 -->\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n', encoding='utf-8')
            document = Document(self.job, source, self.style, resolve(self.job, self.style)); html, stats = document.typeset()
            self.assertEqual(stats['table_spans'], [3]); self.assertIn('style="--mdp-fluid-span:3"', html)
            self.assertNotIn('mdprint:span=3', html)
        def short_table_input(self):
            source = self.path / 'float.md'; source.write_text('# Review\n\nReference paragraph.\n\nTable: Test results\n| Row identifier | More descriptive cell contents |\n| --- | --- |\n| Alpha marker | Demand stays below the chosen daily threshold |\n| Beta marker | Repeat the check after the morning shift |\n| Gamma marker | Read the entire note before final review |\n\nThe following text can fill the space the table leaves open.\n', encoding='utf-8')
            return source
        def test_short_captioned_table_is_a_float_with_a_tracked_anchor(self):
            source = self.short_table_input(); document = Document(self.job, source, self.style, resolve(self.job, self.style))
            html, stats = document.typeset(); self.assertEqual(stats['table_spans'], [2])
            self.assertIn('class="mdp-fluid-float"', html); self.assertIn(f'{FLOAT_LINK}1/anchor', html)
            self.assertIn(f'{FLOAT_LINK}1/end', html); self.job.content.table_page_floats = False
            inline, _ = document.typeset(); self.assertNotIn('class="mdp-fluid-float"', inline)
        def test_float_guard_rejects_long_deferrals_and_split_tables(self):
            for table, end, expected in ((1, 1, True), (2, 2, False), (1, 2, False), (0, 0, True)):
                with self.subTest(table=table, end=end), fitz.open() as pdf:
                    for _ in range(3):
                        pdf.new_page()
                    for role, index in (('anchor', 0), ('table', table), ('end', end)):
                        pdf[index].insert_link({'kind': fitz.LINK_URI, 'from': fitz.Rect(10, 10, 15, 15), 'uri': f'{FLOAT_LINK}1/{role}'})
                    path = self.path / f'guard-{table}-{end}.pdf'; pdf.save(path)
                    with fitz.open(path) as result:
                        self.assertEqual(check_float_pages(result, FLOAT_LINK, ['1'], strip=True), expected); result.saveIncr()
                    with fitz.open(path) as result:
                        self.assertFalse(any((page.get_links() for page in result)))
        @unittest.skipUnless(os.environ.get('MDPRINT_RUN_VIVLIOSTYLE_TESTS'), 'requires a local Vivliostyle runtime')
        def test_exact_print_and_reader_proof(self):
            result = pipeline.build_file(self.job, SAMPLE, style=self.style, outdir=self.path, proof_dir=self.path, log_build=False); self.assertIn('Vivliostyle', result.engine)
            self.assertFalse(result.content_findings)
            with fitz.open(result.print_pdf) as pdf:
                self.assertEqual(len(pdf), 2); self.assertIn('Vivliostyle', pdf.metadata['producer'])
                self.assertEqual(len(pdf.get_toc()), 9); self.assertEqual([len(page.search_for('Width in millimeters')) for page in pdf], [1, 1])
                rows = re.findall('(?m)^\\s*(\\d+) mm\\s*$', '\n'.join((page.get_text() for page in pdf))); self.assertEqual([int(row) for row in rows], list(range(5, 151, 2)))
                self.assertGreater(pdf[1].search_for('Read the column headers again')[0].x0, 430)
            with fitz.open(result.reader_pdf) as reader:
                self.assertEqual(len(reader), result.logical_pages)
        @unittest.skipUnless(os.environ.get('MDPRINT_RUN_VIVLIOSTYLE_TESTS'), 'requires a local Vivliostyle runtime')
        def test_table_sources_follow_continued_rows_in_a_combined_proof(self):
            first, second = (self.path / 'first.md', self.path / 'second.md'); first.write_text('# First chapter\n\nRead this before the table.\n', encoding='utf-8')
            prelude = '---\ntitle: Details\n---\n\n# Second chapter\n\nTable: Amounts\n| Id | Amount |\n| --- | ---: |\n'; rows = ['| [Reference](https://example.com/) | 1 units |']
            rows += [f'| item-{index} | {index} units |' for index in range(2, 100)]; second.write_text(prelude + '\n'.join(rows) + '\n', encoding='utf-8')
            self.job.inputs = [str(first), str(second)]; self.job.combine = self.job.keep_html = self.job.sheet.cover_page = True
            self.job.content.columns, self.job.content.body_size_pt = (1, 10.0); result = pipeline.build_file(self.job, first, style=self.style, outdir=self.path, log_build=False, track_table_sources=True)
            row = next((hit for hit in result.table_hits if hit.cell.line == 104 and hit.cell.column == 2)); self.assertEqual(row.cell.path, str(second))
            headers = [hit.page for hit in result.table_hits if hit.cell.line == 8 and hit.cell.column == 2]; self.assertGreater(row.page, min(headers))
            self.assertIn(row.page, headers); self.assertFalse(result.table_findings, result.table_findings)
            self.assertNotIn('table_hits', result.as_dict()); self.assertNotIn(TABLE_SOURCE_PREFIX, Path(result.html_path).read_text(encoding='utf-8'))
            with fitz.open(result.reader_pdf) as pdf:
                self.assertIn('95 units', pdf[row.page].get_textbox(fitz.Rect(row.box))); links = {link.get('uri', '') for page in pdf for link in page.get_links()}
                self.assertIn('https://example.com/', links); self.assertFalse(any((uri.startswith(TABLE_SOURCE_PREFIX) for uri in links)))
            with fitz.open(result.print_pdf) as pdf:
                self.assertFalse(any((link.get('uri', '').startswith(TABLE_SOURCE_PREFIX) for page in pdf for link in page.get_links())))
        @unittest.skipUnless(os.environ.get('MDPRINT_RUN_VIVLIOSTYLE_TESTS'), 'requires a local Vivliostyle runtime')
        def test_preflight_names_the_markdown_line_of_a_hidden_table_row(self):
            source = self.path / 'hidden-row.md'; source.write_text('# Records\n\n| Id | Value |\n| --- | --- |\n| first | retained |\n| second | hidden |\n| third | retained |\n', encoding='utf-8')
            self.job.inputs = [str(source)]; self.job.css.extra_css = 'tbody tr:nth-child(2) { display: none; }'
            proof = pipeline.build_file(self.job, source, outdir=self.path, emit_extras=False, log_build=False, track_table_sources=True); self.assertEqual([(issue.cell.line, issue.reason) for issue in proof.table_findings], [(6, 'row-unlocated')])
            self.assertIn((None, proof.table_findings[0].message()), proof.content_findings)
        @unittest.skipUnless(os.environ.get('MDPRINT_RUN_VIVLIOSTYLE_TESTS'), 'requires a local Vivliostyle runtime')
        def test_global_callout_colours_override_both_kind_presets(self):
            source = self.path / 'callouts.md'; source.write_text('# Proof\n\n> [!NOTE]\n> A note.\n\n> [!WARNING]\n> A warning.\n', encoding='utf-8')
            self.job.inputs = [str(source)]; self.job.css.variables = {'--mdp-callout-bg': '#ffaacc', '--mdp-callout-ink': '#123456'}
            result = pipeline.build_file(self.job, source, outdir=self.path, emit_extras=False, log_build=False)
            with fitz.open(result.print_pdf) as pdf:
                fills = [tuple((round(channel * 255) for channel in drawing['fill'])) for page in pdf for drawing in page.get_drawings() if drawing['fill'] is not None]
            self.assertEqual(fills.count((255, 170, 204)), 2); self.assertEqual(fills.count((18, 52, 86)), 2)
        @unittest.skipUnless(os.environ.get('MDPRINT_RUN_VIVLIOSTYLE_TESTS'), 'requires a local Vivliostyle runtime')
        def test_short_table_floats_below_following_prose_without_tracking_links(self):
            result = pipeline.build_file(self.job, self.short_table_input(), style=self.style, outdir=self.path, log_build=False); self.assertFalse(result.content_findings)
            with fitz.open(result.print_pdf) as pdf:
                self.assertEqual(len(pdf), 1); page = pdf[0]
                caption = page.search_for('Test results')[0]; prose = page.search_for('The following text')[0]
                self.assertGreater(caption.y0, prose.y0); self.assertGreater(page.search_for('Gamma marker')[0].y0, caption.y0)
                self.assertFalse(any((link.get('uri', '').startswith(FLOAT_LINK) for link in page.get_links())))
        @unittest.skipUnless(os.environ.get('MDPRINT_RUN_VIVLIOSTYLE_TESTS'), 'requires a local Vivliostyle runtime')
        def test_style_controls_in_a_combined_packet(self):
            first, second = (self.path / 'first.md', self.path / 'second.md'); first.write_text('# Packet introduction\n\n' + '\n\n'.join((f'Paragraph {i:02} describes a separate observation.' for i in range(24))), encoding='utf-8')
            second.write_text('# Packet appendix\n\n<!-- mdprint:span=2 -->\n\nTable: Packet values\n| Label | Value |\n| --- | --- |\n| Last measurement | 200 |\n\n## Neighboring section\n\nRead this beside the table.\n\n ```text title="Packet code listing"\nCODEPROBE ' + 'x' * 23 + '\n```\n', encoding='utf-8'); self.job.inputs = [str(first), str(second)]
            self.job.combine = True; self.job.content.table_page_floats = False
            self.job.content.code_caption = True
            for rule, caption, code_size in (('none', 'above', '8pt'), ('solid', 'below', 'calc(9pt + 1pt)')):
                with self.subTest(rule=rule):
                    self.job.content.column_rule = rule; self.job.content.table_caption = caption
                    self.job.css.variables = {'code-size': code_size}; result = pipeline.build_file(self.job, first, style=self.style, outdir=self.path, log_build=False)
                    self.assertFalse(result.content_findings)
                    with fitz.open(result.print_pdf) as pdf:
                        self.assertEqual(len(pdf), 2); intro, appendix = (pdf[0], pdf[1])
                        self.assertTrue(intro.search_for('Paragraph 23')); self.assertTrue(appendix.search_for('Packet appendix'))
                        lines = [d for d in intro.get_drawings() if d['rect'].width < 2 and d['rect'].height > 30]; self.assertEqual(bool(lines), rule == 'solid')
                        values = appendix.search_for('Packet values')[0]; last_row = appendix.search_for('Last measurement')[0]
                        self.assertEqual(values.y0 > last_row.y0, caption == 'below'); neighbor = appendix.search_for('Neighboring section')[0]
                        lead = appendix.search_for('Read this beside')[0]; self.assertGreater(neighbor.x0, last_row.x1)
                        self.assertAlmostEqual(lead.x0, neighbor.x0, delta=5); self.assertGreater(lead.y0, neighbor.y0)
                        listing = appendix.search_for('Packet code listing')[0]; spans = [span for block in appendix.get_text('dict')['blocks'] for line in block.get('lines', []) for span in line['spans']]
                        code = next((span for span in spans if span['text'].startswith('CODEPROBE'))); self.assertAlmostEqual(code['size'], 10 if rule == 'solid' else 8, delta=0.1)
                        self.assertGreater(listing.y0, code['bbox'][1])
        @unittest.skipUnless(os.environ.get('MDPRINT_RUN_VIVLIOSTYLE_TESTS'), 'requires a local Vivliostyle runtime')
        def test_heading_keep_toggle_changes_the_printed_page(self):
            source = self.path / 'heading-keep.md'; source.write_text('Page filler\n\n## Review heading\n\nReview paragraph.\n', encoding='utf-8')
            self.job.content.columns = 1; self.job.content.margins_mm = [10] * 4
            self.job.css.extra_css = 'main p:first-of-type {height: 265mm;} h2 + p {height: 20mm; break-inside: avoid;}'
            for keep in (False, True):
                with self.subTest(keep=keep):
                    self.job.content.keep_headings_with_next = keep; result = pipeline.build_file(self.job, source, style=self.style, outdir=self.path, log_build=False)
                    with fitz.open(result.print_pdf) as pdf:
                        self.assertEqual(len(pdf), 2); self.assertTrue(pdf[int(keep)].search_for('Review heading'))
                        self.assertTrue(pdf[1].search_for('Review paragraph.'))
        @unittest.skipUnless(os.environ.get('MDPRINT_RUN_VIVLIOSTYLE_TESTS'), 'requires a local Vivliostyle runtime')
        def test_several_prose_blocks_use_free_tracks_alongside_a_table(self):
            source = self.path / 'side-prose.md'; rows = '\n'.join((f'| Evidence {i:02} | Follow-up needed after review |' for i in range(1, 17)))
            prose = '\n\n'.join((f'Review note {i} has one detail to check before approval.' for i in range(1, 7))); source.write_text('# Review\n\n<!-- mdprint:span=2 -->\n\n| Item | Status |\n| --- | --- |\n' + rows + '\n\n## Next section\n\n' + prose + '\n', encoding='utf-8')
            result = pipeline.build_file(self.job, source, style=self.style, outdir=self.path, log_build=False); self.assertFalse(result.content_findings)
            with fitz.open(result.print_pdf) as pdf:
                self.assertEqual(len(pdf), 1); page = pdf[0]
                last_row = page.search_for('Evidence 16')[0]; start = page.search_for('Evidence 01')[0]
                hits = [page.search_for(f'Review note {i}')[0] for i in range(1, 7)]; self.assertTrue(all((hit.x0 > start.x1 and hit.y0 < last_row.y0 for hit in hits)))
                self.assertGreater(hits[-1].x0 - hits[0].x0, 100); self.assertEqual(re.findall('Review note (\\d)', page.get_text()), list('123456'))
            self.job.content.wide_table_flow = 'prose-below'; result = pipeline.build_file(self.job, source, style=self.style, outdir=self.path, log_build=False)
            self.assertFalse(result.content_findings)
            with fitz.open(result.print_pdf) as pdf:
                page = pdf[0]; row = page.search_for('Evidence 16')[0]
                self.assertGreater(page.search_for('Review note 1')[0].y0, row.y1); self.assertEqual(re.findall('Review note (\\d)', page.get_text()), list('123456'))
    return [VivliostyleTest]
expose(globals(), _load_7())
