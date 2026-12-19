"""GitHub documentation import: reference parsing, search, fetch and job assembly."""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from urllib.parse import quote

from mdprint import github_import as gh
from mdprint.spec import Job


def _fake_opener(tree_paths, files, *, default_branch="main", tree_sha="abc123456789"):
    state = {"raw": []}

    def opener(url):
        if "api.github.com/search/repositories" in url:
            return json.dumps({"items": [
                {"full_name": "octo/docs", "name": "docs",
                 "owner": {"login": "octo"}, "description": "Great docs",
                 "stargazers_count": 42, "default_branch": default_branch,
                 "html_url": "https://github.com/octo/docs"},
            ]}).encode()
        if "/git/trees/" in url:
            return json.dumps({"sha": tree_sha, "tree": [
                {"path": path, "type": "blob"} for path in tree_paths
            ] + [{"path": "src", "type": "tree"}]}).encode()
        if url.startswith(gh.API_ROOT + "/repos/"):
            return json.dumps({"full_name": "octo/docs", "description": "Repository docs",
                               "default_branch": default_branch,
                               "html_url": "https://github.com/octo/docs"}).encode()
        prefix = f"{gh.RAW_ROOT}/octo/docs/"
        if url.startswith(prefix):
            remainder = url[len(prefix):]
            branch, _, path = remainder.partition("/")
            path = gh.urllib.parse.unquote(path)
            state["raw"].append((branch, path))
            if path in files:
                return files[path]
            raise gh.GitHubError(f"missing fake file {path}")
        raise AssertionError(f"unexpected URL {url}")

    return opener, state


class GitHubReferenceTest(unittest.TestCase):
    def test_parses_links_ssh_and_slugs(self):
        for value in ("https://github.com/owner/repo", "https://github.com/owner/repo.git",
                      "github.com/owner/repo/", "owner/repo", "git@github.com:owner/repo.git"):
            parsed = gh.parse_repo_reference(value)
            self.assertEqual((parsed["owner"], parsed["repo"]), ("owner", "repo"), value)

    def test_parses_tree_branch_and_subfolder(self):
        parsed = gh.parse_repo_reference("https://github.com/owner/repo/tree/docs/guide")
        self.assertEqual(parsed["branch"], "docs")
        self.assertEqual(parsed["subdir"], "guide")
        parsed = gh.parse_repo_reference("https://github.com/owner/repo/tree/main/docs/api")
        self.assertEqual(parsed["branch"], "main")
        self.assertEqual(parsed["subdir"], "docs/api")

    def test_search_words_are_not_repository_references(self):
        self.assertFalse(gh.looks_like_repo_reference("markdown print tool"))
        with self.assertRaises(ValueError):
            gh.parse_repo_reference("https://example.com/a/b")

    def test_search_returns_readable_repository_rows(self):
        opener, _state = _fake_opener([], {})
        found = gh.search_repositories("markdown docs", opener=opener)
        self.assertEqual(found[0]["full_name"], "octo/docs")
        self.assertEqual(found[0]["stars"], 42)
        self.assertEqual(found[0]["description"], "Great docs")


class GitHubFetchTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="mdp-github-"))
        self.addCleanup(lambda: shutil.rmtree(self.folder, ignore_errors=True))

    def test_readme_only_fetches_readme_and_local_images(self):
        tree = ["README.md", "docs/guide.md", "images/dot.png", "src/code.py"]
        files = {
            "README.md": b"# Docs\n\n![dot](images/dot.png)\n![remote](https://x/y.png)\n",
            "images/dot.png": b"PNGDATA",
            "docs/guide.md": b"# Guide\n",
        }
        opener, state = _fake_opener(tree, files)
        result = gh.fetch_repository("octo/docs", mode="readme",
                                     destination=self.folder, opener=opener)
        self.assertEqual(result["paths"], ["README.md"])
        self.assertEqual(result["branch"], "main")
        self.assertTrue((self.folder / "README.md").is_file())
        self.assertTrue((self.folder / "images" / "dot.png").is_file())
        self.assertEqual(result["assets"], [str((self.folder / "images" / "dot.png").resolve())])
        self.assertFalse((self.folder / "docs" / "guide.md").exists())
        self.assertIn(("main", "images/dot.png"), state["raw"])
        self.assertIn("images/dot.png", json.loads(
            (self.folder / "_github.json").read_text(encoding="utf-8"))["assets"])

    def test_all_markdown_is_ordered_with_readme_first(self):
        tree = ["docs/z.md", "docs/a.md", "README.md", "notes.txt"]
        files = {"README.md": b"# Home\n", "docs/a.md": b"# A\n", "docs/z.md": b"# Z\n"}
        opener, _state = _fake_opener(tree, files)
        result = gh.fetch_repository("octo/docs", mode="all",
                                     destination=self.folder / "all", opener=opener)
        self.assertEqual(result["paths"], ["README.md", "docs/a.md", "docs/z.md"])
        self.assertTrue(all(Path(path).is_file() for path in result["files"]))
        self.assertNotIn("notes.txt", result["paths"])

    def test_branch_and_subfolder_are_used_for_fetch(self):
        tree = ["README.md", "guide/README.md", "guide/chapter.md", "other/readme.md"]
        files = {"guide/README.md": b"# Guide\n", "guide/chapter.md": b"# Chapter\n"}
        opener, state = _fake_opener(tree, files, default_branch="stable")
        result = gh.fetch_repository("octo/docs", mode="all", branch="stable",
                                     subdir="guide", destination=self.folder, opener=opener)
        self.assertEqual(result["paths"], ["guide/README.md", "guide/chapter.md"])
        self.assertTrue(all(branch == "stable" for branch, _path in state["raw"]))
        self.assertEqual(result["readme"], "guide/README.md")

    def test_missing_readme_with_readme_mode_reports_an_actionable_error(self):
        opener, _state = _fake_opener(["docs/a.md"], {"docs/a.md": b"# A\n"})
        with self.assertRaises(gh.GitHubError):
            gh.fetch_repository("octo/docs", mode="readme",
                                destination=self.folder, opener=opener)

    def test_add_to_job_appends_files_in_order_and_combines(self):
        job = Job(inputs=["existing.md"])
        fetched = {"files": [str(self.folder / "README.md"), str(self.folder / "docs" / "a.md")]}
        added = gh.add_to_job(job, fetched)
        self.assertEqual(added, fetched["files"])
        self.assertEqual(job.inputs, ["existing.md", *fetched["files"]])
        self.assertTrue(job.combine)
        self.assertEqual(gh.add_to_job(job, fetched), [])


if __name__ == "__main__":
    unittest.main()


class GitHubMultiRepoTest(unittest.TestCase):
    def test_fetch_repositories_combines_in_order_without_duplicates(self):
        from unittest.mock import patch

        from mdprint import github_import as gh
        with tempfile.TemporaryDirectory() as tmp:
            calls = []

            def fake_fetch(reference, mode="readme", **kwargs):
                calls.append((reference, mode, kwargs))
                owner, repo = reference.split("/")
                return {"owner": owner, "repo": repo, "branch": "main",
                        "commit": "abc12345", "root": str(Path(tmp) / f"{owner}-{repo}"),
                        "files": [str(Path(tmp) / f"{owner}-{repo}" / "README.md"),
                                  str(Path(tmp) / f"{owner}-{repo}" / "docs" / "b.md")],
                        "paths": ["README.md", "docs/b.md"],
                        "assets": [str(Path(tmp) / f"{owner}-{repo}" / "img.png")],
                        "readme": "README.md", "mode": mode}
            with patch.object(gh, "fetch_repository", side_effect=fake_fetch):
                combined = gh.fetch_repositories(["one/alpha", "two/beta"], "all",
                                                 destination=tmp)
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0][0], "one/alpha")
            self.assertTrue(str(calls[0][2]["destination"]).endswith("one-alpha"))
            self.assertTrue(str(calls[1][2]["destination"]).endswith("two-beta"))
            self.assertEqual(combined["mode"], "all")
            self.assertEqual([r["owner"] for r in combined["repositories"]], ["one", "two"])
            self.assertEqual(len(combined["files"]), 4)
            self.assertEqual(combined["files"][0], combined["files"][0])
            self.assertEqual(len(combined["assets"]), 2)
            self.assertEqual(combined["paths"], ["README.md", "docs/b.md"])

    def test_fetch_repositories_rejects_empty_input(self):
        from mdprint import github_import as gh
        with self.assertRaises(gh.GitHubError):
            gh.fetch_repositories(["", "  "])


