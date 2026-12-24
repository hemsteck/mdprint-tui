"""The option surface: grouping, the new CSS/layout settings, and the sliders.

Three things must hold for a setting to be real: it exists in the field table (so the desktop,
CLI and HTTP service share it), it round-trips through the widget value into the job, and it
reaches the stylesheet as a variable.  None of the three is checked by a screenshot.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pymupdf as fitz

from mdprint import (
    __version__ as MDPRINT_VERSION,
)
from mdprint import (
    colour,
    cssbuild,
    geometry,
    mdrender,
    pipeline,
    presets,
    proof,
    spec,
)
from mdprint import fields as F
from mdprint import spread as spreadlib
from mdprint.colour import contrast_ratio
from mdprint.paper import PT_PER_MM
from mdprint.styles import get_style
from tests.speed import slow


def _mm(value: float) -> str:
    """How `cssbuild._fmt` writes a length (the tests read it back out of the CSS)."""
    return f"{round(float(value), 3):g}"


def _job():
    job = presets.default_job()
    job.content.toc = True
    return job


def _vars(job):
    style = get_style(job.css.style_id or None)
    return cssbuild.override_vars(job, style, geometry.resolve(job, style)), style


def _css(job):
    style = get_style(job.css.style_id or None)
    return cssbuild.build_css(job, style, geometry.resolve(job, style))


class GroupingTest(unittest.TestCase):
    def test_no_key_is_defined_twice(self):
        keys = [f.key for f in F.FIELDS]
        self.assertEqual(len(keys), len(set(keys)),
                         f"duplicated keys: {sorted(k for k in set(keys) if keys.count(k) > 1)}")

    def test_every_section_is_listed_and_not_empty(self):
        for section in F.SECTIONS:
            self.assertTrue(F.fields_of_section(section),
                            f"section {section!r} has no fields")

    def test_a_field_lives_in_exactly_one_section(self):
        for field in F.FIELDS:
            self.assertIn(field.tab, F.SECTIONS, field.key)
            self.assertIn(field.group, ("format", "output", "job"), field.key)
            self.assertIn(field, F.fields_of_section(field.tab))

    def test_the_look_settings_are_grouped_by_element(self):
        """The knob for an element sits with that element, not in one flat "Scaling" list."""
        expected = {
            "content.code_scale": "Code",
            "content.list_scale": "Lists",
            "content.table_scale": "Tables",
            "content.quote_scale": "Quotes & figures",
            "content.headings_scale": "Headings",
            "content.image_scale": "Quotes & figures",
            "content.table_banding": "Tables",
            "content.code_wrap": "Code",
            "content.heading_color": "Headings",
            "content.marker_color": "Lists",
        }
        for key, section in expected.items():
            with self.subTest(key=key):
                self.assertEqual(F.FIELDS_BY_KEY[key].tab, section)

    def test_the_global_scaling_controls_stay_together(self):
        for key in ("content.scale_mode", "content.scale_override",
                    "content.scale_exponent", "content.scale_spacing"):
            self.assertEqual(F.FIELDS_BY_KEY[key].tab, "Scaling", key)

    def test_the_colours_are_one_group(self):
        colours = [f.key for f in F.FIELDS if f.kind == "color"]
        self.assertEqual(sorted(colours), sorted([
            "content.accent_color", "content.ink_color", "content.muted_color",
            "content.rule_color", "content.heading_color", "content.marker_color",
            "content.code_bg", "content.head_bg", "content.code_ink",
        "content.link_color", "content.hr_color", "content.quote_bg"]))
        self.assertIn("Colour", F.SECTIONS_FORMAT)

    def test_colour_fields_validate_hex_rgb_hsl_and_names(self):
        from mdprint.validation import parse_entry

        field = F.FIELDS_BY_KEY["content.accent_color"]
        for value in ("#112233", "rgb(31, 58, 95)", "hsl(210, 51%, 25%)", "teal"):
            with self.subTest(value=value):
                self.assertEqual(parse_entry(field, value), value)
        with self.assertRaisesRegex(ValueError, "Accent: enter a colour"):
            parse_entry(field, "not-a-colour")

    def test_no_code_hard_codes_a_section_name(self):
        """Sections get re-cut, so a literal name in the code is a latent KeyError.

        A `self.forms["Typesetting"]` outlived the section it named; every lookup must go
        through `fields.FIELDS_BY_KEY[...].tab`.
        """
        from pathlib import Path

        import mdprint

        for path in sorted((Path(mdprint.__file__).parent / "gui").glob("*.py")):
            text = path.read_text(encoding="utf-8")
            for match in re.finditer(r"""forms\[["']([^"']+)["']\]""", text):
                name = match.group(1)
                with self.subTest(file=path.name, section=name):
                    self.assertIn(name, F.SECTIONS, f"{path.name}: {match.group(0)}")


class SliderDefinitionTest(unittest.TestCase):
    def test_every_slider_is_well_defined(self):
        for field in F.FIELDS:
            if field.kind != "slider":
                continue
            with self.subTest(key=field.key):
                self.assertLess(field.lo, field.hi)
                self.assertGreater(field.step, 0)
                self.assertGreaterEqual(field.default, field.lo)
                self.assertLessEqual(field.default, field.hi)

    def test_the_scaling_knobs_are_sliders(self):
        for key in ("content.body_size_pt", "content.leading", "content.headings_scale",
                    "content.code_scale", "content.table_scale", "content.list_scale",
                    "content.quote_scale", "content.image_scale", "content.columns",
                    "content.margin_mm", "content.para_gap_mm", "content.widows",
                    "sheet.gap_mm"):
            with self.subTest(key=key):
                self.assertEqual(F.FIELDS_BY_KEY[key].kind, "slider", key)

    def test_a_slider_variable_exists_in_the_contract(self):
        """`var` couples a slider to a real variable — the base stylesheet must define it."""
        from pathlib import Path

        import mdprint

        base = (Path(mdprint.__file__).parent / "styles" / "00_base.css").read_text(
            encoding="utf-8")
        for field in F.slider_fields(var_only=True):
            with self.subTest(key=field.key):
                self.assertTrue(field.var in base,
                                f"{field.var} (for {field.key}) is not in 00_base.css")
                self.assertTrue(f"var({field.var}" in base or f"{field.var}:" in base,
                                f"nothing reads {field.var}")

    def test_integral_sliders_write_ints(self):
        job = _job()
        F.set_value(job, "content.widows", "3")
        self.assertIsInstance(job.content.widows, int)
        F.set_value(job, "content.columns", "4")
        self.assertIsInstance(job.content.columns, int)
        F.set_value(job, "content.tab_size", "8")
        self.assertIsInstance(job.content.tab_size, int)

    def test_clearing_a_non_nullable_field_keeps_a_number(self):
        """An empty box must not write None: the plan would fail on `int(None)`."""
        job = _job()
        for key, fallback in F.NON_NULLABLE.items():
            with self.subTest(key=key):
                F.set_value(job, key, "")
                self.assertIsNotNone(F.get_value(job, key), key)
                self.assertEqual(F.get_value(job, key), fallback, key)

    def test_clearing_a_nullable_field_means_the_style_decides(self):
        job = _job()
        F.set_value(job, "content.body_size_pt", "7.5")
        F.set_value(job, "content.body_size_pt", "")
        self.assertIsNone(job.content.body_size_pt)


class RoundTripTest(unittest.TestCase):
    @staticmethod
    def _norm(value) -> str:
        """None and "" mean the same thing for a nullable field."""
        return "" if value is None else str(value)

    def test_every_field_accepts_its_own_value_back(self):
        job = _job()
        for field in F.FIELDS:
            with self.subTest(key=field.key):
                current = F.get_value(job, field.key)
                F.set_value(job, field.key, current)
                self.assertEqual(self._norm(F.get_value(job, field.key)),
                                 self._norm(current))
                self.assertEqual(job.content.columns is None, False)

    def test_a_slider_writes_a_number_not_a_string(self):
        """Sliders share the numeric path: a raw string would break geometry later."""
        job = _job()
        for field in F.slider_fields():
            with self.subTest(key=field.key):
                F.set_value(job, field.key, "1.25")
                value = F.get_value(job, field.key)
                self.assertIsInstance(value, (int, float), field.key)
                F.set_value(job, field.key, "")
                self.assertNotIsInstance(F.get_value(job, field.key), str, field.key)

    def test_every_enum_choice_survives(self):
        job = _job()
        for field in F.FIELDS:
            if field.kind != "enum":
                continue
            for choice in field.choices:
                with self.subTest(key=field.key, choice=choice):
                    F.set_value(job, field.key, choice)
                    self.assertEqual(str(F.get_value(job, field.key)), str(choice))

    def test_every_field_survives_an_empty_box(self):
        job = _job()
        for field in F.FIELDS:
            with self.subTest(key=field.key):
                F.set_value(job, field.key, "")
        # and the plan still builds from it
        style = get_style(job.css.style_id or None)
        self.assertTrue(cssbuild.build_css(job, style, geometry.resolve(job, style)))


class NewCssSettingTest(unittest.TestCase):
    def _set(self, **values):
        job = _job()
        for key, value in values.items():
            F.set_value(job, f"content.{key}", value)
        return _vars(job)[0]

    def test_the_colours_reach_the_variables(self):
        out = self._set(accent_color="1f3a5f", ink_color="#222", muted_color="4a4a4a",
                        rule_color="aaa", heading_color="900", marker_color="blue",
                        code_bg="f7f7f7", head_bg="transparent")
        self.assertEqual(out["--mdp-accent"], "#1f3a5f")      # a bare hex gets its '#'
        self.assertEqual(out["--mdp-ink"], "#222")
        self.assertEqual(out["--mdp-ink-2"], "#4a4a4a")
        self.assertEqual(out["--mdp-rule"], "#aaa")
        self.assertEqual(out["--mdp-heading-color"], "#900")
        self.assertEqual(out["--mdp-marker-color"], "blue")
        self.assertEqual(out["--mdp-code-bg"], "#f7f7f7")
        self.assertEqual(out["--mdp-head-bg"], "transparent")

    def test_an_empty_colour_leaves_the_style_alone(self):
        out = self._set()
        self.assertNotIn("--mdp-accent", out)
        self.assertNotIn("--mdp-code-bg", out)

    def test_a_value_cannot_escape_its_declaration(self):
        """override_vars lands inside a :root block — a stray ; or } is dropped."""
        out = self._set(accent_color="red; --mdp-ink: lime", ink_color="blue} body{")
        self.assertNotIn("--mdp-accent", out)
        self.assertNotIn("--mdp-ink", out)

    def test_the_heading_settings(self):
        out = self._set(heading_font="Georgia, serif", heading_weight="800",
                        heading_leading="1.2", heading_transform="uppercase",
                        heading_gap_below_mm="0.4")
        self.assertEqual(out["--mdp-heading-font"], "Georgia, serif")
        self.assertEqual(out["--mdp-heading-weight"], "800")
        self.assertEqual(out["--mdp-heading-leading"], "1.2")
        self.assertEqual(out["--mdp-heading-transform"], "uppercase")
        self.assertEqual(out["--mdp-heading-gap-below"], "0.4mm")

    def test_heading_case_style_means_leave_it_alone(self):
        out = self._set(heading_transform="style")
        self.assertNotIn("--mdp-heading-transform", out)

    def test_measure_and_font_features(self):
        out = self._set(measure="38em", font_features="tabular-nums, lining-nums")
        self.assertEqual(out["--mdp-measure"], "38em")
        self.assertEqual(out["--mdp-font-features"], "tabular-nums, lining-nums")

    def test_the_list_marker_is_quoted_when_it_has_to_be(self):
        self.assertEqual(self._set(list_marker="disc")["--mdp-marker-char"], "disc")
        self.assertEqual(self._set(list_marker="none")["--mdp-marker-char"], "none")
        self.assertEqual(self._set(list_marker="dash")["--mdp-marker-char"], '"–"')
        self.assertEqual(self._set(list_marker="dot")["--mdp-marker-char"], '"·"')

    def test_the_code_border_modes(self):
        out = self._set(code_border="none")
        self.assertEqual(out["--mdp-code-border-left"], "0")
        out = self._set(code_border="full")
        self.assertIn("solid", out["--mdp-code-border"])
        self.assertEqual(out["--mdp-code-border-left"], "0")
        self.assertNotIn("--mdp-code-border", self._set(code_border="style"))

    def test_the_table_settings(self):
        out = self._set(cell_pad="0.12mm 0.2mm", table_layout="fixed",
                        keep_tables_together=True)
        self.assertEqual(out["--mdp-cell-pad"], "0.12mm 0.2mm")
        self.assertEqual(out["--mdp-table-layout"], "fixed")
        self.assertEqual(out["--mdp-table-break"], "avoid")

    def test_chapter_breaks_put_a_break_before_each_later_h1(self):
        """A CSS `break-before: page` on h1 does not work — `main` is a multicol container
        and Chromium demotes it to a column break, so the break is emitted as markup."""

        def markup(**values):
            job = _job()
            for key, value in values.items():
                F.set_value(job, f"content.{key}", value)
            style = get_style(job.css.style_id or None)
            geom = geometry.resolve(job, style)
            html, _raw, _stats = mdrender.build_html(
                "# One\ntext\n\n# Two\nmore\n\n# Three\nlast\n", geom, style, job, 9.0)
            return html

        self.assertNotIn("mdp-break", markup())
        on = markup(chapter_breaks=True)
        self.assertEqual(on.count("mdp-break"), 2, "breaks before h1 #2 and #3, not #1")
        self.assertLess(on.index('id="one"'), on.index("mdp-break"),
                        "the first chapter starts the document")
        self.assertLess(on.index("mdp-break"), on.index('id="two"'))

    def test_the_chapter_break_is_not_a_css_variable(self):
        """The knob is markup, not a variable: emitting `--mdp-h1-break` was a lie."""
        self.assertNotIn("--mdp-h1-break", _css(self._job_with(chapter_breaks=True)))

    def test_padding_all_the_same_or_four_values(self):
        """"1" = all sides, "1,2,3,4" = top,right,bottom,left, "1 2" = vertical,horizontal."""
        self.assertEqual(cssbuild.box_value("1"), "1mm")
        self.assertEqual(cssbuild.box_value("1,2,3,4"), "1mm 2mm 3mm 4mm")
        self.assertEqual(cssbuild.box_value("1 2 3 4"), "1mm 2mm 3mm 4mm")
        self.assertEqual(cssbuild.box_value("1 2"), "1mm 2mm")
        self.assertEqual(cssbuild.box_value("", 1.5), "1.5mm")
        self.assertEqual(cssbuild.box_value("", None), "")
        self.assertEqual(cssbuild.box_value("0.12mm 0.2mm"), "0.12mm 0.2mm",
                         "a hand-written CSS value is left alone")
        self.assertEqual(cssbuild.box_value("inherit"), "inherit")
        self.assertEqual(cssbuild.box_value("1,2,3,4", 9.0), "1mm 2mm 3mm 4mm",
                         "the explicit four values beat the uniform slider")

    def test_the_uniform_padding_sliders_reach_the_variables(self):
        """A padded box is a *setting* when the slider is used, the style's value when not."""
        for key, var in (("cell_pad_mm", "--mdp-cell-pad"),
                         ("code_pad_mm", "--mdp-code-pad"),
                         ("quote_pad_mm", "--mdp-quote-pad"),
                         ("block_gap_mm", "--mdp-block-gap")):
            with self.subTest(key=key):
                job = self._job_with(**{key: 1.5})
                style = get_style(job.css.style_id or None)
                geom = geometry.resolve(job, style)
                self.assertEqual(cssbuild.override_vars(job, style, geom)[var], "1.5mm")
                sources = {name: source
                           for name, _value, source in cssbuild.css_variables(job, style, geom)}
                self.assertEqual(sources[var], "setting", f"{key} is not a setting")
                # empty: the scaled style value is in force, not our number
                plain = self._job_with()
                value = cssbuild.override_vars(plain, style,
                                               geometry.resolve(plain, style))[var]
                self.assertNotEqual(value, "1.5mm", f"{key} empty must not emit our number")

    def test_the_four_value_padding_wins_over_the_uniform_one(self):
        out = self._set(cell_pad="1,2,3", cell_pad_mm="1.5")
        self.assertEqual(out["--mdp-cell-pad"], "1mm 2mm 3mm")
        self.assertEqual(self._set(cell_pad="0.4em")["--mdp-cell-pad"], "0.4em",
                         "an em value passes through untouched")

    def test_the_list_scale_scales_the_list_text(self):
        """Scaling only the indent (and a 0.07 mm gap) made this control look dead."""
        out = self._set(list_scale="1.5")
        self.assertEqual(out["--mdp-list-size"], "1.5em")
        self.assertIn("var(--mdp-list-size", _css(self._job_with(list_scale=1.5)))
        self.assertIn("var(--mdp-list-size", cssbuild.ENGINE_BEHAVIOUR)
        self.assertNotIn("--mdp-list-size", self._set())

    def test_every_element_scale_reaches_the_css(self):
        """One test per element: image, headings, code, inline code, tables, quotes, lists."""
        expected = {
            "image_scale": "--mdp-img-scale",
            "headings_scale": "--mdp-h1-scale",
            "code_scale": "--mdp-code-size",
            "inline_code_scale": "--mdp-inline-code-size",
            "table_scale": "--mdp-table-size",
            "quote_scale": "--mdp-quote-size",
            "list_scale": "--mdp-list-size",
        }
        base = self._set()
        for key, var in expected.items():
            with self.subTest(key=key):
                out = self._set(**{key: "1.4"})
                self.assertIn(var, out, f"{key} does not touch {var}")
                self.assertNotEqual(str(out[var]), str(base.get(var, "")), key)

    def test_the_new_variables_are_consumed_by_the_css(self):
        """A variable nobody reads is not a setting — both CSS sources must use them."""
        css = _css(self._job_with(keep_tables_together=True))
        self.assertIn("var(--mdp-table-break", css)
        self.assertIn("var(--mdp-table-break", cssbuild.ENGINE_BEHAVIOUR)

    def _job_with(self, **values):
        job = _job()
        for key, value in values.items():
            F.set_value(job, f"content.{key}", value)
        return job


