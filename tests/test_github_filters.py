"""GitHub import filters: core matching, cache isolation, CLI and Qt dialog."""
from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mdprint import github_import as gh
from mdprint.cli import main


def run_cli(*argv: str) -> tuple[int, str]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = main(list(argv))
    return code, buffer.getvalue()


class FilterMatchingTest(unittest.TestCase):
    paths = [
        "README.md", "docs/a.md", "docs/b.markdown", "docs/deep/c.md", "docs/notes.txt",
        "node_modules/pkg/README.md", "vendor/x.md", "src/code.py", "img.png",
        "docs/guide.rst", "other/z.mkd",
    ]

    def test_include_scope_recursion_excludes_and_counts(self):
        outcome = gh.filter_paths(self.paths, include="docs/*", subdir="docs",
                                  recursive=False, exclude=gh.DEFAULT_EXCLUDES)
        self.assertEqual(outcome.paths, ["docs/a.md", "docs/b.markdown"])
        self.assertEqual((outcome.total, outcome.matched, outcome.excluded, outcome.markdown),
                         (len(self.paths), 2, len(self.paths) - 2, 2))
        nested = gh.filter_paths(self.paths, subdir="docs", recursive=True)
        self.assertEqual(nested.paths, ["docs/a.md", "docs/b.markdown", "docs/deep/c.md"])
        self.assertTrue(all("node_modules" not in p for p in gh.filter_paths(self.paths).paths))
        self.assertNotIn("vendor/x.md", gh.filter_paths(self.paths).paths)
        self.assertIn("vendor/x.md", gh.filter_paths(self.paths, exclude="").paths)

    def test_markdown_only_toggle_includes_text_not_images(self):
        filtered = gh.filter_paths(self.paths, markdown_only=False, subdir="docs")
        self.assertIn("docs/notes.txt", filtered.paths)
        self.assertIn("docs/guide.rst", filtered.paths)
        self.assertNotIn("img.png", filtered.paths)
        only_md = gh.filter_paths(self.paths, markdown_only=True, subdir="docs")
        self.assertNotIn("docs/notes.txt", only_md.paths)

    def test_size_sort_paths_and_custom_exclude_globs(self):
        sizes = {"docs/a.md": 100, "docs/b.markdown": 5000, "docs/deep/c.md": 2000}
        maxed = gh.filter_paths(self.paths, subdir="docs", max_size_kb=3, sizes=sizes)
        self.assertEqual(maxed.paths, ["docs/a.md", "docs/deep/c.md"])
        mined = gh.filter_paths(self.paths, subdir="docs", min_size_kb=1, sizes=sizes)
        self.assertEqual(mined.paths, ["docs/b.markdown", "docs/deep/c.md"])
        by_name = gh.filter_paths(["docs/z.md", "docs/a.md", "root/b.md"], sort="name")
        self.assertEqual([Path(p).name for p in by_name.paths], ["a.md", "b.md", "z.md"])
        by_size = gh.filter_paths(["docs/z.md", "docs/a.md"], sort="size", sizes={"docs/z.md": 9})
        self.assertEqual(by_size.paths, ["docs/a.md", "docs/z.md"])
        desc = gh.filter_paths(["docs/z.md", "docs/a.md"], sort="size_desc",
                               sizes={"docs/z.md": 9})
        self.assertEqual(desc.paths, ["docs/z.md", "docs/a.md"])
        custom = gh.filter_paths(self.paths, exclude="docs/deep/, *.markdown")
        self.assertNotIn("docs/deep/c.md", custom.paths)
        self.assertNotIn("docs/b.markdown", custom.paths)
        cleared = gh.filter_paths(["vendor/x.md", "node_modules/a.md"], exclude="")
        self.assertEqual(len(cleared.paths), 2)

    def test_filter_spec_round_trip_digest_and_parsers(self):
        spec = gh.GitHubFilter.from_dict({"include": " docs ", "subdir": "/docs/",
                                          "recursive": False, "markdown_only": False,
                                          "exclude": "one, two;three", "max_size_kb": "12.5",
                                          "min_size_kb": 0, "sort": "name"})
        self.assertEqual(spec.include, "docs")
        self.assertEqual(spec.subdir, "docs")
        self.assertEqual(spec.exclude, ("one", "two", "three"))
        self.assertEqual(spec.max_size_kb, 12.5)
        self.assertFalse(spec.is_default())
        self.assertEqual(gh.GitHubFilter.from_dict(spec.to_dict()), spec)
        self.assertEqual(len(spec.digest), 64)
        self.assertTrue(gh.GitHubFilter().is_default())
        self.assertEqual(gh.parse_exclude_patterns(None), gh.DEFAULT_EXCLUDES)
        self.assertEqual(gh.parse_include_terms(["a", "", "b c"]), ("a", "b c"))
        self.assertEqual(gh.GitHubFilter.from_dict({"sort": "bogus"}).sort, "path")

    def test_select_markdown_filtered_modes(self):
        selected, readme = gh.select_markdown(self.paths, "all", "docs", include="*.md",
                                              recursive=False,
                                              exclude=())
        self.assertEqual(readme, "README.md")
        self.assertEqual(selected, ["docs/a.md"])
        selected, readme = gh.select_markdown(["README.md", "docs/a.md"], "readme",
                                              include="README*")
        self.assertEqual((selected, readme), (["README.md"], "README.md"))
        with self.assertRaises(gh.GitHubError):
            gh.select_markdown(["docs/a.md"], "readme", "docs")
        with self.assertRaises(gh.GitHubError):
            gh.select_markdown(["README.md"], "all", include="nothing-matches")


    def test_only_restricts_download_to_selected_paths(self):
        tree = ["README.md", "docs/a.md", "docs/b.md"]
        files = {"README.md": b"# Home\n", "docs/a.md": b"# A\n" * 20,
                 "docs/b.md": b"# B\n" * 20}
        with tempfile.TemporaryDirectory() as tmp:
            opener, state = _tree_opener(tree, files)
            result = gh.fetch_repository(
                "octo/docs", "all", destination=Path(tmp) / "sel",
                opener=opener, only=["docs/a.md"])
            self.assertEqual(result["paths"], ["docs/a.md"])
            self.assertIn("docs/a.md", state["raw"])
            self.assertNotIn("docs/b.md", state["raw"])
            self.assertNotIn("README.md", state["raw"])

    def test_preview_blob_reports_bytes_words_and_snippet(self):
        def opener(_url):
            return b"# Title\nSome words here.  More of them."
        summary = gh.preview_blob("octo", "docs", "main", "docs/a.md", opener=opener)
        self.assertEqual(summary["bytes"], len(b"# Title\nSome words here.  More of them."))
        self.assertGreater(summary["words"], 1)
        self.assertEqual(summary["path"], "docs/a.md")
        self.assertIn("Title", summary["snippet"])


