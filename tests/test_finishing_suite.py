"""Consolidated behaviour suite: finishing (5 original module(s)).
Sources: test_finishing.py, test_bleed_marks.py, test_labels.py, test_page_labels.py, test_running_heads.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import io
    import re
    import sys
    import tempfile
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import cli, cssbuild, geometry, mdrender, presets
    from mdprint.styles import get_style
    SOURCE = '# Finishing\n\nText with a note[^1] and another[^2].\n\nTerm\n: a definition\n\n1. one\n1. two\n\nTable: Bench values\n| id | value |\n|:--:|------:|\n| a  | 12.5  |\n\n```python {2} title="mixing"\ndef scale(value, factor):\n    return value * factor\n\nprint(scale(3, 2))\n```\n\n[^1]: First note.\n[^2]: Second note.\n'
    class FinishingTestBase(unittest.TestCase):
        def setUp(self):
            self.dir = Path(tempfile.mkdtemp(prefix='mdp-finishing-')); self.src = self.dir / 'm.md'
            self.src.write_text(SOURCE, encoding='utf-8')
        def build(self, **content):
            job = presets.default_job(); job.inputs = [str(self.src)]
            job.output_dir = str(self.dir)
            for key, value in content.items():
                setattr(job.content, key, value)
            style = get_style(job.css.style_id or None); geom = geometry.resolve(job, style)
            stats = mdrender.RenderStats(); markup, _outline, _toc = mdrender.build_html(self.src.read_text(encoding='utf-8'), geom, style, job, 10.0, stats, toc=True)
            return (job, geom, markup, cssbuild.build_css(job, style, geom))
    class CodeFinishingTest(FinishingTestBase):
        def test_line_numbers_are_one_per_code_line(self):
            _j, _g, markup, _css = self.build(code_line_numbers=True); self.assertIn('mdp-numbered-code', markup)
            numbers = re.findall('<span style="[^"]*padding-left: 5px[^"]*">(\\d+)</span>', markup); self.assertEqual(numbers[:4], ['1', '2', '3', '4'])
        def test_no_numbers_unless_asked(self):
            _j, _g, markup, _css = self.build(code_line_numbers=False); self.assertNotIn('padding-left: 5px', markup)
        def test_a_fence_marks_its_own_lines(self):
            _j, _g, markup, _css = self.build(code_line_numbers=False); self.assertRegex(markup, 'background-color: #(ffffcc|e6ffed|2d2d2d|3f3f3f|ffffe0)')
        def test_the_job_can_mark_lines_in_every_block(self):
            _j, _g, markup, _css = self.build(code_highlight='4'); self.assertRegex(markup, 'background-color: #(ffffcc|e6ffed|2d2d2d|3f3f3f|ffffe0)')
        def test_a_fence_title_becomes_a_caption(self):
            _j, _g, markup, _css = self.build(); self.assertIn('<figure data-mdp-role="figure" class="mdp-code-figure"', markup)
            self.assertIn('<figcaption>mixing</figcaption>', markup)
        def test_the_caption_can_be_turned_off(self):
            _j, _g, markup, _css = self.build(code_caption=False); self.assertNotIn('mdp-code-figure', markup)
        def test_the_language_is_still_read_from_the_info_string(self):
            _j, _g, markup, _css = self.build(); self.assertIn('data-lang="python"', markup)
        def test_fence_extras_parses_ranges_and_titles(self):
            self.assertEqual(mdrender._fence_extras('python {3,5-7} title="x y"'), ('python', [3, 5, 6, 7], 'x y')); self.assertEqual(mdrender._fence_extras('python'), ('python', [], ''))
            self.assertEqual(mdrender._fence_extras(''), ('', [], ''))
    class TableFinishingTest(FinishingTestBase):
        def test_widths_follow_the_dash_counts(self):
            _j, _g, markup, _css = self.build(table_width_from_dashes=True); widths = [float(x) for x in re.findall('<col style="width:([\\d.]+)%">', markup)]
            self.assertEqual(len(widths), 2); self.assertAlmostEqual(widths[0], 2 / 8 * 100, delta=1)
            self.assertAlmostEqual(widths[1], 6 / 8 * 100, delta=1)
        def test_widths_are_not_taken_unless_asked(self):
            _j, _g, markup, _css = self.build(table_width_from_dashes=False); self.assertNotIn('<colgroup>', markup)
        def test_caption_above(self):
            _j, _g, markup, _css = self.build(table_caption='above'); self.assertIn('<caption class="mdp-table-caption">Table: Bench values</caption>', markup)
            self.assertNotIn('mdp-caption-below', markup)
        def test_caption_below_uses_caption_side(self):
            _j, g, markup, css = self.build(table_caption='below'); self.assertIn('mdp-caption-below', markup)
            self.assertIn('caption-side: bottom', css)
        def test_caption_off(self):
            _j, _g, markup, _css = self.build(table_caption='off'); self.assertNotIn('mdp-table-caption', markup)
        def test_the_caption_needs_a_table_to_belong_to(self):
            _j, _g, markup, _css = self.build(); self.assertEqual(markup.count('mdp-table-caption'), 1)
        def test_the_delimiter_row_is_recognised(self):
            self.assertTrue(mdrender._is_delimiter_row('|:--:|------:|')); self.assertTrue(mdrender._is_delimiter_row('|---|:--|'))
            self.assertFalse(mdrender._is_delimiter_row('| a | b |')); self.assertFalse(mdrender._is_delimiter_row('plain text'))
    class RuleFinishingTest(FinishingTestBase):
        def test_rules_none_turns_both_off(self):
            _j, _g, _m, css = self.build(table_rules='none'); self.assertIn('--mdp-table-rule-h: 0', css)
            self.assertIn('--mdp-table-rule-v: 0', css)
        def test_rules_rows_and_cols_are_exclusive(self):
            _j, _g, _m, rows = self.build(table_rules='rows'); _j2, _g2, _m2, cols = self.build(table_rules='cols')
            self.assertIn('--mdp-table-rule-v: 0', rows); self.assertIn('--mdp-table-rule-h: 0', cols)
        def test_style_rules_are_left_to_the_stylesheet(self):
            _j, _g, _m, css = self.build(table_rules='style'); self.assertNotIn('--mdp-table-rule-h', css.split('td, th')[0])
        def test_list_numbering(self):
            _j, _g, _m, css = self.build(list_numbers='alpha'); self.assertIn('--mdp-list-numbers: lower-alpha', css)
            _j, _g, _m, css = self.build(list_numbers='roman'); self.assertIn('--mdp-list-numbers: lower-roman', css)
        def test_item_gap_is_written_with_its_unit(self):
            _j, _g, _m, css = self.build(list_item_gap_mm=1.5); self.assertIn('--mdp-item-gap: 1.5mm', css)
        def test_item_gap_absent_when_zero(self):
            job, geom, _m, css = self.build(list_item_gap_mm=0.0); stated = cssbuild.override_vars(job, get_style(job.css.style_id or None), geom)
            self.assertNotIn('--mdp-item-gap', stated); self.assertIn('var(--mdp-item-gap', css)
        def test_definition_lists(self):
            _j, _g, _m, css = self.build(dl_style='inline'); self.assertIn('--mdp-dl-display: inline', css)
        def test_keeps_default_to_avoiding_a_split(self):
            _j, _g, _m, css = self.build()
            for var in ('--mdp-keep-heading', '--mdp-keep-figure', '--mdp-keep-quote'):
                self.assertIn(f'{var}: avoid', css)
            self.assertIn('--mdp-keep-list: auto', css)
        def test_keeps_can_be_turned_off(self):
            _j, _g, _m, css = self.build(keep_figures_together=False, keep_lists_together=True); self.assertIn('--mdp-keep-figure: auto', css)
            self.assertIn('--mdp-keep-list: avoid', css)
        def test_the_base_stylesheet_consumes_every_keep(self):
            from mdprint.styles import base_css_text
            css = base_css_text()
            for var in ('--mdp-keep-heading', '--mdp-keep-figure', '--mdp-keep-quote', '--mdp-keep-list'):
                self.assertIn(f'var({var}', css)
            self.assertIn('var(--mdp-table-rule-h', css); self.assertIn('var(--mdp-item-gap', css)
            self.assertIn('var(--mdp-dl-display', css)
        def test_footnote_separator_and_numbering(self):
            _j, _g, _m, css = self.build(footnote_separator=False, footnote_numbers='roman'); self.assertIn('--mdp-footnote-sep: none', css)
            self.assertIn('--mdp-footnote-numbers: lower-roman', css)
    class FootnoteFinishingTest(FinishingTestBase):
        def test_bracket_is_the_default(self):
            _j, _g, markup, _css = self.build(); self.assertEqual(re.findall('footnote-ref"><a [^>]*>([^<]*)</a>', markup), ['[1]', '[2]'])
        def test_superscript_drops_the_brackets(self):
            _j, _g, markup, _css = self.build(footnote_marker='super'); self.assertEqual(re.findall('footnote-ref"><a [^>]*>([^<]*)</a>', markup), ['1', '2'])
        def test_roman_numbering_in_the_text(self):
            _j, _g, markup, _css = self.build(footnote_numbers='roman'); self.assertEqual(re.findall('footnote-ref"><a [^>]*>([^<]*)</a>', markup), ['[i]', '[ii]'])
        def test_alpha_numbering_in_the_text(self):
            _j, _g, markup, _css = self.build(footnote_numbers='alpha'); self.assertEqual(re.findall('footnote-ref"><a [^>]*>([^<]*)</a>', markup), ['[a]', '[b]'])
        def test_number_helpers(self):
            self.assertEqual(mdrender._roman(4), 'IV'); self.assertEqual(mdrender._roman(1990), 'MCMXC')
            self.assertEqual(mdrender._alpha(1), 'a'); self.assertEqual(mdrender._alpha(26), 'z')
            self.assertEqual(mdrender._alpha(27), 'aa')
    class SetValueTest(unittest.TestCase):
        def setUp(self):
            from mdprint import fields as F
            self.F = F
        def field(self, key):
            return self.F.FIELDS_BY_KEY[key]
        def test_bool_accepts_the_usual_spellings(self):
            field = self.field('content.keep_lists_together'); self.assertTrue(cli.set_value(field, '1', 'x'))
            self.assertFalse(cli.set_value(field, '0', 'x')); self.assertFalse(cli.set_value(field, 'no', 'x'))
            self.assertTrue(cli.set_value(field, 'true', 'x'))
        def test_enum_is_checked_against_its_choices(self):
            field = self.field('content.table_rules'); self.assertEqual(cli.set_value(field, 'cols', 'x'), 'cols')
            with self.assertRaises(SystemExit) as caught:
                cli.set_value(field, 'sideways', 'x')
            self.assertIn('sideways', str(caught.exception))
        def test_numbers_are_numbers(self):
            field = self.field('content.list_item_gap_mm'); self.assertEqual(cli.set_value(field, '1.5', 'x'), 1.5)
            self.assertIsNone(cli.set_value(field, '', 'x'))
            with self.assertRaises(SystemExit):
                cli.set_value(field, 'wide', 'x')
        def test_apply_sets_walks_the_dotted_path(self):
            job = presets.default_job(); cli.apply_sets(job, ['content.table_rules=cols', 'sheet.page_numbers=footer-center', 'content.code_line_numbers=1'])
            self.assertEqual(job.content.table_rules, 'cols'); self.assertEqual(job.sheet.page_numbers, 'footer-center')
            self.assertTrue(job.content.code_line_numbers)
        def test_unknown_setting_suggests_a_near_miss(self):
            job = presets.default_job()
            with self.assertRaises(SystemExit) as caught:
                cli.apply_sets(job, ['content.table_rule=cols'])
            self.assertIn('content.table_rules', str(caught.exception))
        def test_a_pair_without_a_value_is_refused(self):
            job = presets.default_job()
            with self.assertRaises(SystemExit):
                cli.apply_sets(job, ['content.columns'])
        def test_every_new_setting_is_reachable_from_the_field_table(self):
            for key in ('content.table_rules', 'content.table_width_from_dashes', 'content.table_caption', 'content.code_line_numbers', 'content.code_highlight', 'content.code_caption', 'content.list_numbers', 'content.list_item_gap_mm', 'content.dl_style', 'content.footnote_marker', 'content.footnote_numbers', 'content.footnote_separator', 'content.keep_headings_with_next', 'content.keep_figures_together', 'content.keep_quotes_together', 'content.keep_lists_together'):
                with self.subTest(key=key):
                    self.assertIn(key, self.F.FIELDS_BY_KEY)
    class NamedBlockTest(FinishingTestBase):
        SOURCE = '# Named\n\n{.lead}\nAn introduction that should stand out.\n\n:::note\nRemember the gutter.\n:::\n\n:::warning\nNot for the final print.\n:::\n\n:::asides\nAn unknown name.\n:::\n'
        def build_blocks(self, **content):
            self.src.write_text(self.SOURCE, encoding='utf-8'); return self.build(**content)
        def test_the_container_renders_with_the_house_prefix(self):
            _j, _g, markup, _css = self.build_blocks(); self.assertIn('<div class="mdp-block mdp-note">', markup)
            self.assertIn('<div class="mdp-block mdp-warning">', markup)
        def test_an_attribute_line_marks_the_block(self):
            _j, _g, markup, _css = self.build_blocks(); self.assertIn('<p data-mdp-role="paragraph" class="mdp-lead">', markup)
        def test_an_unknown_name_stays_literal_text(self):
            _j, _g, markup, _css = self.build_blocks(); self.assertNotIn('mdp-asides', markup)
            self.assertIn('asides', markup)
        def test_containers_nest(self):
            self.src.write_text(':::note\nOuter\n\n:::tip\nInner\n:::\n:::\n', encoding='utf-8'); _j, _g, markup, _css = self.build()
            self.assertIn('mdp-note', markup); self.assertIn('mdp-tip', markup)
            self.assertEqual(markup.count('</div>'), 2)
        def test_the_switch_turns_the_syntax_off(self):
            _j, _g, markup, _css = self.build_blocks(named_blocks=False); self.assertNotIn('mdp-block', markup)
            self.assertIn(':::note', markup)
        def test_every_name_in_the_vocabulary_is_styled(self):
            from mdprint.styles import base_css_text
            css = base_css_text()
            for name in mdrender.NAMED_BLOCKS:
                with self.subTest(name=name):
                    self.assertIn(f'.mdp-{name}', css)
        def test_named_blocks_take_their_ink_from_variables(self):
            from mdprint.styles import base_css_text
            css = base_css_text(); block = css.split('named blocks')[1]
            self.assertIn('var(--mdp-accent)', block); self.assertIn('var(--mdp-shade)', block)
    class TypographyKnobTest(unittest.TestCase):
        def setUp(self):
            from mdprint import geometry, presets
            from mdprint.styles import get_style
            self.geometry, self.presets = (geometry, presets); self.style = get_style(None)
        def effective(self, **content):
            from mdprint import cssbuild
            job = self.presets.default_job()
            for key, value in content.items():
                setattr(job.content, key, value)
            geom = self.geometry.resolve(job, self.style); return cssbuild.effective_vars(job, self.style, geom)
        def gap(self, table, name='--mdp-para-gap'):
            return float(str(table[name]).removesuffix('mm'))
        def test_a_spacing_preset_moves_the_whole_gap_family(self):
            base = self.effective(); airy = self.effective(spacing_preset='airy')
            tight = self.effective(spacing_preset='tight'); self.assertAlmostEqual(self.gap(airy) / self.gap(base), 1.35, places=2)
            self.assertAlmostEqual(self.gap(tight) / self.gap(base), 0.85, places=2)
            for name in ('--mdp-block-gap', '--mdp-heading-gap-above', '--mdp-hr-gap'):
                with self.subTest(var=name):
                    self.assertAlmostEqual(self.gap(airy, name) / self.gap(base, name), 1.35, places=2)
        def test_a_spacing_preset_leaves_the_type_alone(self):
            base = self.effective(); self.assertEqual(self.effective(spacing_preset='airy')['--mdp-body-size'], base['--mdp-body-size'])
        def test_everything_scales_type_and_spacing_together(self):
            base = self.effective(); big = self.effective(scale_all=1.3)
            self.assertAlmostEqual(float(str(big['--mdp-body-size']).removesuffix('pt')) / float(str(base['--mdp-body-size']).removesuffix('pt')), 1.3, places=2); self.assertAlmostEqual(self.gap(big) / self.gap(base), 1.3, places=2)
        def test_an_explicit_gap_field_beats_both_knobs(self):
            table = self.effective(spacing_preset='airy', para_gap_mm=1.0); self.assertEqual(self.gap(table), 1.0)
        def test_style_is_the_default_and_does_nothing(self):
            base = self.effective(); self.assertEqual(self.effective(spacing_preset='style')['--mdp-para-gap'], base['--mdp-para-gap'])
            self.assertEqual(self.effective(scale_all=None)['--mdp-body-size'], base['--mdp-body-size'])
    class PrintedFinishingTest(FinishingTestBase):
        def test_the_finishing_options_print(self):
            import pymupdf as fitz

            from mdprint import pipeline
            job, _geom, _markup, _css = self.build(code_line_numbers=True, footnote_numbers='roman', footnote_marker='super', table_rules='all', table_caption='above', table_width_from_dashes=True); result = pipeline.build_job(job)[0]
            doc = fitz.open(result.print_pdf)
            try:
                text = '\n'.join((page.get_text() for page in doc)); drawings = sum((len(page.get_drawings()) for page in doc))
            finally:
                doc.close()
            self.assertRegex(text, '(?m)^4\\s*print\\(scale\\(3, 2\\)\\)'); self.assertIn('First note.', text)
            self.assertIn('Bench values', text); self.assertIn('mixing', text)
            self.assertGreater(drawings, 10); self.assertIn('i', text)
    return [FinishingTestBase, CodeFinishingTest, TableFinishingTest, RuleFinishingTest, FootnoteFinishingTest, SetValueTest, NamedBlockTest, TypographyKnobTest, PrintedFinishingTest]
expose(globals(), _load_1())
def _load_2():
    import hashlib
    import sys
    import tempfile
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    import pymupdf as fitz

    from mdprint import geometry, impose, marks, pipeline, presets
    from mdprint import render as render_mod
    from mdprint.paper import PT_PER_MM
    from mdprint.spec import CROP_MARKS, Job, SheetSpec
    from mdprint.styles import get_style
    PAPER = 'a7-booklet-a4'; PAGES = 16
    def job_for(preset: str=PAPER, **sheet):
        job = presets.get_preset(preset); job.inputs = []
        for key, value in sheet.items():
            setattr(job.sheet, key, value)
        job.validate(); return job
    def source_pdf(path: Path, geom, pages: int=PAGES, link: bool=False) -> Path:
        doc = fitz.open()
        for number in range(1, pages + 1):
            page = doc.new_page(width=geom.page_w_mm * PT_PER_MM, height=geom.page_h_mm * PT_PER_MM); page.insert_text((10 * PT_PER_MM, 10 * PT_PER_MM), f'PAGE{number}', fontsize=6)
            if link:
                page.insert_link({'kind': fitz.LINK_URI, 'uri': f'https://example.com/{number}', 'from': fitz.Rect(8 * PT_PER_MM, 6 * PT_PER_MM, 30 * PT_PER_MM, 14 * PT_PER_MM)})
        doc.save(path); doc.close()
        return path
    def render(out: Path, preset: str=PAPER, pages: int=PAGES, link: bool=False, **sheet):
        job = job_for(preset, **sheet); geom = geometry.resolve(job, get_style(job.css.style_id or None))
        plan = impose.build_plan(pages, geom, job); src = source_pdf(out.with_suffix('.src.pdf'), geom, pages=pages, link=link)
        impose.render_plan(plan, src, out, job); return (job, geom, out)
    def word(pdf: Path, needle: str, page_index: int=0):
        doc = fitz.open(str(pdf))
        try:
            for found in doc[page_index].get_text('words'):
                if found[4] == needle:
                    return found
        finally:
            doc.close()
        return None
    def hits(rect, trim) -> bool:
        return fitz.Rect(rect.x0 - 0.01, rect.y0 - 0.01, rect.x1 + 0.01, rect.y1 + 0.01).intersects(trim)
    class DefaultsTest(unittest.TestCase):
        def test_both_settings_are_off_by_default(self):
            sheet = SheetSpec(); self.assertEqual(sheet.bleed_mm, 0.0)
            self.assertEqual(sheet.crop_marks, 'off'); self.assertEqual(job_for().sheet.bleed_mm, 0.0)
            self.assertEqual(job_for().sheet.crop_marks, 'off')
        def test_the_crop_mark_styles_are_a_public_tuple(self):
            self.assertEqual(CROP_MARKS, ('off', 'corner', 'full')); self.assertEqual(marks.margin_mm(0.0, 'off'), 0.0)
        def test_a_default_job_adds_no_pdf_boxes_and_no_paths(self):
            with tempfile.TemporaryDirectory() as tmp:
                job, geom, pdf = render(Path(tmp) / 'plain.pdf'); doc = fitz.open(str(pdf))
                try:
                    page = doc[0]; paper_w, paper_h = (geom.sheet_w_mm * PT_PER_MM, geom.sheet_h_mm * PT_PER_MM)
                    self.assertAlmostEqual(page.mediabox.width, paper_w, places=2); self.assertAlmostEqual(page.mediabox.height, paper_h, places=2)
                    self.assertEqual(page.trimbox, page.mediabox); self.assertEqual(page.cropbox, page.mediabox)
                    self.assertEqual(doc.xref_get_key(page.xref, 'TrimBox'), ('null', 'null')); self.assertEqual(doc.xref_get_key(page.xref, 'BleedBox'), ('null', 'null'))
                    self.assertEqual(len(page.get_drawings()), 6, 'only the fold/cut guides')
                finally:
                    doc.close()
    class ValidationTest_bleed_marks(unittest.TestCase):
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
                job_for(crop_marks='bleed')
            for style in CROP_MARKS:
                with self.subTest(style=style):
                    job_for(crop_marks=style)
        def test_the_renderer_refuses_an_unknown_style_as_well(self):
            with self.assertRaises(ValueError):
                marks.margin_mm(3.0, 'brutal')
            with self.assertRaises(ValueError):
                marks.mark_segments(fitz.Rect(0, 0, 10, 10), 'brutal', 1.0, 2.0)
        def test_a_spec_loads_with_the_defaults_from_json(self):
            job = Job.from_dict({'mode': 'booklet', 'sheet': {'paper': 'A4'}}); self.assertEqual(job.sheet.bleed_mm, 0.0)
            self.assertEqual(job.sheet.crop_marks, 'off')
    class MarkGeometryTest(unittest.TestCase):
        trim = fitz.Rect(0, 0, 400, 600); gap, arm = (3.0, 5.0)
        def test_corner_is_four_l_marks_and_full_adds_four_ticks(self):
            self.assertEqual(len(marks.mark_segments(self.trim, 'corner', self.gap, self.arm)), 8); self.assertEqual(len(marks.mark_segments(self.trim, 'full', self.gap, self.arm)), 12)
            self.assertEqual(marks.mark_segments(self.trim, 'off', self.gap, self.arm), [])
        def test_no_mark_touches_the_trimmed_page(self):
            for style in ('corner', 'full'):
                for start, end in marks.mark_segments(self.trim, style, self.gap, self.arm):
                    with self.subTest(style=style, start=start, end=end):
                        segment = fitz.Rect(start, end); self.assertFalse(hits(segment, self.trim), f'{style} mark {segment} reaches into the trim box')
        def test_the_check_would_notice_a_mark_inside_the_page(self):
            self.assertTrue(hits(fitz.Rect(10, 20, 60, 20), self.trim)); self.assertTrue(hits(fitz.Rect(50, 10, 50, 90), self.trim))
            self.assertFalse(hits(fitz.Rect(10, -8, 60, -8), self.trim))
        def test_every_mark_stays_inside_the_margin(self):
            outer = fitz.Rect(self.trim.x0 - self.gap - self.arm, self.trim.y0 - self.gap - self.arm, self.trim.x1 + self.gap + self.arm, self.trim.y1 + self.gap + self.arm)
            for start, end in marks.mark_segments(self.trim, 'full', self.gap, self.arm):
                for point in (start, end):
                    with self.subTest(point=point):
                        self.assertTrue(outer.x0 <= point.x <= outer.x1 and outer.y0 <= point.y <= outer.y1, f'{point} is outside the mark margin {outer}')
    class BleedRenderTest(unittest.TestCase):
        bleed = 3.0; bleed_pt = bleed * PT_PER_MM
        @classmethod
        def setUpClass(cls):
            cls.tmp = tempfile.TemporaryDirectory(); root = Path(cls.tmp.name)
            cls.job, cls.geom, cls.plain = render(root / 'plain.pdf'); cls.bleed_pdf = render(root / 'bleed.pdf', bleed_mm=cls.bleed)[2]
            cls.corner_pdf = render(root / 'corner.pdf', bleed_mm=cls.bleed, crop_marks='corner')[2]; cls.full_pdf = render(root / 'full.pdf', bleed_mm=cls.bleed, crop_marks='full')[2]
            cls.full_no_bleed = render(root / 'full_no_bleed.pdf', crop_marks='full')[2]; cls.bleed_only = render(root / 'bleed_only.pdf', bleed_mm=cls.bleed)[2]
        @classmethod
        def tearDownClass(cls):
            cls.tmp.cleanup()
        def open(self, path: Path):
            return fitz.open(str(path))
        def test_media_box_is_paper_plus_two_bleeds(self):
            doc = self.open(self.full_pdf)
            try:
                page = doc[0]; paper_w = self.geom.sheet_w_mm * PT_PER_MM
                paper_h = self.geom.sheet_h_mm * PT_PER_MM; self.assertAlmostEqual(page.mediabox.width, paper_w + 2 * self.bleed_pt, places=2)
                self.assertAlmostEqual(page.mediabox.height, paper_h + 2 * self.bleed_pt, places=2); self.assertEqual((page.mediabox.x0, page.mediabox.y0), (0.0, 0.0))
            finally:
                doc.close()
        def test_trim_box_is_still_the_requested_paper(self):
            doc = self.open(self.full_pdf)
            try:
                for index in range(doc.page_count):
                    page = doc[index]
                    with self.subTest(page=index):
                        self.assertAlmostEqual(page.trimbox.width, self.geom.sheet_w_mm * PT_PER_MM, places=2); self.assertAlmostEqual(page.trimbox.height, self.geom.sheet_h_mm * PT_PER_MM, places=2)
                        self.assertAlmostEqual(page.trimbox.x0, self.bleed_pt, places=2); self.assertAlmostEqual(page.trimbox.y0, self.bleed_pt, places=2)
                        self.assertAlmostEqual(page.mediabox.width - page.trimbox.x1, self.bleed_pt, places=2)
            finally:
                doc.close()
        def test_bleed_box_is_the_trim_plus_the_bleed(self):
            doc = self.open(self.full_pdf)
            try:
                page = doc[0]; self.assertAlmostEqual(page.bleedbox.width, page.trimbox.width + 2 * self.bleed_pt, places=2)
                self.assertAlmostEqual(page.bleedbox.height, page.trimbox.height + 2 * self.bleed_pt, places=2)
            finally:
                doc.close()
        def test_the_printed_page_still_lands_on_the_trim(self):
            for needle, page_index in (('PAGE16', 0), ('PAGE2', 1)):
                with self.subTest(needle=needle):
                    before = word(self.plain, needle, page_index); after = word(self.full_pdf, needle, page_index)
                    self.assertIsNotNone(before); self.assertIsNotNone(after)
                    self.assertAlmostEqual(after[0] - before[0], self.bleed_pt, delta=0.02); self.assertAlmostEqual(after[1] - before[1], self.bleed_pt, delta=0.02)
        def test_the_drawing_count_rises_by_the_number_of_marks(self):
            def paths(path):
                doc = self.open(path)
                try:
                    return len(doc[0].get_drawings())
                finally:
                    doc.close()
            plain = paths(self.plain); corner, full = (paths(self.corner_pdf), paths(self.full_pdf))
            self.assertEqual(corner, plain + 8, f'corner marks: {plain} paths without, {corner} with'); self.assertEqual(full, plain + 12, f'full marks: {plain} paths without, {full} with')
            self.assertEqual(paths(self.bleed_only), plain, 'a bleed alone draws nothing extra')
        def test_no_mark_path_intersects_the_trim(self):
            for path, count in ((self.corner_pdf, 8), (self.full_pdf, 12), (self.full_no_bleed, 12)):
                doc = self.open(path)
                try:
                    page = doc[0]; trim = page.trimbox
                    drawings = page.get_drawings(); added = drawings[-count:]
                    with self.subTest(pdf=path.name):
                        self.assertEqual(len(added), count)
                        for item in added:
                            self.assertFalse(hits(item['rect'], trim), f"{path.name}: mark {item['rect']} hits the trim {trim}")
                finally:
                    doc.close()
        def test_no_new_path_lands_inside_the_trim(self):
            def inside(pdf) -> int:
                doc = self.open(pdf)
                try:
                    page = doc[0]; trim = page.trimbox
                    return sum((1 for item in page.get_drawings() if hits(item['rect'], trim)))
                finally:
                    doc.close()
            plain = inside(self.plain); self.assertEqual(inside(self.corner_pdf), plain, 'corner marks add no path inside')
            self.assertEqual(inside(self.full_pdf), plain, 'full marks add no path inside'); self.assertEqual(inside(self.full_no_bleed), plain, 'and not without a bleed either')
        def test_marks_alone_grow_the_sheet_enough_to_hold_them(self):
            doc = self.open(self.full_no_bleed)
            try:
                page = doc[0]; self.assertAlmostEqual(page.mediabox.width, self.geom.sheet_w_mm * PT_PER_MM + 2 * marks.MARK_MIN_MM * PT_PER_MM, places=2)
                self.assertAlmostEqual(page.trimbox.width, self.geom.sheet_w_mm * PT_PER_MM, places=2); self.assertAlmostEqual(page.bleedbox.width, page.trimbox.width, places=2)
            finally:
                doc.close()
        def test_a_bleed_alone_does_not_move_the_trim(self):
            doc = self.open(self.bleed_pdf)
            try:
                self.assertAlmostEqual(doc[0].trimbox.width, self.geom.sheet_w_mm * PT_PER_MM, places=2); self.assertEqual(len(doc[0].get_drawings()), 6)
            finally:
                doc.close()
    class LinkFollowsTheBleedTest(unittest.TestCase):
        def test_the_link_rectangle_moves_with_its_text(self):
            bleed = 3.0
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); plain = render(root / 'plain.pdf', 'nup-4-handout', pages=4, link=True)[2]
                bled = render(root / 'bled.pdf', 'nup-4-handout', pages=4, link=True, bleed_mm=bleed)[2]
                def first_link(path):
                    doc = fitz.open(str(path))
                    try:
                        links = doc[0].get_links(); self.assertTrue(links)
                        return links[0]['from']
                    finally:
                        doc.close()
                before, after = (first_link(plain), first_link(bled)); self.assertAlmostEqual(after.x0 - before.x0, bleed * PT_PER_MM, delta=0.05)
                self.assertAlmostEqual(after.y0 - before.y0, bleed * PT_PER_MM, delta=0.05); found = word(bled, 'PAGE1')
                self.assertIsNotNone(found); self.assertLess(after.x0, found[0])
                self.assertGreater(after.x1, found[0])
    class EdgeCaseTest(unittest.TestCase):
        def test_a_blank_face_still_grows_and_carries_its_marks(self):
            with tempfile.TemporaryDirectory() as tmp:
                job, geom, pdf = render(Path(tmp) / 'tiny.pdf', 'a5-booklet-a4', pages=2, bleed_mm=3.0, crop_marks='full'); doc = fitz.open(str(pdf))
                try:
                    self.assertEqual(doc.page_count, 2); paper = geom.sheet_w_mm * PT_PER_MM
                    for page in doc:
                        self.assertAlmostEqual(page.mediabox.width, paper + 6 * PT_PER_MM, places=2); self.assertAlmostEqual(page.trimbox.width, paper, places=2)
                        outside = [d for d in page.get_drawings() if not hits(d['rect'], page.trimbox)]; self.assertEqual(len(outside), 12, 'the marks are drawn on a blank face too')
                finally:
                    doc.close()
        def test_a_half_turned_back_face_keeps_its_boxes(self):
            with tempfile.TemporaryDirectory() as tmp:
                job, geom, pdf = render(Path(tmp) / 'nup.pdf', 'nup-4-handout', pages=8, bleed_mm=3.0, crop_marks='full', flip='long', duplex=True); doc = fitz.open(str(pdf))
                try:
                    paper = geom.sheet_w_mm * PT_PER_MM; self.assertEqual({page.rotation for page in doc}, {0, 180})
                    for page in doc:
                        self.assertAlmostEqual(page.mediabox.width, paper + 6 * PT_PER_MM, places=2); self.assertAlmostEqual(page.trimbox.width, paper, places=2)
                finally:
                    doc.close()
    def render_ok() -> bool:
        return render_mod.find_browser() is not None
    @unittest.skipUnless(render_ok(), 'no Chromium/Edge for PDF rendering')
    class PagesModeBleedTest(unittest.TestCase):
        SAMPLE = ROOT / 'tests' / 'fixtures' / 'sample.md'; bleed = 3.0
        bleed_pt = bleed * PT_PER_MM
        @classmethod
        def setUpClass(cls):
            cls.tmp = tempfile.TemporaryDirectory(); root = Path(cls.tmp.name)
            cls.plain = cls.build(root / 'plain', 0.0, 'off'); cls.bled = cls.build(root / 'bled', cls.bleed, 'full')
            cls.geom = geometry.resolve(presets.get_preset('a4-1seite'), get_style(None))
        @classmethod
        def tearDownClass(cls):
            cls.tmp.cleanup()
        @classmethod
        def build(cls, outdir: Path, bleed: float, crop: str) -> Path:
            job = presets.get_preset('a4-1seite'); job.inputs = [str(cls.SAMPLE)]
            job.output_dir = str(outdir); job.sheet.bleed_mm = bleed
            job.sheet.crop_marks = crop; result = pipeline.build_file(job, cls.SAMPLE, style=get_style(None), emit_extras=False, base='pages-mode')
            return Path(result.print_pdf)
        @staticmethod
        def boxes(pdf: Path) -> dict:
            doc = fitz.open(str(pdf))
            try:
                page = doc[0]; return {'media': page.mediabox, 'trim': page.trimbox, 'trim_box': doc.xref_get_key(page.xref, 'TrimBox')[0], 'pages': doc.page_count}
            finally:
                doc.close()
        @staticmethod
        def digest(pdf: Path) -> str:
            doc = fitz.open(str(pdf)); h = hashlib.sha256()
            try:
                for page in doc:
                    h.update(repr((tuple((round(v, 2) for v in page.mediabox)), tuple((round(v, 2) for v in page.trimbox)))).encode()); h.update(page.get_text('text').encode('utf-8'))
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
            bled = self.boxes(self.bled); paper_w = self.geom.sheet_w_mm * PT_PER_MM
            paper_h = self.geom.sheet_h_mm * PT_PER_MM; self.assertAlmostEqual(bled['media'].width, paper_w + 2 * self.bleed_pt, places=2)
            self.assertAlmostEqual(bled['media'].height, paper_h + 2 * self.bleed_pt, places=2); self.assertEqual((bled['media'].x0, bled['media'].y0), (0.0, 0.0))
            plain = self.boxes(self.plain); self.assertAlmostEqual(plain['media'].width, paper_w, delta=0.5)
            self.assertAlmostEqual(plain['media'].height, paper_h, delta=0.5)
        def test_the_trim_box_is_the_paper_at_the_bleed_offset(self):
            bled = self.boxes(self.bled); self.assertAlmostEqual(bled['trim'].width, self.geom.sheet_w_mm * PT_PER_MM, places=2)
            self.assertAlmostEqual(bled['trim'].height, self.geom.sheet_h_mm * PT_PER_MM, places=2); self.assertAlmostEqual(bled['trim'].x0, self.bleed_pt, places=2)
            self.assertAlmostEqual(bled['trim'].y0, self.bleed_pt, places=2); self.assertAlmostEqual(bled['media'].width - bled['trim'].x1, self.bleed_pt, places=2)
        def test_a_default_pages_job_has_no_bleed_inset(self):
            plain = self.boxes(self.plain)
            for trimmed, media in zip(plain['trim'], plain['media']):
                self.assertAlmostEqual(trimmed, media, places=2)
        def test_the_bled_build_is_not_the_unbled_copy(self):
            self.assertNotEqual(self.digest(self.plain), self.digest(self.bled)); self.assertEqual(self.boxes(self.plain)['pages'], self.boxes(self.bled)['pages'])
        def test_only_the_bled_build_goes_through_the_imposition(self):
            plain, bled = (self.toc(self.plain), self.toc(self.bled)); self.assertTrue(plain and bled)
            self.assertFalse(any(('Sheet' in entry[1] for entry in plain)), [entry[1] for entry in plain]); self.assertTrue(any(('Sheet' in entry[1] for entry in bled)), [entry[1] for entry in bled])
    return [DefaultsTest, ValidationTest_bleed_marks, MarkGeometryTest, BleedRenderTest, LinkFollowsTheBleedTest, EdgeCaseTest, PagesModeBleedTest]
expose(globals(), _load_2())
def _load_3():
    import sys
    import tempfile
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import geometry, impose, pipeline, presets, spec
    from mdprint.styles import get_style
    DOC = '# A card\n\nName: Ada Lovelace\nRole: mathematician\n'
    def make_job(**sheet):
        job = presets.default_job(); job.mode = 'labels'
        job.sheet.pages_per_sheet = sheet.pop('pages_per_sheet', 21)
        for key, value in sheet.items():
            setattr(job.sheet, key, value)
        return job
    def plan_for(job, pages=1):
        style = get_style(None); return (impose.build_plan(pages, geometry.resolve(job, style), job), style)
    class LabelPlanTest(unittest.TestCase):
        def test_the_mode_and_its_aliases_are_known(self):
            self.assertIn('labels', spec.MODES); self.assertEqual(spec.MODE_ALIASES.get('cards'), 'labels')
            self.assertEqual(spec.MODE_ALIASES.get('badges'), 'labels')
        def test_seventy_labels_are_four_sheets_of_twenty_one(self):
            job = make_job(label_count=70); plan, _style = plan_for(job)
            self.assertEqual(plan.mode, 'labels'); self.assertEqual(plan.page_count, 70)
            self.assertEqual(plan.padded, 84); self.assertEqual(len(plan.sheets), 4)
            self.assertEqual(plan.per_sheet, 21)
        def test_every_cell_holds_the_same_page(self):
            job = make_job(label_count=70); plan, _style = plan_for(job)
            for sheet in plan.sheets:
                front = sheet.faces[0]
                for row in front:
                    for cell in row:
                        if cell is not None:
                            self.assertEqual(cell, 1)
        def test_sequential_labels_can_skip_used_positions_on_the_first_sheet(self):
            job = make_job(label_count=70); job.sheet.label_fill = 'sequential'
            job.sheet.label_start_slot = 21; plan, _style = plan_for(job, pages=3)
            self.assertEqual(plan.sheet_count, 2); self.assertEqual(plan.sheets[0].page_numbers(), [1])
            self.assertEqual(plan.sheets[1].page_numbers(), [2, 3])
        def test_the_last_sheet_is_partly_empty_rather_than_cut_off(self):
            job = make_job(label_count=70); plan, _style = plan_for(job)
            last = [cell for row in plan.sheets[-1].faces[0] for cell in row]; self.assertEqual(sum((1 for cell in last if cell == 1)), 7)
            self.assertEqual(sum((1 for cell in last if cell is None)), 14)
        def test_the_grid_is_reported_in_the_plan_notes(self):
            job = make_job(label_count=21); plan, _style = plan_for(job)
            self.assertTrue(any(('label' in note for note in plan.notes)), plan.notes)
        def test_no_count_means_exactly_one_sheet(self):
            job = make_job(); plan, _style = plan_for(job)
            self.assertEqual(len(plan.sheets), 1); self.assertEqual(plan.page_count, 21)
        def test_the_default_grid_for_a_label_sheet_is_twenty_one(self):
            job = make_job(pages_per_sheet=None); self.assertEqual(pipeline.default_pages_per_sheet(job), 21)
            self.assertEqual(geometry.resolve(job, get_style(job.effective_style_id())).pages_per_sheet, 21)
        def test_the_grid_produces_one_cut_line_per_cell_boundary(self):
            job = make_job(label_count=21); plan, style = plan_for(job)
            geom = geometry.resolve(job, style); vertical = [c for c in plan.cut_lines if c['orientation'] == 'v']
            horizontal = [c for c in plan.cut_lines if c['orientation'] == 'h']; self.assertEqual(len(vertical), geom.cols - 1)
            self.assertEqual(len(horizontal), geom.rows - 1); self.assertTrue(all((0.0 < c['at'] < 1.0 for c in plan.cut_lines)), plan.cut_lines)
            self.assertTrue(all((c['kind'] == 'cut' for c in plan.cut_lines)))
    class LabelPrintTest(unittest.TestCase):
        def test_the_card_prints_on_every_sheet(self):
            import pymupdf as fitz
            with tempfile.TemporaryDirectory(prefix='mdp-labels-') as folder:
                src = Path(folder) / 'card.md'; src.write_text(DOC, encoding='utf-8')
                job = make_job(label_count=20); job.inputs = [str(src)]
                job.output_dir = folder; result = pipeline.build_job(job, progress=lambda *_a: None)[0]
                doc = fitz.open(result.print_pdf)
                try:
                    self.assertEqual(doc.page_count, 1); text = doc[0].get_text()
                    self.assertGreaterEqual(text.count('Ada Lovelace'), 20, 'the card should fill every cell of the sheet')
                finally:
                    doc.close()
        def test_four_sheets_of_labels_print_four_pages(self):
            import pymupdf as fitz
            with tempfile.TemporaryDirectory(prefix='mdp-labels-') as folder:
                src = Path(folder) / 'card.md'; src.write_text(DOC, encoding='utf-8')
                job = make_job(label_count=70); job.inputs = [str(src)]
                job.output_dir = folder; result = pipeline.build_job(job, progress=lambda *_a: None)[0]
                doc = fitz.open(result.print_pdf)
                try:
                    self.assertEqual(doc.page_count, 4); self.assertEqual(doc[0].get_text().count('Ada Lovelace'), 21)
                    self.assertEqual(doc[3].get_text().count('Ada Lovelace'), 7)
                finally:
                    doc.close()
        def test_the_cut_grid_reaches_the_sheet(self):
            import pymupdf as fitz
            def drawings(guides):
                with tempfile.TemporaryDirectory(prefix='mdp-cuts-') as folder:
                    src = Path(folder) / 'card.md'; src.write_text(DOC, encoding='utf-8')
                    job = make_job(label_count=21); job.inputs = [str(src)]
                    job.output_dir = folder; job.sheet.guides = guides
                    result = pipeline.build_job(job, progress=lambda *_a: None)[0]; doc = fitz.open(result.print_pdf)
                    try:
                        return len(doc[0].get_drawings())
                    finally:
                        doc.close()
            with_guides = drawings('fold+cut'); without = drawings('none')
            self.assertGreater(with_guides, without, f'the cut grid should add paths to the sheet ({with_guides} vs {without})')
    return [LabelPlanTest, LabelPrintTest]
expose(globals(), _load_3())
def _load_4():
    import sys
    import tempfile
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    import pymupdf as fitz

    from mdprint import pdfops, pipeline, presets, spec
    WITH_FRONTMATTER = '---\ntitle: Field Notes\nauthor: Ada Byron\ndate: 2026-12-01\n---\n\n```pagebreak\n```\n\nA preface paragraph on the second front-matter page, before any chapter heading.\n\n```pagebreak\n```\n\n```pagebreak\n```\n\n# Alpha\n\nAlpha opens the body with a line of prose for the first chapter.\n\n# Beta\n\nBeta continues the body with a line of prose for the second chapter.\n'; NO_FRONTMATTER = '# Alpha\n\nAlpha opens the body on the very first page, with no front matter.\n\n# Beta\n\nBeta continues the body on a later page.\n'
    class RomanNumeralTest(unittest.TestCase):
        def test_the_first_pages_read_i_ii_iii(self):
            self.assertEqual([pdfops.roman_numeral(n) for n in range(1, 6)], ['i', 'ii', 'iii', 'iv', 'v'])
        def test_longer_front_matter_still_reads(self):
            self.assertEqual(pdfops.roman_numeral(9), 'ix'); self.assertEqual(pdfops.roman_numeral(14), 'xiv')
            self.assertEqual(pdfops.roman_numeral(40), 'xl'); self.assertEqual(pdfops.roman_numeral(0), 'i', 'a nonsense page still reads i')
    class BodyBoundaryTest(unittest.TestCase):
        def test_the_first_h1_is_the_boundary(self):
            outline = [{'level': 2, 'title': 'Pre', 'page': 2}, {'level': 1, 'title': 'One', 'page': 4}, {'level': 1, 'title': 'Two', 'page': 9}]; self.assertEqual(pdfops.frontmatter_body_start(outline), 4)
        def test_a_body_already_on_page_one_has_no_front_matter(self):
            self.assertIsNone(pdfops.frontmatter_body_start([{'level': 1, 'title': 'One', 'page': 1}]))
        def test_no_headings_is_no_boundary(self):
            self.assertIsNone(pdfops.frontmatter_body_start([])); self.assertIsNone(pdfops.frontmatter_body_start(None))
        def test_a_book_written_in_h2_falls_back_to_its_first_heading(self):
            self.assertEqual(pdfops.frontmatter_body_start([[2, 'One', 3], [2, 'Two', 7]]), 3)
    class PageLabelPdfTest(unittest.TestCase):
        def setUp(self):
            self.dir = Path(tempfile.mkdtemp(prefix='mdp-labels-'))
        def build(self, name: str, source: str, **sheet):
            src = self.dir / f'{name}.md'; src.write_text(source, encoding='utf-8')
            job = presets.default_job(); job.inputs = [str(src)]
            job.output_dir = str(self.dir / name)
            for key, value in sheet.items():
                setattr(job.sheet, key, value)
            result = pipeline.build_job(job, progress=lambda *_a: None)[0]; self.assertTrue(result.print_pdf, f'{name}: build produced no PDF ({result.warnings})')
            return result
        @staticmethod
        def labels(path: str) -> list:
            doc = fitz.open(path)
            try:
                return doc.get_page_labels()
            finally:
                doc.close()
        @staticmethod
        def header(path: str, page_index: int) -> str:
            doc = fitz.open(path)
            try:
                words = doc[page_index].get_text('words')
            finally:
                doc.close()
            top = min((w[1] for w in words), default=None); line = [w for w in words if top is not None and abs(w[1] - top) < 3]
            return ' '.join((w[4] for w in sorted(line, key=lambda w: w[0])))
        @staticmethod
        def page_labels_from_tree(ranges: list, count: int) -> list:
            def number(n: int, style: str) -> str:
                if style == 'D':
                    return str(n)
                if style == 'r':
                    return pdfops.roman_numeral(n)
                return ''
            out = []
            for index in range(count):
                start, first, style = (0, 1, '')
                for row in ranges:
                    if row['startpage'] <= index:
                        start = row['startpage']; first = row.get('firstpagenum', 1)
                        style = row.get('style', '')
                out.append(number(index - start + first, style))
            return out
        def test_front_matter_is_roman_and_the_body_restarts_at_one(self):
            result = self.build('fm', WITH_FRONTMATTER, page_labels='frontmatter', page_numbers='off'); labels = self.labels(result.print_pdf)
            self.assertEqual(labels, [{'startpage': 0, 'prefix': '', 'firstpagenum': 1, 'style': 'r'}, {'startpage': 3, 'prefix': '', 'firstpagenum': 1, 'style': 'D'}], 'the finished PDF does not carry the front-matter/body label split'); self.assertEqual(self.page_labels_from_tree(labels, count=4), ['i', 'ii', 'iii', '1'])
        def test_the_label_tree_is_really_in_the_file(self):
            result = self.build('fm2', WITH_FRONTMATTER, page_labels='frontmatter'); self.assertIn(b'/PageLabels', Path(result.print_pdf).read_bytes(), 'no /PageLabels in the finished file — the labels never reached the PDF')
        def test_the_running_head_on_a_front_matter_page_shows_the_roman_label(self):
            result = self.build('head', WITH_FRONTMATTER, page_labels='frontmatter', running_head='{page}', running_head_position='header-center', page_numbers='off'); self.assertEqual(self.header(result.print_pdf, 0), 'i')
            self.assertEqual(self.header(result.print_pdf, 1), 'ii'); self.assertEqual(self.header(result.print_pdf, 3), '1')
        def test_off_leaves_the_running_head_physical(self):
            result = self.build('headoff', WITH_FRONTMATTER, running_head='{page}', running_head_position='header-center', page_numbers='off'); self.assertEqual(self.header(result.print_pdf, 0), '1')
            self.assertEqual(self.header(result.print_pdf, 3), '4')
        def test_no_front_matter_means_no_labels_and_a_warning(self):
            result = self.build('none', NO_FRONTMATTER, page_labels='frontmatter'); self.assertEqual(self.labels(result.print_pdf), [], 'a document with no front matter must not be labelled')
            self.assertNotIn(b'/PageLabels', Path(result.print_pdf).read_bytes()); self.assertTrue(any(('page labels' in w and 'nothing was labelled' in w for w in result.warnings)), f'the build did not say the labels were skipped: {result.warnings}')
        def test_a_blank_cover_is_left_unnumbered(self):
            result = self.build('cover', WITH_FRONTMATTER, page_labels='frontmatter', cover_page=True); labels = self.labels(result.print_pdf)
            self.assertEqual(labels, [{'startpage': 0, 'prefix': '', 'firstpagenum': 1}, {'startpage': 1, 'prefix': '', 'firstpagenum': 1, 'style': 'r'}, {'startpage': 4, 'prefix': '', 'firstpagenum': 1, 'style': 'D'}], 'the cover shifted the label tree instead of being left unnumbered'); self.assertEqual(self.page_labels_from_tree(labels, count=5), ['', 'i', 'ii', 'iii', '1'])
        def test_off_is_the_default_and_writes_no_labels(self):
            result = self.build('off', WITH_FRONTMATTER); self.assertEqual(self.labels(result.print_pdf), [])
            self.assertNotIn(b'/PageLabels', Path(result.print_pdf).read_bytes())
        def test_the_spec_default_is_off(self):
            self.assertEqual(spec.SheetSpec().page_labels, 'off'); self.assertIn('frontmatter', spec.PAGE_LABELS)
        def test_the_build_reports_a_bad_value(self):
            job = presets.default_job(); job.sheet.page_labels = 'nonsense'
            with self.assertRaises(ValueError):
                job.validate()
    return [RomanNumeralTest, BodyBoundaryTest, PageLabelPdfTest]
expose(globals(), _load_4())
def _load_5():
    import sys
    import tempfile
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import pdfops, pipeline, presets
    LONG = '# One\n\n' + 'Alpha text about the first chapter and its apparatus. ' * 400 + '\n\n## Two\n\n' + 'Beta text about the second chapter and its apparatus. ' * 400 + '\n'
    class RunningHeadTokenTest(unittest.TestCase):
        def test_every_token_is_filled(self):
            text = pdfops.format_running_head('{title} / {chapter} / {page} of {pages} / {mode} / {style} / {date}', title='Doc', chapter='Two', page=7, pages=9, mode='booklet', style='swiss', date='2026-01-02'); self.assertEqual(text, 'Doc / Two / 7 of 9 / booklet / swiss / 2026-01-02')
        def test_an_unknown_token_survives_instead_of_vanishing(self):
            self.assertEqual(pdfops.format_running_head('{chapter} {typo}', chapter='One'), 'One {typo}')
        def test_an_empty_pattern_tokens_nothing(self):
            self.assertEqual(pdfops.format_running_head('', chapter='One'), '')
    class ChapterMapTest(unittest.TestCase):
        OUTLINE = [{'level': 1, 'title': 'One', 'page': 1}, {'level': 2, 'title': 'Two', 'page': 3}, {'level': 3, 'title': 'A subheading', 'page': 4}]
        def test_a_chapter_runs_until_the_next_one(self):
            chapters = pdfops.chapters_by_page(self.OUTLINE, pages=6); self.assertEqual([chapters[i] for i in (1, 2, 3, 4, 5, 6)], ['One', 'One', 'Two', 'Two', 'Two', 'Two'])
        def test_a_subheading_does_not_become_the_running_head(self):
            self.assertEqual(pdfops.chapters_by_page(self.OUTLINE, pages=4)[4], 'Two')
        def test_the_map_carries_past_the_last_heading(self):
            self.assertEqual(pdfops.chapters_by_page([self.OUTLINE[0]], pages=5)[5], 'One')
        def test_no_outline_means_no_chapter(self):
            self.assertEqual(pdfops.chapters_by_page([], pages=3)[2], '')
    class StampedHeadTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            cls.dir = Path(tempfile.mkdtemp(prefix='mdp-heads-')); cls.src = cls.dir / 'm.md'
            cls.src.write_text(LONG, encoding='utf-8')
        def build(self, **sheet):
            job = presets.default_job(); job.inputs = [str(self.src)]
            job.output_dir = str(self.dir)
            for key, value in sheet.items():
                setattr(job.sheet, key, value)
            return pipeline.build_job(job, progress=lambda *_a: None)[0].print_pdf
        @staticmethod
        def edge_line(pdf, where='top'):
            import pymupdf as fitz
            doc = fitz.open(pdf)
            try:
                rows = []
                for page in doc:
                    words = page.get_text('words')
                    if not words:
                        rows.append((None, '')); continue
                    edge = min((w[1] for w in words)) if where == 'top' else max((w[3] for w in words)); line = [w for w in words if abs(w[1] - edge) < 3] if where == 'top' else [w for w in words if abs(w[3] - edge) < 3]
                    rows.append((round(min((w[0] for w in line)), 1), ' '.join((w[4] for w in sorted(line, key=lambda w: w[0])))))
                return rows
            finally:
                doc.close()
        def test_the_head_names_the_chapter_and_mirrors_on_facing_pages(self):
            rows = self.edge_line(self.build(running_head='{chapter} · {page}/{pages}', running_head_position='header-outer')); heads = [text for _x, text in rows]
            self.assertTrue(heads[0].startswith('One ·'), heads); self.assertTrue(any((text.startswith('Two ·') for text in heads)), heads)
            self.assertFalse([t for t in heads if t.startswith('·')], heads); lefts = [x for x, _t in rows]
            self.assertGreater(max(lefts), 500, 'odd pages put the head on the outer right'); self.assertLess(min(lefts), 40, 'even pages put it on the outer left')
        def test_the_page_numbers_in_the_head_follow_the_offset(self):
            rows = self.edge_line(self.build(running_head='{page}', running_head_position='header-center', page_offset=5)); self.assertEqual(rows[0][1], '5')
        def test_a_footer_goes_to_the_foot(self):
            rows = self.edge_line(self.build(running_head='{title}', running_head_position='footer-center'), where='bottom'); self.assertIn(self.src.stem, rows[0][1])
        def test_off_by_default(self):
            rows = self.edge_line(self.build()); self.assertTrue(rows[0][1].startswith('Alpha'), rows[0][1][:40])
        def test_a_head_can_be_turned_off_again_by_position(self):
            rows = self.edge_line(self.build(running_head='{chapter}', running_head_position='off')); self.assertTrue(rows[0][1].startswith('Alpha'), rows[0][1][:40])
    return [RunningHeadTokenTest, ChapterMapTest, StampedHeadTest]
expose(globals(), _load_5())
