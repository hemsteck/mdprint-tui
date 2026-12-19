"""AI style preset generation: request shape, validation and config resolution."""
from __future__ import annotations

import json
import os
import unittest
from unittest.mock import patch

from mdprint import ai_styles as ai
from mdprint import fields, presets
from mdprint.spec import Job


def _reply(payload: dict) -> bytes:
    return json.dumps({"choices": [{"message": {"content": json.dumps(payload)}}]}).encode()


class PromptAndHistoryTest(unittest.TestCase):
    def test_prompt_presets_are_listed_and_found_by_id_or_name(self):
        listed = ai.prompt_presets()
        self.assertGreaterEqual(len(listed), 4)
        self.assertEqual(ai.prompt_preset("warm-academic")["name"], "Warm academic handout")
        self.assertEqual(ai.prompt_preset("WARM ACADEMIC HANDOUT")["id"], "warm-academic")
        self.assertIsNone(ai.prompt_preset("not-there"))

    def test_generation_history_is_bounded_restorable_and_never_stores_secrets(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.json"
            with patch.dict(os.environ, {"MDPRINT_AI_HISTORY": str(path)}, clear=False):
                self.assertEqual(ai.load_history(), [])
                result = {"name": "Warm", "description": "Warm handout", "rationale": "why",
                          "request": "warm", "settings": {"content.body_size_pt": 11,
                                                          "content.justify": True},
                          "warnings": [], "model": "m", "base_url": "http://local/v1",
                          "job": Job(), "api_key": "must-not-save"}
                first = ai.record_history(result)
                second = ai.record_history({**result, "name": "Second"})
                entries = ai.load_history()
                self.assertEqual([item["name"] for item in entries], ["Second", "Warm"])
                self.assertEqual(first["timestamp"], entries[1]["timestamp"])
                self.assertEqual(second["name"], "Second")
                raw = path.read_text(encoding="utf-8")
                self.assertNotIn("api_key", raw)
                self.assertNotIn("must-not-save", raw)
                restored = ai.restore_history_entry(entries[1])
                self.assertEqual(restored["name"], "Warm")
                self.assertEqual(restored["job"].content.body_size_pt, 11)
                self.assertTrue(restored["job"].content.justify)
                for index in range(ai.HISTORY_LIMIT + 5):
                    ai.record_history({**result, "name": f"Item {index}"})
                self.assertEqual(len(ai.load_history()), ai.HISTORY_LIMIT)
                self.assertEqual(ai.load_history()[0]["name"],
                                 f"Item {ai.HISTORY_LIMIT + 4}")
                path.write_text("{broken", encoding="utf-8")
                self.assertEqual(ai.load_history(), [])


class ProviderStoreTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "ai-providers.json"
        self._old = os.environ.get("MDPRINT_AI_PROVIDERS")
        self.addCleanup(self._restore)
        os.environ["MDPRINT_AI_PROVIDERS"] = str(self.path)

    def _restore(self):
        if self._old is None:
            os.environ.pop("MDPRINT_AI_PROVIDERS", None)
        else:
            os.environ["MDPRINT_AI_PROVIDERS"] = self._old

    def test_provider_profiles_save_with_key_hide_it_in_lists_and_can_be_deleted(self):
        from mdprint import ai_providers
        self.assertEqual(ai_providers.list_providers(), [])
        ai_providers.save_provider("OpenAI", "https://api.openai.com/v1",
                                   "gpt-4o-mini", "sk-saved")
        ai_providers.save_provider("Local", "http://127.0.0.1:11434/v1",
                                   "llama3.2", "", activate=False)
        items = ai_providers.list_providers()
        self.assertEqual([item["name"] for item in items], ["OpenAI", "Local"])
        self.assertTrue(items[0]["has_key"])
        self.assertNotIn("api_key", items[0])
        self.assertNotIn("sk-saved", json.dumps(items))
        profile = ai_providers.get_provider("OpenAI")
        self.assertEqual(profile["api_key"], "sk-saved")
        self.assertEqual(ai_providers.active_provider(), "OpenAI")
        self.assertEqual(ai_providers.active_config()["model"], "gpt-4o-mini")
        with patch.dict(os.environ, {"MDPRINT_AI_PROVIDERS": str(self.path)}, clear=True):
            config = ai.ai_config()
        self.assertEqual(config["base_url"], "https://api.openai.com/v1")
        self.assertEqual(config["model"], "gpt-4o-mini")
        self.assertEqual(config["api_key"], "sk-saved")
        self.assertTrue(ai_providers.set_active_provider("Local"))
        self.assertEqual(ai_providers.active_provider(), "Local")
        self.assertFalse(ai_providers.delete_provider("missing"))
        self.assertTrue(ai_providers.delete_provider("Local"))
        self.assertEqual(ai_providers.active_provider(), "")
        with self.assertRaises(ValueError):
            ai_providers.save_provider("", "https://x/v1", "m", "k")

    def test_list_models_sorts_ids_and_reports_protocol_errors(self):
        seen = {}

        def opener(url, payload):
            seen["url"] = url
            seen["payload"] = payload
            return json.dumps({"data": [{"id": "gpt-z"}, {"id": "GPT-a"},
                                        {"id": "gpt-z"}, {"name": "alt"}]}).encode()

        models = ai.list_models(base_url="https://api.openai.com/v1",
                                api_key="sk-test", opener=opener)
        self.assertEqual(seen["url"], "https://api.openai.com/v1/models")
        self.assertIsNone(seen["payload"])
        self.assertEqual(models, sorted({"gpt-z", "GPT-a", "alt"}, key=str.lower))
        with self.assertRaises(ai.AIResponseError):
            ai.list_models(base_url="https://x/v1", opener=lambda _u, _p: b'{"data": []}')
        with self.assertRaises(ai.AIResponseError):
            ai.list_models(base_url="https://x/v1", opener=lambda _u, _p: b"not json")
        def fail(_url, _payload):
            raise OSError("refused")
        with self.assertRaises(ai.AIUnavailable):
            ai.list_models(base_url="https://x/v1", opener=fail)


class AIConfigTest(unittest.TestCase):
    def test_env_configuration_prefers_mdprint_and_falls_back_to_ollama(self):
        with patch.dict(os.environ, {}, clear=True):
            config = ai.ai_config()
        self.assertEqual(config["base_url"], ai.DEFAULT_OLLAMA_URL)
        self.assertEqual(config["model"], ai.DEFAULT_OLLAMA_MODEL)
        self.assertEqual(config["endpoint"], ai.DEFAULT_OLLAMA_URL + "/chat/completions")
        env = {"MDPRINT_AI_BASE_URL": "http://localhost:9000/v1", "MDPRINT_AI_MODEL": "my-model",
               "MDPRINT_AI_API_KEY": "k"}
        with patch.dict(os.environ, env, clear=True):
            config = ai.ai_config()
        self.assertEqual(config["endpoint"], "http://localhost:9000/v1/chat/completions")
        self.assertEqual(config["model"], "my-model")
        self.assertEqual(config["api_key"], "k")

    def test_explicit_values_win(self):
        config = ai.ai_config(base_url="https://api.openai.com/v1", model="gpt-test")
        self.assertEqual(config["endpoint"], "https://api.openai.com/v1/chat/completions")
        self.assertEqual(config["model"], "gpt-test")

    def test_catalogue_contains_style_keys_but_no_identity_keys(self):
        catalogue = ai.style_catalogue_text()
        self.assertIn("content.body_size_pt", catalogue)
        self.assertIn("content.table_repeat_headers", catalogue)
        self.assertIn("css.var.mdp-h1-bg", catalogue)
        self.assertNotIn("css.style_id", catalogue)
        self.assertNotIn("sheet.paper", catalogue)


class AIStudioTest(unittest.TestCase):
    def test_prompt_contains_description_catalogue_and_variables(self):
        prompt = ai.build_prompt("warm academic handout", Job())
        self.assertIn("warm academic handout", prompt)
        self.assertIn("content.body_size_pt", prompt)
        self.assertIn("css.var.mdp-h1-bg", prompt)

    def test_generate_applies_valid_settings_and_ignores_invalid_ones(self):
        seen = {}

        def opener(url, payload):
            seen["url"] = url
            seen["payload"] = payload
            return _reply({
                "name": "Warm Academic",
                "description": "Serif handout with navy accents",
                "rationale": "Set the body in a serif, add lead and blue headings.",
                "settings": {
                    "content.body_size_pt": 10.5,
                    "content.body_font": "Georgia, serif",
                    "content.justify": True,
                    "content.table_repeat_headers": False,
                    "content.measure": "46em",
                    "css.var.mdp-h1-bg": "#123a63",
                    "--mdp-h1-fg": "navy",
                    "css.style_id": "forbidden",
                    "content.not_a_setting": "ignored",
                    "content.hyphenate": "maybe",
                },
            })

        result = ai.generate_style_preset("warm academic handout", base_job=Job(),
                                          base_url="http://local.test/v1", model="test-model",
                                          opener=opener)
        self.assertEqual(seen["url"], "http://local.test/v1/chat/completions")
        self.assertEqual(seen["payload"]["model"], "test-model")
        self.assertEqual(seen["payload"]["messages"][1]["role"], "user")
        self.assertEqual(result["name"], "Warm Academic")
        self.assertEqual(result["settings"]["content.body_size_pt"], 10.5)
        self.assertEqual(result["job"].content.body_size_pt, 10.5)
        self.assertEqual(result["job"].content.body_font, "Georgia, serif")
        self.assertTrue(result["job"].content.justify)
        self.assertFalse(result["job"].content.table_repeat_headers)
        self.assertEqual(result["job"].css.variables["--mdp-h1-bg"], "#123a63")
        self.assertEqual(result["job"].css.variables["--mdp-h1-fg"], "navy")
        self.assertEqual(result["job"].css.style_id, Job().css.style_id)
        self.assertNotIn("content.hyphenate", result["settings"])
        self.assertTrue(any("not_a_setting" in warning for warning in result["warnings"]))
        self.assertTrue(any("css.style_id" in warning for warning in result["warnings"]))
        self.assertTrue(any("content.hyphenate" in warning for warning in result["warnings"]))

    def test_code_fenced_reply_is_parsed(self):
        def opener(_url, _payload):
            content = "Here you go:\n```json\n" + json.dumps({
                "name": "Mono notes",
                "settings": {"content.mono_font": "Go Mono"},
            }) + "\n```"
            return json.dumps({"choices": [{"message": {"content": content}}]}).encode()

        result = ai.generate_style_preset("monospace notes", base_job=Job(),
                                          base_url="http://local/v1", opener=opener)
        self.assertEqual(result["job"].content.mono_font, "Go Mono")

    def test_unreachable_endpoint_is_ai_unavailable(self):
        def opener(_url, _payload):
            raise OSError("connection refused")

        with self.assertRaises(ai.AIUnavailable):
            ai.generate_style_preset("modern report", base_job=Job(),
                                     base_url="http://local/v1", model="m", opener=opener)

    def test_bad_or_empty_response_is_an_ai_error(self):
        def bad_json(_url, _payload):
            return json.dumps({"choices": [{"message": {"content": "not json"}}]}).encode()

        with self.assertRaises(ai.AIResponseError):
            ai.generate_style_preset("modern report", base_job=Job(),
                                     base_url="http://local/v1", opener=bad_json)

        def empty_settings(_url, _payload):
            return _reply({"name": "Nothing", "settings": {"content.nope": 1}})

        with self.assertRaises(ai.AIResponseError):
            ai.generate_style_preset("modern report", base_job=Job(),
                                     base_url="http://local/v1", opener=empty_settings)

    def test_refine_sends_previous_proposal_and_feedback_and_keeps_base_settings(self):
        first = ai.generate_style_preset(
            "warm academic handout", base_job=Job(), base_url="http://local.test/v1",
            model="test-model",
            opener=lambda _url, _payload: _reply({
                "name": "Warm", "description": "Warm", "rationale": "why",
                "settings": {"content.body_size_pt": 10.5, "content.justify": True}}))
        seen = {}

        def opener(url, payload):
            seen["payload"] = payload
            return _reply({
                "name": "Warmer",
                "settings": {"css.var.mdp-h1-bg": "#8b2e1f", "content.body_size_pt": 11}})

        refined = ai.refine_style_preset(first, "use a warmer accent and slightly larger body",
                                         base_job=Job(), base_url="http://local.test/v1",
                                         model="test-model", opener=opener)
        messages = seen["payload"]["messages"]
        self.assertEqual(messages[2]["role"], "assistant")
        self.assertIn("content.body_size_pt", messages[2]["content"])
        self.assertIn("warmer accent", messages[3]["content"])
        self.assertEqual(refined["name"], "Warmer")
        self.assertEqual(refined["revision"], 1)
        self.assertEqual(refined["feedback"], "use a warmer accent and slightly larger body")
        self.assertEqual(refined["settings"]["css.var.mdp-h1-bg"], "#8b2e1f")
        self.assertEqual(refined["job"].css.variables["--mdp-h1-bg"], "#8b2e1f")
        self.assertEqual(refined["job"].content.body_size_pt, 11)
        self.assertTrue(refined["job"].content.justify)
        self.assertIn("Refinement 1", ai.describe_result(refined))

    def test_refine_rejects_empty_feedback_or_missing_previous(self):
        with self.assertRaises(ValueError):
            ai.refine_style_preset({}, "tighter")
        with self.assertRaises(ValueError):
            ai.refine_style_preset({"settings": {}}, "x")

    def test_candidates_are_distinct_and_compared_setting_by_setting(self):
        briefs = []

        def fake_generate(description, **kwargs):
            briefs.append(description)
            index = len(briefs)
            return {"name": f"Style {index}", "description": f"desc {index}",
                    "rationale": "why", "request": description,
                    "settings": {"content.body_size_pt": 10 + index,
                                 "content.justify": True},
                    "warnings": [], "job": Job(), "model": "m", "base_url": "u"}

        with patch.object(ai, "generate_style_preset", side_effect=fake_generate):
            candidates = ai.generate_style_candidates("warm handout", count=3)
        self.assertEqual(len(candidates), 3)
        self.assertEqual(briefs[0], "warm handout")
        self.assertIn("alternative #2", briefs[1])
        self.assertIn("alternative #3", briefs[2])
        self.assertEqual([c["candidate"] for c in candidates], [1, 2, 3])
        self.assertEqual([c["request"] for c in candidates], ["warm handout"] * 3)
        rows = ai.comparison_rows(candidates)
        size = next(row for row in rows if row["key"] == "content.body_size_pt")
        self.assertEqual(size["values"], ["11", "12", "13"])
        self.assertTrue(size["differs"])
        self.assertEqual(size["label"], "Body size (pt)")
        justify = next(row for row in rows if row["key"] == "content.justify")
        self.assertEqual(justify["values"], ["True", "True", "True"])
        self.assertFalse(justify["differs"])
        text = ai.describe_candidates(candidates)
        self.assertIn("Candidate 1: Style 1", text)
        self.assertIn("Candidate 2: Style 2", text)
        self.assertIn("Candidate 3: Style 3", text)
        self.assertIn("* Body size (pt)", text)

    def test_candidate_count_is_clamped_to_three_through_four(self):
        calls = []

        def fake_generate(description, **kwargs):
            calls.append(description)
            return {"name": "S", "description": "", "rationale": "", "request": description,
                    "settings": {"content.justify": True}, "warnings": [], "job": Job()}

        with patch.object(ai, "generate_style_preset", side_effect=fake_generate):
            self.assertEqual(len(ai.generate_style_candidates("brief", count=1)), 3)
            self.assertEqual(len(ai.generate_style_candidates("brief", count=9)), 4)
            self.assertEqual(ai.CANDIDATE_COUNT, 3)

    def test_describe_result_lists_labels_and_warnings(self):
        result = {"name": "Warm", "description": "desc", "rationale": "why",
                  "settings": {"content.body_size_pt": 10}, "warnings": ["note"],
                  "model": "test-model"}
        text = ai.describe_result(result)
        self.assertIn("Name: Warm", text)
        self.assertIn("Body size", text)
        self.assertIn("note", text)
        self.assertIn("test-model", text)

    def test_generated_job_can_be_saved_as_a_style_preset_layout(self):
        result = ai.apply_ai_settings(Job(), {"content.body_size_pt": 11, "content.justify": True})
        job, applied, warnings = result
        self.assertEqual(applied["content.body_size_pt"], 11)
        self.assertTrue(job.content.justify)
        self.assertEqual(warnings, [])


class _HaveQt:
    @staticmethod
    def check():
        import importlib.util
        try:
            return importlib.util.find_spec("PySide6.QtWidgets") is not None
        except ModuleNotFoundError:
            return False


@unittest.skipUnless(_HaveQt.check(), "install mdprint[qt] for the Qt candidate tests")
class AICandidateDialogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-ai-test"])

    def _candidate(self, name, size):
        return {"name": name, "description": f"desc {name}", "rationale": "why",
                "settings": {"content.body_size_pt": size, "content.justify": True},
                "warnings": [], "job": Job()}

    def test_prompt_preset_and_history_dialog(self):
        import tempfile
        from pathlib import Path

        from mdprint.qt_gui.ai_history import AIHistoryDialog
        from mdprint.qt_gui.ai_styles import AIStyleDialog
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.json"
            with patch.dict(os.environ, {"MDPRINT_AI_HISTORY": str(path)}):
                style_dialog = AIStyleDialog(None, Job())
                self.addCleanup(style_dialog.deleteLater)
                self.assertGreater(style_dialog.prompt_choice.count(), 1)
                style_dialog.prompt_choice.setCurrentIndex(1)
                self.assertTrue(style_dialog.description.toPlainText().strip())
                result = {"name": "Stored", "description": "Stored look",
                          "rationale": "why", "request": "stored look",
                          "settings": {"content.body_size_pt": 10.5},
                          "warnings": [], "model": "m", "base_url": "u", "job": Job()}
                ai.record_history(result)
                dialog = AIHistoryDialog(None)
                self.addCleanup(dialog.deleteLater)
                self.assertEqual(dialog.table.rowCount(), 1)
                dialog.table.selectRow(0)
                self.app.processEvents()
                self.assertTrue(dialog.use_button.isEnabled())
                self.assertEqual(dialog.selected_result()["name"], "Stored")
                self.assertIn("Name: Stored", dialog.preview.toPlainText())

    def test_provider_save_and_fetch_models_in_dialog(self):
        import tempfile
        from pathlib import Path

        from mdprint.qt_gui.ai_styles import AIStyleDialog
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "providers.json"
            with patch.dict(os.environ, {"MDPRINT_AI_PROVIDERS": str(path)}):
                dialog = AIStyleDialog(None, Job())
                self.addCleanup(dialog.deleteLater)
                dialog.base_url.setText("https://api.openai.com/v1")
                dialog.model.setCurrentText("gpt-4o-mini")
                dialog.api_key.setText("sk-ui-key")
                dialog.provider_name.setText("My OpenAI")
                dialog.save_provider()
                self.assertIn("Saved provider", dialog.status.text())
                self.assertGreater(dialog.provider.count(), 1)
                from mdprint import ai_providers
                saved = ai_providers.get_provider("My OpenAI")
                self.assertEqual(saved["api_key"], "sk-ui-key")
                self.assertNotIn("sk-ui-key", dialog.provider.currentText())
                with patch.object(ai, "list_models",
                                  return_value=["gpt-4o", "gpt-4o-mini"]):
                    dialog.fetch_models()
                self.assertEqual([dialog.model.itemText(i)
                                  for i in range(dialog.model.count())],
                                 ["gpt-4o", "gpt-4o-mini"])
                self.assertEqual(dialog.model.currentText(), "gpt-4o-mini")
                self.assertIn("Fetched 2 model", dialog.status.text())

    def test_candidate_dialog_highlights_differences_and_picks_second(self):
        from mdprint.qt_gui.ai_styles import AICandidateDialog
        dialog = AICandidateDialog(None, [self._candidate("One", 10),
                                          self._candidate("Two", 11)])
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.table.columnCount(), 3)
        self.assertEqual(dialog.table.rowCount(), 2)
        self.assertEqual(dialog.selected_candidate()["name"], "One")
        dialog.picker.setCurrentIndex(1)
        self.assertEqual(dialog.selected_candidate()["name"], "Two")
        self.assertIn("Name: Two", dialog.preview.toPlainText())
        # sorted keys: body size differs (highlighted), justify is identical (plain)
        self.assertIn("content.body_size_pt", dialog.table.item(0, 0).text())
        self.assertEqual(dialog.table.item(0, 1).background().color().name(), "#ffecb3")
        self.assertNotEqual(dialog.table.item(1, 1).text(), "")
        self.assertNotEqual(dialog.table.item(1, 1).background().color().name(), "#ffecb3")


if __name__ == "__main__":
    unittest.main()