def _tree_opener(tree, files, sizes=None, sha="deadbeef12345678"):
    state = {"raw": []}

    def opener(url):
        if "/git/trees/" in url:
            items = []
            for path in tree:
                item = {"path": path, "type": "blob"}
                if sizes and path in sizes:
                    item["size"] = sizes[path]
                items.append(item)
            return json.dumps({"sha": sha, "tree": items + [{"path": "docs", "type": "tree"}]}).encode()
        if url.startswith(gh.API_ROOT + "/repos/"):
            return json.dumps({"full_name": "octo/docs", "description": "",
                               "default_branch": "main",
                               "html_url": "https://github.com/octo/docs"}).encode()
        prefix = f"{gh.RAW_ROOT}/octo/docs/"
        if url.startswith(prefix):
            _branch, _, path = url[len(prefix):].partition("/")
            path = gh.urllib.parse.unquote(path)
            state["raw"].append(path)
            return files.get(path, b"# Doc\n")
        raise AssertionError(url)
    return opener, state


class GitHubFilterCacheTest(unittest.TestCase):
    def test_fetch_repository_applies_filters_and_isolates_cache(self):
        tree = ["README.md", "docs/a.md", "docs/big.md", "docs/deep/c.md",
                "node_modules/x/README.md", "docs/notes.txt"]
        files = {"README.md": b"# Home\n", "docs/a.md": b"# A\n",
                 "docs/big.md": b"# Big\n" * 1000, "docs/deep/c.md": b"# C\n",
                 "docs/notes.txt": b"notes\n"}
        sizes = {"docs/a.md": 100, "docs/big.md": 9000, "docs/deep/c.md": 200,
                 "README.md": 50, "docs/notes.txt": 20}
        with tempfile.TemporaryDirectory() as tmp:
            opener, state = _tree_opener(tree, files, sizes)
            result = gh.fetch_repository(
                "octo/docs", "all", destination=Path(tmp) / "repo", opener=opener,
                include="docs", max_size_kb=1, recursive=True, exclude=gh.DEFAULT_EXCLUDES)
            self.assertEqual(result["paths"], ["docs/a.md", "docs/deep/c.md"])
            self.assertFalse(result["cached"])
            self.assertEqual(result["filter"]["include"], "docs")
            self.assertEqual(result["counts"]["matched"], 2)
            self.assertEqual(result["counts"]["total"], len(tree))
            self.assertNotIn("node_modules/x/README.md", state["raw"])
            self.assertEqual(sorted(state["raw"]), ["docs/a.md", "docs/deep/c.md"])
            # Same filter reuses explicit destination; different filter does not.
            cached = gh.fetch_repository(
                "octo/docs", "all", destination=Path(tmp) / "repo",
                opener=lambda _url: (_ for _ in ()).throw(AssertionError("network")),
                include="docs", max_size_kb=1, exclude=gh.DEFAULT_EXCLUDES)
            self.assertTrue(cached["cached"])
            opener2, state2 = _tree_opener(tree, files, sizes)
            changed = gh.fetch_repository(
                "octo/docs", "all", destination=Path(tmp) / "repo", opener=opener2,
                include="docs/a*", exclude=gh.DEFAULT_EXCLUDES)
            self.assertFalse(changed["cached"])
            self.assertEqual(changed["paths"], ["docs/a.md"])
            self.assertGreaterEqual(len(state2["raw"]), 1)

    def test_default_cache_filter_suffix_keeps_entries_separate(self):
        tree = ["README.md", "docs/a.md"]
        files = {"README.md": b"# Home\n", "docs/a.md": b"# A\n"}
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"MDPRINT_CACHE": tmp}):
                opener, _state = _tree_opener(tree, files)
                plain = gh.fetch_repository("octo/docs", "all", opener=opener)
                opener2, _state2 = _tree_opener(tree, files)
                filtered = gh.fetch_repository("octo/docs", "all", opener=opener2,
                                               include="docs")
                self.assertNotEqual(plain["root"], filtered["root"])
                self.assertIn("-f", Path(filtered["root"]).name)
                self.assertEqual(filtered["paths"], ["docs/a.md"])
                def opener3(_url):
                    raise AssertionError("network")
                again = gh.fetch_repository("octo/docs", "all", opener=opener3,
                                            include="docs")
                self.assertTrue(again["cached"])
                self.assertEqual(again["paths"], ["docs/a.md"])


