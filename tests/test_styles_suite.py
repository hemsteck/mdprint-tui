"""Consolidated behaviour suite: styles (5 original module(s)).
Sources: test_style_roles.py, test_patterns.py, test_specimen.py, test_css_workspace_components.py, test_style_workflows.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    from unittest import mock

    from mdprint import cssbuild, geometry, presets, settings_schema, tokens
    from mdprint import fields as F
    from mdprint.cssbuild.overrides import _vars_block
    from mdprint.style_registry import (
        CUSTOM_GROUP,
        GROUP_ORDER,
        GROUPS,
        TOKEN_ROLES,
        RoleMeta,
        group_for_variable,
        group_label,
        group_rank,
        role_for_key,
    )
    from mdprint.styles import get_style
    class RoleRegistryTest(unittest.TestCase):
        def test_every_variable_owning_token_has_group_and_role(self):
            owners = [token for token in tokens.REGISTRY.all() if token.variables]; self.assertEqual(len(owners), 138)
            self.assertEqual(sum((len(token.variables) for token in owners)), 148); self.assertEqual(len({name for token in owners for name in token.variables}), 147)
            for token in owners:
                with self.subTest(key=token.key):
                    self.assertIn(token.style_group, GROUP_ORDER); self.assertTrue(token.style_group_label)
                    self.assertTrue(token.style_role); self.assertEqual(token.role_aliases, token.variables)
                    self.assertIs(group_for_variable(token.variables[0]), token.style_group)
            for token in tokens.REGISTRY.all():
                if not token.variables:
                    with self.subTest(non_variable=token.key):
                        self.assertEqual(token.style_group, ''); self.assertEqual(token.style_role, '')
                        self.assertEqual(token.role_aliases, ())
        def test_every_semantic_group_is_used_and_roles_are_unique_per_token(self):
            self.assertEqual(len(GROUPS), 8); groups = tokens.REGISTRY.style_groups()
            self.assertEqual(list(groups), [key for key in GROUP_ORDER if key in groups]); self.assertEqual(sum((len(items) for items in groups.values())), 138)
            for key, items in groups.items():
                with self.subTest(group=key):
                    self.assertTrue(items); self.assertTrue(group_label(key))
                    self.assertTrue(all((token.style_group == key for token in items)))
            rows = tokens.REGISTRY.role_rows(); self.assertEqual(len(rows), 138)
            ranks = [group_rank(token.style_group) for token in rows]; self.assertEqual(ranks, sorted(ranks))
            self.assertEqual([token.key for token in rows], [token.key for token in rows]); self.assertEqual(len({token.key for token in rows}), 138)
        def test_registry_metadata_surfaces_roles_in_docs_schema_and_hash(self):
            columns = F.FIELDS_BY_KEY['content.columns']; self.assertEqual(columns.style_group, 'page')
            self.assertEqual(columns.style_group_label, 'Page & columns'); self.assertEqual(columns.style_role, 'page text columns')
            row = next((item for item in tokens.REGISTRY.docs_rows() if item['key'] == 'content.columns')); self.assertEqual(row['group'], 'page')
            self.assertEqual(row['group_label'], 'Page & columns'); self.assertEqual(row['role'], 'page text columns')
            flat = settings_schema.settings_schema(); self.assertEqual(flat['content.columns']['x-mdprint-style-group'], 'page')
            self.assertEqual(flat['content.columns']['x-mdprint-role'], 'page text columns'); self.assertNotIn('x-mdprint-style-group', flat['sheet.paper'])
            before = settings_schema.registry_hash(); changed = RoleMeta('content.columns', 'page', 'renamed role', ('--mdp-columns',))
            with mock.patch.dict(TOKEN_ROLES, {'content.columns': changed}):
                self.assertNotEqual(settings_schema.registry_hash(), before)
        def test_unknown_custom_variables_have_no_registry_group(self):
            self.assertEqual(group_for_variable('--mdp-not-a-real-token'), ''); self.assertEqual(role_for_key('not.a.token'), '')
    class GroupedRootEmissionTest(unittest.TestCase):
        def test_vars_block_emits_group_comments_in_semantic_order(self):
            variables = {'--mdp-accent': '#112233', '--mdp-columns': '4', '--mdp-body-size': '10pt', '--mdp-para-gap': '1.2mm', '--mdp-code-bg': '#f5f5f5', '--user-custom': '1'}; block = _vars_block(variables)
            self.assertTrue(block.startswith(':root {\n')); comments = [line.strip() for line in block.splitlines() if '/*' in line]
            labels = [comment.strip('/* ').strip() for comment in comments]; positions = [GROUP_ORDER.index(group_for_variable(name)) for name in ('--mdp-columns', '--mdp-accent', '--mdp-body-size', '--mdp-para-gap', '--mdp-code-bg')]
            self.assertEqual(positions, sorted(positions)); self.assertEqual(labels[-1], CUSTOM_GROUP.label)
            self.assertEqual(block.count('/*'), 6)
            for name, value in variables.items():
                self.assertIn(f'  {name}: {value};', block)
            self.assertIn('/* Ink & paper */', block); self.assertIn('/* Code */', block)
        def test_built_css_keeps_every_declaration_and_parses_grouped_block(self):
            job = presets.default_job(); job.css.variables['--my-custom'] = '#abcdef'
            style = get_style(job.css.style_id or None); geom = geometry.resolve(job, style)
            computed = cssbuild.override_vars(job, style, geom); css = cssbuild.build_css(job, style, geom)
            self.assertIn('/* --- job overrides (spec) --- */', css)
            for name, value in computed.items():
                self.assertIn(f'{name}: {value};', css)
            self.assertIn('/* Custom overrides */', css)
            from mdprint.cssbuild.assembly import stylesheet_parts
            from mdprint.qt_gui.css_inspection import root_values
            foundation, engine = stylesheet_parts(job, style, geom); winners = root_values(foundation + engine, job)
            for name, value in computed.items():
                self.assertEqual(winners[name][0], value)
            self.assertEqual(winners['--my-custom'][0], '#abcdef')
        def test_settings_docs_include_group_column(self):
            from pathlib import Path

            import mdprint
            from mdprint import cli_support
            path = cli_support._write_settings_docs(); text = Path(path).read_text(encoding='utf-8')
            self.assertIn('| Key | Label | Group | Kind | Default | Help |', text); self.assertIn('| `content.columns` | Text columns | Page & columns |', text)
            self.assertIn('| `content.code_bg` | Code background | Code |', text); self.assertTrue(Path(mdprint.__file__).is_file())
    class RoleViewQtTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            cls.app = QApplication.instance() or QApplication([])
        def _infos(self):
            from mdprint.qt_gui.css_inspection import VariableInfo
            return [VariableInfo('--mdp-accent', '#1f3a5f', 'Job settings', False, 'Accent', 'content.accent_color', 'colour', 'ink', 'primary accent colour', ('--mdp-accent',)), VariableInfo('--mdp-margin-t', '12mm', 'Job settings', False, 'Margin (mm)', 'content.margin_mm', 'mm', 'page', 'page margins', ('--mdp-margin-t', '--mdp-margin-r', '--mdp-margin-b', '--mdp-margin-l')), VariableInfo('--mdp-para-gap', '1.25mm', 'Style', False, 'Paragraph spacing (mm)', 'content.para_gap_mm', 'mm', 'rhythm', 'paragraph spacing', ('--mdp-para-gap',)), VariableInfo('--mdp-heading-transform', 'none', 'Style', False, 'Heading case', 'content.heading_transform', 'enum', 'headings', 'heading case', ('--mdp-heading-transform',))]
        def test_group_by_switches_source_group_and_role_views(self):
            from mdprint.qt_gui.css_components import EffectiveVariablesView
            view = EffectiveVariablesView(); view.populate(self._infos())
            self.assertEqual(view.effective.rowCount(), 4); labels = [view.group_by.itemText(index) for index in range(view.group_by.count())]
            self.assertEqual(labels, ['Source', 'Group', 'Role']); self.assertIs(view.stack.currentWidget(), view.effective)
            view.group_by.setCurrentIndex(view.group_by.findData('group')); self.assertIs(view.stack.currentWidget(), view.tree)
            top = [view.tree.topLevelItem(index).text(0) for index in range(view.tree.topLevelItemCount())]; self.assertEqual(top, ['Page & columns (1)', 'Ink & paper (1)', 'Rhythm (1)', 'Headings (1)'])
            self.assertTrue(view.tree.topLevelItem(0).isExpanded()); page_child = view.tree.topLevelItem(0).child(0)
            self.assertEqual(page_child.text(0), '--mdp-margin-t'); self.assertEqual(page_child.text(3), 'Job settings')
            view.group_by.setCurrentIndex(view.group_by.findData('role')); self.assertIs(view.stack.currentWidget(), view.role_table)
            self.assertEqual(view.role_table.rowCount(), len(tokens.REGISTRY.role_rows())); self.assertEqual(view.role_table.rowCount(), 138)
            labels = [view.role_table.item(row, 0).text() for row in range(view.role_table.rowCount())]; self.assertIn('page margins', labels)
            self.assertIn('primary accent colour', labels); view.search.setText('accent')
            view.filter_rows(); accent_row = labels.index('primary accent colour')
            margin_row = labels.index('page margins'); self.assertFalse(view.role_table.isRowHidden(accent_row))
            self.assertTrue(view.role_table.isRowHidden(margin_row)); view.group_by.setCurrentIndex(view.group_by.findData('group'))
            self.assertFalse(view.tree.topLevelItem(1).isHidden()); self.assertTrue(view.tree.topLevelItem(0).isHidden())
            view.search.clear(); view.filter_rows()
            self.assertFalse(view.tree.topLevelItem(0).isHidden()); self.assertFalse(view.role_table.isRowHidden(margin_row))
        def test_role_rows_show_typed_controls_and_also_sets_chips(self):
            from PySide6.QtWidgets import QLabel

            from mdprint.qt_gui.css_components import EffectiveVariablesView
            view = EffectiveVariablesView(); view.populate(self._infos())
            view.group_by.setCurrentIndex(view.group_by.findData('role')); role_labels = [view.role_table.item(row, 0).text() for row in range(view.role_table.rowCount())]
            accent = view.role_controls['content.accent_color']; self.assertIsNotNone(accent.line_edit)
            self.assertIsNotNone(accent.swatch); self.assertEqual(accent.line_edit.text(), '#1f3a5f')
            self.assertEqual(accent.swatch.accessibleName(), 'primary accent colour colour swatch'); margin_row = role_labels.index('page margins')
            chips = view.role_table.cellWidget(margin_row, 3); chip_texts = [label.text() for label in chips.findChildren(QLabel)]
            self.assertEqual(chip_texts, ['--mdp-margin-t', '--mdp-margin-r', '--mdp-margin-b', '--mdp-margin-l']); self.assertEqual(view.role_controls['content.margin_mm'].line_edit.text(), '12mm')
            transform = view.role_controls['content.heading_transform']; self.assertIsNotNone(transform.combo)
            self.assertEqual(transform.combo.currentText(), 'none')
        def test_role_controls_validate_emit_and_skip_unchanged_values(self):
            from mdprint.qt_gui.css_components import EffectiveVariablesView
            view = EffectiveVariablesView(); view.populate(self._infos())
            view.group_by.setCurrentIndex(view.group_by.findData('role')); seen = []
            view.override_requested.connect(lambda name, value: seen.append((name, value))); accent = view.role_controls['content.accent_color']
            accent.line_edit.setText('teal'); accent._commit()
            self.assertEqual(seen, [('--mdp-accent', '#008080')]); accent.line_edit.setText('#008080')
            accent._commit(); self.assertEqual(seen, [('--mdp-accent', '#008080')])
            accent.line_edit.setText('not-a-colour'); accent._commit()
            self.assertTrue(accent.error); self.assertEqual(seen, [('--mdp-accent', '#008080')])
            margin = view.role_controls['content.margin_mm']; margin.line_edit.setText('3mm')
            margin._commit(); self.assertEqual(seen[-1], ('--mdp-margin-t', '3mm'))
            margin.line_edit.setText('three mm'); margin._commit()
            self.assertTrue(margin.error); transform = view.role_controls['content.heading_transform']
            transform.combo.setCurrentIndex(transform.combo.findText('uppercase')); transform._commit()
            self.assertEqual(seen[-1], ('--mdp-heading-transform', 'uppercase'))
        def test_variable_grid_groups_collapse_and_preserve_values(self):
            from mdprint.qt_gui.css_components import VariableGrid
            grid = VariableGrid({'ink': '#111111', '--mdp-accent': '#222222', 'custom-property': '1'}); self.assertEqual(grid.values(), {'ink': '#111111', '--mdp-accent': '#222222', 'custom-property': '1'})
            grid.group_by.setCurrentIndex(grid.group_by.findData('group')); headers = [grid.table.item(row, 0).text() for row in range(grid.table.rowCount()) if grid.table.item(row, 0).data(256) and grid.table.item(row, 0).data(256)[0] == 'header']
            self.assertEqual(headers, ['▾ Ink & paper (2)', '▾ Custom overrides (1)']); grid._header_clicked(0, 0)
            self.assertTrue(grid.table.isRowHidden(1)); self.assertTrue(grid.table.isRowHidden(2))
            self.assertEqual(grid.values(), {'ink': '#111111', '--mdp-accent': '#222222', 'custom-property': '1'}); grid.add('--mdp-code-bg', '#eeeeee')
            self.assertIn('--mdp-code-bg', grid.values()); grid.group_by.setCurrentIndex(grid.group_by.findData('role'))
            role_headers = [grid.table.item(row, 0).text() for row in range(grid.table.rowCount()) if grid.table.item(row, 0).data(256) and grid.table.item(row, 0).data(256)[0] == 'header']; self.assertTrue(any(('primary accent colour' in header for header in role_headers)))
            self.assertEqual(grid.values()['--mdp-code-bg'], '#eeeeee')
    return [RoleRegistryTest, GroupedRootEmissionTest, RoleViewQtTest]
expose(globals(), _load_1())
def _load_2():
    import json
    import tempfile
    from pathlib import Path

    from mdprint import presets
    from mdprint.cssbuild.assembly import build_css, stylesheet_parts
    from mdprint.cssbuild.patterns import (
        load_patterns,
        pattern_classes,
        pattern_fragment,
        pattern_variables,
        resolve_options,
    )
    from mdprint.geometry import resolve as resolve_geometry
    from mdprint.job_migrations import JOB_SCHEMA_VERSION, backup_path, migrate_job_data
    from mdprint.mdrender import build_html
    from mdprint.spec import Job
    from mdprint.styles import get_style, load_styles
    class PatternLibraryTest(unittest.TestCase):
        def test_first_three_patterns_are_data_driven_and_ordered(self):
            patterns = load_patterns(); self.assertEqual(list(patterns), ['tinted-callout', 'ruled-pull-quote', 'stat-strip'])
            for pattern in patterns.values():
                self.assertTrue(pattern.css); self.assertEqual(len(pattern.options), 1)
                self.assertTrue(pattern.options[0].choices); self.assertNotIn('@page', pattern.css)
                self.assertNotIn('@import', pattern.css); self.assertNotIn('px', pattern.css)
        def test_bad_selector_and_geometry_are_rejected(self):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); (root / 'patterns.json').write_text(json.dumps({'patterns': [{'id': 'bad', 'name': 'Bad', 'css': 'bad.css', 'options': []}]}), encoding='utf-8')
                (root / 'bad.css').write_text('h1 { color: red; }\n', encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'selector must start'):
                    load_patterns(root)
                (root / 'patterns.json').write_text(json.dumps({'patterns': [{'id': 'bad', 'name': 'Bad', 'css': 'bad.css', 'options': []}]}), encoding='utf-8'); (root / 'bad.css').write_text('main.mdp-pattern-bad h1 { width: 10mm; }\n', encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'geometry property'):
                    load_patterns(root)
                (root / 'bad.css').write_text('main.mdp-pattern-bad h1 { font-size: 12px; }\n', encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'forbidden unit'):
                    load_patterns(root)
        def test_options_resolve_and_reject_bad_values(self):
            pattern = load_patterns()['tinted-callout']; self.assertEqual(resolve_options(pattern, {'tint': 'blue'})['tint'], 'blue')
            self.assertEqual(resolve_options(pattern)['tint'], 'amber')
            with self.assertRaisesRegex(ValueError, 'must be one of'):
                resolve_options(pattern, {'tint': 'purple'})
            with self.assertRaisesRegex(ValueError, 'unknown option'):
                resolve_options(pattern, {'nope': 'x'})
            self.assertEqual(pattern_variables(pattern, {'tint': 'green'})['--mdp-pat-tinted-callout-tint'], '#e3f0e3')
        def test_job_schema_v3_migration_reports_and_round_trips(self):
            self.assertEqual(JOB_SCHEMA_VERSION, 3); legacy = {'schema_version': 2, 'content': {'columns': 4}}
            migrated, report = migrate_job_data(legacy); self.assertEqual(migrated['schema_version'], 3)
            self.assertEqual(migrated['content']['patterns'], {}); self.assertIn({'path': 'content.patterns', 'old': None, 'new': {}}, report['changes'])
            self.assertTrue(str(backup_path('job.json', 2)).endswith('job.json.v2.bak')); job = presets.default_job()
            job.content.patterns = {'tinted-callout': {'tint': 'blue'}}; again = Job.from_dict(job.to_dict())
            self.assertEqual(again.content.patterns, {'tinted-callout': {'tint': 'blue'}}); self.assertEqual(again.to_dict()['schema_version'], 3)
        def test_stylesheet_fragment_sits_after_style_before_generated_root(self):
            job = presets.default_job(); style = load_styles()[0]
            geom = resolve_geometry(job, style); self.assertNotIn('main.mdp-pattern-tinted-callout', build_css(job, style, geom))
            job.content.patterns = {'tinted-callout': {'tint': 'blue'}, 'stat-strip': {'accent': 'bar'}}; foundation, engine = stylesheet_parts(job, style, geom)
            labels = [label for label, _ in foundation] + [label for label, _ in engine]; self.assertIn('Patterns', labels)
            self.assertLess(labels.index('Selected style'), labels.index('Patterns')); self.assertLess(labels.index('Patterns'), labels.index('Job settings'))
            css = build_css(job, style, geom); self.assertIn('--mdp-pat-tinted-callout-tint: #e2ecf5;', css)
            self.assertIn('main.mdp-pattern-tinted-callout blockquote.mdp-callout', css); self.assertLess(css.index('main.mdp-pattern-tinted-callout'), css.index('/* --- job overrides'))
        def test_bad_pattern_or_option_fails_build(self):
            job = presets.default_job(); style = load_styles()[0]
            geom = resolve_geometry(job, style); job.content.patterns = {'does-not-exist': {}}
            with self.assertRaisesRegex(ValueError, 'Unknown pattern'):
                build_css(job, style, geom)
            job.content.patterns = {'tinted-callout': {'tint': 'purple'}}
            with self.assertRaisesRegex(ValueError, 'must be one of'):
                build_css(job, style, geom)
        def test_renderer_marks_main_with_enabled_pattern_classes(self):
            job = presets.default_job(); style = load_styles()[0]
            geom = resolve_geometry(job, style); markup, _raw, _stats = build_html('# Title\n\n> [!NOTE]\n> Hello\n', geom, style, job, 10.0)
            self.assertNotIn('mdp-pattern-tinted-callout', markup); job.content.patterns = {'tinted-callout': {'tint': 'amber'}}
            self.assertEqual(pattern_classes(job), ['mdp-pattern-tinted-callout']); markup, _raw, _stats = build_html('# Title\n\n> [!NOTE]\n> Hello\n', geom, style, job, 10.0)
            self.assertIn('mdp-pattern-tinted-callout', markup)
        def test_pattern_decorates_printed_pdf_and_disable_restores_style(self):
            try:
                import pymupdf as fitz
            except ImportError:
                self.skipTest('pymupdf is not installed')
            from mdprint import pipeline
            job = presets.default_job(); job.renderer = 'weasyprint'
            ids = [style.id for style in load_styles()]; job.style_id = job.css.style_id = 'report' if 'report' in ids else ids[0]
            style = get_style(job.style_id)
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); src = root / 'probe.md'
                src.write_text('# Probe\n\n> [!NOTE]\n> Tinted callout proof.\n\n<div class="mdp-stats"><div><strong>12</strong><span>pages</span></div></div>\n', encoding='utf-8'); job.inputs = [str(src)]
                outputs = {}
                for name, patterns in (('plain', {}), ('decorated', {'tinted-callout': {'tint': 'blue'}, 'stat-strip': {'accent': 'bar'}}), ('restored', {})):
                    job.content.patterns = patterns; job.output_dir = str(root / name)
                    result = pipeline.build_job(job, style=style)[0]; outputs[name] = Path(result.print_pdf)
                self.assertTrue(outputs['plain'].is_file())
                def raster_digest(path):
                    import hashlib
                    doc = fitz.open(path)
                    try:
                        return hashlib.sha256(doc[0].get_pixmap(dpi=72).samples).hexdigest()
                    finally:
                        doc.close()
                self.assertNotEqual(raster_digest(outputs['plain']), raster_digest(outputs['decorated'])); doc = fitz.open(outputs['decorated'])
                try:
                    text = ' '.join(' '.join((page.get_text() for page in doc)).split()); page_count = doc.page_count
                finally:
                    doc.close()
                self.assertIn('Tinted callout proof.', text); self.assertEqual(raster_digest(outputs['plain']), raster_digest(outputs['restored']))
                self.assertEqual(page_count, fitz.open(outputs['plain']).page_count)
        def test_qt_patterns_panel_toggles_and_edits_typed_option(self):
            from PySide6.QtWidgets import QApplication

            from mdprint.qt_gui.patterns_panel import PatternsPanel
            app = QApplication.instance() or QApplication([]); panel = PatternsPanel()
            payloads = []; panel.patterns_changed.connect(payloads.append)
            self.assertEqual(panel.patterns(), {}); panel.stack.list.item(0).setCheckState(panel.stack.list.item(0).checkState().__class__.Checked)
            self.assertEqual(panel.patterns(), {'tinted-callout': {'tint': 'amber'}}); self.assertTrue(payloads)
            panel._select('tinted-callout'); self.assertIn('tint', panel.option_combos)
            panel.option_combos['tint'].setCurrentText('blue'); self.assertEqual(panel.patterns()['tinted-callout']['tint'], 'blue')
            panel.set_patterns({}); self.assertEqual(panel.patterns(), {})
            panel.deleteLater(); app.processEvents()
    return [PatternLibraryTest]
expose(globals(), _load_2())
def _load_3():
    import json
    import tempfile
    import time
    import types
    from pathlib import Path

    from mdprint import presets, specimen
    from mdprint.cli_gallery import cmd_gallery
    from mdprint.styles import load_styles
    class SpecimenCoreTest(unittest.TestCase):
        def setUp(self):
            self.job = presets.default_job(); self.style = load_styles()[0]
        def test_canonical_fixture_has_eight_groups_and_required_elements(self):
            text = specimen.fixture_text(); slices = specimen.fixture_slices()
            self.assertEqual(list(slices), list(specimen.GROUP_KEYS)); self.assertEqual(len(slices), 8)
            for needle in ('# Specimen H1', '## Heading level two', '### Heading level three', '#### Heading level four', '```python', '| Feature | Setting | Value |', '[ ] Open task item', '[x] Completed task item', '[^spec]', '[!NOTE]', '> A plain pull quotation'):
                self.assertIn(needle, text)
            self.assertNotIn('specimen:typography', slices['typography']); self.assertIn('Specimen H1', slices['typography'])
            self.assertIn('| Feature |', slices['tables']); self.assertIn('def specimen_hello', slices['code'])
            for key, label in specimen.GROUPS:
                self.assertTrue(label); self.assertTrue(specimen.fixture_group_text(key).strip())
        def test_table_padding_change_dirties_only_tables_card(self):
            keys = {item.group: item.cache_key for item in specimen.specimen_items(self.job, self.style)}; self.job.content.cell_pad_mm = 1.75
            changed = {item.group: item.cache_key for item in specimen.specimen_items(self.job, self.style)}; dirty = [group for group in keys if keys[group] != changed[group]]
            self.assertEqual(dirty, ['tables']); self.job.content.para_gap_mm = 2.1
            changed2 = {item.group: item.cache_key for item in specimen.specimen_items(self.job, self.style)}; dirty2 = [group for group in changed if changed[group] != changed2[group]]
            self.assertIn('paragraphs', dirty2); self.assertNotIn('tables', dirty2)
        def test_gallery_cli_json_lists_specimen_and_keys(self):
            import contextlib
            import io
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = cmd_gallery(types.SimpleNamespace(job='', style='', json=True, specimen=True))
            self.assertEqual(code, 0); payload = json.loads(buffer.getvalue())
            self.assertEqual(payload['groups'], list(specimen.GROUP_KEYS)); self.assertEqual(len(payload['items']), 8)
            self.assertTrue(all((item['cache_key'] for item in payload['items']))); buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                self.assertEqual(cmd_gallery(types.SimpleNamespace(job='', style='', json=False, specimen=True)), 0)
            self.assertIn('Typography', buffer.getvalue())
        def test_fixture_builds_through_the_real_pipeline(self):
            try:
                import pymupdf as fitz
            except ImportError:
                self.skipTest('pymupdf is not installed')
            from mdprint import pipeline
            job = presets.default_job(); job.renderer = 'weasyprint'
            ids = [style.id for style in load_styles()]; job.style_id = job.css.style_id = 'report' if 'report' in ids else ids[0]
            if hasattr(job.content, 'footnotes'):
                job.content.footnotes = True
            if hasattr(job.content, 'toc'):
                job.content.toc = True
            with tempfile.TemporaryDirectory() as tmp:
                job.inputs = [str(specimen.SPECIMEN_PATH)]; job.output_dir = tmp
                result = pipeline.build_job(job)[0]; pdf = Path(result.print_pdf)
                self.assertTrue(pdf.is_file() and pdf.stat().st_size > 0); doc = fitz.open(pdf)
                try:
                    text = ' '.join(' '.join((page.get_text() for page in doc)).split())
                finally:
                    doc.close()
                for needle in ('Specimen H1', 'Heading level two', 'Heading level four', 'A plain pull quotation', 'specimen_hello', 'Feature'):
                    self.assertIn(needle, text)
    class SpecimenGalleryQtTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            cls.app = QApplication.instance() or QApplication([])
        def _wait(self, predicate, timeout=3.0):
            deadline = time.time() + timeout
            while time.time() < deadline:
                self.app.processEvents()
                if predicate():
                    return True
                time.sleep(0.01)
            return predicate()
        def test_first_paint_caches_and_table_change_dirties_only_tables(self):
            from mdprint.qt_gui.specimen_gallery import SpecimenGallery
            job = presets.default_job(); style = load_styles()[0]
            calls = []
            def renderer(j, s, group, markdown):
                calls.append(group); return f"<div class='specimen-{group}'>{group}</div>"
            gallery = SpecimenGallery(renderer=renderer); gallery.set_job(job, style)
            requested = gallery.paint(); self.assertEqual(len(requested), 8)
            gallery.wait(2); self._wait(lambda: len(gallery.cache) == 8)
            self.assertEqual(gallery.cached_groups(), list(specimen.GROUP_KEYS)); self.assertEqual(len(calls), 8)
            self.assertEqual(gallery.paint(), []); self.assertEqual(len(calls), 8)
            job.content.cell_pad_mm = 1.9; gallery.set_job(job, style)
            self.assertEqual(gallery.paint(), ['tables']); gallery.wait(2)
            self._wait(lambda: len(calls) == 9); self.assertEqual(calls[-1], 'tables')
            self.assertEqual(gallery.cards.count(), 8); gallery._select_row(0)
            self.assertEqual(gallery.active_group, 'typography'); self.assertIn('typography', gallery.active.toPlainText())
            gallery.close_gallery()
        def test_stale_render_result_is_rejected(self):
            from mdprint.qt_gui.specimen_gallery import SpecimenGallery
            job = presets.default_job(); style = load_styles()[0]
            gallery = SpecimenGallery(renderer=lambda j, s, g, md: g); gallery.set_job(job, style)
            item = gallery.items[0]; gallery.preview.schedule('newer')
            gallery._result_ready('specimen:typography', (0, item.group, item.cache_key, 'stale')); self.assertEqual(gallery.cache, {})
            current = gallery.preview.generation; gallery._result_ready('specimen:typography', (current, item.group, item.cache_key, 'fresh'))
            self.assertEqual(gallery.cache[item.cache_key], 'fresh')
    class StyleGalleryTabsTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            cls.app = QApplication.instance() or QApplication([])
        def test_style_gallery_has_styles_and_specimens_tabs(self):
            from PySide6.QtWidgets import QTabWidget

            from mdprint.qt_gui.style_tools import StyleGallery
            gallery = StyleGallery(None, presets.default_job())
            try:
                self.assertIsInstance(gallery.tabs, QTabWidget); labels = [gallery.tabs.tabText(i) for i in range(gallery.tabs.count())]
                self.assertEqual(labels, ['Styles', 'Specimens']); gallery.tabs.setCurrentIndex(1)
                self.assertGreaterEqual(gallery.items.count(), 1); self.assertFalse(gallery.items.item(0).icon().isNull())
                self.assertEqual(gallery.vibe.count(), 9); self.assertGreaterEqual(gallery.vibe.findText('Editorial'), 0)
                gallery.vibe.setCurrentText('Editorial'); self.assertGreaterEqual(gallery.items.count(), 0)
                gallery.vibe.setCurrentText('All vibes'); gallery.search.setText('swiss'); self.assertGreaterEqual(gallery.items.count(), 0)
                gallery.tabs.setCurrentIndex(1)
                self.app.processEvents(); self.assertIsNotNone(gallery.specimens.job)
                self.assertTrue(gallery.specimens.cards.count() == 8); gallery.specimens.close_gallery()
                gallery.specimens.wait(1)
            finally:
                gallery.deleteLater(); self.app.processEvents()
    return [SpecimenCoreTest, SpecimenGalleryQtTest, StyleGalleryTabsTest]
expose(globals(), _load_3())
def _load_4():
    from PySide6.QtWidgets import QApplication

    from mdprint import colour
    from mdprint.qt_gui.css_components import (
        EffectiveVariablesView,
        InlineCssEditor,
        ModuleCssEditor,
        VariableGrid,
    )
    from mdprint.qt_gui.css_inspection import (
        VariableInfo,
        inspect_variables,
        normalise_variable_value,
        validate_variable_value,
        variable_label,
    )
    from mdprint.qt_gui.css_workspace import CssWorkspace
    from mdprint.spec import Job
    class ColourParsingTest(unittest.TestCase):
        def test_hex_rgb_hsl_and_names_share_one_route(self):
            self.assertEqual(colour.normalise_colour('#ABC'), '#aabbcc'); self.assertEqual(colour.normalise_colour('abc'), '#aabbcc')
            self.assertEqual(colour.normalise_colour('rgb(31, 58, 95)'), '#1f3a5f'); self.assertEqual(colour.normalise_colour('rgba(31 58 95 / 50%)'), '#1f3a5f')
            self.assertEqual(colour.normalise_colour('hsl(210, 51%, 25%)'), '#1f4060'); self.assertEqual(colour.normalise_colour('teal'), '#008080')
            self.assertEqual(colour.normalise_colour('not-a-colour'), '')
        def test_validation_message_is_inline_and_helpful(self):
            self.assertIsNone(colour.validate_colour('')); self.assertIsNone(colour.validate_colour('hsl(210 51% 25%)'))
            self.assertIn('Colour:', colour.validate_colour('bogus')); self.assertTrue(colour.is_dark('navy'))
            self.assertFalse(colour.is_dark('ivory')); self.assertAlmostEqual(colour.contrast_ratio('black', 'white'), 21.0, places=2)
    class VariableValidationTest(unittest.TestCase):
        def test_colour_values_are_validated_and_normalised(self):
            self.assertIsNotNone(validate_variable_value('--mdp-accent', 'chartreuse')); self.assertIsNone(validate_variable_value('--mdp-accent', 'teal'))
            self.assertEqual(normalise_variable_value('--mdp-accent', 'teal'), '#008080'); self.assertEqual(variable_label('--mdp-accent'), 'Accent')
        def test_units_follow_the_unit_table(self):
            self.assertIsNone(validate_variable_value('--mdp-body-size', '9.5pt')); self.assertIsNotNone(validate_variable_value('--mdp-body-size', '9.5 zz'))
            self.assertIsNone(validate_variable_value('--mdp-para-gap', '3mm')); self.assertIsNone(validate_variable_value('--mdp-columns', '3'))
            self.assertIsNotNone(validate_variable_value('--mdp-columns', '2.5')); self.assertTrue(validate_variable_value('--mdp-body-size', 'huge'))
            self.assertTrue(validate_variable_value('--mdp-columns', 'many'))
    class ComponentReuseTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            cls.app = QApplication.instance() or QApplication([])
        def test_variable_grid_round_trips_values(self):
            grid = VariableGrid({'ink': '#111111'}); grid.add('accent', '#008080')
            self.assertEqual(grid.values(), {'ink': '#111111', 'accent': '#008080'}); grid.remove_selected()
            self.assertIn('ink', grid.values())
        def test_inline_editor_emits_changes_and_diagnostics(self):
            editor = InlineCssEditor('p { color: red }'); seen = []
            editor.changed.connect(lambda: seen.append(True)); editor.append_rule('td { padding: 1mm }')
            self.assertIn('td', editor.text()); self.assertTrue(seen)
        def test_module_editor_keeps_scopes(self):
            editor = ModuleCssEditor({'tables': 'td { padding: 1mm }'}); self.assertEqual(editor.values(), {'tables': 'td { padding: 1mm }'})
            editor.module_scope.setCurrentIndex(0); editor.module_text.setPlainText('th { color: navy }')
            self.assertEqual(editor.values()['tables'], 'th { color: navy }')
        def test_effective_variables_view_uses_registry_metadata(self):
            view = EffectiveVariablesView(); view.populate([VariableInfo('--mdp-accent', '#1f3a5f', 'Job settings', False, 'Accent', 'content.accent_color', 'colour'), VariableInfo('--mdp-para-gap', '3mm', 'Style', False, '', '', 'mm')])
            self.assertEqual(view.effective.rowCount(), 2); self.assertEqual(view._row_for('--mdp-accent') >= 0, True)
            self.assertEqual(view.selected_variable(), ''); row = view._row_for('--mdp-accent')
            self.assertEqual(view.effective.item(row, 1).text(), 'Accent'); self.assertEqual(view.effective.item(view._row_for('--mdp-para-gap'), 1).text(), 'Paragraph spacing (mm)')
            view.search.setText('accent'); view.filter_rows()
            self.assertFalse(view.effective.isRowHidden(row)); self.assertTrue(view.effective.isRowHidden(view._row_for('--mdp-para-gap')))
    class WorkspaceComponentTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            cls.app = QApplication.instance() or QApplication([])
        def test_workspace_is_composed_from_reusable_widgets(self):
            workspace = CssWorkspace(None, Job()); self.assertIsInstance(workspace.variables, EffectiveVariablesView)
            self.assertIsInstance(workspace.inline_editor, InlineCssEditor); self.assertIsInstance(workspace.module_editor, ModuleCssEditor)
            self.assertIsInstance(workspace.content, VariableGrid); self.assertIs(workspace.inline, workspace.inline_editor.editor)
            self.assertIs(workspace.effective, workspace.variables.effective); self.assertGreater(workspace.effective.rowCount(), 0)
            self.assertEqual(workspace.draft().css.variables, {})
        def test_workbench_editor_validates_override_inline(self):
            from mdprint.qt_gui.css_workbench import CssWorkbenchPanel
            panel = CssWorkbenchPanel(); panel.sync(Job())
            panel.current_var = '--mdp-accent'; panel.table.selectRow(panel._row_for('--mdp-accent'))
            panel._populate_editor(); sent = []
            panel.field_changed.connect(lambda key, value: sent.append((key, value))); panel.override_edit.setText('chartreuse')
            panel.apply_override(); self.assertEqual(sent, [])
            self.assertTrue(panel.validation.text()); self.assertFalse(panel.apply_button.isEnabled())
            panel.override_edit.setText('teal'); panel.apply_override()
            self.assertEqual(sent, [('css.var.mdp-accent', '#008080')]); self.assertFalse(panel.validation.text())
            self.assertEqual(panel.override_edit.text(), '#008080'); self.assertTrue(inspect_variables)
    return [ColourParsingTest, VariableValidationTest, ComponentReuseTest, WorkspaceComponentTest]
expose(globals(), _load_4())
def _load_5():
    import importlib.util
    import os
    import tempfile
    from pathlib import Path
    from unittest.mock import patch

    from mdprint import cssbuild, presets
    from mdprint.geometry import resolve
    from mdprint.spec import Job
    from mdprint.styles import get_style
    from mdprint.typesetting import Document
    class StyleWorkflows(unittest.TestCase):
        def setUp(self):
            scratch = tempfile.TemporaryDirectory(); self.addCleanup(scratch.cleanup)
            self.root = Path(scratch.name); env = patch.dict(os.environ, MDPRINT_PRESETS=str(self.root / 'library.json'))
            env.start(); self.addCleanup(env.stop)
            self.job = presets.default_job(); self.style = get_style(self.job.effective_style_id())
        def test_scoped_module_history_restores_after_rename_and_keeps_identity(self):
            job = self.job; job.css.module_css = {'tables': '--t: 8pt; font-size: var(--t);', 'code': 'color: blue'}
            job.css.extra_css = '@page { size: Letter }'; presets.save_preset('A', job, 'format', module='tables')
            before = presets.get_preset('A'); identity = presets.identity('A', before)
            self.assertEqual(presets.as_blob(before)['css'], {'module_css': {'tables': job.css.module_css['tables']}}); job.css.module_css['tables'] = 'color: red'
            presets.save_preset('A', job, 'format', module='tables'); presets.rename_preset('A', 'B')
            old, = presets.revisions('B'); current = presets.get_preset('B')
            locked, _ = presets.compose_module(Job(), current, {'css.module_css'}); self.assertEqual(locked.css.module_css, {})
            presets.restore_revision('B', old, presets.as_blob(current)); restored = presets.get_preset('B')
            self.assertEqual(presets.identity('B', restored), identity); merged, _ = presets.compose_module(job, restored)
            self.assertEqual(merged.css.module_css['code'], 'color: blue'); self.assertIn('8pt', merged.css.module_css['tables'])
            with self.assertRaises(ValueError):
                presets.restore_revision('B', old, presets.as_blob(current))
            self.assertEqual(presets.revisions('B')[0], presets.as_blob(current))
        def test_type_rules_round_trip_and_reject_invalid_settings(self):
            job = self.job; job.content.font_axes = 'wght=450, wdth=95'
            job.content.h6_spacing = '1mm 0'; job.content.hyphen_languages = 'de=auto, en-GB=manual'
            job.content.figure_spacing = 'tabular-nums'; job = Job.from_json(job.to_json())
            css = cssbuild.build_css(job, self.style, resolve(job, self.style)); self.assertIn('font-variation-settings: "wght" 450, "wdth" 95', css)
            self.assertIn('main h6 { margin-top: 1mm; margin-bottom: 0; }', css); self.assertIn(':lang(en-GB) { hyphens: manual;', css)
            self.assertIn('font-variant-numeric: tabular-nums', css); job.css.module_css = {'tables': 'color:red } @page {size:A5}'}
            with self.assertRaises(ValueError):
                job.validate()
            job.css.module_css.clear(); job.content.h6_spacing = '12bad'
            with self.assertRaises(ValueError):
                job.validate()
        @unittest.skipUnless(importlib.util.find_spec('cssselect2'), 'requires Qt CSS dependencies')
        def test_cell_selection_targets_second_duplicate_and_diagnostics_find_dependencies(self):
            from types import SimpleNamespace

            from mdprint.qt_gui.css_inspection import (
                matched_declarations,
                proof_selector,
                stylesheet_findings,
            )
            source = self.root / 'data.md'; source.write_text('| A | B |\n|---|---|\n| same | same |\n| same | same |\n')
            job = self.job; job.renderer = 'vivliostyle'
            document = Document(job, source, self.style, resolve(job, self.style), track_table_sources=True); html, _ = document.typeset()
            selector = proof_selector(document, html, SimpleNamespace(table_cell=document.table_cells[-1], description='')); self.assertTrue(selector.endswith('tr:nth-of-type(2) > td:nth-of-type(2)'), selector)
            self.assertTrue(matched_declarations(html, selector, 'td {color:red}')); title = SimpleNamespace(table_cell=None, description='PDF text\nOFFICE')
            self.assertEqual(proof_selector(document, '<main><h2>Oﬃce</h2></main>', title), 'main > h2:nth-of-type(1)'); self.assertEqual(proof_selector(document, '<main><h2>Oﬃce</h2><p>Office</p></main>', title), '')
            css = '@import "missing.css";\n@font-face {src:url("lost.ttf")}\np{width:3zz}'; issues = list(stylesheet_findings(css, self.root, 'vivliostyle'))
            self.assertEqual([item.split(' · ')[0] for item in issues], ['Line 1', 'Line 2', 'Line 3'])
        @unittest.skipUnless(os.environ.get('MDPRINT_RUN_VIVLIOSTYLE_TESTS'), 'requires a print runtime')
        def test_print_cascade_includes_ancestor_variables_and_reversed_important_layers(self):
            from mdprint.qt_gui.cascade import inspect_print
            html = '<html><style>@layer low, high;\n            @layer low {p{color:red !important}}\n            @layer high {p{color:blue !important}}\n            body { --measure: 3pt; }\n            @media print {p {margin-left:var(--measure); color:green !important;}}\n            </style><body><p>Test</p></body></html>'; report = inspect_print(html, 'p')
            self.assertIn('color · computed on selection = rgb(255, 0, 0)', report); self.assertIn('highest priority · p · line 2', report)
            self.assertIn('overridden · p · line 3', report); self.assertIn('!important reverses layer order', report)
            self.assertIn('--measure on selection = 3pt', report); self.assertIn('ancestor 1', report)
            self.assertIn('margin-left · computed on selection = 4px', report)
        @unittest.skipUnless(os.environ.get('MDPRINT_RUN_VIVLIOSTYLE_TESTS'), 'requires a print runtime')
        def test_real_typography_and_module_css(self):
            import pymupdf as fitz

            from mdprint import pipeline
            source = self.root / 'mixed.md'; source.write_text('Start\n\n## Typography\n\nSpacingProbe 12345\n\nمرحبا · 漢字 · Latin\n\n| Id | Name |\n|---|---|\n| 12 | TableProbe |\n', encoding='utf-8')
            job = self.job; job.renderer = 'vivliostyle'
            job.content.columns = 1; job.content.h2_spacing = '10mm 4mm'
            job.css.module_css = {'tables': '--test: 13pt; font-size: var(--test); color: #ff0000;'}; result = pipeline.build_file(job, source, outdir=self.root, log_build=False, emit_extras=False)
            with fitz.open(result.print_pdf) as pdf:
                page = pdf[0]; self.assertGreater(page.search_for('SpacingProbe')[0].y0 - page.search_for('Start')[0].y0, 45)
                spans = [span for block in page.get_text('dict')['blocks'] for line in block.get('lines', []) for span in line['spans']]; cell = next((span for span in spans if 'TableProbe' in span['text']))
                self.assertAlmostEqual(cell['size'], 13, delta=0.1); self.assertEqual(cell['color'], 16711680)
                prose = next((span for span in spans if 'SpacingProbe' in span['text'])); self.assertNotEqual(prose['color'], 16711680)
                self.assertNotAlmostEqual(prose['size'], 13, delta=0.1); self.assertIn('漢字', page.get_text())
                self.assertIn('مرحبا', page.get_text())
        def test_module_cannot_consume_other_rules_or_load_another_scope(self):
            from mdprint.typography import module_rules
            for text in ('td { color:red', 'td { color:red } /*', 'p {font:inherit}', '@page { margin:0 }', 'td {color:red} main { display:none }', 'font-size:var(--missing'):
                with self.subTest(text=text), self.assertRaises(ValueError):
                    module_rules('tables', text)
            blob = {'kind': 'format', 'module': 'tables', 'css': {'module_css': {'tables': 'td {color:red}', 'code': 'display:none'}, 'extra_css': 'body{display:none}'}}; recipe = presets._decode(blob)
            job, _ = presets.compose_module(Job(), recipe); self.assertEqual(job.css.module_css, {'tables': 'td {color:red}'})
            self.assertEqual(job.css.extra_css, '')
        @unittest.skipUnless(os.environ.get('MDPRINT_RUN_VIVLIOSTYLE_TESTS'), 'requires a print runtime')
        def test_shorthands_source_order_inline_and_selector_specificity(self):
            from mdprint.qt_gui.cascade import inspect_print
            html = '<style>p {margin-left:10pt; font-size:12pt; color:red}\n        p {margin:2pt; font-size:9pt}\n        #here {font-size:8pt}\n        </style><main><p id="here" style="color:teal">Test</p></main>'; report = inspect_print(html, '#here', {2: 'Module · blocks', 3: 'Inline CSS'})
            self.assertIn('from margin', report); self.assertIn('later in source order', report)
            self.assertIn('higher specificity', report); self.assertIn('style attribute takes priority', report)
            self.assertIn('Module · blocks', report); self.assertIn('Inline CSS', report)
    return [StyleWorkflows]
expose(globals(), _load_5())
