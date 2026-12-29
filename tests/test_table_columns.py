"""Measured auto table columns: bounds, balanced slack, dash weights and PDFs."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mdprint.table_columns import measure_column_bounds, normalise_rows, solve_widths

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "styles"


class FakeFont:
    """Deterministic monospace-ish metrics (0.55 em per character)."""

    def text_length(self, text, fontsize=10):
        return len(str(text)) * float(fontsize) * 0.55


class ColumnSolverTest(unittest.TestCase):
    def test_bounds_respect_content_floor_and_per_column_min_max(self):
        rows = [["ID", "Description"], ["A", "This is a much longer description that wraps"]]
        bounds = measure_column_bounds(rows, FakeFont(), 10, padding=3,
                                       column_min_pt=[35, 0], column_max_pt=[60, 200])
        self.assertEqual(len(bounds.minimum), 2)
        self.assertGreaterEqual(bounds.minimum[0], 35)
        self.assertLessEqual(bounds.preferred[0], bounds.minimum[0] + 1e-6)
        self.assertLessEqual(bounds.minimum[0], 66.0)  # cap 60 + 2*padding
        self.assertGreater(bounds.preferred[1], bounds.preferred[0])

    def test_widths_fill_available_and_share_slack_balanced(self):
        rows = [["a", "b"], ["c", "d"]]
        solution = solve_widths(rows, FakeFont(), 10, 300, dash_weights=None)
        self.assertAlmostEqual(sum(solution.widths), 300, places=5)
        self.assertAlmostEqual(solution.widths[0], 150, delta=0.01)
        self.assertAlmostEqual(solution.widths[1], 150, delta=0.01)
        self.assertFalse(solution.overflow)
        self.assertAlmostEqual(sum(solution.percents), 100, places=5)

    def test_dash_weights_bias_balanced_slack(self):
        rows = [["a", "b"], ["c", "d"]]
        solution = solve_widths(rows, FakeFont(), 10, 300, dash_weights=[1, 3])
        self.assertAlmostEqual(sum(solution.widths), 300, places=5)
        self.assertGreater(solution.widths[1], solution.widths[0] * 2.2)
        self.assertAlmostEqual(solution.widths[0] / solution.widths[1], 1 / 3, delta=0.08)

    def test_content_proportions_win_when_content_is_uneven(self):
        rows = [["ID", "Notes"], ["1", "A much longer note that needs much more room"]]
        solution = solve_widths(rows, FakeFont(), 10, 320)
        self.assertGreater(solution.widths[1], solution.widths[0] * 2)
        self.assertAlmostEqual(sum(solution.widths), 320, places=5)

    def test_overflow_safety_strict_and_nonstrict(self):
        rows = [["header" + str(i) for i in range(18)], ["value" + str(i) for i in range(18)]]
        with self.assertRaisesRegex(ValueError, "too many fields"):
            solve_widths(rows, FakeFont(), 10, 80, strict=True)
        solution = solve_widths(rows, FakeFont(), 10, 80, strict=False)
        self.assertTrue(solution.overflow)
        self.assertEqual(len(solution.widths), 18)
        self.assertTrue(all(width >= 0 for width in solution.widths))
        self.assertAlmostEqual(sum(solution.widths), 80, places=5)

    def test_minimum_pt_floor_models_decimal_alignment(self):
        rows = [["Value"], ["12.5"], ["1234.50"]]
        solution = solve_widths(rows, FakeFont(), 10, 300, column_min_pt=[60])
        self.assertGreaterEqual(solution.widths[0], 60 - 1e-6)
        self.assertAlmostEqual(sum(solution.widths), 300, places=5)

    def test_normalise_rows_accepts_cell_objects(self):
        class Cell:
            def __init__(self, text):
                self._text = text

            def text(self):
                return self._text
        rows = normalise_rows([[Cell("  a   b "), " c\u00a0d "]])
        self.assertEqual(rows, [["a b", "c d"]])


class AutoMarkupTest(unittest.TestCase):
    def build(self, source, **content):
        from mdprint import cssbuild, mdrender
        from mdprint.geometry import resolve
        from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
        from mdprint.styles import get_style
        style = get_style("t-plain", FIXTURES)
        job = Job(mode="pages", style_id=style.id,
                  content=ContentSpec(columns=4, **content),
                  css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)),
                  sheet=SheetSpec(paper="A4"))
        geom = resolve(job, style)
        code_pt = float(cssbuild.override_vars(job, style, geom)["--mdp-code-size"]
                        .removesuffix("pt"))
        markup, _body, stats = mdrender.build_html(source, geom, style, job, code_pt)
        return markup, stats, geom, job

    def widths(self, markup):
        import re
        return [float(value) for value in
                re.findall(r'<col style="width:([\d.]+)%">', markup)]

    def test_auto_layout_emits_measured_nonuniform_columns(self):
        source = ("| ID | Notes |\n|---|---|\n| A | This is a long description that wraps over lines |\n")
        markup, _stats, _geom, _job = self.build(source, table_layout="auto")
        widths = self.widths(markup)
        self.assertEqual(len(widths), 2)
        self.assertAlmostEqual(sum(widths), 100, delta=0.1)
        self.assertGreater(widths[1], widths[0] * 2)
        self.assertNotIn("<colgroup>", self.build(source)[0], "style layout leaves widths to CSS")

    def test_auto_layout_uses_dash_weights(self):
        source = "| a | b |\n|:--:|------:|\n| c | d |\n"
        narrow, _stats, _geom, _job = self.build(source, table_layout="auto",
                                                  table_width_from_dashes=False)
        weighted, _stats, _geom, _job = self.build(source, table_layout="auto",
                                                   table_width_from_dashes=True)
        left, right = self.widths(narrow)
        weighted_left, weighted_right = self.widths(weighted)
        self.assertAlmostEqual(left, 50, delta=0.1)
        self.assertAlmostEqual(right, 50, delta=0.1)
        self.assertGreater(weighted_right, right)
        self.assertLess(weighted_left, left)
        self.assertAlmostEqual(weighted_left + weighted_right, 100, delta=0.1)

    def test_float_wrap_wins_over_full_table_span(self):
        source = "| ID | Notes |\n|---|---|\n| A | text |\n"
        markup, stats, _geom, _job = self.build(source, table_wrap="left", table_span="full")
        self.assertIn("mdp-table-wrap-left", markup)
        self.assertNotIn("mdp-table-wide", markup)
        self.assertEqual(stats["wide_tables"], 0)
        widths = self.widths(markup) if "<colgroup>" in markup else []
        if widths:
            self.assertEqual(len(widths), 2)

    def test_explicit_span_beats_span_floor_and_toggle(self):
        source = "| a | b |\n|---|---|\n| c | d |\n"
        markup, stats, _geom, _job = self.build(source, table_span="half",
                                                span_wide_tables=False, span_min_table_cols=4)
        self.assertIn("mdp-table-wide", markup)
        self.assertEqual(stats["span_widths"], [2])
        markup, stats, _geom, _job = self.build(source, table_span="full",
                                                span_wide_tables=False, span_min_table_cols=4)
        self.assertEqual(stats["span_widths"], [4])
        self.assertIn("mdp-table-wide", markup)


def have_renderer() -> bool:
    from mdprint import render
    try:
        return bool(render.find_browser())
    except Exception:
        return False


@unittest.skipUnless(have_renderer(), "no Chromium/Edge for PDF rendering")
class AutoColumnRenderTest(unittest.TestCase):
    def test_measured_columns_reach_the_printed_pdf(self):
        import pymupdf as fitz

        from mdprint import pipeline
        from mdprint.geometry import resolve
        from mdprint.paper import PT_PER_MM
        from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
        from mdprint.styles import get_style
        from mdprint.warmbrowser import DocumentLoadError

        style = get_style("01-ieee-compact")
        job = Job(mode="pages", style_id=style.id, renderer="chromium",
                  content=ContentSpec(columns=1, table_layout="auto"),
                  css=CssSpec(style_id=style.id), sheet=SheetSpec(paper="A4"))
        geom = resolve(job, style)
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "auto-columns.md"
            source.write_text(
                "| ID | Notes |\n|---|---|\n"
                "| A | A much longer note that needs a wide column |\n",
                encoding="utf-8")
            try:
                result = pipeline.build_file(job, source, style=style)
            except DocumentLoadError as error:
                if "ERR_BLOCKED_BY_ADMINISTRATOR" in str(error):
                    self.skipTest("Chromium policy blocks local print documents")
                raise
            doc = fitz.open(result.print_pdf)
            try:
                header = {}
                for word in doc[0].get_text("words"):
                    if word[4] in {"ID", "Notes"}:
                        header[word[4]] = word[0]
                self.assertEqual(set(header), {"ID", "Notes"})
                first_column = header["Notes"] - header["ID"]
                table_width = geom.column_w_mm * PT_PER_MM
                # The short ID column must stay well under half the table; a fixed
                # 50/50 layout would fail this and the long Notes column gets the rest.
                self.assertLess(first_column, table_width * 0.4,
                                f"ID column {first_column:.1f} pt of {table_width:.1f} pt table")
                self.assertGreater(first_column, 0)
            finally:
                doc.close()


if __name__ == "__main__":
    unittest.main()
