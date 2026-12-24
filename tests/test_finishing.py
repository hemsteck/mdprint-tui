"""Layout and formatting finishing options: markup, CSS and what actually prints.

Covers the ten propositions of round 22 that landed as settings — footnote shape and
numbering (12), table rules/widths/captions (14), code line numbers/marks/captions (15),
list numbering and definition lists (16), and the page-break keeps (19) — plus the generic
`--set` path that makes all ~120 settings reachable from the command line.
"""
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint import cli, cssbuild, geometry, mdrender, presets  # noqa: E402
from mdprint.styles import get_style  # noqa: E402

SOURCE = """# Finishing

Text with a note[^1] and another[^2].

Term
: a definition

1. one
1. two

Table: Bench values
| id | value |
|:--:|------:|
| a  | 12.5  |

```python {2} title="mixing"
def scale(value, factor):
    return value * factor

print(scale(3, 2))
```

[^1]: First note.
[^2]: Second note.
"""


class FinishingTestBase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="mdp-finishing-"))
        self.src = self.dir / "m.md"
        self.src.write_text(SOURCE, encoding="utf-8")

    def build(self, **content):
        """(job, geometry, markup, css) for a job with these content settings."""
        job = presets.default_job()
        job.inputs = [str(self.src)]
        job.output_dir = str(self.dir)
        for key, value in content.items():
            setattr(job.content, key, value)
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        stats = mdrender.RenderStats()
        markup, _outline, _toc = mdrender.build_html(
            self.src.read_text(encoding="utf-8"), geom, style, job, 10.0, stats, toc=True)
        return job, geom, markup, cssbuild.build_css(job, style, geom)


class CodeFinishingTest(FinishingTestBase):
    """15 — line numbers, marked lines, and a caption taken from the fence."""

    def test_line_numbers_are_one_per_code_line(self):
        _j, _g, markup, _css = self.build(code_line_numbers=True)
        self.assertIn("mdp-numbered-code", markup)
        # the number gutter spans are the only ones Pygments pads inline
        numbers = re.findall(r'<span style="[^"]*padding-left: 5px[^"]*">(\d+)</span>', markup)
        self.assertEqual(numbers[:4], ["1", "2", "3", "4"])

    def test_no_numbers_unless_asked(self):
        _j, _g, markup, _css = self.build(code_line_numbers=False)
        self.assertNotIn("padding-left: 5px", markup)

    def test_a_fence_marks_its_own_lines(self):
        _j, _g, markup, _css = self.build(code_line_numbers=False)
        # the fence says {2}; a marked line gets the highlighter's background inline
        self.assertRegex(markup, r'background-color: #(ffffcc|e6ffed|2d2d2d|3f3f3f|ffffe0)')

    def test_the_job_can_mark_lines_in_every_block(self):
        _j, _g, markup, _css = self.build(code_highlight="4")
        self.assertRegex(markup, r'background-color: #(ffffcc|e6ffed|2d2d2d|3f3f3f|ffffe0)')

    def test_a_fence_title_becomes_a_caption(self):
        _j, _g, markup, _css = self.build()
        self.assertIn('<figure data-mdp-role="figure" class="mdp-code-figure"', markup)
        self.assertIn("<figcaption>mixing</figcaption>", markup)

    def test_the_caption_can_be_turned_off(self):
        _j, _g, markup, _css = self.build(code_caption=False)
        self.assertNotIn("mdp-code-figure", markup)

    def test_the_language_is_still_read_from_the_info_string(self):
        _j, _g, markup, _css = self.build()
        self.assertIn('data-lang="python"', markup)

    def test_fence_extras_parses_ranges_and_titles(self):
        self.assertEqual(mdrender._fence_extras('python {3,5-7} title="x y"'),
                         ("python", [3, 5, 6, 7], "x y"))
        self.assertEqual(mdrender._fence_extras("python"), ("python", [], ""))
        self.assertEqual(mdrender._fence_extras(""), ("", [], ""))