class EffectiveValueTest(unittest.TestCase):
    def test_the_style_value_is_reported_for_an_empty_slider(self):
        job = _job()
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        values = F.effective_values(job, style, geom)
        number = float(re.sub(r"[^\d.]+", "", values["content.leading"]))
        self.assertGreater(number, 0.8, "the style's own line height, not an override")
        self.assertTrue(values["content.body_size_pt"].endswith("pt"))
        self.assertTrue(values["content.margin_mm"].endswith("mm"))
        self.assertGreater(float(re.sub(r"[^\d.]+", "",
                                        values["content.body_size_pt"])), 1.0)
        self.assertGreater(float(re.sub(r"[^\d.]+", "",
                                        values["content.margin_mm"])), 0.0)

    def test_an_explicit_value_wins(self):
        job = _job()
        F.set_value(job, "content.leading", "1.4")
        F.set_value(job, "content.columns", "4")
        style = get_style(job.css.style_id or None)
        values = F.effective_values(job, style, geometry.resolve(job, style))
        self.assertEqual(values["content.leading"], "1.4")
        self.assertEqual(values["content.columns"], "4")

    def test_only_sliders_with_a_variable_are_reported(self):
        """Every row reports the value in force: a CSS variable, or the spec default.

        A row without a variable cannot ask the stylesheet, so it shows the spec default —
        an empty box otherwise looks identical whether the style says 18 mm or 24 mm.
        """
        job = _job()
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        values = F.effective_values(job, style, geom)
        reported = {name: value for name, value, _source
                    in cssbuild.css_variables(job, style, geom)}
        for key, value in values.items():
            field = F.FIELDS_BY_KEY[key]
            with self.subTest(key=key):
                if field.var:
                    self.assertEqual(value, str(reported[field.var]))
                else:
                    self.assertEqual(value, str(F.spec_default(key)))
        self.assertIn("content.headings_scale", values,
                      "the per-level ladder's total is a real default, not a variable")


