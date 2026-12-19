"""Regression cases for Vivliostyle block constraints and saved job replay."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint import pipeline, presets
from mdprint.block_layout import annotation, code_measure
from mdprint.geometry import resolve
from mdprint.measure import DocumentParser, Table, elements
from mdprint.preset_scope import project
from mdprint.spec import Job
from mdprint.styles import get_style
from mdprint.table_layout import numeric_parts, partition
from mdprint.typesetting import Document
from mdprint.vivliostyle import inspect_content

TABLE = """Table: Quality checks
| Batch | Lot | Viscosity | Width | Height | Yield | Cost | Stability |
|---|---|---:|---:|---:|---:|---:|---:|
| A12 | blue | 1.234 kg | +0,45 mm | 2.45 mm | 35% | €124.50 | 1.4e−3 |
| B87 | red | 234.5 kg | −12,1 mm | 0.1 mm | 99% | €4.99 | 10.1e−5 |
"""
OPTIONS = dict(span=2, repeat=[1, 2], panel_columns=2, decimal="3:dot,4:comma,5:dot,7:dot,8:dot")
LINE = "START   ├───┐  path/to/files/with/several/segments/in/the/listing/and/inside   END"
SAMPLE = "# Batch report\n\n" + TABLE + "\n## Section\n\n```ascii\n" + LINE + "\n```\n\nFinal paragraph.\n"


class BlockLayouts(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = self.root / "sample.md"
        self.path.write_text(SAMPLE, encoding="utf-8")
        self.job = presets.default_job()
        self.job.renderer = "vivliostyle"
        self.job.inputs = [str(self.path)]
        self.job.content.columns = 4
        self.job.content.code_block_pt = 7
        self.style = get_style(self.job.effective_style_id())

    def document(self, job=None):
        job = job or self.job
        return Document(job, self.path, self.style, resolve(job, self.style), track_table_sources=True)

    def test_partition_and_decimal_boundaries(self):
        self.assertEqual(partition([15, 20, 35, 40, 16], 80, [0, 1], 0), [[0, 1, 2], [0, 1, 3], [0, 1, 4]])
        with self.assertRaisesRegex(ValueError, "wider span"):
            partition([60, 31], 90, [0], 0)
        for text, mode, left in [("−12,1 mm", "auto", "−12"), ("1.4e−3", "dot", "1"),
                                 ("±0.02 V", "dot", "±0"), ("$1,234.50", "dot", "$1,234"), ("+8.0 ± 0.2 kg", "auto", "+8"),
                                 ("42%", "auto", "42"), ("(€7,20)", "comma", "(€7")]:
            parts = numeric_parts(text, mode)
            self.assertEqual(parts[0], left)
            self.assertEqual("".join(parts), text)
        self.assertIsNone(numeric_parts("", "auto"))
        self.assertIsNone(numeric_parts("N/A", "auto"))

    def test_panel_headers_and_values_stay_together_with_repeated_keys(self):
        doc = self.document()
        table = doc.blocks()[1]
        self.assertEqual(table.columns, 8)
        self.job.block_layouts[table.key] = OPTIONS
        html, stats = doc.typeset()
        self.assertEqual(stats["table_spans"], [2, 2, 2])
        parser = DocumentParser()
        parser.feed(html)
        panels = [Table.read(node) for node in elements(parser.root, {"table"})]
        rows = [line.strip("|").split("|") for line in TABLE.splitlines()[1:] if "---" not in line]
        for i, panel in enumerate(panels):
            self.assertIn(f"Quality checks · Panel {i + 1} of 3", panel.caption)
            for original, projected in zip(rows, panel.headers + panel.rows, strict=True):
                expected = [original[k].strip() for k in (0, 1, 2 + i * 2, 3 + i * 2)]
                self.assertEqual([cell.text() for cell in projected], expected)
        self.assertEqual(len(doc.table_cells), 24)
        self.assertEqual(html.count(doc.table_prefix), 36)
        self.assertIn("mdp-decimal", html)
        self.assertNotIn("block_layouts", project(self.job, "format"))
        self.assertNotIn("block_layouts", project(self.job, "output"))
        reopened = Job.from_json(self.job.to_json())
        self.assertEqual(self.document(reopened).typeset()[0], html)
        self.path.write_text("Another paragraph.\n\n" + SAMPLE, encoding="utf-8")
        self.assertEqual(self.document().typeset()[1]["table_spans"], [2, 2, 2])

    def test_auto_panels_and_portable_annotations(self):
        self.assertEqual(annotation("<!-- mdprint:span = 3 -->"), {"span": 3})
        self.path.write_text("<!-- mdprint:span=1 repeat=1 decimal=auto rows=split -->\n\n" + TABLE,
                             encoding="utf-8")
        doc = self.document()
        key = doc.blocks()[0].key
        html, stats = doc.typeset()
        self.assertIn("break-inside:auto", html)
        self.assertGreater(len(stats["table_spans"]), 1)
        self.assertNotIn("mdprint:span=", html)
        self.job.block_layouts[key] = {"repeat": [9]}
        with self.assertRaisesRegex(ValueError, "Batch Lot.*1 to 8"):
            doc.typeset()
        self.job.block_layouts[key] = {"span": 5}
        with self.assertRaisesRegex(ValueError, "Batch Lot.*5 columns"):
            doc.typeset()

    def test_code_uses_intermediate_span_and_obeys_limits(self):
        doc = self.document()
        key = doc.blocks()[3].key
        _, stats = doc.typeset()
        code = stats["block_layouts"][-1]
        self.assertEqual((code["span"], code["size_pt"]), (3, 7))
        self.job.block_layouts[key] = {"span": 2, "max_span": 4}
        self.assertEqual(doc.typeset()[1]["block_layouts"][-1]["span"], 3)
        self.job.block_layouts[key] = {"max_span": 2, "min_pt": 6, "overflow": "stop"}
        with self.assertRaisesRegex(ValueError, "Code .*START.*Allow wrapping"):
            doc.typeset()
        self.job.block_layouts[key] = {"max_span": 2, "min_pt": 4, "overflow": "shrink"}
        html, stats = doc.typeset()
        self.assertIn(LINE, html)
        self.assertEqual(stats["shrunk_code_blocks"], 1)
        self.assertGreaterEqual(stats["block_layouts"][-1]["size_pt"], 4)
        self.job.block_layouts[key] = {"max_span": 1, "overflow": "wrap"}
        self.assertIn("mdp-code mdp-wrap", doc.typeset()[0])
        self.assertEqual(code_measure(["漢├e\u0301"], None, .5), 2)
        font = fitz.Font("helv")
        self.assertAlmostEqual(code_measure(["Wi"], font, .6), font.text_length("Wi", fontsize=1))

    def test_other_block_limits_and_orphan_diagnostic(self):
        self.path.write_text("![Chart](local.png)\n\n- list\n\n> test\n\nWord.\n", encoding="utf-8")
        doc = self.document()
        image, items, quote, paragraph = doc.blocks()
        self.job.block_layouts = {image.key: {"width_mm": 80, "max_mm": 100}, items.key: {"min_span": 2},
                                  quote.key: {"min_pt": 8}, paragraph.key: {"max_pt": 6}, "lost": {"span": 2}}
        html, stats = doc.typeset()
        self.assertIn("width:80mm", html)
        self.assertIn("font-size:8pt", html)
        self.assertIn("font-size:6pt", html)
        self.assertTrue(any("lost" in message for message in stats["markdown_warnings"]))
        self.job.block_layouts[image.key] = {"span": 1, "min_mm": 100}
        with self.assertRaisesRegex(ValueError, "Figure"):
            doc.typeset()

    def test_preflight_sees_missing_code_punctuation(self):
        path = self.root / "clipped.pdf"
        with fitz.open() as pdf:
            pdf.new_page().insert_text((30, 30), "a = [1, 2")
            pdf.save(path)
        findings = inspect_content('<body><pre class="mdp-code">a = [1, 2]</pre></body>', path)
        self.assertIn("Code block 1 · line 1", findings[0][1])

    @unittest.skipUnless(os.environ.get("MDPRINT_RUN_VIVLIOSTYLE_TESTS"), "requires a print runtime")
    def test_saved_job_cli_matches_tracked_proof(self):
        table = self.document().blocks()[1]
        self.job.block_layouts[table.key] = OPTIONS
        # A positioned source marker changes the drawing order of header
        # fills. GUI and CLI must use the same print markup and preflight.
        self.job.css.module_css = {"tables": "th { background: #e2f2ef }"}
        saved = self.job.save(self.root / "saved.json")
        build = pipeline.build_file(self.job, self.path, outdir=self.root, log_build=False, track_table_sources=True)
        self.assertEqual(len(build.table_hits), 36)
        self.assertEqual(len({hit.cell for hit in build.table_hits}), 24)
        self.assertFalse(build.content_findings)
        process = subprocess.run([sys.executable, "-m", "mdprint", "build", "--job", str(saved),
                                  "--out", str(self.root / "cli"), "--json"],
                                 text=True, capture_output=True, timeout=100)
        self.assertEqual(process.returncode, 0, process.stderr)
        result, = json.loads(process.stdout)
        self.assertEqual(result["stats"]["block_layouts"], build.stats["block_layouts"])
        self.assertFalse(result["content_findings"])
        for attr in ("print_pdf", "reader_pdf"):
            with fitz.open(result[attr]) as actual, fitz.open(getattr(build, attr)) as expected:
                self.assertEqual(actual[0].get_pixmap().digest, expected[0].get_pixmap().digest)
                self.assertEqual(actual[0].get_text(), expected[0].get_text())
                self.assertIn(LINE, actual[0].get_text())
                self.assertEqual(actual[0].get_text().count("A12"), 3)
                captions = [actual[0].search_for(f"Panel {i} of 3")[0] for i in range(1, 4)]
                self.assertAlmostEqual(captions[0].y0, captions[1].y0, delta=1)
                self.assertLess(captions[0].y0, captions[2].y0)

    def test_layout_trace_records_constraints_measurements_and_reasons(self):
        doc = self.document()
        table = doc.blocks()[1]
        self.job.block_layouts[table.key] = {"span": 2, "rows": "split", "overflow": "wrap"}
        _html, stats = doc.typeset()
        entries = stats["block_layouts"]
        table_entries = [entry for entry in entries if entry["kind"] == "table"]
        self.assertTrue(table_entries)
        for entry in table_entries:
            for key in ("key", "label", "span", "size_pt", "width_pt", "measured_height_pt",
                        "constraints", "reason", "placement", "source"):
                self.assertIn(key, entry)
            self.assertEqual(entry["source"], "job")
            self.assertEqual(entry["constraints"]["rows"], "split")
            self.assertIn("table placed in", entry["reason"])
            self.assertGreater(entry["width_pt"], 0)
        code_entries = [entry for entry in entries if entry["kind"] == "code"]
        self.assertTrue(code_entries)
        self.assertIn(code_entries[0]["placement"], {"column", "band", "companion", "foot-float"})
        self.assertTrue(code_entries[0]["reason"])