class GitHubFilterCliTest(unittest.TestCase):
    def test_cli_filter_flags_and_json_output_are_forwarded(self):
        fetched = {"owner": "o", "repo": "r", "branch": "main", "commit": "abcdef1234567890",
                   "root": "/tmp/r", "files": ["/tmp/r/docs/a.md"], "assets": [],
                   "paths": ["docs/a.md"], "readme": "docs/a.md", "mode": "all",
                   "filter": {"include": "docs/a*", "recursive": False},
                   "counts": {"total": 10, "matched": 1, "excluded": 9, "markdown": 1}}
        calls = []

        def fake_fetch(reference, mode="readme", **kwargs):
            calls.append((reference, mode, kwargs))
            return fetched

        with patch.object(gh, "fetch_repository", side_effect=fake_fetch):
            code, out = run_cli(
                "github", "o/r", "--all", "--filter", "docs/a*", "--exclude", "node_modules",
                "--subdir", "docs", "--no-recursive", "--include-text",
                "--max-size-kb", "50", "--min-size-kb", "1", "--sort", "name", "--json")
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertEqual(payload["paths"], ["docs/a.md"])
            kwargs = calls[-1][2]
            self.assertEqual(kwargs["include"], "docs/a*")
            self.assertEqual(kwargs["exclude"], "node_modules")
            self.assertFalse(kwargs["recursive"])
            self.assertFalse(kwargs["markdown_only"])
            self.assertEqual(kwargs["max_size_kb"], 50.0)
            self.assertEqual(kwargs["min_size_kb"], 1.0)
            self.assertEqual(kwargs["sort"], "name")
            self.assertEqual(kwargs["subdir"], "docs")
            code, out = run_cli("github", "o/r", "--all", "--filter", "docs")
            self.assertEqual(code, 0)
            self.assertIn("Filter matched 1 of 10 paths", out)

    def test_cli_filter_errors_return_two(self):
        with patch.object(gh, "fetch_repository", side_effect=gh.GitHubError("no such file")):
            code, out = run_cli("github", "o/r", "--filter", "docs")
            self.assertEqual(code, 2)
            self.assertIn("GitHub import failed: no such file", out)


class GitHubFilterQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_dialog_filter_preview_select_presets_and_persistence(self):
        from PySide6.QtCore import QSettings

        from mdprint.qt_gui.github_import import GitHubDialog

        with tempfile.TemporaryDirectory() as tmp:
            settings = QSettings(str(Path(tmp) / "prefs.ini"), QSettings.Format.IniFormat)
            dialog = GitHubDialog(None, preferences=settings)
            try:
                self.assertEqual(dialog.exclude_edit.text(), ", ".join(gh.DEFAULT_EXCLUDES))
                dialog.include_edit.setText("docs *.md")
                dialog.subdir.setText("docs")
                dialog.recursive.setChecked(False)
                dialog.max_size.setText("2")
                dialog.sort_combo.setCurrentIndex(dialog.sort_combo.findData("name"))
                paths = ["README.md", "docs/a.md", "docs/big.md", "docs/deep/c.md",
                         "node_modules/x.md"]
                sizes = {"docs/a.md": 100, "docs/big.md": 9000, "docs/deep/c.md": 100}
                filtered = dialog.preview_files(paths=paths, sizes=sizes)
                self.assertEqual(filtered, ["docs/a.md"])
                self.assertEqual(dialog.file_list.count(), 1)
                self.assertIn("1 of 5", dialog.status.text())
                self.assertEqual(dialog.select_all_filtered(), ["docs/a.md"])
                dialog.recursive.setChecked(True)
                self.assertEqual(sorted(dialog.preview_files(paths=paths, sizes=sizes)),
                                 ["docs/a.md", "docs/big.md"][:1] + ["docs/deep/c.md"])
                self.assertEqual(dialog.current_filter().max_size_kb, 2.0)
                with patch("mdprint.qt_gui.github_import.QInputDialog.getText",
                           return_value=("Docs only", True)):
                    self.assertEqual(dialog.save_preset(), "Docs only")
                self.assertGreaterEqual(dialog.preset_combo.findData("Docs only"), 0)
                dialog.max_size.setText("")
                dialog.recursive.setChecked(False)
                dialog._save_preferences()
                settings.sync()
            finally:
                dialog.deleteLater()
            reopened = GitHubDialog(None, preferences=settings)
            try:
                self.assertEqual(reopened.include_edit.text(), "docs *.md")
                self.assertFalse(reopened.recursive.isChecked())
                self.assertGreaterEqual(reopened.preset_combo.findData("Docs only"), 0)
                reopened.preset_combo.setCurrentIndex(reopened.preset_combo.findData("Docs only"))
                self.assertEqual(reopened.current_filter().include, "docs *.md")
                reopened.set_filter({"include": "README", "exclude": "", "sort": "path"})
                self.assertEqual(reopened.current_filter().exclude, ())
                reopened.max_size.setText("not-a-number")
                with self.assertRaises(ValueError):
                    reopened.current_filter()
            finally:
                reopened.deleteLater()

    def test_dialog_run_fetch_forwards_filter_and_counts(self):
        from PySide6.QtCore import QSettings, Qt
        from PySide6.QtWidgets import QDialog, QListWidgetItem

        from mdprint.qt_gui.github_import import GitHubDialog

        with tempfile.TemporaryDirectory() as tmp:
            settings = QSettings(str(Path(tmp) / "prefs.ini"), QSettings.Format.IniFormat)
            dialog = GitHubDialog(None, preferences=settings)
            try:
                dialog.input.setText("octo/docs")
                dialog.search()
                dialog.mode.setCurrentIndex(1)
                dialog.include_edit.setText("docs")
                dialog.max_size.setText("25")
                dialog.sort_combo.setCurrentIndex(dialog.sort_combo.findData("name"))
                fetched = {"owner": "octo", "repo": "docs", "branch": "main",
                           "files": ["/tmp/a.md"], "paths": ["docs/a.md"], "assets": [],
                           "counts": {"total": 8, "matched": 1, "excluded": 7, "markdown": 1}}
                # A preview already shown: only the checked row is passed to fetch.
                dialog.preview_paths = ["docs/a.md"]
                dialog._fill_file_list(["docs/a.md"])
                with patch.object(gh, "fetch_repository", return_value=fetched) as fetch:
                    dialog.run_fetch()
                self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
                kwargs = fetch.call_args.kwargs
                self.assertEqual(kwargs["include"], "docs")
                self.assertEqual(kwargs["max_size_kb"], 25.0)
                self.assertEqual(kwargs["sort"], "name")
                self.assertEqual(kwargs["only"], ["docs/a.md"])
                self.assertIn("Filter matched 1 of 8", dialog.status.text())
                self.assertEqual(len(dialog._recent), 1,
                                 "the used filter is remembered as recent")
            finally:
                dialog.deleteLater()

    def test_dialog_recent_filters_persist_and_apply(self):
        from PySide6.QtCore import QSettings

        from mdprint.qt_gui.github_import import GitHubDialog

        with tempfile.TemporaryDirectory() as tmp:
            settings = QSettings(str(Path(tmp) / "prefs.ini"), QSettings.Format.IniFormat)
            dialog = GitHubDialog(None, preferences=settings)
            try:
                self.assertEqual(dialog.recent_combo.count(), 1, "placeholder only")
                dialog.include_edit.setText("docs")
                dialog.subdir.setText("guide")
                dialog._remember_current_filter()
                self.assertEqual(len(dialog._recent), 1)
                dialog._save_preferences()
                settings.sync()
            finally:
                dialog.deleteLater()
            reopened = GitHubDialog(None, preferences=settings)
            try:
                self.assertGreaterEqual(reopened.recent_combo.count(), 2,
                                        "recent filter is listed")
                reopened.recent_combo.setCurrentIndex(1)
                self.assertEqual(reopened.current_filter().include, "docs")
                self.assertEqual(reopened.current_filter().subdir, "guide")
            finally:
                reopened.deleteLater()