class TocTitleTest(unittest.TestCase):
    def _markup(self, title: str) -> str:
        job = _job()
        job.content.toc_title = title
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        markup, _raw, _stats = mdrender.build_html("# One\ntext\n\n# Two\nmore\n", geom,
                                                   style, job, 9.0)
        return markup

    def test_the_label_goes_above_the_list(self):
        markup = self._markup("Contents")
        self.assertIn('<h2 data-mdp-role="heading" class="mdp-toc-title">Contents</h2>', markup)
        self.assertLess(markup.index("mdp-toc-title"), markup.index("<li"))

    def test_no_label_by_default(self):
        self.assertNotIn("mdp-toc-title", self._markup(""))

    def test_the_label_is_not_a_document_heading(self):
        """It must not appear in the PDF outline or in the TOC itself."""
        job = _job()
        job.content.toc_title = "Contents"
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        markup, _raw, stats = mdrender.build_html("# One\ntext\n", geom, style, job, 9.0)
        self.assertNotIn("Contents", [title for _level, title in stats["outline"]])
        self.assertEqual(markup.count("mdp-toc-title"), 1)

    def test_the_label_is_escaped(self):
        self.assertIn("&lt;b&gt;", self._markup("<b>Contents</b>"))


class ContractTest(unittest.TestCase):
    """The stylesheet and the engine block are a contract: nothing may be dangling."""

    def _sources(self) -> str:
        from pathlib import Path

        import mdprint

        base = Path(mdprint.__file__).parent / "styles" / "00_base.css"
        return base.read_text(encoding="utf-8") + cssbuild.ENGINE_BEHAVIOUR

    def test_every_variable_used_is_declared_or_emitted(self):
        """A `var(--mdp-x)` needs a source, or the setting behind it is invisible.

        The base sheet read `--mdp-column-width` and `--mdp-table-spacing` without
        declaring them: no style could see them and the variable table never listed them.
        """
        sources = self._sources()
        declared = set(re.findall(r"(--mdp-[a-z0-9-]+)\s*:", sources))
        job = _job()
        style = get_style(job.css.style_id or None)
        emitted = set(cssbuild.override_vars(job, style, geometry.resolve(job, style)))
        for name in sorted(set(re.findall(r"var\((--mdp-[a-z0-9-]+)", sources))):
            with self.subTest(var=name):
                self.assertTrue(name in declared or name in emitted,
                                f"{name} is used but neither declared nor emitted")
        self.assertIn("--mdp-column-width", declared)
        self.assertIn("--mdp-table-spacing", declared)

    def test_no_dead_variable_is_scaled(self):
        """Scaling a variable nobody reads is work that cannot show up anywhere."""
        sources = self._sources()
        for name in cssbuild.SCALED_LENGTH_VARS + cssbuild.SCALED_PAD_VARS:
            with self.subTest(var=name):
                self.assertIn(f"var({name}", sources, f"{name} is scaled but never used")

    def test_dead_options_are_gone(self):
        """An option nothing reads costs a row, a flag and a preset slot.

        `sheet.gutter_mm` (and `--gutter-mm`) was written by the field, the CLI and every
        preset and read by nothing at all — `sheet.gap_mm` is the space between pages.
        """
        import dataclasses


        names = {f.name for f in dataclasses.fields(spec.SheetSpec)}
        self.assertNotIn("gutter_mm", names)
        self.assertFalse([f.key for f in F.FIELDS if "gutter" in f.key])


