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
from tkinter import Tk as _Tk  # noqa: N812  (a bare window for the log-pane test)
from tkinter import ttk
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
from mdprint.gui import app as gui_app
from mdprint.gui import preview_ctl, theme, widgets
from mdprint.gui.widgets import FormGrid
from mdprint.paper import PT_PER_MM
from mdprint.styles import get_style
from tests.speed import slow
from tests.test_gui import SAMPLE, GuiTestCase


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
            "content.code_bg", "content.head_bg"]))
        self.assertIn("Colour", F.SECTIONS_FORMAT)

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
        self.assertIn('<h2 class="mdp-toc-title">Contents</h2>', markup)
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


class ScrollFrameTest(GuiTestCase):
    def test_the_scrollregion_is_set_on_the_next_idle_cycle(self):
        """Rows added in bulk must not pay a canvas configure per row.

        The sync is coalesced on a short timer (30 ms, `_on_inner`) rather than `after_idle`,
        so the test pumps real time until the timer fires instead of one idle pass.
        """
        import time as _time
        import tkinter as tk

        app = self.make_app()
        frame = app.sidebar
        frame.canvas.configure(scrollregion=(0, 0, 0, 0))
        row = tk.Frame(frame.inner, height=40)
        row.pack(fill="x")
        deadline = _time.time() + 1.0
        box = [0.0, 0.0, 0.0, 0.0]
        while _time.time() < deadline:
            app.update()
            box = [float(v) for v in frame.canvas.cget("scrollregion").split()]
            if box[3] > 0 and box[2] - box[0] > 0:
                break
            _time.sleep(0.01)
        self.assertGreater(box[3], 0, "the scrollregion never caught up with the rows")
        self.assertGreater(box[2] - box[0], 0)
        row.destroy()

    def test_a_queued_scrollregion_job_does_not_outlive_the_widget(self):
        app = self.make_app()
        app.sidebar._on_inner()                # queue a sync, then tear the window down
        self.addCleanup(lambda: None)
        app.destroy()                          # must not raise or log Tk noise
        self.assertIsNone(app.sidebar._scroll_job)