class GitHubAuthTest(unittest.TestCase):
    def test_token_env_is_read_without_being_exposed_and_adds_auth_header(self):
        import os
        from unittest.mock import patch

        from mdprint import github_import as gh
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(gh.github_token(), "")
            self.assertEqual(gh.auth_source(), "")
            self.assertNotIn("Authorization", gh.request_headers("https://api.github.com/x"))
        with patch.dict(os.environ, {"GITHUB_TOKEN": "secret"}, clear=True):
            self.assertEqual(gh.github_token(), "secret")
            self.assertEqual(gh.auth_source(), "GITHUB_TOKEN")
            headers = gh.request_headers("https://api.github.com/repos/x/y")
            self.assertEqual(headers["Authorization"], "Bearer secret")
            self.assertEqual(headers["Accept"], "application/vnd.github+json")
            raw = gh.request_headers("https://raw.githubusercontent.com/x/y/main/a.md")
            self.assertEqual(raw["Accept"], "application/vnd.github.raw+json")
            self.assertEqual(raw["Authorization"], "Bearer secret")
        with patch.dict(os.environ, {"MDPRINT_GITHUB_TOKEN": "one", "GH_TOKEN": "two"},
                        clear=True):
            self.assertEqual(gh.auth_source(), "MDPRINT_GITHUB_TOKEN")
            self.assertEqual(gh.github_token(), "one")

    def test_404_mentions_token_hint_only_when_unauthenticated(self):
        import io
        import os
        import urllib.error
        from unittest.mock import patch

        from mdprint import github_import as gh

        def fail(*_args, **_kwargs):
            raise urllib.error.HTTPError("https://api.github.com/x", 404, "Not Found",
                                         {}, io.BytesIO(b""))

        with patch.dict(os.environ, {}, clear=True), \
                patch("urllib.request.urlopen", side_effect=fail):
            with self.assertRaises(gh.GitHubError) as caught:
                gh._get_bytes("https://api.github.com/x")
            self.assertIn("GITHUB_TOKEN", str(caught.exception))
        with patch.dict(os.environ, {"GITHUB_TOKEN": "secret"}, clear=True), \
                patch("urllib.request.urlopen", side_effect=fail):
            with self.assertRaises(gh.GitHubError) as caught:
                gh._get_bytes("https://api.github.com/x")
            self.assertNotIn("GITHUB_TOKEN", str(caught.exception))
            self.assertNotIn("secret", str(caught.exception))