class HighlightTest(unittest.TestCase):
    """Syntax colour for fenced code: inline styles, no token stylesheet needed."""

    SOURCE = ("# T\n\n```python\n"
              "def f(x):\n"
              "    return x + 1   # comment\n"
              "```\n\n"
              "```my-language\nplain text here\n```\n\n"
              "```\nno language at all\n```\n")

    def _markup(self, **values):
        job = _job()
        for key, value in values.items():
            setattr(job.content, key, value)
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        markup, _raw, _stats = mdrender.build_html(self.SOURCE, geom, style, job, 9.0)
        return markup

    def test_a_known_language_gets_coloured_inline(self):
        markup = self._markup()
        self.assertIn('class="mdp-code', markup)
        self.assertIn("mdp-hl", markup)
        self.assertIn("style=", markup, "the token colours must travel with the markup")
        stripped = re.sub(r"<[^>]+>", "", markup)
        self.assertIn("def f(x):", stripped)
        self.assertIn("# comment", stripped)
        self.assertIn("plain text here", stripped)

    def test_an_unknown_language_stays_plain(self):
        markup = self._markup()
        self.assertIn("plain text here", markup)
        plain_tail = markup.split("plain text here")[0].rsplit("mdp-code", 1)[-1]
        self.assertNotIn("mdp-hl", plain_tail.split("plain text here")[0])

    def test_highlighting_can_be_turned_off(self):
        markup = self._markup(highlight=False)
        self.assertNotIn("mdp-hl", markup)
        self.assertIn("def f(x):", markup)

    def test_the_sizing_still_applies(self):
        """Highlighting must not touch the auto-fit columns: the class list stays the same."""
        source = "# T\n\n```python\n" + "x = 1  # " + "L" * 200 + "\n```\n"
        job = _job()
        job.content.code_wrap = False          # wrapping is the default; sizing is the fallback
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        markup, _raw, stats = mdrender.build_html(source, geom, style, job, 9.0)
        self.assertEqual(stats["shrunk_code_blocks"], 1)
        self.assertIn("font-size:", markup)
        self.assertIn("mdp-hl", markup)

    def test_auto_picks_a_dark_palette_for_a_dark_code_block(self):
        light = get_style("09-swiss-minimal")
        job = _job()
        self.assertEqual(mdrender.highlight_theme(light, job), "tango")
        job.content.code_bg = "#101418"
        self.assertEqual(mdrender.highlight_theme(light, job), "monokai")
        job.content.highlight_theme = "bw"          # an explicit choice always wins
        self.assertEqual(mdrender.highlight_theme(light, job), "bw")

    def test_a_missing_pygments_degrades_to_plain_text(self):
        with mock.patch.object(mdrender, "pygments_available", return_value=False):
            self.assertIsNone(mdrender.highlight_code("x = 1", "python"))
            markup = self._markup()
            self.assertIn("def f(x):", markup)
            self.assertNotIn("mdp-hl", markup)

    def test_the_colour_helper_is_shared(self):
        """One answer to "is this dark?" — the GUI, the highlighter and the tests use it."""
        self.assertTrue(colour.is_dark("#101418"))
        self.assertFalse(colour.is_dark("#f7f7f7"))
        self.assertGreater(colour.contrast_ratio("#3a3f47", "#dcdce0"), 4.5)
        self.assertEqual(colour.to_rgb("#abc"), (0xaa, 0xbb, 0xcc))
        self.assertIsNone(colour.to_rgb("var(--mdp-ink)"))


