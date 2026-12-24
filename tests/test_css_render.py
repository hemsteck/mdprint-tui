"""CSS composition, variable overrides, scaling and the Markdown renderer."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mdprint import cssbuild, mdrender
from mdprint.geometry import resolve
from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
from mdprint.styles import base_vars, get_style, strip_at_page

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "styles"
SAMPLE = (Path(__file__).resolve().parent / "fixtures" / "sample.md").read_text("utf-8")


def make_job(style_id="t-plain", mode="booklet", **sheet_kw):
    style = get_style(style_id, FIXTURES)
    job = Job(mode=mode, style_id=style.id,
              css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)),
              sheet=SheetSpec(**sheet_kw))
    return job, style


class TestCssBuild(unittest.TestCase):
    def test_single_page_rule_with_exact_size(self):
        job, style = make_job()
        job.sheet.pages_per_sheet = 16
        job.content.margins_mm = [2, 2, 2, 2]
        geom = resolve(job, style)
        css = cssbuild.build_css(job, style, geom)
        self.assertEqual(css.count("@page"), 1)
        self.assertIn("size: 74.25mm 105mm", css)
        self.assertIn("margin: 2mm 2mm 2mm 2mm", css)

    def test_style_at_page_is_stripped(self):
        css = "/* x */\n@page { size: A4; margin: 5mm; }\nbody { color: red }\n"
        out = strip_at_page(css)
        self.assertNotIn("@page", out)
        self.assertIn("body", out)

    def test_extra_css_is_last(self):
        job, style = make_job()
        job.css.extra_css = "/* USER-MARK */"
        geom = resolve(job, style)
        css = cssbuild.build_css(job, style, geom)
        self.assertGreater(css.index("USER-MARK"), css.index("job overrides"))

    def test_auto_scale_applies_to_body_and_code(self):
        style = get_style("t-air", FIXTURES)
        job = Job(mode="pages", style_id=style.id, content=ContentSpec(columns=1),
                  css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)),
                  sheet=SheetSpec(paper="A5", orientation="portrait"))
        geom = resolve(job, style)
        self.assertAlmostEqual(geom.scale, 1.0, places=6)
        v = cssbuild.override_vars(job, style, geom)
        self.assertEqual(v["--mdp-body-size"], "7pt")
        geom.scale = 0.841
        v = cssbuild.override_vars(job, style, geom)
        self.assertAlmostEqual(float(v["--mdp-body-size"].removesuffix("pt")), 5.887, places=3)

    def test_scale_override_and_no_auto_scale(self):
        style = get_style("t-plain", FIXTURES)
        job = Job(mode="pages", style_id=style.id, content=ContentSpec(scale_override=2.0),
                  css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)),
                  sheet=SheetSpec(paper="A4", orientation="portrait"))
        geom = resolve(job, style)
        self.assertEqual(geom.scale, 2.0)
        job.content.scale_override = None
        job.content.auto_scale = False
        geom = resolve(job, style)
        self.assertEqual(geom.scale, 1.0)

    def test_relative_scaling_multiplies_style_values(self):
        style = get_style("t-air", FIXTURES)
        content = ContentSpec(columns=1, headings_scale=1.25, code_scale=0.8,
                              table_scale=1.2, quote_scale=0.9)
        job = Job(mode="pages", style_id=style.id, content=content,
                  css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)),
                  sheet=SheetSpec(paper="A5", orientation="portrait"))
        geom = resolve(job, style)
        geom.scale = 1.0
        v = cssbuild.override_vars(job, style, geom)
        self.assertAlmostEqual(float(v["--mdp-h1-scale"]), 1.55 * 1.25, places=4)
        self.assertAlmostEqual(float(v["--mdp-code-size"].removesuffix("pt")), 5.2 * 0.8, places=3)
        self.assertAlmostEqual(float(v["--mdp-table-size"].removesuffix("em")), 0.88 * 1.2, places=4)
        self.assertAlmostEqual(float(v["--mdp-quote-size"].removesuffix("em")), 0.96 * 0.9, places=4)

    def test_spacing_scales_with_page(self):
        style = get_style("t-plain", FIXTURES)
        job = Job(mode="pages", style_id=style.id, content=ContentSpec(columns=1, para_gap_mm=None),
                  css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)),
                  sheet=SheetSpec(paper="A4", orientation="portrait"))
        geom = resolve(job, style)
        v = cssbuild.override_vars(job, style, geom)
        # A7 values scaled up by the A4 factor
        self.assertAlmostEqual(float(v["--mdp-para-gap"].removesuffix("mm")),
                               0.22 * geom.scale, places=3)
        self.assertIn("mm", v["--mdp-list-indent"])

    def test_column_rule_choices(self):
        job, style = make_job()
        geom = resolve(job, style)
        self.assertNotIn("--mdp-column-rule-width", cssbuild.override_vars(job, style, geom))
        for choice, width in (("none", "0"), ("hairline", "0.18pt"), ("solid", "0.4pt")):
            job.content.column_rule = choice
            v = cssbuild.override_vars(job, style, geom)
            self.assertEqual(v["--mdp-column-rule-width"], width)
        job.content.column_rule = "dashed"
        v = cssbuild.override_vars(job, style, geom)
        self.assertEqual(v["--mdp-column-rule-style"], "dashed")

    def test_columns_and_gap_injected(self):
        job, style = make_job(mode="pages", paper="A4")
        job.content.columns = 4
        job.content.column_gap_mm = 3.5
        geom = resolve(job, style)
        v = cssbuild.override_vars(job, style, geom)
        self.assertEqual(v["--mdp-columns"], "4")
        self.assertEqual(v["--mdp-column-gap"], "3.5mm")

    def test_font_dir_emits_font_face(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "Inter-SemiBold.ttf").write_bytes(b"stub")
            Path(d, "Go-Light.otf").write_bytes(b"stub")
            Path(d, "notes.txt").write_text("ignore me")
            job, style = make_job()
            job.css.font_dir = d
            geom = resolve(job, style)
            css = cssbuild.build_css(job, style, geom)
        self.assertEqual(css.count("@font-face"), 2)
        self.assertIn('font-family:"Inter"', css)
        self.assertIn("font-weight:600", css)
        self.assertIn('font-family:"Go"', css)
        self.assertIn("font-weight:300", css)
        # the guard is about the fixture's stray file leaking into a @font-face — assert
        # that, not the English word (a comment may legitimately contain it)
        self.assertNotIn("notes.txt", css)
        self.assertNotIn('font-family:"notes"', css)

    def test_user_variables_win(self):
        job, style = make_job()
        job.content.variables = {"--mdp-body-size": "9pt"}
        geom = resolve(job, style)
        self.assertEqual(cssbuild.override_vars(job, style, geom)["--mdp-body-size"], "9pt")
        job.css.variables = {"body-size": "11pt"}
        self.assertEqual(cssbuild.override_vars(job, style, geom)["--mdp-body-size"], "11pt")

    def test_summary_reports_effective_values(self):
        job, style = make_job()
        geom = resolve(job, style)
        summary = dict(cssbuild.css_summary(job, style, geom))
        self.assertIn("--mdp-body-size", summary)
        self.assertIn("--mdp-columns", summary)


class TestMarkdownRender(unittest.TestCase):
    def render(self, source=SAMPLE, **content_kw):
        style = get_style("t-plain", FIXTURES)
        job = Job(mode="booklet", style_id=style.id,
                  content=ContentSpec(**content_kw),
                  css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)),
                  sheet=SheetSpec(paper="A4", pages_per_sheet=16))
        geom = resolve(job, style)
        code_pt = float(cssbuild.override_vars(job, style, geom)["--mdp-code-size"]
                        .removesuffix("pt"))
        markup, _body, stats = mdrender.build_html(source, geom, style, job, code_pt)
        return markup, stats, geom, job

    def test_structure(self):
        markup, stats, geom, _ = self.render()
        self.assertIn('class="mdp-title-block"', markup)
        self.assertIn('<h1 data-mdp-role="heading">mdprint Beispieldokument</h1>', markup)
        self.assertIn("author: Hermes", markup)
        self.assertIn("<table", markup)
        self.assertIn('class="mdp-box', markup)
        self.assertIn("mdp-code", markup)
        self.assertEqual(stats["tables"], 2)
        self.assertGreaterEqual(stats["code_blocks"], 2)
        self.assertGreaterEqual(stats["tasks"], 2)

    def test_wide_table_spans_columns(self):
        markup, stats, geom, _ = self.render()
        self.assertGreaterEqual(geom.content_columns, 2)
        self.assertIn("mdp-span", markup)
        self.assertEqual(stats["wide_tables"], 2)   # 4-column and 7-column tables

    def test_table_not_spanned_when_single_column(self):
        markup, _, _, _ = self.render(columns=1)
        self.assertNotIn("mdp-span mdp-table-wide", markup)

    def test_table_widening_is_graded_by_table_width(self):
        """See `tests/test_table_spans.py` for the rule in full (markup and PDF)."""
        markup, stats, geom, _job = self.render(columns=4)
        # the sample carries a 4-column and a 7-column table: both span the full width here
        self.assertEqual(stats["span_widths"], [4, 4])

    def test_the_span_floor_holds_narrow_tables_inside_their_column(self):
        """`span_min_table_cols` is an absolute floor for the widening."""
        def doc(table_cols):
            header = " | ".join(f"H{i}" for i in range(table_cols))
            rule = " | ".join("---" for _ in range(table_cols))
            row = " | ".join(f"c{i}" for i in range(table_cols))
            return f"| {header} |\n| {rule} |\n| {row} |\n"

        spanned, stats, geom, _j = self.render(columns=3, source=doc(2),
                                               span_min_table_cols=2)
        self.assertEqual(geom.content_columns, 3, "three columns must really fit")
        self.assertEqual(stats["span_widths"], [2], "a 2-column floor lets it widen")
        plain, stats, _g, _j = self.render(columns=3, source=doc(2),
                                           span_min_table_cols=3)
        self.assertEqual(stats["span_widths"], [], "a 3-column floor holds it back")
        self.assertNotIn("mdp-span", plain)

    # ------------------------------------------------------------------ variables
    def test_variables_name_where_each_value_comes_from(self):
        markup, _stats, geom, job = self.render(columns=2)
        style = get_style("t-plain", FIXTURES)
        rows = {name: (value, source)
                for name, value, source in cssbuild.css_variables(job, style, geom)}
        self.assertTrue(rows)
        self.assertTrue(all(name.startswith("--mdp-") for name in rows))
        self.assertEqual(len(rows), len({name for name in rows}), "no duplicates")
        # geometry-derived values are marked as coming from the settings
        self.assertEqual(rows["--mdp-body-size"][1], "setting")
        # variables nothing sets fall back to the base stylesheet and say so
        defaults = [name for name, (_v, source) in rows.items() if source == "default"]
        self.assertTrue(defaults, "the base stylesheet contributes defaults")
        for name in defaults:
            self.assertIn(name, base_vars())

    def test_a_variable_the_style_declares_is_marked_as_the_style(self):
        _markup, _stats, geom, job = self.render()
        style = get_style("t-plain", FIXTURES)
        computed = set(cssbuild.override_vars(job, style, geom))
        declared = sorted(set(style.variables) - computed)
        self.assertTrue(declared, "the fixture style declares values the job does not set")
        rows = {name: source
                for name, _value, source in cssbuild.css_variables(job, style, geom)}
        self.assertEqual(rows[declared[0]], "style")

    def test_numeric_cells_are_right_aligned(self):
        markup, _, _, _ = self.render(columns=1)
        self.assertIn('class="mdp-num"', markup)

    def test_fit_code_size_prefers_single_column(self):
        # 78 cells: fits only by spanning both columns, at the full size
        size, wide = mdrender.fit_code_size(78, 97.0, 197.0, 3.5, 0.6, 1.6)
        self.assertTrue(wide)
        self.assertAlmostEqual(size, 3.5, places=3)
        # 200 cells: must shrink even when spanning
        size, wide = mdrender.fit_code_size(200, 97.0, 197.0, 3.5, 0.6, 1.6)
        self.assertTrue(wide)
        self.assertLess(size, 2.0)
        self.assertGreaterEqual(size, 1.6)
        # short lines stay narrow and unscaled
        size, wide = mdrender.fit_code_size(20, 97.0, 197.0, 3.5, 0.6, 1.6)
        self.assertFalse(wide)
        self.assertAlmostEqual(size, 3.5, places=3)

    def test_long_code_is_shrunk_or_wide(self):
        markup, stats, geom, _ = self.render(code_wrap=False)
        self.assertGreaterEqual(stats["wide_code_blocks"], 1)
        # the class list grows (mdp-hl when the block is syntax-coloured): match the prefix
        self.assertIn('class="mdp-code mdp-wide', markup)

    def test_very_long_code_shrinks_with_explicit_size(self):
        source = "# T\n\n```text\n" + "X" * 220 + "\n```\n"
        markup, stats, _, _ = self.render(source=source, code_wrap=False)
        self.assertIn("font-size:", markup)
        self.assertEqual(stats["shrunk_code_blocks"], 1)

    def test_code_min_pt_is_respected(self):
        source = "# T\n\n```text\n" + "Y" * 900 + "\n```\n"
        markup, stats, _, _ = self.render(source=source, code_min_pt=2.5, code_wrap=False)
        self.assertIn("font-size:2.500pt", markup)

    def test_code_wrap_option(self):
        markup, _, _, _ = self.render(code_wrap=True)
        self.assertIn("mdp-wrap", markup)
        self.assertNotIn("font-size:", markup)

    def test_toc_and_numbering(self):
        markup, stats, _, _ = self.render(toc=True, section_numbering=True)
        self.assertIn('nav class="mdp-toc"', markup)
        self.assertIn('href="#', markup)
        self.assertIn("mdp-numbered", markup)
        self.assertGreaterEqual(stats["headings"], 5)

    def test_heading_decoration_switches(self):
        markup, _, _, _ = self.render(heading_decoration="plain")
        self.assertIn("mdp-plain-headings", markup)
        markup, _, _, _ = self.render(heading_decoration="none", boxes=False)
        self.assertIn("mdp-no-decoration", markup)
        self.assertIn("mdp-nobox", markup)

    def test_frontmatter_modes(self):
        markup, _, _, _ = self.render(frontmatter_mode="hide")
        self.assertNotIn("mdp-frontmatter", markup)
        self.assertNotIn("mdp-title-block", markup)
        markup, _, _, _ = self.render(frontmatter_mode="both")
        self.assertIn("mdp-frontmatter", markup)
        self.assertIn("mdp-title-block", markup)

    def test_raw_html_is_escaped(self):
        markup, _, _, _ = self.render(source="# T\n\n<script>alert(1)</script>\n")
        self.assertNotIn("<script>", markup)
        self.assertIn("&lt;script&gt;", markup)

    def test_slug_ids_are_unique(self):
        src = "# Gleicher Titel\n\n## Gleicher Titel\n\n## Gleicher Titel\n"
        markup, _, _, _ = self.render(source=src)
        self.assertEqual(markup.count('id="gleicher-titel"'), 1)
        self.assertEqual(markup.count('id="gleicher-titel-1"'), 1)
        self.assertEqual(markup.count('id="gleicher-titel-2"'), 1)

    def test_code_cells_counts_wide_glyphs(self):
        self.assertEqual(mdrender.code_cells("abc"), 3)
        self.assertEqual(mdrender.code_cells("日本"), 4)
        self.assertEqual(mdrender.code_cells("a\u0301b"), 2)

    # ------------------------------------------------------------- styling: top 5
    def test_drop_caps_marks_the_paragraph_after_a_heading(self):
        src = "# Tier\n\nPara one.\n\n## Section\n\nPara two.\n\nPlain.\n"
        markup, _stats, _geom, _job = self.render(source=src, drop_caps=True)
        self.assertEqual(markup.count('class="mdp-dropcap"'), 2)
        # the class lands on the RIGHT paragraph (after the heading), not any other
        self.assertLess(markup.index("mdp-dropcap"), markup.index("Para one"))
        self.assertLess(markup.index("mdp-dropcap", markup.index("mdp-dropcap") + 1),
                        markup.index("Para two"))
        markup, _s, _g, _j = self.render(source=src, drop_caps=False)
        self.assertNotIn("mdp-dropcap", markup)

    def test_figure_captions_wrap_standalone_images_only(self):
        src = ("![Standalone](img.png)\n\n"
               "Run on ![inline](i.png) text.\n")
        markup, _stats, _geom, _job = self.render(source=src)
        self.assertIn('<figure data-mdp-role="figure">', markup)
        self.assertIn("<figcaption>Standalone</figcaption>", markup)
        # inline image inside running text must NOT become a figure
        self.assertNotIn('<figure data-mdp-role="figure"><img data-mdp-role="image"',
                         markup.replace('<figure data-mdp-role="figure"><img data-mdp-role="image"', "", 1))
        self.assertIn(">Run on <img", markup)
        # a title in the markdown link wins over the alt text as the caption
        src2 = '![Alt](i.png "Title wins")\n'
        markup, _s, _g, _j = self.render(source=src2)
        self.assertIn("<figcaption>Title wins</figcaption>", markup)

    def test_figure_captions_can_be_turned_off(self):
        src = "![Standalone](img.png)\n"
        markup, _stats, _geom, _job = self.render(source=src, figure_captions=False)
        self.assertNotIn("<figure", markup)
        self.assertNotIn("figcaption", markup)

    def test_small_caps_and_letter_spacing_flow_into_css(self):
        _m, _s, geom, job = self.render(small_caps=True, letter_spacing="0.04em")
        v = cssbuild.override_vars(job, get_style("t-plain", FIXTURES), geom)
        self.assertEqual(v["--mdp-small-caps"], "small-caps")
        self.assertEqual(v["--mdp-letter-spacing"], "0.04em")
        # unchanged values stay on the base default (nothing emitted, table stays clean)
        _m, _s, geom2, job2 = self.render()
        v2 = cssbuild.override_vars(job2, get_style("t-plain", FIXTURES), geom2)
        self.assertNotIn("--mdp-small-caps", v2)
        self.assertNotIn("--mdp-widows", v2)

    def test_widows_orphans_rules_use_the_variables(self):
        _m, _s, geom, job = self.render(widows=3, orphans=1)
        v = cssbuild.override_vars(job, get_style("t-plain", FIXTURES), geom)
        self.assertEqual(v["--mdp-widows"], "3")
        self.assertEqual(v["--mdp-orphans"], "1")
        css = cssbuild.build_css(job, get_style("t-plain", FIXTURES), geom)
        self.assertIn("orphans: var(--mdp-orphans, 2)", css)
        self.assertIn("widows: var(--mdp-widows, 2)", css)

    def test_table_banding_choices_map_to_row_stripe(self):
        _m, _s, geom, job = self.render(table_banding="shade")
        v = cssbuild.override_vars(job, get_style("t-plain", FIXTURES), geom)
        self.assertIn("--mdp-row-stripe", v)
        self.assertEqual(v["--mdp-row-stripe"], "var(--mdp-shade-2)")
        _m, _s, _g, job2 = self.render(table_banding="accent")
        v2 = cssbuild.override_vars(job2, get_style("t-plain", FIXTURES), geom)
        self.assertIn("color-mix", v2["--mdp-row-stripe"])
        _m, _s, _g, job3 = self.render(table_banding="off")
        v3 = cssbuild.override_vars(job3, get_style("t-plain", FIXTURES), geom)
        self.assertNotIn("--mdp-row-stripe", v3)

    # ------------------------------------------------------- tables: spacing/wrap
    def test_table_spacing_emits_the_margin_only_when_set(self):
        _m, _s, geom, job = self.render(table_spacing="1.5mm")
        v = cssbuild.override_vars(job, get_style("t-plain", FIXTURES), geom)
        self.assertEqual(v["--mdp-table-spacing"], "1.5mm")
        css = cssbuild.build_css(job, get_style("t-plain", FIXTURES), geom)
        self.assertIn("var(--mdp-table-spacing", css)
        _m, _s, _g, job2 = self.render()
        v2 = cssbuild.override_vars(job2, get_style("t-plain", FIXTURES), geom)
        self.assertNotIn("--mdp-table-spacing", v2, "unchanged → base default, no row")

    def test_table_wrap_classes_float_the_table_and_stop_widening(self):
        src = ("| A | B |\n|---|---|\n| 1 | 2 |\n")
        markup, stats, _g, _j = self.render(source=src, table_wrap="left")
        self.assertIn('class="mdp-table-wrap-left"', markup)
        self.assertNotIn("mdp-span", markup,
                         "a floated table cannot also span columns")
        self.assertEqual(stats["span_widths"], [])
        markup, _s, _g, _j = self.render(source=src, table_wrap="right")
        self.assertIn('class="mdp-table-wrap-right"', markup)
        # off (default) keeps the normal widening path
        markup2, _s, _g, _j = self.render(source=src, span_wide_tables=True,
                                          span_min_table_cols=2)
        self.assertNotIn("mdp-table-wrap", markup2)
        self.assertIn("mdp-span", markup2)


if __name__ == "__main__":
    unittest.main()
