"""Tests for GitHub topic search, merge-without-breaks defaults and Chinese translation."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from mdprint import github_import as gh
from mdprint import merge, presets, spec, translate, typesetting
from mdprint.cli import main


def _opener(captured):
    def open_url(url):
        captured.append(url)
        if 'api.github.com/search/repositories' in url:
            return json.dumps({'items': [
                {'full_name': 'octo/docs', 'name': 'docs', 'owner': {'login': 'octo'}, 'description': 'Docs',
                 'stargazers_count': 12, 'default_branch': 'main', 'topics': ['markdown', 'print'],
                 'html_url': 'https://github.com/octo/docs'},
            ]}).encode()
        raise AssertionError(url)
    return open_url


class GithubTopicSearchTest(unittest.TestCase):
    def test_parse_search_query_extracts_topic_qualifiers(self):
        parsed = gh.parse_search_query('markdown docs topic:printing #layout', 'cli')
        self.assertEqual(parsed['terms'], ['markdown', 'docs'])
        self.assertEqual(parsed['topics'], ['printing', 'layout', 'cli'])
        self.assertEqual(parsed['q'], 'markdown docs topic:printing topic:layout topic:cli')
        self.assertEqual(gh.normalise_topic('  #Print_Design '), 'print-design')

    def test_search_sends_topic_qualifier_and_returns_topics(self):
        captured = []
        results = gh.search_repositories('markdown', opener=_opener(captured), topic='Print Design')
        url = captured[-1]
        self.assertIn('q=markdown+topic%3Aprint-design', url)
        self.assertEqual(results[0]['topics'], ['markdown', 'print'])
        self.assertTrue(results[0]['full_name'] == 'octo/docs')

    def test_topic_only_query_is_allowed(self):
        captured = []
        results = gh.search_repositories('#docs', opener=_opener(captured))
        self.assertIn('q=topic%3Adocs', captured[-1])
        self.assertEqual(len(results), 1)

    def test_cli_search_passes_topic_and_prints_topics(self):
        import contextlib
        import io
        results = [{'full_name': 'octo/docs', 'description': 'Docs', 'stars': 3, 'topics': ['markdown']}]
        buffer = io.StringIO()
        with mock.patch.object(gh, 'search_repositories', return_value=results) as search:
            with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                code = main(['github', '--search', 'docs', '--topic', 'markdown'])
        self.assertEqual(code, 0)
        self.assertEqual(search.call_args.kwargs.get('topic'), 'markdown')
        self.assertIn('topics: markdown', buffer.getvalue())


class MergeDefaultsTest(unittest.TestCase):
    def test_job_defaults_merge_without_page_breaks(self):
        job = spec.Job()
        self.assertTrue(job.combine)
        self.assertFalse(job.combine_page_break)
        default = presets.default_job()
        self.assertTrue(default.combine)
        self.assertFalse(default.combine_page_break)

    def test_merge_sources_flows_by_default_and_breaks_on_request(self):
        with tempfile.TemporaryDirectory() as folder:
            first = Path(folder) / 'one.md'
            second = Path(folder) / 'two.md'
            first.write_text('# One\n\nFirst body.\n', encoding='utf-8')
            second.write_text('# Two\n\nSecond body.\n', encoding='utf-8')
            flowed = merge.merge_sources([str(first), str(second)])
            self.assertIn('First body.', flowed)
            self.assertIn('Second body.', flowed)
            self.assertNotIn('```pagebreak', flowed)
            broken = merge.merge_sources([str(first), str(second)], page_break=True)
            self.assertIn('```pagebreak', broken)
            job = presets.default_job(); job.inputs = [str(first), str(second)]
            target = merge.merged_markdown(job, Path(folder) / 'merged.md')
            text = target.read_text(encoding='utf-8')
            self.assertNotIn('```pagebreak', text)
            job.combine_page_break = True
            target = merge.merged_markdown(job, Path(folder) / 'merged2.md')
            self.assertIn('```pagebreak', target.read_text(encoding='utf-8'))


class ChineseTranslationTest(unittest.TestCase):
    long_chinese = '# 中文标题\n\n这是一个用于测试自动翻译功能的中文段落，包含足够多的汉字用于检测。\n\n第二段同样包含中文内容，用来确认整篇文档会被翻译成英文。\n'

    def setUp(self):
        self._old_env = os.environ.pop('MDPRINT_TRANSLATE_ZH', None)

    def tearDown(self):
        os.environ.pop('MDPRINT_TRANSLATE_ZH', None)
        if self._old_env is not None:
            os.environ['MDPRINT_TRANSLATE_ZH'] = self._old_env

    def test_detection_skips_short_mixed_text_and_accepts_chinese(self):
        self.assertTrue(translate.needs_translation(self.long_chinese))
        self.assertFalse(translate.needs_translation('مرحبا · 漢字 · Latin text sample'))
        self.assertFalse(translate.needs_translation('short 中文'))
        os.environ['MDPRINT_TRANSLATE_ZH'] = '0'
        self.assertFalse(translate.translation_enabled())
        self.assertFalse(translate.needs_translation(self.long_chinese))

    def test_translation_is_enabled_by_default_and_uses_env_opt_out(self):
        self.assertTrue(translate.translation_enabled())
        with mock.patch.object(translate, 'chat_translate', return_value='# Chinese title\n\nTranslated text.') as chat:
            translated = translate.translate_text(self.long_chinese, use_cache=False)
        self.assertIn('Translated text.', translated)
        chat.assert_called_once()
        os.environ['MDPRINT_TRANSLATE_ZH'] = '0'
        with mock.patch.object(translate, 'chat_translate') as chat:
            self.assertEqual(translate.translate_text(self.long_chinese, use_cache=False), self.long_chinese)
            chat.assert_not_called()

    def test_read_source_translates_chinese_by_default(self):
        with tempfile.TemporaryDirectory() as folder:
            os.environ['MDPRINT_CACHE'] = str(Path(folder) / 'cache')
            try:
                path = Path(folder) / 'cn.md'
                path.write_text(self.long_chinese, encoding='utf-8')
                with mock.patch.object(translate, 'chat_translate', return_value='# Chinese title\n\nTranslated body.') as chat:
                    source = typesetting.read_source([path])
                self.assertIn('Translated body.', source)
                chat.assert_called_once()
                os.environ['MDPRINT_TRANSLATE_ZH'] = '0'
                with mock.patch.object(translate, 'chat_translate') as chat:
                    source = typesetting.read_source([path])
                self.assertIn('中文标题', source)
                chat.assert_not_called()
            finally:
                os.environ.pop('MDPRINT_CACHE', None)

    def test_translation_failure_keeps_source_and_adds_note(self):
        notes = []
        with mock.patch.object(translate, 'chat_translate', side_effect=translate.TranslationUnavailable('offline')):
            result = translate.translate_markdown(self.long_chinese, notes=notes)
        self.assertEqual(result, self.long_chinese)
        self.assertTrue(any('translation unavailable' in note for note in notes))


if __name__ == '__main__':
    unittest.main()