class PrintQualityTest(unittest.TestCase):
    """The 2025 print-CSS essentials: binding, line breaking, line counts, marks."""

    def setUp(self):
        self.job = _job()
        self.style = get_style(self.job.css.style_id or None)

    def test_binding_emits_mirrored_page_rules(self):
        """@page :left/:right with the inner edge gaining what the outer edge gives up."""
        geom = geometry.resolve(self.job, self.style)
        plain = cssbuild.at_page_rule(geom)
        self.assertNotIn(":left", plain, "no binding, no page pseudo-classes")
        self.job.content.binding_mm = 10.0
        geom = geometry.resolve(self.job, self.style)
        self.assertEqual(geom.binding_mm, 10.0)
        css = cssbuild.at_page_rule(geom)
        self.assertIn("@page :left", css)
        self.assertIn("@page :right", css)
        top, right, bottom, left = geom.margins
        # a left-hand page has the spine on its right: that margin grows, the outer shrinks.
        # 10 mm of binding in a 5.88 mm margin is clamped to what leaves the outer edge 2 mm.
        give = min(10.0, left - 2.0)
        self.assertIn(f"{_mm(right + give)}mm", css)
        self.assertIn(f"{_mm(left - give)}mm", css)
        self.assertNotEqual(css.split("@page :left")[1].split("}")[1],
                            css.split("@page :right")[1].split("}")[1],
                            "the two page rules must mirror, not repeat the base rule")
        # the type block keeps its width: inner + outer is the same on both pages
        self.assertAlmostEqual((right + give) + (left - give), right + left, places=3)

    def test_binding_never_eats_the_whole_margin(self):
        # `content.margin_mm` is a *virtual* key (a view over `margins_mm`): the shared
        # accessor is the only writer that works — assigning the attribute raises because
        # the spec is slots=True.
        F.set_value(self.job, "content.margin_mm", 4.0)
        self.assertEqual(self.job.content.margins_mm, [4.0, 4.0, 4.0, 4.0])
        self.job.content.binding_mm = 40.0
        geom = geometry.resolve(self.job, self.style)
        self.assertTrue(all(m > 0.0 for m in geom.margins), geom.margins)
        css = cssbuild.at_page_rule(geom)
        self.assertIn("@page :left", css)
        mirrored = [line for line in css.splitlines() if line.startswith("@page :")]
        self.assertEqual(len(mirrored), 2)
        for line in mirrored:
            values = line.split("margin:")[1].replace("}", "").replace(";", "").split()
            self.assertEqual(len(values), 4, line)
            for value in values:
                self.assertGreater(float(value.removesuffix("mm")), 0.0, line)

    def test_line_breaking_switch_is_a_property_not_a_variable(self):
        """`text-wrap` cannot live in :root, so it is emitted as its own rule."""
        self.assertEqual(cssbuild.behaviour_rules(self.job), "", "auto emits nothing")
        self.job.content.text_wrap = "pretty"
        rule = cssbuild.behaviour_rules(self.job)
        self.assertIn("text-wrap: pretty", rule)
        self.assertIn("p, li, dd", rule, "running prose, not headings")
        self.job.content.text_wrap = "balance"
        self.assertIn("text-wrap: balance", cssbuild.behaviour_rules(self.job))
        self.assertIn("h1, h2, h3", cssbuild.behaviour_rules(self.job))

    def test_the_new_defaults_are_the_printed_ones(self):
        """Three lines at a page break, not two: the first rule in every print-CSS guide.

        The job keeps `None` ("the style decides"), so the number that prints is the one
        `effective_vars` resolves and the base stylesheet declares — assert both, never the
        spec attribute (a literal default there would override every style that chose its own).
        """
        job = presets.default_job()
        self.assertIsNone(job.content.widows, "None = the stylesheet decides")
        self.assertIsNone(job.content.orphans, "None = the stylesheet decides")
        style = get_style(None)
        table = cssbuild.effective_vars(job, style, geometry.resolve(job, style))
        self.assertEqual(str(table.get("--mdp-widows")), "3")
        self.assertEqual(str(table.get("--mdp-orphans")), "3")
        base = (Path(__file__).resolve().parents[1] / "mdprint" / "styles"
                / "00_base.css").read_text(encoding="utf-8")
        self.assertIn("--mdp-widows: 3", base)
        self.assertIn("--mdp-orphans: 3", base)

    def test_the_print_shop_marks_reach_the_sheet(self):
        """`marks` is read by the imposition: corner marks add drawings to the sheet."""
        import pymupdf as fitz

        out = Path(tempfile.mkdtemp(prefix="mdp-marks-"))
        self.addCleanup(shutil.rmtree, out, True)
        src = out / "m.md"
        src.write_text("# T\n\n" + "Text for the sheet. " * 200 + "\n", encoding="utf-8")
        counts = {}
        for marks in ("none", "corners"):
            job = presets.default_job()
            job.inputs = [str(src)]
            job.output_dir = str(out)
            job.output_name = f"marks-{marks}"
            job.mode = "booklet"                 # the Job drives the mode; SheetSpec.mode is legacy
            job.sheet.paper = "a4"
            job.sheet.pages_per_sheet = 4        # a leaf spans two cells, so even columns
            job.sheet.marks = marks
            result = pipeline.build_job(job)[0]
            doc = fitz.open(result.print_pdf)
            # count the *segments*, not the paths: marks and guides can merge into one path
            counts[marks] = sum(len(d["items"]) for d in doc[0].get_drawings())
            doc.close()
        self.assertGreater(counts["corners"], counts["none"],
                           "corner marks draw nothing on the imposed sheet")


