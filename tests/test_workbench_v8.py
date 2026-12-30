"""Workbench v8 tests: GitHub topic collections/filters and related improvements."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mdprint import github_import as gh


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


if __name__ == '__main__':
    unittest.main()
