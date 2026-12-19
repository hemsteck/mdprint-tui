"""Regression checks for print styles, scoping, and source navigation."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mdprint import cssbuild, presets
from mdprint.geometry import resolve
from mdprint.spec import Job
from mdprint.styles import get_style
from mdprint.typesetting import Document


class StyleWorkflows(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        env = patch.dict(os.environ, MDPRINT_PRESETS=str(self.root / "library.json"))
        env.start()
        self.addCleanup(env.stop)
        self.job = presets.default_job()
        self.style = get_style(self.job.effective_style_id())

    def test_scoped_module_history_restores_after_rename_and_keeps_identity(self):
        job = self.job
        job.css.module_css = {"tables": "--t: 8pt; font-size: var(--t);", "code": "color: blue"}
        job.css.extra_css = "@page { size: Letter }"
        presets.save_preset("A", job, "format", module="tables")
        before = presets.get_preset("A")
        identity = presets.identity("A", before)
        self.assertEqual(presets.as_blob(before)["css"], {"module_css": {"tables": job.css.module_css["tables"]}})
        job.css.module_css["tables"] = "color: red"
        presets.save_preset("A", job, "format", module="tables")
        presets.rename_preset("A", "B")
        old, = presets.revisions("B")
        current = presets.get_preset("B")
        locked, _ = presets.compose_module(Job(), current, {"css.module_css"})
        self.assertEqual(locked.css.module_css, {})
        presets.restore_revision("B", old, presets.as_blob(current))
        restored = presets.get_preset("B")
        self.assertEqual(presets.identity("B", restored), identity)
        merged, _ = presets.compose_module(job, restored)
        self.assertEqual(merged.css.module_css["code"], "color: blue")
        self.assertIn("8pt", merged.css.module_css["tables"])
        with self.assertRaises(ValueError):
            presets.restore_revision("B", old, presets.as_blob(current))
        self.assertEqual(presets.revisions("B")[0], presets.as_blob(current))

    def test_type_rules_round_trip_and_reject_invalid_settings(self):
        job = self.job
        job.content.font_axes = "wght=450, wdth=95"
        job.content.h6_spacing = "1mm 0"
        job.content.hyphen_languages = "de=auto, en-GB=manual"
        job.content.figure_spacing = "tabular-nums"
        job = Job.from_json(job.to_json())
        css = cssbuild.build_css(job, self.style, resolve(job, self.style))
        self.assertIn('font-variation-settings: "wght" 450, "wdth" 95', css)
        self.assertIn("main h6 { margin-top: 1mm; margin-bottom: 0; }", css)
        self.assertIn(":lang(en-GB) { hyphens: manual;", css)
        self.assertIn("font-variant-numeric: tabular-nums", css)
        job.css.module_css = {"tables": "color:red } @page {size:A5}"}
        with self.assertRaises(ValueError):
            job.validate()
        job.css.module_css.clear()
        job.content.h6_spacing = "12bad"
        with self.assertRaises(ValueError):
            job.validate()

    @unittest.skipUnless(importlib.util.find_spec("cssselect2"), "requires Qt CSS dependencies")
    def test_cell_selection_targets_second_duplicate_and_diagnostics_find_dependencies(self):
        from types import SimpleNamespace

        from mdprint.qt_gui.css_inspection import (
            matched_declarations,
            proof_selector,
            stylesheet_findings,
        )
        source = self.root / "data.md"
        source.write_text("| A | B |\n|---|---|\n| same | same |\n| same | same |\n")
        job = self.job
        job.renderer = "vivliostyle"
        document = Document(job, source, self.style, resolve(job, self.style), track_table_sources=True)
        html, _ = document.typeset()
        selector = proof_selector(document, html, SimpleNamespace(table_cell=document.table_cells[-1], description=""))
        self.assertTrue(selector.endswith("tr:nth-of-type(2) > td:nth-of-type(2)"), selector)
        self.assertTrue(matched_declarations(html, selector, "td {color:red}"))
        title = SimpleNamespace(table_cell=None, description="PDF text\nOFFICE")
        self.assertEqual(proof_selector(document, "<main><h2>Oﬃce</h2></main>", title), "main > h2:nth-of-type(1)")
        self.assertEqual(proof_selector(document, "<main><h2>Oﬃce</h2><p>Office</p></main>", title), "")
        css = '@import "missing.css";\n@font-face {src:url("lost.ttf")}\np{width:3zz}'
        issues = list(stylesheet_findings(css, self.root, "vivliostyle"))
        self.assertEqual([item.split(" · ")[0] for item in issues], ["Line 1", "Line 2", "Line 3"])

    @unittest.skipUnless(os.environ.get("MDPRINT_RUN_VIVLIOSTYLE_TESTS"), "requires a print runtime")
    def test_print_cascade_includes_ancestor_variables_and_reversed_important_layers(self):
        from mdprint.qt_gui.cascade import inspect_print
        html = """<html><style>@layer low, high;
            @layer low {p{color:red !important}}
            @layer high {p{color:blue !important}}
            body { --measure: 3pt; }
            @media print {p {margin-left:var(--measure); color:green !important;}}
            </style><body><p>Test</p></body></html>"""
        report = inspect_print(html, "p")
        self.assertIn("color · computed on selection = rgb(255, 0, 0)", report)
        self.assertIn("highest priority · p · line 2", report)
        self.assertIn("overridden · p · line 3", report)
        self.assertIn("!important reverses layer order", report)
        self.assertIn("--measure on selection = 3pt", report)
        self.assertIn("ancestor 1", report)
        self.assertIn("margin-left · computed on selection = 4px", report)

    @unittest.skipUnless(os.environ.get("MDPRINT_RUN_VIVLIOSTYLE_TESTS"), "requires a print runtime")
    def test_real_typography_and_module_css(self):
        import pymupdf as fitz

        from mdprint import pipeline
        source = self.root / "mixed.md"
        source.write_text("Start\n\n## Typography\n\nSpacingProbe 12345\n\nمرحبا · 漢字 · Latin\n\n"
                          "| Id | Name |\n|---|---|\n| 12 | TableProbe |\n", encoding="utf-8")
        job = self.job
        job.renderer = "vivliostyle"
        job.content.columns = 1
        job.content.h2_spacing = "10mm 4mm"
        job.css.module_css = {"tables": "--test: 13pt; font-size: var(--test); color: #ff0000;"}
        result = pipeline.build_file(job, source, outdir=self.root, log_build=False, emit_extras=False)
        with fitz.open(result.print_pdf) as pdf:
            page = pdf[0]
            self.assertGreater(page.search_for("SpacingProbe")[0].y0 - page.search_for("Start")[0].y0, 45)
            spans = [span for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])
                     for span in line["spans"]]
            cell = next(span for span in spans if "TableProbe" in span["text"])
            self.assertAlmostEqual(cell["size"], 13, delta=0.1)
            self.assertEqual(cell["color"], 0xff0000)
            prose = next(span for span in spans if "SpacingProbe" in span["text"])
            self.assertNotEqual(prose["color"], 0xff0000)
            self.assertNotAlmostEqual(prose["size"], 13, delta=0.1)
            self.assertIn("漢字", page.get_text())
            self.assertIn("مرحبا", page.get_text())

    def test_module_cannot_consume_other_rules_or_load_another_scope(self):
        from mdprint.typography import module_rules

        for text in ("td { color:red", "td { color:red } /*", "p {font:inherit}", "@page { margin:0 }",
                     "td {color:red} main { display:none }", "font-size:var(--missing"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                module_rules("tables", text)
        blob = {"kind": "format", "module": "tables", "css": {
            "module_css": {"tables": "td {color:red}", "code": "display:none"}, "extra_css": "body{display:none}"}}
        recipe = presets._decode(blob)
        job, _ = presets.compose_module(Job(), recipe)
        self.assertEqual(job.css.module_css, {"tables": "td {color:red}"})
        self.assertEqual(job.css.extra_css, "")

    @unittest.skipUnless(os.environ.get("MDPRINT_RUN_VIVLIOSTYLE_TESTS"), "requires a print runtime")
    def test_shorthands_source_order_inline_and_selector_specificity(self):
        from mdprint.qt_gui.cascade import inspect_print
        html = """<style>p {margin-left:10pt; font-size:12pt; color:red}
        p {margin:2pt; font-size:9pt}
        #here {font-size:8pt}
        </style><main><p id="here" style="color:teal">Test</p></main>"""
        report = inspect_print(html, "#here", {2: "Module · blocks", 3: "Inline CSS"})
        self.assertIn("from margin", report)
        self.assertIn("later in source order", report)
        self.assertIn("higher specificity", report)
        self.assertIn("style attribute takes priority", report)
        self.assertIn("Module · blocks", report)
        self.assertIn("Inline CSS", report)
