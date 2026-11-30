"""The option surface: grouping, the new CSS/layout settings, and the sliders.

Three things must hold for a setting to be real: it exists in the field table (so both front
ends and the CLI show it), it round-trips through the widget value into the job, and it
reaches the stylesheet as a variable.  None of the three is checked by a screenshot.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mdprint import cssbuild, geometry, mdrender, presets
from mdprint.gui import app as gui_app
from mdprint.gui import theme, widgets
from mdprint.gui.widgets import FormGrid
from mdprint.styles import get_style
from mdprint.tui import fields as F
from tests.test_gui import SAMPLE, GuiTestCase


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
            self.assertEqual(field.group, F.SECTION_GROUP[field.tab], field.key)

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
        job = _job()
        style = get_style(job.css.style_id or None)
        values = F.effective_values(job, style, geometry.resolve(job, style))
        for key in values:
            self.assertTrue(F.FIELDS_BY_KEY[key].var, key)
        self.assertNotIn("content.headings_scale", values)   # a per-level ladder: no value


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
        """Rows added in bulk must not pay a canvas configure per row."""
        import tkinter as tk

        app = self.make_app()
        frame = app.sidebar
        frame.canvas.configure(scrollregion=(0, 0, 0, 0))
        row = tk.Frame(frame.inner, height=40)
        row.pack(fill="x")
        app.update_idletasks()                 # the coalesced sync runs here
        box = [float(v) for v in frame.canvas.cget("scrollregion").split()]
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
            self.assertFalse(app._live_active(), "it starts switched off")
            self.assertNotIn(str(app.live_pane), app.main_split.panes())
            app.set_live_pane(True)
            self.assertTrue(app.live.sample_mode, "it is a type render, not the sheet")
            panes = app.main_split.panes()
            self.assertIn(str(app.live_pane), panes)
            self.assertEqual(str(app.live_pane), panes[0], "the live pane is leftmost")
            self.assertTrue(app._live_active())

    @staticmethod
    def _restore_gui_settings(old):
        if old is None:
            os.environ.pop("MDPRINT_GUI_SETTINGS", None)
        else:
            os.environ["MDPRINT_GUI_SETTINGS"] = old

    def test_hiding_the_pane_stops_rendering_it(self):
        app = self.make_app()
        app.set_live_pane(True)
        app.set_live_pane(False)
        self.assertNotIn(str(app.live_pane), app.main_split.panes())
        self.assertFalse(app._live_active())
        app._live_pdf("/does/not/exist.pdf", 0.1)      # must be a no-op, not a crash
        app.set_live_pane(True)
        self.assertEqual(str(app.live_pane), app.main_split.panes()[0])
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
        sheet = mock.MagicMock(return_value=Path(app.scratch) / "sheet.pdf")
        page = mock.MagicMock(return_value=Path(app.scratch) / "page.pdf")
        with mock.patch.object(gui_app.pipeline, "render_first_sheet", sheet), \
                mock.patch.object(gui_app.pipeline, "render_first_page", page):
            app._auto_preview_worker(app.job, str(SAMPLE), "", False)
            self.assertEqual(page.call_count, 0, "a hidden pane must cost nothing")
            self.assertEqual(sheet.call_count, 1)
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

        from mdprint import spec

        names = {f.name for f in dataclasses.fields(spec.SheetSpec)}
        self.assertNotIn("gutter_mm", names)
        self.assertFalse([f.key for f in F.FIELDS if "gutter" in f.key])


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
    """The style list in the left column: columns must fit, or be reachable."""

    def test_the_style_tree_fits_or_can_be_scrolled_sideways(self):
        """305 px of columns in a 247 px tree hid the "pt" column with no way to reach it."""
        app = self.make_app()
        self.assertTrue(str(app.tree_styles.cget("xscrollcommand")),
                        "the style list needs a horizontal scrollbar")
        total = sum(int(app.tree_styles.column(column, "width"))
                    for column in ("#0", "id", "pt"))
        self.assertLessEqual(total, 250, f"{total} px of columns in a ~250 px tree")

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
        seen = 0
        for section, form in app.forms.items():
            # only the Format blocks live in this sidebar; the Sheet/Output tabs have a
            # pane of their own, so a pane-bound check must not use this one's edges
            pane = (left, right) if section in F.SECTIONS_FORMAT else None
            for key, scale in form.scales.items():
                with self.subTest(key=key, section=section):
                    reset = form.resets[key]
                    self.assertTrue(scale.winfo_ismapped(), f"{key}: no slider on screen")
                    self.assertTrue(reset.winfo_ismapped(), f"{key}: the ↺ button is clipped")
                    self.assertGreater(reset.winfo_width(), 10,
                                       f"{key}: a {reset.winfo_width()} px ↺ button")
                    self.assertGreaterEqual(scale.winfo_width(), 120,
                                            f"{key}: a {scale.winfo_width()} px slider")
                    if pane is not None:
                        self.assertGreaterEqual(scale.winfo_rootx(), pane[0], key)
                        self.assertLessEqual(reset.winfo_rootx() + reset.winfo_width(),
                                             pane[1], f"{key}: the ↺ button runs past the pane")
                seen += 1
            for key, swatch in form.swatches.items():
                with self.subTest(key=key, section=section):
                    self.assertTrue(swatch.winfo_ismapped(), f"{key}: no swatch on screen")
                    if pane is not None:
                        self.assertLessEqual(swatch.winfo_rootx() + swatch.winfo_width(),
                                             pane[1], f"{key}: the swatch runs past the pane")
        self.assertGreater(seen, 25, "the sliders should be on every element block")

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
