"""Consolidated behaviour suite: tables (7 original module(s)).
Sources: test_table_columns.py, test_table_spans.py, test_tablecaptions.py, test_table_preflight.py, test_sheet_identity.py, test_block_layout.py, test_mdpasses_split.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import tempfile
    from pathlib import Path

    from mdprint.table_columns import measure_column_bounds, normalise_rows, solve_widths
    FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'styles'
    class FakeFont:
        def text_length(self, text, fontsize=10):
            return len(str(text)) * float(fontsize) * 0.55
    class ColumnSolverTest(unittest.TestCase):
        def test_bounds_respect_content_floor_and_per_column_min_max(self):
            rows = [['ID', 'Description'], ['A', 'This is a much longer description that wraps']]; bounds = measure_column_bounds(rows, FakeFont(), 10, padding=3, column_min_pt=[35, 0], column_max_pt=[60, 200])
            self.assertEqual(len(bounds.minimum), 2); self.assertGreaterEqual(bounds.minimum[0], 35)
            self.assertLessEqual(bounds.preferred[0], bounds.minimum[0] + 1e-06); self.assertLessEqual(bounds.minimum[0], 66.0)
            self.assertGreater(bounds.preferred[1], bounds.preferred[0])
        def test_widths_fill_available_and_share_slack_balanced(self):
            rows = [['a', 'b'], ['c', 'd']]; solution = solve_widths(rows, FakeFont(), 10, 300, dash_weights=None)
            self.assertAlmostEqual(sum(solution.widths), 300, places=5); self.assertAlmostEqual(solution.widths[0], 150, delta=0.01)
            self.assertAlmostEqual(solution.widths[1], 150, delta=0.01); self.assertFalse(solution.overflow)
            self.assertAlmostEqual(sum(solution.percents), 100, places=5)
        def test_dash_weights_bias_balanced_slack(self):
            rows = [['a', 'b'], ['c', 'd']]; solution = solve_widths(rows, FakeFont(), 10, 300, dash_weights=[1, 3])
            self.assertAlmostEqual(sum(solution.widths), 300, places=5); self.assertGreater(solution.widths[1], solution.widths[0] * 2.2)
            self.assertAlmostEqual(solution.widths[0] / solution.widths[1], 1 / 3, delta=0.08)
        def test_content_proportions_win_when_content_is_uneven(self):
            rows = [['ID', 'Notes'], ['1', 'A much longer note that needs much more room']]; solution = solve_widths(rows, FakeFont(), 10, 320)
            self.assertGreater(solution.widths[1], solution.widths[0] * 2); self.assertAlmostEqual(sum(solution.widths), 320, places=5)
        def test_overflow_safety_strict_and_nonstrict(self):
            rows = [['header' + str(i) for i in range(18)], ['value' + str(i) for i in range(18)]]
            with self.assertRaisesRegex(ValueError, 'too many fields'):
                solve_widths(rows, FakeFont(), 10, 80, strict=True)
            solution = solve_widths(rows, FakeFont(), 10, 80, strict=False); self.assertTrue(solution.overflow)
            self.assertEqual(len(solution.widths), 18); self.assertTrue(all((width >= 0 for width in solution.widths)))
            self.assertAlmostEqual(sum(solution.widths), 80, places=5)
        def test_minimum_pt_floor_models_decimal_alignment(self):
            rows = [['Value'], ['12.5'], ['1234.50']]; solution = solve_widths(rows, FakeFont(), 10, 300, column_min_pt=[60])
            self.assertGreaterEqual(solution.widths[0], 60 - 1e-06); self.assertAlmostEqual(sum(solution.widths), 300, places=5)
        def test_normalise_rows_accepts_cell_objects(self):
            class Cell:
                def __init__(self, text):
                    self._text = text
                def text(self):
                    return self._text
            rows = normalise_rows([[Cell('  a   b '), ' c\xa0d ']]); self.assertEqual(rows, [['a b', 'c d']])
    class AutoMarkupTest(unittest.TestCase):
        def build(self, source, **content):
            from mdprint import cssbuild, mdrender
            from mdprint.geometry import resolve
            from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
            from mdprint.styles import get_style
            style = get_style('t-plain', FIXTURES); job = Job(mode='pages', style_id=style.id, content=ContentSpec(columns=4, **content), css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)), sheet=SheetSpec(paper='A4'))
            geom = resolve(job, style); code_pt = float(cssbuild.override_vars(job, style, geom)['--mdp-code-size'].removesuffix('pt'))
            markup, _body, stats = mdrender.build_html(source, geom, style, job, code_pt); return (markup, stats, geom, job)
        def widths(self, markup):
            import re
            return [float(value) for value in re.findall('<col style="width:([\\d.]+)%">', markup)]
        def test_auto_layout_emits_measured_nonuniform_columns(self):
            source = '| ID | Notes |\n|---|---|\n| A | This is a long description that wraps over lines |\n'; markup, _stats, _geom, _job = self.build(source, table_layout='auto')
            widths = self.widths(markup); self.assertEqual(len(widths), 2)
            self.assertAlmostEqual(sum(widths), 100, delta=0.1); self.assertGreater(widths[1], widths[0] * 2)
            self.assertNotIn('<colgroup>', self.build(source)[0], 'style layout leaves widths to CSS')
        def test_auto_layout_uses_dash_weights(self):
            source = '| a | b |\n|:--:|------:|\n| c | d |\n'; narrow, _stats, _geom, _job = self.build(source, table_layout='auto', table_width_from_dashes=False)
            weighted, _stats, _geom, _job = self.build(source, table_layout='auto', table_width_from_dashes=True); left, right = self.widths(narrow)
            weighted_left, weighted_right = self.widths(weighted); self.assertAlmostEqual(left, 50, delta=0.1)
            self.assertAlmostEqual(right, 50, delta=0.1); self.assertGreater(weighted_right, right)
            self.assertLess(weighted_left, left); self.assertAlmostEqual(weighted_left + weighted_right, 100, delta=0.1)
        def test_float_wrap_wins_over_full_table_span(self):
            source = '| ID | Notes |\n|---|---|\n| A | text |\n'; markup, stats, _geom, _job = self.build(source, table_wrap='left', table_span='full')
            self.assertIn('mdp-table-wrap-left', markup); self.assertNotIn('mdp-table-wide', markup)
            self.assertEqual(stats['wide_tables'], 0); widths = self.widths(markup) if '<colgroup>' in markup else []
            if widths:
                self.assertEqual(len(widths), 2)
        def test_explicit_span_beats_span_floor_and_toggle(self):
            source = '| a | b |\n|---|---|\n| c | d |\n'; markup, stats, _geom, _job = self.build(source, table_span='half', span_wide_tables=False, span_min_table_cols=4)
            self.assertIn('mdp-table-wide', markup); self.assertEqual(stats['span_widths'], [2])
            markup, stats, _geom, _job = self.build(source, table_span='full', span_wide_tables=False, span_min_table_cols=4); self.assertEqual(stats['span_widths'], [4])
            self.assertIn('mdp-table-wide', markup)
    def have_renderer() -> bool:
        from mdprint import render
        try:
            return bool(render.find_browser())
        except Exception:
            return False
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge for PDF rendering')
    class AutoColumnRenderTest(unittest.TestCase):
        def test_measured_columns_reach_the_printed_pdf(self):
            import pymupdf as fitz

            from mdprint import pipeline
            from mdprint.geometry import resolve
            from mdprint.paper import PT_PER_MM
            from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
            from mdprint.styles import get_style
            from mdprint.warmbrowser import DocumentLoadError
            style = get_style('01-ieee-compact'); job = Job(mode='pages', style_id=style.id, renderer='chromium', content=ContentSpec(columns=1, table_layout='auto'), css=CssSpec(style_id=style.id), sheet=SheetSpec(paper='A4'))
            geom = resolve(job, style)
            with tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / 'auto-columns.md'; source.write_text('| ID | Notes |\n|---|---|\n| A | A much longer note that needs a wide column |\n', encoding='utf-8')
                try:
                    result = pipeline.build_file(job, source, style=style)
                except DocumentLoadError as error:
                    if 'ERR_BLOCKED_BY_ADMINISTRATOR' in str(error):
                        self.skipTest('Chromium policy blocks local print documents')
                    raise
                doc = fitz.open(result.print_pdf)
                try:
                    header = {}
                    for word in doc[0].get_text('words'):
                        if word[4] in {'ID', 'Notes'}:
                            header[word[4]] = word[0]
                    self.assertEqual(set(header), {'ID', 'Notes'}); first_column = header['Notes'] - header['ID']
                    table_width = geom.column_w_mm * PT_PER_MM; self.assertLess(first_column, table_width * 0.4, f'ID column {first_column:.1f} pt of {table_width:.1f} pt table')
                    self.assertGreater(first_column, 0)
                finally:
                    doc.close()
    return [FakeFont, ColumnSolverTest, AutoMarkupTest, AutoColumnRenderTest]
expose(globals(), _load_1())
def _load_2():
    import sys
    import tempfile
    from pathlib import Path

    from mdprint import cssbuild, mdrender, pipeline
    from mdprint.geometry import resolve
    from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
    from mdprint.styles import get_style
    FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'styles'; SAMPLE = Path(__file__).resolve().parent / 'fixtures' / 'sample.md'
    def have_renderer() -> bool:
        from mdprint import render
        try:
            return bool(render.find_browser())
        except Exception:
            return False
    def table_doc(widths) -> str:
        parts = []
        for n in widths:
            head = ' | '.join((f'H{i}' for i in range(n))); rule = ' | '.join(('---' for _ in range(n)))
            row = ' | '.join((f'c{i}' for i in range(n))); parts.append(f'| {head} |\n| {rule} |\n| {row} |')
        head = ' | '.join((f'H{i}' for i in range(3))); return '# Spans\n\nText before the tables.\n\n' + '\n\n'.join(parts) + '\n'
    class SpanMarkupTest(unittest.TestCase):
        def render(self, columns=4, source=None, **content_kw):
            style = get_style('t-plain', FIXTURES); job = Job(mode='pages', style_id=style.id, content=ContentSpec(columns=columns, **content_kw), css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)), sheet=SheetSpec(paper='A4'))
            geom = resolve(job, style); code_pt = float(cssbuild.override_vars(job, style, geom)['--mdp-code-size'].removesuffix('pt'))
            markup, _body, stats = mdrender.build_html(source or table_doc((1, 2, 3, 4, 7)), geom, style, job, code_pt); return (markup, stats, geom, job)
        def test_span_follows_the_table_width(self):
            markup, stats, geom, _job = self.render(columns=4); self.assertEqual(geom.content_columns, 4)
            self.assertEqual(stats['span_widths'], [2, 3, 4, 4], '1-column stays inline, then 2, 3, and full width'); self.assertEqual(stats['wide_tables'], 4)
            self.assertIn('class="mdp-span mdp-span-2 mdp-table-wide"', markup); self.assertIn('class="mdp-span mdp-span-3 mdp-table-wide"', markup)
            self.assertEqual(markup.count('class="mdp-span mdp-table-wide"'), 2, 'the 4- and 7-column tables span everything')
        def test_grades_adapt_to_the_text_width(self):
            for columns, expected in ((2, [2, 2, 2, 2]), (3, [2, 3, 3, 3]), (4, [2, 3, 4, 4]), (6, [2, 3, 4, 6])):
                _m, stats, geom, _j = self.render(columns=columns); self.assertEqual(stats['span_widths'], expected, f'{geom.content_columns} text columns')
        def test_narrow_tables_stay_inside_their_column(self):
            markup, stats, _geom, _job = self.render(columns=4); first = markup[markup.index('<table'):]
            self.assertTrue(first.startswith('<table data-mdp-role="table">'), 'the 1-column table stays inside its column'); self.assertEqual(stats['tables'], 5)
        def test_a_single_text_column_has_nothing_to_span(self):
            _m, stats, _geom, _job = self.render(columns=1); self.assertEqual(stats['wide_tables'], 0)
            self.assertEqual(stats['span_widths'], [])
        def test_the_switch_turns_widening_off(self):
            _m, stats, _geom, _job = self.render(columns=4, span_wide_tables=False); self.assertEqual(stats['wide_tables'], 0)
        def test_explicit_table_width_modes(self):
            _m, stats, _geom, _job = self.render(columns=4, table_span='column'); self.assertEqual(stats['wide_tables'], 0)
            _m, stats, _geom, _job = self.render(columns=4, table_span='half'); self.assertEqual(stats['span_widths'], [2, 2, 2, 2, 2])
            self.assertEqual(stats['wide_tables'], 5); markup, stats, _geom, _job = self.render(columns=4, table_span='full')
            self.assertEqual(stats['span_widths'], [4, 4, 4, 4, 4]); self.assertEqual(markup.count('class="mdp-span mdp-table-wide"'), 5)
        def test_table_width_is_a_job_setting_with_validation(self):
            from mdprint import fields
            from mdprint.spec import Job
            self.assertEqual(Job().content.table_span, 'auto'); self.assertEqual(fields.FIELDS_BY_KEY['content.table_span'].choices, ('auto', 'column', 'half', 'full'))
            fields.set_value(Job(), 'content.table_span', 'half'); bad = Job()
            bad.content.table_span = 'diagonal'; self.assertIn('content.table_span.invalid', {issue.code for issue in bad.validate_findings()})
        def test_the_floor_can_hold_tables_inside_their_column(self):
            _m, stats, _geom, _job = self.render(columns=4, span_min_table_cols=4); self.assertEqual(stats['span_widths'], [4, 4])
        def test_the_width_variable_is_published(self):
            style = get_style('t-plain', FIXTURES); job = Job(mode='pages', style_id=style.id, content=ContentSpec(columns=4), css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)), sheet=SheetSpec(paper='A4'))
            geom = resolve(job, style); variables = cssbuild.override_vars(job, style, geom)
            self.assertIn('--mdp-column-width', variables); self.assertIn('--mdp-column-gap', variables)
            css = cssbuild.build_css(job, style, geom)
            for grade in (2, 3, 4):
                self.assertIn(f'main .mdp-span-{grade}{{width:calc({grade}*var(--mdp-column-width)', css, f'the {grade}-column width rule must be in the CSS')
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge for PDF rendering')
    class SpanRenderTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
        def tearDown(self):
            self._tmp.cleanup()
        def test_partial_spans_reach_the_pdf(self):
            import pymupdf

            from mdprint.warmbrowser import DocumentLoadError
            mm = 72 / 25.4; style = get_style('01-ieee-compact')
            job = Job(mode='pages', style_id=style.id, renderer='chromium', content=ContentSpec(columns=4), css=CssSpec(style_id=style.id), sheet=SheetSpec(paper='A4')); source = Path(self.dir) / 'spans.md'
            source.write_text(table_doc((2, 3, 4)), encoding='utf-8')
            try:
                result = pipeline.build_file(job, source, style=style)
            except DocumentLoadError as error:
                if 'ERR_BLOCKED_BY_ADMINISTRATOR' in str(error):
                    self.skipTest('Chromium policy blocks local print documents')
                raise
            doc = pymupdf.open(result.print_pdf)
            try:
                page = doc[0]; geom = resolve(job, style)
                pitch = geom.column_w_mm + geom.column_gap_mm; rows: dict[float, list[tuple[float, str]]] = {}
                for word in page.get_text('words'):
                    x0, y0, text = (word[0], word[1], word[4])
                    if text.startswith('H') and text[1:].isdigit():
                        rows.setdefault(round(y0, 1), []).append((x0 / mm, text))
                tables = [sorted(cells) for cells in rows.values() if len(cells) > 1]; self.assertEqual(len(tables), 3, 'three tables on the page')
                measured = [round(cells[-1][0] - cells[0][0], 1) for cells in tables]; expected = [round((len(cells) - 1) * pitch, 1) for cells in tables]
                for got, want, cells in zip(measured, expected, tables):
                    self.assertAlmostEqual(got, want, delta=5.0, msg=f'{len(cells)}-column table: header pitch {got} mm, expected {want} mm (one column is {geom.column_w_mm:.1f} mm)')
            finally:
                doc.close()
    return [SpanMarkupTest, SpanRenderTest]
expose(globals(), _load_2())
def _load_3():
    import tempfile
    from pathlib import Path

    import pymupdf as fitz

    from mdprint import fields, geometry, mdrender, presets, tablecaptions
    from mdprint.spec import Job
    from mdprint.styles import get_style
    HEADER_TABLE = '\n<table class="mdp-table-wide"><caption class="mdp-table-caption">\n<span class="mdp-caption-number">Table 1.</span> Bench values</caption>\n<thead><tr><th>id</th><th>reading</th><th>unit</th></tr></thead>\n<tbody><tr><td>a</td><td>12.4</td><td>bar</td></tr></tbody></table>\n'; MULTI_HEADER = '\n<table><caption class="mdp-table-caption">Quarterly metrics</caption>\n<thead><tr><th>Group A</th><th>Group B</th></tr>\n<tr><th>id</th><th>unit</th></tr></thead>\n<tbody><tr><td>1</td><td>kg</td></tr></tbody></table>\n<table><thead><tr><th>no caption</th></tr></thead></table>\n'
    def _page_with_rows(page, caption, rows, *, ys=(40, 70)):
        if caption:
            page.insert_text((40, 30), caption, fontsize=9)
        for row_y, cells in zip(ys, rows):
            for x, text in zip((40, 110, 190, 280), cells):
                page.insert_text((x, row_y), text, fontsize=9)
    class TableCaptionHtmlTest(unittest.TestCase):
        def test_extracts_caption_and_header_cells_and_skips_uncaptioned_tables(self):
            infos = tablecaptions.tables_from_html(HEADER_TABLE); self.assertEqual(len(infos), 1)
            self.assertIn('Table 1.', infos[0].caption); self.assertEqual(infos[0].header_cells, ('id', 'reading', 'unit'))
            self.assertEqual(infos[0].header_tokens, ('id', 'reading', 'unit')); multi = tablecaptions.tables_from_html(MULTI_HEADER)
            self.assertEqual(len(multi), 1); self.assertEqual(multi[0].caption, 'Quarterly metrics')
            self.assertEqual(multi[0].header_cells, ('Group A', 'Group B', 'id', 'unit'))
        def test_captioned_markdown_fixture_renders_extractable_table_info(self):
            root = Path(__file__).resolve().parents[1]; source = root / 'tests' / 'fixtures' / 'split_table_captioned.md'
            job = presets.default_job(); job.inputs = [str(source)]
            job.content.caption_numbers = 'document'; style = get_style(job.effective_style_id())
            geom = geometry.resolve(job, style); markup, _body, _stats = mdrender.build_html(source.read_text(encoding='utf-8'), geom, style, job, 10.0, mdrender.RenderStats())
            infos = tablecaptions.tables_from_html(markup); self.assertEqual(len(infos), 1)
            self.assertIn('Table 1.', infos[0].caption); self.assertIn('Calibration readings', infos[0].caption)
            self.assertEqual(infos[0].header_cells, ('id', 'reading', 'unit', 'note'))
        def test_setting_exists_in_tables_section_and_defaults_off(self):
            job = Job(); self.assertFalse(job.content.table_continuation_caption)
            fields.set_value(job, 'content.table_continuation_caption', True); self.assertTrue(job.content.table_continuation_caption)
            self.assertEqual(fields.FIELDS_BY_KEY['content.table_continuation_caption'].label, 'Continuation captions')
    class TableCaptionStampTest(unittest.TestCase):
        def test_stamps_caption_on_continuation_pages_only(self):
            infos = tablecaptions.tables_from_html(HEADER_TABLE)
            with tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'in.pdf'; out = Path(tmp) / 'out.pdf'
                with fitz.open() as doc:
                    page1 = doc.new_page(); _page_with_rows(page1, 'Table 1. Bench values', [('id', 'reading', 'unit'), ('a', '12.4', 'bar')])
                    page2 = doc.new_page(); _page_with_rows(page2, None, [('id', 'reading', 'unit'), ('b', '8.1', 'bar')], ys=(40, 70))
                    doc.save(src)
                count = tablecaptions.stamp_table_continuations(src, out, infos); self.assertEqual(count, 1)
                with fitz.open(out) as result:
                    first = result[0].get_text(); second = result[1].get_text()
                self.assertNotIn('(continued)', first); self.assertIn('Table 1. Bench values (continued)', second)
        def test_multi_header_table_stamps_one_row_continuation(self):
            infos = tablecaptions.tables_from_html(MULTI_HEADER)
            with tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'multi.pdf'; out = Path(tmp) / 'multi-out.pdf'
                with fitz.open() as doc:
                    page1 = doc.new_page(); _page_with_rows(page1, 'Quarterly metrics', [('Group A', 'Group B'), ('id', 'unit')], ys=(50, 70))
                    page3 = doc.new_page(); _page_with_rows(page3, None, [('Group A', 'Group B'), ('id', 'unit')], ys=(40, 60))
                    page3.insert_text((40, 82), '7        kg', fontsize=9); doc.save(src)
                count = tablecaptions.stamp_table_continuations(src, out, infos); self.assertEqual(count, 1)
                with fitz.open(out) as result:
                    self.assertIn('Quarterly metrics (continued)', result[1].get_text()); self.assertNotIn('(continued)', result[0].get_text())
        def test_uncaptioned_table_header_is_not_stamped(self):
            infos = tablecaptions.tables_from_html(MULTI_HEADER)
            with tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'none.pdf'
                with fitz.open() as doc:
                    _page_with_rows(doc.new_page(), 'No caption', [('x', 'y')]); _page_with_rows(doc.new_page(), None, [('x', 'y')])
                    doc.save(src)
                self.assertEqual(tablecaptions.stamp_table_continuations(src, src, infos), 0)
    return [TableCaptionHtmlTest, TableCaptionStampTest]
expose(globals(), _load_3())
def _load_4():
    import tempfile
    from pathlib import Path

    import pymupdf as fitz

    from mdprint.source_map import TABLE_SOURCE_PREFIX, TableCell, TableHit
    from mdprint.table_preflight import inspect_tables
    class TablePreflightTest(unittest.TestCase):
        def test_localizes_absent_rows_and_cell_text_without_guessing_a_page(self):
            prefix = TABLE_SOURCE_PREFIX
            def marked(key, text):
                return f'<td><a href="{prefix}{key}"></a>{text}</td>'
            markup = f"<table><thead><tr>{marked(1, 'Heading')}</tr></thead><tbody><tr>{marked(2, 'Only part')}</tr><tr>{marked(3, 'Entirely missing')}</tr><tr>{marked(4, 'OK')}{marked(5, 'Missing cell')}</tr><tr>{marked(6, 'XYZ')}</tr><tr>{marked(7, 'First middle end')}</tr></tbody></table>"; cells = tuple((TableCell('chapter.md', line, column) for line, column in [(1, 1), (2, 1), (3, 1), (4, 1), (4, 2), (5, 1), (6, 1)]))
            hits = tuple((TableHit(page, box, cells[key - 1], key) for key, page, box in [(1, 1, (10, 10, 75, 35)), (1, 2, (10, 10, 75, 35)), (2, 1, (10, 40, 75, 60)), (4, 2, (10, 40, 75, 60)), (6, 2, (165, 70, 200, 95)), (7, 1, (10, 95, 75, 120)), (7, 2, (10, 95, 75, 120))]))
            with tempfile.TemporaryDirectory() as work:
                path = Path(work) / 'proof.pdf'
                with fitz.open() as pdf:
                    page = pdf.new_page(width=200, height=120); page.insert_text((14, 25), 'Heading')
                    page.insert_text((14, 55), 'Only'); page.insert_text((14, 110), 'First')
                    page = pdf.new_page(width=200, height=120); page.insert_text((14, 25), 'Heading')
                    page.insert_text((14, 55), 'OK'); page.insert_text((184, 90), 'XYZ')
                    page.insert_text((14, 110), 'end'); pdf.save(path)
                findings = inspect_tables(markup, path, prefix, cells, hits, cover=True)
            self.assertEqual([(issue.cell.line, issue.cell.column, issue.page, issue.reason) for issue in findings], [(2, 1, 1, 'text-unverified'), (3, 1, None, 'row-unlocated'), (4, 2, None, 'cell-unlocated'), (5, 1, 2, 'outside-page'), (6, 1, None, 'text-unverified')])
    return [TablePreflightTest]
expose(globals(), _load_4())
def _load_5():
    import os
    import tempfile
    from pathlib import Path
    from unittest.mock import patch

    from mdprint import sheet_identity
    FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'styles'
    def build_plan(mode='pages', pages=1, *, sheet_identify='verbose', **sheet):
        from mdprint import impose
        from mdprint.geometry import resolve
        from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
        from mdprint.styles import get_style
        style = get_style('t-plain', FIXTURES); job = Job(mode=mode, style_id=style.id, inputs=['Sample.md'], content=ContentSpec(columns=1), css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)), sheet=SheetSpec(paper='A4', duplex=False, sheet_identify=sheet_identify, **sheet))
        geom = resolve(job, style); return (job, impose.build_plan(pages, geom, job), geom)
    class SheetIdentityFormatTest(unittest.TestCase):
        def test_default_is_verbose_for_new_jobs(self):
            from mdprint.spec import SheetSpec
            self.assertEqual(SheetSpec().sheet_identify, 'verbose'); job, plan, _geom = build_plan()
            self.assertEqual(sheet_identity.choice(job), 'verbose'); self.assertTrue(sheet_identity.enabled(job))
        def test_compact_and_verbose_forms(self):
            job, plan, _geom = build_plan(sheet_identify='compact'); lines = sheet_identity.format_lines(job, plan, 0, 0, stamp='2026-12-29 14:05', title='Sample')
            self.assertEqual(lines, ['2026-12-29 14:05 · sheet 1/1 · pages 1']); job, plan, _geom = build_plan(sheet_identify='verbose')
            lines = sheet_identity.format_lines(job, plan, 0, 0, stamp='2026-12-29 14:05', title='Sample', renderer='vivliostyle'); self.assertEqual(lines[0], '2026-12-29 14:05 · Sample')
            self.assertIn('Sheet 1/1', lines[1]); self.assertIn('pages 1', lines[1])
            self.assertIn('pages', lines[1]); self.assertIn('t-plain', lines[1])
            self.assertIn('vivliostyle', lines[1]); self.assertIn('single-sided', lines[1])
        def test_off_has_no_lines_or_layout(self):
            job, plan, _geom = build_plan(sheet_identify='off'); self.assertFalse(sheet_identity.enabled(job))
            self.assertEqual(sheet_identity.format_lines(job, plan, 0, 0), []); self.assertEqual(sheet_identity.layout(job, plan, 0, 0), [])
        def test_reproducible_stamp_is_fixed(self):
            with patch.dict(os.environ, {'MDPRINT_REPRODUCIBLE': '1'}):
                self.assertEqual(sheet_identity.build_stamp(), '2000-01-01 00:00')
            with patch.dict(os.environ, {'SOURCE_DATE_EPOCH': '0', 'MDPRINT_REPRODUCIBLE': ''}, clear=False):
                self.assertEqual(sheet_identity.build_stamp(), '1970-01-01 00:00')
        def test_layout_stays_inside_the_printable_bottom_margin(self):
            job, plan, geom = build_plan(sheet_identify='verbose', sheet_margin_mm=8.0); entries = sheet_identity.layout(job, plan, 0, 0, stamp='2026-12-29 14:05', title='Sample')
            self.assertEqual(len(entries), 2)
            for entry in entries:
                self.assertGreaterEqual(entry['x_mm'], 8.0); self.assertLess(entry['baseline_mm'], geom.sheet_h_mm - 8.0)
                self.assertGreater(entry['baseline_mm'], 8.0); self.assertLessEqual(entry['x_mm'], geom.sheet_w_mm / 2)
            self.assertLess(entries[0]['baseline_mm'], entries[1]['baseline_mm'])
        def test_pages_format_collapses_ranges(self):
            self.assertEqual(sheet_identity.format_pages([1, 2, 3, 6, 8, 9]), '1–3, 6, 8–9'); self.assertEqual(sheet_identity.format_pages([4, 2, 3, 2]), '2–4')
            self.assertEqual(sheet_identity.format_pages([]), '—')
    class SheetIdentityPreviewTest(unittest.TestCase):
        def test_svg_preview_contains_the_same_identification_lines(self):
            from mdprint import svgexport
            job, plan, _geom = build_plan(sheet_identify='verbose')
            with patch.object(sheet_identity, 'build_stamp', return_value='2026-12-29 14:05'):
                svg = svgexport.sheet_svg(plan, job, sheet_index=0); lines = sheet_identity.format_lines(job, plan, 0, 0, stamp='2026-12-29 14:05', title=sheet_identity.job_title(job))
            self.assertIn('class="mdp-sheet-id"', svg); self.assertIn('2026-12-29 14:05', svg)
            for line in lines:
                self.assertIn(line.split(' · ')[0], svg)
            self.assertIn('Sheet 1/1', svg); self.assertIn('pages 1', svg)
        def test_compact_and_off_preview_modes(self):
            from mdprint import svgexport
            job, plan, _geom = build_plan(sheet_identify='compact')
            with patch.object(sheet_identity, 'build_stamp', return_value='2026-12-29 14:05'):
                compact = svgexport.sheet_svg(plan, job, sheet_index=0)
            self.assertIn('2026-12-29 14:05 · sheet 1/1 · pages 1', compact); job, plan, _geom = build_plan(sheet_identify='off')
            off = svgexport.sheet_svg(plan, job, sheet_index=0); self.assertNotIn('mdp-sheet-id', off)
            self.assertNotIn('2026-12-29 14:05', off)
        def test_validation_rejects_unknown_sheet_identify(self):
            from mdprint.validation import validation_issues
            job, _plan, _geom = build_plan(); job.sheet.sheet_identify = 'loud'
            codes = {issue.code for issue in validation_issues(job)}; self.assertIn('sheet.sheet_identify.invalid', codes)
    def have_renderer() -> bool:
        from mdprint import render
        try:
            return bool(render.find_browser())
        except Exception:
            return False
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge for PDF rendering')
    class SheetIdentityPdfTest(unittest.TestCase):
        @staticmethod
        def build(source_text, *, identify, margin=0.0, name='sample.md'):
            from mdprint import pipeline
            from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
            from mdprint.styles import get_style
            from mdprint.warmbrowser import DocumentLoadError
            style = get_style('01-ieee-compact'); job = Job(mode='pages', style_id=style.id, renderer='chromium', content=ContentSpec(columns=1), css=CssSpec(style_id=style.id), sheet=SheetSpec(paper='A4', duplex=False, sheet_margin_mm=margin, sheet_identify=identify, running_head='', page_numbers='off'))
            tmp = tempfile.TemporaryDirectory(); source = Path(tmp.name) / name
            source.write_text(source_text, encoding='utf-8'); job.inputs = [str(source)]
            try:
                result = pipeline.build_file(job, source, style=style)
            except DocumentLoadError as error:
                if 'ERR_BLOCKED_BY_ADMINISTRATOR' in str(error):
                    tmp.cleanup(); raise unittest.SkipTest('Chromium policy blocks local print documents')
                tmp.cleanup(); raise
            return (tmp, result)
        def extract(self, path):
            import pymupdf as fitz
            doc = fitz.open(path)
            try:
                return ('\n'.join((page.get_text() for page in doc)), doc)
            finally:
                doc.close()
        def test_verbose_pdf_stamp_fields_and_no_content_overlap(self):
            import pymupdf as fitz
            with patch.dict(os.environ, {'MDPRINT_REPRODUCIBLE': '1', 'SOURCE_DATE_EPOCH': ''}, clear=False):
                tmp, result = self.build('# Overlay test\n\nHello body text.\n', identify='verbose', margin=9.0)
            self.addCleanup(tmp.cleanup); doc = fitz.open(result.print_pdf)
            try:
                text = '\n'.join((page.get_text() for page in doc)); self.assertIn('2000-01-01 00:00', text)
                self.assertIn('Sheet 1/1', text); self.assertIn('pages 1', text)
                self.assertIn('sample', text); self.assertIn('pages', text)
                self.assertIn('01-ieee-compact', text); self.assertIn('chromium', text)
                self.assertIn('single-sided', text); page = doc[0]
                words = page.get_text('words'); stamp_words = [w for w in words if w[4] in {'2000-01-01', '00:00', 'Sheet', '1/1'} or 't-plain' == w[4]]
                body_words = [w for w in words if w[4] in {'Overlay', 'test', 'Hello', 'body', 'text.'}]; self.assertTrue(stamp_words)
                self.assertTrue(body_words); self.assertGreater(min((w[1] for w in stamp_words)), max((w[3] for w in body_words)))
                safe_bottom = (297.0 - 9.0) * 72.0 / 25.4; self.assertLess(max((w[3] for w in stamp_words)), safe_bottom + 0.5)
            finally:
                doc.close()
        def test_compact_copy_path_and_off_have_expected_stamps(self):
            with patch.dict(os.environ, {'MDPRINT_REPRODUCIBLE': '1', 'SOURCE_DATE_EPOCH': ''}, clear=False):
                tmp_compact, compact = self.build('# Compact test\n\nBody here.\n', identify='compact', margin=0.0); tmp_off, off = self.build('# Overlay test\n\nBody here.\n', identify='off', margin=0.0)
            self.addCleanup(tmp_compact.cleanup); self.addCleanup(tmp_off.cleanup)
            compact_text, _ = self.extract(compact.print_pdf); off_text, _ = self.extract(off.print_pdf)
            self.assertIn('2000-01-01 00:00 · sheet 1/1 · pages 1', compact_text); self.assertNotIn('sample', compact_text)
            self.assertIn('Body here.', compact_text); self.assertNotIn('Sheet 1/1', off_text)
            self.assertNotIn('2000-01-01 00:00', off_text); self.assertIn('Body here.', off_text)
        def test_reproducible_stamp_text_stays_the_same(self):
            env = {'MDPRINT_REPRODUCIBLE': '1', 'SOURCE_DATE_EPOCH': '0'}
            with patch.dict(os.environ, env, clear=False):
                tmp1, first = self.build('# Repeat\n\nHello.\n', identify='verbose', margin=0.0); tmp2, second = self.build('# Repeat\n\nHello.\n', identify='verbose', margin=0.0)
            self.addCleanup(tmp1.cleanup); self.addCleanup(tmp2.cleanup)
            text1, _ = self.extract(first.print_pdf); text2, _ = self.extract(second.print_pdf)
            self.assertIn('1970-01-01 00:00', text1); self.assertEqual(text1, text2)
    return [SheetIdentityFormatTest, SheetIdentityPreviewTest, SheetIdentityPdfTest]
expose(globals(), _load_5())
def _load_6():
    import json
    import os
    import subprocess
    import sys
    import tempfile
    from pathlib import Path

    import pymupdf as fitz

    from mdprint import pipeline, presets
    from mdprint.block_layout import annotation, code_measure
    from mdprint.geometry import resolve
    from mdprint.measure import DocumentParser, Table, elements
    from mdprint.preset_scope import project
    from mdprint.spec import Job
    from mdprint.styles import get_style
    from mdprint.table_layout import numeric_parts, partition
    from mdprint.typesetting import Document
    from mdprint.vivliostyle import inspect_content
    TABLE = 'Table: Quality checks\n| Batch | Lot | Viscosity | Width | Height | Yield | Cost | Stability |\n|---|---|---:|---:|---:|---:|---:|---:|\n| A12 | blue | 1.234 kg | +0,45 mm | 2.45 mm | 35% | €124.50 | 1.4e−3 |\n| B87 | red | 234.5 kg | −12,1 mm | 0.1 mm | 99% | €4.99 | 10.1e−5 |\n'; OPTIONS = dict(span=2, repeat=[1, 2], panel_columns=2, decimal='3:dot,4:comma,5:dot,7:dot,8:dot')
    LINE = 'START   ├───┐  path/to/files/with/several/segments/in/the/listing/and/inside   END'; SAMPLE = '# Batch report\n\n' + TABLE + '\n## Section\n\n```ascii\n' + LINE + '\n```\n\nFinal paragraph.\n'
    class BlockLayouts(unittest.TestCase):
        def setUp(self):
            directory = tempfile.TemporaryDirectory(); self.addCleanup(directory.cleanup)
            self.root = Path(directory.name); self.path = self.root / 'sample.md'
            self.path.write_text(SAMPLE, encoding='utf-8'); self.job = presets.default_job()
            self.job.renderer = 'vivliostyle'; self.job.inputs = [str(self.path)]
            self.job.content.columns = 4; self.job.content.code_block_pt = 7
            self.style = get_style(self.job.effective_style_id())
        def document(self, job=None):
            job = job or self.job; return Document(job, self.path, self.style, resolve(job, self.style), track_table_sources=True)
        def test_partition_and_decimal_boundaries(self):
            self.assertEqual(partition([15, 20, 35, 40, 16], 80, [0, 1], 0), [[0, 1, 2], [0, 1, 3], [0, 1, 4]])
            with self.assertRaisesRegex(ValueError, 'wider span'):
                partition([60, 31], 90, [0], 0)
            for text, mode, left in [('−12,1 mm', 'auto', '−12'), ('1.4e−3', 'dot', '1'), ('±0.02 V', 'dot', '±0'), ('$1,234.50', 'dot', '$1,234'), ('+8.0 ± 0.2 kg', 'auto', '+8'), ('42%', 'auto', '42'), ('(€7,20)', 'comma', '(€7')]:
                parts = numeric_parts(text, mode); self.assertEqual(parts[0], left)
                self.assertEqual(''.join(parts), text)
            self.assertIsNone(numeric_parts('', 'auto')); self.assertIsNone(numeric_parts('N/A', 'auto'))
        def test_panel_headers_and_values_stay_together_with_repeated_keys(self):
            doc = self.document(); table = doc.blocks()[1]
            self.assertEqual(table.columns, 8); self.job.block_layouts[table.key] = OPTIONS
            html, stats = doc.typeset(); self.assertEqual(stats['table_spans'], [2, 2, 2])
            parser = DocumentParser(); parser.feed(html)
            panels = [Table.read(node) for node in elements(parser.root, {'table'})]; rows = [line.strip('|').split('|') for line in TABLE.splitlines()[1:] if '---' not in line]
            for i, panel in enumerate(panels):
                self.assertIn(f'Quality checks · Panel {i + 1} of 3', panel.caption)
                for original, projected in zip(rows, panel.headers + panel.rows, strict=True):
                    expected = [original[k].strip() for k in (0, 1, 2 + i * 2, 3 + i * 2)]; self.assertEqual([cell.text() for cell in projected], expected)
            self.assertEqual(len(doc.table_cells), 24); self.assertEqual(html.count(doc.table_prefix), 36)
            self.assertIn('mdp-decimal', html); self.assertNotIn('block_layouts', project(self.job, 'format'))
            self.assertNotIn('block_layouts', project(self.job, 'output')); reopened = Job.from_json(self.job.to_json())
            self.assertEqual(self.document(reopened).typeset()[0], html); self.path.write_text('Another paragraph.\n\n' + SAMPLE, encoding='utf-8')
            self.assertEqual(self.document().typeset()[1]['table_spans'], [2, 2, 2])
        def test_auto_panels_and_portable_annotations(self):
            self.assertEqual(annotation('<!-- mdprint:span = 3 -->'), {'span': 3}); self.path.write_text('<!-- mdprint:span=1 repeat=1 decimal=auto rows=split -->\n\n' + TABLE, encoding='utf-8')
            doc = self.document(); key = doc.blocks()[0].key
            html, stats = doc.typeset(); self.assertIn('break-inside:auto', html)
            self.assertGreater(len(stats['table_spans']), 1); self.assertNotIn('mdprint:span=', html)
            self.job.block_layouts[key] = {'repeat': [9]}
            with self.assertRaisesRegex(ValueError, 'Batch Lot.*1 to 8'):
                doc.typeset()
            self.job.block_layouts[key] = {'span': 5}
            with self.assertRaisesRegex(ValueError, 'Batch Lot.*5 columns'):
                doc.typeset()
        def test_code_uses_intermediate_span_and_obeys_limits(self):
            doc = self.document(); key = doc.blocks()[3].key
            _, stats = doc.typeset(); code = stats['block_layouts'][-1]
            self.assertEqual((code['span'], code['size_pt']), (3, 7)); self.job.block_layouts[key] = {'span': 2, 'max_span': 4}
            self.assertEqual(doc.typeset()[1]['block_layouts'][-1]['span'], 3); self.job.block_layouts[key] = {'max_span': 2, 'min_pt': 6, 'overflow': 'stop'}
            with self.assertRaisesRegex(ValueError, 'Code .*START.*Allow wrapping'):
                doc.typeset()
            self.job.block_layouts[key] = {'max_span': 2, 'min_pt': 4, 'overflow': 'shrink'}; html, stats = doc.typeset()
            self.assertIn(LINE, html); self.assertEqual(stats['shrunk_code_blocks'], 1)
            self.assertGreaterEqual(stats['block_layouts'][-1]['size_pt'], 4); self.job.block_layouts[key] = {'max_span': 1, 'overflow': 'wrap'}
            self.assertIn('mdp-code mdp-wrap', doc.typeset()[0]); self.assertEqual(code_measure(['漢├é'], None, 0.5), 2)
            font = fitz.Font('helv'); self.assertAlmostEqual(code_measure(['Wi'], font, 0.6), font.text_length('Wi', fontsize=1))
        def test_other_block_limits_and_orphan_diagnostic(self):
            self.path.write_text('![Chart](local.png)\n\n- list\n\n> test\n\nWord.\n', encoding='utf-8'); doc = self.document()
            image, items, quote, paragraph = doc.blocks(); self.job.block_layouts = {image.key: {'width_mm': 80, 'max_mm': 100}, items.key: {'min_span': 2}, quote.key: {'min_pt': 8}, paragraph.key: {'max_pt': 6}, 'lost': {'span': 2}}
            html, stats = doc.typeset(); self.assertIn('width:80mm', html)
            self.assertIn('font-size:8pt', html); self.assertIn('font-size:6pt', html)
            self.assertTrue(any(('lost' in message for message in stats['markdown_warnings']))); self.job.block_layouts[image.key] = {'span': 1, 'min_mm': 100}
            with self.assertRaisesRegex(ValueError, 'Figure'):
                doc.typeset()
        def test_preflight_sees_missing_code_punctuation(self):
            path = self.root / 'clipped.pdf'
            with fitz.open() as pdf:
                pdf.new_page().insert_text((30, 30), 'a = [1, 2'); pdf.save(path)
            findings = inspect_content('<body><pre class="mdp-code">a = [1, 2]</pre></body>', path); self.assertIn('Code block 1 · line 1', findings[0][1])
        @unittest.skipUnless(os.environ.get('MDPRINT_RUN_VIVLIOSTYLE_TESTS'), 'requires a print runtime')
        def test_saved_job_cli_matches_tracked_proof(self):
            table = self.document().blocks()[1]; self.job.block_layouts[table.key] = OPTIONS
            self.job.css.module_css = {'tables': 'th { background: #e2f2ef }'}; saved = self.job.save(self.root / 'saved.json')
            build = pipeline.build_file(self.job, self.path, outdir=self.root, log_build=False, track_table_sources=True); self.assertEqual(len(build.table_hits), 36)
            self.assertEqual(len({hit.cell for hit in build.table_hits}), 24); self.assertFalse(build.content_findings)
            process = subprocess.run([sys.executable, '-m', 'mdprint', 'build', '--job', str(saved), '--out', str(self.root / 'cli'), '--json'], text=True, capture_output=True, timeout=100); self.assertEqual(process.returncode, 0, process.stderr)
            result, = json.loads(process.stdout); self.assertEqual(result['stats']['block_layouts'], build.stats['block_layouts'])
            self.assertFalse(result['content_findings'])
            for attr in ('print_pdf', 'reader_pdf'):
                with fitz.open(result[attr]) as actual, fitz.open(getattr(build, attr)) as expected:
                    self.assertEqual(actual[0].get_pixmap().digest, expected[0].get_pixmap().digest); self.assertEqual(actual[0].get_text(), expected[0].get_text())
                    self.assertIn(LINE, actual[0].get_text()); self.assertEqual(actual[0].get_text().count('A12'), 3)
                    captions = [actual[0].search_for(f'Panel {i} of 3')[0] for i in range(1, 4)]; self.assertAlmostEqual(captions[0].y0, captions[1].y0, delta=1)
                    self.assertLess(captions[0].y0, captions[2].y0)
        def test_layout_trace_records_constraints_measurements_and_reasons(self):
            doc = self.document(); table = doc.blocks()[1]
            self.job.block_layouts[table.key] = {'span': 2, 'rows': 'split', 'overflow': 'wrap'}; _html, stats = doc.typeset()
            entries = stats['block_layouts']; table_entries = [entry for entry in entries if entry['kind'] == 'table']
            self.assertTrue(table_entries)
            for entry in table_entries:
                for key in ('key', 'label', 'span', 'size_pt', 'width_pt', 'measured_height_pt', 'constraints', 'reason', 'placement', 'source'):
                    self.assertIn(key, entry)
                self.assertEqual(entry['source'], 'job'); self.assertEqual(entry['constraints']['rows'], 'split')
                self.assertIn('table placed in', entry['reason']); self.assertGreater(entry['width_pt'], 0)
            code_entries = [entry for entry in entries if entry['kind'] == 'code']; self.assertTrue(code_entries)
            self.assertIn(code_entries[0]['placement'], {'column', 'band', 'companion', 'foot-float'}); self.assertTrue(code_entries[0]['reason'])
    return [BlockLayouts]
expose(globals(), _load_6())
def _load_7():
    from pathlib import Path
    class MdpassesSplitTest(unittest.TestCase):
        def test_facade_re_exports_pass_api_and_shared_vocabulary(self):
            from mdprint import mdpasses
            from mdprint.mdpasses import blocks, common, quotes, tables
            self.assertEqual(mdpasses._BREAK, '<div class="mdp-break"></div>'); self.assertIn('lead', mdpasses.NAMED_BLOCKS)
            for name in ('slugify', '_tasks', '_bibliography', '_named_classes', 'canonical_label', '_reference_plugin', '_sidenote_plugin', '_use_named_blocks', '_table_widths', 'split_caption_label', '_captions_of', '_caption_lines', '_tables', '_clean_footnote_labels', '_figures', '_drop_caps', '_heading_ids_and_toc', 'smart_quote_body'):
                self.assertTrue(callable(getattr(mdpasses, name)), name)
            self.assertEqual(mdpasses.slugify('Hello World'), 'hello-world'); self.assertEqual(mdpasses._alpha(27), 'aa')
            self.assertEqual(mdpasses._roman(9), 'IX'); self.assertEqual(mdpasses.smart_quote_body('"Hi"', 'en', _stats()), '“Hi”')
            self.assertTrue(blocks.__doc__ and tables.__doc__ and quotes.__doc__ and common.__doc__)
        def test_split_replaces_monolith_with_focused_modules(self):
            root = Path(__file__).resolve().parent.parent / 'mdprint'; self.assertFalse((root / 'mdpasses.py').exists())
            package = root / 'mdpasses'
            for name in ('common', 'blocks', 'tables', 'quotes'):
                path = package / f'{name}.py'; self.assertTrue(path.is_file(), name)
                self.assertLess(len(path.read_text(encoding='utf-8').splitlines()), 500, name)
            self.assertTrue((package / '__init__.py').is_file())
    def _stats():
        from mdprint.renderstats import RenderStats
        return RenderStats()
    return [MdpassesSplitTest]
expose(globals(), _load_7())