class ProofSheetTest(unittest.TestCase):
    """The print-shop proof sheet: inks, a real 100 mm ruler, trim marks and the digest."""

    def _build(self):
        out = Path(tempfile.mkdtemp(prefix="mdp-proof-"))
        self.addCleanup(shutil.rmtree, out, True)
        src = out / "p.md"
        src.write_text("# Proof\n\n" + "Body text. " * 200 + "\n", encoding="utf-8")
        job = presets.default_job()
        job.inputs = [str(src)]
        job.output_dir = str(out)
        result = pipeline.build_job(job)[0]
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        path = proof.build_proof_sheet(job, style, geom, out_pdf=out / "proof.pdf",
                                       logical_pages=3, sheets=2,
                                       print_pdf=result.print_pdf)
        return path, job, style

    def test_the_sheet_is_one_page_with_the_answer_the_printer_needs(self):
        import pymupdf as fitz

        path, job, style = self._build()
        self.assertTrue(path.is_file())
        doc = fitz.open(path)
        self.assertEqual(doc.page_count, 1)
        page = doc[0]
        self.assertAlmostEqual(page.rect.width, 595.28, delta=1.0)     # A4 portrait
        text = page.get_text()
        for expected in ("proof sheet", "Scale check", "Inks", "Settings",
                         style.id, "Corner marks", f"mdprint {MDPRINT_VERSION}"):
            self.assertIn(expected, text, f"the proof sheet does not say {expected!r}")
        self.assertIn("100 mm", text)
        self.assertIn("justified" if job.content.justify else "ragged", text)
        doc.close()

    def test_the_ruler_really_measures_100_mm(self):
        """A proof sheet whose ruler is wrong is worse than none: measure the drawn line."""
        import pymupdf as fitz

        path, _job, _style = self._build()
        doc = fitz.open(path)
        page = doc[0]
        horizontal = []
        for drawing in page.get_drawings():
            for item in drawing["items"]:
                if item[0] != "l":
                    continue
                start, end = item[1], item[2]
                if abs(start.y - end.y) < 0.2:                  # horizontal line
                    horizontal.append(abs(end.x - start.x) / 72 * 25.4)
        doc.close()
        self.assertTrue(horizontal, "the proof sheet has no ruler")
        self.assertAlmostEqual(max(horizontal), 100.0, delta=0.2,
                               msg=f"the longest line is {max(horizontal):.2f} mm, not 100 mm")

    def test_the_inks_are_printed_as_swatches(self):
        import pymupdf as fitz

        path, _job, _style = self._build()
        doc = fitz.open(path)
        filled = [d for d in doc[0].get_drawings() if d.get("fill") is not None]
        doc.close()
        self.assertGreaterEqual(len(filled), 4, "fewer than four ink swatches were drawn")

    def test_the_font_list_comes_from_the_built_pdf(self):
        """Not what was asked for — what is really embedded."""
        path, _job, _style = self._build()
        import pymupdf as fitz

        text = fitz.open(path)[0].get_text()
        self.assertNotIn("(no built PDF given)", text)
        self.assertIn("Fonts in the built PDF", text)