class GitHubPreviewUsageTest(unittest.TestCase):
    def test_cli_preview_reports_words_and_snippet(self):
        tree = ["README.md", "docs/a.md", "docs/b.md"]
        sizes = {"README.md": 50, "docs/a.md": 2048, "docs/b.md": 1024}
        summaries = {
            "docs/a.md": {"path": "docs/a.md", "bytes": 2048, "words": 42,
                          "snippet": "A short guide for testing previews."},
            "docs/b.md": {"path": "docs/b.md", "bytes": 1024, "words": 21,
                          "snippet": "Another document."},
        }
        with patch.object(gh, "repository_info",
                          return_value={"default_branch": "main", "full_name": "o/r"}), \
                patch.object(gh, "list_tree_details", return_value=("abc12345", tree, sizes)), \
                patch.object(gh, "preview_blob", side_effect=lambda _o, _r, _b, path: summaries[path]):
            code, out = run_cli("github", "o/r", "--all", "--preview", "--filter", "docs")
            self.assertEqual(code, 0)
            self.assertIn("42 words", out)
            self.assertIn("A short guide for testing previews.", out)
            code, out = run_cli("github", "o/r", "--all", "--preview", "--filter", "docs", "--json")
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertEqual(payload["paths"], ["docs/a.md", "docs/b.md"])
            self.assertEqual(payload["previews"][0]["words"], 42)

    def test_dialog_snippet_preview_fetches_once_per_file(self):
        from PySide6.QtCore import QSettings

        from mdprint.qt_gui.github_import import GitHubDialog

        with tempfile.TemporaryDirectory() as tmp:
            settings = QSettings(str(Path(tmp) / "prefs.ini"), QSettings.Format.IniFormat)
            dialog = GitHubDialog(None, preferences=settings)
            try:
                dialog.set_filter({"include": "docs"})
                dialog._preview_context = ("octo", "docs", "main")
                summary = {"path": "docs/a.md", "bytes": 2048, "words": 9,
                           "snippet": "Preview snippet text."}
                with patch.object(gh, "preview_blob", return_value=summary) as preview:
                    paths = dialog.preview_files(paths=["docs/a.md", "docs/b.md"],
                                                 sizes={"docs/a.md": 2048, "docs/b.md": 10})
                    self.assertEqual(paths, ["docs/a.md", "docs/b.md"])
                self.assertEqual(preview.call_count, 1)
                text = dialog.snippet_view.toPlainText()
                self.assertIn("9 words", text)
                self.assertIn("Preview snippet text.", text)
                with patch.object(gh, "preview_blob", return_value=summary) as preview2:
                    dialog._show_preview_snippet(dialog.file_list.currentItem(), None)
                    self.assertEqual(preview2.call_count, 0)
            finally:
                dialog.deleteLater()

    def test_dialog_fetch_and_build_runs_combined_build(self):
        from PySide6.QtCore import QSettings, Qt
        from PySide6.QtWidgets import QDialog

        from mdprint.qt_gui.github_import import GitHubDialog

        with tempfile.TemporaryDirectory() as tmp:
            settings = QSettings(str(Path(tmp) / "prefs.ini"), QSettings.Format.IniFormat)
            dialog = GitHubDialog(None, preferences=settings)
            try:
                dialog.input.setText("octo/docs")
                dialog.search()
                dialog.mode.setCurrentIndex(1)
                dialog.set_filter({"include": "docs", "exclude": "", "sort": "path"})
                fetched = {"owner": "octo", "repo": "docs", "branch": "main",
                           "files": ["/tmp/a.md"], "paths": ["docs/a.md"], "assets": [],
                           "counts": {"total": 3, "matched": 2, "excluded": 1, "markdown": 2}}

                class FakeResult:
                    print_pdf = "/tmp/out.pdf"
                    source = "/tmp/a.md"
                    warnings = []

                    def summary(self):
                        return "1 page"

                with patch.object(gh, "fetch_repository", return_value=fetched) as fetch, \
                     patch.object(gh, "build_fetched_job",
                                  return_value=(object(), [FakeResult()])):
                    dialog.build_results = []
                    dialog.run_fetch(build_after=True)
                self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
                kwargs = fetch.call_args.kwargs
                self.assertEqual(kwargs["include"], "docs")
                self.assertEqual(len(dialog.build_results), 1)
                self.assertTrue(dialog.build_results[0].print_pdf.endswith(".pdf"))
                self.assertIn("Built 1 PDF", dialog.status.text())
            finally:
                dialog.deleteLater()

    def test_build_fetched_job_uses_shared_core_and_injected_handler(self):
        fetched = {"owner": "o", "repo": "r", "branch": "main", "files": ["/tmp/a.md"],
                   "assets": [], "paths": ["docs/a.md"], "counts": {}}
        captured = {}

        def fake_build(job, style=None):
            captured["style_id"] = job.css.style_id
            captured["output_dir"] = job.output_dir
            captured["combine"] = job.combine
            captured["inputs"] = list(job.inputs)
            return ["result-ok"]

        job, results = gh.build_fetched_job(
            fetched, output_dir="/tmp/out", style="09-swiss-minimal",
            build_handler=fake_build)
        self.assertEqual(results, ["result-ok"])
        self.assertTrue(captured["combine"], "fetched files are combined into one document")
        self.assertEqual(captured["style_id"], "09-swiss-minimal")
        self.assertEqual(str(Path(captured["output_dir"])), str(Path("/tmp/out")))
        self.assertIn("/tmp/a.md", captured["inputs"])

if __name__ == "__main__":
    unittest.main()
