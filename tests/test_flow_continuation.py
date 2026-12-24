"""Wide-table companion planning: measured prose splitting and reading order."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint import flow, presets
from mdprint.geometry import resolve
from mdprint.measure import DocumentParser, Element, Settings, elements
from mdprint.styles import get_style


def _children(markup: str):
    parser = DocumentParser()
    parser.feed(f"<main>{markup}</main>")
    parser.close()
    main = next(elements(parser.root, {"main"}))
    return main.children


class AdjacentFlowSplitTest(unittest.TestCase):
    def setUp(self):
        self.job = presets.default_job()
        self.job.renderer = "vivliostyle"
        self.job.content.columns = 4
        self.style = get_style(self.job.effective_style_id())
        self.settings = Settings.from_job(self.job, resolve(self.job, self.style))
        self.font = fitz.Font("hebo")

    def test_long_paragraph_splits_at_measured_line_and_tail_stays_in_flow(self):
        words = " ".join(f"word{i}" for i in range(1, 160))
        children = _children(f"<p>{words}</p>")
        height = 28.0
        companion, used = flow.adjacent_flow(children, 0, 1, height, self.settings, self.font)
        self.assertEqual(used, 0)
        self.assertTrue(companion)
        self.assertIn("word1 ", companion + " ")
        self.assertEqual(len(children), 1)
        self.assertIsInstance(children[0], Element)
        tail_text = children[0].text()
        self.assertTrue(tail_text.startswith("word"))
        # Reconstructing companion text + tail must preserve every word exactly once.
        combined_words = (flow.re.sub(r"<[^>]+>", " ", companion).split()
                          + tail_text.split())
        self.assertEqual(combined_words, words.split())
        self.assertGreater(len(tail_text.split()), 1)

    def test_heading_and_lead_stay_together_when_they_do_not_fit(self):
        children = _children("<h2>Next section</h2><p>Lead paragraph stays with the heading.</p>")
        # Enough room for the heading, not for heading + lead: nothing is moved or split.
        companion, used = flow.adjacent_flow(children, 0, 1, 6.0, self.settings, self.font)
        self.assertEqual((companion, used), ("", 0))
        self.assertEqual(len(children), 2)
        self.assertEqual(children[0].text(), "Next section")

    def test_heading_and_lead_move_as_one_group_when_they_fit(self):
        children = _children("<h2>Next section</h2><p>Short lead.</p><p>Later prose stays.</p>")
        height = (flow.measure_prose_height(children[0], self.settings, self.font)
                  + flow.measure_prose_height(children[1], self.settings, self.font) + 0.5)
        companion, used = flow.adjacent_flow(children, 0, 1, height, self.settings, self.font)
        self.assertEqual(used, 2)
        self.assertIn("mdp-fluid-section", companion)
        self.assertIn("Next section", companion)
        self.assertIn("Short lead.", companion)
        self.assertEqual(children[2].text(), "Later prose stays.")

    def test_forced_page_break_stops_companion_prose(self):
        # A ```pagebreak fence renders as a div.mdp-break: text after it belongs
        # to the NEXT page and must never be pulled into the table's free columns.
        children = _children(
            '<div class="mdp-break"></div><p>Next page prose must stay in the full flow.</p>')
        companion, used = flow.adjacent_flow(children, 0, 2, 200.0, self.settings, self.font)
        self.assertEqual((companion, used), ("", 0))
        self.assertEqual(len(children), 2)

    def test_chapter_divider_stops_companion_prose(self):
        # An h1.mdp-chapter-divider starts a fresh chapter on a new page.
        children = _children(
            '<h1 class="mdp-chapter-divider">Chapter</h1><p>Lead of the next chapter.</p>')
        companion, used = flow.adjacent_flow(children, 0, 2, 200.0, self.settings, self.font)
        self.assertEqual((companion, used), ("", 0))
        self.assertEqual(len(children), 2)

    def test_horizontal_rule_stops_companion_prose(self):
        children = _children('<hr><p>Prose below the rule stays in the flow.</p>')
        companion, used = flow.adjacent_flow(children, 0, 2, 200.0, self.settings, self.font)
        self.assertEqual((companion, used), ("", 0))

    def test_plain_prose_before_a_break_can_still_be_moved(self):
        # A paragraph BEFORE the break is on the same page as the table, so it
        # may fill the free columns; only what follows the break must stay put.
        children = _children(
            "<p>Same-page prose may fill the free columns.</p>"
            '<div class="mdp-break"></div><p>Next page prose.</p>')
        height = flow.measure_prose_height(children[0], self.settings, self.font) + 0.5
        companion, used = flow.adjacent_flow(children, 0, 1, height, self.settings, self.font)
        self.assertEqual(used, 1)
        self.assertIn("Same-page prose", companion)

    @unittest.skipUnless(os.environ.get("MDPRINT_RUN_VIVLIOSTYLE_TESTS"),
                         "requires a local Vivliostyle runtime")
    def test_long_table_last_fragment_keeps_companion_text_in_order(self):
        from mdprint import pipeline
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
            result = pipeline.build_file(self.job, source, style=self.style, outdir=root,
                                         log_build=False)
            self.assertFalse(result.content_findings)
            with fitz.open(result.print_pdf) as pdf:
                last_page = pdf[-1]
                table_x = last_page.search_for("Evidence 080")[0].x0
                hits = [last_page.search_for(f"Companion note {i}") for i in range(1, 11)]
                present = [hit[0] for hit in hits if hit]
                self.assertTrue(present, "companion prose must accompany the last fragment")
                self.assertTrue(all(hit.x0 > table_x for hit in present))
                text = "".join(page.get_text() for page in pdf)
                for i in range(1, 11):
                    self.assertEqual(text.count(f"Companion note {i} "), 1)


if __name__ == "__main__":
    unittest.main()
