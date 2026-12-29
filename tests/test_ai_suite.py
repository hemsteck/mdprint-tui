"""Consolidated behaviour suite: ai (3 original module(s)).
Sources: test_ai_improvements.py, test_ai_module_presets.py, test_ai_styles.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import contextlib
    import io
    import json
    import os
    import tempfile
    from pathlib import Path
    from unittest.mock import patch

    from mdprint import ai_styles, fields, presets
    from mdprint.cli import main
    from mdprint.spec import Job
    def run_cli(*argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(list(argv))
        return (code, out.getvalue())
    class AIPromptPresetTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.addCleanup(self._tmp.cleanup)
            self.path = Path(self._tmp.name) / 'prompts.json'; self._old = os.environ.get('MDPRINT_AI_PROMPTS')
            os.environ['MDPRINT_AI_PROMPTS'] = str(self.path); self.addCleanup(self._restore)
        def _restore(self):
            if self._old is None:
                os.environ.pop('MDPRINT_AI_PROMPTS', None)
            else:
                os.environ['MDPRINT_AI_PROMPTS'] = self._old
        def test_custom_presets_save_replace_find_and_delete(self):
            saved = ai_styles.save_custom_preset('Care letter', 'Warm accessible care letter with clear headings.'); self.assertTrue(saved['custom'])
            self.assertEqual(saved['id'], 'care-letter'); self.assertIn('Care letter', [item['name'] for item in ai_styles.prompt_presets()])
            self.assertEqual(ai_styles.prompt_preset('care-letter')['name'], 'Care letter'); replaced = ai_styles.save_custom_preset('care letter', 'Updated care letter brief.')
            self.assertEqual(replaced['id'], 'care-letter'); self.assertEqual(len(ai_styles.load_custom_presets()), 1)
            self.assertIn('Updated care letter', ai_styles.prompt_preset('Care Letter')['description']); self.assertTrue(ai_styles.delete_custom_preset('care-letter'))
            self.assertFalse(ai_styles.delete_custom_preset('care-letter')); self.assertIsNone(ai_styles.prompt_preset('care-letter'))
            with self.assertRaises(ValueError):
                ai_styles.save_custom_preset('', 'too short')
            with self.assertRaises(ValueError):
                ai_styles.save_custom_preset('X', 'tiny')
        def test_expanded_builtin_prompt_presets_include_workflows(self):
            ids = {item['id'] for item in ai_styles.prompt_presets()}
            for expected in ('care-handout', 'data-appendix', 'newsletter-zine', 'minimal-memo'):
                self.assertIn(expected, ids)
        def test_build_prompt_includes_non_default_current_settings(self):
            job = Job(); fields.set_value(job, 'content.columns', 2)
            fields.set_value(job, 'content.body_size_pt', 11.5); prompt = ai_styles.build_prompt('make it compact', job)
            self.assertIn('CURRENT STYLE SETTINGS', prompt); self.assertIn('content.columns = 2', prompt)
            self.assertIn('content.body_size_pt = 11.5', prompt); self.assertEqual(ai_styles.current_style_settings(Job()), {})
        def test_cli_saves_lists_and_deletes_custom_prompt(self):
            code, out = run_cli('ai-style', '--save-prompt', 'Brief A', 'Warm brief with clear tables.'); self.assertEqual(code, 0)
            self.assertIn('Saved prompt preset: Brief A (brief-a)', out); code, out = run_cli('ai-style', '--list-prompts')
            self.assertEqual(code, 0); self.assertIn('brief-a: Brief A', out)
            code, out = run_cli('ai-style', '--save-prompt', 'Brief B'); self.assertEqual(code, 2)
            self.assertIn('Could not save prompt preset', out); code, out = run_cli('ai-style', '--delete-prompt', 'brief-a')
            self.assertEqual(code, 0); self.assertIn('Deleted prompt preset', out)
            code, out = run_cli('ai-style', '--delete-prompt', 'missing'); self.assertEqual(code, 2)
        def test_cli_base_job_is_loaded_and_forwarded(self):
            job = Job(); job.inputs = [str(self.path.with_suffix('.md'))]
            fields.set_value(job, 'content.columns', 2); job_path = Path(self._tmp.name) / 'base.json'
            job.save(job_path); candidate = {'name': 'AI', 'description': 'd', 'rationale': 'r', 'settings': {'content.columns': 3}, 'warnings': [], 'job': job}
            with patch.object(ai_styles, 'generate_style_candidates', return_value=[candidate]) as gen:
                code, out = run_cli('ai-style', 'make it modern', '--base-job', str(job_path))
            self.assertEqual(code, 0, out); base = gen.call_args.kwargs['base_job']
            self.assertEqual(fields.get_value(base, 'content.columns'), 2); code, out = run_cli('ai-style', 'modern', '--base-job', str(self.path / 'missing.json'))
            self.assertEqual(code, 2); self.assertIn('Could not load base job', out)
    class AIPromptPresetQtTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-ai-qt'])
        def test_dialog_saves_custom_prompt_and_reloads_choices(self):
            from mdprint.qt_gui.ai_styles import AIStyleDialog
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'prompts.json'
                with patch.dict(os.environ, {'MDPRINT_AI_PROMPTS': str(path), 'QT_QPA_PLATFORM': 'offscreen'}):
                    dialog = AIStyleDialog(None, Job()); self.addCleanup(dialog.deleteLater)
                    dialog.description.setPlainText('Accessible handout with warm serif tones.')
                    with patch('mdprint.qt_gui.ai_styles.QInputDialog.getText', return_value=('My Brief', True)):
                        self.assertEqual(dialog.save_prompt(), 'my-brief')
                    self.assertGreaterEqual(dialog.prompt_choice.findText('My Brief'), 0); self.assertIn('Saved prompt preset', dialog.status.text())
    return [AIPromptPresetTest, AIPromptPresetQtTest]
expose(globals(), _load_1())
def _load_2():
    import contextlib
    import io
    import json
    import os
    import tempfile
    from pathlib import Path
    from unittest.mock import patch

    from mdprint import ai_styles as ai
    from mdprint import fields, presets
    from mdprint.cli import main
    from mdprint.spec import Job
    def run_cli(*argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(list(argv))
        return (code, out.getvalue())
    def reply(payload: dict) -> dict:
        return {'choices': [{'message': {'content': json.dumps(payload)}}]}
    class AIModulePresetTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.addCleanup(self._tmp.cleanup)
            self._old = {key: os.environ.get(key) for key in ('MDPRINT_PRESETS', 'MDPRINT_AI_HISTORY')}; os.environ['MDPRINT_PRESETS'] = str(Path(self._tmp.name) / 'presets.json')
            os.environ['MDPRINT_AI_HISTORY'] = str(Path(self._tmp.name) / 'history.json'); self.addCleanup(self._restore)
        def _restore(self):
            for key, value in self._old.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        def test_module_generation_filters_out_of_scope_settings(self):
            payload = {'name': 'Crisp tables', 'description': 'Ruled tables', 'rationale': 'Readable rows', 'settings': {'content.table_rules': 'all', 'content.table_banding': 'shade', 'content.body_size_pt': 13}}
            with patch.object(ai, '_post_json', return_value=reply(payload)):
                result = ai.generate_module_preset('tables', 'crisp ruled tables', base_job=Job())
            self.assertEqual(result['module'], 'tables'); self.assertEqual(result['settings'], {'content.table_rules': 'all', 'content.table_banding': 'shade'})
            self.assertTrue(any(('Out-of-scope' in warning for warning in result['warnings']))); self.assertEqual(result['job'].__dict__.get('_preset_fields'), frozenset({'content.table_rules', 'content.table_banding'}))
        def test_module_prompt_and_apply_scope(self):
            job = Job(); fields.set_value(job, 'content.code_block_pt', 9.0)
            prompt = ai.build_module_prompt('code', 'dense code', job); self.assertIn('Module scope: code', prompt)
            self.assertIn('content.code_block_pt = 9.0', prompt); scoped, applied, warnings = ai.apply_ai_module_settings(job, 'code', {'content.code_block_pt': 8.5, 'content.table_rules': 'all'})
            self.assertEqual(applied, {'content.code_block_pt': 8.5}); self.assertTrue(warnings)
            with self.assertRaises(ValueError):
                ai.generate_module_preset('nope', 'x', base_job=job)
        def test_module_saved_as_module_preset_composes_only_its_scope(self):
            payload = {'name': 'Crisp tables', 'description': 'Ruled tables', 'rationale': 'Readable rows', 'settings': {'content.table_rules': 'all', 'content.table_banding': 'off'}}
            with patch.object(ai, '_post_json', return_value=reply(payload)):
                result = ai.generate_module_preset('tables', 'crisp ruled tables', base_job=Job())
            presets.save_preset('AI Tables', result['job'], kind='format', module='tables'); recipe = presets.get_preset('AI Tables')
            self.assertEqual(presets.style_module(recipe), 'tables'); self.assertEqual(set(presets.as_blob(recipe).get('content', {})), {'table_rules', 'table_banding'})
            base = Job(); base.content.table_rules = 'none'
            base.content.body_size_pt = 10.0; composed, changes = presets.compose_module(base, recipe)
            self.assertEqual(composed.content.table_rules, 'all'); self.assertEqual(composed.content.table_banding, 'off')
            self.assertEqual(composed.content.body_size_pt, 10.0); self.assertTrue(changes)
        def test_module_result_history_and_refinement_keep_scope(self):
            first_payload = {'name': 'Code style', 'description': 'd', 'rationale': 'r', 'settings': {'content.code_block_pt': 8.5}}
            with patch.object(ai, '_post_json', return_value=reply(first_payload)):
                result = ai.generate_module_preset('code', 'compact code', base_job=Job())
            ai.record_history(result); entry = ai.load_history()[0]
            self.assertEqual(entry['module'], 'code'); restored = ai.restore_history_entry(entry)
            self.assertEqual(restored['module'], 'code'); self.assertEqual(restored['settings'], {'content.code_block_pt': 8.5})
            refined_payload = {'name': 'Code style', 'description': 'd', 'rationale': 'r', 'settings': {'content.code_block_pt': 9.5, 'content.table_rules': 'all'}}
            with patch.object(ai, '_post_json', return_value=reply(refined_payload)):
                refined = ai.refine_style_preset(result, 'slightly larger', base_job=Job())
            self.assertEqual(refined['module'], 'code'); self.assertEqual(refined['settings'], {'content.code_block_pt': 9.5})
        def test_candidates_generate_distinct_module_briefs(self):
            calls = []
            def fake(module, description, **kwargs):
                calls.append((module, description)); index = len(calls)
                return {'name': f'C{index}', 'description': 'd', 'rationale': 'r', 'module': module, 'settings': {'content.table_rules': 'all'}, 'warnings': [], 'job': Job()}
            with patch.object(ai, 'generate_module_preset', side_effect=fake):
                candidates = ai.generate_module_candidates('tables', 'ruled tables', count=3)
            self.assertEqual([c['candidate'] for c in candidates], [1, 2, 3]); self.assertEqual([c['module'] for c in candidates], ['tables'] * 3)
            self.assertEqual(calls[0][1], 'ruled tables'); self.assertIn('alternative #2', calls[1][1])
        def test_cli_module_generation_and_save_forwards_module(self):
            job = Job(); candidate = {'name': 'AI Tables', 'description': 'd', 'rationale': 'r', 'module': 'tables', 'settings': {'content.table_rules': 'all'}, 'warnings': [], 'job': job, 'candidate': 1}
            with patch.object(ai, 'generate_module_candidates', return_value=[candidate]) as gen, patch.object(presets, 'save_preset', return_value=Path('store.json')) as save, patch.object(presets, 'all_presets', return_value={}):
                code, out = run_cli('ai-style', '--module', 'tables', 'make crisp tables', '--save', '--name', 'AI Tables', '--json')
            self.assertEqual(code, 0, out); self.assertEqual(gen.call_args.args[0], 'tables')
            self.assertEqual(save.call_args.kwargs['module'], 'tables'); payload = json.loads(out)
            self.assertEqual(payload['module'], 'tables'); self.assertEqual(payload['saved_name'], 'AI Tables')
            with patch.object(ai, 'generate_module_candidates', side_effect=ai.AIResponseError('bad')):
                code, out = run_cli('ai-style', '--module', 'tables', 'x')
            self.assertEqual(code, 2); self.assertIn('AI style failed', out)
    class AIModuleQtTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-ai-module-qt'])
        def test_dialog_exposes_module_scope_and_saves_module(self):
            from mdprint.qt_gui.ai_styles import AIStyleDialog
            dialog = AIStyleDialog(None, Job()); self.addCleanup(dialog.deleteLater)
            self.assertEqual(dialog.module_choice.itemData(0), ''); self.assertGreaterEqual(dialog.module_choice.findData('tables'), 1)
            self.assertGreaterEqual(dialog.module_choice.findData('code'), 1); dialog.preset_name.setText('AI Tables')
            dialog.generated = {'name': 'AI Tables', 'description': 'd', 'rationale': 'r', 'module': 'tables', 'settings': {'content.table_rules': 'all'}, 'warnings': [], 'job': Job()}
            with patch('mdprint.qt_gui.ai_styles.presets.all_presets', return_value={}), patch('mdprint.qt_gui.ai_styles.presets.save_preset', return_value=Path('store.json')) as save:
                dialog.save_preset()
            self.assertEqual(save.call_args.kwargs['module'], 'tables')
    return [AIModulePresetTest, AIModuleQtTest]
expose(globals(), _load_2())
def _load_3():
    import json
    import os
    from unittest.mock import patch

    from mdprint import ai_styles as ai
    from mdprint import fields, presets
    from mdprint.spec import Job
    def _reply(payload: dict) -> bytes:
        return json.dumps({'choices': [{'message': {'content': json.dumps(payload)}}]}).encode()
    class PromptAndHistoryTest(unittest.TestCase):
        def test_prompt_presets_are_listed_and_found_by_id_or_name(self):
            listed = ai.prompt_presets(); self.assertGreaterEqual(len(listed), 4)
            self.assertEqual(ai.prompt_preset('warm-academic')['name'], 'Warm academic handout'); self.assertEqual(ai.prompt_preset('WARM ACADEMIC HANDOUT')['id'], 'warm-academic')
            self.assertIsNone(ai.prompt_preset('not-there'))
        def test_generation_history_is_bounded_restorable_and_never_stores_secrets(self):
            import tempfile
            from pathlib import Path
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'history.json'
                with patch.dict(os.environ, {'MDPRINT_AI_HISTORY': str(path)}, clear=False):
                    self.assertEqual(ai.load_history(), []); result = {'name': 'Warm', 'description': 'Warm handout', 'rationale': 'why', 'request': 'warm', 'settings': {'content.body_size_pt': 11, 'content.justify': True}, 'warnings': [], 'model': 'm', 'base_url': 'http://local/v1', 'job': Job(), 'api_key': 'must-not-save'}
                    first = ai.record_history(result); second = ai.record_history({**result, 'name': 'Second'})
                    entries = ai.load_history(); self.assertEqual([item['name'] for item in entries], ['Second', 'Warm'])
                    self.assertEqual(first['timestamp'], entries[1]['timestamp']); self.assertEqual(second['name'], 'Second')
                    raw = path.read_text(encoding='utf-8'); self.assertNotIn('api_key', raw)
                    self.assertNotIn('must-not-save', raw); restored = ai.restore_history_entry(entries[1])
                    self.assertEqual(restored['name'], 'Warm'); self.assertEqual(restored['job'].content.body_size_pt, 11)
                    self.assertTrue(restored['job'].content.justify)
                    for index in range(ai.HISTORY_LIMIT + 5):
                        ai.record_history({**result, 'name': f'Item {index}'})
                    self.assertEqual(len(ai.load_history()), ai.HISTORY_LIMIT); self.assertEqual(ai.load_history()[0]['name'], f'Item {ai.HISTORY_LIMIT + 4}')
                    path.write_text('{broken', encoding='utf-8'); self.assertEqual(ai.load_history(), [])
    class ProviderStoreTest(unittest.TestCase):
        def setUp(self):
            import tempfile
            from pathlib import Path
            self._tmp = tempfile.TemporaryDirectory(); self.addCleanup(self._tmp.cleanup)
            self.path = Path(self._tmp.name) / 'ai-providers.json'; self._old = os.environ.get('MDPRINT_AI_PROVIDERS')
            self.addCleanup(self._restore); os.environ['MDPRINT_AI_PROVIDERS'] = str(self.path)
        def _restore(self):
            if self._old is None:
                os.environ.pop('MDPRINT_AI_PROVIDERS', None)
            else:
                os.environ['MDPRINT_AI_PROVIDERS'] = self._old
        def test_provider_profiles_save_with_key_hide_it_in_lists_and_can_be_deleted(self):
            from mdprint import ai_providers
            self.assertEqual(ai_providers.list_providers(), []); ai_providers.save_provider('OpenAI', 'https://api.openai.com/v1', 'gpt-4o-mini', 'sk-saved')
            ai_providers.save_provider('Local', 'http://127.0.0.1:11434/v1', 'llama3.2', '', activate=False); items = ai_providers.list_providers()
            self.assertEqual([item['name'] for item in items], ['OpenAI', 'Local']); self.assertTrue(items[0]['has_key'])
            self.assertNotIn('api_key', items[0]); self.assertNotIn('sk-saved', json.dumps(items))
            profile = ai_providers.get_provider('OpenAI'); self.assertEqual(profile['api_key'], 'sk-saved')
            self.assertEqual(ai_providers.active_provider(), 'OpenAI'); self.assertEqual(ai_providers.active_config()['model'], 'gpt-4o-mini')
            with patch.dict(os.environ, {'MDPRINT_AI_PROVIDERS': str(self.path)}, clear=True):
                config = ai.ai_config()
            self.assertEqual(config['base_url'], 'https://api.openai.com/v1'); self.assertEqual(config['model'], 'gpt-4o-mini')
            self.assertEqual(config['api_key'], 'sk-saved'); self.assertTrue(ai_providers.set_active_provider('Local'))
            self.assertEqual(ai_providers.active_provider(), 'Local'); self.assertFalse(ai_providers.delete_provider('missing'))
            self.assertTrue(ai_providers.delete_provider('Local')); self.assertEqual(ai_providers.active_provider(), '')
            with self.assertRaises(ValueError):
                ai_providers.save_provider('', 'https://x/v1', 'm', 'k')
        def test_list_models_sorts_ids_and_reports_protocol_errors(self):
            seen = {}
            def opener(url, payload):
                seen['url'] = url; seen['payload'] = payload
                return json.dumps({'data': [{'id': 'gpt-z'}, {'id': 'GPT-a'}, {'id': 'gpt-z'}, {'name': 'alt'}]}).encode()
            models = ai.list_models(base_url='https://api.openai.com/v1', api_key='sk-test', opener=opener); self.assertEqual(seen['url'], 'https://api.openai.com/v1/models')
            self.assertIsNone(seen['payload']); self.assertEqual(models, sorted({'gpt-z', 'GPT-a', 'alt'}, key=str.lower))
            with self.assertRaises(ai.AIResponseError):
                ai.list_models(base_url='https://x/v1', opener=lambda _u, _p: b'{"data": []}')
            with self.assertRaises(ai.AIResponseError):
                ai.list_models(base_url='https://x/v1', opener=lambda _u, _p: b'not json')
            def fail(_url, _payload):
                raise OSError('refused')
            with self.assertRaises(ai.AIUnavailable):
                ai.list_models(base_url='https://x/v1', opener=fail)
    class AIConfigTest(unittest.TestCase):
        def test_env_configuration_prefers_mdprint_and_falls_back_to_ollama(self):
            with patch.dict(os.environ, {}, clear=True):
                config = ai.ai_config()
            self.assertEqual(config['base_url'], ai.DEFAULT_OLLAMA_URL); self.assertEqual(config['model'], ai.DEFAULT_OLLAMA_MODEL)
            self.assertEqual(config['endpoint'], ai.DEFAULT_OLLAMA_URL + '/chat/completions'); env = {'MDPRINT_AI_BASE_URL': 'http://localhost:9000/v1', 'MDPRINT_AI_MODEL': 'my-model', 'MDPRINT_AI_API_KEY': 'k'}
            with patch.dict(os.environ, env, clear=True):
                config = ai.ai_config()
            self.assertEqual(config['endpoint'], 'http://localhost:9000/v1/chat/completions'); self.assertEqual(config['model'], 'my-model')
            self.assertEqual(config['api_key'], 'k')
        def test_explicit_values_win(self):
            config = ai.ai_config(base_url='https://api.openai.com/v1', model='gpt-test'); self.assertEqual(config['endpoint'], 'https://api.openai.com/v1/chat/completions')
            self.assertEqual(config['model'], 'gpt-test')
        def test_catalogue_contains_style_keys_but_no_identity_keys(self):
            catalogue = ai.style_catalogue_text(); self.assertIn('content.body_size_pt', catalogue)
            self.assertIn('content.table_repeat_headers', catalogue); self.assertIn('css.var.mdp-h1-bg', catalogue)
            self.assertNotIn('css.style_id', catalogue); self.assertNotIn('sheet.paper', catalogue)
    class AIStudioTest(unittest.TestCase):
        def test_prompt_contains_description_catalogue_and_variables(self):
            prompt = ai.build_prompt('warm academic handout', Job()); self.assertIn('warm academic handout', prompt)
            self.assertIn('content.body_size_pt', prompt); self.assertIn('css.var.mdp-h1-bg', prompt)
        def test_generate_applies_valid_settings_and_ignores_invalid_ones(self):
            seen = {}
            def opener(url, payload):
                seen['url'] = url; seen['payload'] = payload
                return _reply({'name': 'Warm Academic', 'description': 'Serif handout with navy accents', 'rationale': 'Set the body in a serif, add lead and blue headings.', 'settings': {'content.body_size_pt': 10.5, 'content.body_font': 'Georgia, serif', 'content.justify': True, 'content.table_repeat_headers': False, 'content.measure': '46em', 'css.var.mdp-h1-bg': '#123a63', '--mdp-h1-fg': 'navy', 'css.style_id': 'forbidden', 'content.not_a_setting': 'ignored', 'content.hyphenate': 'maybe'}})
            result = ai.generate_style_preset('warm academic handout', base_job=Job(), base_url='http://local.test/v1', model='test-model', opener=opener); self.assertEqual(seen['url'], 'http://local.test/v1/chat/completions')
            self.assertEqual(seen['payload']['model'], 'test-model'); self.assertEqual(seen['payload']['messages'][1]['role'], 'user')
            self.assertEqual(result['name'], 'Warm Academic'); self.assertEqual(result['settings']['content.body_size_pt'], 10.5)
            self.assertEqual(result['job'].content.body_size_pt, 10.5); self.assertEqual(result['job'].content.body_font, 'Georgia, serif')
            self.assertTrue(result['job'].content.justify); self.assertFalse(result['job'].content.table_repeat_headers)
            self.assertEqual(result['job'].css.variables['--mdp-h1-bg'], '#123a63'); self.assertEqual(result['job'].css.variables['--mdp-h1-fg'], 'navy')
            self.assertEqual(result['job'].css.style_id, Job().css.style_id); self.assertNotIn('content.hyphenate', result['settings'])
            self.assertTrue(any(('not_a_setting' in warning for warning in result['warnings']))); self.assertTrue(any(('css.style_id' in warning for warning in result['warnings'])))
            self.assertTrue(any(('content.hyphenate' in warning for warning in result['warnings'])))
        def test_code_fenced_reply_is_parsed(self):
            def opener(_url, _payload):
                content = 'Here you go:\n```json\n' + json.dumps({'name': 'Mono notes', 'settings': {'content.mono_font': 'Go Mono'}}) + '\n```'; return json.dumps({'choices': [{'message': {'content': content}}]}).encode()
            result = ai.generate_style_preset('monospace notes', base_job=Job(), base_url='http://local/v1', opener=opener); self.assertEqual(result['job'].content.mono_font, 'Go Mono')
        def test_unreachable_endpoint_is_ai_unavailable(self):
            def opener(_url, _payload):
                raise OSError('connection refused')
            with self.assertRaises(ai.AIUnavailable):
                ai.generate_style_preset('modern report', base_job=Job(), base_url='http://local/v1', model='m', opener=opener)
        def test_bad_or_empty_response_is_an_ai_error(self):
            def bad_json(_url, _payload):
                return json.dumps({'choices': [{'message': {'content': 'not json'}}]}).encode()
            with self.assertRaises(ai.AIResponseError):
                ai.generate_style_preset('modern report', base_job=Job(), base_url='http://local/v1', opener=bad_json)
            def empty_settings(_url, _payload):
                return _reply({'name': 'Nothing', 'settings': {'content.nope': 1}})
            with self.assertRaises(ai.AIResponseError):
                ai.generate_style_preset('modern report', base_job=Job(), base_url='http://local/v1', opener=empty_settings)
        def test_refine_sends_previous_proposal_and_feedback_and_keeps_base_settings(self):
            first = ai.generate_style_preset('warm academic handout', base_job=Job(), base_url='http://local.test/v1', model='test-model', opener=lambda _url, _payload: _reply({'name': 'Warm', 'description': 'Warm', 'rationale': 'why', 'settings': {'content.body_size_pt': 10.5, 'content.justify': True}})); seen = {}
            def opener(url, payload):
                seen['payload'] = payload; return _reply({'name': 'Warmer', 'settings': {'css.var.mdp-h1-bg': '#8b2e1f', 'content.body_size_pt': 11}})
            refined = ai.refine_style_preset(first, 'use a warmer accent and slightly larger body', base_job=Job(), base_url='http://local.test/v1', model='test-model', opener=opener); messages = seen['payload']['messages']
            self.assertEqual(messages[2]['role'], 'assistant'); self.assertIn('content.body_size_pt', messages[2]['content'])
            self.assertIn('warmer accent', messages[3]['content']); self.assertEqual(refined['name'], 'Warmer')
            self.assertEqual(refined['revision'], 1); self.assertEqual(refined['feedback'], 'use a warmer accent and slightly larger body')
            self.assertEqual(refined['settings']['css.var.mdp-h1-bg'], '#8b2e1f'); self.assertEqual(refined['job'].css.variables['--mdp-h1-bg'], '#8b2e1f')
            self.assertEqual(refined['job'].content.body_size_pt, 11); self.assertTrue(refined['job'].content.justify)
            self.assertIn('Refinement 1', ai.describe_result(refined))
        def test_refine_rejects_empty_feedback_or_missing_previous(self):
            with self.assertRaises(ValueError):
                ai.refine_style_preset({}, 'tighter')
            with self.assertRaises(ValueError):
                ai.refine_style_preset({'settings': {}}, 'x')
        def test_candidates_are_distinct_and_compared_setting_by_setting(self):
            briefs = []
            def fake_generate(description, **kwargs):
                briefs.append(description); index = len(briefs)
                return {'name': f'Style {index}', 'description': f'desc {index}', 'rationale': 'why', 'request': description, 'settings': {'content.body_size_pt': 10 + index, 'content.justify': True}, 'warnings': [], 'job': Job(), 'model': 'm', 'base_url': 'u'}
            with patch.object(ai, 'generate_style_preset', side_effect=fake_generate):
                candidates = ai.generate_style_candidates('warm handout', count=3)
            self.assertEqual(len(candidates), 3); self.assertEqual(briefs[0], 'warm handout')
            self.assertIn('alternative #2', briefs[1]); self.assertIn('alternative #3', briefs[2])
            self.assertEqual([c['candidate'] for c in candidates], [1, 2, 3]); self.assertEqual([c['request'] for c in candidates], ['warm handout'] * 3)
            rows = ai.comparison_rows(candidates); size = next((row for row in rows if row['key'] == 'content.body_size_pt'))
            self.assertEqual(size['values'], ['11', '12', '13']); self.assertTrue(size['differs'])
            self.assertEqual(size['label'], 'Body size (pt)'); justify = next((row for row in rows if row['key'] == 'content.justify'))
            self.assertEqual(justify['values'], ['True', 'True', 'True']); self.assertFalse(justify['differs'])
            text = ai.describe_candidates(candidates); self.assertIn('Candidate 1: Style 1', text)
            self.assertIn('Candidate 2: Style 2', text); self.assertIn('Candidate 3: Style 3', text)
            self.assertIn('* Body size (pt)', text)
        def test_candidate_count_is_clamped_to_three_through_four(self):
            calls = []
            def fake_generate(description, **kwargs):
                calls.append(description); return {'name': 'S', 'description': '', 'rationale': '', 'request': description, 'settings': {'content.justify': True}, 'warnings': [], 'job': Job()}
            with patch.object(ai, 'generate_style_preset', side_effect=fake_generate):
                self.assertEqual(len(ai.generate_style_candidates('brief', count=1)), 3); self.assertEqual(len(ai.generate_style_candidates('brief', count=9)), 4)
                self.assertEqual(ai.CANDIDATE_COUNT, 3)
        def test_describe_result_lists_labels_and_warnings(self):
            result = {'name': 'Warm', 'description': 'desc', 'rationale': 'why', 'settings': {'content.body_size_pt': 10}, 'warnings': ['note'], 'model': 'test-model'}; text = ai.describe_result(result)
            self.assertIn('Name: Warm', text); self.assertIn('Body size', text)
            self.assertIn('note', text); self.assertIn('test-model', text)
        def test_generated_job_can_be_saved_as_a_style_preset_layout(self):
            result = ai.apply_ai_settings(Job(), {'content.body_size_pt': 11, 'content.justify': True}); job, applied, warnings = result
            self.assertEqual(applied['content.body_size_pt'], 11); self.assertTrue(job.content.justify)
            self.assertEqual(warnings, [])
    class _HaveQt:
        @staticmethod
        def check():
            import importlib.util
            try:
                return importlib.util.find_spec('PySide6.QtWidgets') is not None
            except ModuleNotFoundError:
                return False
    @unittest.skipUnless(_HaveQt.check(), 'install mdprint[qt] for the Qt candidate tests')
    class AICandidateDialogTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-ai-test'])
        def _candidate(self, name, size):
            return {'name': name, 'description': f'desc {name}', 'rationale': 'why', 'settings': {'content.body_size_pt': size, 'content.justify': True}, 'warnings': [], 'job': Job()}
        def test_prompt_preset_and_history_dialog(self):
            import tempfile
            from pathlib import Path

            from mdprint.qt_gui.ai_history import AIHistoryDialog
            from mdprint.qt_gui.ai_styles import AIStyleDialog
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'history.json'
                with patch.dict(os.environ, {'MDPRINT_AI_HISTORY': str(path)}):
                    style_dialog = AIStyleDialog(None, Job()); self.addCleanup(style_dialog.deleteLater)
                    self.assertGreater(style_dialog.prompt_choice.count(), 1); style_dialog.prompt_choice.setCurrentIndex(1)
                    self.assertTrue(style_dialog.description.toPlainText().strip()); result = {'name': 'Stored', 'description': 'Stored look', 'rationale': 'why', 'request': 'stored look', 'settings': {'content.body_size_pt': 10.5}, 'warnings': [], 'model': 'm', 'base_url': 'u', 'job': Job()}
                    ai.record_history(result); dialog = AIHistoryDialog(None)
                    self.addCleanup(dialog.deleteLater); self.assertEqual(dialog.table.rowCount(), 1)
                    dialog.table.selectRow(0); self.app.processEvents()
                    self.assertTrue(dialog.use_button.isEnabled()); self.assertEqual(dialog.selected_result()['name'], 'Stored')
                    self.assertIn('Name: Stored', dialog.preview.toPlainText())
        def test_provider_save_and_fetch_models_in_dialog(self):
            import tempfile
            from pathlib import Path

            from mdprint.qt_gui.ai_styles import AIStyleDialog
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'providers.json'
                with patch.dict(os.environ, {'MDPRINT_AI_PROVIDERS': str(path)}):
                    dialog = AIStyleDialog(None, Job()); self.addCleanup(dialog.deleteLater)
                    dialog.base_url.setText('https://api.openai.com/v1'); dialog.model.setCurrentText('gpt-4o-mini')
                    dialog.api_key.setText('sk-ui-key'); dialog.provider_name.setText('My OpenAI')
                    dialog.save_provider(); self.assertIn('Saved provider', dialog.status.text())
                    self.assertGreater(dialog.provider.count(), 1)
                    from mdprint import ai_providers
                    saved = ai_providers.get_provider('My OpenAI'); self.assertEqual(saved['api_key'], 'sk-ui-key')
                    self.assertNotIn('sk-ui-key', dialog.provider.currentText())
                    with patch.object(ai, 'list_models', return_value=['gpt-4o', 'gpt-4o-mini']):
                        dialog.fetch_models()
                    self.assertEqual([dialog.model.itemText(i) for i in range(dialog.model.count())], ['gpt-4o', 'gpt-4o-mini']); self.assertEqual(dialog.model.currentText(), 'gpt-4o-mini')
                    self.assertIn('Fetched 2 model', dialog.status.text())
        def test_candidate_dialog_highlights_differences_and_picks_second(self):
            from mdprint.qt_gui.ai_styles import AICandidateDialog
            dialog = AICandidateDialog(None, [self._candidate('One', 10), self._candidate('Two', 11)]); self.addCleanup(dialog.deleteLater)
            self.assertEqual(dialog.table.columnCount(), 3); self.assertEqual(dialog.table.rowCount(), 2)
            self.assertEqual(dialog.selected_candidate()['name'], 'One'); dialog.picker.setCurrentIndex(1)
            self.assertEqual(dialog.selected_candidate()['name'], 'Two'); self.assertIn('Name: Two', dialog.preview.toPlainText())
            self.assertIn('content.body_size_pt', dialog.table.item(0, 0).text()); self.assertEqual(dialog.table.item(0, 1).background().color().name(), '#ffecb3')
            self.assertNotEqual(dialog.table.item(1, 1).text(), ''); self.assertNotEqual(dialog.table.item(1, 1).background().color().name(), '#ffecb3')
    return [PromptAndHistoryTest, ProviderStoreTest, AIConfigTest, AIStudioTest, _HaveQt, AICandidateDialogTest]
expose(globals(), _load_3())
