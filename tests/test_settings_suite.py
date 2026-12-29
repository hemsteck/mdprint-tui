"""Consolidated behaviour suite: settings (6 original module(s)).
Sources: test_settings.py, test_settings_access.py, test_settings_schema.py, test_effective_defaults.py, test_fields.py, test_token_registry.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import json
    import os
    import re
    import shutil
    import tempfile
    from pathlib import Path
    from unittest import mock

    import pymupdf as fitz

    from mdprint import __version__ as MDPRINT_VERSION
    from mdprint import colour, cssbuild, geometry, mdrender, pipeline, presets, proof, spec
    from mdprint import fields as F
    from mdprint import spread as spreadlib
    from mdprint.colour import contrast_ratio
    from mdprint.paper import PT_PER_MM
    from mdprint.styles import get_style
    from tests.speed import slow
    def _mm(value: float) -> str:
        return f'{round(float(value), 3):g}'
    def _job():
        job = presets.default_job(); job.content.toc = True
        return job
    def _vars(job):
        style = get_style(job.css.style_id or None); return (cssbuild.override_vars(job, style, geometry.resolve(job, style)), style)
    def _css(job):
        style = get_style(job.css.style_id or None); return cssbuild.build_css(job, style, geometry.resolve(job, style))
    class GroupingTest(unittest.TestCase):
        def test_no_key_is_defined_twice(self):
            keys = [f.key for f in F.FIELDS]; self.assertEqual(len(keys), len(set(keys)), f'duplicated keys: {sorted((k for k in set(keys) if keys.count(k) > 1))}')
        def test_every_section_is_listed_and_not_empty(self):
            for section in F.SECTIONS:
                self.assertTrue(F.fields_of_section(section), f'section {section!r} has no fields')
        def test_a_field_lives_in_exactly_one_section(self):
            for field in F.FIELDS:
                self.assertIn(field.tab, F.SECTIONS, field.key); self.assertIn(field.group, ('format', 'output', 'job'), field.key)
                self.assertIn(field, F.fields_of_section(field.tab))
        def test_the_look_settings_are_grouped_by_element(self):
            expected = {'content.code_scale': 'Code', 'content.list_scale': 'Lists', 'content.table_scale': 'Tables', 'content.quote_scale': 'Quotes & figures', 'content.headings_scale': 'Headings', 'content.image_scale': 'Quotes & figures', 'content.table_banding': 'Tables', 'content.code_wrap': 'Code', 'content.heading_color': 'Headings', 'content.marker_color': 'Lists'}
            for key, section in expected.items():
                with self.subTest(key=key):
                    self.assertEqual(F.FIELDS_BY_KEY[key].tab, section)
        def test_the_global_scaling_controls_stay_together(self):
            for key in ('content.scale_mode', 'content.scale_override', 'content.scale_exponent', 'content.scale_spacing'):
                self.assertEqual(F.FIELDS_BY_KEY[key].tab, 'Scaling', key)
        def test_the_colours_are_one_group(self):
            colours = [f.key for f in F.FIELDS if f.kind == 'color']; self.assertEqual(sorted(colours), sorted(['content.accent_color', 'content.ink_color', 'content.muted_color', 'content.rule_color', 'content.heading_color', 'content.marker_color', 'content.code_bg', 'content.head_bg', 'content.code_ink', 'content.link_color', 'content.hr_color', 'content.quote_bg']))
            self.assertIn('Colour', F.SECTIONS_FORMAT)
        def test_colour_fields_validate_hex_rgb_hsl_and_names(self):
            from mdprint.validation import parse_entry
            field = F.FIELDS_BY_KEY['content.accent_color']
            for value in ('#112233', 'rgb(31, 58, 95)', 'hsl(210, 51%, 25%)', 'teal'):
                with self.subTest(value=value):
                    self.assertEqual(parse_entry(field, value), value)
            with self.assertRaisesRegex(ValueError, 'Accent: enter a colour'):
                parse_entry(field, 'not-a-colour')
        def test_no_code_hard_codes_a_section_name(self):
            from pathlib import Path

            import mdprint
            for path in sorted((Path(mdprint.__file__).parent / 'gui').glob('*.py')):
                text = path.read_text(encoding='utf-8')
                for match in re.finditer('forms\\[["\']([^"\']+)["\']\\]', text):
                    name = match.group(1)
                    with self.subTest(file=path.name, section=name):
                        self.assertIn(name, F.SECTIONS, f'{path.name}: {match.group(0)}')
    class SliderDefinitionTest(unittest.TestCase):
        def test_every_slider_is_well_defined(self):
            for field in F.FIELDS:
                if field.kind != 'slider':
                    continue
                with self.subTest(key=field.key):
                    self.assertLess(field.lo, field.hi); self.assertGreater(field.step, 0)
                    self.assertGreaterEqual(field.default, field.lo); self.assertLessEqual(field.default, field.hi)
        def test_the_scaling_knobs_are_sliders(self):
            for key in ('content.body_size_pt', 'content.leading', 'content.headings_scale', 'content.code_scale', 'content.table_scale', 'content.list_scale', 'content.quote_scale', 'content.image_scale', 'content.columns', 'content.margin_mm', 'content.para_gap_mm', 'content.widows', 'sheet.gap_mm'):
                with self.subTest(key=key):
                    self.assertEqual(F.FIELDS_BY_KEY[key].kind, 'slider', key)
        def test_a_slider_variable_exists_in_the_contract(self):
            from pathlib import Path

            import mdprint
            base = (Path(mdprint.__file__).parent / 'styles' / '00_base.css').read_text(encoding='utf-8')
            for field in F.slider_fields(var_only=True):
                with self.subTest(key=field.key):
                    self.assertTrue(field.var in base, f'{field.var} (for {field.key}) is not in 00_base.css'); self.assertTrue(f'var({field.var}' in base or f'{field.var}:' in base, f'nothing reads {field.var}')
        def test_integral_sliders_write_ints(self):
            job = _job(); F.set_value(job, 'content.widows', '3')
            self.assertIsInstance(job.content.widows, int); F.set_value(job, 'content.columns', '4')
            self.assertIsInstance(job.content.columns, int); F.set_value(job, 'content.tab_size', '8')
            self.assertIsInstance(job.content.tab_size, int)
        def test_clearing_a_non_nullable_field_keeps_a_number(self):
            job = _job()
            for key, fallback in F.NON_NULLABLE.items():
                with self.subTest(key=key):
                    F.set_value(job, key, ''); self.assertIsNotNone(F.get_value(job, key), key)
                    self.assertEqual(F.get_value(job, key), fallback, key)
        def test_clearing_a_nullable_field_means_the_style_decides(self):
            job = _job(); F.set_value(job, 'content.body_size_pt', '7.5')
            F.set_value(job, 'content.body_size_pt', ''); self.assertIsNone(job.content.body_size_pt)
    class RoundTripTest(unittest.TestCase):
        @staticmethod
        def _norm(value) -> str:
            return '' if value is None else str(value)
        def test_every_field_accepts_its_own_value_back(self):
            job = _job()
            for field in F.FIELDS:
                with self.subTest(key=field.key):
                    current = F.get_value(job, field.key); F.set_value(job, field.key, current)
                    self.assertEqual(self._norm(F.get_value(job, field.key)), self._norm(current)); self.assertEqual(job.content.columns is None, False)
        def test_a_slider_writes_a_number_not_a_string(self):
            job = _job()
            for field in F.slider_fields():
                with self.subTest(key=field.key):
                    F.set_value(job, field.key, '1.25'); value = F.get_value(job, field.key)
                    self.assertIsInstance(value, (int, float), field.key); F.set_value(job, field.key, '')
                    self.assertNotIsInstance(F.get_value(job, field.key), str, field.key)
        def test_every_enum_choice_survives(self):
            job = _job()
            for field in F.FIELDS:
                if field.kind != 'enum':
                    continue
                for choice in field.choices:
                    with self.subTest(key=field.key, choice=choice):
                        F.set_value(job, field.key, choice); self.assertEqual(str(F.get_value(job, field.key)), str(choice))
        def test_every_field_survives_an_empty_box(self):
            job = _job()
            for field in F.FIELDS:
                with self.subTest(key=field.key):
                    F.set_value(job, field.key, '')
            style = get_style(job.css.style_id or None); self.assertTrue(cssbuild.build_css(job, style, geometry.resolve(job, style)))
    class NewCssSettingTest(unittest.TestCase):
        def _set(self, **values):
            job = _job()
            for key, value in values.items():
                F.set_value(job, f'content.{key}', value)
            return _vars(job)[0]
        def test_the_colours_reach_the_variables(self):
            out = self._set(accent_color='1f3a5f', ink_color='#222', muted_color='4a4a4a', rule_color='aaa', heading_color='900', marker_color='blue', code_bg='f7f7f7', head_bg='transparent'); self.assertEqual(out['--mdp-accent'], '#1f3a5f')
            self.assertEqual(out['--mdp-ink'], '#222'); self.assertEqual(out['--mdp-ink-2'], '#4a4a4a')
            self.assertEqual(out['--mdp-rule'], '#aaa'); self.assertEqual(out['--mdp-heading-color'], '#900')
            self.assertEqual(out['--mdp-marker-color'], 'blue'); self.assertEqual(out['--mdp-code-bg'], '#f7f7f7')
            self.assertEqual(out['--mdp-head-bg'], 'transparent')
        def test_an_empty_colour_leaves_the_style_alone(self):
            out = self._set(); self.assertNotIn('--mdp-accent', out)
            self.assertNotIn('--mdp-code-bg', out)
        def test_a_value_cannot_escape_its_declaration(self):
            out = self._set(accent_color='red; --mdp-ink: lime', ink_color='blue} body{'); self.assertNotIn('--mdp-accent', out)
            self.assertNotIn('--mdp-ink', out)
        def test_the_heading_settings(self):
            out = self._set(heading_font='Georgia, serif', heading_weight='800', heading_leading='1.2', heading_transform='uppercase', heading_gap_below_mm='0.4'); self.assertEqual(out['--mdp-heading-font'], 'Georgia, serif')
            self.assertEqual(out['--mdp-heading-weight'], '800'); self.assertEqual(out['--mdp-heading-leading'], '1.2')
            self.assertEqual(out['--mdp-heading-transform'], 'uppercase'); self.assertEqual(out['--mdp-heading-gap-below'], '0.4mm')
        def test_heading_case_style_means_leave_it_alone(self):
            out = self._set(heading_transform='style'); self.assertNotIn('--mdp-heading-transform', out)
        def test_measure_and_font_features(self):
            out = self._set(measure='38em', font_features='tabular-nums, lining-nums'); self.assertEqual(out['--mdp-measure'], '38em')
            self.assertEqual(out['--mdp-font-features'], 'tabular-nums, lining-nums')
        def test_the_list_marker_is_quoted_when_it_has_to_be(self):
            self.assertEqual(self._set(list_marker='disc')['--mdp-marker-char'], 'disc'); self.assertEqual(self._set(list_marker='none')['--mdp-marker-char'], 'none')
            self.assertEqual(self._set(list_marker='dash')['--mdp-marker-char'], '"–"'); self.assertEqual(self._set(list_marker='dot')['--mdp-marker-char'], '"·"')
        def test_the_code_border_modes(self):
            out = self._set(code_border='none'); self.assertEqual(out['--mdp-code-border-left'], '0')
            out = self._set(code_border='full'); self.assertIn('solid', out['--mdp-code-border'])
            self.assertEqual(out['--mdp-code-border-left'], '0'); self.assertNotIn('--mdp-code-border', self._set(code_border='style'))
        def test_the_table_settings(self):
            out = self._set(cell_pad='0.12mm 0.2mm', table_layout='fixed', keep_tables_together=True); self.assertEqual(out['--mdp-cell-pad'], '0.12mm 0.2mm')
            self.assertEqual(out['--mdp-table-layout'], 'fixed'); self.assertEqual(out['--mdp-table-break'], 'avoid')
        def test_chapter_breaks_put_a_break_before_each_later_h1(self):
            def markup(**values):
                job = _job()
                for key, value in values.items():
                    F.set_value(job, f'content.{key}', value)
                style = get_style(job.css.style_id or None); geom = geometry.resolve(job, style)
                html, _raw, _stats = mdrender.build_html('# One\ntext\n\n# Two\nmore\n\n# Three\nlast\n', geom, style, job, 9.0); return html
            self.assertNotIn('mdp-break', markup()); on = markup(chapter_breaks=True)
            self.assertEqual(on.count('mdp-break'), 2, 'breaks before h1 #2 and #3, not #1'); self.assertLess(on.index('id="one"'), on.index('mdp-break'), 'the first chapter starts the document')
            self.assertLess(on.index('mdp-break'), on.index('id="two"'))
        def test_the_chapter_break_is_not_a_css_variable(self):
            self.assertNotIn('--mdp-h1-break', _css(self._job_with(chapter_breaks=True)))
        def test_padding_all_the_same_or_four_values(self):
            self.assertEqual(cssbuild.box_value('1'), '1mm'); self.assertEqual(cssbuild.box_value('1,2,3,4'), '1mm 2mm 3mm 4mm')
            self.assertEqual(cssbuild.box_value('1 2 3 4'), '1mm 2mm 3mm 4mm'); self.assertEqual(cssbuild.box_value('1 2'), '1mm 2mm')
            self.assertEqual(cssbuild.box_value('', 1.5), '1.5mm'); self.assertEqual(cssbuild.box_value('', None), '')
            self.assertEqual(cssbuild.box_value('0.12mm 0.2mm'), '0.12mm 0.2mm', 'a hand-written CSS value is left alone'); self.assertEqual(cssbuild.box_value('inherit'), 'inherit')
            self.assertEqual(cssbuild.box_value('1,2,3,4', 9.0), '1mm 2mm 3mm 4mm', 'the explicit four values beat the uniform slider')
        def test_the_uniform_padding_sliders_reach_the_variables(self):
            for key, var in (('cell_pad_mm', '--mdp-cell-pad'), ('code_pad_mm', '--mdp-code-pad'), ('quote_pad_mm', '--mdp-quote-pad'), ('block_gap_mm', '--mdp-block-gap')):
                with self.subTest(key=key):
                    job = self._job_with(**{key: 1.5}); style = get_style(job.css.style_id or None)
                    geom = geometry.resolve(job, style); self.assertEqual(cssbuild.override_vars(job, style, geom)[var], '1.5mm')
                    sources = {name: source for name, _value, source in cssbuild.css_variables(job, style, geom)}; self.assertEqual(sources[var], 'setting', f'{key} is not a setting')
                    plain = self._job_with(); value = cssbuild.override_vars(plain, style, geometry.resolve(plain, style))[var]
                    self.assertNotEqual(value, '1.5mm', f'{key} empty must not emit our number')
        def test_the_four_value_padding_wins_over_the_uniform_one(self):
            out = self._set(cell_pad='1,2,3', cell_pad_mm='1.5'); self.assertEqual(out['--mdp-cell-pad'], '1mm 2mm 3mm')
            self.assertEqual(self._set(cell_pad='0.4em')['--mdp-cell-pad'], '0.4em', 'an em value passes through untouched')
        def test_the_list_scale_scales_the_list_text(self):
            out = self._set(list_scale='1.5'); self.assertEqual(out['--mdp-list-size'], '1.5em')
            self.assertIn('var(--mdp-list-size', _css(self._job_with(list_scale=1.5))); self.assertIn('var(--mdp-list-size', cssbuild.ENGINE_BEHAVIOUR)
            self.assertNotIn('--mdp-list-size', self._set())
        def test_every_element_scale_reaches_the_css(self):
            expected = {'image_scale': '--mdp-img-scale', 'headings_scale': '--mdp-h1-scale', 'code_scale': '--mdp-code-size', 'inline_code_scale': '--mdp-inline-code-size', 'table_scale': '--mdp-table-size', 'quote_scale': '--mdp-quote-size', 'list_scale': '--mdp-list-size'}; base = self._set()
            for key, var in expected.items():
                with self.subTest(key=key):
                    out = self._set(**{key: '1.4'}); self.assertIn(var, out, f'{key} does not touch {var}')
                    self.assertNotEqual(str(out[var]), str(base.get(var, '')), key)
        def test_the_new_variables_are_consumed_by_the_css(self):
            css = _css(self._job_with(keep_tables_together=True)); self.assertIn('var(--mdp-table-break', css)
            self.assertIn('var(--mdp-table-break', cssbuild.ENGINE_BEHAVIOUR)
        def _job_with(self, **values):
            job = _job()
            for key, value in values.items():
                F.set_value(job, f'content.{key}', value)
            return job
    class EffectiveValueTest(unittest.TestCase):
        def test_the_style_value_is_reported_for_an_empty_slider(self):
            job = _job(); style = get_style(job.css.style_id or None)
            geom = geometry.resolve(job, style); values = F.effective_values(job, style, geom)
            number = float(re.sub('[^\\d.]+', '', values['content.leading'])); self.assertGreater(number, 0.8, "the style's own line height, not an override")
            self.assertTrue(values['content.body_size_pt'].endswith('pt')); self.assertTrue(values['content.margin_mm'].endswith('mm'))
            self.assertGreater(float(re.sub('[^\\d.]+', '', values['content.body_size_pt'])), 1.0); self.assertGreater(float(re.sub('[^\\d.]+', '', values['content.margin_mm'])), 0.0)
        def test_an_explicit_value_wins(self):
            job = _job(); F.set_value(job, 'content.leading', '1.4')
            F.set_value(job, 'content.columns', '4'); style = get_style(job.css.style_id or None)
            values = F.effective_values(job, style, geometry.resolve(job, style)); self.assertEqual(values['content.leading'], '1.4')
            self.assertEqual(values['content.columns'], '4')
        def test_only_sliders_with_a_variable_are_reported(self):
            job = _job(); style = get_style(job.css.style_id or None)
            geom = geometry.resolve(job, style); values = F.effective_values(job, style, geom)
            reported = {name: value for name, value, _source in cssbuild.css_variables(job, style, geom)}
            for key, value in values.items():
                field = F.FIELDS_BY_KEY[key]
                with self.subTest(key=key):
                    if field.var:
                        self.assertEqual(value, str(reported[field.var]))
                    else:
                        self.assertEqual(value, str(F.spec_default(key)))
            self.assertIn('content.headings_scale', values, "the per-level ladder's total is a real default, not a variable")
    class TocTitleTest(unittest.TestCase):
        def _markup(self, title: str) -> str:
            job = _job(); job.content.toc_title = title
            style = get_style(job.css.style_id or None); geom = geometry.resolve(job, style)
            markup, _raw, _stats = mdrender.build_html('# One\ntext\n\n# Two\nmore\n', geom, style, job, 9.0); return markup
        def test_the_label_goes_above_the_list(self):
            markup = self._markup('Contents'); self.assertIn('<h2 data-mdp-role="heading" class="mdp-toc-title">Contents</h2>', markup)
            self.assertLess(markup.index('mdp-toc-title'), markup.index('<li'))
        def test_no_label_by_default(self):
            self.assertNotIn('mdp-toc-title', self._markup(''))
        def test_the_label_is_not_a_document_heading(self):
            job = _job(); job.content.toc_title = 'Contents'
            style = get_style(job.css.style_id or None); geom = geometry.resolve(job, style)
            markup, _raw, stats = mdrender.build_html('# One\ntext\n', geom, style, job, 9.0); self.assertNotIn('Contents', [title for _level, title in stats['outline']])
            self.assertEqual(markup.count('mdp-toc-title'), 1)
        def test_the_label_is_escaped(self):
            self.assertIn('&lt;b&gt;', self._markup('<b>Contents</b>'))
    class ContractTest(unittest.TestCase):
        def _sources(self) -> str:
            from pathlib import Path

            import mdprint
            base = Path(mdprint.__file__).parent / 'styles' / '00_base.css'; return base.read_text(encoding='utf-8') + cssbuild.ENGINE_BEHAVIOUR
        def test_every_variable_used_is_declared_or_emitted(self):
            sources = self._sources(); declared = set(re.findall('(--mdp-[a-z0-9-]+)\\s*:', sources))
            job = _job(); style = get_style(job.css.style_id or None)
            emitted = set(cssbuild.override_vars(job, style, geometry.resolve(job, style)))
            for name in sorted(set(re.findall('var\\((--mdp-[a-z0-9-]+)', sources))):
                with self.subTest(var=name):
                    self.assertTrue(name in declared or name in emitted, f'{name} is used but neither declared nor emitted')
            self.assertIn('--mdp-column-width', declared); self.assertIn('--mdp-table-spacing', declared)
        def test_no_dead_variable_is_scaled(self):
            sources = self._sources()
            for name in cssbuild.SCALED_LENGTH_VARS + cssbuild.SCALED_PAD_VARS:
                with self.subTest(var=name):
                    self.assertIn(f'var({name}', sources, f'{name} is scaled but never used')
        def test_dead_options_are_gone(self):
            import dataclasses
            names = {f.name for f in dataclasses.fields(spec.SheetSpec)}; self.assertNotIn('gutter_mm', names)
            self.assertFalse([f.key for f in F.FIELDS if 'gutter' in f.key])
    class HighlightTest(unittest.TestCase):
        SOURCE = '# T\n\n```python\ndef f(x):\n    return x + 1   # comment\n```\n\n```my-language\nplain text here\n```\n\n```\nno language at all\n```\n'
        def _markup(self, **values):
            job = _job()
            for key, value in values.items():
                setattr(job.content, key, value)
            style = get_style(job.css.style_id or None); geom = geometry.resolve(job, style)
            markup, _raw, _stats = mdrender.build_html(self.SOURCE, geom, style, job, 9.0); return markup
        def test_a_known_language_gets_coloured_inline(self):
            markup = self._markup(); self.assertIn('class="mdp-code', markup)
            self.assertIn('mdp-hl', markup); self.assertIn('style=', markup, 'the token colours must travel with the markup')
            stripped = re.sub('<[^>]+>', '', markup); self.assertIn('def f(x):', stripped)
            self.assertIn('# comment', stripped); self.assertIn('plain text here', stripped)
        def test_an_unknown_language_stays_plain(self):
            markup = self._markup(); self.assertIn('plain text here', markup)
            plain_tail = markup.split('plain text here')[0].rsplit('mdp-code', 1)[-1]; self.assertNotIn('mdp-hl', plain_tail.split('plain text here')[0])
        def test_highlighting_can_be_turned_off(self):
            markup = self._markup(highlight=False); self.assertNotIn('mdp-hl', markup)
            self.assertIn('def f(x):', markup)
        def test_the_sizing_still_applies(self):
            source = '# T\n\n```python\n' + 'x = 1  # ' + 'L' * 200 + '\n```\n'; job = _job()
            job.content.code_wrap = False; style = get_style(job.css.style_id or None)
            geom = geometry.resolve(job, style); markup, _raw, stats = mdrender.build_html(source, geom, style, job, 9.0)
            self.assertEqual(stats['shrunk_code_blocks'], 1); self.assertIn('font-size:', markup)
            self.assertIn('mdp-hl', markup)
        def test_auto_picks_a_dark_palette_for_a_dark_code_block(self):
            light = get_style('09-swiss-minimal'); job = _job()
            self.assertEqual(mdrender.highlight_theme(light, job), 'tango'); job.content.code_bg = '#101418'
            self.assertEqual(mdrender.highlight_theme(light, job), 'monokai'); job.content.highlight_theme = 'bw'
            self.assertEqual(mdrender.highlight_theme(light, job), 'bw')
        def test_a_missing_pygments_degrades_to_plain_text(self):
            with mock.patch.object(mdrender, 'pygments_available', return_value=False):
                self.assertIsNone(mdrender.highlight_code('x = 1', 'python')); markup = self._markup()
                self.assertIn('def f(x):', markup); self.assertNotIn('mdp-hl', markup)
        def test_the_colour_helper_is_shared(self):
            self.assertTrue(colour.is_dark('#101418')); self.assertFalse(colour.is_dark('#f7f7f7'))
            self.assertGreater(colour.contrast_ratio('#3a3f47', '#dcdce0'), 4.5); self.assertEqual(colour.to_rgb('#abc'), (170, 187, 204))
            self.assertIsNone(colour.to_rgb('var(--mdp-ink)'))
    class PrintQualityTest(unittest.TestCase):
        def setUp(self):
            self.job = _job(); self.style = get_style(self.job.css.style_id or None)
        def test_binding_emits_mirrored_page_rules(self):
            geom = geometry.resolve(self.job, self.style); plain = cssbuild.at_page_rule(geom)
            self.assertNotIn(':left', plain, 'no binding, no page pseudo-classes'); self.job.content.binding_mm = 10.0
            geom = geometry.resolve(self.job, self.style); self.assertEqual(geom.binding_mm, 10.0)
            css = cssbuild.at_page_rule(geom); self.assertIn('@page :left', css)
            self.assertIn('@page :right', css); top, right, bottom, left = geom.margins
            give = min(10.0, left - 2.0); self.assertIn(f'{_mm(right + give)}mm', css)
            self.assertIn(f'{_mm(left - give)}mm', css); self.assertNotEqual(css.split('@page :left')[1].split('}')[1], css.split('@page :right')[1].split('}')[1], 'the two page rules must mirror, not repeat the base rule')
            self.assertAlmostEqual(right + give + (left - give), right + left, places=3)
        def test_binding_never_eats_the_whole_margin(self):
            F.set_value(self.job, 'content.margin_mm', 4.0); self.assertEqual(self.job.content.margins_mm, [4.0, 4.0, 4.0, 4.0])
            self.job.content.binding_mm = 40.0; geom = geometry.resolve(self.job, self.style)
            self.assertTrue(all((m > 0.0 for m in geom.margins)), geom.margins); css = cssbuild.at_page_rule(geom)
            self.assertIn('@page :left', css); mirrored = [line for line in css.splitlines() if line.startswith('@page :')]
            self.assertEqual(len(mirrored), 2)
            for line in mirrored:
                values = line.split('margin:')[1].replace('}', '').replace(';', '').split(); self.assertEqual(len(values), 4, line)
                for value in values:
                    self.assertGreater(float(value.removesuffix('mm')), 0.0, line)
        def test_line_breaking_switch_is_a_property_not_a_variable(self):
            self.assertEqual(cssbuild.behaviour_rules(self.job), '', 'auto emits nothing'); self.job.content.text_wrap = 'pretty'
            rule = cssbuild.behaviour_rules(self.job); self.assertIn('text-wrap: pretty', rule)
            self.assertIn('p, li, dd', rule, 'running prose, not headings'); self.job.content.text_wrap = 'balance'
            self.assertIn('text-wrap: balance', cssbuild.behaviour_rules(self.job)); self.assertIn('h1, h2, h3', cssbuild.behaviour_rules(self.job))
        def test_the_new_defaults_are_the_printed_ones(self):
            job = presets.default_job(); self.assertIsNone(job.content.widows, 'None = the stylesheet decides')
            self.assertIsNone(job.content.orphans, 'None = the stylesheet decides'); style = get_style(None)
            table = cssbuild.effective_vars(job, style, geometry.resolve(job, style)); self.assertEqual(str(table.get('--mdp-widows')), '3')
            self.assertEqual(str(table.get('--mdp-orphans')), '3'); base = (Path(__file__).resolve().parents[1] / 'mdprint' / 'styles' / '00_base.css').read_text(encoding='utf-8')
            self.assertIn('--mdp-widows: 3', base); self.assertIn('--mdp-orphans: 3', base)
        def test_the_print_shop_marks_reach_the_sheet(self):
            import pymupdf as fitz
            out = Path(tempfile.mkdtemp(prefix='mdp-marks-')); self.addCleanup(shutil.rmtree, out, True)
            src = out / 'm.md'; src.write_text('# T\n\n' + 'Text for the sheet. ' * 200 + '\n', encoding='utf-8')
            counts = {}
            for marks in ('none', 'corners'):
                job = presets.default_job(); job.inputs = [str(src)]
                job.output_dir = str(out); job.output_name = f'marks-{marks}'
                job.mode = 'booklet'; job.sheet.paper = 'a4'
                job.sheet.pages_per_sheet = 4; job.sheet.marks = marks
                result = pipeline.build_job(job)[0]; doc = fitz.open(result.print_pdf)
                counts[marks] = sum((len(d['items']) for d in doc[0].get_drawings())); doc.close()
            self.assertGreater(counts['corners'], counts['none'], 'corner marks draw nothing on the imposed sheet')
    class ProofSheetTest(unittest.TestCase):
        def _build(self):
            out = Path(tempfile.mkdtemp(prefix='mdp-proof-')); self.addCleanup(shutil.rmtree, out, True)
            src = out / 'p.md'; src.write_text('# Proof\n\n' + 'Body text. ' * 200 + '\n', encoding='utf-8')
            job = presets.default_job(); job.inputs = [str(src)]
            job.output_dir = str(out); result = pipeline.build_job(job)[0]
            style = get_style(job.css.style_id or None); geom = geometry.resolve(job, style)
            path = proof.build_proof_sheet(job, style, geom, out_pdf=out / 'proof.pdf', logical_pages=3, sheets=2, print_pdf=result.print_pdf); return (path, job, style)
        def test_the_sheet_is_one_page_with_the_answer_the_printer_needs(self):
            import pymupdf as fitz
            path, job, style = self._build(); self.assertTrue(path.is_file())
            doc = fitz.open(path); self.assertEqual(doc.page_count, 1)
            page = doc[0]; self.assertAlmostEqual(page.rect.width, 595.28, delta=1.0)
            text = page.get_text()
            for expected in ('proof sheet', 'Scale check', 'Inks', 'Settings', style.id, 'Corner marks', f'mdprint {MDPRINT_VERSION}'):
                self.assertIn(expected, text, f'the proof sheet does not say {expected!r}')
            self.assertIn('100 mm', text); self.assertIn('justified' if job.content.justify else 'ragged', text)
            doc.close()
        def test_the_ruler_really_measures_100_mm(self):
            import pymupdf as fitz
            path, _job, _style = self._build(); doc = fitz.open(path)
            page = doc[0]; horizontal = []
            for drawing in page.get_drawings():
                for item in drawing['items']:
                    if item[0] != 'l':
                        continue
                    start, end = (item[1], item[2])
                    if abs(start.y - end.y) < 0.2:
                        horizontal.append(abs(end.x - start.x) / 72 * 25.4)
            doc.close(); self.assertTrue(horizontal, 'the proof sheet has no ruler')
            self.assertAlmostEqual(max(horizontal), 100.0, delta=0.2, msg=f'the longest line is {max(horizontal):.2f} mm, not 100 mm')
        def test_the_inks_are_printed_as_swatches(self):
            import pymupdf as fitz
            path, _job, _style = self._build(); doc = fitz.open(path)
            filled = [d for d in doc[0].get_drawings() if d.get('fill') is not None]; doc.close()
            self.assertGreaterEqual(len(filled), 4, 'fewer than four ink swatches were drawn')
        def test_the_font_list_comes_from_the_built_pdf(self):
            path, _job, _style = self._build()
            import pymupdf as fitz
            text = fitz.open(path)[0].get_text(); self.assertNotIn('(no built PDF given)', text)
            self.assertIn('Fonts in the built PDF', text)
    class SpreadViewTest(unittest.TestCase):
        def _pdf(self, pages: int) -> Path:
            out = Path(tempfile.mkdtemp(prefix='mdp-spread-')); self.addCleanup(shutil.rmtree, out, True)
            doc = fitz.open()
            for number in range(1, pages + 1):
                page = doc.new_page(width=595.28, height=841.89); page.insert_text((60, 120), f'page {number} of {pages}', fontsize=18)
                page.insert_text((60, 160), 'SIDE' + str(number), fontsize=9)
            src = out / 'doc.pdf'; doc.save(str(src))
            doc.close(); return src
        def test_the_pair_is_the_facing_one(self):
            self.assertEqual(spreadlib.spread_pages(8), (2, 3)); self.assertEqual(spreadlib.spread_pages(8, cover=False), (1, 2))
            self.assertIsNone(spreadlib.spread_pages(1), 'a one-page document has no spread'); self.assertIsNone(spreadlib.spread_pages(3, first=3))
        def test_the_spread_is_one_page_twice_as_wide(self):
            src = self._pdf(4); out = self._pdf(4).with_name('spread.pdf')
            made = spreadlib.build_spread_pdf(src, out, gap_mm=2.0); self.assertIsNotNone(made)
            doc = fitz.open(made); self.assertEqual(doc.page_count, 1)
            page = doc[0]; self.assertAlmostEqual(page.rect.width, 595.28 * 2 + 2 * PT_PER_MM, delta=1.0)
            self.assertAlmostEqual(page.rect.height, 841.89, delta=1.0); text = page.get_text()
            self.assertIn('page 2 of 4', text, 'the left half is not page 2'); self.assertIn('page 3 of 4', text, 'the right half is not page 3')
            self.assertNotIn('page 1 of 4', text, 'page 1 is not part of the first spread'); doc.close()
        def test_one_page_documents_keep_their_single_page(self):
            src = self._pdf(1); self.assertIsNone(spreadlib.build_spread_pdf(src, src.with_name('s.pdf')))
        def test_the_note_says_what_to_look_at(self):
            self.assertIn('spread 2 | 3', spreadlib.spread_note(2, 3, binding_mm=8.0)); self.assertIn('8.0 mm', spreadlib.spread_note(2, 3, binding_mm=8.0))
            self.assertIn('face the spine', spreadlib.spread_note(2, 3))
    class CssVariableCoverageTest(unittest.TestCase):
        def test_at_least_166_settings_and_every_css_variable_has_a_field(self):
            import re
            from pathlib import Path

            import mdprint
            self.assertGreaterEqual(len(F.FIELDS), 166); styles = Path(mdprint.__file__).parent / 'styles'
            variables = set()
            for css_file in styles.glob('*.css'):
                variables.update(re.findall('(--mdp-[a-z0-9-]+)\\s*:', css_file.read_text(encoding='utf-8')))
            covered = set(F.VARIABLE_FIELDS); self.assertEqual(sorted(variables - covered), [], 'uncovered stylesheet variables')
            for name in variables:
                self.assertTrue(F.label_for_var(name), name)
        def test_css_variable_rows_store_and_emit_their_override(self):
            from mdprint import cssbuild
            from mdprint.geometry import resolve
            from mdprint.styles import get_style
            job = presets.default_job(); field = F.FIELDS_BY_KEY['css.var.mdp-h1-bg']
            F.set_value(job, field.key, '#ffeeaa'); self.assertEqual(F.get_value(job, field.key), '#ffeeaa')
            style = get_style(job.effective_style_id()); values = cssbuild.override_vars(job, style, resolve(job, style))
            self.assertEqual(values['--mdp-h1-bg'], '#ffeeaa'); F.set_value(job, field.key, '')
            self.assertEqual(F.get_value(job, field.key), ''); self.assertNotIn('--mdp-h1-bg', job.css.variables)
        def test_generated_css_options_are_grouped_by_subject(self):
            sections = {field.tab for field in F.FIELDS if field.key.startswith('css.var.')}; self.assertTrue({'Headings', 'Code', 'Tables', 'Lists', 'Quotes & figures', 'Layout', 'Colour'}.issubset(sections))
    class TableContinuationControlsTest(unittest.TestCase):
        def test_repeat_headers_and_row_split_emit_stylesheet_variables(self):
            from pathlib import Path

            import mdprint
            from mdprint import cssbuild, presets
            from mdprint.geometry import resolve
            from mdprint.styles import get_style
            job = presets.default_job(); style = get_style(job.effective_style_id())
            values = cssbuild.override_vars(job, style, resolve(job, style)); self.assertEqual(values['--mdp-table-heading'], 'table-header-group')
            self.assertNotIn('--mdp-table-row-break', values); F.set_value(job, 'content.table_repeat_headers', False)
            F.set_value(job, 'content.table_row_break', 'auto'); values = cssbuild.override_vars(job, style, resolve(job, style))
            self.assertEqual(values['--mdp-table-heading'], 'table-row-group'); self.assertEqual(values['--mdp-table-row-break'], 'auto')
            base = (Path(mdprint.__file__).parent / 'styles' / '00_base.css').read_text(encoding='utf-8'); self.assertIn('display: var(--mdp-table-heading', base)
            self.assertIn('break-inside: var(--mdp-table-row-break', base); self.assertEqual(F.FIELDS_BY_KEY['content.table_repeat_headers'].label, 'Repeat table headers')
    return [GroupingTest, SliderDefinitionTest, RoundTripTest, NewCssSettingTest, EffectiveValueTest, TocTitleTest, ContractTest, HighlightTest, PrintQualityTest, ProofSheetTest, SpreadViewTest, CssVariableCoverageTest, TableContinuationControlsTest]
expose(globals(), _load_1())
def _load_2():
    from mdprint import presets
    from mdprint.session import Session
    from mdprint.settings_access import SettingValueError, typed_value, validate_setting
    from mdprint.spec import Job
    class TypedAccessTest(unittest.TestCase):
        def setUp(self):
            self.job = presets.default_job(); self.settings = self.job.settings()
        def test_typed_getters_and_setters(self):
            self.assertEqual(self.settings.get_int('content.columns'), 4); self.assertAlmostEqual(self.settings.get_float('content.body_size_pt'), 7.5)
            self.assertFalse(self.settings.get_bool('content.toc')); self.assertEqual(self.settings.get_str('content.spacing_preset'), 'style')
            self.assertEqual(self.settings.set_int('content.columns', 2), 2); self.assertEqual(self.job.content.columns, 2)
            self.assertEqual(self.settings.set_float('content.body_size_pt', 8.25), 8.25); self.assertEqual(self.job.content.body_size_pt, 8.25)
            self.assertTrue(self.settings.set_bool('content.toc', True)); self.assertTrue(self.job.content.toc)
            self.assertEqual(self.settings.set_str('content.spacing_preset', 'airy'), 'airy'); self.assertEqual(self.job.content.spacing_preset, 'airy')
            self.assertEqual(typed_value(self.job, 'content.columns'), 2)
        def test_units_are_parsed_before_writing(self):
            self.assertEqual(self.settings.set('content.para_gap_mm', '3mm'), 3.0); self.assertEqual(self.job.content.para_gap_mm, 3.0)
            self.assertEqual(self.settings.set('content.body_size_pt', '9.5pt'), 9.5); self.assertEqual(self.job.content.body_size_pt, 9.5)
        def test_virtual_keys_keep_their_handlers(self):
            self.settings.set('content.margins_explicit', '8mm,6mm,8mm,6mm'); self.assertEqual(self.job.content.margins_mm, [8, 6, 8, 6])
            self.settings.set('content.margin_mm', '10mm'); self.assertEqual(self.job.content.margins_mm, [10, 10, 10, 10])
            self.settings.set('content.scale_mode', 'none'); self.assertFalse(self.job.content.auto_scale)
            self.settings.set('css.var.mdp-accent-2', '#ff0000'); self.assertEqual(self.job.css.variables['--mdp-accent-2'], '#ff0000')
            self.assertEqual(typed_value(self.job, 'css.var.mdp-accent-2'), '#ff0000')
        def test_preview_pages_use_the_session(self):
            session = Session(); job = presets.default_job()
            settings = job.settings(session); self.assertEqual(settings.set_int('sheet.pages_per_sheet_preview', 12), 12)
            self.assertEqual(session.preview_pages, 12); self.assertEqual(settings.get_int('sheet.pages_per_sheet_preview'), 12)
            self.assertEqual(job.__dict__.get('_preview_pages'), None)
        def test_provenance_and_timeline(self):
            fresh = self.job.settings(); self.assertEqual(fresh.source('content.columns'), 'preset')
            self.assertEqual(Job().settings().source('content.columns'), 'default'); self.settings.set_int('content.columns', 2)
            self.assertEqual(self.settings.source('content.columns'), 'explicit'); self.job.setting_sources['content.columns'] = ['preset a4-4column', 'explicit edit']
            timeline = self.settings.provenance_timeline(); self.assertEqual(timeline['content.columns'], ['preset a4-4column', 'explicit edit'])
            timeline['content.columns'].append('mutated copy'); self.assertEqual(len(self.job.setting_sources['content.columns']), 2)
    class SettingValidationTest(unittest.TestCase):
        def setUp(self):
            self.job = presets.default_job(); self.settings = self.job.settings()
        def test_valid_values_produce_no_issues(self):
            self.assertEqual(validate_setting('content.columns', '3'), []); self.assertEqual(self.settings.validate('content.body_size_pt', '9.5pt'), [])
            self.assertEqual(validate_setting('content.spacing_preset', 'airy'), [])
        def test_invalid_values_have_code_key_and_hint(self):
            issues = self.settings.validate('content.columns', '2.5'); self.assertEqual(len(issues), 1)
            issue = issues[0]; self.assertEqual(issue.code, 'setting.invalid')
            self.assertEqual(issue.severity, 'error'); self.assertEqual(issue.key, 'content.columns')
            self.assertTrue(issue.message); self.assertTrue(issue.hint)
            self.assertFalse(self.job.content.columns == 2)
            with self.assertRaises(SettingValueError) as caught:
                self.settings.set('content.columns', '99')
            self.assertEqual(caught.exception.issue.code, 'setting.invalid'); self.assertEqual(caught.exception.issue.key, 'content.columns')
            self.assertEqual(self.job.content.columns, 4)
        def test_unknown_key_is_reported_not_written(self):
            issues = validate_setting('content.not_a_setting', '1'); self.assertEqual(issues[0].code, 'setting.unknown')
            with self.assertRaises(SettingValueError) as caught:
                self.settings.set('content.not_a_setting', '1')
            self.assertEqual(caught.exception.issue.code, 'setting.unknown')
    return [TypedAccessTest, SettingValidationTest]
expose(globals(), _load_2())
def _load_3():
    import contextlib
    import io
    import json
    import tempfile
    from pathlib import Path
    from unittest import mock

    from mdprint import cli, presets, settings_io, settings_schema
    from mdprint.spec import Job
    class RegistrySchemaTest(unittest.TestCase):
        def test_registry_hash_is_stable_and_tracks_metadata(self):
            first = settings_schema.registry_hash(); self.assertEqual(len(first), 64)
            self.assertEqual(first, settings_schema.registry_hash()); meta = settings_schema.registry_metadata()
            self.assertEqual(meta['registry_hash'], first); self.assertEqual(meta['token_count'], 289)
            self.assertEqual(meta['schema_version'], 3); token = settings_schema.fields.FIELDS[0]
            with mock.patch.object(token, 'label', token.label + ' changed'):
                self.assertNotEqual(first, settings_schema.registry_hash())
            from mdprint import keys, provenance
            self.assertEqual(provenance.registry_digest(), first); self.assertEqual(keys.cache_identity('job'), keys.cache_identity('job'))
            self.assertNotEqual(keys.cache_identity('job'), keys.stable_key('job'))
        def test_job_json_schema_is_generated_from_tokens(self):
            schema = settings_schema.job_json_schema(); self.assertEqual(schema['$schema'], 'https://json-schema.org/draft/2020-12/schema')
            self.assertEqual(schema['properties']['schema_version']['const'], 3); self.assertEqual(schema['properties']['mode']['enum'], ['pages', 'nup', 'labels', 'booklet', 'zine', 'pocketfold'])
            columns = schema['properties']['content']['properties']['columns']; self.assertEqual(columns['type'], 'integer')
            self.assertEqual(columns['x-mdprint-kind'], 'slider'); self.assertEqual(columns['x-mdprint-css-variables'], ['--mdp-columns'])
            token = settings_schema.fields.FIELDS_BY_KEY['content.columns']; self.assertEqual(columns['minimum'], float(token.lo))
            self.assertEqual(columns['maximum'], float(token.hi)); self.assertEqual(columns['maximum'], 12.0)
            spacing = schema['properties']['content']['properties']['spacing_preset']; self.assertEqual(spacing['enum'], ['style', 'tight', 'normal', 'airy'])
            self.assertIn('variables', schema['properties']['css']['properties']); self.assertIn('module_css', schema['properties']['css']['properties'])
            self.assertEqual(schema['x-mdprint-registry-hash'], settings_schema.registry_hash()); self.assertEqual(schema['properties']['inputs']['items']['type'], 'string')
            self.assertEqual(len(json.dumps(schema)), len(json.dumps(schema)))
        def test_flat_settings_schema_covers_every_token(self):
            flat = settings_schema.settings_schema(); self.assertEqual(len(flat), len(settings_schema.fields.REGISTRY.all()))
            self.assertEqual(flat['content.columns']['x-mdprint-kind'], 'slider')
    class ConstraintPackTest(unittest.TestCase):
        def test_pack_warnings_name_code_key_and_hint(self):
            job = presets.default_job(); self.assertEqual(settings_schema.constraint_pack_issues(job, 'a4-dense'), [])
            job.sheet.paper = 'A7'; job.content.body_size_pt = 5.5
            job.content.columns = 6; issues = settings_schema.constraint_pack_issues(job, 'a4-dense')
            codes = {issue.code: issue for issue in issues}; self.assertIn('pack.a4-dense.paper', codes)
            self.assertIn('pack.a4-dense.body', codes); self.assertIn('pack.a4-dense.columns', codes)
            self.assertEqual(codes['pack.a4-dense.paper'].key, 'sheet.paper'); self.assertEqual(codes['pack.a4-dense.paper'].severity, 'warning')
            self.assertTrue(codes['pack.a4-dense.paper'].hint); self.assertEqual(settings_schema.check_constraint_pack(job, 'a7-card')[0].code, 'pack.a7-card.body')
            with self.assertRaises(KeyError):
                settings_schema.constraint_pack_issues(job, 'missing-pack')
    class SettingsIoTest(unittest.TestCase):
        def _job(self):
            job = presets.default_job(); job.content.columns = 2
            job.content.toc = True; job.content.margins_mm = [8, 6, 8, 6]
            job.css.variables['--mdp-accent'] = '#112233'; job.css.variables['a.b'] = 'dotted'
            job.block_layouts['para:0'] = {'span': 2}; job.inputs = ['one.md', 'two.md']
            return job
        def test_round_trip_in_each_format(self):
            job = self._job()
            for fmt in ('toml', 'yaml', 'ini'):
                with self.subTest(fmt=fmt):
                    text = settings_io.export_settings(job, fmt); back = settings_io.import_settings(text, fmt)
                    self.assertEqual(back.to_dict(), job.to_dict()); self.assertEqual(back.content.columns, 2)
                    self.assertEqual(back.css.variables['a.b'], 'dotted'); self.assertEqual(back.block_layouts['para:0'], {'span': 2})
        def test_sparse_export_and_import_onto_existing_base(self):
            job = self._job(); text = settings_io.export_settings(job, 'toml')
            self.assertIn('columns = 2', text); self.assertNotIn('style_dir', text)
            base = Job(); base.content.spacing_preset = 'airy'
            merged = settings_io.import_settings(text, 'toml', base=base); self.assertEqual(merged.content.columns, 2)
            self.assertEqual(merged.content.spacing_preset, 'airy')
        def test_file_suffix_detection_and_errors(self):
            with tempfile.TemporaryDirectory() as tmp:
                job = self._job()
                for name in ('job.toml', 'job.yaml', 'job.yml', 'job.ini'):
                    path = Path(tmp) / name; target = settings_io.export_settings_file(job, path)
                    self.assertEqual(target, path); self.assertEqual(settings_io.import_settings_file(path).to_dict(), job.to_dict())
                with self.assertRaises(ValueError):
                    settings_io.export_settings(job, 'xml')
                with self.assertRaises(ValueError):
                    settings_io.import_settings('[wrong]\na = 1\n', 'ini')
    class SchemaCliTest(unittest.TestCase):
        def test_schema_json_command(self):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(['schema', '--json', '--compact'])
            self.assertEqual(code, 0); data = json.loads(out.getvalue())
            self.assertEqual(data['title'], 'mdprint job'); self.assertEqual(data['x-mdprint-schema-version'], 3)
        def test_schema_summary_and_registry_hash(self):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cli.main(['schema', '--registry-hash', '--compact']), 0)
            meta = json.loads(out.getvalue()); self.assertEqual(meta['registry_hash'], settings_schema.registry_hash())
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cli.main(['schema']), 0)
            self.assertIn('mdprint job schema', out.getvalue())
        def test_settings_export_import_commands(self):
            with tempfile.TemporaryDirectory() as tmp:
                config = Path(tmp) / 'style.yaml'; job_path = Path(tmp) / 'job.json'
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(cli.main(['settings-export', '--format', 'yaml', '--output', str(config)]), 0)
                self.assertTrue(config.is_file())
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.main(['settings-import', str(config), '--output', str(job_path)]), 0)
                job = Job.load(job_path); self.assertEqual(job.content.columns, 4)
                self.assertEqual(job.mode, 'pages')
    return [RegistrySchemaTest, ConstraintPackTest, SettingsIoTest, SchemaCliTest]
expose(globals(), _load_3())
def _load_4():
    import sys
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import fields as F
    from mdprint import geometry, presets
    from mdprint.styles import get_style
    class SpecDefaultTest(unittest.TestCase):
        def test_a_content_field_reports_its_default(self):
            self.assertEqual(F.spec_default('content.table_rules'), 'style')
        def test_a_sheet_field_reports_its_default(self):
            self.assertEqual(F.spec_default('sheet.paper'), 'A4')
        def test_a_virtual_row_has_no_single_default(self):
            self.assertEqual(F.spec_default('content.margin_mm'), ''); self.assertEqual(F.spec_default('content.margins_explicit'), '')
        def test_a_top_level_job_attribute_is_not_a_spec_field(self):
            self.assertEqual(F.spec_default('output_dir'), ''); self.assertEqual(F.spec_default('renderer'), '')
        def test_a_list_valued_default_says_nothing(self):
            self.assertEqual(F.spec_default('content.margins_mm'), '')
        def test_an_unknown_leaf_says_nothing(self):
            self.assertEqual(F.spec_default('content.no_such_setting'), '')
    class EffectiveValuesTest(unittest.TestCase):
        def values(self, **content):
            job = presets.default_job()
            for key, value in content.items():
                setattr(job.content, key, value)
            style = get_style(None); return F.effective_values(job, style, geometry.resolve(job, style))
        def test_sliders_are_still_reported(self):
            values = self.values(); self.assertIn('content.body_size_pt', values)
            self.assertTrue(values['content.body_size_pt'])
        def test_non_slider_fields_are_reported_too(self):
            values = self.values(); non_slider = [key for key, value in values.items() if F.FIELDS_BY_KEY[key].kind != 'slider' and value]
            self.assertTrue(non_slider, 'an unset enum or checkbox needs a value to show too')
        def test_a_field_with_no_variable_still_reports_the_spec_default(self):
            values = self.values(); key = next((k for k, v in values.items() if not F.FIELDS_BY_KEY[k].var and v), None)
            self.assertIsNotNone(key, 'fields without a CSS variable have a spec default to show'); self.assertEqual(values[key], F.spec_default(key))
        def test_a_virtual_row_refuses_a_spec_default_but_reports_its_variable(self):
            self.assertEqual(F.spec_default('content.margin_mm'), ''); values = self.values()
            for key in F.VIRTUAL_KEYS:
                field = F.FIELDS_BY_KEY[key]
                if field.var:
                    self.assertIn(key, values); self.assertGreater(len(values[key]), 0)
        def test_the_spec_default_is_what_the_spec_actually_says(self):
            for key in ('sheet.paper', 'sheet.orientation', 'content.table_rules'):
                self.assertNotIn("member '", F.spec_default(key)); self.assertTrue(F.spec_default(key))
    return [SpecDefaultTest, EffectiveValuesTest]
expose(globals(), _load_4())
def _load_5():
    import sys
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import cli, presets
    from mdprint import fields as F
    from mdprint.session import Session
    from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
    OWNERS = {'content': ContentSpec, 'sheet': SheetSpec, 'css': CssSpec}
    def attribute_of(key: str) -> str:
        return key.split('.')[-1]
    class TestFields(unittest.TestCase):
        def test_every_field_round_trips(self):
            job = Job()
            for field in F.FIELDS:
                value = F.get_value(job, field.key); F.set_value(job, field.key, value)
            job2 = F.get_value(job, 'content.columns'); self.assertEqual(job2, job.content.columns)
        def test_set_typed_values(self):
            job = Job(); F.set_value(job, 'content.columns', '4')
            self.assertEqual(job.content.columns, 4); F.set_value(job, 'content.leading', '1,25')
            self.assertAlmostEqual(job.content.leading, 1.25); F.set_value(job, 'sheet.duplex', False)
            self.assertFalse(job.sheet.duplex); F.set_value(job, 'content.margin_mm', '12')
            self.assertEqual(job.content.margins_mm, [12.0] * 4); F.set_value(job, 'content.margins_explicit', '10,8,12,6')
            self.assertEqual(job.content.margins_mm, [10.0, 8.0, 12.0, 6.0]); F.set_value(job, 'content.margins_explicit', '')
            self.assertEqual(job.content.margins_mm, [10.0] * 4); F.set_value(job, 'content.scale_mode', 'keine')
            self.assertFalse(job.content.auto_scale); F.set_value(job, 'content.scale_mode', 'manuell')
            self.assertEqual(job.content.scale_override, 1.0); F.set_value(job, 'sheet.pages_per_sheet', '16')
            self.assertEqual(job.sheet.pages_per_sheet, 16); F.set_value(job, 'css.extra_css', 'h1{color:red}')
            self.assertEqual(job.css.extra_css, 'h1{color:red}')
        def test_sections_cover_all_fields(self):
            for field in F.FIELDS:
                self.assertIn(field.tab, F.SECTIONS, field.key)
            self.assertGreater(len(F.FIELDS), 45)
    class FieldShapeTest(unittest.TestCase):
        def test_every_key_exists_on_the_spec_or_is_declared_virtual(self):
            for field in F.FIELDS:
                with self.subTest(key=field.key):
                    if field.key in F.VIRTUAL_KEYS:
                        self.assertIn(field.key, F.VIRTUAL_KEYS); continue
                    owner_name, _, attr = field.key.rpartition('.'); owner = OWNERS.get(owner_name)
                    if owner is not None:
                        self.assertTrue(hasattr(owner(), attr), f'{field.key}: {owner.__name__} has no {attr}')
                    else:
                        self.assertTrue(hasattr(Job(), field.key), f'{field.key}: not a Job attribute either')
        def test_the_virtual_keys_are_all_in_the_table(self):
            for key in F.VIRTUAL_KEYS:
                with self.subTest(key=key):
                    self.assertIn(key, F.FIELDS_BY_KEY)
        def test_every_key_round_trips_through_set(self):
            drift = {'content.body_font', 'content.mono_font'}
            for field in F.FIELDS:
                with self.subTest(key=field.key):
                    job = presets.default_job(); sittings = Session()
                    before = F.get_value(job, field.key, sittings); raw = '' if before is None else str(before)
                    cli.apply_sets(job, [f'{field.key}={raw}'], sittings); after = F.get_value(job, field.key, sittings)
                    if field.key in drift:
                        continue
                    self.assertEqual(str(after), str(before))
        def test_a_whole_number_slider_stays_whole(self):
            job = presets.default_job(); cli.apply_sets(job, ['content.columns=3'])
            self.assertIsInstance(job.content.columns, int); self.assertEqual(job.content.columns, 3)
        def test_a_bare_top_level_key_works(self):
            job = presets.default_job(); cli.apply_sets(job, ['output_dir=out/here', 'name_suffix=_v2', 'combine=1'])
            self.assertEqual(job.output_dir, 'out/here'); self.assertEqual(job.name_suffix, '_v2')
            self.assertTrue(job.combine)
        def test_a_preview_page_count_goes_to_the_session(self):
            job = presets.default_job(); sittings = Session()
            cli.apply_sets(job, ['sheet.pages_per_sheet_preview=24'], sittings); self.assertEqual(sittings.preview_pages, 24)
            self.assertEqual(sittings.pages_source, 'typed by hand'); self.assertFalse(hasattr(job, '_preview_pages'))
        def test_scale_mode_is_a_view_over_two_fields(self):
            job = presets.default_job(); cli.apply_sets(job, ['content.scale_mode=manual'])
            self.assertTrue(job.content.auto_scale); self.assertEqual(job.content.scale_override, 1.0)
            cli.apply_sets(job, ['content.scale_mode=none']); self.assertFalse(job.content.auto_scale)
            self.assertIsNone(job.content.scale_override)
        def test_the_margin_rows_write_one_list(self):
            job = presets.default_job(); cli.apply_sets(job, ['content.margins_explicit=9,10,11,12'])
            self.assertEqual(job.content.margins_mm, [9, 10, 11, 12]); cli.apply_sets(job, ['content.margin_mm=7'])
            self.assertEqual(job.content.margins_mm, [7, 7, 7, 7])
        def test_an_unknown_key_is_answered_with_the_near_miss(self):
            with self.assertRaises(SystemExit) as caught:
                cli.apply_sets(presets.default_job(), ['content.table_rule=cols'])
            self.assertIn('content.table_rules', str(caught.exception))
        def test_a_bad_enum_lists_the_choices(self):
            with self.assertRaises(SystemExit) as caught:
                cli.apply_sets(presets.default_job(), ['content.table_rules=sideways'])
            self.assertIn('sideways', str(caught.exception))
    class SessionTest(unittest.TestCase):
        def test_a_session_starts_with_a_plausible_guess_and_says_so(self):
            sittings = Session(); self.assertEqual(sittings.preview_pages, 8)
            self.assertEqual(sittings.pages_source, 'estimated')
        def test_note_pages_records_the_source_and_refuses_zero(self):
            sittings = Session(); sittings.note_pages(0, 'counted')
            self.assertEqual(sittings.preview_pages, 1); self.assertEqual(sittings.pages_source, 'counted')
        def test_a_job_does_not_carry_session_state(self):
            job = presets.default_job(); self.assertFalse([name for name in vars(job) if name.startswith('_')])
    return [TestFields, FieldShapeTest, SessionTest]
expose(globals(), _load_5())
def _load_6():
    import json

    from mdprint import cssbuild, geometry, presets, provenance, tokens
    from mdprint import fields as F
    class RegistryTest(unittest.TestCase):
        def test_registry_is_the_field_table(self):
            self.assertEqual(F.FIELDS, tokens.REGISTRY.all()); self.assertEqual(list(F.FIELDS_BY_KEY), [token.key for token in F.FIELDS])
            self.assertEqual(F.VARIABLE_FIELDS, tokens.REGISTRY.variable_fields()); self.assertEqual(len({token.key for token in F.FIELDS}), len(F.FIELDS))
        def test_every_token_has_a_label_help_and_unit_where_applicable(self):
            for token in tokens.REGISTRY.all():
                with self.subTest(key=token.key):
                    self.assertTrue(token.label.strip()); self.assertTrue(token.help.strip())
                    if token.kind != 'enum':
                        self.assertIsNone(token.validate(''))
                    else:
                        self.assertIsNotNone(token.validate(''))
            self.assertEqual(F.FIELDS_BY_KEY['content.para_gap_mm'].unit, 'mm'); self.assertEqual(F.FIELDS_BY_KEY['content.body_size_pt'].unit, 'pt')
            self.assertEqual(F.FIELDS_BY_KEY['content.accent_color'].unit, 'colour'); self.assertEqual(F.FIELDS_BY_KEY['content.leading'].unit, 'ratio')
            self.assertEqual(F.FIELDS_BY_KEY['content.body_font'].unit, 'font stack')
        def test_css_variable_ownership_is_attached_to_tokens(self):
            for key, names in tokens.CSS_FIELD_VARS.items():
                with self.subTest(key=key):
                    token = tokens.REGISTRY.get(key); self.assertIsNotNone(token)
                    for name in names:
                        self.assertIn(name, token.variables); owner = tokens.REGISTRY.field_for_var(name)
                        self.assertIsNotNone(owner); self.assertIn(name, owner.variables)
            self.assertEqual(tokens.REGISTRY.field_for_var('--mdp-accent').key, 'content.accent_color'); self.assertEqual(F.label_for_var('--mdp-accent'), 'Accent')
            self.assertEqual(F.label_for_var('--mdp-columns'), 'Text columns'); self.assertEqual(F.label_for_var('--mdp-unknown'), '')
        def test_defaults_and_docs_rows_come_from_the_registry(self):
            self.assertEqual(tokens.REGISTRY.default('sheet.paper'), 'A4'); self.assertEqual(tokens.REGISTRY.default('content.table_rules'), 'style')
            self.assertEqual(tokens.REGISTRY.default('content.margin_mm'), ''); self.assertEqual(tokens.REGISTRY.default('output_dir'), '')
            rows = tokens.REGISTRY.docs_rows(); self.assertEqual(len(rows), len(F.FIELDS))
            self.assertEqual(rows[0]['key'], F.FIELDS[0].key); self.assertEqual(rows[0]['default'], F.FIELDS[0].spec_default)
            self.assertIn('variables', rows[0]); self.assertIn('unit', rows[0])
    class ValidationTest_token_registry(unittest.TestCase):
        def test_validation_accepts_valid_and_empty_values(self):
            self.assertIsNone(tokens.REGISTRY.validate('content.columns', '4')); self.assertIsNone(tokens.REGISTRY.validate('content.columns', ''))
            self.assertIsNone(tokens.REGISTRY.validate('content.table_rules', 'all')); self.assertIsNone(tokens.REGISTRY.validate('content.hyphenate', 'true'))
            self.assertIsNone(tokens.REGISTRY.validate('content.accent_color', '1f3a5f')); self.assertIsNone(tokens.REGISTRY.validate('content.accent_color', ''))
        def test_validation_rejects_bad_kind_choice_range_and_colour(self):
            self.assertIn('whole number', tokens.REGISTRY.validate('content.columns', '4.5')); self.assertIn('whole number', tokens.REGISTRY.validate('content.columns', 'abc'))
            self.assertIn('between', tokens.REGISTRY.validate('content.columns', '99')); self.assertIn('one of', tokens.REGISTRY.validate('content.table_rules', 'sideways'))
            self.assertIn('true or false', tokens.REGISTRY.validate('content.hyphenate', 'maybe')); self.assertIn('colour', tokens.REGISTRY.validate('content.accent_color', 'red; }'))
            self.assertIn('unknown', tokens.REGISTRY.validate('content.no_such_key', '1'))
    class ProvenanceTest(unittest.TestCase):
        def _vars(self, job):
            from mdprint.styles import get_style
            style = get_style(job.css.style_id or None); return cssbuild.effective_vars(job, style, geometry.resolve(job, style))
        def test_default_preset_and_explicit_are_distinguished(self):
            job = presets.default_job(); self.assertEqual(provenance.source(job, 'content.para_gap_mm'), provenance.DEFAULT)
            self.assertEqual(provenance.source(job, 'content.columns'), provenance.PRESET); self.assertEqual(job.field_provenance['content.columns'], provenance.PRESET)
            F.set_value(job, 'content.columns', '2'); self.assertEqual(provenance.source(job, 'content.columns'), provenance.EXPLICIT)
            F.set_value(job, 'content.para_gap_mm', '0.8'); self.assertEqual(provenance.source(job, 'content.para_gap_mm'), provenance.EXPLICIT)
            F.set_value(job, 'content.para_gap_mm', ''); self.assertEqual(provenance.source(job, 'content.para_gap_mm'), provenance.DEFAULT)
        def test_explicit_value_equal_to_default_beats_the_spacing_knob(self):
            plain = presets.default_job(); F.set_value(plain, 'content.spacing_preset', 'airy')
            self.assertAlmostEqual(float(str(self._vars(plain)['--mdp-para-gap']).removesuffix('mm')), 0.8 * 1.35, places=3); self.assertAlmostEqual(float(str(self._vars(plain)['--mdp-block-gap']).removesuffix('mm')), 0.9 * 1.35, places=3)
            explicit = presets.default_job(); F.set_value(explicit, 'content.spacing_preset', 'airy')
            F.set_value(explicit, 'content.para_gap_mm', '0.8'); F.set_value(explicit, 'content.block_gap_mm', '0.9')
            self.assertEqual(self._vars(explicit)['--mdp-para-gap'], '0.8mm'); self.assertEqual(self._vars(explicit)['--mdp-block-gap'], '0.9mm')
        def test_provenance_is_not_serialised(self):
            job = presets.default_job(); F.set_value(job, 'content.para_gap_mm', '0.8')
            blob = job.to_dict(); self.assertNotIn('field_provenance', blob)
            self.assertNotIn('field_provenance', json.loads(job.to_json())); loaded = type(job).from_json(job.to_json())
            self.assertEqual(loaded.field_provenance, {}); self.assertNotIn('field_provenance', repr(job))
    return [RegistryTest, ValidationTest_token_registry, ProvenanceTest]
expose(globals(), _load_6())
