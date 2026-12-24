"""Dependency-aware watch: assets, CSS imports, missing files, output ignore and CLI loop."""
from __future__ import annotations

import contextlib
import io
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from mdprint import cli, cli_commands, presets, watch
from mdprint.desktop_state import revision


class DependencyDiscoveryTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.md = self.dir / "doc.md"
        self.md.write_text("# Doc\n\n![img](assets/pic.png)\n\n[ch](chapter.md)\n",
                           encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def _job(self):
        job = presets.default_job()
        job.inputs = [str(self.md)]
        return job

    def test_markdown_assets_and_links_include_missing_files(self):
        deps = watch.dependencies(self._job())
        paths = {entry.path.name: entry.kind for entry in deps}
        self.assertIn("doc.md", paths)
        self.assertIn("pic.png", paths)
        self.assertEqual(paths["pic.png"], "asset")
        self.assertIn("chapter.md", paths)
        self.assertIn("chapter.md", {e.path.name: e.kind for e in deps})
        before = watch.snapshot(deps)
        asset = self.dir / "assets" / "pic.png"
        asset.parent.mkdir(parents=True)
        asset.write_bytes(b"\x89PNG\r\n\x1a\n")
        after_deps = watch.dependencies(self._job())
        after = watch.snapshot(after_deps)
        reasons = watch.changes(before, after, after_deps)
        self.assertTrue(any("pic.png" in line and "appeared" in line for line in reasons), reasons)

    def test_observed_embed_and_vault_folder(self):
        (self.dir / "vault").mkdir()
        note = self.dir / "vault" / "Note.md"
        note.write_text("vault note", encoding="utf-8")
        self.md.write_text("# Doc\n\n![[Note]]\n", encoding="utf-8")
        job = self._job()
        job.content.vault_dir = str(self.dir / "vault")
        deps = watch.dependencies(job)
        names = {entry.path.name for entry in deps}
        self.assertIn("Note.md", names)
        self.assertIn("vault", {entry.path.name for entry in deps})

    def test_css_imports_are_recursive_and_keep_missing_targets(self):
        css = self.dir / "main.css"
        sub = self.dir / "sub"
        sub.mkdir()
        nested = sub / "nested.css"
        missing = sub / "missing.css"
        nested.write_text('@import "missing.css";\n', encoding="utf-8")
        css.write_text('@import url("sub/nested.css");\n', encoding="utf-8")
        deps = watch.css_import_dependencies(css)
        names = {entry.path.name: entry for entry in deps}
        self.assertIn("main.css", names)
        self.assertIn("nested.css", names)
        self.assertIn("missing.css", names)
        before = watch.snapshot(deps)
        missing.write_text("/* created later */", encoding="utf-8")
        after_deps = watch.css_import_dependencies(css)
        reasons = watch.changes(before, watch.snapshot(after_deps), after_deps)
        self.assertTrue(any("missing.css" in line and "appeared" in line for line in reasons))
        job = self._job()
        job.css.extra_css_file = str(css)
        job_deps = watch.dependencies(job)
        self.assertIn("missing.css", {entry.path.name for entry in job_deps})

    def test_output_folder_and_bundle_are_ignored(self):
        out = self.dir / "out"
        out.mkdir()
        (out / "doc.pdf").write_bytes(b"%PDF-1.4")
        bundle = self.dir / "bundle.zip"
        bundle.write_bytes(b"zip")
        job = self._job()
        deps = watch.dependencies(job, out_dir=out, ignore_paths=[bundle])
        paths = {entry.path for entry in deps}
        self.assertNotIn((out / "doc.pdf").resolve(), paths)
        self.assertNotIn(out.resolve(), paths)
        self.assertNotIn(bundle.resolve(), paths)
        self.assertIn(self.md.resolve(), paths)

    def test_changes_explain_changed_missing_and_initial(self):
        entries = watch.dependencies(self._job())
        self.assertEqual(watch.changes(None, watch.snapshot(entries), entries), ["initial state"])
        before = watch.snapshot(entries)
        self.md.write_text("# Doc changed\n", encoding="utf-8")
        reasons = watch.changes(before, watch.snapshot(entries), entries)
        self.assertTrue(any("doc.md" in line and "changed" in line for line in reasons))
        self.md.unlink()
        reasons = watch.changes(before, watch.snapshot(entries), entries)
        self.assertTrue(any("doc.md" in line and "missing" in line for line in reasons))

    def test_desktop_revision_tracks_local_assets(self):
        job = self._job()
        before = revision(job)
        asset = self.dir / "assets" / "pic.png"
        asset.parent.mkdir()
        asset.write_bytes(b"png")
        self.assertNotEqual(revision(job), before)


class WatchDependencyLoopTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.md = self.dir / "doc.md"
        self.md.write_text("# Doc\n\n![pic](pic.png)\n", encoding="utf-8")
        self.calls: list[int] = []
        self.first_attempt = threading.Event()
        self._real_build = cli_commands.cmd_build
        cli_commands.cmd_build = self._fake_build

    def tearDown(self):
        cli_commands.cmd_build = self._real_build
        self._tmp.cleanup()

    def _fake_build(self, args) -> int:
        self.calls.append(len(self.calls) + 1)
        return 0

    def test_missing_asset_appearing_triggers_rebuild_and_logs_trigger(self):
        def create_asset():
            self.first_attempt.wait()
            (self.dir / "pic.png").write_bytes(b"png")

        args = cli.build_parser().parse_args([
            "watch", str(self.md), "--out", str(self.dir / "out"),
            "--interval", "0.2", "--settle", "0", "--iterations", "2"])
        buffer = io.StringIO()
        original = cli_commands.cmd_build

        def mark(args):
            try:
                return original(args)
            finally:
                self.first_attempt.set()

        worker = threading.Thread(target=create_asset)
        worker.start()
        try:
            with patch.object(cli_commands, "cmd_build", mark), \
                    contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                code = cli.cmd_watch(args)
        finally:
            worker.join()
        out = buffer.getvalue()
        self.assertEqual(code, 0)
        self.assertEqual(len(self.calls), 2)
        self.assertIn("pic.png (asset) appeared", out)
        self.assertIn("initial state", out)

    def test_output_changes_do_not_rebuild(self):
        def write_output():
            self.first_attempt.wait()
            out = self.dir / "out"
            out.mkdir(exist_ok=True)
            (out / "doc.pdf").write_bytes(b"%PDF-1.4")
            self.md.write_text("# Doc\n\n![pic](pic.png)\n\nchanged\n", encoding="utf-8")

        args = cli.build_parser().parse_args([
            "watch", str(self.md), "--out", str(self.dir / "out"),
            "--interval", "0.2", "--settle", "0", "--iterations", "2"])
        buffer = io.StringIO()
        original = cli_commands.cmd_build

        def mark(args):
            try:
                return original(args)
            finally:
                self.first_attempt.set()

        worker = threading.Thread(target=write_output)
        worker.start()
        try:
            with patch.object(cli_commands, "cmd_build", mark), \
                    contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                code = cli.cmd_watch(args)
        finally:
            worker.join()
        out = buffer.getvalue()
        self.assertEqual(code, 0)
        self.assertEqual(len(self.calls), 2)
        self.assertNotIn("doc.pdf", out)


if __name__ == "__main__":
    unittest.main()