class LivePaneTest(GuiTestCase):
    """The left sidebar: a live 1:1 render of the logical page in its own pane."""

    def test_the_left_pane_is_a_live_type_render(self):
        # a private settings file, so "starts switched off" is the real default and not
        # whatever a previous test happened to write into the shared scratch store
        with tempfile.TemporaryDirectory() as tmp:
            old = os.environ.get("MDPRINT_GUI_SETTINGS")
            os.environ["MDPRINT_GUI_SETTINGS"] = str(Path(tmp) / "gui.json")
            self.addCleanup(self._restore_gui_settings, old)
            app = self.make_app()
            self.assertTrue(app._live_active(), "the live sidebar is on by default")
            self.assertTrue(app.live.sample_mode, "it is a type render, not the sheet")
            app.set_live_pane(False)
            self.assertNotIn(str(app.live_pane), app.main_split.panes(),
                             "hidden means it is no longer a pane")
            app.set_live_pane(True)
            # `make_app` withdraws the window; a withdrawn toplevel never maps its children
            app.deiconify()
            app.update()
            self.assertTrue(app.live_pane.winfo_ismapped())
            # it is its OWN sidebar pane: leftmost pane of the split, a separate
            # paned window from the imposition plan (never sharing a sidebar with it)
            self.assertIs(app.live_pane.master, app.main_split)
            self.assertEqual(str(app.main_split.panes()[0]), str(app.live_pane),
                             "live type is the leftmost sidebar")
            self.assertEqual(app.live.var_zoom.get(), "Real (4K 27″)",
                             "1:1 at a 27 inch 4K pixel density by default")
            self.assertTrue(app._live_active())

    @staticmethod
    def _restore_gui_settings(old):
        if old is None:
            os.environ.pop("MDPRINT_GUI_SETTINGS", None)
        else:
            os.environ["MDPRINT_GUI_SETTINGS"] = old

    def test_the_spread_tick_makes_the_pane_show_the_facing_pair(self):
        """The worker asks for one page more and composes it: no widget change needed."""
        import pymupdf as fitz

        out = Path(tempfile.mkdtemp(prefix="mdp-spreadpane-"))
        self.addCleanup(shutil.rmtree, out, True)
        doc = fitz.open()
        for number in range(1, 4):
            page = doc.new_page(width=595.28, height=841.89)
            page.insert_text((60, 120), f"page {number}", fontsize=18)
        logical = out / "logical.pdf"
        doc.save(str(logical))
        doc.close()

        app = self.make_app()
        app.set_live_pane(True)
        app.var_spread.set(True)
        asked = {}

        def fake_render(job, source, *, style=None, char_limit=0, pages=1):
            asked["pages"] = pages
            return Path(logical)

        from mdprint import preview_build
        info = preview_build.FullPreview(logical, logical, 3, 1, False, out)
        with mock.patch.object(gui_app.pipeline, "render_first_page", fake_render), \
                mock.patch.object(preview_build, "render_full_preview", return_value=info), \
                mock.patch.object(preview_ctl, "TEST_MODE", False):
            app._auto_preview_worker(app.job, str(SAMPLE), "", live=True, spread=True)
        # the full preview already holds the reader PDF: the spread is cut from it
        self.assertIsNone(asked.get("pages"), "no extra truncated render needed")
        queued = []
        while not app._queue.empty():
            queued.append(app._queue.get_nowait())
        kind, payload = next(((k, p) for k, p, *_ in queued if k == "auto_sample"),
                             ("", None))
        self.assertEqual(kind, "auto_sample")
        pdf, _seconds, note = payload
        self.assertIn("2 | 3", note, "the pane says which pair it is")
        composed = fitz.open(pdf)
        self.assertAlmostEqual(composed[0].rect.width, 595.28 * 2 + 2 * PT_PER_MM, delta=1.5)
        self.assertIn("page 2", composed[0].get_text())
        self.assertIn("page 3", composed[0].get_text())
        composed.close()

    @slow()
    def test_the_spread_really_composes_with_the_real_renderer(self):
        """The unit test above asks; this one checks the renderer answers.

        A short preview source has no page 3 at all (the 1848-character sample fixture is
        always one page), so the spread falls back to a single page — the fake renderer hid
        exactly that.  This renders a document long enough to have a spread.
        """
        import pymupdf as fitz

        app = self.make_app()
        app.set_live_pane(True)
        app.var_spread.set(True)
        out = Path(tempfile.mkdtemp(prefix="mdp-spreadreal-"))
        self.addCleanup(shutil.rmtree, out, True)
        long_md = out / "long.md"
        # realistic paragraphing: the preview truncates at the last blank line before the
        # limit, so a document written as one gigantic paragraph previews as its first
        # section only — which is why this one has blank lines throughout
        long_md.write_text("# One\n\n" + "\n\n".join(
            f"Paragraph {n}: body text for the spread, a line of it." for n in range(1, 400))
            + "\n", encoding="utf-8")
        job = presets.capture(app.job)
        job.inputs = [str(long_md)]
        job.output_dir = str(out)
        style = get_style(job.css.style_id or None)
        logical = gui_app.pipeline.render_first_page(
            job, str(long_md), style=style,
            char_limit=gui_app.SPREAD_CHARS, pages=3)
        doc = fitz.open(logical)
        self.assertGreaterEqual(doc.page_count, 3,
                                "the preview source cannot reach page 3 — the spread would "
                                "silently fall back to one page")
        doc.close()
        made = spreadlib.build_spread_pdf(logical, out / "s.pdf", first=2)
        self.assertIsNotNone(made, "no spread was composed from a 3-page render")
        composed = fitz.open(made)
        width, height = composed[0].rect.width, composed[0].rect.height
        self.assertGreater(width, height, "a spread is landscape")
        self.assertGreater(len(composed[0].get_text().strip()), 40,
                           "the composed spread is blank")
        composed.close()

    def test_the_spread_tick_is_remembered(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = os.environ.get("MDPRINT_GUI_SETTINGS")
            os.environ["MDPRINT_GUI_SETTINGS"] = str(Path(tmp) / "gui.json")
            self.addCleanup(self._restore_gui_settings, old)
            app = self.make_app()
            self.assertFalse(app.var_spread.get(), "spread starts off")
            app.set_spread()
            self.assertFalse(theme.load_settings().get("spread"))
            app.var_spread.set(True)
            app.set_spread()
            self.assertTrue(theme.load_settings().get("spread"))

    def test_hiding_the_pane_stops_rendering_it(self):
        app = self.make_app()
        app.set_live_pane(True)
        app.set_live_pane(False)
        self.assertNotIn(str(app.live_pane), app.main_split.panes())
        self.assertFalse(app._live_active())
        app._live_pdf("/does/not/exist.pdf", 0.1)      # must be a no-op, not a crash
        app.set_live_pane(True)
        # the live pane is its own sidebar pane in the main split
        self.assertIn(str(app.live_pane), app.main_split.panes())
        self.assertTrue(app._live_active())

    def test_the_tick_and_the_menu_stay_in_step(self):
        app = self.make_app()
        app.set_live_pane(True)
        app.set_live_pane(False)
        self.assertFalse(app.var_live.get())
        self.assertFalse(app.var_live_menu.get())
        app.var_live_menu.set(True)
        app.set_live_pane(app.var_live_menu.get())     # exactly what the menu command does
        self.assertTrue(app._live_active())

    def test_the_worker_only_renders_the_page_while_the_pane_is_live(self):
        app = self.make_app()
        page = mock.MagicMock(return_value=Path(app.scratch) / "page.pdf")
        from mdprint import preview_build
        work = Path(app.scratch)
        sheet = work / "printpreview.pdf"
        reader = work / "printpreview_Leseseiten.pdf"
        info = preview_build.FullPreview(sheet, reader, 2, 1, False, work)
        with mock.patch.object(gui_app.pipeline, "render_first_page", page), \
                mock.patch.object(preview_build, "render_full_preview", return_value=info), \
                mock.patch.object(preview_build, "first_pages_pdf", return_value=None), \
                mock.patch.object(gui_app.pipeline, "sheet_first_pages", return_value=None), \
                mock.patch.object(preview_ctl, "TEST_MODE", False):
            app._auto_preview_worker(app.job, str(SAMPLE), "", False)
            self.assertEqual(page.call_count, 0, "a hidden pane must cost nothing")
            app._auto_preview_worker(app.job, str(SAMPLE), "", True)
            self.assertEqual(page.call_count, 1, "a live pane gets the logical page")
            self.assertEqual(page.call_args.kwargs.get("pages"), 1)
        # and the choice survives a restart
        app.set_live_pane(False)
        store = json.loads(Path(theme.settings_path()).read_text(encoding="utf-8"))
        self.assertFalse(store.get("live_pane"))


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


class ReadabilityAuditTest(GuiTestCase):
    """Ink must be readable on the paper it lands on, in both themes.

    Source-level for the light half, because the unreadable inks were literals on canvas and
    ttk paths that no widget query reaches: the style catalogue sat at 1.0–1.4:1 and the log
    pane's ok/warn/err/dim tags at 1.4–2.8:1.  Runtime for the dark half, because that is
    where the light→dark translation (`theme.TO_DARK`) either works or does not.
    """

    OPTIONS = ("fill", "foreground", "insertbackground")
    MINIMUM = 4.0
    #: inks that are *meant* to be faint, with the reason (the audit fails on anything else)
    ALLOWED = {"#cfcfcf": "the pin mark — the user asked for it to be almost invisible"}
    #: literals that are not ink *on paper*: (file, line fragment) → why it is exempt.
    ALLOWED_SPOTS = {
        ("preview.py", 'text="≠", fill="#ffffff"'):
            "white glyph on the #b45309 changed-badge polygon, not on paper",
        ("preview.py", 'fill="#fde68a", stipple="gray50"'):
            "a translucent search-highlight wash over the page, not text ink",
    }
    GUI_DIR = Path(__file__).resolve().parents[1] / "mdprint" / "gui"

    @classmethod
    def _dark_theme_lines(cls):
        """The line ranges of theme.py's dark-theme functions (AST, not guesswork)."""
        import ast

        tree = ast.parse((cls.GUI_DIR / "theme.py").read_text(encoding="utf-8"))
        lines = set()
        for node in ast.walk(tree):
            if (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and "dark" in node.name):
                lines.update(range(node.lineno, (node.end_lineno or node.lineno) + 1))
        return lines

    def test_change_badge_is_readable_against_its_fill(self):
        from mdprint.gui.preview import CHANGE_INK, CHANGE_MARKER, SEARCH_SHADE
        self.assertGreaterEqual(contrast_ratio(CHANGE_INK, CHANGE_MARKER), self.MINIMUM)
        self.assertGreaterEqual(contrast_ratio("#000000", SEARCH_SHADE), self.MINIMUM)

    def test_no_light_ink_is_unreadable_on_paper(self):
        """Every ink literal outside the dark-theme block clears MINIMUM on white or the log."""
        paper = {"TEXT_BG": theme.TEXT_BG, "LOG_BG": theme.LOG_BG}
        dark_lines = self._dark_theme_lines()
        pattern = re.compile(
            r'(?<![\w-])(fill|foreground|insertbackground)\s*=\s*"(#[0-9a-fA-F]{6})"')
        offenders, checked = [], 0
        for path in sorted(self.GUI_DIR.glob("*.py")):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if path.name == "theme.py" and number in dark_lines:
                    continue                      # a dark ink; checked against dark paper below
                for option, literal in pattern.findall(line):
                    if option == "selectforeground":
                        continue                  # white on the accent, asserted separately
                    checked += 1
                    ink = literal.lower()
                    if ink in self.ALLOWED:
                        continue
                    if any(name == path.name and fragment in line
                           for name, fragment in self.ALLOWED_SPOTS):
                        continue
                    ratio = min(contrast_ratio(ink, bg) for bg in paper.values())
                    if ratio < self.MINIMUM:
                        offenders.append(f"{path.name}:{number} {ink} = {ratio:.2f}:1 "
                                         f"— {line.strip()[:52]}")
        self.assertEqual(offenders, [],
                         "ink below %.1f:1 on paper:\n  " % self.MINIMUM + "\n  ".join(offenders))
        self.assertGreaterEqual(checked, 8, "the scan found almost no inks — has it broken?")

    def test_the_selection_ink_is_white_on_the_accent(self):
        """`selectforeground="…"` is not ink on paper: it has to hold on the accent fill.

        The style may name a *system* colour ("SystemWindow"), so resolve it — comparing
        white against the literal string says nothing, which is what the first version did.
        A bare window, not the app: the accent is a style value, and building the app for it
        made this test hang.
        """
        root = _Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        theme.apply(root, theme.LIGHT)         # without the theme the accent is the system's
        accent = str(ttk.Style(root).lookup("TEntry", "selectbackground") or "")
        if not colour.to_rgb(accent):
            try:                               # resolve a named colour to real RGB
                rgb = root.winfo_rgb(accent)
                accent = "#%02x%02x%02x" % tuple(c // 257 for c in rgb[:3])
            except Exception:
                self.skipTest(f"the accent colour {accent!r} cannot be resolved")
        self.assertGreaterEqual(contrast_ratio("#ffffff", accent), 4.5,
                                f"selected text on {accent}")

    def test_the_log_stays_readable_in_both_themes(self):
        """The log's own tags: light ink on light paper, translated ink on dark paper.

        A bare window with a LogPane, not a whole app: building the app to test four tag
        colours made this test take minutes (the theme walk reaches the style gallery), and
        the tags are what is under test.
        """
        root = _Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        log = widgets.LogPane(root)
        log.pack()
        self.addCleanup(log.destroy)
        root.update_idletasks()
        tags = [name for name in log.text.tag_names() if name != "sel"]
        self.assertGreaterEqual(len(tags), 3, "the log lost its tags")
        for mode in (theme.LIGHT, theme.DARK):
            theme.apply(root, mode)
            root.update_idletasks()
            paper = str(log.text.cget("background"))
            for name in tags:
                ink = str(log.text.tag_cget(name, "foreground"))
                with self.subTest(theme=mode, tag=name):
                    self.assertGreaterEqual(
                        contrast_ratio(ink, paper), 4.0,
                        f"{mode}: the log's '{name}' tag is {ink} on {paper}")
        theme.apply(root, theme.LIGHT)             # leave the scratch store as found


class ContrastTest(unittest.TestCase):
    """"Style presets are not readable" was a measurement: 1.0–1.4:1 on the light canvas."""

    LIGHT_CANVAS = "#dcdce0"          # theme.WELL_BG, light
    DARK_CANVAS = "#15181c"           # theme.WELL_BG, dark

    def test_the_gallery_text_is_readable_in_both_themes(self):
        for ink, name in ((widgets.CANVAS_INK["light"], "ink/light"),
                          (widgets.CANVAS_INK_DIM["light"], "dim/light")):
            with self.subTest(ink=name):
                ratio = widgets.contrast_ratio(ink, self.LIGHT_CANVAS)
                self.assertGreaterEqual(ratio, 4.5, f"{name} is {ratio:.2f}:1")
        for ink, name in ((widgets.CANVAS_INK["dark"], "ink/dark"),
                          (widgets.CANVAS_INK_DIM["dark"], "dim/dark")):
            with self.subTest(ink=name):
                ratio = widgets.contrast_ratio(ink, self.DARK_CANVAS)
                self.assertGreaterEqual(ratio, 4.5, f"{name} is {ratio:.2f}:1")

    def test_the_note_over_a_sample_is_readable_on_paper(self):
        ratio = widgets.contrast_ratio(widgets.CARD_NOTE_INK, "#ffffff")
        self.assertGreaterEqual(ratio, 4.5, f"the sample note is {ratio:.2f}:1")

    def test_the_old_literals_would_fail_this(self):
        """Guard the guard: the colours that made the gallery unreadable are still gone."""
        for literal in ("#dddddd", "#bbbbbb", "#cfcfcf"):
            ratio = widgets.contrast_ratio(literal, self.LIGHT_CANVAS)
            self.assertLess(ratio, 2.0, f"{literal} was supposed to be unreadable")


class StyleListTest(GuiTestCase):
    """The style list in the left column: a name you can read and click, nothing hidden."""

    def test_the_style_list_is_one_stretching_name_column(self):
        """305 px of columns in a 247 px tree hid "pt" and clipped the ids behind a scroll.

        The list is what the document is set in, so the name is the only thing worth a
        column; the id, the family and the base size moved into the note under the list,
        where they can be read instead of clipped.
        """
        app = self.make_app()
        columns = app.tree_styles.cget("columns")
        self.assertEqual(tuple(columns) if not isinstance(columns, str)
                         else tuple(columns.split()), (),
                         "the style list has hidden columns again")
        self.assertTrue(int(app.tree_styles.column("#0", "stretch")),
                        "the name column should use the width the pane has")
        self.assertLessEqual(int(app.tree_styles.column("#0", "width")), 210)

    def test_every_style_row_is_a_style_id(self):
        """A row *is* a style: its iid is the id, so a selection cannot go stale."""
        app = self.make_app()
        self.assertGreaterEqual(len(app._style_ids), 10)
        rows = [row for parent in app.tree_styles.get_children("")
                for row in app.tree_styles.get_children(parent)]
        self.assertEqual(set(rows), set(app._style_ids))
        current = app.job.css.style_id
        self.assertEqual(app.tree_styles.selection(), (current,),
                         "the style in force starts selected")
        app.on_style_select()
        self.assertEqual(app.job.css.style_id, current)

    def test_the_family_grouping_survives(self):
        app = self.make_app()
        families = app.tree_styles.get_children("")
        self.assertGreaterEqual(len(families), 2, "styles are grouped by family")
        self.assertTrue(all(app.tree_styles.item(family, "open") for family in families))

    def test_the_left_descriptions_wrap_to_their_column(self):
        app = self.make_app()
        for widget in (app.label_preset, app.label_style):
            configure = widget.bind("<Configure>")
            self.assertTrue(configure, f"{widget} does not re-wrap on resize")
            self.assertLessEqual(int(widget.cget("wraplength")), 260,
                                 "a fixed wrap wider than the column clips the text")


class SliderWidgetTest(GuiTestCase):
    """The Tk side: a range widget that keeps the entry as the source of truth."""

    KEY = "content.heading_gap_mm"          # step 0.05, --mdp-heading-gap-above

    def test_every_slider_row_is_fully_visible_in_the_sidebar(self):
        """A row that is clipped is a row nobody can use.

        The numeric sidebar is 300 px wide: a slider sharing a line with the 24-character
        label column left it 99 px, and its ↺ button was not even mapped.  Slider and
        colour rows therefore take a line of their own — and this checks that every one of
        them really is mapped and inside the pane, rather than trusting a screenshot.
        """
        app = self.make_app()
        app.state("normal")              # geometry() is ignored while the window is zoomed
        app.geometry("1600x950")         # a normal working window, and a withdrawn one
        app.deiconify()                  # has no real pane geometry
        app.update()
        app.update_idletasks()
        side = app.sidebar
        if side.winfo_width() < 280:
            self.skipTest(f"no room for a sidebar on this screen ({side.winfo_width()} px)")
        left, right = side.winfo_rootx(), side.winfo_rootx() + side.winfo_width()
        seen, checked = 0, set()
        # the look settings live in tabs, and a form in a tab that is not selected is not
        # mapped at all: the walk has to select each tab before it can measure it
        for tab_name, sections in F.SECTION_TABS:
            app.notebook_format.select(app.sidebars[tab_name])
            app.update()
            for section in sections:
                checked.add(section)
                form = app.forms[section]
                # only the Format blocks live in this sidebar; the Sheet/Output tabs have a
                # pane of their own, so a pane-bound check must not use this one's edges
                pane = (left, right) if section in F.SECTIONS_FORMAT else None
                for key, scale in form.scales.items():
                    with self.subTest(key=key, section=section):
                        reset = form.resets[key]
                        self.assertTrue(scale.winfo_ismapped(), f"{key}: no slider on screen")
                        self.assertTrue(reset.winfo_ismapped(),
                                        f"{key}: the ↺ button is clipped")
                        self.assertGreater(reset.winfo_width(), 10,
                                           f"{key}: a {reset.winfo_width()} px ↺ button")
                        self.assertGreaterEqual(scale.winfo_width(), 120,
                                                f"{key}: a {scale.winfo_width()} px slider")
                        if pane is not None:
                            self.assertGreaterEqual(scale.winfo_rootx(), pane[0], key)
                            self.assertLessEqual(reset.winfo_rootx() + reset.winfo_width(),
                                                 pane[1],
                                                 f"{key}: the ↺ button runs past the pane")
                    seen += 1
                for key, swatch in form.swatches.items():
                    with self.subTest(key=key, section=section):
                        self.assertTrue(swatch.winfo_ismapped(), f"{key}: no swatch on screen")
                        if pane is not None:
                            self.assertLessEqual(swatch.winfo_rootx() + swatch.winfo_width(),
                                                 pane[1],
                                                 f"{key}: the swatch runs past the pane")
        self.assertEqual(checked, set(F.SECTIONS_FORMAT),
                         "every format section has to live in exactly one tab")
        self.assertGreater(seen, 25, "the sliders should be on every element block")

    def test_every_section_is_in_exactly_one_tab(self):
        """A section in no tab is a section nobody can reach; in two, a duplicate."""
        flat = [section for _tab, sections in F.SECTION_TABS for section in sections]
        self.assertEqual(sorted(flat), sorted(F.SECTIONS_FORMAT))
        self.assertEqual(len(flat), len(set(flat)), "a section appears in two tabs")

    def test_a_tab_built_later_still_writes_to_the_job(self):
        """The risk of building tabs on demand: a late form must not edit a stale copy."""
        app = self.make_app()
        self.assertIn("Blocks", app.pending_tabs, "the Blocks tab starts unbuilt")
        # `in` answers "would a lookup work?" (the mapping builds on lookup), so the
        # "is it already there?" predicate has its own name
        self.assertFalse(app.forms.is_built("Code"), "the Blocks tab starts unbuilt")
        app.notebook_format.select(app.sidebars["Blocks"])     # the user opens it
        app.update()
        self.assertTrue(app.forms.is_built("Code"))
        self.assertNotIn("Blocks", app.pending_tabs)
        form = app.forms["Code"]
        before = app.job.content.tab_size
        form.vars["content.tab_size"].set(str((before or 4) + 2))   # edit in the new tab
        form.read()
        self.assertEqual(app.job.content.tab_size, (before or 4) + 2)
        # and it shows the values in force, not empty boxes: the variable pass had already
        # run when the tab was built, so the build must force it for the new rows
        self.assertIn("content.code_scale", form.effective)
        self.assertTrue(any(form.labels), "the new tab has rows")
        # switching tabs does not rebuild (or duplicate) anything
        app.notebook_format.select(app.sidebars["Type"])
        app.notebook_format.select(app.sidebars["Blocks"])
        app.update()
        self.assertEqual(sum(1 for s in app.forms if s == "Code"), 1)

    def test_a_slider_and_its_box_agree(self):
        app = self.make_app()
        form = app.forms["Headings"]
        self.assertIn(self.KEY, form.scale_vars)
        form._scale_moved(self.KEY, 0.4123)          # a drag
        self.assertEqual(form.vars[self.KEY].get(), "0.40", "the step decides the digits")
        form.read()
        self.assertAlmostEqual(app.job.content.heading_gap_mm, 0.40, places=6)
        form._scale_moved(self.KEY, -5)              # the range is clamped
        self.assertEqual(form.vars[self.KEY].get(), "0.00")

    def test_typing_a_number_moves_the_slider(self):
        app = self.make_app()
        form = app.forms["Headings"]
        form.vars[self.KEY].set("0.9")
        self.assertAlmostEqual(form.scale_vars[self.KEY].get(), 0.9, places=6)
        form.vars[self.KEY].set("")                   # back to the value in force
        in_force = FormGrid._first_number(form.effective.get(self.KEY, ""))
        self.assertAlmostEqual(form.scale_vars[self.KEY].get(), in_force, places=6)

    def test_the_reset_button_clears_the_box(self):
        app = self.make_app()
        form = app.forms["Headings"]
        form.vars[self.KEY].set("1.5")
        form.clear_key(self.KEY)
        self.assertEqual(form.vars[self.KEY].get(), "")
        form.read()
        self.assertIsNone(app.job.content.heading_gap_mm, "empty = the style decides")

    def test_the_value_in_force_is_shown_without_becoming_an_override(self):
        app = self.make_app()
        form = app.forms["Headings"]
        form.set_effective({self.KEY: "0.34mm"})
        self.assertAlmostEqual(form.scale_vars[self.KEY].get(), 0.34, places=6)
        self.assertIn("in force: 0.34mm", form.hints[self.KEY],
                      "the tooltip text carries the sentence")
        self.assertEqual(form.values[self.KEY].cget("text"), "0.34mm",
                         "and the row shows the number without hovering")
        self.assertEqual(form.vars[self.KEY].get(), "",
                         "showing the value must not write it into the job")
        form.read()
        self.assertIsNone(app.job.content.heading_gap_mm)

    def test_the_hint_is_a_tooltip_not_a_row(self):
        """A permanent grey line under every field doubled the sidebar's height."""
        app = self.make_app()
        form = app.forms["Headings"]
        self.assertTrue(all(isinstance(text, str) for text in form.hints.values()))
        for key in form.hints:
            self.assertTrue(form.tips.get(key), f"{key} has no tooltip")
        tip = form.tips[self.KEY][0]
        self.assertIn("heading", tip.text().lower())
        tip._show()
        self.assertIsNotNone(tip.window, "the tooltip should open on demand")
        tip._hide()
        self.assertIsNone(tip.window, "and close again")

    def test_the_pin_is_a_small_mark(self):
        app = self.make_app()
        form = app.forms["Headings"]
        self.assertNotIn(self.KEY, form.lock_marks,
                         "an unpinned row has no mark widget until it is hovered")
        mark = form.pin_mark(self.KEY)          # what a hover does
        self.assertEqual(mark.cget("text"), "▪")
        self.assertEqual(mark.cget("foreground"), form.PIN_OFF)
        self.assertTrue(mark.bind("<Button-1>"), "the mark must be clickable")
        form._toggle_lock(self.KEY)             # exactly what the click handler does
        app.update()
        self.assertEqual(mark.cget("foreground"), form.PIN_ON)
        self.assertTrue(form.lock_vars[self.KEY].get())
        self.assertIn(self.KEY, app.locks)
        form.hover_row(self.KEY)                # hovering again repaints, does not rebuild
        self.assertIs(form.pin_mark(self.KEY), mark)
        self.assertIn(self.KEY, app.locks)

    def test_a_tooltip_does_not_outlive_the_window(self):
        """The bubble is a Toplevel: it must go when the window it belongs to goes."""
        import tkinter as tk

        app = self.make_app()
        form = app.forms["Headings"]
        tip = form.tips[self.KEY][0]
        tip._show()
        window = tip.window
        self.assertTrue(window.winfo_exists())
        app.destroy()
        try:
            alive = bool(window.winfo_exists())
        except tk.TclError:
            alive = False
        self.assertFalse(alive, "a tooltip outlived its window")

    def test_the_hint_names_the_value_it_goes_back_to(self):
        app = self.make_app()
        form = app.forms["Headings"]
        form.set_effective({self.KEY: "0.34mm"})
        self.assertIn("in force: 0.34mm", form.hints[self.KEY])
        form.vars[self.KEY].set("1.2")
        self.assertIn("overridden", form.hints[self.KEY],
                      "typing a value is an override and the tooltip must say so")
        self.assertEqual(form.values[self.KEY].cget("text"), "",
                         "with an override the box itself carries the number")
        self.assertEqual(form.resets[self.KEY].cget("text"), "↺",
                         "the button is three characters wide: no value in it")

    def test_an_integral_slider_writes_an_int(self):
        app = self.make_app()
        form = app.forms["Paragraphs"]
        form._scale_moved("content.widows", 3)
        self.assertEqual(form.vars["content.widows"].get(), "3")
        form.read()
        self.assertIsInstance(app.job.content.widows, int)

    def test_the_colour_swatch_follows_the_box(self):
        app = self.make_app()
        form = app.forms["Colour"]
        key = "content.accent_color"
        self.assertIn(key, form.swatches)
        self.assertEqual(form.swatch_colour(""), form.EMPTY_SWATCH)
        self.assertEqual(form.swatch_colour("1f3a5f"), "#1f3a5f")
        self.assertEqual(form.swatch_colour("#abc"), "#abc")
        self.assertEqual(form.swatch_colour("not-a-colour"), form.EMPTY_SWATCH)
        form.vars[key].set("1f3a5f")
        self.assertEqual(form.swatches[key].cget("background"), "#1f3a5f")
        form.vars[key].set("")
        self.assertEqual(form.swatches[key].cget("background"), form.EMPTY_SWATCH)

    def test_the_colour_reaches_the_stylesheet(self):
        app = self.make_app()
        form = app.forms["Colour"]
        form.vars["content.accent_color"].set("1f3a5f")
        form.read()
        css = _css(app.job)
        self.assertIn("--mdp-accent: #1f3a5f", css)


if __name__ == "__main__":
    unittest.main()
