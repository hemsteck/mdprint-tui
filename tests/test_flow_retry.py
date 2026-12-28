"""Measured wide-table tail retry: tail measurement, companion override and proof check."""
from __future__ import annotations

import os
import re
import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint import flow, pipeline, presets
from mdprint.geometry import resolve
from mdprint.source_map import TableCell, TableHit
from mdprint.styles import get_style
from mdprint.typesetting import Document


class TailMeasurementTest(unittest.TestCase):
    def test_measure_table_tails_groups_pages_and_measures_last_fragment(self):
        hits = [
            TableHit(0, (20, 50, 100, 70), TableCell("a.md", 1, 1, 1)),
            TableHit(1, (20, 40, 100, 65), TableCell("a.md", 40, 1, 1)),
            TableHit(1, (20, 65, 100, 80), TableCell("a.md", 41, 1, 1)),
            TableHit(0, (20, 90, 100, 110), TableCell("a.md", 100, 1, 2)),
        ]
        tails = flow.measure_table_tails(hits)
        self.assertEqual(tails[1]["pages"], [0, 1])
        self.assertEqual(tails[1]["page"], 1)
        self.assertEqual(tails[1]["rows"], 2)
        self.assertEqual(tails[1]["height"], 40.0)
        self.assertEqual(tails[2]["pages"], [0])
        self.assertEqual(tails[2]["height"], 20.0)

    def test_measured_tail_override_changes_companion_plan_without_losing_prose(self):
        job = presets.default_job()
        job.renderer = "vivliostyle"
        job.content.columns = 4
        style = get_style(job.effective_style_id())
        rows = "\n".join(f"| Evidence {i:03} | Follow-up needed after review |"
                         for i in range(1, 17))
        prose = "\n\n".join(f"Companion note {i} has one detail to check before approval."
                            for i in range(1, 7))
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "doc.md"
            source.write_text("# Review\n\n<!-- mdprint:span=3 -->\n\n"
                              "| Item | Status |\n| --- | --- |\n" + rows + "\n\n## Next section\n\n"
                              + prose + "\n", encoding="utf-8")
            document = Document(job, source, style, resolve(job, style))
            normal, _ = document.typeset()
            document.job._flow_measured_tails = {1: 12.0}
            retry, _ = document.typeset()
            document.job.__dict__.pop("_flow_measured_tails", None)
        def companion(html):
            match = re.search(r'<div class="mdp-fluid-companion"[^>]*>(.*?)</div>', html, re.S)
            return match.group(1) if match else ""
        normal_companion, retry_companion = companion(normal), companion(retry)
        self.assertGreater(len(normal_companion), len(retry_companion))
        for i in range(1, 7):
            self.assertIn(f"Companion note {i}", normal)
            self.assertIn(f"Companion note {i}", retry)

    @unittest.skipUnless(os.environ.get("MDPRINT_RUN_VIVLIOSTYLE_TESTS"),
                         "requires a local Vivliostyle runtime")
    def test_bounded_retry_runs_for_multipage_table_and_keeps_verified_content(self):
        job = presets.default_job()
        job.renderer = "vivliostyle"
        job.content.columns = 4
        job.content.body_size_pt = 7.5
        style = get_style(job.effective_style_id())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = "\n".join(f"| Evidence {i:03} | Follow-up needed after review |"
                             for i in range(1, 81))
            prose = "\n\n".join(f"Companion note {i} carries one more detail for approval."
                                for i in range(1, 11))
            source = root / "doc.md"
            source.write_text("# Review\n\n<!-- mdprint:span=3 -->\n\n"
                              "| Item | Status |\n| --- | --- |\n" + rows + "\n\n## Next section\n\n"
                              + prose + "\n", encoding="utf-8")
            result = pipeline.build_file(job, source, style=style, outdir=root, log_build=False,
                                         track_table_sources=True)
            info = result.stats.get("flow_retry") or {}
            self.assertTrue(info.get("attempted"), info)
            self.assertIn(info.get("kept"), {"initial", "retry"})
            self.assertIn("measured_tails", info)
            self.assertFalse(result.content_findings)
            with fitz.open(result.print_pdf) as pdf:
                text = "".join(page.get_text() for page in pdf)
            for i in range(1, 81):
                self.assertIn(f"Evidence {i:03}", text)
            for i in range(1, 11):
                self.assertEqual(text.count(f"Companion note {i} "), 1)


if __name__ == "__main__":
    unittest.main()