class SpreadViewTest(unittest.TestCase):
    """The verso/recto spread (proposal: a bound book's facing pages at 1:1)."""

    def _pdf(self, pages: int) -> Path:
        out = Path(tempfile.mkdtemp(prefix="mdp-spread-"))
        self.addCleanup(shutil.rmtree, out, True)
        doc = fitz.open()
        for number in range(1, pages + 1):
            page = doc.new_page(width=595.28, height=841.89)
            page.insert_text((60, 120), f"page {number} of {pages}", fontsize=18)
            page.insert_text((60, 160), "SIDE" + str(number), fontsize=9)
        src = out / "doc.pdf"
        doc.save(str(src))
        doc.close()
        return src

    def test_the_pair_is_the_facing_one(self):
        """A book's first spread is 2|3: page 1 is a recto, its verso is blank."""
        self.assertEqual(spreadlib.spread_pages(8), (2, 3))
        self.assertEqual(spreadlib.spread_pages(8, cover=False), (1, 2))
        self.assertIsNone(spreadlib.spread_pages(1), "a one-page document has no spread")
        self.assertIsNone(spreadlib.spread_pages(3, first=3))

    def test_the_spread_is_one_page_twice_as_wide(self):
        src = self._pdf(4)
        out = self._pdf(4).with_name("spread.pdf")
        made = spreadlib.build_spread_pdf(src, out, gap_mm=2.0)
        self.assertIsNotNone(made)
        doc = fitz.open(made)
        self.assertEqual(doc.page_count, 1)
        page = doc[0]
        # 2 x 595.28 + 2 mm, tall as one page: a landscape spread of two portrait pages
        self.assertAlmostEqual(page.rect.width, 595.28 * 2 + 2 * PT_PER_MM, delta=1.0)
        self.assertAlmostEqual(page.rect.height, 841.89, delta=1.0)
        text = page.get_text()
        self.assertIn("page 2 of 4", text, "the left half is not page 2")
        self.assertIn("page 3 of 4", text, "the right half is not page 3")
        self.assertNotIn("page 1 of 4", text, "page 1 is not part of the first spread")
        doc.close()

    def test_one_page_documents_keep_their_single_page(self):
        src = self._pdf(1)
        self.assertIsNone(spreadlib.build_spread_pdf(src, src.with_name("s.pdf")))

    def test_the_note_says_what_to_look_at(self):
        self.assertIn("spread 2 | 3", spreadlib.spread_note(2, 3, binding_mm=8.0))
        self.assertIn("8.0 mm", spreadlib.spread_note(2, 3, binding_mm=8.0))
        self.assertIn("face the spine", spreadlib.spread_note(2, 3))


