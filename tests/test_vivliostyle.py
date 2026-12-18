"""Verify the Vivliostyle layout plan and, with the local runtime, its output."""
import os
import re
import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint import pipeline, presets
from mdprint.flow import FLOAT_LINK
from mdprint.geometry import resolve
from mdprint.source_map import TABLE_SOURCE_PREFIX
from mdprint.styles import get_style
from mdprint.typesetting import Document
from mdprint.vivliostyle import check_float_pages

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "dense-print-sample.md"


class VivliostyleTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name)
        self.job = presets.default_job()
        self.job.renderer = "vivliostyle"
        self.job.content.columns = 4
        self.job.content.body_size_pt = 7.5
        self.style = get_style(self.job.effective_style_id())

    def test_explicit_markdown_span_reaches_the_layout(self):
        source = self.path / "span.md"
        source.write_text("# Test\n\n<!-- mdprint:span=3 -->\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n",
                          encoding="utf-8")
        document = Document(self.job, source, self.style, resolve(self.job, self.style))
        html, stats = document.typeset()
        self.assertEqual(stats["table_spans"], [3])
        self.assertIn('style="--mdp-fluid-span:3"', html)
        self.assertNotIn("mdprint:span=3", html)

    def short_table_input(self):
        source = self.path / "float.md"
        source.write_text(
            "# Review\n\nReference paragraph.\n\nTable: Test results\n"
            "| Row identifier | More descriptive cell contents |\n| --- | --- |\n"
            "| Alpha marker | Demand stays below the chosen daily threshold |\n"
            "| Beta marker | Repeat the check after the morning shift |\n"
            "| Gamma marker | Read the entire note before final review |\n\n"
            "The following text can fill the space the table leaves open.\n",
            encoding="utf-8",
        )
        return source

    def test_short_captioned_table_is_a_float_with_a_tracked_anchor(self):
        source = self.short_table_input()
        document = Document(self.job, source, self.style, resolve(self.job, self.style))
        html, stats = document.typeset()
        self.assertEqual(stats["table_spans"], [2])
        self.assertIn('class="mdp-fluid-float"', html)
        self.assertIn(f"{FLOAT_LINK}1/anchor", html)
        self.assertIn(f"{FLOAT_LINK}1/end", html)
        self.job.content.table_page_floats = False
        inline, _ = document.typeset()
        self.assertNotIn('class="mdp-fluid-float"', inline)

    def test_float_guard_rejects_long_deferrals_and_split_tables(self):
        for table, end, expected in ((1, 1, True), (2, 2, False), (1, 2, False), (0, 0, True)):
            with self.subTest(table=table, end=end), fitz.open() as pdf:
                for _ in range(3):
                    pdf.new_page()
                for role, index in (("anchor", 0), ("table", table), ("end", end)):
                    pdf[index].insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(10, 10, 15, 15),
                                            "uri": f"{FLOAT_LINK}1/{role}"})
                path = self.path / f"guard-{table}-{end}.pdf"
                pdf.save(path)
                with fitz.open(path) as result:
                    self.assertEqual(check_float_pages(result, FLOAT_LINK, ["1"], strip=True), expected)
                    result.saveIncr()
                with fitz.open(path) as result:
                    self.assertFalse(any(page.get_links() for page in result))

    @unittest.skipUnless(os.environ.get("MDPRINT_RUN_VIVLIOSTYLE_TESTS"), "requires a local Vivliostyle runtime")
    def test_exact_print_and_reader_proof(self):
        result = pipeline.build_file(self.job, SAMPLE, style=self.style, outdir=self.path,
                                     proof_dir=self.path, log_build=False)
        self.assertIn("Vivliostyle", result.engine)
        self.assertFalse(result.content_findings)
        with fitz.open(result.print_pdf) as pdf:
            self.assertEqual(len(pdf), 2)
            self.assertIn("Vivliostyle", pdf.metadata["producer"])
            self.assertEqual(len(pdf.get_toc()), 9)
            self.assertEqual([len(page.search_for("Width in millimeters")) for page in pdf], [1, 1])
            rows = re.findall(r"(?m)^\s*(\d+) mm\s*$", "\n".join(page.get_text() for page in pdf))
            self.assertEqual([int(row) for row in rows], list(range(5, 151, 2)))
            self.assertGreater(pdf[1].search_for("Read the column headers again")[0].x0, 430)
        with fitz.open(result.reader_pdf) as reader:
            self.assertEqual(len(reader), result.logical_pages)

    @unittest.skipUnless(os.environ.get("MDPRINT_RUN_VIVLIOSTYLE_TESTS"), "requires a local Vivliostyle runtime")
    def test_table_sources_follow_continued_rows_in_a_combined_proof(self):
        first, second = self.path / "first.md", self.path / "second.md"
        first.write_text("# First chapter\n\nRead this before the table.\n", encoding="utf-8")
        prelude = "---\ntitle: Details\n---\n\n# Second chapter\n\nTable: Amounts\n| Id | Amount |\n| --- | ---: |\n"
        rows = ["| [Reference](https://example.com/) | 1 units |"]
        rows += [f"| item-{index} | {index} units |" for index in range(2, 100)]
        second.write_text(prelude + "\n".join(rows) + "\n", encoding="utf-8")
        self.job.inputs = [str(first), str(second)]
        self.job.combine = self.job.keep_html = self.job.sheet.cover_page = True
        self.job.content.columns, self.job.content.body_size_pt = 1, 10.0
        result = pipeline.build_file(self.job, first, style=self.style, outdir=self.path,
                                     log_build=False, track_table_sources=True)
        row = next(hit for hit in result.table_hits if hit.cell.line == 104 and hit.cell.column == 2)
        self.assertEqual(row.cell.path, str(second))
        headers = [hit.page for hit in result.table_hits if hit.cell.line == 8 and hit.cell.column == 2]
        self.assertGreater(row.page, min(headers))
        self.assertIn(row.page, headers)
        self.assertFalse(result.table_findings, result.table_findings)
        self.assertNotIn("table_hits", result.as_dict())
        self.assertNotIn(TABLE_SOURCE_PREFIX, Path(result.html_path).read_text(encoding="utf-8"))
        with fitz.open(result.reader_pdf) as pdf:
            self.assertIn("95 units", pdf[row.page].get_textbox(fitz.Rect(row.box)))
            links = {link.get("uri", "") for page in pdf for link in page.get_links()}
            self.assertIn("https://example.com/", links)
            self.assertFalse(any(uri.startswith(TABLE_SOURCE_PREFIX) for uri in links))
        with fitz.open(result.print_pdf) as pdf:
            self.assertFalse(any(link.get("uri", "").startswith(TABLE_SOURCE_PREFIX)
                                 for page in pdf for link in page.get_links()))

    @unittest.skipUnless(os.environ.get("MDPRINT_RUN_VIVLIOSTYLE_TESTS"), "requires a local Vivliostyle runtime")
    def test_preflight_names_the_markdown_line_of_a_hidden_table_row(self):
        source = self.path / "hidden-row.md"
        source.write_text("# Records\n\n| Id | Value |\n| --- | --- |\n"
                          "| first | retained |\n| second | hidden |\n| third | retained |\n", encoding="utf-8")
        self.job.inputs = [str(source)]
        self.job.css.extra_css = "tbody tr:nth-child(2) { display: none; }"
        proof = pipeline.build_file(self.job, source, outdir=self.path, emit_extras=False,
                                    log_build=False, track_table_sources=True)
        self.assertEqual([(issue.cell.line, issue.reason) for issue in proof.table_findings], [(6, "row-unlocated")])
        self.assertIn((None, proof.table_findings[0].message()), proof.content_findings)

    @unittest.skipUnless(os.environ.get("MDPRINT_RUN_VIVLIOSTYLE_TESTS"), "requires a local Vivliostyle runtime")
    def test_global_callout_colours_override_both_kind_presets(self):
        source = self.path / "callouts.md"
        source.write_text("# Proof\n\n> [!NOTE]\n> A note.\n\n> [!WARNING]\n> A warning.\n", encoding="utf-8")
        self.job.inputs = [str(source)]
        self.job.css.variables = {"--mdp-callout-bg": "#ffaacc", "--mdp-callout-ink": "#123456"}
        result = pipeline.build_file(self.job, source, outdir=self.path, emit_extras=False, log_build=False)
        with fitz.open(result.print_pdf) as pdf:
            fills = [tuple(round(channel * 255) for channel in drawing["fill"])
                     for page in pdf for drawing in page.get_drawings() if drawing["fill"] is not None]
        self.assertEqual(fills.count((255, 170, 204)), 2)
        self.assertEqual(fills.count((18, 52, 86)), 2)

    @unittest.skipUnless(os.environ.get("MDPRINT_RUN_VIVLIOSTYLE_TESTS"), "requires a local Vivliostyle runtime")
    def test_short_table_floats_below_following_prose_without_tracking_links(self):
        result = pipeline.build_file(self.job, self.short_table_input(), style=self.style, outdir=self.path,
                                     log_build=False)
        self.assertFalse(result.content_findings)
        with fitz.open(result.print_pdf) as pdf:
            self.assertEqual(len(pdf), 1)
            page = pdf[0]
            caption = page.search_for("Test results")[0]
            prose = page.search_for("The following text")[0]
            self.assertGreater(caption.y0, prose.y0)
            self.assertGreater(page.search_for("Gamma marker")[0].y0, caption.y0)
            self.assertFalse(any(link.get("uri", "").startswith(FLOAT_LINK) for link in page.get_links()))

    @unittest.skipUnless(os.environ.get("MDPRINT_RUN_VIVLIOSTYLE_TESTS"), "requires a local Vivliostyle runtime")
    def test_style_controls_in_a_combined_packet(self):
        first, second = self.path / "first.md", self.path / "second.md"
        first.write_text("# Packet introduction\n\n"
                         + "\n\n".join(f"Paragraph {i:02} describes a separate observation."
                                        for i in range(24)), encoding="utf-8")
        second.write_text(
            "# Packet appendix\n\n<!-- mdprint:span=2 -->\n\n"
            "Table: Packet values\n| Label | Value |\n| --- | --- |\n| Last measurement | 200 |\n\n"
            "## Neighboring section\n\nRead this beside the table.\n\n"
            ' ```text title="Packet code listing"\n'
            "CODEPROBE " + "x" * 23 + "\n```\n",
            encoding="utf-8",
        )
        self.job.inputs = [str(first), str(second)]
        self.job.combine = True
        self.job.content.table_page_floats = False
        self.job.content.code_caption = True
        for rule, caption, code_size in (("none", "above", "8pt"), ("solid", "below", "calc(9pt + 1pt)")):
            with self.subTest(rule=rule):
                self.job.content.column_rule = rule
                self.job.content.table_caption = caption
                self.job.css.variables = {"code-size": code_size}
                result = pipeline.build_file(self.job, first, style=self.style, outdir=self.path,
                                             log_build=False)
                self.assertFalse(result.content_findings)
                with fitz.open(result.print_pdf) as pdf:
                    self.assertEqual(len(pdf), 2)
                    intro, appendix = pdf[0], pdf[1]
                    self.assertTrue(intro.search_for("Paragraph 23"))
                    self.assertTrue(appendix.search_for("Packet appendix"))
                    # A narrow, tall drawing in the text area is a printed column rule.
                    lines = [d for d in intro.get_drawings() if d["rect"].width < 2 and d["rect"].height > 30]
                    self.assertEqual(bool(lines), rule == "solid")
                    values = appendix.search_for("Packet values")[0]
                    last_row = appendix.search_for("Last measurement")[0]
                    self.assertEqual(values.y0 > last_row.y0, caption == "below")
                    neighbor = appendix.search_for("Neighboring section")[0]
                    lead = appendix.search_for("Read this beside")[0]
                    self.assertGreater(neighbor.x0, last_row.x1)
                    self.assertAlmostEqual(lead.x0, neighbor.x0, delta=5)
                    self.assertGreater(lead.y0, neighbor.y0)
                    listing = appendix.search_for("Packet code listing")[0]
                    spans = [span for block in appendix.get_text("dict")["blocks"]
                             for line in block.get("lines", []) for span in line["spans"]]
                    code = next(span for span in spans if span["text"].startswith("CODEPROBE"))
                    self.assertAlmostEqual(code["size"], 10 if rule == "solid" else 8, delta=0.1)
                    self.assertGreater(listing.y0, code["bbox"][1])

    @unittest.skipUnless(os.environ.get("MDPRINT_RUN_VIVLIOSTYLE_TESTS"), "requires a local Vivliostyle runtime")
    def test_heading_keep_toggle_changes_the_printed_page(self):
        source = self.path / "heading-keep.md"
        source.write_text("Page filler\n\n## Review heading\n\nReview paragraph.\n", encoding="utf-8")
        self.job.content.columns = 1
        self.job.content.margins_mm = [10] * 4
        self.job.css.extra_css = (
            "main p:first-of-type {height: 265mm;} "
            "h2 + p {height: 20mm; break-inside: avoid;}"
        )
        for keep in (False, True):
            with self.subTest(keep=keep):
                self.job.content.keep_headings_with_next = keep
                result = pipeline.build_file(self.job, source, style=self.style, outdir=self.path,
                                             log_build=False)
                with fitz.open(result.print_pdf) as pdf:
                    self.assertEqual(len(pdf), 2)
                    self.assertTrue(pdf[int(keep)].search_for("Review heading"))
                    self.assertTrue(pdf[1].search_for("Review paragraph."))

    @unittest.skipUnless(os.environ.get("MDPRINT_RUN_VIVLIOSTYLE_TESTS"), "requires a local Vivliostyle runtime")
    def test_several_prose_blocks_use_free_tracks_alongside_a_table(self):
        source = self.path / "side-prose.md"
        rows = "\n".join(f"| Evidence {i:02} | Follow-up needed after review |" for i in range(1, 17))
        prose = "\n\n".join(f"Review note {i} has one detail to check before approval." for i in range(1, 7))
        source.write_text("# Review\n\n<!-- mdprint:span=2 -->\n\n| Item | Status |\n| --- | --- |\n"
                          + rows + "\n\n## Next section\n\n" + prose + "\n", encoding="utf-8")
        result = pipeline.build_file(self.job, source, style=self.style, outdir=self.path, log_build=False)
        self.assertFalse(result.content_findings)
        with fitz.open(result.print_pdf) as pdf:
            self.assertEqual(len(pdf), 1)
            page = pdf[0]
            last_row = page.search_for("Evidence 16")[0]
            start = page.search_for("Evidence 01")[0]
            hits = [page.search_for(f"Review note {i}")[0] for i in range(1, 7)]
            self.assertTrue(all(hit.x0 > start.x1 and hit.y0 < last_row.y0 for hit in hits))
            self.assertGreater(hits[-1].x0 - hits[0].x0, 100)
            self.assertEqual(re.findall(r"Review note (\d)", page.get_text()), list("123456"))
        self.job.content.wide_table_flow = "prose-below"
        result = pipeline.build_file(self.job, source, style=self.style, outdir=self.path, log_build=False)
        self.assertFalse(result.content_findings)
        with fitz.open(result.print_pdf) as pdf:
            page = pdf[0]
            row = page.search_for("Evidence 16")[0]
            self.assertGreater(page.search_for("Review note 1")[0].y0, row.y1)
            self.assertEqual(re.findall(r"Review note (\d)", page.get_text()), list("123456"))