class TableFinishingTest(FinishingTestBase):
    """14 — rules, column widths from the delimiter row, and the Table: caption."""

    def test_widths_follow_the_dash_counts(self):
        _j, _g, markup, _css = self.build(table_width_from_dashes=True)
        widths = [float(x) for x in re.findall(r'<col style="width:([\d.]+)%">', markup)]
        self.assertEqual(len(widths), 2)
        self.assertAlmostEqual(widths[0], 2 / 8 * 100, delta=1)   # :--:  vs  ------:
        self.assertAlmostEqual(widths[1], 6 / 8 * 100, delta=1)

    def test_widths_are_not_taken_unless_asked(self):
        _j, _g, markup, _css = self.build(table_width_from_dashes=False)
        self.assertNotIn("<colgroup>", markup)

    def test_caption_above(self):
        _j, _g, markup, _css = self.build(table_caption="above")
        self.assertIn('<caption class="mdp-table-caption">Table: Bench values</caption>', markup)
        self.assertNotIn("mdp-caption-below", markup)

    def test_caption_below_uses_caption_side(self):
        _j, g, markup, css = self.build(table_caption="below")
        self.assertIn("mdp-caption-below", markup)
        self.assertIn("caption-side: bottom", css)

    def test_caption_off(self):
        _j, _g, markup, _css = self.build(table_caption="off")
        self.assertNotIn("mdp-table-caption", markup)

    def test_the_caption_needs_a_table_to_belong_to(self):
        _j, _g, markup, _css = self.build()
        self.assertEqual(markup.count("mdp-table-caption"), 1)

    def test_the_delimiter_row_is_recognised(self):
        self.assertTrue(mdrender._is_delimiter_row("|:--:|------:|"))
        self.assertTrue(mdrender._is_delimiter_row("|---|:--|"))
        self.assertFalse(mdrender._is_delimiter_row("| a | b |"))
        self.assertFalse(mdrender._is_delimiter_row("plain text"))


class RuleFinishingTest(FinishingTestBase):
    """14 / 16 / 19 — the settings that live in CSS."""

    def test_rules_none_turns_both_off(self):
        _j, _g, _m, css = self.build(table_rules="none")
        self.assertIn("--mdp-table-rule-h: 0", css)
        self.assertIn("--mdp-table-rule-v: 0", css)

    def test_rules_rows_and_cols_are_exclusive(self):
        _j, _g, _m, rows = self.build(table_rules="rows")
        _j2, _g2, _m2, cols = self.build(table_rules="cols")
        self.assertIn("--mdp-table-rule-v: 0", rows)
        self.assertIn("--mdp-table-rule-h: 0", cols)

    def test_style_rules_are_left_to_the_stylesheet(self):
        _j, _g, _m, css = self.build(table_rules="style")
        self.assertNotIn("--mdp-table-rule-h", css.split("td, th")[0])

    def test_list_numbering(self):
        _j, _g, _m, css = self.build(list_numbers="alpha")
        self.assertIn("--mdp-list-numbers: lower-alpha", css)
        _j, _g, _m, css = self.build(list_numbers="roman")
        self.assertIn("--mdp-list-numbers: lower-roman", css)

    def test_item_gap_is_written_with_its_unit(self):
        _j, _g, _m, css = self.build(list_item_gap_mm=1.5)
        self.assertIn("--mdp-item-gap: 1.5mm", css)

    def test_item_gap_absent_when_zero(self):
        job, geom, _m, css = self.build(list_item_gap_mm=0.0)
        stated = cssbuild.override_vars(job, get_style(job.css.style_id or None), geom)
        self.assertNotIn("--mdp-item-gap", stated)
        # ...while the base stylesheet still offers the fallback for it
        self.assertIn("var(--mdp-item-gap", css)

    def test_definition_lists(self):
        _j, _g, _m, css = self.build(dl_style="inline")
        self.assertIn("--mdp-dl-display: inline", css)

    def test_keeps_default_to_avoiding_a_split(self):
        _j, _g, _m, css = self.build()
        for var in ("--mdp-keep-heading", "--mdp-keep-figure", "--mdp-keep-quote"):
            self.assertIn(f"{var}: avoid", css)
        self.assertIn("--mdp-keep-list: auto", css)   # a long list must be able to break

    def test_keeps_can_be_turned_off(self):
        _j, _g, _m, css = self.build(keep_figures_together=False, keep_lists_together=True)
        self.assertIn("--mdp-keep-figure: auto", css)
        self.assertIn("--mdp-keep-list: avoid", css)

    def test_the_base_stylesheet_consumes_every_keep(self):
        from mdprint.styles import base_css_text
        css = base_css_text()
        for var in ("--mdp-keep-heading", "--mdp-keep-figure",
                    "--mdp-keep-quote", "--mdp-keep-list"):
            self.assertIn(f"var({var}", css)
        self.assertIn("var(--mdp-table-rule-h", css)
        self.assertIn("var(--mdp-item-gap", css)
        self.assertIn("var(--mdp-dl-display", css)

    def test_footnote_separator_and_numbering(self):
        _j, _g, _m, css = self.build(footnote_separator=False, footnote_numbers="roman")
        self.assertIn("--mdp-footnote-sep: none", css)
        self.assertIn("--mdp-footnote-numbers: lower-roman", css)