class CssVariableCoverageTest(unittest.TestCase):
    """Every stylesheet variable has a control and at least 166 settings exist."""

    def test_at_least_166_settings_and_every_css_variable_has_a_field(self):
        import re
        from pathlib import Path

        import mdprint

        self.assertGreaterEqual(len(F.FIELDS), 166)
        styles = Path(mdprint.__file__).parent / "styles"
        variables = set()
        for css_file in styles.glob("*.css"):
            variables.update(re.findall(r"(--mdp-[a-z0-9-]+)\s*:", css_file.read_text(encoding="utf-8")))
        covered = set(F.VARIABLE_FIELDS)
        self.assertEqual(sorted(variables - covered), [], "uncovered stylesheet variables")
        for name in variables:
            self.assertTrue(F.label_for_var(name), name)

    def test_css_variable_rows_store_and_emit_their_override(self):
        from mdprint import cssbuild
        from mdprint.geometry import resolve
        from mdprint.styles import get_style

        job = presets.default_job()
        field = F.FIELDS_BY_KEY["css.var.mdp-h1-bg"]
        F.set_value(job, field.key, "#ffeeaa")
        self.assertEqual(F.get_value(job, field.key), "#ffeeaa")
        style = get_style(job.effective_style_id())
        values = cssbuild.override_vars(job, style, resolve(job, style))
        self.assertEqual(values["--mdp-h1-bg"], "#ffeeaa")
        F.set_value(job, field.key, "")
        self.assertEqual(F.get_value(job, field.key), "")
        self.assertNotIn("--mdp-h1-bg", job.css.variables)

    def test_generated_css_options_are_grouped_by_subject(self):
        sections = {field.tab for field in F.FIELDS if field.key.startswith("css.var.")}
        self.assertTrue({"Headings", "Code", "Tables", "Lists",
                         "Quotes & figures", "Layout", "Colour"}.issubset(sections))



class TableContinuationControlsTest(unittest.TestCase):
    def test_repeat_headers_and_row_split_emit_stylesheet_variables(self):
        from pathlib import Path

        import mdprint
        from mdprint import cssbuild, presets
        from mdprint.geometry import resolve
        from mdprint.styles import get_style

        job = presets.default_job()
        style = get_style(job.effective_style_id())
        values = cssbuild.override_vars(job, style, resolve(job, style))
        self.assertEqual(values["--mdp-table-heading"], "table-header-group")
        self.assertNotIn("--mdp-table-row-break", values)
        F.set_value(job, "content.table_repeat_headers", False)
        F.set_value(job, "content.table_row_break", "auto")
        values = cssbuild.override_vars(job, style, resolve(job, style))
        self.assertEqual(values["--mdp-table-heading"], "table-row-group")
        self.assertEqual(values["--mdp-table-row-break"], "auto")
        base = (Path(mdprint.__file__).parent / "styles" / "00_base.css").read_text(encoding="utf-8")
        self.assertIn("display: var(--mdp-table-heading", base)
        self.assertIn("break-inside: var(--mdp-table-row-break", base)
        self.assertEqual(F.FIELDS_BY_KEY["content.table_repeat_headers"].label,
                         "Repeat table headers")

if __name__ == "__main__":
    unittest.main()
