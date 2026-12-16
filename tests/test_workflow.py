"""Cross-layer checks for the desktop workflow and the two preset scopes."""
import contextlib
import io
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from mdprint import pipeline, presets, printout, render
from mdprint.cli import build_parser, job_from_args
from mdprint.gui.workflow import revision
from mdprint.preset_scope import compose, entries, project
from mdprint.typesetting import render_key, render_raw
from tests.test_gui import GuiTestCase
from tests.test_preview_tools import built_result, text_pdf


class ScopeTests(unittest.TestCase):
    def test_scopes_commute_and_neither_controls_files(self):
        base = presets.default_job()
        base.css.font_dir = "/my/fonts"
        base.renderer = "weasyprint"
        base.name_suffix = "personal"
        base.sheet.reader_pdf = False
        base.combine = True
        source = presets.default_job()
        source.content.columns = 4
        source.sheet.paper = "A5"
        source.sheet.running_head = "{title}"
        left = dict(entries(project(source, "output")))
        right = dict(entries(project(source, "format")))
        self.assertFalse(left.keys() & right.keys())
        self.assertIn("sheet.running_head", right)
        self.assertIn("sheet.paper", left)
        for key in ("css.font_dir", "sheet.reader_pdf", "renderer", "name_suffix", "combine"):
            self.assertNotIn(key, left | right)
        def pair(a, b):
            return compose(compose(base, source, a)[0], source, b)[0]
        job = pair("output", "format")
        self.assertEqual(job, pair("format", "output"))
        self.assertEqual(job.sheet.running_head, "{title}")
        self.assertEqual(job.sheet.paper, "A5")
        self.assertEqual(job.content.columns, 4)
        self.assertEqual(job.renderer, "weasyprint")
        self.assertTrue(job.combine)

    def test_mixed_entry_survives_read_and_independent_save(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "presets.json"
            original = {"mode": "nup", "sheet": {"paper": "A5", "running_head": "chapter"},
                        "content": {"columns": 5}, "renderer": "chromium"}
            path.write_text(json.dumps({"presets": {"old": original}}))
            before = path.read_bytes()
            with patch.dict(os.environ, MDPRINT_PRESETS=str(path)):
                job = presets.default_job()
                layout = presets.apply_to_job(job, presets.all_presets("output")["old"])
                style = presets.apply_to_job(job, presets.all_presets("format")["old"])
                self.assertEqual((layout.sheet.paper, layout.content.columns), ("A5", 4))
                self.assertEqual((style.sheet.paper, style.content.columns), ("A4", 5))
                self.assertEqual(style.sheet.running_head, "chapter")
                self.assertEqual(style.content.body_size_pt, job.content.body_size_pt)
                self.assertEqual(layout.renderer, "auto")
                self.assertEqual(path.read_bytes(), before)
                presets.save_preset("new", layout, "output")
                self.assertEqual(json.loads(path.read_text())["presets"]["old"], original)

    def test_legacy_imposition_with_headers_exposes_the_style_values(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "presets.json"
            original = {"kind": "output", "mode": "nup",
                        "sheet": {"paper": "A5", "running_head": "{title}"}}
            path.write_text(json.dumps({"version": 2, "presets": {"old": original}}))
            with patch.dict(os.environ, MDPRINT_PRESETS=str(path)):
                base = presets.default_job()
                style = presets.all_presets("format")["old"]
                applied = presets.apply_to_job(base, style)
                self.assertEqual(applied.content, base.content)
                self.assertEqual(applied.sheet.paper, base.sheet.paper)
                self.assertEqual(applied.sheet.running_head, "{title}")
                presets.save_preset("new", base, "output")
                self.assertEqual(json.loads(path.read_text())["presets"]["old"], original)

    def test_cli_groups_override_saved_job_then_explicit_flags_win(self):
        parser = build_parser()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "saved.json"
            job = presets.default_job()
            job.combine = True
            job.save(path)
            args = parser.parse_args(["plan", "--job", str(path), "--imposition", "a7-booklet-a4",
                                      "--format-preset", "a4-3column", "--single-sided",
                                      "--columns", "0", "--renderer", "weasyprint"])
            result = job_from_args(args)
            self.assertEqual((result.mode, result.content.body_size_pt), ("booklet", 6.0))
            self.assertEqual(result.content.columns, 0)
            self.assertTrue(result.combine)
            self.assertFalse(result.sheet.duplex)
            self.assertEqual(result.renderer, "weasyprint")
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                parser.parse_args(["plan", "--preset", "a4-1sheet"])
            with self.assertRaises(SystemExit):
                job_from_args(parser.parse_args(["plan", "--imposition", "a4-2column"]))


class RenderTests(unittest.TestCase):
    def test_concurrent_requests_use_one_render_and_independent_pdf_copies(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            html = str(root)
            key = render_key(html, root / "x.md", "weasyprint")
            def fake(src, dst, renderer):
                dst.write_bytes(b"raw")
                return {"engine": "test"}
            def request(i):
                return render_raw(html, key, "weasyprint", root / f"{i}.html", root / f"{i}.pdf")
            with patch.object(render, "render_html_to_pdf", side_effect=fake) as run:
                with ThreadPoolExecutor(2) as pool:
                    self.assertEqual(list(pool.map(request, [1, 2])), ["test", "test"])
                (root / "1.pdf").write_bytes(b"trimmed")
                request(3)
                self.assertEqual((root / "3.pdf").read_bytes(), b"raw")
                self.assertEqual(run.call_count, 1)

    def test_assets_and_dynamic_sources_invalidate_reuse(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "x.md"
            html = '<img src="diagram.png">'
            before = render_key(html, source, "weasyprint")
            source.with_name("diagram.png").write_bytes(b"different")
            self.assertNotEqual(before, render_key(html, source, "weasyprint"))
            for html in ('<img src="https://example.org/a.png">', '<script>now()</script>'):
                self.assertNotEqual(render_key(html, source, "weasyprint"),
                                    render_key(html, source, "weasyprint"))

    def test_truncated_preview_cannot_replace_complete_combined_build(self):
        try:
            import weasyprint  # noqa: F401
        except ImportError:
            self.skipTest("requires WeasyPrint")
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, MDPRINT_CACHE=folder):
            root = Path(folder)
            job = presets.default_job()
            job.combine = True
            job.renderer = "weasyprint"
            for name in ("first", "second"):
                path = root / f"{name}.md"
                path.write_text(f"# {name}\n\nText of the {name} chapter.")
                job.inputs.append(str(path))
            first = job.inputs[0]
            with patch.object(render, "render_html_to_pdf", wraps=render.render_html_to_pdf) as run:
                pipeline.render_first_sheet(job, first, char_limit=10)
                count, _ = pipeline.count_logical_pages(job, first)
                result, = pipeline.build_job(job)
                self.assertEqual(run.call_count, 2)
            self.assertEqual(count, 2)
            self.assertEqual(result.logical_pages, count)
            self.assertTrue(Path(result.print_pdf).is_file())
            self.assertEqual(Path(result.print_pdf).parent, root)


class DesktopTests(GuiTestCase):
    def test_pins_comparison_and_explanation_share_the_applied_group(self):
        app = self.make_app()
        app.set_lock("content.columns")
        app._choose_preset("format", "a4-3column")
        changes = {c.key: c for c in app._update_comparison()}
        self.assertTrue(changes["content.columns"].pinned)
        self.assertIn("1 pinned", app.label_preset.cget("text"))
        self.assertEqual(app.job.content.columns, 4)
        app.preset_apply()
        self.assertEqual(app.job.content.columns, 4)
        app.set_lock("content.columns", False)
        app.preset_apply()
        app.preset_apply("a7-booklet-a4")
        with patch("tkinter.messagebox.showinfo") as info:
            app.explain_setting("content.columns")
            self.assertIn("preset a4-3column", info.call_args.args[1])
            self.assertIn("Value in force   3", info.call_args.args[1])

    def test_invalid_length_holds_the_preview_and_blocks_the_build(self):
        app = self.make_app()
        path = text_pdf(Path(self._preset_dir.name) / "ready.pdf", ["one"])
        app.preview.set_sources(path)
        key = "sheet.gap_mm"
        form = app.forms["Sheet"]
        form.vars[key].set("12xx")
        with patch.object(app, "_build_worker") as worker:
            app.action_build()
            worker.assert_not_called()
        self.assertIn("mm", form.errors[key])
        self.assertEqual(app.preview.print_pdf, path)
        form.vars[key].set("0.3cm")
        self.assertFalse(form.errors)
        self.assertEqual(app._collect().sheet.gap_mm, 3)

    def test_late_draft_and_build_cannot_replace_newer_edits_or_trigger_print(self):
        app = self.make_app(auto=True)
        app.workflow.drafting = app.workflow.building = revision(app._collect())
        app.workflow.print_after = True
        app.forms["Sheet"].vars["sheet.paper"].set("A5")
        with patch.object(app.preview, "set_sources") as load, patch.object(app, "action_print_preview") as send:
            app._auto_preview_done("older.pdf", 0.1)
            app._build_done([built_result(Path("older.pdf"))], [])
            load.assert_not_called()
            send.assert_not_called()
        self.assertFalse(app.workflow.print_after)
        self.assertFalse(app.workflow.current(app.job))

    def test_changed_source_requires_rebuild_and_cancel_sends_nothing(self):
        root = Path(self._preset_dir.name)
        source = root / "chapter.md"
        source.write_text("first")
        app = self.make_app([str(source)])
        result = built_result(text_pdf(root / "book.pdf", ["one"]))
        app._build_done([result], [])
        self.assertTrue(app.workflow.current(app.job))
        source.write_text("revised")
        app.workflow.ticks = 9
        app._watch_sources()
        self.assertIn("Out of date", app.var_freshness.get())
        with patch("tkinter.messagebox.askyesno", return_value=True), \
                patch.object(app, "action_build") as build, \
                patch("mdprint.gui.printing.PrintDialog") as dialog, \
                patch.object(printout, "print_job_results") as send:
            app.action_print_preview()
            build.assert_called_once()
            dialog.assert_not_called()
            dialog.return_value.result = None
            app._build_done([result], [])
            dialog.assert_called_once()
            send.assert_not_called()
            dialog.return_value.result = ("Desk", 3)
            app.action_print_preview()
            send.assert_called_once_with(app.job, [result], printer="Desk", copies=3)

    def test_confirmed_pdf_cannot_be_replaced_during_dialog(self):
        root = Path(self._preset_dir.name)
        app = self.make_app()
        original = built_result(text_pdf(root / "original.pdf", ["before"]))
        replacement = built_result(text_pdf(root / "replacement.pdf", ["after"]))
        app._build_done([original], [])

        def rebuild_during_confirmation(*args):
            app._build_done([replacement], [])
            return type("Response", (), {"result": (None, 1)})()

        with patch("mdprint.gui.printing.PrintDialog", side_effect=rebuild_during_confirmation), \
                patch.object(printout, "print_job_results") as send:
            app.action_print_preview()
        send.assert_not_called()
        self.assertIn("Print target changed", app.var_status.get())