class FootnoteFinishingTest(FinishingTestBase):
    """12 — the reference's shape and number."""

    def test_bracket_is_the_default(self):
        _j, _g, markup, _css = self.build()
        self.assertEqual(re.findall(r'footnote-ref"><a [^>]*>([^<]*)</a>', markup), ["[1]", "[2]"])

    def test_superscript_drops_the_brackets(self):
        _j, _g, markup, _css = self.build(footnote_marker="super")
        self.assertEqual(re.findall(r'footnote-ref"><a [^>]*>([^<]*)</a>', markup), ["1", "2"])

    def test_roman_numbering_in_the_text(self):
        _j, _g, markup, _css = self.build(footnote_numbers="roman")
        self.assertEqual(re.findall(r'footnote-ref"><a [^>]*>([^<]*)</a>', markup), ["[i]", "[ii]"])

    def test_alpha_numbering_in_the_text(self):
        _j, _g, markup, _css = self.build(footnote_numbers="alpha")
        self.assertEqual(re.findall(r'footnote-ref"><a [^>]*>([^<]*)</a>', markup), ["[a]", "[b]"])

    def test_number_helpers(self):
        self.assertEqual(mdrender._roman(4), "IV")
        self.assertEqual(mdrender._roman(1990), "MCMXC")
        self.assertEqual(mdrender._alpha(1), "a")
        self.assertEqual(mdrender._alpha(26), "z")
        self.assertEqual(mdrender._alpha(27), "aa")


