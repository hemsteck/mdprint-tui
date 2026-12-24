"""Data-driven block patterns: library, validation, schema v3, CSS and PDF proof."""
from __future__ import annotations

import json
import tempfile
import unittest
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
        patterns = load_patterns()
        self.assertEqual(list(patterns), ["tinted-callout", "ruled-pull-quote", "stat-strip"])
        for pattern in patterns.values():
            self.assertTrue(pattern.css)
            self.assertEqual(len(pattern.options), 1)
            self.assertTrue(pattern.options[0].choices)
            self.assertNotIn("@page", pattern.css)
            self.assertNotIn("@import", pattern.css)
            self.assertNotIn("px", pattern.css)

    def test_bad_selector_and_geometry_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "patterns.json").write_text(json.dumps({"patterns": [
                {"id": "bad", "name": "Bad", "css": "bad.css", "options": []}]}), encoding="utf-8")
            (root / "bad.css").write_text("h1 { color: red; }\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "selector must start"):
                load_patterns(root)
            (root / "patterns.json").write_text(json.dumps({"patterns": [
                {"id": "bad", "name": "Bad", "css": "bad.css", "options": []}]}), encoding="utf-8")
            (root / "bad.css").write_text("main.mdp-pattern-bad h1 { width: 10mm; }\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "geometry property"):
                load_patterns(root)
            (root / "bad.css").write_text("main.mdp-pattern-bad h1 { font-size: 12px; }\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "forbidden unit"):
                load_patterns(root)

    def test_options_resolve_and_reject_bad_values(self):
        pattern = load_patterns()["tinted-callout"]
        self.assertEqual(resolve_options(pattern, {"tint": "blue"})["tint"], "blue")
        self.assertEqual(resolve_options(pattern)["tint"], "amber")
        with self.assertRaisesRegex(ValueError, "must be one of"):
            resolve_options(pattern, {"tint": "purple"})
        with self.assertRaisesRegex(ValueError, "unknown option"):
            resolve_options(pattern, {"nope": "x"})
        self.assertEqual(pattern_variables(pattern, {"tint": "green"})["--mdp-pat-tinted-callout-tint"],
                         "#e3f0e3")

    def test_job_schema_v3_migration_reports_and_round_trips(self):
        self.assertEqual(JOB_SCHEMA_VERSION, 3)
        legacy = {"schema_version": 2, "content": {"columns": 4}}
        migrated, report = migrate_job_data(legacy)
        self.assertEqual(migrated["schema_version"], 3)
        self.assertEqual(migrated["content"]["patterns"], {})
        self.assertIn({"path": "content.patterns", "old": None, "new": {}}, report["changes"])
        self.assertTrue(str(backup_path("job.json", 2)).endswith("job.json.v2.bak"))
        job = presets.default_job()
        job.content.patterns = {"tinted-callout": {"tint": "blue"}}
        again = Job.from_dict(job.to_dict())
        self.assertEqual(again.content.patterns, {"tinted-callout": {"tint": "blue"}})
        self.assertEqual(again.to_dict()["schema_version"], 3)

    def test_stylesheet_fragment_sits_after_style_before_generated_root(self):
        job = presets.default_job()
        style = load_styles()[0]
        geom = resolve_geometry(job, style)
        self.assertNotIn("main.mdp-pattern-tinted-callout", build_css(job, style, geom))
        job.content.patterns = {"tinted-callout": {"tint": "blue"},
                                "stat-strip": {"accent": "bar"}}
        foundation, engine = stylesheet_parts(job, style, geom)
        labels = [label for label, _ in foundation] + [label for label, _ in engine]
        self.assertIn("Patterns", labels)
        self.assertLess(labels.index("Selected style"), labels.index("Patterns"))
        self.assertLess(labels.index("Patterns"), labels.index("Job settings"))
        css = build_css(job, style, geom)
        self.assertIn("--mdp-pat-tinted-callout-tint: #e2ecf5;", css)
        self.assertIn("main.mdp-pattern-tinted-callout blockquote.mdp-callout", css)
        self.assertLess(css.index("main.mdp-pattern-tinted-callout"), css.index("/* --- job overrides"))

    def test_bad_pattern_or_option_fails_build(self):
        job = presets.default_job()
        style = load_styles()[0]
        geom = resolve_geometry(job, style)
        job.content.patterns = {"does-not-exist": {}}
        with self.assertRaisesRegex(ValueError, "Unknown pattern"):
            build_css(job, style, geom)
        job.content.patterns = {"tinted-callout": {"tint": "purple"}}
        with self.assertRaisesRegex(ValueError, "must be one of"):
            build_css(job, style, geom)

    def test_renderer_marks_main_with_enabled_pattern_classes(self):
        job = presets.default_job()
        style = load_styles()[0]
        geom = resolve_geometry(job, style)
        markup, _raw, _stats = build_html("# Title\n\n> [!NOTE]\n> Hello\n", geom, style, job, 10.0)
        self.assertNotIn("mdp-pattern-tinted-callout", markup)
        job.content.patterns = {"tinted-callout": {"tint": "amber"}}
        self.assertEqual(pattern_classes(job), ["mdp-pattern-tinted-callout"])
        markup, _raw, _stats = build_html("# Title\n\n> [!NOTE]\n> Hello\n", geom, style, job, 10.0)
        self.assertIn("mdp-pattern-tinted-callout", markup)

    def test_pattern_decorates_printed_pdf_and_disable_restores_style(self):
        try:
            import pymupdf as fitz
        except ImportError:
            self.skipTest("pymupdf is not installed")
        from mdprint import pipeline

        job = presets.default_job()
        job.renderer = "weasyprint"
        ids = [style.id for style in load_styles()]
        job.style_id = job.css.style_id = "report" if "report" in ids else ids[0]
        style = get_style(job.style_id)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "probe.md"
            src.write_text("# Probe\n\n> [!NOTE]\n> Tinted callout proof.\n\n"
                           "<div class=\"mdp-stats\"><div><strong>12</strong><span>pages</span></div></div>\n",
                           encoding="utf-8")
            job.inputs = [str(src)]
            outputs = {}
            for name, patterns in (("plain", {}),
                                   ("decorated", {"tinted-callout": {"tint": "blue"},
                                                  "stat-strip": {"accent": "bar"}}),
                                   ("restored", {})):
                job.content.patterns = patterns
                job.output_dir = str(root / name)
                result = pipeline.build_job(job, style=style)[0]
                outputs[name] = Path(result.print_pdf)
            self.assertTrue(outputs["plain"].is_file())

            def raster_digest(path):
                import hashlib

                doc = fitz.open(path)
                try:
                    return hashlib.sha256(doc[0].get_pixmap(dpi=72).samples).hexdigest()
                finally:
                    doc.close()

            self.assertNotEqual(raster_digest(outputs["plain"]), raster_digest(outputs["decorated"]))
            doc = fitz.open(outputs["decorated"])
            try:
                text = " ".join(" ".join(page.get_text() for page in doc).split())
                page_count = doc.page_count
            finally:
                doc.close()
            self.assertIn("Tinted callout proof.", text)
            self.assertEqual(raster_digest(outputs["plain"]), raster_digest(outputs["restored"]))
            self.assertEqual(page_count, fitz.open(outputs["plain"]).page_count)


    def test_qt_patterns_panel_toggles_and_edits_typed_option(self):
        from PySide6.QtWidgets import QApplication

        from mdprint.qt_gui.patterns_panel import PatternsPanel

        app = QApplication.instance() or QApplication([])
        panel = PatternsPanel()
        payloads = []
        panel.patterns_changed.connect(payloads.append)
        self.assertEqual(panel.patterns(), {})
        panel.stack.list.item(0).setCheckState(panel.stack.list.item(0).checkState().__class__.Checked)
        self.assertEqual(panel.patterns(), {"tinted-callout": {"tint": "amber"}})
        self.assertTrue(payloads)
        panel._select("tinted-callout")
        self.assertIn("tint", panel.option_combos)
        panel.option_combos["tint"].setCurrentText("blue")
        self.assertEqual(panel.patterns()["tinted-callout"]["tint"], "blue")
        panel.set_patterns({})
        self.assertEqual(panel.patterns(), {})
        panel.deleteLater()
        app.processEvents()


if __name__ == "__main__":
    unittest.main()
