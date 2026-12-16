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
from mdprint.desktop_state import Finished, revision
from mdprint.preset_scope import compose, entries, project
from mdprint.styles import get_style
from mdprint.typesetting import local_resource_stamps, render_key, render_raw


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
    def test_style_file_edits_refresh_the_loaded_style_and_job_revision(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "draft.css"
            path.write_text(":root { --mdp-body-size: 4pt; }")
            job = presets.default_job()
            job.css.style_dir, job.css.style_id = folder, "draft"
            old_revision = revision(job)
            self.assertEqual(get_style("draft", folder).var("--mdp-body-size"), "4pt")
            path.write_text(":root { --mdp-body-size: 12pt; }")
            self.assertNotEqual(revision(job), old_revision)
            self.assertEqual(get_style("draft", folder).var("--mdp-body-size"), "12pt")

    def test_linked_font_in_an_imported_stylesheet_invalidates_the_proof(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sheet, font, pdf = (root / name for name in ("extra.css", "local.woff", "proof.pdf"))
            sheet.write_text("@font-face { src: url(local.woff) }")
            font.write_bytes(b"font version 1")
            pdf.write_bytes(b"printed content")
            result = pipeline.BuildResult(str(root / "source.md"), "pages", "", "", str(pdf),
                                          dependency_stamps=local_resource_stamps(
                                              '@import "extra.css";', root.as_uri() + "/"))
            proof = Finished.capture(result)
            self.assertTrue(proof.files_current())
            font.write_bytes(b"font version 2 longer")
            self.assertFalse(proof.files_current())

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
