"""Headless TUI tests using Textual's test pilot (no real terminal needed)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mdprint import render
from mdprint.tui import fields as F
from mdprint.tui.app import MdprintApp, _wid

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SAMPLE = FIXTURES / "sample.md"


def have_renderer() -> bool:
    if render.find_browser() is not None:
        return True
    try:
        import weasyprint  # noqa: F401
        return True
    except Exception:
        return False


class TestFields(unittest.TestCase):
    def test_every_field_round_trips(self):
        from mdprint.spec import Job
        job = Job()
        for field in F.FIELDS:
            value = F.get_value(job, field.key)
            F.set_value(job, field.key, value)
        job2 = F.get_value(job, "content.columns")
        self.assertEqual(job2, job.content.columns)

    def test_set_typed_values(self):
        from mdprint.spec import Job
        job = Job()
        F.set_value(job, "content.columns", "4")
        self.assertEqual(job.content.columns, 4)
        F.set_value(job, "content.leading", "1,25")
        self.assertAlmostEqual(job.content.leading, 1.25)
        F.set_value(job, "sheet.duplex", False)
        self.assertFalse(job.sheet.duplex)
        F.set_value(job, "content.margin_mm", "12")
        self.assertEqual(job.content.margins_mm, [12.0] * 4)
        F.set_value(job, "content.margins_explicit", "10,8,12,6")
        self.assertEqual(job.content.margins_mm, [10.0, 8.0, 12.0, 6.0])
        F.set_value(job, "content.margins_explicit", "")
        self.assertEqual(job.content.margins_mm, [10.0] * 4)
        F.set_value(job, "content.scale_mode", "keine")
        self.assertFalse(job.content.auto_scale)
        F.set_value(job, "content.scale_mode", "manuell")
        self.assertEqual(job.content.scale_override, 1.0)
        F.set_value(job, "sheet.pages_per_sheet", "16")
        self.assertEqual(job.sheet.pages_per_sheet, 16)
        F.set_value(job, "css.extra_css", "h1{color:red}")
        self.assertEqual(job.css.extra_css, "h1{color:red}")

    def test_tabs_cover_all_fields(self):
        for field in F.FIELDS:
            self.assertIn(field.tab, F.TABS, field.key)
        self.assertGreater(len(F.FIELDS), 45)


class TestTui(unittest.IsolatedAsyncioTestCase):
    async def test_app_starts_and_shows_geometry(self):
        app = MdprintApp(inputs=[str(SAMPLE)])
        async with app.run_test(size=(200, 60)) as pilot:
            await pilot.pause()
            text = app.preview_text
            self.assertIn("Logical page", text)
            self.assertIn("Grid", text)
            map_text = app.map_text
            self.assertIn("Sheet 1", map_text)

    async def test_mode_switch_updates_map(self):
        app = MdprintApp(inputs=[str(SAMPLE)])
        async with app.run_test(size=(200, 60)) as pilot:
            app.query_one("#mode").value = "pages"
            await pilot.pause()
            await pilot.pause()
            self.assertEqual(app.job.mode, "pages")
            self.assertEqual(app.plan.geom.mode, "pages")
            app.query_one("#mode").value = "nup"
            await pilot.pause()
            await pilot.pause()
            self.assertEqual(app.plan.geom.mode, "nup")

    async def test_edit_field_affects_plan(self):
        app = MdprintApp(job_path=None)
        async with app.run_test(size=(200, 60)) as pilot:
            app.query_one("#" + _wid("content.columns")).value = "4"
            app.query_one("#" + _wid("sheet.paper")).value = "A5"
            await pilot.pause()
            await pilot.pause()
            self.assertEqual(app.job.content.columns, 4)
            self.assertEqual(app.job.sheet.paper, "A5")
            self.assertIn("A5", app.preview_text)

    async def test_style_selection_and_filter(self):
        app = MdprintApp()
        async with app.run_test(size=(200, 60)) as pilot:
            await pilot.pause()
            self.assertTrue(app.style_list)
            first = app.style_list[0]
            app.select_style_by_index(0)
            await pilot.pause()
            self.assertEqual(app.job.css.style_id, app._style_ids[0])
            app.query_one("#style-filter").value = first.family or first.id
            await pilot.pause()
            self.assertGreaterEqual(len(app._style_ids), 1)

    async def test_preset_apply(self):
        app = MdprintApp()
        async with app.run_test(size=(200, 60)) as pilot:
            app._apply_preset("zine-a4")
            await pilot.pause()
            self.assertEqual(app.job.mode, "zine")
            app._apply_preset("nup-4-handout")
            await pilot.pause()
            self.assertEqual(app.job.mode, "nup")
            self.assertFalse(app.job.sheet.duplex)

    async def test_variable_table_populated(self):
        app = MdprintApp()
        async with app.run_test(size=(200, 60)) as pilot:
            await pilot.pause()
            from textual.widgets import TabbedContent
            table = app.query_one("#vars")
            # the (large) table is only built while its tab is visible …
            self.assertEqual(table.row_count, 0)
            app.query_one(TabbedContent).active = "tab-variablen"
            await pilot.pause()
            app._refresh_vars(force=True)
            await pilot.pause()
            self.assertGreater(app.query_one("#vars").row_count, 20)

    async def test_save_and_load_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = MdprintApp(inputs=[str(SAMPLE)])
            async with app.run_test(size=(200, 60)) as pilot:
                app.query_one("#" + _wid("output_dir")).value = tmp
                app.query_one("#" + _wid("content.columns")).value = "3"
                app.query_one("#" + _wid("sheet.paper")).value = "A4"
                await pilot.pause()
                app.action_save_job()
                await pilot.pause()
                job_file = next(Path(tmp).glob("mdprint-*.job.json"))
                self.assertTrue(job_file.is_file())
                app.query_one("#" + _wid("content.columns")).value = "1"
                await pilot.pause()
                app.query_one("#scan-dir").value = str(job_file)
                app.action_load_job()
                await pilot.pause()
                self.assertEqual(app.job.content.columns, 3)

    async def test_show_css_writes_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = MdprintApp()
            async with app.run_test(size=(200, 60)) as pilot:
                app.query_one("#" + _wid("output_dir")).value = tmp
                app.query_one("#" + _wid("css.extra_css")).text = "h1 { color: teal; }"
                await pilot.pause()
                app.action_show_css()
                await pilot.pause()
                css = (Path(tmp) / "mdprint-preview.css").read_text("utf-8")
                self.assertIn("color: teal", css)
                self.assertEqual(css.count("@page"), 1)

    @unittest.skipUnless(have_renderer(), "no Chromium/Edge or WeasyPrint")
    async def test_build_from_ui(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = MdprintApp(inputs=[str(SAMPLE)])
            async with app.run_test(size=(200, 60)) as pilot:
                app.query_one("#" + _wid("output_dir")).value = tmp
                app.query_one("#" + _wid("css.style_dir")).value = str(FIXTURES / "styles")
                app.query_one("#" + _wid("css.style_id")).value = "t-plain"
                app.query_one("#mode").value = "pages"
                await pilot.pause()
                # run the pipeline synchronously (the worker needs a real event loop)
                from mdprint import pipeline
                app._collect()
                self.assertEqual(app.job.output_dir, tmp)
                self.assertEqual(app.job.css.style_id, "t-plain")
                result = pipeline.build_file(app.job, str(SAMPLE))
                self.assertTrue(Path(result.print_pdf).is_file())
                app.last_results = [result]
                app.action_open_pdf()
                await pilot.pause()

    async def test_invalid_input_does_not_crash(self):
        app = MdprintApp()
        async with app.run_test(size=(200, 60)) as pilot:
            app.query_one("#md-path").value = "C:/definitely/missing/file.md"
            app._add_file()
            await pilot.pause()
            self.assertEqual(app.job.inputs, [])


if __name__ == "__main__":
    unittest.main()