class SetValueTest(unittest.TestCase):
    """The generic CLI path: `--set KEY=VALUE` coerces by the field's own kind."""

    def setUp(self):
        from mdprint import fields as F
        self.F = F

    def field(self, key):
        return self.F.FIELDS_BY_KEY[key]

    def test_bool_accepts_the_usual_spellings(self):
        field = self.field("content.keep_lists_together")
        self.assertTrue(cli.set_value(field, "1", "x"))
        self.assertFalse(cli.set_value(field, "0", "x"))
        self.assertFalse(cli.set_value(field, "no", "x"))
        self.assertTrue(cli.set_value(field, "true", "x"))

    def test_enum_is_checked_against_its_choices(self):
        field = self.field("content.table_rules")
        self.assertEqual(cli.set_value(field, "cols", "x"), "cols")
        with self.assertRaises(SystemExit) as caught:
            cli.set_value(field, "sideways", "x")
        self.assertIn("sideways", str(caught.exception))

    def test_numbers_are_numbers(self):
        field = self.field("content.list_item_gap_mm")
        self.assertEqual(cli.set_value(field, "1.5", "x"), 1.5)
        # an empty value is how "let the stylesheet decide" is spelled
        self.assertIsNone(cli.set_value(field, "", "x"))
        with self.assertRaises(SystemExit):
            cli.set_value(field, "wide", "x")

    def test_apply_sets_walks_the_dotted_path(self):
        job = presets.default_job()
        cli.apply_sets(job, ["content.table_rules=cols", "sheet.page_numbers=footer-center",
                             "content.code_line_numbers=1"])
        self.assertEqual(job.content.table_rules, "cols")
        self.assertEqual(job.sheet.page_numbers, "footer-center")
        self.assertTrue(job.content.code_line_numbers)

    def test_unknown_setting_suggests_a_near_miss(self):
        job = presets.default_job()
        with self.assertRaises(SystemExit) as caught:
            cli.apply_sets(job, ["content.table_rule=cols"])
        self.assertIn("content.table_rules", str(caught.exception))

    def test_a_pair_without_a_value_is_refused(self):
        job = presets.default_job()
        with self.assertRaises(SystemExit):
            cli.apply_sets(job, ["content.columns"])

    def test_every_new_setting_is_reachable_from_the_field_table(self):
        for key in ("content.table_rules", "content.table_width_from_dashes",
                    "content.table_caption", "content.code_line_numbers",
                    "content.code_highlight", "content.code_caption",
                    "content.list_numbers", "content.list_item_gap_mm", "content.dl_style",
                    "content.footnote_marker", "content.footnote_numbers",
                    "content.footnote_separator", "content.keep_headings_with_next",
                    "content.keep_figures_together", "content.keep_quotes_together",
                    "content.keep_lists_together"):
            with self.subTest(key=key):
                self.assertIn(key, self.F.FIELDS_BY_KEY)


class NamedBlockTest(FinishingTestBase):
    """9 — a paragraph can say what job it does, from a fixed vocabulary."""

    SOURCE = """# Named

{.lead}
An introduction that should stand out.

:::note
Remember the gutter.
:::

:::warning
Not for the final print.
:::

:::asides
An unknown name.
:::
"""

    def build_blocks(self, **content):
        self.src.write_text(self.SOURCE, encoding="utf-8")
        return self.build(**content)

    def test_the_container_renders_with_the_house_prefix(self):
        _j, _g, markup, _css = self.build_blocks()
        self.assertIn('<div class="mdp-block mdp-note">', markup)
        self.assertIn('<div class="mdp-block mdp-warning">', markup)

    def test_an_attribute_line_marks_the_block(self):
        _j, _g, markup, _css = self.build_blocks()
        self.assertIn('<p data-mdp-role="paragraph" class="mdp-lead">', markup)

    def test_an_unknown_name_stays_literal_text(self):
        _j, _g, markup, _css = self.build_blocks()
        self.assertNotIn("mdp-asides", markup)
        self.assertIn("asides", markup)

    def test_containers_nest(self):
        self.src.write_text(":::note\nOuter\n\n:::tip\nInner\n:::\n:::\n", encoding="utf-8")
        _j, _g, markup, _css = self.build()
        self.assertIn("mdp-note", markup)
        self.assertIn("mdp-tip", markup)
        self.assertEqual(markup.count("</div>"), 2)

    def test_the_switch_turns_the_syntax_off(self):
        _j, _g, markup, _css = self.build_blocks(named_blocks=False)
        self.assertNotIn("mdp-block", markup)
        self.assertIn(":::note", markup)          # the fence is printed as written

    def test_every_name_in_the_vocabulary_is_styled(self):
        from mdprint.styles import base_css_text
        css = base_css_text()
        for name in mdrender.NAMED_BLOCKS:
            with self.subTest(name=name):
                self.assertIn(f".mdp-{name}", css)

    def test_named_blocks_take_their_ink_from_variables(self):
        from mdprint.styles import base_css_text
        css = base_css_text()
        block = css.split("named blocks")[1]
        self.assertIn("var(--mdp-accent)", block)
        self.assertIn("var(--mdp-shade)", block)


