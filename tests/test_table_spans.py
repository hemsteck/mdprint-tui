"""Table widening: a table spans as many text columns as it is wide.

`column-span: all` is the browser's only way out of a column flow, so a partial span is
expressed as a *width*: `mdp-span-N` = N column widths plus the N-1 gaps.  The markup
tests check the grading, the render test checks that the width really lands in the PDF
(measured from the header cells' x positions, not from rules — with collapsed borders
every cell draws its own rule, which makes rules useless as a width probe).
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from mdprint import cssbuild, mdrender, pipeline
from mdprint.geometry import resolve
from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
from mdprint.styles import get_style

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "styles"
SAMPLE = Path(__file__).resolve().parent / "fixtures" / "sample.md"


def have_renderer() -> bool:
    from mdprint import render
    try:
        return bool(render.find_browser())
    except Exception:
        return False


def table_doc(widths) -> str:
    """Markdown with one table per requested column count."""
    parts = []
    for n in widths:
        head = " | ".join(f"H{i}" for i in range(n))
        rule = " | ".join("---" for _ in range(n))
        row = " | ".join(f"c{i}" for i in range(n))
        parts.append(f"| {head} |\n| {rule} |\n| {row} |")
    head = " | ".join(f"H{i}" for i in range(3))
    return "# Spans\n\nText before the tables.\n\n" + "\n\n".join(parts) + "\n"


class SpanMarkupTest(unittest.TestCase):
    """The grading rule itself — which table gets which span, and the class it carries."""

    def render(self, columns=4, source=None, **content_kw):
        style = get_style("t-plain", FIXTURES)
        job = Job(mode="pages", style_id=style.id,
                  content=ContentSpec(columns=columns, **content_kw),
                  css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)),
                  sheet=SheetSpec(paper="A4"))
        geom = resolve(job, style)
        code_pt = float(cssbuild.override_vars(job, style, geom)["--mdp-code-size"]
                        .removesuffix("pt"))
        markup, _body, stats = mdrender.build_html(
            source or table_doc((1, 2, 3, 4, 7)), geom, style, job, code_pt)
        return markup, stats, geom, job

    def test_span_follows_the_table_width(self):
        """4 text columns: a 2-column table spans 2, a 3-column one 3, wider ones all 4."""
        markup, stats, geom, _job = self.render(columns=4)
        self.assertEqual(geom.content_columns, 4)
        self.assertEqual(stats["span_widths"], [2, 3, 4, 4],
                         "1-column stays inline, then 2, 3, and full width")
        self.assertEqual(stats["wide_tables"], 4)
        self.assertIn('class="mdp-span mdp-span-2 mdp-table-wide"', markup)
        self.assertIn('class="mdp-span mdp-span-3 mdp-table-wide"', markup)
        # the full width needs no width rule: `table{width:100%}` already spans the text
        self.assertEqual(markup.count('class="mdp-span mdp-table-wide"'), 2,
                         "the 4- and 7-column tables span everything")

    def test_grades_adapt_to_the_text_width(self):
        for columns, expected in ((2, [2, 2, 2, 2]), (3, [2, 3, 3, 3]), (4, [2, 3, 4, 4]),
                                  (6, [2, 3, 4, 6])):
            _m, stats, geom, _j = self.render(columns=columns)
            self.assertEqual(stats["span_widths"], expected,
                             f"{geom.content_columns} text columns")

    def test_narrow_tables_stay_inside_their_column(self):
        markup, stats, _geom, _job = self.render(columns=4)
        first = markup[markup.index("<table"):]
        self.assertTrue(first.startswith("<table data-mdp-role=\"table\">"),
                        "the 1-column table stays inside its column")
        self.assertEqual(stats["tables"], 5)

    def test_a_single_text_column_has_nothing_to_span(self):
        _m, stats, _geom, _job = self.render(columns=1)
        self.assertEqual(stats["wide_tables"], 0)
        self.assertEqual(stats["span_widths"], [])

    def test_the_switch_turns_widening_off(self):
        _m, stats, _geom, _job = self.render(columns=4, span_wide_tables=False)
        self.assertEqual(stats["wide_tables"], 0)

    def test_explicit_table_width_modes(self):
        """column keeps tables in one column; half = two of four; full = all four."""
        _m, stats, _geom, _job = self.render(columns=4, table_span="column")
        self.assertEqual(stats["wide_tables"], 0)
        _m, stats, _geom, _job = self.render(columns=4, table_span="half")
        self.assertEqual(stats["span_widths"], [2, 2, 2, 2, 2])
        self.assertEqual(stats["wide_tables"], 5)
        markup, stats, _geom, _job = self.render(columns=4, table_span="full")
        self.assertEqual(stats["span_widths"], [4, 4, 4, 4, 4])
        self.assertEqual(markup.count('class="mdp-span mdp-table-wide"'), 5)

    def test_table_width_is_a_job_setting_with_validation(self):
        from mdprint import fields
        from mdprint.spec import Job
        self.assertEqual(Job().content.table_span, "auto")
        self.assertEqual(fields.FIELDS_BY_KEY["content.table_span"].choices,
                         ("auto", "column", "half", "full"))
        fields.set_value(Job(), "content.table_span", "half")
        bad = Job()
        bad.content.table_span = "diagonal"
        self.assertIn("content.table_span.invalid",
                      {issue.code for issue in bad.validate_findings()})

    def test_the_floor_can_hold_tables_inside_their_column(self):
        """`span_min_table_cols` is a floor: 4 means only 4+ column tables widen."""
        _m, stats, _geom, _job = self.render(columns=4, span_min_table_cols=4)
        self.assertEqual(stats["span_widths"], [4, 4])

    def test_the_width_variable_is_published(self):
        style = get_style("t-plain", FIXTURES)
        job = Job(mode="pages", style_id=style.id, content=ContentSpec(columns=4),
                  css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)),
                  sheet=SheetSpec(paper="A4"))
        geom = resolve(job, style)
        variables = cssbuild.override_vars(job, style, geom)
        self.assertIn("--mdp-column-width", variables)
        self.assertIn("--mdp-column-gap", variables)
        css = cssbuild.build_css(job, style, geom)
        for grade in (2, 3, 4):
            self.assertIn(f"main .mdp-span-{grade}{{width:calc({grade}*"
                          "var(--mdp-column-width)", css,
                          f"the {grade}-column width rule must be in the CSS")


@unittest.skipUnless(have_renderer(), "no Chromium/Edge for PDF rendering")
class SpanRenderTest(unittest.TestCase):
    """The graded width must really reach the printed page."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_partial_spans_reach_the_pdf(self):
        import pymupdf

        from mdprint.warmbrowser import DocumentLoadError

        mm = 72 / 25.4
        style = get_style("01-ieee-compact")
        job = Job(mode="pages", style_id=style.id, renderer="chromium", content=ContentSpec(columns=4),
                  css=CssSpec(style_id=style.id), sheet=SheetSpec(paper="A4"))
        source = Path(self.dir) / "spans.md"
        source.write_text(table_doc((2, 3, 4)), encoding="utf-8")
        try:
            result = pipeline.build_file(job, source, style=style)
        except DocumentLoadError as error:
            if "ERR_BLOCKED_BY_ADMINISTRATOR" in str(error):
                self.skipTest("Chromium policy blocks local print documents")
            raise
        doc = pymupdf.open(result.print_pdf)
        try:
            page = doc[0]
            geom = resolve(job, style)
            pitch = geom.column_w_mm + geom.column_gap_mm
            rows: dict[float, list[tuple[float, str]]] = {}
            for word in page.get_text("words"):
                x0, y0, text = word[0], word[1], word[4]
                if text.startswith("H") and text[1:].isdigit():
                    rows.setdefault(round(y0, 1), []).append((x0 / mm, text))
            tables = [sorted(cells) for cells in rows.values() if len(cells) > 1]
            self.assertEqual(len(tables), 3, "three tables on the page")
            measured = [round(cells[-1][0] - cells[0][0], 1) for cells in tables]
            expected = [round((len(cells) - 1) * pitch, 1) for cells in tables]
            for got, want, cells in zip(measured, expected, tables):
                self.assertAlmostEqual(
                    got, want, delta=5.0,
                    msg=f"{len(cells)}-column table: header pitch {got} mm, expected "
                        f"{want} mm (one column is {geom.column_w_mm:.1f} mm)")
        finally:
            doc.close()


if __name__ == "__main__":
    unittest.main()
