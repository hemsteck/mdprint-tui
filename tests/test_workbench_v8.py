"""Workbench v8 tests: GitHub topic collections/filters and related improvements."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mdprint import github_import as gh
from mdprint import pipeline, presets


class GithubSearchFiltersTest(unittest.TestCase):
    def test_build_search_query_applies_all_filters(self):
        query = gh.build_search_query('docs', topic='markdown print', min_stars=25, updated_since='month', archived=False, license_key='mit', language='Python')
        self.assertIn('topic:markdown-print', query)
        self.assertIn('stars:>=25', query)
        self.assertIn('pushed:>=', query)
        self.assertIn('archived:false', query)
        self.assertIn('license:mit', query)
        self.assertIn('language:Python', query)

    def test_search_results_include_rich_metadata(self):
        captured = []

        def opener(url):
            captured.append(url)
            import json
            return json.dumps({'items': [{
                'full_name': 'octo/docs', 'name': 'docs', 'owner': {'login': 'octo'}, 'description': 'Docs',
                'stargazers_count': 42, 'default_branch': 'main', 'topics': ['markdown', 'print'],
                'language': 'Python', 'license': {'spdx_id': 'MIT'}, 'pushed_at': '2026-05-01T10:00:00Z',
                'archived': False, 'forks_count': 7,
            }]}).encode()

        results = gh.search_repositories('docs', opener=opener, topic='markdown', min_stars=10, updated_since='year', archived=False, license_key='mit', language='Python')
        self.assertEqual(results[0]['language'], 'Python')
        self.assertEqual(results[0]['license'], 'MIT')
        self.assertEqual(results[0]['topics'], ['markdown', 'print'])
        self.assertFalse(results[0]['archived'])
        self.assertEqual(results[0]['forks'], 7)
        self.assertIn('stars%3A%3E%3D10', captured[-1])

    def test_updated_cutoff_resolves_relative_and_dates(self):
        self.assertRegex(gh.updated_cutoff('week'), r'^\d{4}-\d{2}-\d{2}$')
        self.assertEqual(gh.updated_cutoff('2026-01-02'), '2026-01-02')
        self.assertEqual(gh.updated_cutoff('nonsense'), '')


class GithubSearchDialogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls.storage = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.storage.name)

    def test_topic_chips_filters_collections_and_preview(self):
        from PySide6.QtCore import QSettings

        from mdprint.qt_gui.github_import import GitHubDialog
        prefs = QSettings('mdprint', 'Qt desktop')
        dialog = GitHubDialog(None, prefs)
        self.addCleanup(dialog.close)
        dialog.input.setText('markdown docs')
        dialog.topic.setText('printing')
        dialog.min_stars.setValue(50)
        dialog.updated_combo.setCurrentIndex(dialog.updated_combo.findData('month'))
        dialog.archived_combo.setCurrentIndex(1)
        dialog.license_combo.setEditText('mit')
        dialog.language_edit.setText('Python')
        self.app.processEvents()
        self.assertIn('printing', dialog.topic_chip_buttons)
        self.assertEqual(dialog.topic_chip_buttons['printing'].accessibleName(), 'Remove topic printing')
        filters = dialog.current_search_filters()
        self.assertEqual(filters['min_stars'], 50)
        self.assertFalse(filters['archived'])
        self.assertEqual(filters['license'], 'mit')
        self.assertTrue(dialog.save_collection('Docs search'))
        self.assertIn('"Docs search"', str(prefs.value('github/search_collections')))
        dialog.topic.setText('')
        dialog.min_stars.setValue(0)
        dialog.updated_combo.setCurrentIndex(0)
        dialog.archived_combo.setCurrentIndex(0)
        dialog.license_combo.setCurrentIndex(0)
        dialog.language_edit.setText('')
        self.assertTrue(dialog.apply_collection('Docs search'))
        self.assertEqual(dialog.topic.text(), 'printing')
        self.assertEqual(dialog.min_stars.value(), 50)
        self.assertEqual(dialog.language_edit.text(), 'Python')
        result = [{'owner': 'octo', 'repo': 'docs', 'full_name': 'octo/docs', 'description': 'Docs repo',
                   'stars': 120, 'default_branch': 'main', 'html_url': 'https://github.com/octo/docs',
                   'topics': ['markdown'], 'language': 'Python', 'license': 'mit', 'updated_at': '2026-05-01T00:00:00Z',
                   'archived': False, 'forks': 4}]
        with mock.patch.object(gh, 'search_repositories', return_value=result) as search:
            dialog.search()
            self.app.processEvents()
        self.assertEqual(search.call_args.kwargs.get('min_stars'), 50)
        self.assertEqual(search.call_args.kwargs.get('license_key'), 'mit')
        self.assertIn('#markdown', dialog.results.item(0).text())
        self.assertIn('Preview: 1 result(s)', dialog.search_preview.text())
        self.assertIn('Selected · octo/docs', dialog.search_preview.text())
        self.assertTrue(dialog.remove_topic_chip('printing'))
        self.assertEqual(dialog.topic.text(), '')
        self.assertTrue(dialog.delete_collection('Docs search'))
        self.assertFalse(dialog.apply_collection('Docs search'))

    def test_update_controls_preview_and_job_input_refresh(self):
        from PySide6.QtCore import QSettings

        from mdprint.qt_gui.github_import import GitHubDialog
        prefs = QSettings('mdprint', 'Qt desktop')
        dialog = GitHubDialog(None, prefs)
        self.addCleanup(dialog.close)
        self.assertTrue(dialog.incremental.isChecked())
        self.assertEqual(dialog.incremental.accessibleName(), 'Update existing GitHub import incrementally')
        self.assertEqual(dialog.preview_updates_button.accessibleName(), 'Preview GitHub import updates')
        preview = {'existing': True, 'root': 'C:/tmp/import', 'branch': 'main', 'commit': 'abcdef123456',
                   'changes': {'added': ['docs/new.md'], 'changed': ['docs/a.md'], 'removed': ['docs/old.md'], 'unchanged': []},
                   'files_to_fetch': ['docs/new.md', 'docs/a.md'], 'manual_excluded': ['docs/manual.md']}
        with mock.patch.object(dialog, '_selected_repo_data', return_value={'full_name': 'octo/docs', 'branch': 'main'}):
            with mock.patch.object(gh, 'preview_repository_update', return_value=preview):
                result = dialog.preview_updates()
        self.assertEqual(result, preview)
        label = dialog.update_preview_label.text()
        self.assertIn('Changed tree preview', label)
        self.assertIn('added 1', label)
        self.assertIn('changed 1', label)
        self.assertIn('removed 1', label)
        self.assertIn('manual exclusions kept: 1', label)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'repo'
            (root / 'docs').mkdir(parents=True)
            old_file = root / 'docs' / 'a.md'
            old_file.write_text('# A', encoding='utf-8')
            other = Path(folder) / 'other.md'
            other.write_text('# Other', encoding='utf-8')
            new_file = root / 'docs' / 'new.md'
            new_file.write_text('# New', encoding='utf-8')
            dialog.base_job = presets.default_job()
            dialog.base_job.inputs = [str(old_file), str(other)]
            added = dialog._update_job_inputs({'root': str(root), 'files': [str(old_file), str(new_file)]})
            self.assertEqual(added, [str(old_file), str(new_file)])
            self.assertEqual(dialog.base_job.inputs, [str(other), str(old_file), str(new_file)])
            self.assertTrue(dialog.base_job.combine)


class MergePlannerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls.storage = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.storage.name)

    def _chapters(self):
        root = Path(self.root)
        one = root / 'one.md'; two = root / 'two.md'; three = root / 'three.md'
        one.write_text('---\ntitle: One\n---\n\n# One\n\nFirst chapter body.\n', encoding='utf-8')
        two.write_text('---\ntitle: Two\n---\n\n# Two\n\n## Two sub\n\nSecond chapter body.\n', encoding='utf-8')
        three.write_text('# Three\n\nThird chapter body.\n', encoding='utf-8')
        return one, two, three

    def test_build_flow_joins_breaks_headings_and_page_starts(self):
        from mdprint.qt_gui.merge_planner import build_flow, flow_summary
        with tempfile.TemporaryDirectory() as folder:
            self.root = folder
            one, two, three = self._chapters()
            entries = build_flow([str(one), str(two), str(three)])
            self.assertEqual([entry['join'] for entry in entries], ['start', 'flow', 'flow'])
            self.assertEqual([entry['headings'] for entry in entries], [1, 2, 1])
            self.assertEqual([entry['start_page'] for entry in entries], [1, 1, 1])
            self.assertTrue(entries[0]['front_matter'])
            self.assertTrue(entries[0]['has_frontmatter'])
            broken = build_flow([str(one), str(two), str(three)], {2: True}, 1)
            self.assertEqual([entry['join'] for entry in broken], ['start', 'flow', 'break'])
            self.assertTrue(broken[1]['front_matter'])
            self.assertEqual(broken[2]['start_page'], 2)
            summary = flow_summary(broken)
            self.assertIn('★ two.md', summary)
            self.assertIn('[break] three.md', summary)

    def test_gui_merge_planner_reorders_breaks_front_matter_and_flow_map(self):
        from PySide6.QtWidgets import QApplication

        from mdprint.qt_gui.window import MainWindow
        with tempfile.TemporaryDirectory() as folder:
            self.root = folder
            one, two, three = self._chapters()
            window = MainWindow(presets.default_job())
            self.addCleanup(window.close)
            window.resize(1600, 900)
            window.show()
            window.job.inputs = [str(one), str(two), str(three)]
            QApplication.processEvents()
            self.assertEqual(window.merge_planner_action.text(), 'Merge planner')
            self.assertTrue(window.merge_planner_dock.isHidden())
            window.merge_planner_action.trigger()
            QApplication.processEvents()
            self.assertFalse(window.merge_planner_dock.isHidden())
            panel = window.merge_planner
            self.assertEqual(panel.accessibleName(), 'Per-file merge planner')
            self.assertEqual(panel.files_list.count(), 3)
            self.assertEqual(panel.front_combo.count(), 3)
            self.assertEqual(panel.front_combo.currentIndex(), 0)
            self.assertTrue(panel.files_list.dragEnabled())
            self.assertEqual(panel.files_list.dragDropMode().name, 'InternalMove')
            self.assertFalse(panel.flow_map.grab().isNull())
            self.assertIn('one.md', panel.summary.text())
            # Choose second file as front-matter source, break before third.
            self.assertTrue(panel.set_front_matter(1))
            self.assertTrue(panel.set_break(2, True))
            QApplication.processEvents()
            self.assertEqual(window.job._merge_front_matter, 1)
            self.assertEqual(window.job._merge_page_breaks, {1: False, 2: True})
            self.assertEqual(panel.flow_map.entries[2]['join'], 'break')
            self.assertIn('★ two.md', panel.summary.text())
            self.assertTrue(panel.apply_plan())
            merged = pipeline.merged_markdown(window.job, Path(folder) / 'merged.md').read_text(encoding='utf-8')
            self.assertTrue(merged.startswith('---\ntitle: Two'))
            self.assertEqual(merged.count('```pagebreak'), 1)
            self.assertLess(merged.index('# One'), merged.index('# Two'))
            self.assertLess(merged.index('# Two'), merged.index('# Three'))
            # Reorder inputs by drag API helper, preserving front matter file choice.
            self.assertTrue(panel.reorder_inputs([str(three), str(one), str(two)]))
            QApplication.processEvents()
            self.assertEqual([Path(p).name for p in window.job.inputs], ['three.md', 'one.md', 'two.md'])
            self.assertEqual(panel.front_combo.currentText(), 'two.md')
            self.assertEqual(window.job._merge_front_matter, 2)
            self.assertEqual([entry['name'] for entry in panel.flow_entries()], ['three.md', 'one.md', 'two.md'])
            self.assertIn('three.md', panel.flow_map.grab().size().isValid() and panel.summary.text())
            self.assertIn('Merge planner', panel.status.text() + window.merge_planner_action.text())


if __name__ == '__main__':
    unittest.main()


class ModuleComposerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls.storage = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.storage.name)

    def test_module_graph_conflicts_dependencies_and_nesting(self):
        from mdprint.qt_gui.module_composer import build_sample_html, module_graph
        model = module_graph(['Baseline grid 4 mm', 'Baseline grid 5 mm', 'Accent blue', 'Accent blue copy'], {'Accent blue copy': 'Accent blue'})
        self.assertEqual([node['scope'] for node in model['nodes']], ['page', 'page', 'type', ''])
        self.assertEqual(len(model['conflicts']), 1)
        self.assertIn('content.baseline_grid_mm', model['conflicts'][0]['keys'])
        dependency_edges = [edge for edge in model['edges'] if edge['kind'] == 'dependency']
        self.assertIn({'kind': 'dependency', 'source': 'page', 'target': 'type'}, dependency_edges)
        nest_edges = [edge for edge in model['edges'] if edge['kind'] == 'nest']
        self.assertEqual(nest_edges, [{'kind': 'nest', 'source': 'Accent blue', 'target': 'Accent blue copy'}])
        self.assertEqual(model['nodes'][3]['parent'], 'Accent blue')
        html = build_sample_html(presets.default_job(), ['Accent blue'])
        self.assertIn('Accent blue', html)
        self.assertIn('Module composer sample', html)

    def test_gui_module_composer_nests_highlights_conflicts_and_applies(self):
        from PySide6.QtWidgets import QApplication

        from mdprint.qt_gui.window import MainWindow
        window = MainWindow(presets.default_job())
        self.addCleanup(window.close)
        window.resize(1600, 900)
        window.show()
        QApplication.processEvents()
        self.assertEqual(window.module_composer_action.text(), 'Module composer')
        self.assertTrue(window.module_composer_dock.isHidden())
        window.module_composer_action.trigger()
        QApplication.processEvents()
        self.assertFalse(window.module_composer_dock.isHidden())
        panel = window.module_composer
        self.assertEqual(panel.accessibleName(), 'Visual style-module composer')
        self.assertEqual(panel.graph.accessibleName(), 'Module dependency graph')
        self.assertEqual(panel.choice.count(), 83)
        self.assertTrue(panel.add_module('Baseline grid 4 mm'))
        self.assertTrue(panel.add_module('Baseline grid 5 mm'))
        self.assertTrue(panel.add_module('Accent blue'))
        self.assertFalse(panel.add_module('Baseline grid 4 mm'))
        model = panel.graph_model()
        self.assertEqual(len(model['conflicts']), 1)
        self.assertIn('Conflict', panel.conflict_label.text())
        self.assertIn('⚠', panel.conflict_label.text())
        self.assertTrue(panel.set_nesting('Baseline grid 5 mm', 'Baseline grid 4 mm'))
        self.assertEqual(panel.nesting, {'Baseline grid 5 mm': 'Baseline grid 4 mm'})
        self.assertTrue(panel.move_module('Accent blue', -1))
        self.assertEqual(panel.names, ['Baseline grid 4 mm', 'Accent blue', 'Baseline grid 5 mm'])
        html = panel.sample_html()
        self.assertIn('Accent blue', html)
        self.assertIn('Baseline grid 4 mm', html)
        self.assertFalse(panel.graph.grab().isNull())
        self.assertFalse(panel.sample_view.grab().isNull())
        # Conflict blocks apply until a conflicting module is removed.
        self.assertFalse(panel.apply_stack())
        self.assertIn('Conflicts highlighted', panel.status.text())
        self.assertTrue(panel.remove_module('Baseline grid 5 mm'))
        self.assertEqual(panel.graph_model()['conflicts'], [])
        self.assertTrue(panel.apply_stack())
        self.assertEqual(window.style_dock.modules.enabled_modules(), ['Baseline grid 4 mm', 'Accent blue'])
        self.assertIn('Applied', panel.status.text())


class AiCopilotEngineTest(unittest.TestCase):
    def test_style_proposals_are_validated_explained_and_multi_turn(self):
        from mdprint.qt_gui.ai_copilot import build_candidate, propose_style_changes
        job = presets.default_job()
        job.content.body_size_pt = 10.0
        first = propose_style_changes('larger body, two columns and tighter spacing', [], job)
        self.assertTrue(first['recognized'])
        self.assertEqual(first['changes']['content.body_size_pt'], 12.0)
        self.assertEqual(first['changes']['content.columns'], 2)
        self.assertLess(first['changes']['content.para_gap_mm'], 0.8)
        self.assertIn('content.body_size_pt', first['explanations'])
        self.assertIn('Proposed', first['reply'])
        history = [{'role': 'user', 'message': first['message']}, {'role': 'assistant', 'message': first['reply']}]
        second = propose_style_changes('smaller headings and justify', history, first['candidate'])
        self.assertLess(second['changes']['content.headings_scale'], 1.0)
        self.assertTrue(second['changes']['content.justify'])
        self.assertIn('Building on your earlier request', second['reply'])
        none = propose_style_changes('hello there', [], job)
        self.assertFalse(none['recognized'])
        self.assertEqual(none['changes'], {})
        candidate = build_candidate(job, first, ['content.columns'])
        self.assertEqual(candidate.content.columns, 2)
        self.assertEqual(candidate.content.body_size_pt, 10.0)
        no_changes = build_candidate(job, first, [])
        self.assertEqual(no_changes.content.columns, job.content.columns)

    def test_block_extraction_and_layout_suggestions(self):
        from mdprint.qt_gui.ai_block_assistant import extract_blocks, suggest_block_layouts
        markdown = '# Heading\n\nA paragraph.\n\n> Quote\n\n| A | B |\n| - | - |\n| 1 | 2 |\n\n![Fig](x.png)\n\n```py\nprint(1)\n```\n\n- item\n'
        blocks = extract_blocks(markdown)
        kinds = [block['kind'] for block in blocks]
        for expected in ('heading', 'paragraph', 'quote', 'table', 'figure', 'code', 'list'):
            self.assertIn(expected, kinds)
        suggestions = suggest_block_layouts(blocks, 'compact handout')
        ids = [item['id'] for item in suggestions]
        self.assertEqual(ids[0], 'wide-table')
        for expected in ('wide-table', 'gallery-grid', 'quote-band', 'two-column-compare', 'callout-highlight', 'code-focus'):
            self.assertIn(expected, ids)
        for item in suggestions:
            self.assertTrue(item['description'])
            self.assertTrue(item['css'])
            self.assertTrue(item['markup'])
            self.assertEqual(item.get('prompt'), 'compact handout')
        self.assertEqual([item['id'] for item in suggest_block_layouts([{'kind': 'paragraph'}])][-1], 'callout-highlight')


class AiCopilotPanelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls.storage = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.storage.name)

    def test_copilot_turns_preview_apply_revert_and_block_assistant(self):
        from PySide6.QtWidgets import QApplication

        from mdprint.qt_gui.window import MainWindow
        with tempfile.TemporaryDirectory() as folder:
            md = Path(folder) / 'doc.md'
            md.write_text('# Sample\n\nA paragraph.\n\n> Quote here.\n\n| A | B |\n| - | - |\n| 1 | 2 |\n\n![Fig](fig.png)\n', encoding='utf-8')
            window = MainWindow(presets.default_job())
            self.addCleanup(window.close)
            window.resize(1600, 900)
            window.job.inputs = [str(md)]
            window.show()
            QApplication.processEvents()
            self.assertEqual(window.ai_copilot_action.text(), 'AI style copilot')
            self.assertEqual(window.ai_block_action.text(), 'AI block layouts')
            self.assertTrue(window.ai_copilot_dock.isHidden())
            self.assertTrue(window.ai_block_dock.isHidden())
            window.ai_copilot_action.trigger()
            QApplication.processEvents()
            copilot = window.ai_copilot
            self.assertFalse(window.ai_copilot_dock.isHidden())
            self.assertEqual(copilot.accessibleName(), 'AI style copilot')
            before = presets.default_job()
            proposal = copilot.send_message('larger body, two columns and tighter spacing')
            self.assertTrue(proposal['recognized'])
            self.assertEqual(copilot.diff_table.rowCount(), 3)
            self.assertEqual(len(copilot.accepted), 3)
            self.assertNotEqual(copilot.preview_before.toHtml(), copilot.preview_after.toHtml())
            self.assertIn('You', copilot.transcript.toPlainText())
            self.assertTrue(copilot.set_change_accepted('content.columns', False))
            self.assertEqual(copilot.accepted, {'content.body_size_pt', 'content.para_gap_mm'})
            self.assertTrue(copilot.apply_accepted())
            QApplication.processEvents()
            self.assertGreater(window.job.content.body_size_pt or 0, before.content.body_size_pt or 0)
            self.assertNotEqual(window.job.content.para_gap_mm, before.content.para_gap_mm)
            self.assertTrue(copilot.revert_last_applied())
            QApplication.processEvents()
            self.assertEqual(window.job.content.body_size_pt, before.content.body_size_pt)
            self.assertEqual(window.job.content.para_gap_mm, before.content.para_gap_mm)
            window.ai_block_action.trigger()
            QApplication.processEvents()
            assistant = window.ai_block_assistant
            self.assertFalse(window.ai_block_dock.isHidden())
            self.assertEqual(assistant.accessibleName(), 'AI block-layout assistant')
            blocks = assistant.scan_blocks()
            self.assertGreaterEqual(len(blocks), 4)
            assistant.prompt_edit.setText('compact handout')
            suggestions = assistant.suggest()
            self.assertGreaterEqual(len(suggestions), 4)
            self.assertEqual(len(assistant.suggestion_cards), len(suggestions))
            for card in assistant.suggestion_cards.values():
                self.assertFalse(card.thumbnail.grab().isNull())
            self.assertTrue(assistant.apply_suggestion('wide-table'))
            QApplication.processEvents()
            self.assertIn('mdp-layout:wide-table', window.job.css.extra_css)
            self.assertIn('mdp-layout:wide-table', md.read_text(encoding='utf-8'))
            self.assertIn('Applied', assistant.status.text())


class AiLayoutVariantsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls.storage = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.storage.name)

    def test_variants_have_metrics_prompt_ranking_and_distinct_layouts(self):
        from mdprint.qt_gui.layout_variants import estimate_metrics, generate_layout_variants
        with tempfile.TemporaryDirectory() as folder:
            md = Path(folder) / 'doc.md'
            md.write_text('# Title\n\n' + 'Sample paragraph for layout estimation. ' * 180, encoding='utf-8')
            job = presets.default_job()
            job.inputs = [str(md)]
            variants = generate_layout_variants(job, prompt='compact handout', count=5)
            self.assertEqual(len(variants), 5)
            self.assertEqual(variants[0]['name'], 'Compact handbook')
            self.assertEqual(variants[0]['metrics']['columns'], 2)
            self.assertGreater(variants[0]['score'], variants[-1]['score'])
            ids = [item['id'] for item in variants]
            self.assertEqual(len(set(ids)), len(ids))
            for item in variants:
                metrics = item['metrics']
                self.assertGreaterEqual(metrics['pages'], 1)
                self.assertGreaterEqual(metrics['sheets'], 1)
                self.assertGreater(metrics['ink_coverage'], 0)
                self.assertTrue(item['description'])
                self.assertTrue(item['candidate'].content.body_size_pt)
            compact = next(item for item in variants if item['id'] == 'compact-handout')
            airy = next(item for item in variants if item['id'] == 'airy-large-print')
            self.assertLess(compact['metrics']['body_size_pt'], airy['metrics']['body_size_pt'])
            smaller = estimate_metrics(compact['candidate'], md.read_text(encoding='utf-8'))
            larger = estimate_metrics(airy['candidate'], md.read_text(encoding='utf-8'))
            self.assertLessEqual(smaller['pages'], larger['pages'])
            self.assertGreater(smaller['ink_coverage'], larger['ink_coverage'])

    def test_gui_variant_cards_thumbnails_compare_and_apply(self):
        from PySide6.QtWidgets import QApplication

        from mdprint.qt_gui.window import MainWindow
        with tempfile.TemporaryDirectory() as folder:
            md = Path(folder) / 'doc.md'
            md.write_text('# Title\n\n' + 'Sample text for variants. ' * 200, encoding='utf-8')
            window = MainWindow(presets.default_job())
            self.addCleanup(window.close)
            window.resize(1600, 900)
            window.job.inputs = [str(md)]
            window.show()
            QApplication.processEvents()
            self.assertEqual(window.layout_variants_action.text(), 'Layout variants')
            self.assertTrue(window.layout_variants_dock.isHidden())
            window.layout_variants_action.trigger()
            QApplication.processEvents()
            panel = window.layout_variants
            self.assertFalse(window.layout_variants_dock.isHidden())
            self.assertEqual(panel.accessibleName(), 'AI auto-layout variant generator')
            variants = panel.generate('airy large print', 5)
            self.assertEqual(variants[0]['name'], 'Airy large-print')
            self.assertEqual(len(panel.variant_cards), 5)
            self.assertEqual(panel.metrics_table.rowCount(), 5)
            for card in panel.variant_cards.values():
                self.assertFalse(card.thumbnail.grab().isNull())
                self.assertTrue(card.apply_button.accessibleName().startswith('Apply layout variant'))
            self.assertTrue(panel.select_variant('airy-large-print'))
            self.assertEqual(panel.selected_variant_id, 'airy-large-print')
            self.assertIn('Module composer sample', panel.preview.toHtml())
            self.assertGreater(panel.metrics_table.currentRow(), -1)
            self.assertTrue(panel.apply_selected())
            QApplication.processEvents()
            self.assertEqual(window.job.content.body_size_pt, 11.5)
            self.assertEqual(window.job.content.columns, 1)
            self.assertEqual(panel.last_applied, 'airy-large-print')
            self.assertIn('Applied Airy large-print', panel.status.text())


class GithubIncrementalUpdateTest(unittest.TestCase):
    def _blob(self, text: str) -> str:
        import hashlib
        payload = text.encode('utf-8')
        return hashlib.sha1(f'blob {len(payload)}\0'.encode('ascii') + payload).hexdigest()

    def _setup(self):
        import os
        from unittest import mock
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        patcher = mock.patch.dict(os.environ, {'MDPRINT_CACHE': str(self.root / 'cache')})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.files = {
            'docs/a.md': '# Alpha\n\nFirst version.\n\n![Pic](pic.png)\n',
            'docs/b.md': '# Beta\n\nSecond chapter.\n',
            'docs/manual.md': '# Manual\n\nManually excluded chapter.\n',
            'docs/pic.png': 'PNG-1',
        }
        self.calls = []

    def _opener(self):
        import json
        files = self.files

        def opener(url):
            self.calls.append(url)
            if url.endswith('/repos/octo/docs'):
                return json.dumps({'full_name': 'octo/docs', 'default_branch': 'main'}).encode()
            if '/git/trees/' in url:
                blobs = {path: self._blob(value) for path, value in files.items()}
                tree = [{'type': 'blob', 'path': path, 'size': len(value.encode()), 'sha': blobs[path]} for path, value in files.items()]
                return json.dumps({'sha': 'tree-' + str(len(files)), 'tree': tree}).encode()
            prefix = 'https://raw.githubusercontent.com/octo/docs/main/'
            if url.startswith(prefix):
                path = url[len(prefix):]
                if path in files:
                    return files[path].encode('utf-8')
            raise AssertionError(url)
        return opener

    def test_preview_and_update_fetch_only_changed_new_files_and_preserve_exclusions(self):
        from mdprint import github_import as gh
        self._setup()
        initial = gh.fetch_repository('octo/docs', mode='all', opener=self._opener(), only=['docs/a.md', 'docs/b.md'], include_assets=True)
        self.assertEqual([Path(p).name for p in initial['files']], ['a.md', 'b.md'])
        self.assertEqual([Path(p).resolve() for p in initial['assets']], [(Path(initial['root']) / 'docs' / 'pic.png').resolve()])
        metadata = json.loads((Path(initial['root']) / '_github.json').read_text(encoding='utf-8'))
        self.assertEqual(metadata['manual_excluded'], ['docs/manual.md'])
        existing = gh.find_existing_import('octo/docs', mode='all')
        self.assertIsNotNone(existing)
        self.calls.clear()
        preview = gh.preview_repository_update('octo/docs', mode='all', opener=self._opener())
        self.assertTrue(preview['existing'])
        self.assertEqual(preview['changes']['added'], [])
        self.assertEqual(preview['changes']['changed'], [])
        self.assertEqual(preview['manual_excluded'], ['docs/manual.md'])
        self.assertFalse(any('raw.githubusercontent.com' in url for url in self.calls))
        # Remote changes: modify a.md and pic.png, remove b.md, add c.md, change manual.md.
        self.files['docs/a.md'] = '# Alpha\n\nSecond version.\n\n![Pic](pic.png)\n'
        self.files['docs/c.md'] = '# Gamma\n\nNew chapter v1.\n'
        self.files['docs/pic.png'] = 'PNG-2'
        self.files['docs/manual.md'] = '# Manual\n\nChanged but still excluded.\n'
        del self.files['docs/b.md']
        self.calls.clear()
        changed_preview = gh.preview_repository_update('octo/docs', mode='all', opener=self._opener())
        self.assertEqual(changed_preview['changes']['added'], ['docs/c.md'])
        self.assertEqual(changed_preview['changes']['changed'], ['docs/a.md'])
        self.assertEqual(changed_preview['changes']['removed'], ['docs/b.md'])
        self.assertEqual(sorted(changed_preview['files_to_fetch']), ['docs/a.md', 'docs/c.md'])
        self.assertFalse(any('raw.githubusercontent.com' in url for url in self.calls))
        update_calls = []
        opener = self._opener()
        def tracking(url):
            update_calls.append(url)
            return opener(url)
        result = gh.update_repository('octo/docs', mode='all', opener=tracking)
        self.assertTrue(result['updated'])
        self.assertEqual([Path(p).name for p in result['files']], ['a.md', 'c.md'])
        self.assertEqual(result['changes']['added'], ['docs/c.md'])
        self.assertEqual(result['changes']['changed'], ['docs/a.md'])
        self.assertEqual(result['changes']['removed'], ['docs/b.md'])
        raw_calls = [url for url in update_calls if 'raw.githubusercontent.com' in url]
        self.assertTrue(any(url.endswith('docs/a.md') for url in raw_calls))
        self.assertTrue(any(url.endswith('docs/c.md') for url in raw_calls))
        self.assertTrue(any(url.endswith('docs/pic.png') for url in raw_calls))
        self.assertFalse(any(url.endswith('docs/b.md') for url in raw_calls))
        self.assertFalse(any(url.endswith('docs/manual.md') for url in raw_calls))
        root = Path(result['root'])
        self.assertIn('Second version.', (root / 'docs' / 'a.md').read_text(encoding='utf-8'))
        self.assertEqual((root / 'docs' / 'pic.png').read_text(encoding='utf-8'), 'PNG-2')
        new_meta = json.loads((root / '_github.json').read_text(encoding='utf-8'))
        self.assertEqual(new_meta['manual_excluded'], ['docs/manual.md'])
        self.assertEqual(new_meta['files'], ['docs/a.md', 'docs/c.md'])
        # A second update finds nothing to download.
        again = gh.update_repository('octo/docs', mode='all', opener=self._opener())
        self.assertFalse(again['updated'])
        self.assertEqual(again['changes']['added'], [])
        self.assertEqual(again['changes']['changed'], [])
        self.assertEqual(again['changes']['removed'], [])