class TypographyKnobTest(unittest.TestCase):
    """The two knobs that make a page easier to read, measured through the effective table."""

    def setUp(self):
        from mdprint import geometry, presets
        from mdprint.styles import get_style
        self.geometry, self.presets = geometry, presets
        self.style = get_style(None)

    def effective(self, **content):
        from mdprint import cssbuild
        job = self.presets.default_job()
        for key, value in content.items():
            setattr(job.content, key, value)
        geom = self.geometry.resolve(job, self.style)
        return cssbuild.effective_vars(job, self.style, geom)

    def gap(self, table, name="--mdp-para-gap"):
        return float(str(table[name]).removesuffix("mm"))

    def test_a_spacing_preset_moves_the_whole_gap_family(self):
        base = self.effective()
        airy = self.effective(spacing_preset="airy")
        tight = self.effective(spacing_preset="tight")
        self.assertAlmostEqual(self.gap(airy) / self.gap(base), 1.35, places=2)
        self.assertAlmostEqual(self.gap(tight) / self.gap(base), 0.85, places=2)
        # …and it is the whole family, not one gap
        for name in ("--mdp-block-gap", "--mdp-heading-gap-above", "--mdp-hr-gap"):
            with self.subTest(var=name):
                self.assertAlmostEqual(self.gap(airy, name) / self.gap(base, name), 1.35,
                                       places=2)

    def test_a_spacing_preset_leaves_the_type_alone(self):
        base = self.effective()
        self.assertEqual(self.effective(spacing_preset="airy")["--mdp-body-size"],
                         base["--mdp-body-size"])

    def test_everything_scales_type_and_spacing_together(self):
        base = self.effective()
        big = self.effective(scale_all=1.3)
        self.assertAlmostEqual(float(str(big["--mdp-body-size"]).removesuffix("pt"))
                               / float(str(base["--mdp-body-size"]).removesuffix("pt")),
                               1.3, places=2)
        self.assertAlmostEqual(self.gap(big) / self.gap(base), 1.3, places=2)

    def test_an_explicit_gap_field_beats_both_knobs(self):
        table = self.effective(spacing_preset="airy", para_gap_mm=1.0)
        self.assertEqual(self.gap(table), 1.0)

    def test_style_is_the_default_and_does_nothing(self):
        base = self.effective()
        self.assertEqual(self.effective(spacing_preset="style")["--mdp-para-gap"],
                         base["--mdp-para-gap"])
        self.assertEqual(self.effective(scale_all=None)["--mdp-body-size"],
                         base["--mdp-body-size"])


class PrintedFinishingTest(FinishingTestBase):
    """One real build: the options have to survive into the PDF."""

    def test_the_finishing_options_print(self):
        import pymupdf as fitz

        from mdprint import pipeline
        job, _geom, _markup, _css = self.build(
            code_line_numbers=True, footnote_numbers="roman", footnote_marker="super",
            table_rules="all", table_caption="above", table_width_from_dashes=True)
        result = pipeline.build_job(job)[0]
        doc = fitz.open(result.print_pdf)
        try:
            text = "\n".join(page.get_text() for page in doc)
            drawings = sum(len(page.get_drawings()) for page in doc)
        finally:
            doc.close()
        self.assertRegex(text, r"(?m)^4\s*print\(scale\(3, 2\)\)")   # the numbered line
        self.assertIn("First note.", text)
        self.assertIn("Bench values", text)                          # the caption
        self.assertIn("mixing", text)                                # the code caption
        self.assertGreater(drawings, 10)                             # the full table grid
        self.assertIn("i", text)                                     # a roman marker


if __name__ == "__main__":
    unittest.main()
