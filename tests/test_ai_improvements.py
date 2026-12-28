"""AI improvements: custom prompt presets, current-style context and --base-job."""
from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mdprint import ai_styles, fields, presets
from mdprint.cli import main
from mdprint.spec import Job


def run_cli(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(list(argv))
    return code, out.getvalue()


class AIPromptPresetTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "prompts.json"
        self._old = os.environ.get("MDPRINT_AI_PROMPTS")
        os.environ["MDPRINT_AI_PROMPTS"] = str(self.path)
        self.addCleanup(self._restore)

    def _restore(self):
        if self._old is None:
            os.environ.pop("MDPRINT_AI_PROMPTS", None)
        else:
            os.environ["MDPRINT_AI_PROMPTS"] = self._old

    def test_custom_presets_save_replace_find_and_delete(self):
        saved = ai_styles.save_custom_preset("Care letter", "Warm accessible care letter with clear headings.")
        self.assertTrue(saved["custom"])
        self.assertEqual(saved["id"], "care-letter")
        self.assertIn("Care letter", [item["name"] for item in ai_styles.prompt_presets()])
        self.assertEqual(ai_styles.prompt_preset("care-letter")["name"], "Care letter")
        replaced = ai_styles.save_custom_preset("care letter", "Updated care letter brief.")
        self.assertEqual(replaced["id"], "care-letter")
        self.assertEqual(len(ai_styles.load_custom_presets()), 1)
        self.assertIn("Updated care letter", ai_styles.prompt_preset("Care Letter")["description"])
        self.assertTrue(ai_styles.delete_custom_preset("care-letter"))
        self.assertFalse(ai_styles.delete_custom_preset("care-letter"))
        self.assertIsNone(ai_styles.prompt_preset("care-letter"))
        with self.assertRaises(ValueError):
            ai_styles.save_custom_preset("", "too short")
        with self.assertRaises(ValueError):
            ai_styles.save_custom_preset("X", "tiny")

    def test_expanded_builtin_prompt_presets_include_workflows(self):
        ids = {item["id"] for item in ai_styles.prompt_presets()}
        for expected in ("care-handout", "data-appendix", "newsletter-zine", "minimal-memo"):
            self.assertIn(expected, ids)

    def test_build_prompt_includes_non_default_current_settings(self):
        job = Job()
        fields.set_value(job, "content.columns", 2)
        fields.set_value(job, "content.body_size_pt", 11.5)
        prompt = ai_styles.build_prompt("make it compact", job)
        self.assertIn("CURRENT STYLE SETTINGS", prompt)
        self.assertIn("content.columns = 2", prompt)
        self.assertIn("content.body_size_pt = 11.5", prompt)
        self.assertEqual(ai_styles.current_style_settings(Job()), {})

    def test_cli_saves_lists_and_deletes_custom_prompt(self):
        code, out = run_cli("ai-style", "--save-prompt", "Brief A", "Warm brief with clear tables.")
        self.assertEqual(code, 0)
        self.assertIn("Saved prompt preset: Brief A (brief-a)", out)
        code, out = run_cli("ai-style", "--list-prompts")
        self.assertEqual(code, 0)
        self.assertIn("brief-a: Brief A", out)
        code, out = run_cli("ai-style", "--save-prompt", "Brief B")
        self.assertEqual(code, 2)
        self.assertIn("Could not save prompt preset", out)
        code, out = run_cli("ai-style", "--delete-prompt", "brief-a")
        self.assertEqual(code, 0)
        self.assertIn("Deleted prompt preset", out)
        code, out = run_cli("ai-style", "--delete-prompt", "missing")
        self.assertEqual(code, 2)

    def test_cli_base_job_is_loaded_and_forwarded(self):
        job = Job()
        job.inputs = [str(self.path.with_suffix(".md"))]
        fields.set_value(job, "content.columns", 2)
        job_path = Path(self._tmp.name) / "base.json"
        job.save(job_path)
        candidate = {"name": "AI", "description": "d", "rationale": "r",
                     "settings": {"content.columns": 3}, "warnings": [], "job": job}
        with patch.object(ai_styles, "generate_style_candidates", return_value=[candidate]) as gen:
            code, out = run_cli("ai-style", "make it modern", "--base-job", str(job_path))
        self.assertEqual(code, 0, out)
        base = gen.call_args.kwargs["base_job"]
        self.assertEqual(fields.get_value(base, "content.columns"), 2)
        code, out = run_cli("ai-style", "modern", "--base-job", str(self.path / "missing.json"))
        self.assertEqual(code, 2)
        self.assertIn("Could not load base job", out)


class AIPromptPresetQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-ai-qt"])

    def test_dialog_saves_custom_prompt_and_reloads_choices(self):
        from mdprint.qt_gui.ai_styles import AIStyleDialog
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prompts.json"
            with patch.dict(os.environ, {"MDPRINT_AI_PROMPTS": str(path),
                                         "QT_QPA_PLATFORM": "offscreen"}):
                dialog = AIStyleDialog(None, Job())
                self.addCleanup(dialog.deleteLater)
                dialog.description.setPlainText("Accessible handout with warm serif tones.")
                with patch("mdprint.qt_gui.ai_styles.QInputDialog.getText",
                           return_value=("My Brief", True)):
                    self.assertEqual(dialog.save_prompt(), "my-brief")
                self.assertGreaterEqual(dialog.prompt_choice.findText("My Brief"), 0)
                self.assertIn("Saved prompt preset", dialog.status.text())


if __name__ == "__main__":
    unittest.main()
