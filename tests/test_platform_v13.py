"""Platform v13 tests: 96 renderer matrix, 107 rule packs, 105 plugins, 110 AI routing, 116 editions."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from mdprint import ai_router, editions, plugins, preflight_packs, presets, renderer_matrix


class RendererMatrixTest(unittest.TestCase):
    def test_matrix_and_fallback_preview(self):
        matrix = renderer_matrix.renderer_matrix()
        self.assertEqual(matrix["engines"], ["chromium", "vivliostyle", "weasyprint"])
        self.assertTrue(any(feature["id"] == "sidenotes_outer" for feature in matrix["features"]))
        job = presets.default_job()
        job.renderer = "chromium"
        job.content.sidenotes = True
        job.content.baseline_grid_mm = 4.0
        check = renderer_matrix.capability_check(job, "# Title\n\nText")
        self.assertIn("sidenotes_outer", check["requested_features"])
        self.assertIn("baseline_grid", check["requested_features"])
        self.assertTrue(check["gaps"])
        self.assertFalse(check["compatible"])
        self.assertEqual(check["recommended_engine"], "vivliostyle")
        preview = renderer_matrix.fallback_preview(job, "# Title")
        self.assertTrue(preview["changes"])
        self.assertEqual(preview["recommended_renderer"], "vivliostyle")
        copied = renderer_matrix.preview_job(job, "# Title")
        self.assertEqual(copied["job"].renderer, "vivliostyle")
        self.assertEqual(job.renderer, "chromium")
        job.renderer = "vivliostyle"
        self.assertTrue(renderer_matrix.capability_check(job, "# Title")["compatible"])

    def test_feature_levels(self):
        self.assertEqual(renderer_matrix.feature_level("vivliostyle", "sidenotes_outer"), "native")
        self.assertEqual(renderer_matrix.feature_level("unknown", "columns"), "unsupported")


class PreflightPacksTest(unittest.TestCase):
    def test_pack_validation_builtins_and_apply(self):
        self.assertRaises(ValueError, preflight_packs.validate_pack, {"rules": {}})
        self.assertRaises(
            ValueError,
            preflight_packs.validate_pack,
            {"name": "x", "rules": {"a": {"severity": "bogus"}}},
        )
        pack = preflight_packs.pack_from_builtin("office")
        self.assertEqual(pack["name"], "office")
        findings = [
            {"code": "font.not-embedded", "severity": "warn", "message": "font x"},
            {"code": "image.low-dpi", "severity": "warn", "message": "image y"},
            {"code": "content.issue", "severity": "warn", "message": "content z"},
        ]
        custom = preflight_packs.validate_pack(
            {
                "name": "press",
                "base_profile": "proof",
                "rules": {
                    "font.not-embedded": {"severity": "block"},
                    "image.low-dpi": {"severity": "allow"},
                    "content.issue": {"severity": "warn", "explanation": "Plain words"},
                },
            }
        )
        applied = preflight_packs.apply_pack(findings, custom)
        by_code = {item["code"]: item for item in applied}
        self.assertEqual(by_code["font.not-embedded"]["severity"], "block")
        self.assertNotIn("image.low-dpi", by_code)
        self.assertEqual(by_code["content.issue"]["explanation"], "Plain words")
        self.assertTrue(by_code["font.not-embedded"]["explanation"])
        self.assertIsNotNone(by_code["font.not-embedded"]["fix"])
        evaluation = {"findings": applied}
        self.assertTrue(preflight_packs.suggested_fixes(evaluation))
        sarif = preflight_packs.to_sarif(applied)
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertEqual(len(sarif["runs"][0]["results"]), 2)
        self.assertEqual(sarif["runs"][0]["results"][0]["level"], "error")
        job = presets.default_job()
        job.sheet.marks = False
        marks_eval = {
            "findings": preflight_packs.apply_pack(
                [{"code": "marks.missing", "severity": "warn", "message": "missing"}],
                preflight_packs.pack_for_profile("print-shop"),
            )
        }
        self.assertIn("sheet.marks", preflight_packs.apply_safe_fixes(job, marks_eval))
        self.assertTrue(job.sheet.marks)

    def test_save_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "pack.json"
            preflight_packs.save_pack(
                {
                    "name": "mine",
                    "base_profile": "office",
                    "rules": {"marks.missing": {"severity": "block"}},
                },
                path,
            )
            loaded = preflight_packs.load_pack(path)
            self.assertEqual(loaded["rules"]["marks.missing"]["severity"], "block")


class PluginApiTest(unittest.TestCase):
    def _plugin(self, root, plugin_id="demo", version="1.0.0", api_version=1):
        base = Path(root) / plugin_id
        base.mkdir(parents=True, exist_ok=True)
        (base / "style.css").write_text(".mdp-demo { color: teal; }\n", encoding="utf-8")
        (base / "pack.json").write_text(
            json.dumps({"name": "demo-pack", "rules": {}}), encoding="utf-8"
        )
        (base / "block.py").write_text(
            'EXPORTS = {"block_shout": lambda text: text.upper()}\n', encoding="utf-8"
        )
        manifest = {
            "id": plugin_id,
            "name": "Demo",
            "version": version,
            "api_version": api_version,
            "kinds": ["style", "block", "preflight_pack"],
            "description": "demo plugin",
            "files": {"style": "style.css", "preflight_pack": "pack.json", "block": "block.py"},
        }
        (base / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return base

    def test_discovery_loading_styles_and_sandbox(self):
        with tempfile.TemporaryDirectory() as folder:
            base = self._plugin(folder)
            discovery = plugins.discover_plugins([folder])
            self.assertEqual(len(discovery["plugins"]), 1)
            self.assertEqual(discovery["errors"], [])
            loaded = plugins.load_all_plugins([folder], allow_code=True)
            self.assertEqual(loaded["errors"], [])
            plugin = loaded["plugins"][0]
            self.assertIn(".mdp-demo", plugin.data["styles"]["style"])
            self.assertIn("preflight_packs", plugin.data)
            self.assertEqual(plugin.data["blocks"]["block_shout"]("hi"), "HI")
            job = presets.default_job()
            self.assertEqual(plugins.apply_plugin_styles(job, loaded["plugins"]), ["demo"])
            self.assertIn(".mdp-demo", job.css.extra_css)
            manifest = json.loads((base / "manifest.json").read_text())
            self.assertRaises(
                ValueError, plugins.validate_manifest, {**manifest, "api_version": 99}, base
            )
            self.assertRaises(
                ValueError,
                plugins.validate_manifest,
                {**manifest, "files": {"style": "../escape.css"}},
                base,
            )
            self.assertRaises(
                ValueError, plugins.validate_manifest, {**manifest, "version": "not-semver"}, base
            )
            bad = Path(folder) / "bad"
            bad.mkdir()
            (bad / "manifest.json").write_text("{bad json", encoding="utf-8")
            self.assertTrue(plugins.discover_plugins([folder])["errors"])


class AiRouterTest(unittest.TestCase):
    def test_redaction_estimates_routing_fallback_and_cache(self):
        text = (
            "Contact jane@example.org, phone +49 123 456789, key sk-"
            + "a" * 24
            + ", path C:\\Users\\Jane\\secret.txt"
        )
        redacted = ai_router.redact_text(text)
        self.assertNotIn("jane@example.org", redacted)
        self.assertNotIn("sk-", redacted)
        self.assertNotIn("C:\\Users", redacted)
        routed = ai_router.AITaskRouter()
        self.assertEqual(set(routed.routes), {"style", "layout", "translation", "review"})
        estimate = routed.estimate("translation", "hello world " * 20)
        self.assertGreater(estimate["input_tokens"], 0)
        self.assertGreaterEqual(estimate["cost_usd"], 0)
        seen = []

        def flaky(provider, model, prompt):
            seen.append((provider, model, prompt))
            if provider == "cloud" and model == "quality":
                raise RuntimeError("quota")
            return "translated"

        router = ai_router.AITaskRouter(caller=flaky)
        result = router.invoke("translation", text)
        self.assertEqual(result["text"], "translated")
        self.assertTrue(result["redacted"])
        self.assertEqual(result["provider"], "local")
        self.assertEqual(result["model"], "ollama")
        self.assertNotIn("jane@example.org", seen[-1][2])
        self.assertTrue(result["fallbacks_tried"])
        calls = len(seen)
        cached = router.invoke("translation", text)
        self.assertTrue(cached["cached"])
        self.assertEqual(len(seen), calls)
        with tempfile.TemporaryDirectory() as folder:
            fresh = ai_router.AITaskRouter(cache_dir=folder, caller=flaky)
            fresh.invoke("review", "review this")
            self.assertTrue(list(Path(folder).glob("*.json")))

    def test_no_caller_raises(self):
        router = ai_router.AITaskRouter(caller=None)
        self.assertRaises(RuntimeError, router.invoke, "style", "make it nice")
        self.assertRaises(KeyError, router.route, "unknown-task")

    def test_style_task_not_redacted(self):
        captured = []

        def caller(provider, model, prompt):
            captured.append(prompt)
            return "ok"

        router = ai_router.AITaskRouter(caller=caller)
        router.invoke("style", "email me at a@b.org")
        self.assertIn("a@b.org", captured[0])


class MultilingualEditionTest(unittest.TestCase):
    def test_statuses_tm_glossary_and_bundles(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "guide.md"
            source.write_text(
                "# Guide\n\nHello world.\n\nSecond paragraph about privacy.\n", encoding="utf-8"
            )
            de = root / "guide.de.md"
            de.write_text(
                "# Anleitung\n\nHallo Welt.\n\nZweiter Absatz über Datenschutz.\n", encoding="utf-8"
            )
            studio = editions.EditionStudio(
                root, source, languages={"de": str(de)}, glossary={"privacy": {"de": "Datenschutz"}}
            )
            segments = studio.source_segments()
            self.assertEqual(len(segments), 3)
            initial = studio.status("de")["de"]
            studio.update_state("de")
            status = studio.status("de")["de"]
            self.assertEqual(status["badge"], "up_to_date")
            self.assertEqual(status["translated"], 3)
            self.assertEqual(studio.glossary_warnings("de"), [])
            source.write_text(
                "# Guide\n\nHello changed world.\n\nSecond paragraph about privacy.\n",
                encoding="utf-8",
            )
            stale = studio.status("de")["de"]
            self.assertEqual(stale["badge"], "needs_attention")
            self.assertGreaterEqual(stale["stale"], 1)
            suggestion = studio.suggest("Hallo Welt.", "de")
            self.assertEqual(suggestion["match"], "exact")
            self.assertEqual(suggestion["target"], "Hallo Welt.")
            de.write_text("# Anleitung\n\nHallo Welt.\n", encoding="utf-8")
            self.assertTrue(studio.glossary_warnings("de"))
            bundles = studio.build_bundles()
            self.assertTrue((root / "editions" / "guide-bilingual.md").is_file())
            self.assertTrue((root / "editions" / "guide.de.md").is_file())
            self.assertTrue((root / "editions" / "edition.json").is_file())
            manifest = json.loads((root / "editions" / "edition.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["languages"], ["de"])
            self.assertIn("de", manifest["status"])
            missing = editions.EditionStudio(
                root, source, languages={"fr": str(root / "guide.fr.md")}
            )
            self.assertEqual(missing.status("fr")["fr"]["badge"], "missing")


if __name__ == "__main__":
    unittest.main()


class PlatformCliTest(unittest.TestCase):
    def _main(self, argv):
        import io
        from contextlib import redirect_stdout

        from mdprint.cli import main

        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(argv)
        return code, buffer.getvalue()

    def test_renderers_rulepacks_plugins_ai_route_editions(self):
        code, out = self._main(["renderers", "--check", "--renderer", "chromium", "--json"])
        self.assertEqual(code, 0)
        self.assertIn("recommended_engine", out)
        code, out = self._main(["rulepacks", "--list", "--json"])
        self.assertEqual(code, 0)
        self.assertIn("office", out)
        with tempfile.TemporaryDirectory() as folder:
            code, out = self._main(["plugins", "--dirs", folder, "--json"])
            self.assertEqual(code, 0)
            self.assertIn("plugins", out)
            source = Path(folder) / "src.md"
            source.write_text("# Guide\n\nHello.\n", encoding="utf-8")
            code, out = self._main(
                [
                    "editions",
                    "--source",
                    str(source),
                    "--lang",
                    "de=" + str(Path(folder) / "src.de.md"),
                    "--root",
                    folder,
                    "--json",
                ]
            )
            self.assertEqual(code, 0)
            self.assertIn("missing", out)
        code, out = self._main(
            ["ai-route", "--task", "translation", "--prompt", "mail a@b.org", "--json"]
        )
        self.assertEqual(code, 0)
        self.assertNotIn("a@b.org", out)
        self.assertIn("[REDACTED]", out)


class PlatformToolsGuiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])
        cls.storage = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.storage.name)

    def test_platform_tools_dock_tabs_and_actions(self):
        from PySide6.QtWidgets import QApplication

        from mdprint import presets
        from mdprint.qt_gui.window import MainWindow

        window = MainWindow(presets.default_job())
        self.addCleanup(window.close)
        window.resize(1600, 900)
        window.show()
        QApplication.processEvents()
        window.platform_tools_action.trigger()
        QApplication.processEvents()
        panel = window.platform_tools
        self.assertTrue(window.platform_tools_dock.isVisible())
        self.assertEqual(panel.tabs.count(), 5)
        self.assertEqual(
            [panel.tabs.tabText(i) for i in range(5)],
            ["Renderers", "Rule packs", "Plugins", "AI routing", "Editions"],
        )
        panel.renderer_combo.setCurrentText("chromium")
        result = panel.check_renderers()
        self.assertIn("recommended_engine", result)
        self.assertIn("Renderer chromium", panel.renderer_output.toPlainText())
        matrix = panel.show_matrix()
        self.assertEqual(len(matrix["features"]), 12)
        with tempfile.TemporaryDirectory() as folder:
            plugin = plugins.discover_plugins([folder])
            self.assertEqual(plugin["plugins"], [])
            panel.plugin_dirs.setText(folder)
            self.assertEqual(panel.discover_plugins()["plugins"], [])
            source = Path(folder) / "src.md"
            source.write_text("# Guide\n\nHello.\n", encoding="utf-8")
            panel.edition_source.setText(str(source))
            panel.edition_lang.setText("de=" + str(Path(folder) / "src.de.md"))
            status = panel.edition_status()
            self.assertEqual(status["de"]["badge"], "missing")
            bundles = panel.edition_bundles()
            self.assertIn("manifest", bundles)
        estimate = panel.estimate_ai(task="translation", prompt="Contact a@b.org")
        self.assertGreater(estimate["input_tokens"], 0)
        self.assertIn("[REDACTED]", panel.ai_output.toPlainText())
        import pymupdf as fitz

        with tempfile.TemporaryDirectory() as folder:
            pdf = Path(folder) / "plain.pdf"
            doc = fitz.open()
            doc.new_page()
            doc.save(str(pdf))
            doc.close()
            evaluation = panel.evaluate_rules(str(pdf))
            self.assertEqual(evaluation["blocked"], 0)
            self.assertIn("Pack ", panel.rules_output.toPlainText())