class GitHubCacheTest(unittest.TestCase):
    def test_explicit_destination_reuses_cache_and_refresh_downloads_again(self):
        import tempfile
        from unittest.mock import patch

        from mdprint import github_import as gh
        tree = ["README.md", "img.png"]
        files = {"README.md": b"# Docs\n![x](img.png)\n", "img.png": b"PNG"}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "repo"
            opener, state = _fake_opener(tree, files)
            first = gh.fetch_repository("octo/docs", destination=folder, opener=opener)
            self.assertFalse(first["cached"])
            self.assertEqual(len(state["raw"]), 2)
            def fail(_url):
                raise AssertionError("network must not be touched on a cache hit")
            second = gh.fetch_repository("octo/docs", destination=folder, opener=fail)
            self.assertTrue(second["cached"])
            self.assertEqual([Path(x).resolve() for x in second["files"]],
                             [Path(x).resolve() for x in first["files"]])
            self.assertEqual([Path(x).resolve() for x in second["assets"]],
                             [Path(x).resolve() for x in first["assets"]])
            opener2, state2 = _fake_opener(tree, files)
            refreshed = gh.fetch_repository("octo/docs", destination=folder,
                                            opener=opener2, refresh=True)
            self.assertFalse(refreshed["cached"])
            self.assertEqual(len(state2["raw"]), 2)
            # a different mode is not served from a readme-only cache
            opener3, _state3 = _fake_opener(["README.md", "docs/a.md"],
                                            {"README.md": b"# Docs\n", "docs/a.md": b"# A\n"})
            self.assertFalse(gh.fetch_repository("octo/docs", mode="all",
                                                 destination=folder, opener=opener3)["cached"])

    def test_default_cache_reuses_offline_and_matches_branch_requests(self):
        import os
        import tempfile
        from unittest.mock import patch

        from mdprint import github_import as gh
        tree = ["README.md"]
        files = {"README.md": b"# Docs\n"}
        with tempfile.TemporaryDirectory() as tmp:
            env = {"MDPRINT_CACHE": tmp}
            with patch.dict(os.environ, env):
                opener, state = _fake_opener(tree, files)
                first = gh.fetch_repository("octo/docs", opener=opener)
                self.assertFalse(first["cached"])
                self.assertEqual(len(state["raw"]), 1)
                def fail(_url):
                    raise AssertionError("network must not be touched on an offline cache hit")
                cached = gh.fetch_repository("octo/docs", opener=fail)
                self.assertTrue(cached["cached"])
                self.assertEqual([Path(x).resolve() for x in cached["files"]],
                                 [Path(x).resolve() for x in first["files"]])
                opener2, _state2 = _fake_opener(tree, files)
                refreshed = gh.fetch_repository("octo/docs", opener=opener2, refresh=True)
                self.assertFalse(refreshed["cached"])
                # a branch-specific request must not silently return the default-branch cache
                opener3, _state3 = _fake_opener(tree, files, default_branch="stable")
                branch_fetch = gh.fetch_repository("octo/docs", branch="stable", opener=opener3)
                self.assertEqual(branch_fetch["branch"], "stable")
                self.assertFalse(branch_fetch["cached"])
                self.assertTrue(gh.fetch_repository("octo/docs", branch="stable",
                                                    opener=fail)["cached"])

    def test_cli_refresh_flag_is_forwarded_and_reports_cache_use(self):
        import contextlib
        import io
        from unittest.mock import patch

        from mdprint import github_import as gh
        from mdprint.cli import main
        fetched = {"owner": "o", "repo": "r", "branch": "main", "commit": "abc12345",
                   "root": "/tmp/r", "files": ["/tmp/r/README.md"], "assets": [],
                   "paths": ["README.md"], "cached": True}
        seen = []
        def fake_fetch(reference, mode="readme", **kwargs):
            seen.append(kwargs)
            return fetched
        with patch.object(gh, "fetch_repository", side_effect=fake_fetch):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(["github", "o/r", "--refresh"])
            self.assertEqual(code, 0)
            self.assertTrue(seen[-1]["refresh"])
            self.assertIn("Using cached download", out.getvalue())


class GitHubBranchesTest(unittest.TestCase):
    def test_list_branches_returns_names_and_rejects_bad_payload(self):
        import json

        from mdprint import github_import as gh
        seen = {}

        def opener(url):
            seen["url"] = url
            return json.dumps([{"name": "main"}, {"name": "dev"},
                               {"name": ""}, "skip"]).encode()

        self.assertEqual(gh.list_branches("octo", "docs", opener=opener), ["main", "dev"])
        self.assertIn("/repos/octo/docs/branches", seen["url"])
        with self.assertRaises(gh.GitHubError):
            gh.list_branches("octo", "docs", opener=lambda _url: b"{}")
        with self.assertRaises(gh.GitHubError):
            gh.list_branches("", "docs")

    def test_cli_branches_lists_numbered_names_and_json(self):
        import contextlib
        import io
        from unittest.mock import patch

        from mdprint import github_import as gh
        from mdprint.cli import main
        with patch.object(gh, "list_branches", return_value=["main", "release"]):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(["github", "octo/docs", "--branches"])
            self.assertEqual(code, 0)
            self.assertIn("1. main", out.getvalue())
            self.assertIn("2. release", out.getvalue())
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(["github", "octo/docs", "--branches", "--json"])
            self.assertEqual(code, 0)
            self.assertIn('"main"', out.getvalue())
        with patch.object(gh, "list_branches", side_effect=gh.GitHubError("no access")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = main(["github", "octo/docs", "--branches"])
            self.assertEqual(code, 2)
            self.assertIn("Branch lookup failed: no access", out.getvalue())
