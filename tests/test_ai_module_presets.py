"""AI scoped module presets: tables/code/blocks/type/page generation and saving."""
from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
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
    return code, out.getvalue()


def reply(payload: dict) -> dict:
    return {"choices": [{"message": {"content": json.dumps(payload)}}]}


class AIModulePresetTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old = {key: os.environ.get(key) for key in ("MDPRINT_PRESETS", "MDPRINT_AI_HISTORY")}
        os.environ["MDPRINT_PRESETS"] = str(Path(self._tmp.name) / "presets.json")
        os.environ["MDPRINT_AI_HISTORY"] = str(Path(self._tmp.name) / "history.json")
        self.addCleanup(self._restore)

    def _restore(self):
        for key, value in self._old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_module_generation_filters_out_of_scope_settings(self):
        payload = {"name": "Crisp tables", "description": "Ruled tables",
                   "rationale": "Readable rows",
                   "settings": {"content.table_rules": "all", "content.table_banding": "shade",
                                "content.body_size_pt": 13}}
        with patch.object(ai, "_post_json", return_value=reply(payload)):
            result = ai.generate_module_preset("tables", "crisp ruled tables", base_job=Job())
        self.assertEqual(result["module"], "tables")
        self.assertEqual(result["settings"], {"content.table_rules": "all",
                                              "content.table_banding": "shade"})
        self.assertTrue(any("Out-of-scope" in warning for warning in result["warnings"]))
        self.assertEqual(result["job"].__dict__.get("_preset_fields"),
                         frozenset({"content.table_rules", "content.table_banding"}))

    def test_module_prompt_and_apply_scope(self):
        job = Job()
        fields.set_value(job, "content.code_block_pt", 9.0)
        prompt = ai.build_module_prompt("code", "dense code", job)
        self.assertIn("Module scope: code", prompt)
        self.assertIn("content.code_block_pt = 9.0", prompt)
        scoped, applied, warnings = ai.apply_ai_module_settings(
            job, "code", {"content.code_block_pt": 8.5, "content.table_rules": "all"})
        self.assertEqual(applied, {"content.code_block_pt": 8.5})
        self.assertTrue(warnings)
        with self.assertRaises(ValueError):
            ai.generate_module_preset("nope", "x", base_job=job)

    def test_module_saved_as_module_preset_composes_only_its_scope(self):
        payload = {"name": "Crisp tables", "description": "Ruled tables",
                   "rationale": "Readable rows",
                   "settings": {"content.table_rules": "all", "content.table_banding": "off"}}
        with patch.object(ai, "_post_json", return_value=reply(payload)):
            result = ai.generate_module_preset("tables", "crisp ruled tables", base_job=Job())
        presets.save_preset("AI Tables", result["job"], kind="format", module="tables")
        recipe = presets.get_preset("AI Tables")
        self.assertEqual(presets.style_module(recipe), "tables")
        self.assertEqual(set(presets.as_blob(recipe).get("content", {})),
                         {"table_rules", "table_banding"})
        base = Job()
        base.content.table_rules = "none"
        base.content.body_size_pt = 10.0
        composed, changes = presets.compose_module(base, recipe)
        self.assertEqual(composed.content.table_rules, "all")
        self.assertEqual(composed.content.table_banding, "off")
        self.assertEqual(composed.content.body_size_pt, 10.0)
        self.assertTrue(changes)

    def test_module_result_history_and_refinement_keep_scope(self):
        first_payload = {"name": "Code style", "description": "d", "rationale": "r",
                         "settings": {"content.code_block_pt": 8.5}}
        with patch.object(ai, "_post_json", return_value=reply(first_payload)):
            result = ai.generate_module_preset("code", "compact code", base_job=Job())
        ai.record_history(result)
        entry = ai.load_history()[0]
        self.assertEqual(entry["module"], "code")
        restored = ai.restore_history_entry(entry)
        self.assertEqual(restored["module"], "code")
        self.assertEqual(restored["settings"], {"content.code_block_pt": 8.5})
        refined_payload = {"name": "Code style", "description": "d", "rationale": "r",
                           "settings": {"content.code_block_pt": 9.5,
                                        "content.table_rules": "all"}}
        with patch.object(ai, "_post_json", return_value=reply(refined_payload)):
            refined = ai.refine_style_preset(result, "slightly larger", base_job=Job())
        self.assertEqual(refined["module"], "code")
        self.assertEqual(refined["settings"], {"content.code_block_pt": 9.5})

    def test_candidates_generate_distinct_module_briefs(self):
        calls = []

        def fake(module, description, **kwargs):
            calls.append((module, description))
            index = len(calls)
            return {"name": f"C{index}", "description": "d", "rationale": "r",
                    "module": module, "settings": {"content.table_rules": "all"},
                    "warnings": [], "job": Job()}

        with patch.object(ai, "generate_module_preset", side_effect=fake):
            candidates = ai.generate_module_candidates("tables", "ruled tables", count=3)
        self.assertEqual([c["candidate"] for c in candidates], [1, 2, 3])
        self.assertEqual([c["module"] for c in candidates], ["tables"] * 3)
        self.assertEqual(calls[0][1], "ruled tables")
        self.assertIn("alternative #2", calls[1][1])

    def test_cli_module_generation_and_save_forwards_module(self):
        job = Job()
        candidate = {"name": "AI Tables", "description": "d", "rationale": "r",
                     "module": "tables", "settings": {"content.table_rules": "all"},
                     "warnings": [], "job": job, "candidate": 1}
        with patch.object(ai, "generate_module_candidates", return_value=[candidate]) as gen, \
                patch.object(presets, "save_preset", return_value=Path("store.json")) as save, \
                patch.object(presets, "all_presets", return_value={}):
            code, out = run_cli("ai-style", "--module", "tables", "make crisp tables",
                                "--save", "--name", "AI Tables", "--json")
        self.assertEqual(code, 0, out)
        self.assertEqual(gen.call_args.args[0], "tables")
        self.assertEqual(save.call_args.kwargs["module"], "tables")
        payload = json.loads(out)
        self.assertEqual(payload["module"], "tables")
        self.assertEqual(payload["saved_name"], "AI Tables")
        with patch.object(ai, "generate_module_candidates", side_effect=ai.AIResponseError("bad")):
            code, out = run_cli("ai-style", "--module", "tables", "x")
        self.assertEqual(code, 2)
        self.assertIn("AI style failed", out)


class AIModuleQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-ai-module-qt"])

    def test_dialog_exposes_module_scope_and_saves_module(self):
        from mdprint.qt_gui.ai_styles import AIStyleDialog
        dialog = AIStyleDialog(None, Job())
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.module_choice.itemData(0), "")
        self.assertGreaterEqual(dialog.module_choice.findData("tables"), 1)
        self.assertGreaterEqual(dialog.module_choice.findData("code"), 1)
        dialog.preset_name.setText("AI Tables")
        dialog.generated = {"name": "AI Tables", "description": "d", "rationale": "r",
                            "module": "tables", "settings": {"content.table_rules": "all"},
                            "warnings": [], "job": Job()}
        with patch("mdprint.qt_gui.ai_styles.presets.all_presets", return_value={}), \
                patch("mdprint.qt_gui.ai_styles.presets.save_preset",
                      return_value=Path("store.json")) as save:
            dialog.save_preset()
        self.assertEqual(save.call_args.kwargs["module"], "tables")


if __name__ == "__main__":
    unittest.main()
