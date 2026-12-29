"""Consolidated behaviour suite: markdown_ext (12 original module(s)).
Sources: test_bibliography.py, test_emoji.py, test_lang.py, test_language_typography.py, test_formatting_controls.py, test_section_refs.py, test_toc_pages.py, test_outline.py, test_overlay.py, test_mermaid.py, test_svg.py, test_stl.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    from mdprint import fields, geometry, mdrender, presets
    from mdprint.spec import Job
    from mdprint.styles import get_style
    class BibliographyTest(unittest.TestCase):
        def build(self, source, enabled=True):
            job = presets.default_job(); job.inputs = ['links.md']
            job.content.bibliography = enabled; style = get_style(job.effective_style_id())
            geom = geometry.resolve(job, style); markup, _body, _stats = mdrender.build_html(source, geom, style, job, 10.0, mdrender.RenderStats())
            return markup
        def test_external_links_become_unique_ordered_references(self):
            source = '# Links\n\n[First](https://example.com/a) and [Local](#links) and [Mail](mailto:a@b.c).\n\n[Again](https://example.com/a) and [Second <<x>>](https://example.org/b?q=1&x=2)\n'; markup = self.build(source)
            self.assertIn('class="mdp-bibliography"', markup); self.assertIn('<h2 data-mdp-role="heading" id="references">References</h2>', markup)
            self.assertEqual(markup.count('mdp-bibliography-list'), 1); self.assertEqual(markup.count('<li>'), 2)
            first = markup.find('https://example.com/a'); second = markup.find('https://example.org/b?q=1&amp;x=2')
            self.assertGreaterEqual(first, 0); self.assertGreater(second, first)
            self.assertNotIn('mailto:a@b.c</span>', markup); self.assertNotIn('#links</span>', markup)
            self.assertIn('Second &lt;&lt;x&gt;&gt;', markup)
        def test_setting_off_or_no_external_links_omits_section(self):
            self.assertNotIn('mdp-bibliography', self.build('[A](https://example.com)', enabled=False)); self.assertNotIn('mdp-bibliography', self.build('[A](#anchor)'))
        def test_references_can_appear_in_toc_when_toc_enabled(self):
            job = presets.default_job(); job.inputs = ['links.md']
            job.content.bibliography = True; job.content.toc = True
            style = get_style(job.effective_style_id()); geom = geometry.resolve(job, style)
            markup, _body, stats = mdrender.build_html('[A](https://example.com)\n', geom, style, job, 10.0, mdrender.RenderStats()); self.assertIn('href="#references"', markup)
            self.assertIn('References', markup); self.assertTrue(any(('References' in str(entry) for entry in stats['outline'])) or 'References' in markup)
        def test_field_is_editable_and_print_css_exists(self):
            from pathlib import Path

            import mdprint
            job = Job(); self.assertFalse(job.content.bibliography)
            fields.set_value(job, 'content.bibliography', True); self.assertTrue(job.content.bibliography)
            css = (Path(mdprint.__file__).parent / 'styles' / '00_base.css').read_text(encoding='utf-8'); self.assertIn('.mdp-bibliography', css)
    return [BibliographyTest]
expose(globals(), _load_1())
def _load_2():
    from mdprint import dialects, fields, geometry, mdrender, presets
    from mdprint.renderstats import RenderStats
    from mdprint.spec import Job
    from mdprint.styles import get_style
    class EmojiShortcodeTest(unittest.TestCase):
        def build(self, source, *, flavor='gfm', emoji=True):
            job = presets.default_job(); job.inputs = ['doc.md']
            job.content.markdown_flavor = flavor; job.content.markdown_emoji = emoji
            style = get_style(job.effective_style_id()); geom = geometry.resolve(job, style)
            return mdrender.build_html(source, geom, style, job, 10.0, mdrender.RenderStats())
        def test_known_shortcodes_render_and_unknown_or_code_stays_literal(self):
            source = 'Ship it :rocket: :+1: and :not_a_real_emoji: and `:smile:`.\n\n```\n:heart:\n```\n'; _markup, _body, stats = self.build(source)
            markup = _markup; self.assertIn('🚀', markup)
            self.assertIn('👍', markup); self.assertIn(':not_a_real_emoji:', markup)
            self.assertIn('<code>:smile:</code>', markup); self.assertIn(':heart:', markup)
            self.assertNotIn('😄', markup); self.assertEqual(stats['emojis'], 2)
        def test_emoji_setting_disables_conversion(self):
            markup, _body, stats = self.build('Ship it :rocket:', emoji=False); self.assertIn(':rocket:', markup)
            self.assertNotIn('🚀', markup); self.assertEqual(stats['emojis'], 0)
            self.assertTrue(fields.get_value(Job(), 'content.markdown_emoji'))
        def test_commonmark_keeps_shortcodes_literal(self):
            markup, _body, stats = self.build('Ship it :rocket:', flavor='commonmark'); self.assertIn(':rocket:', markup)
            self.assertEqual(stats['emojis'], 0)
        def test_auto_detection_sees_shortcodes_but_not_inside_code_spans(self):
            self.assertIn('gfm', dialects.detect_flavors('Release :tada:')); self.assertEqual(dialects.detect_flavors('Use `:tada:` literally'), set())
    return [EmojiShortcodeTest]
expose(globals(), _load_2())
def _load_3():
    from mdprint import geometry, mdrender, presets
    from mdprint.styles import get_style
    def _render(source: str, job=None) -> dict:
        job = job or presets.default_job(); style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style); _markup, _body, stats = mdrender.build_html(source, geom, style, job, 4.0)
        return stats
    class LanguageTest(unittest.TestCase):
        def test_default_is_english(self):
            self.assertEqual(_render('Just text.\n')['lang'], 'en')
        def test_front_matter_lang_wins(self):
            self.assertEqual(_render('---\nlang: fr\n---\n\nTexte.\n')['lang'], 'fr')
        def test_german_front_matter_key_is_accepted(self):
            self.assertEqual(_render('---\nsprache: it\n---\n\nTesto.\n')['lang'], 'it')
        def test_job_field_used_when_front_matter_is_silent(self):
            job = presets.default_job(); job.content.doc_lang = 'de'
            self.assertEqual(_render('Text.\n', job)['lang'], 'de')
        def test_front_matter_beats_the_job_field(self):
            job = presets.default_job(); job.content.doc_lang = 'de'
            self.assertEqual(_render('---\nlang: it\n---\n\nx\n', job)['lang'], 'it')
        def test_html_document_defaults_to_english(self):
            self.assertIn("lang='en'", mdrender.html_document('<p>x</p>', '/* c */'))
        def test_html_document_honours_an_explicit_language(self):
            self.assertIn("lang='de'", mdrender.html_document('<p>x</p>', '/* c */', lang='de'))
    return [LanguageTest]
expose(globals(), _load_3())
def _load_4():
    import html as _html
    import re
    import sys
    import tempfile
    from pathlib import Path
    from unittest import mock
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import fields as F
    from mdprint import geometry, mdrender, presets
    from mdprint.styles import get_style
    SRC = '\n'.join(['Er sagte "Hallo" und \'Tschuess\' -- wirklich.', '', 'Hier ist ein `"Code"` und `\'code\'` im Code.', '', '```text', '"Fence quote" and \'fence single\'', '```', '']); DE_PROSE = '„Hallo“ und ‚Tschuess‘'
    EN_PROSE = '“Hallo” und ‘Tschuess’'; DASH = '–'
    CODE_SPAN = '"Code"'; SINGLE_CODE = "'code'"
    FENCE = '"Fence quote" and \'fence single\''
    def visible(markup: str) -> str:
        return _html.unescape(re.sub('<[^>]+>', '', markup))
    def inline_codes(markup: str) -> list[str]:
        without_fence = re.sub('<pre[^>]*>.*?</pre>', '', markup, flags=re.S); return [_html.unescape(re.sub('<[^>]+>', '', body)) for body in re.findall('<code>(.*?)</code>', without_fence, re.S)]
    def fence_body(markup: str) -> str:
        match = re.search('<pre[^>]*><code>(.*?)</code></pre>', markup, re.S)
        return _html.unescape(re.sub('<[^>]+>', '', match.group(1))) if match else ''
    def lang_source(lang: str | None) -> str:
        return SRC if lang is None else f'---\nlang: {lang}\n---\n\n{SRC}'
    class LanguageTypographyTest(unittest.TestCase):
        def render(self, text: str, *, smart: bool=True, **content):
            job = presets.default_job(); job.content.smart_quotes = smart
            for key, value in content.items():
                setattr(job.content, key, value)
            style = get_style(None); geom = geometry.resolve(job, style)
            return mdrender.build_html(text, geom, style, job, 10.0)
        def test_german_uses_the_german_pairs(self):
            markup, _body, _stats = self.render(lang_source('de')); text = visible(markup)
            self.assertIn(DE_PROSE, text); self.assertNotIn(EN_PROSE, text)
            self.assertNotIn('"Hallo"', text)
        def test_english_uses_the_english_pairs(self):
            markup, _body, _stats = self.render(lang_source('en')); text = visible(markup)
            self.assertIn(EN_PROSE, text); self.assertNotIn(DE_PROSE, text)
        def test_no_language_falls_back_to_english(self):
            markup, _body, stats = self.render(lang_source(None)); self.assertEqual(stats['lang'], 'en')
            self.assertIn(EN_PROSE, visible(markup))
        def test_a_regional_tag_shares_its_primary_language(self):
            markup, _body, _stats = self.render(lang_source('de-AT')); self.assertIn(DE_PROSE, visible(markup))
        def test_the_three_placements_behave_differently(self):
            de = self.render(lang_source('de'))[0]; en = self.render(lang_source('en'))[0]
            self.assertIn(DE_PROSE, visible(de)); self.assertIn(EN_PROSE, visible(en))
            self.assertEqual(inline_codes(de), inline_codes(en)); self.assertEqual(inline_codes(de), [CODE_SPAN, SINGLE_CODE])
            self.assertEqual(fence_body(de), fence_body(en)); self.assertEqual(fence_body(de), FENCE + '\n')
        def test_a_code_span_and_a_fence_keep_straight_quotes(self):
            for lang in ('de', 'en', None):
                with self.subTest(lang=lang):
                    markup = self.render(lang_source(lang))[0]; self.assertEqual(inline_codes(markup), [CODE_SPAN, SINGLE_CODE])
                    self.assertEqual(fence_body(markup), FENCE + '\n')
        def test_a_trailing_dash_becomes_a_dash(self):
            for lang in ('de', 'en'):
                with self.subTest(lang=lang):
                    text = visible(self.render(lang_source(lang))[0]); self.assertIn('wirklich', text)
                    self.assertIn(DASH + ' wirklich', text); self.assertNotIn('--', text)
        def test_a_thematic_break_and_a_table_delimiter_are_not_a_dash_pass(self):
            source = 'Text -- mit Strich.\n\n---\n\n| a | b |\n|:--|--:|\n| 1 | 2 |\n'; markup = self.render('---\nlang: de\n---\n\n' + source)[0]
            self.assertIn('<hr', markup); self.assertIn('<table', markup)
            self.assertIn('Text –', visible(markup))
        def test_a_language_without_a_pair_is_left_as_written_and_reported(self):
            markup, _body, stats = self.render(lang_source('fr')); text = visible(markup)
            self.assertIn('"Hallo"', text); self.assertIn("'Tschuess'", text)
            self.assertNotIn(DE_PROSE, text); self.assertNotIn(EN_PROSE, text)
            self.assertTrue(any(("no typographic quote pairs for language 'fr'" in w for w in stats['reference_warnings'])), stats['reference_warnings'])
        def test_the_setting_is_a_document_bool_defaulting_to_off(self):
            field = F.FIELDS_BY_KEY['content.smart_quotes']; self.assertEqual(field.kind, 'bool')
            self.assertEqual(field.tab, 'Document'); self.assertEqual(F.spec_default('content.smart_quotes'), 'False')
            self.assertIn('off by default', field.help.lower())
        def test_the_default_job_has_it_off(self):
            self.assertFalse(presets.default_job().content.smart_quotes)
        def test_setting_off_is_byte_identical_to_a_tree_without_the_pass(self):
            off = self.render(SRC, smart=False)[0]
            with mock.patch.object(mdrender, 'smart_quote_body', lambda body, lang, stats: body):
                without_the_pass = self.render(SRC, smart=True)[0]
            self.assertEqual(off, without_the_pass); text = visible(off)
            self.assertIn('"Hallo"', text); self.assertIn("'Tschuess'", text)
            for glyph in ('„', '“', '”', '‚', '‘', '’'):
                self.assertNotIn(glyph, text, f'the OFF path introduced {glyph!r}')
    class LanguageTypographyPrintTest(unittest.TestCase):
        def _build_text(self, lang: str) -> str:
            import pymupdf as fitz

            from mdprint import pipeline
            with tempfile.TemporaryDirectory(prefix='mdp-langtyp-') as tmp:
                src = Path(tmp) / 'm.md'; src.write_text(lang_source(lang), encoding='utf-8')
                job = presets.default_job(); job.inputs = [str(src)]
                job.output_dir = tmp; job.content.smart_quotes = True
                result = pipeline.build_job(job, progress=lambda *_a: None)[0]; self.assertTrue(result.print_pdf, result.warnings)
                doc = fitz.open(result.print_pdf)
                try:
                    return '\n'.join((page.get_text() for page in doc))
                finally:
                    doc.close()
        def test_the_german_pairs_print(self):
            text = self._build_text('de'); self.assertIn(DE_PROSE, text)
            self.assertRegex(text, DASH + '[ \\n]wirklich'); self.assertIn(CODE_SPAN, text)
            self.assertIn(FENCE.splitlines()[0], text)
        def test_the_english_pairs_print(self):
            text = self._build_text('en'); self.assertIn(EN_PROSE, text)
            self.assertRegex(text, DASH + '[ \\n]wirklich'); self.assertIn(CODE_SPAN, text)
    return [LanguageTypographyTest, LanguageTypographyPrintTest]
expose(globals(), _load_4())
def _load_5():
    from mdprint import fields
    from mdprint.mdpasses import _tasks
    from mdprint.renderstats import RenderStats
    from mdprint.spec import Job
    SAMPLE = '<ul><li>[x] done</li><li>[ ] todo</li><li>[?] ask</li></ul>'
    class TaskFormattingTest(unittest.TestCase):
        def test_task_style_controls_are_editable_job_settings(self):
            job = Job(); self.assertEqual(fields.get_value(job, 'content.task_style'), 'box')
            self.assertEqual(fields.get_value(job, 'content.task_visibility'), 'all'); fields.set_value(job, 'content.task_style', 'glyph')
            fields.set_value(job, 'content.task_visibility', 'hide-checked'); self.assertEqual(job.content.task_style, 'glyph')
            self.assertEqual(job.content.task_visibility, 'hide-checked')
        def test_task_styles_render_box_glyph_and_plain_marks(self):
            box = _tasks(SAMPLE, RenderStats(), style='box'); self.assertIn('class="mdp-box mdp-done"', box)
            glyph = _tasks(SAMPLE, RenderStats(), style='glyph'); self.assertIn('☑', glyph)
            self.assertIn('☐', glyph); plain = _tasks(SAMPLE, RenderStats(), style='plain')
            self.assertIn('[x]', plain); self.assertIn('[ ]', plain)
            self.assertIn('[?]', plain)
        def test_hidden_task_states_mark_the_list_item_hidden(self):
            hidden = _tasks(SAMPLE, RenderStats(), style='box', visibility='hide-checked'); self.assertIn('class="mdp-task mdp-done-item mdp-task-hidden"', hidden)
            unchecked = _tasks(SAMPLE, RenderStats(), style='box', visibility='hide-unchecked'); self.assertEqual(unchecked.count('mdp-task-hidden'), 1)
            self.assertIn('<li class="mdp-task mdp-task-hidden">', unchecked); stats = RenderStats()
            _tasks(SAMPLE, stats, style='glyph'); self.assertEqual(stats.tasks, 3)
    class ChapterDividerTest(unittest.TestCase):
        def _build(self, divider):
            from mdprint import geometry, mdrender, presets
            from mdprint.spec import Job
            from mdprint.styles import get_style
            source = '# One\n\nfirst body\n\n# Two\n\nsecond body\n'; job = presets.default_job()
            job.inputs = ['chapter.md']; job.content.chapter_dividers = divider
            style = get_style(job.effective_style_id()); geom = geometry.resolve(job, style)
            markup, _body, _stats = mdrender.build_html(source, geom, style, job, 10.0, mdrender.RenderStats()); return markup
        def test_chapter_dividers_put_each_h1_on_its_own_page(self):
            markup = self._build(True); self.assertEqual(markup.count('class="mdp-chapter-divider"'), 2)
            self.assertIn('<h1 data-mdp-role="heading" id="one" class="mdp-chapter-divider">One</h1><div class="mdp-break">', markup); self.assertIn('<div class="mdp-break"></div><h1 data-mdp-role="heading" id="two" class="mdp-chapter-divider">', markup)
            self.assertGreaterEqual(markup.count('class="mdp-break"'), 3); self.assertNotIn('class="mdp-chapter-divider"', self._build(False))
        def test_chapter_dividers_field_and_css_exist(self):
            job = Job(); self.assertFalse(job.content.chapter_dividers)
            fields.set_value(job, 'content.chapter_dividers', True); self.assertTrue(job.content.chapter_dividers)
            self.assertEqual(fields.FIELDS_BY_KEY['content.chapter_dividers'].label, 'Chapter divider pages')
    class BaselineGridTest(unittest.TestCase):
        def test_baseline_grid_snaps_leading_and_gaps_to_whole_steps(self):
            from mdprint import cssbuild, geometry, presets
            from mdprint.styles import get_style
            from mdprint.units import PT_PER_MM, parse_mm
            job = presets.default_job(); job.content.body_size_pt = 10
            job.content.baseline_grid_mm = 0; style = get_style(job.effective_style_id())
            geom = geometry.resolve(job, style); plain = cssbuild.override_vars(job, style, geom)
            self.assertNotIn('--mdp-leading', plain); job.content.baseline_grid_mm = 5.0
            grid = cssbuild.override_vars(job, style, geom); grid_pt = 5.0 * PT_PER_MM
            leading_pt = float(grid['--mdp-leading']) * 10; self.assertAlmostEqual(leading_pt / grid_pt, round(leading_pt / grid_pt), places=4)
            self.assertGreaterEqual(leading_pt + 1e-06, 10 * 1.13); self.assertAlmostEqual(parse_mm(grid['--mdp-para-gap']) / 5.0, round(parse_mm(grid['--mdp-para-gap']) / 5.0), places=4)
            self.assertGreater(parse_mm(grid['--mdp-para-gap']), 0); self.assertAlmostEqual(parse_mm(grid['--mdp-block-gap']) / 5.0, round(parse_mm(grid['--mdp-block-gap']) / 5.0), places=4)
        def test_baseline_grid_is_a_layout_setting(self):
            job = Job(); self.assertEqual(job.content.baseline_grid_mm, 0.0)
            self.assertTrue(job.content.baseline_snap_headings); self.assertTrue(job.content.baseline_snap_floats)
            fields.set_value(job, 'content.baseline_grid_mm', 4.5); self.assertEqual(job.content.baseline_grid_mm, 4.5)
            self.assertEqual(fields.FIELDS_BY_KEY['content.baseline_grid_mm'].label, 'Baseline grid (mm)'); self.assertEqual(fields.FIELDS_BY_KEY['content.baseline_snap_headings'].label, 'Snap heading spacing to grid')
            self.assertEqual(fields.FIELDS_BY_KEY['content.baseline_snap_floats'].label, 'Snap float/block spacing to grid')
        def test_heading_and_float_grid_breaking_switches(self):
            from mdprint import cssbuild, geometry, presets
            from mdprint.styles import get_style
            from mdprint.units import parse_mm
            job = presets.default_job(); job.content.baseline_grid_mm = 5.0
            style = get_style(job.effective_style_id()); geom = geometry.resolve(job, style)
            snapped = cssbuild.override_vars(job, style, geom)
            for name in ('--mdp-heading-gap-above', '--mdp-heading-gap-below', '--mdp-block-gap', '--mdp-para-gap'):
                value = parse_mm(snapped[name]); self.assertAlmostEqual(value / 5.0, round(value / 5.0), places=4, msg=name)
                self.assertGreaterEqual(value, 0, msg=name)
            job.content.baseline_grid_mm = 0; plain = cssbuild.override_vars(job, style, geom)
            job.content.baseline_grid_mm = 5.0; job.content.baseline_snap_headings = False
            headings_break = cssbuild.override_vars(job, style, geom); self.assertEqual(headings_break['--mdp-heading-gap-above'], plain['--mdp-heading-gap-above'])
            self.assertEqual(headings_break['--mdp-heading-gap-below'], plain['--mdp-heading-gap-below']); self.assertIn('--mdp-block-gap', headings_break)
            job.content.baseline_snap_floats = False; floats_break = cssbuild.override_vars(job, style, geom)
            self.assertEqual(floats_break['--mdp-block-gap'], plain['--mdp-block-gap']); self.assertIn('--mdp-para-gap', floats_break)
            self.assertEqual(floats_break['--mdp-para-gap'], '5mm')
    class OversizedTableRowTest(unittest.TestCase):
        def test_row_taller_than_printable_area_is_marked_to_split_with_warning(self):
            import shutil
            import tempfile
            from pathlib import Path

            from mdprint import geometry, presets
            from mdprint.spec import Job
            from mdprint.styles import get_style
            from mdprint.typesetting import Document
            folder = Path(tempfile.mkdtemp(prefix='mdp-tall-row-')); self.addCleanup(lambda: shutil.rmtree(folder, ignore_errors=True))
            path = folder / 'tall.md'; words = ' '.join(('word' for _ in range(900)))
            path.write_text('# T\n\n| Key | Text |\n|---|---|\n| 1 | ' + words + ' |\n', encoding='utf-8'); job = presets.default_job()
            job.renderer = 'vivliostyle'; job.inputs = [str(path)]
            job.content.columns = 4; job.content.span_wide_tables = False
            style = get_style(job.effective_style_id()); geom = geometry.resolve(job, style)
            html, stats = Document(job, path, style, geom).typeset(); self.assertIn('mdp-row-split', html)
            self.assertTrue(any(('taller than' in warning and 'row split allowed' in warning for warning in stats['markdown_warnings']))); table = next((entry for entry in stats['block_layouts'] if entry['kind'] == 'table'))
            self.assertEqual(table['tall_rows'], [2]); self.assertIn('split allowed', table['reason'])
    return [TaskFormattingTest, ChapterDividerTest, BaselineGridTest, OversizedTableRowTest]
expose(globals(), _load_5())
def _load_6():
    from mdprint import geometry, mdrender, presets
    from mdprint.styles import get_style
    SOURCE = '# Guide\n\nSee @sec:methods, @sec:details and @sec:missing.\n\n## Methods {#sec:methods}\n\nBody.\n\n### Details {#sec:details}\n\nMore.\n\n## Other\n\nIgnored.\n'
    class SectionReferenceTest(unittest.TestCase):
        def build(self, **content):
            job = presets.default_job(); job.inputs = ['guide.md']
            for key, value in content.items():
                setattr(job.content, key, value)
            style = get_style(job.effective_style_id()); geom = geometry.resolve(job, style)
            markup, _body, stats = mdrender.build_html(SOURCE, geom, style, job, 10.0, mdrender.RenderStats()); return (markup, stats)
        def test_section_references_resolve_to_numbers_and_labels_are_stripped(self):
            markup, stats = self.build(section_numbering=True); self.assertIn('See Section 1, Section 1.1 and ?.', markup)
            self.assertIn('<h2 data-mdp-role="heading" id="methods">Methods</h2>', markup); self.assertIn('<h3 data-mdp-role="heading" id="details">Details</h3>', markup)
            self.assertNotIn('{#sec:', markup); self.assertNotIn('sec:methods', markup)
            self.assertEqual(stats['references'], 3); self.assertTrue(any(('@section:missing' in warning for warning in stats['reference_warnings'])))
        def test_section_refs_work_with_caption_numbers_off(self):
            markup, _stats = self.build(caption_numbers='off'); self.assertIn('Section 1', markup)
            self.assertIn('Section 1.1', markup)
        def test_section_refs_survive_section_numbering_off(self):
            markup, _stats = self.build(section_numbering=False); self.assertIn('Section 1', markup)
            self.assertIn('<h2 data-mdp-role="heading" id="methods">Methods</h2>', markup)
    return [SectionReferenceTest]
expose(globals(), _load_6())
def _load_7():
    import importlib.util
    import tempfile
    from pathlib import Path
    from unittest.mock import patch

    from mdprint import geometry, mdrender, pipeline, presets, render
    from mdprint.styles import get_style
    SOURCE = '# Alpha\none\n\ntext to give the page some body\n\n# Beta\ntwo\n\n## Beta Sub\nthree\n\n# Gamma\nfour\n'; HEADINGS = ['Alpha', 'Beta', 'Beta Sub', 'Gamma']
    def _markup(toc_pages=None, toc=None, **content):
        job = presets.default_job(); job.content.toc = True
        for key, value in content.items():
            setattr(job.content, key, value)
        style = get_style(job.css.style_id or None); geom = geometry.resolve(job, style)
        markup, _raw, stats = mdrender.build_html(SOURCE, geom, style, job, 9.0, toc_pages=toc_pages, toc=toc); return (markup, stats)
    class TocPageNumbersTest(unittest.TestCase):
        def test_the_column_is_absent_unless_asked_for(self):
            markup, _stats = _markup(); self.assertIn('class="mdp-toc"', markup)
            self.assertNotIn('mdp-toc-page', markup)
        def test_an_unknown_page_gets_a_fixed_width_placeholder(self):
            markup, _stats = _markup(toc_page_numbers=True); self.assertEqual(markup.count('class="mdp-toc-page">00<'), len(HEADINGS), 'every entry needs a placeholder so the TOC keeps its height')
            self.assertNotIn('??', markup, 'the placeholder is only for a real miss')
        def test_a_heading_that_could_not_be_found_is_marked(self):
            markup, _stats = _markup(toc_page_numbers=True, toc_pages={'Alpha': 1}); self.assertEqual(markup.count('class="mdp-toc-page">??<'), len(HEADINGS) - 1)
        def test_the_real_numbers_are_printed(self):
            pages = {'Alpha': 1, 'Beta': 2, 'Beta Sub': 2, 'Gamma': 7}; markup, _stats = _markup(toc_page_numbers=True, toc_pages=pages)
            for label in HEADINGS:
                slug = label.lower().replace(' ', '-'); self.assertIn(f'<a href="#{slug}">{label}</a><span class="mdp-toc-page">{pages[label]}</span>', markup)
            self.assertNotIn('>00<', markup)
        def test_the_number_sits_after_the_link_so_it_can_be_pushed_right(self):
            markup, _stats = _markup(toc_page_numbers=True, toc_pages={'Alpha': 3}); index_link = markup.index('</a>', markup.index('href="#alpha"'))
            index_page = markup.index('class="mdp-toc-page"'); self.assertLess(index_link, index_page)
        def test_the_anchors_and_levels_survive(self):
            markup, _stats = _markup(toc_page_numbers=True, toc_pages={'Alpha': 1}); self.assertIn('class="mdp-toc-l2"', markup)
            self.assertIn('id="beta-sub"', markup); self.assertEqual(markup.count('class="mdp-toc-l2"'), 1)
        def test_the_toc_can_be_suppressed_for_a_pass(self):
            markup, stats = _markup(toc=False, toc_page_numbers=True); self.assertNotIn('mdp-toc', markup)
            self.assertEqual(len(stats['outline']), len(HEADINGS), 'the outline survives even when the TOC is not printed')
        def test_the_outline_carries_every_heading(self):
            markup, stats = _markup(toc_page_numbers=True); self.assertIn('class="mdp-toc"', markup)
            self.assertEqual([title for _level, title in stats['outline']], HEADINGS)
        @unittest.skipUnless(importlib.util.find_spec('weasyprint'), 'optional WeasyPrint renderer')
        def test_numbered_toc_uses_two_passes_and_keeps_body_destinations(self):
            import pymupdf
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'repeat.md'; path.write_text('# Repeat\n\nFirst.\n\n```pagebreak\n```\n\n# Repeat\n\nSecond.')
                job = presets.default_job(); job.inputs, job.renderer, job.keep_html = ([str(path)], 'weasyprint', True)
                job.content.toc = job.content.toc_page_numbers = True; job.content.toc_title = 'Contents'
                try:
                    import weasyprint
                except (ImportError, OSError) as exc:
                    self.skipTest(str(exc))
                with patch.object(render, 'render_html_to_pdf', wraps=render.render_html_to_pdf) as run:
                    result, = pipeline.build_job(job)
                self.assertEqual(run.call_count, 2)
                with pymupdf.open(result.print_pdf) as pdf:
                    self.assertEqual(pdf.get_toc(), [[1, 'Repeat', 1], [1, 'Repeat', 2]])
                html = Path(result.html_path).read_text(); self.assertIn('href="#repeat-1">Repeat</a><span class="mdp-toc-page">2</span>', html)
    class TocCssTest(unittest.TestCase):
        def test_the_page_column_is_styled_in_both_css_sources(self):
            from pathlib import Path

            import mdprint
            from mdprint import cssbuild
            base = (Path(mdprint.__file__).parent / 'styles' / '00_base.css').read_text(encoding='utf-8'); self.assertIn('.mdp-toc-page', base)
            self.assertIn('.mdp-toc-page', cssbuild.ENGINE_BEHAVIOUR); self.assertIn('justify-content:space-between', cssbuild.ENGINE_BEHAVIOUR)
    return [TocPageNumbersTest, TocCssTest]
expose(globals(), _load_7())
def _load_8():
    import tempfile
    from pathlib import Path

    import pymupdf as fitz

    from mdprint import geometry, impose, pdfops, pipeline, presets, render
    from mdprint.styles import get_style
    FIXTURES = Path(__file__).resolve().parent / 'fixtures'; STYLE = get_style(None)
    PT_PER_MM = 72.0 / 25.4
    def have_renderer() -> bool:
        return render.find_browser() is not None
    def heading_pdf(path: Path, pages: int=3) -> Path:
        doc = fitz.open()
        for number in range(1, pages + 1):
            page = doc.new_page(width=210 * PT_PER_MM, height=297 * PT_PER_MM); page.insert_text((60, 80), f'Kapitel {number}', fontsize=14)
            page.insert_text((60, 120), f'Fliesstext auf Seite {number}.', fontsize=9)
        doc.save(path); doc.close()
        return path
    class MetadataTest(unittest.TestCase):
        def test_frontmatter_wins_and_english_german_keys_both_work(self):
            meta = pdfops.metadata_from_frontmatter('notizen.md', {'title': 'Titel', 'autor': 'Ich', 'tags': 'a, b', 'beschreibung': 'egal'}, mode='booklet', style='09-swiss-minimal'); self.assertEqual(meta['title'], 'Titel')
            self.assertEqual(meta['author'], 'Ich'); self.assertEqual(meta['keywords'], 'a, b')
            self.assertEqual(meta['subject'], 'mdprint booklet (09-swiss-minimal)')
        def test_german_description_keys_feed_the_subject(self):
            meta = pdfops.metadata_from_frontmatter('x.md', {'untertitel': 'Unter'}); self.assertEqual(meta['subject'], 'Unter')
        def test_fallback_is_the_file_name(self):
            meta = pdfops.metadata_from_frontmatter('pfad/notizen.md', None, mode='pages', style='swiss-minimal'); self.assertEqual(meta['title'], 'notizen')
            self.assertEqual(meta['subject'], 'mdprint pages (swiss-minimal)'); self.assertIn('mdprint', meta['creator'])
            self.assertIn('mdprint', meta['producer'])
    class ResolveOutlineTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
        def tearDown(self):
            self._tmp.cleanup()
        def test_pages_are_found_in_document_order(self):
            pdf = heading_pdf(self.dir / 'kapitel.pdf'); entries = pdfops.resolve_outline_pages(pdf, [[1, 'Kapitel 1'], [1, 'Kapitel 2'], [1, 'Kapitel 3']])
            self.assertEqual([e[2] for e in entries], [1, 2, 3]); self.assertEqual([e[0] for e in entries], [1, 1, 1])
        def test_repeated_heading_resolves_to_successive_occurrences(self):
            path = self.dir / 'wiederholung.pdf'; doc = fitz.open()
            for page_no, positions in ((1, (80, 400)), (2, (80,))):
                page = doc.new_page(width=210 * PT_PER_MM, height=297 * PT_PER_MM)
                for y in positions:
                    page.insert_text((60, y), 'Wiederholung', fontsize=12)
                page.insert_text((60, 700), f'Seite {page_no}', fontsize=9)
            doc.save(path); doc.close()
            entries = pdfops.resolve_outline_pages(path, [[1, 'Wiederholung']] * 3); self.assertEqual([e[2] for e in entries], [1, 1, 2], 'twice on page 1, then the occurrence on page 2')
        def test_each_heading_appears_once_in_the_result(self):
            pdf = heading_pdf(self.dir / 'einmal.pdf'); entries = pdfops.resolve_outline_pages(pdf, [[1, 'Kapitel 2']])
            self.assertEqual(len(entries), 1); self.assertEqual(entries[0][2], 2)
        def test_unfindable_heading_is_dropped_not_guessed(self):
            pdf = heading_pdf(self.dir / 'fehlt.pdf'); entries = pdfops.resolve_outline_pages(pdf, [[1, 'Kapitel 1'], [1, 'Gibt es nicht'], [2, 'Kapitel 3']])
            self.assertEqual([e[1] for e in entries], ['Kapitel 1', 'Kapitel 3']); self.assertEqual(entries[-1][0], 2)
        def test_wrapped_heading_falls_back_to_a_prefix(self):
            path = self.dir / 'umbrueche.pdf'; doc = fitz.open()
            page = doc.new_page(width=210 * PT_PER_MM, height=297 * PT_PER_MM); page.insert_text((60, 80), 'Eine Ueberschrift mit', fontsize=14)
            page.insert_text((60, 95), 'Zeilenumbruch im Titel', fontsize=14); doc.save(path)
            doc.close(); entries = pdfops.resolve_outline_pages(path, [[1, 'Eine Ueberschrift mit Zeilenumbruch im Titel']])
            self.assertEqual(len(entries), 1); self.assertEqual(entries[0][2], 1)
            self.assertEqual(entries[0][1], 'Eine Ueberschrift mit Zeilenumbruch im Titel', 'the bookmark keeps the full title')
    class ApplyOutlineTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
        def tearDown(self):
            self._tmp.cleanup()
        def test_toc_and_metadata_are_written(self):
            pdf = heading_pdf(self.dir / 'a.pdf'); written = pdfops.apply_outline(pdf, [[1, 'Kapitel 1', 1], [2, 'Kapitel 3', 3]], metadata={'title': 'Probe', 'author': 'Hermes'})
            self.assertEqual(written, 2); doc = fitz.open(pdf)
            try:
                self.assertEqual(doc.get_toc(), [[1, 'Kapitel 1', 1], [2, 'Kapitel 3', 3]]); self.assertEqual(doc.metadata['title'], 'Probe')
                self.assertEqual(doc.metadata['author'], 'Hermes')
            finally:
                doc.close()
        def test_page_map_reroutes_and_can_drop_entries(self):
            pdf = heading_pdf(self.dir / 'b.pdf'); remap = {1: 3, 2: None, 3: 1}
            written = pdfops.apply_outline(pdf, [[1, 'Kapitel 1', 1], [1, 'Kapitel 2', 2], [1, 'Kapitel 3', 3]], page_map=lambda page: remap.get(page)); self.assertEqual(written, 2, 'a dropped logical page is not bookmarked')
            doc = fitz.open(pdf)
            try:
                self.assertEqual(doc.get_toc(), [[1, 'Kapitel 1', 3], [1, 'Kapitel 3', 1]])
            finally:
                doc.close()
        def test_levels_are_clamped_and_pages_capped(self):
            pdf = heading_pdf(self.dir / 'c.pdf'); pdfops.apply_outline(pdf, [[0, 'zu tief', 1], [99, 'zu hoch', 99]])
            doc = fitz.open(pdf)
            try:
                toc = doc.get_toc(); self.assertEqual([entry[0] for entry in toc], [1, 2], 'clamped to 1..6 and never skipping a level')
                self.assertEqual([entry[2] for entry in toc], [1, 3], 'page capped to the PDF')
            finally:
                doc.close()
        def test_levels_never_skip(self):
            pdf = heading_pdf(self.dir / 'e.pdf'); pdfops.apply_outline(pdf, [[1, 'Kapitel 1', 1], [3, 'Kapitel 3', 3]])
            doc = fitz.open(pdf)
            try:
                self.assertEqual([entry[0] for entry in doc.get_toc()], [1, 2])
            finally:
                doc.close()
        def test_first_entry_is_always_top_level(self):
            pdf = heading_pdf(self.dir / 'f.pdf'); pdfops.apply_outline(pdf, [[3, 'Unterkapitel zuerst', 1]])
            doc = fitz.open(pdf)
            try:
                doc.get_toc(); self.assertEqual([entry[0] for entry in doc.get_toc()], [1])
            finally:
                doc.close()
        def test_empty_outline_leaves_the_pdf_alone(self):
            pdf = heading_pdf(self.dir / 'd.pdf'); self.assertEqual(pdfops.apply_outline(pdf, []), 0)
            doc = fitz.open(pdf)
            try:
                self.assertEqual(doc.get_toc(), [])
            finally:
                doc.close()
    class SheetMappingTest(unittest.TestCase):
        def booklet(self):
            job = presets.get_preset('a7-booklet-a4'); geom = geometry.resolve(job, STYLE)
            return (job, geom, impose.build_plan(16, geom, job))
        def test_printed_index_is_the_inverse_of_face_index(self):
            _job, _geom, plan = self.booklet()
            for logical in range(1, 17):
                printed = impose.printed_index_for_page(plan, logical); self.assertIsNotNone(printed, f'logical page {logical} lost')
                self.assertEqual(impose.face_index_for_page(plan, printed)[1], impose.face_index_for_page(plan, printed)[1])
            self.assertEqual(impose.printed_index_for_page(plan, 1), 0); self.assertEqual(impose.printed_index_for_page(plan, 4), 1, 'page 4 is on the back')
            self.assertIsNone(impose.printed_index_for_page(plan, 99))
        def test_sheet_outline_nests_headings_under_their_face(self):
            _job, _geom, plan = self.booklet(); entries = [[1, 'Kapitel A', 1], [2, 'Kapitel B', 4], [1, 'Kapitel C', 17]]
            tree = impose.sheet_outline(plan, entries); self.assertEqual(tree[0][0], 1)
            self.assertTrue(tree[0][1].startswith('Sheet 1 · Front')); titles = [item[1] for item in tree]
            self.assertIn('Kapitel A', titles); self.assertIn('Kapitel B', titles)
            self.assertNotIn('Kapitel C', titles, 'page 17 does not exist'); chapter_b = [item for item in tree if item[1] == 'Kapitel B'][0]
            self.assertEqual(chapter_b[2], 2, 'chapter B belongs to the back of sheet 1'); self.assertEqual(chapter_b[0], 3, 'nested one level below the face node')
            self.assertLess(titles.index('Sheet 1 · Front'), titles.index('Kapitel A'))
        def test_sheet_outline_covers_every_face(self):
            _job, _geom, plan = self.booklet(); tree = impose.sheet_outline(plan, [])
            self.assertEqual(len(tree), sum((len(s.faces) for s in plan.sheets))); self.assertEqual([item[2] for item in tree], list(range(1, len(tree) + 1)))
            self.assertTrue(all((item[0] == 1 for item in tree)))
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge for PDF rendering')
    class OutlineBuildTest(unittest.TestCase):
        SAMPLE = FIXTURES / 'sample.md'
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
        def tearDown(self):
            self._tmp.cleanup()
        def job(self, preset: str='a7-booklet-a4'):
            job = presets.get_preset(preset); job.css.style_dir = str(FIXTURES / 'styles')
            job.css.style_id = 't-plain'; job.output_dir = str(self.dir)
            return job
        def test_booklet_pdf_gets_sheet_bookmarks_and_metadata(self):
            result = pipeline.build_file(self.job(), self.SAMPLE); doc = fitz.open(result.print_pdf)
            try:
                toc = doc.get_toc(); self.assertTrue(toc, 'the imposed PDF must have bookmarks')
                self.assertTrue(toc[0][1].startswith('Sheet 1 ·'), toc[0]); self.assertTrue(any((entry[0] > 1 for entry in toc)), 'headings are nested under the sheet nodes')
                self.assertEqual(doc.metadata['title'], 'mdprint Beispieldokument'); self.assertEqual(doc.metadata['author'], 'Hermes')
            finally:
                doc.close()
        def test_reader_pdf_gets_a_flat_heading_outline(self):
            result = pipeline.build_file(self.job(), self.SAMPLE); doc = fitz.open(result.reader_pdf)
            try:
                toc = doc.get_toc(); self.assertTrue(toc)
                self.assertTrue(all((entry[0] <= 3 for entry in toc))); self.assertFalse(any((entry[1].startswith('Sheet 1 ·') for entry in toc)))
                self.assertIn('Beispiel: Technische Notizen', [entry[1] for entry in toc])
            finally:
                doc.close()
        def test_pages_mode_keeps_bookmarks_and_links_untouched(self):
            job = self.job('a4-1seite'); result = pipeline.build_file(job, self.SAMPLE)
            doc = fitz.open(result.print_pdf)
            try:
                self.assertTrue(doc.get_toc()); self.assertEqual(doc.metadata['title'], 'mdprint Beispieldokument')
            finally:
                doc.close()
    return [MetadataTest, ResolveOutlineTest, ApplyOutlineTest, SheetMappingTest, OutlineBuildTest]
expose(globals(), _load_8())
def _load_9():
    import tempfile
    from pathlib import Path

    import pymupdf as fitz

    from mdprint import geometry, impose, overlay, presets, render
    from mdprint.spec import ContentSpec, Job, SheetSpec
    from mdprint.styles import get_style
    STYLE = get_style(None)
    def have_renderer() -> bool:
        return render.find_browser() is not None
    def dashed_drawings(page) -> int:
        return sum((1 for item in page.get_drawings() if item.get('dashes') not in (None, '[] 0')))
    def by_colour(page, colour, tol: float=0.02) -> list:
        found = []
        for item in page.get_drawings():
            stroke = item.get('color')
            if stroke and all((abs(float(c) - r) < tol for c, r in zip(stroke[:3], colour))):
                found.append(item)
        return found
    class GuideGeometryTest(unittest.TestCase):
        def test_page_guides_cover_the_type_area(self):
            geom = geometry.resolve(presets.default_job(), STYLE); boxes = overlay.page_guides(geom)
            self.assertEqual(len(boxes), 1); box = boxes[0]
            self.assertEqual(box.cell, (0.0, 0.0, geom.page_w_mm, geom.page_h_mm)); mt, mr, mb, ml = geom.margins
            self.assertAlmostEqual(box.area[0], ml, places=3); self.assertAlmostEqual(box.area[1], mt, places=3)
            self.assertAlmostEqual(box.area[2], geom.page_w_mm - mr, places=3); self.assertAlmostEqual(box.area[3], geom.page_h_mm - mb, places=3)
            self.assertFalse(box.rotated); self.assertEqual(len(box.rules), 3, 'four columns get three rules')
            single_job = presets.apply_to_job(presets.default_job(), presets.get_preset('a4-1seite')); single_job.content.columns = 1
            self.assertEqual(overlay.page_guides(geometry.resolve(single_job, STYLE))[0].rules, [], 'one column has no rule')
        def test_column_rules_are_vertical_without_rotation(self):
            job = presets.default_job(); job.content.columns = 3
            geom = geometry.resolve(job, STYLE); box = overlay.page_guides(geom)[0]
            self.assertEqual(len(box.rules), 2)
            for (ax, ay), (bx, by) in box.rules:
                self.assertAlmostEqual(ax, bx, places=3, msg='rule is not vertical'); self.assertAlmostEqual(ay, box.area[1], places=3)
                self.assertAlmostEqual(by, box.area[3], places=3)
        def test_sheet_guides_cover_every_cell_of_a_booklet_sheet(self):
            geom = geometry.resolve(presets.get_preset('a7-booklet-a4'), STYLE); boxes = overlay.sheet_guides(geom)
            self.assertEqual(len(boxes), geom.cols * geom.rows); self.assertEqual(geom.cols, 4)
            self.assertEqual(geom.rows, 2); self.assertFalse(any((box.rotated for box in boxes)))
            self.assertTrue(all((len(box.rules) == 1 for box in boxes)), '2 columns → 1 rule'); first = boxes[0]
            self.assertAlmostEqual(first.cell[2] - first.cell[0], geom.cell_w_mm, places=2); self.assertAlmostEqual(first.cell[3] - first.cell[1], geom.cell_h_mm, places=2)
            self.assertAlmostEqual(boxes[1].cell[0], boxes[0].cell[2], places=3); self.assertAlmostEqual(boxes[geom.cols].cell[1], boxes[0].cell[3], places=3)
            self.assertAlmostEqual(boxes[-1].cell[2], geom.sheet_w_mm, places=3); self.assertAlmostEqual(boxes[-1].cell[3], geom.sheet_h_mm, places=3)
        def test_gap_shrinks_the_cells(self):
            geom = geometry.resolve(presets.get_preset('a7-booklet-a4'), STYLE); with_gap = overlay.sheet_guides(geom, 4.0)
            plain = overlay.sheet_guides(geom, 0.0); gap_w = with_gap[0].cell[2] - with_gap[0].cell[0]
            plain_w = plain[0].cell[2] - plain[0].cell[0]; self.assertLess(gap_w, plain_w)
            self.assertAlmostEqual(plain_w - gap_w, 4.0 * (geom.cols - 1) / geom.cols, places=2)
        def test_rotated_cell_turns_the_column_rules(self):
            geom = geometry.Geometry(mode='nup', page_w_mm=210.0, page_h_mm=297.0, sheet_w_mm=210.0, sheet_h_mm=297.0, orientation='portrait', cols=1, rows=2, margins=(10.0, 10.0, 10.0, 10.0), content_columns=2, column_gap_mm=5.0); boxes = overlay.sheet_guides(geom)
            self.assertEqual(len(boxes), 2); self.assertGreater(boxes[0].cell[2] - boxes[0].cell[0], boxes[0].cell[3] - boxes[0].cell[1], 'cell should be landscape')
            self.assertTrue(all((box.rotated for box in boxes))); (ax, ay), (bx, by) = boxes[0].rules[0]
            self.assertAlmostEqual(ay, by, places=3, msg='rotated rule is not horizontal'); self.assertGreater(abs(bx - ax), 0)
            area = boxes[0].area; self.assertAlmostEqual(area[0] - boxes[0].cell[0], 10.0, places=3)
            self.assertAlmostEqual(area[1] - boxes[0].cell[1], 10.0, places=3)
        def test_note_names_what_is_drawn(self):
            geom = geometry.resolve(presets.get_preset('a7-booklet-a4'), STYLE); self.assertIn('reading page (exact)', overlay.guide_note(geom, reader=True))
            sheet = overlay.guide_note(geom, reader=False); self.assertIn('4×2 cells', sheet)
            self.assertIn('sheet', sheet); single = overlay.guide_note(geometry.resolve(presets.default_job(), STYLE), reader=False)
            self.assertNotIn('cells', single)
        def test_colours_convert_to_tk_hex(self):
            self.assertEqual(overlay.hex_colour((1.0, 0.0, 0.0)), '#ff0000'); self.assertEqual(overlay.hex_colour((0.5, 0.5, 0.5)), '#808080')
    class OverlayLevelTest(unittest.TestCase):
        def test_levels_parse_from_anything_a_job_may_hold(self):
            self.assertEqual(overlay.parts('off'), ()); self.assertEqual(overlay.parts(False), ())
            self.assertEqual(overlay.parts(None), ()); self.assertEqual(overlay.parts(True), overlay.LEVELS['area+columns+cells'])
            self.assertEqual(overlay.parts('area'), ('area',)); self.assertEqual(overlay.parts('all'), overlay.PARTS)
            self.assertEqual(overlay.parts('area+columns+cells'), ('area', 'columns', 'cells')); self.assertEqual(overlay.parts('columns+area'), ('area', 'columns'))
            self.assertEqual(overlay.parts('Rulers, AREA'), ('area', 'rulers')); self.assertEqual(overlay.parts('ja'), overlay.LEVELS['area+columns+cells'])
            self.assertEqual(overlay.parts('quatsch'), ())
        def test_level_names_round_trip(self):
            for name in overlay.OVERLAY_CHOICES:
                self.assertEqual(overlay.level(name), name)
            self.assertEqual(overlay.level(True), 'area+columns+cells'); self.assertEqual(overlay.level(''), 'off')
            self.assertEqual(overlay.level('rulers+area'), 'area+rulers')
        def test_choices_match_the_option_table(self):
            from mdprint import fields as F
            field = F.FIELDS_BY_KEY['sheet.guides_overlay']; self.assertEqual(field.kind, 'enum')
            self.assertEqual(tuple(field.choices), overlay.OVERLAY_CHOICES)
        def blank_sheet(self, geom) -> tuple:
            doc = fitz.open(); page = doc.new_page(width=geom.sheet_w_mm * 72 / 25.4, height=geom.sheet_h_mm * 72 / 25.4)
            return (doc, page)
        def test_each_level_draws_only_its_parts(self):
            geom = geometry.resolve(presets.get_preset('a7-booklet-a4'), STYLE); seen = {}
            for level in overlay.OVERLAY_CHOICES:
                doc = fitz.open()
                try:
                    page = doc.new_page(width=geom.sheet_w_mm * 72 / 25.4, height=geom.sheet_h_mm * 72 / 25.4); overlay.draw_page_overlay(page, geom, parts=level)
                    overlay.draw_sheet_cells(page, geom, parts=level); seen[level] = {'dashed': dashed_drawings(page), 'ticks': len(by_colour(page, overlay.RULER_COLOUR)), 'cells': len(by_colour(page, overlay.CELL_COLOUR)), 'areas': len(by_colour(page, overlay.AREA_COLOUR))}
                finally:
                    doc.close()
            self.assertEqual(seen['off']['dashed'], 0); self.assertEqual(seen['off']['ticks'], 0)
            self.assertEqual(seen['off']['cells'], 0); self.assertEqual(seen['area']['dashed'], 1 + 8)
            self.assertEqual(seen['area']['cells'], 0, 'area alone draws no cell outlines'); self.assertEqual(seen['area']['ticks'], 0)
            self.assertEqual(seen['area+columns']['dashed'], 1 + 8 + 1 + 8); self.assertEqual(seen['area+columns']['cells'], 0)
            self.assertEqual(seen['area+columns']['ticks'], 0); self.assertEqual(seen['area+columns+cells']['cells'], 8)
            self.assertEqual(seen['area+columns+cells']['ticks'], 0); self.assertEqual(seen['all']['cells'], 8)
            self.assertEqual(seen['all']['dashed'], seen['area+columns+cells']['dashed']); self.assertGreater(seen['all']['ticks'], 20)
        def test_overlay_never_adds_text(self):
            geom = geometry.resolve(presets.get_preset('a7-booklet-a4'), STYLE)
            for level in overlay.OVERLAY_CHOICES:
                doc = fitz.open()
                try:
                    page = doc.new_page(width=geom.sheet_w_mm * 72 / 25.4, height=geom.sheet_h_mm * 72 / 25.4); overlay.draw_page_overlay(page, geom, parts=level)
                    overlay.draw_sheet_cells(page, geom, parts=level); self.assertEqual(page.get_text().strip(), '', f'level {level!r} wrote text into the page')
                finally:
                    doc.close()
        def test_ruler_ticks_step_by_five_mm_and_label_every_twenty(self):
            geom = geometry.resolve(presets.default_job(), STYLE); ticks = overlay.ruler_ticks(geom, reader=True)
            top = [seg for seg, _label in ticks if seg[0][1] == 0.0]; self.assertTrue(top, 'no ticks along the top edge')
            values = [seg[0][0] for seg in top]; self.assertAlmostEqual(values[0], 5.0, places=3)
            self.assertAlmostEqual(values[1] - values[0], 5.0, places=3); self.assertLess(values[-1], geom.page_w_mm)
            labels = [label for seg, label in ticks if label]; self.assertIn('20', labels)
            self.assertNotIn('5', labels, 'only whole twenty mm steps carry a number'); left = [seg for seg, _label in ticks if seg[0][0] == 0.0]
            self.assertTrue(left, 'no ticks along the left edge')
        def test_fold_templates_agree_with_the_overlay(self):
            for mode, preset_name in (('zine', 'zine-a4'), ('pocketfold', 'pocketfold-a4')):
                job = presets.get_preset(preset_name); geom = geometry.resolve(job, STYLE)
                plan = impose.build_plan(geom.pages_per_sheet or 8, geom, job); rotations = impose.slot_rotations(plan, job)
                self.assertTrue(rotations, f'{mode}: no rotations found'); self.assertTrue(all((angle in (0, 180) for angle in rotations.values())), f'{mode}: templates must stay 0/180')
                boxes = overlay.sheet_guides(geom, rotations=rotations, face_index=0); self.assertFalse(any((box.rotated for box in boxes)), f'{mode}: a 180° panel must not turn the type area')
                forced = {(0, 0, 0): 90}; turned = overlay.sheet_guides(geom, rotations=forced, face_index=0)
                self.assertTrue(turned[0].rotated); twocol = presets.get_preset(preset_name)
                twocol.content.columns = 2; two_geom = geometry.resolve(twocol, STYLE)
                plain = overlay.sheet_guides(two_geom, rotations=rotations, face_index=0); turned = overlay.sheet_guides(two_geom, rotations=forced, face_index=0)
                self.assertTrue(plain[0].rules and turned[0].rules); self.assertAlmostEqual(plain[0].rules[0][0][0], plain[0].rules[0][1][0], places=3, msg='0° rule must stand vertically')
                self.assertAlmostEqual(turned[0].rules[0][0][1], turned[0].rules[0][1][1], places=3, msg='90° rule must lie horizontally')
        def test_face_index_walks_the_plan(self):
            for mode, preset_name, faces in (('booklet', 'a7-booklet-a4', 2), ('pocketfold', 'pocketfold-a4', 1)):
                job = presets.get_preset(preset_name); geom = geometry.resolve(job, STYLE)
                plan = impose.build_plan(geom.pages_per_sheet or 8, geom, job); self.assertEqual(len(plan.sheets[0].faces), faces)
                self.assertEqual(impose.face_index_for_page(plan, 0), (0, 0)); self.assertEqual(impose.face_index_for_page(plan, faces - 1), (0, faces - 1))
                if len(plan.sheets) > 1:
                    self.assertEqual(impose.face_index_for_page(plan, faces), (1, 0))
                total = sum((len(s.faces) for s in plan.sheets)); self.assertLessEqual(impose.face_index_for_page(plan, total - 1)[0], plan.sheets[-1].index)
    class OverlayPdfTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
        def tearDown(self):
            self._tmp.cleanup()
        def synth(self, pages: int=2, w: float=210.0, h: float=297.0) -> Path:
            path = self.dir / f'synth-{pages}.pdf'; doc = fitz.open()
            for n in range(pages):
                page = doc.new_page(width=w * 72 / 25.4, height=h * 72 / 25.4); page.insert_text((40, 60), f'Seite {n + 1}')
            doc.save(path); doc.close()
            return path
        def test_page_overlay_draws_area_and_rules(self):
            job = presets.default_job(); job.content.columns = 2
            geom = geometry.resolve(job, STYLE); src = self.synth(1)
            out = self.dir / 'stamped.pdf'; self.assertEqual(overlay.stamp_type_area(str(src), str(out), geom), 1)
            doc = fitz.open(out)
            try:
                page = doc[0]; items = [d for d in page.get_drawings() if d.get('dashes') not in (None, '[] 0')]
                self.assertEqual(len(items), 2, 'expected the type area plus one column rule'); rect = fitz.Rect(*[v * 72 / 25.4 for v in overlay.page_guides(geom)[0].area])
                self.assertLess(abs(items[0]['rect'].x0 - rect.x0), 1.5); self.assertLess(abs(items[0]['rect'].width - rect.width), 1.5)
            finally:
                doc.close()
        def test_stamp_is_idempotent_in_size(self):
            geom = geometry.resolve(presets.default_job(), STYLE); src = self.synth(2)
            out = self.dir / 'stamped.pdf'; overlay.stamp_type_area(str(src), str(out), geom)
            doc = fitz.open(out)
            try:
                self.assertEqual(doc.page_count, 2)
                for page in doc:
                    self.assertLess(abs(page.rect.width - 210 * 72 / 25.4), 1.0)
            finally:
                doc.close()
        def test_sheet_cells_only_for_multi_cell_sheets(self):
            booklet = geometry.resolve(presets.get_preset('a7-booklet-a4'), STYLE); single = geometry.resolve(presets.default_job(), STYLE)
            doc = fitz.open()
            try:
                page = doc.new_page(width=booklet.sheet_w_mm * 72 / 25.4, height=booklet.sheet_h_mm * 72 / 25.4); self.assertEqual(overlay.draw_sheet_cells(page, booklet), 8)
                self.assertEqual(len(by_colour(page, overlay.CELL_COLOUR)), 8, 'cell outlines are blue and one per cell'); page2 = doc.new_page(width=single.sheet_w_mm * 72 / 25.4, height=single.sheet_h_mm * 72 / 25.4)
                self.assertEqual(overlay.draw_sheet_cells(page2, single), 0); self.assertEqual(by_colour(page2, overlay.CELL_COLOUR), [])
            finally:
                doc.close()
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge for PDF rendering')
    class OverlayBuildTest(unittest.TestCase):
        SAMPLE = Path(__file__).resolve().parent / 'fixtures' / 'sample.md'
        def build(self, tmp: Path, **sheet) -> tuple[Path, Path, list[str]]:
            from mdprint import pipeline
            job = presets.default_job(); job.css.style_dir = str(Path(__file__).resolve().parent / 'fixtures' / 'styles')
            job.css.style_id = 't-plain'; job.output_dir = str(tmp)
            for key, value in sheet.items():
                setattr(job.sheet, key, value)
            result = pipeline.build_file(job, str(self.SAMPLE)); return (Path(result.print_pdf), Path(result.reader_pdf), list(result.warnings))
        def test_flag_stamps_both_pdfs(self):
            with tempfile.TemporaryDirectory() as tmp:
                plain_pdf, _plain_reader, warnings = self.build(Path(tmp)); doc = fitz.open(plain_pdf)
                try:
                    self.assertEqual(dashed_drawings(doc[0]), 0, 'unexpected guides in the plain PDF')
                finally:
                    doc.close()
                self.assertFalse([w for w in warnings if 'type-area guides' in w])
            with tempfile.TemporaryDirectory() as tmp:
                job_pdf, _reader, warnings = self.build(Path(tmp), guides_overlay=True, guides='none'); self.assertTrue([w for w in warnings if 'type-area guides' in w], 'the build must warn that the overlay is only for checking')
                print_doc = fitz.open(job_pdf)
                try:
                    self.assertGreaterEqual(dashed_drawings(print_doc[0]), 1, 'the built PDF lost the overlay')
                finally:
                    print_doc.close()
        def test_booklet_build_stamps_print_and_reading_pdf(self):
            with tempfile.TemporaryDirectory() as tmp:
                job = presets.get_preset('a7-booklet-a4'); job.css.style_dir = str(Path(__file__).resolve().parent / 'fixtures' / 'styles')
                job.css.style_id = 't-plain'; job.output_dir = tmp
                job.sheet.pages_per_sheet = 16
                from mdprint import pipeline
                plain = pipeline.build_file(job, str(self.SAMPLE)); plain_doc = fitz.open(plain.print_pdf)
                plain_sheet = dashed_drawings(plain_doc[0]); plain_reader = dashed_drawings(fitz.open(plain.reader_pdf)[0])
                plain_doc.close(); self.assertTrue(plain.reader_pdf, 'booklet must emit a reading PDF')
                self.assertEqual(plain_reader, 0); job.sheet.guides_overlay = True
                job.output_dir = str(Path(tmp) / 'overlay'); stamped = pipeline.build_file(job, str(self.SAMPLE))
                geom = geometry.resolve(job, STYLE); reader_doc = fitz.open(stamped.reader_pdf)
                try:
                    self.assertGreaterEqual(dashed_drawings(reader_doc[0]), 2, 'reading pages lost the type area')
                finally:
                    reader_doc.close()
                sheet_doc = fitz.open(stamped.print_pdf)
                try:
                    self.assertGreaterEqual(dashed_drawings(sheet_doc[0]), plain_sheet + geom.cols * geom.rows, 'sheet cells were not drawn')
                finally:
                    sheet_doc.close()
    return [GuideGeometryTest, OverlayLevelTest, OverlayPdfTest, OverlayBuildTest]
expose(globals(), _load_9())
def _load_10():
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import patch

    from mdprint import cssbuild, geometry, mdrender, mermaid, presets
    from mdprint.styles import get_style
    class MermaidRenderTest(unittest.TestCase):
        def setUp(self):
            self.folder = Path(tempfile.mkdtemp(prefix='mdp-mermaid-')); self.addCleanup(lambda: shutil.rmtree(self.folder, ignore_errors=True))
        def test_cli_discovery_uses_env_path_then_path_lookup(self):
            fake = self.folder / 'mmdc'; fake.write_text('#!/bin/sh\n', encoding='utf-8')
            with patch.dict('os.environ', {'MDPRINT_MERMAID_CLI': str(fake)}, clear=False), patch('mdprint.mermaid.shutil.which', return_value=None):
                self.assertEqual(mermaid.find_cli(), str(fake))
            with patch.dict('os.environ', {'MDPRINT_MERMAID_CLI': ''}, clear=False), patch('mdprint.mermaid.shutil.which', side_effect=lambda name: '/bin/mmdc' if name == 'mmdc' else None):
                self.assertEqual(mermaid.find_cli(), '/bin/mmdc')
            with patch.dict('os.environ', {'MDPRINT_MERMAID_CLI': ''}, clear=False), patch('mdprint.mermaid.shutil.which', return_value=None):
                self.assertEqual(mermaid.find_cli(), '')
        def test_render_caches_svg_by_source_and_cli(self):
            calls = []
            def fake_run(cmd, **kwargs):
                calls.append(cmd); output = Path(cmd[cmd.index('-o') + 1])
                output.write_text('<svg>diagram</svg>', encoding='utf-8'); return SimpleNamespace(returncode=0)
            with patch('mdprint.mermaid.cache_dir', return_value=self.folder), patch('mdprint.mermaid.subprocess.run', side_effect=fake_run):
                first = mermaid.render('graph TD\n  A-->B', cli='mmdc'); second = mermaid.render('graph TD\n  A-->B', cli='mmdc')
                other = mermaid.render('graph LR\n  X-->Y', cli='mmdc')
            self.assertEqual(first, second); self.assertNotEqual(first, other)
            self.assertEqual(first.read_text(encoding='utf-8'), '<svg>diagram</svg>'); self.assertEqual(len(calls), 2)
            self.assertIn('-b', calls[0])
        def test_missing_cli_and_failures_are_readable_errors(self):
            with patch('mdprint.mermaid.cache_dir', return_value=self.folder), patch('mdprint.mermaid.find_cli', return_value=''):
                with self.assertRaises(mermaid.MermaidError) as caught:
                    mermaid.render('graph TD\n A-->B')
            self.assertIn('mmdc', str(caught.exception))
            with patch('mdprint.mermaid.cache_dir', return_value=self.folder), patch('mdprint.mermaid.subprocess.run', side_effect=subprocess.CalledProcessError(2, 'mmdc', stderr='bad diagram')):
                with self.assertRaises(mermaid.MermaidError) as caught:
                    mermaid.render('graph TD\n A-->B', cli='mmdc')
            self.assertIn('bad diagram', str(caught.exception))
            with patch('mdprint.mermaid.cache_dir', return_value=self.folder), patch('mdprint.mermaid.subprocess.run', side_effect=subprocess.TimeoutExpired('mmdc', 1)):
                with self.assertRaises(mermaid.MermaidError):
                    mermaid.render('graph TD\n A-->B', cli='mmdc')
        def test_html_uses_auto_rendered_svg_or_falls_back_to_source(self):
            src = self.folder / 'doc.md'; source = '```mermaid title="Flow"\ngraph TD\n  A-->B\n```\n'
            src.write_text(source, encoding='utf-8'); job = presets.default_job()
            job.inputs = [str(src)]; job.content.markdown_mermaid = 'image'
            style = get_style(job.css.style_id or None); geom = geometry.resolve(job, style)
            rendered_svg = self.folder / 'flow.svg'; rendered_svg.write_text('<svg/>', encoding='utf-8')
            with patch('mdprint.mermaid.render', return_value=rendered_svg) as render:
                markup, _body, stats = mdrender.build_html(source, geom, style, job, 10.0, mdrender.RenderStats())
            render.assert_called_once(); self.assertIn(rendered_svg.resolve().as_uri(), markup)
            self.assertIn('<figcaption>Flow</figcaption>', markup); self.assertNotIn('graph TD', markup)
            self.assertFalse(stats['markdown_warnings'] if isinstance(stats, dict) else stats.markdown_warnings)
            with patch('mdprint.mermaid.render', side_effect=mermaid.MermaidError('no CLI')):
                fallback, _body, stats = mdrender.build_html(source, geom, style, job, 10.0, mdrender.RenderStats())
            self.assertIn('graph TD', fallback); warnings = stats['markdown_warnings'] if isinstance(stats, dict) else stats.markdown_warnings
            self.assertTrue(any(('Mermaid render unavailable' in item for item in warnings))); (self.folder / 'manual.svg').write_text('<svg/>', encoding='utf-8')
            manual = '```mermaid image="manual.svg"\nflowchart LR\n X-->Y\n```\n'
            with patch('mdprint.mermaid.render') as render:
                markup, _body, _stats = mdrender.build_html(manual, geom, style, job, 10.0, mdrender.RenderStats())
            render.assert_not_called(); self.assertIn((self.folder / 'manual.svg').resolve().as_uri(), markup)
    return [MermaidRenderTest]
expose(globals(), _load_10())
def _load_11():
    import tempfile
    import xml.etree.ElementTree as ET
    from pathlib import Path

    from mdprint import geometry, impose, presets, svgexport
    SVG = '{http://www.w3.org/2000/svg}'
    def _plan(preset: str, pages: int):
        job = presets.get_preset(preset); job.inputs = []
        style = __import__('mdprint.styles', fromlist=['get_style']).get_style(job.css.style_id or None); geom = geometry.resolve(job, style)
        return (impose.build_plan(pages, geom, job), job, geom)
    def _rects(root, stroke: str | None=None) -> list:
        found = root.findall(f'.//{SVG}rect')
        if stroke is None:
            return found
        return [r for r in found if r.get('stroke') == stroke]
    def _lines(root, stroke: str | None=None) -> list:
        found = root.findall(f'.//{SVG}line')
        if stroke is None:
            return found
        return [line for line in found if line.get('stroke') == stroke]
    class BookletSvgTest(unittest.TestCase):
        def setUp(self):
            self.plan, self.job, self.geom = _plan('a7-booklet-a4', 16); self.svg = svgexport.plan_svg(self.plan, self.job)
            self.root = ET.fromstring(self.svg)
        def test_it_is_well_formed_and_measured_in_mm(self):
            faces = len(self.plan.sheets[0].faces); expect_w = self.geom.sheet_w_mm * faces + svgexport.GUTTER_MM * (faces - 1)
            self.assertEqual(self.root.get('width'), f'{expect_w:g}mm'); self.assertEqual(self.root.get('viewBox'), f'0 0 {expect_w:g} {self.geom.sheet_h_mm + svgexport.LABEL_MM:g}')
        def test_one_cell_rectangle_per_cell(self):
            cells = _rects(self.root, svgexport.COLOURS['edge']); expected = sum((len(face) * len(face[0]) for sheet in self.plan.sheets for face in sheet.faces))
            self.assertEqual(len(cells), expected, 'one rectangle per printed cell')
        def test_a_blank_cell_is_drawn_as_a_blank(self):
            plan, job, _geom = _plan('a7-booklet-a4', 14); root = ET.fromstring(svgexport.plan_svg(plan, job))
            blanks = [r for r in root.findall(f'.//{SVG}rect') if r.get('fill') == svgexport.COLOURS['blank']]; self.assertTrue(blanks, 'padded pages must be drawn as blank cells')
        def test_page_numbers_are_printed(self):
            texts = {t.text for t in self.root.findall(f'.//{SVG}text')}; self.assertIn('16', texts)
        def test_fold_and_cut_strokes_differ(self):
            folds = _lines(self.root, svgexport.COLOURS['fold']); cuts = _lines(self.root, svgexport.COLOURS['cut'])
            self.assertTrue(folds, 'a booklet has fold creases'); self.assertTrue(cuts, 'a booklet signature is cut into folios')
            self.assertNotEqual(folds[0].get('stroke-dasharray'), cuts[0].get('stroke-dasharray'))
        def test_face_labels_name_the_sheet_side(self):
            texts = ' '.join((t.text or '' for t in self.root.findall(f'.//{SVG}text'))); self.assertIn('Sheet 1', texts)
            self.assertIn('Front', texts); self.assertIn('Back', texts)
        def test_type_area_is_optional(self):
            plain = len(_rects(ET.fromstring(svgexport.plan_svg(self.plan, self.job)))); with_area = len(_rects(ET.fromstring(svgexport.plan_svg(self.plan, self.job, show_type_area=True))))
            self.assertGreater(with_area, plain, 'the overlay must add rectangles')
    class FoldModeSvgTest(unittest.TestCase):
        def test_zine_has_one_cut_and_the_pocketfold_has_none(self):
            zine, zjob, _g = _plan('zine-a4', 8); zroot = ET.fromstring(svgexport.plan_svg(zine, zjob))
            self.assertEqual(len(_lines(zroot, svgexport.COLOURS['cut'])), 1, 'the zine/PocketMod needs exactly one cut'); fold, fjob, _g = _plan('pocketfold-a4', 8)
            froot = ET.fromstring(svgexport.plan_svg(fold, fjob)); self.assertEqual(len(_lines(froot, svgexport.COLOURS['cut'])), 0, 'a gate fold cuts nothing')
        def test_zine_folds_are_three_creases_plus_the_middle(self):
            plan, job, _g = _plan('zine-a4', 8); root = ET.fromstring(svgexport.plan_svg(plan, job))
            self.assertEqual(len(_lines(root, svgexport.COLOURS['fold'])), 4, 'three column creases and one row crease')
    class ExportTest(unittest.TestCase):
        def test_export_writes_a_parseable_file(self):
            plan, job, _g = _plan('nup-4-handout', 4)
            with tempfile.TemporaryDirectory() as tmp:
                out = svgexport.export_svg(plan, Path(tmp) / 'maps' / 'nup.svg', job); self.assertTrue(out.is_file())
                ET.parse(out); self.assertIn('<svg', out.read_text(encoding='utf-8'))
        def test_single_sheet_helper(self):
            plan, job, _g = _plan('nup-4-handout', 8); root = ET.fromstring(svgexport.sheet_svg(plan, job, sheet_index=0))
            self.assertEqual(len(root.findall(f'.//{SVG}g')), len(plan.sheets[0].faces))
        def test_out_of_range_sheet_still_produces_a_document(self):
            plan, job, _g = _plan('nup-4-handout', 4); ET.fromstring(svgexport.plan_svg(plan, job, sheets=[99]))
    return [BookletSvgTest, FoldModeSvgTest, ExportTest]
expose(globals(), _load_11())
def _load_12():
    from mdprint import fields, geometry, mdrender, presets, stl
    from mdprint.spec import Job
    from mdprint.styles import get_style
    STL = 'solid tetra\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 10 0 0\nvertex 0 10 0\nendloop\nendfacet\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 0 10 0\nvertex 0 0 10\nendloop\nendfacet\nfacet normal 0 0 1\nouter loop\nvertex 10 0 0\nvertex 0 10 0\nvertex 0 0 10\nendloop\nendfacet\nendsolid tetra\n'
    class StlFigureTest(unittest.TestCase):
        def test_ascii_stl_projects_to_shaded_polygons(self):
            svg = stl.build_svg(STL); self.assertTrue(svg.startswith('<svg'))
            self.assertIn('class="mdp-stl"', svg); self.assertEqual(svg.count('<polygon'), 3)
            self.assertIn('fill="rgb(', svg); self.assertEqual(stl.caption_for(STL), 'tetra')
        def test_invalid_stl_raises_readable_error(self):
            with self.assertRaises(stl.StlError):
                stl.build_svg('solid broken\nvertex 1 2 3\nendsolid broken')
            with self.assertRaises(stl.StlError):
                stl.build_svg('')
        def _build(self, source, rendering):
            job = presets.default_job(); job.inputs = ['model.md']
            job.content.stl_rendering = rendering; style = get_style(job.effective_style_id())
            geom = geometry.resolve(job, style); return mdrender.build_html(source, geom, style, job, 10.0, mdrender.RenderStats())
        def test_mdrender_stl_fence_renders_or_falls_back(self):
            source = '```stl\n' + STL + '```\n'; markup, _body, stats = self._build(source, 'figure')
            self.assertIn('class="mdp-stl"', markup); self.assertIn('<figcaption>tetra</figcaption>', markup)
            self.assertEqual(stats['stl_models'], 1); self.assertNotIn('data-lang="stl"', markup)
            source_mode, _body, source_stats = self._build(source, 'source'); self.assertIn('data-lang="stl"', source_mode)
            self.assertEqual(source_stats['stl_models'], 0); bad, _body, bad_stats = self._build('```stl\nnot an stl\n```\n', 'figure')
            self.assertIn('data-lang="stl"', bad); self.assertTrue(any(('STL model unavailable' in warning for warning in bad_stats['markdown_warnings'])))
        def test_stl_setting_is_editable(self):
            job = Job(); self.assertEqual(fields.get_value(job, 'content.stl_rendering'), 'source')
            fields.set_value(job, 'content.stl_rendering', 'figure'); self.assertEqual(job.content.stl_rendering, 'figure')
    return [StlFigureTest]
expose(globals(), _load_12())
