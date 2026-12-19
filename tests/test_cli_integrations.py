"""CLI parity for GitHub import and AI style presets."""
from __future__ import annotations

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mdprint import ai_styles, github_import, presets
from mdprint.cli import main


def run_cli(*argv: str) -> tuple[int, str]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = main(list(argv))
    return code, buffer.getvalue()


class CliGithubTest(unittest.TestCase):
    def test_search_prints_numbered_results_and_json(self):
        results = [{"full_name": "hemsteck/mdprint-tui", "description": "Markdown printer",
                    "stargazers_count": 7}]
        with patch.object(github_import, "search_repositories", return_value=results):
            code, out = run_cli("github", "--search", "mdprint")
            self.assertEqual(code, 0)
            self.assertIn("1. hemsteck/mdprint-tui", out)
            self.assertIn("Markdown printer", out)
            code, out = run_cli("github", "--search", "mdprint", "--json")
            self.assertEqual(code, 0)
            self.assertIn('"full_name": "hemsteck/mdprint-tui"', out)

    def test_fetch_defaults_to_readme_and_all_flag_requests_all(self):
        fetched = {"owner": "o", "repo": "r", "branch": "main", "commit": "abcdef1234567890",
                   "root": "/tmp/r", "files": ["/tmp/r/README.md"], "assets": [],
                   "paths": ["README.md"], "readme": "README.md", "mode": "readme"}
        calls = []

        def fake_fetch(reference, mode="readme", **kwargs):
            calls.append((reference, mode, kwargs))
            return fetched

        with patch.object(github_import, "fetch_repository", side_effect=fake_fetch):
            code, out = run_cli("github", "owner/repo", "--dest", "/tmp/r")
            self.assertEqual(code, 0)
            self.assertIn("Fetched 1 Markdown file", out)
            self.assertEqual(calls[-1][1], "readme")
            code, _out = run_cli("github", "https://github.com/o/r/tree/dev/docs", "--all",
                                 "--branch", "dev", "--subdir", "docs")
            self.assertEqual(code, 0)
            self.assertEqual(calls[-1][1], "all")
            self.assertEqual(calls[-1][2]["branch"], "dev")
            self.assertEqual(calls[-1][2]["subdir"], "docs")

    def test_build_flag_combines_fetched_markdown_and_builds_into_outdir(self):
        from types import SimpleNamespace
        from unittest.mock import patch as mock_patch

        from mdprint import pipeline
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / "fetched" / "README.md"
            second = Path(tmp) / "fetched" / "docs" / "b.md"
            fetched = {"owner": "o", "repo": "r", "branch": "main", "commit": "abc12345",
                       "root": str(first.parent), "files": [str(first), str(second)],
                       "assets": [], "paths": ["README.md", "docs/b.md"]}
            seen = {}

            def fake_build(job, style=None):
                seen["job"] = job
                seen["style"] = style
                result = SimpleNamespace(source=str(first), print_pdf=str(Path(tmp) / "out.pdf"),
                                         warnings=[], summary=lambda: "2 pages")
                return [result]

            with patch.object(github_import, "fetch_repository", return_value=fetched),                     mock_patch.object(pipeline, "build_job", side_effect=fake_build):
                code, out = run_cli("github", "owner/repo", "--all", "--build", tmp,
                                    "--style", "01-ieee-compact")
            self.assertEqual(code, 0)
            self.assertTrue(seen["job"].combine)
            self.assertEqual(seen["job"].inputs, [str(first), str(second)])
            self.assertEqual(seen["job"].output_dir, tmp)
            self.assertEqual(seen["job"].css.style_id, "01-ieee-compact")
            self.assertIn("2 pages", out)

    def test_multiple_repositories_are_fetched_combined_and_built(self):
        from types import SimpleNamespace
        from unittest.mock import patch as mock_patch

        from mdprint import pipeline
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / "a" / "README.md"
            second = Path(tmp) / "b" / "docs.md"
            combined = {"repositories": [
                {"owner": "one", "repo": "alpha", "branch": "main",
                 "commit": "abc12345", "root": str(first.parent), "files": [str(first)],
                 "assets": []},
                {"owner": "two", "repo": "beta", "branch": "main",
                 "commit": "def67890", "root": str(second.parent), "files": [str(second)],
                 "assets": []}],
                "files": [str(first), str(second)], "assets": [], "paths": ["README.md"],
                "mode": "all"}
            seen = {}

            def fake_build(job, style=None):
                seen["job"] = job
                return [SimpleNamespace(source=str(first), print_pdf=str(Path(tmp) / "out.pdf"),
                                        warnings=[], summary=lambda: "ok")]

            with patch.object(github_import, "fetch_repositories", return_value=combined),                     mock_patch.object(pipeline, "build_job", side_effect=fake_build):
                code, out = run_cli("github", "one/alpha", "two/beta", "--all",
                                    "--build", tmp)
            self.assertEqual(code, 0)
            self.assertTrue(seen["job"].combine)
            self.assertEqual(seen["job"].inputs, [str(first), str(second)])
            self.assertIn("from 2 repositories", out)
            self.assertIn("one/alpha", out)
            self.assertIn("two/beta", out)

    def test_errors_and_missing_argument_return_two(self):
        code, out = run_cli("github")
        self.assertEqual(code, 2)
        self.assertIn("Give a repository link", out)
        with patch.object(github_import, "fetch_repository",
                          side_effect=github_import.GitHubError("not found")):
            code, out = run_cli("github", "owner/missing")
            self.assertEqual(code, 2)
            self.assertIn("GitHub import failed: not found", out)


class CliAIStyleTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old = os.environ.get("MDPRINT_PRESETS")
        self._old_history = os.environ.get("MDPRINT_AI_HISTORY")
        self._old_providers = os.environ.get("MDPRINT_AI_PROVIDERS")
        self.addCleanup(self._restore)
        os.environ["MDPRINT_PRESETS"] = str(Path(self._tmp.name) / "presets.json")
        os.environ["MDPRINT_AI_HISTORY"] = str(Path(self._tmp.name) / "ai-history.json")
        os.environ["MDPRINT_AI_PROVIDERS"] = str(Path(self._tmp.name) / "ai-providers.json")

    def _restore(self):
        if self._old is None:
            os.environ.pop("MDPRINT_PRESETS", None)
        else:
            os.environ["MDPRINT_PRESETS"] = self._old
        if self._old_history is None:
            os.environ.pop("MDPRINT_AI_HISTORY", None)
        else:
            os.environ["MDPRINT_AI_HISTORY"] = self._old_history
        if self._old_providers is None:
            os.environ.pop("MDPRINT_AI_PROVIDERS", None)
        else:
            os.environ["MDPRINT_AI_PROVIDERS"] = self._old_providers

    def _result(self):
        return {"name": "Warm Handout", "description": "Warm academic handout",
                "rationale": "Serif body", "request": "warm academic handout",
                "settings": {"content.body_size_pt": "11"}, "warnings": [],
                "job": presets.default_job(), "model": "test-model",
                "base_url": "http://localhost"}

    def test_preview_then_save_creates_format_preset(self):
        calls = []

        def fake_generate(description, **kwargs):
            calls.append((description, kwargs))
            return self._result()

        with patch.object(ai_styles, "generate_style_preset", side_effect=fake_generate):
            code, out = run_cli("ai-style", "warm", "academic", "handout")
            self.assertEqual(code, 0)
            self.assertEqual(calls[0][0], "warm academic handout")
            self.assertIn("Name: Warm Handout", out)
            self.assertIn("Nothing saved yet", out)
            self.assertNotIn("Warm Handout", presets.all_presets())
            code, out = run_cli("ai-style", "warm academic handout", "--save",
                                "--name", "My Warm Style")
            self.assertEqual(code, 0)
            self.assertIn("Saved style preset: My Warm Style", out)
            self.assertIn("My Warm Style", presets.all_presets())
            self.assertIn("My Warm Style", presets.presets_of_kind("format"))
            code, out = run_cli("ai-style", "warm academic handout", "--save",
                                "--name", "My Warm Style")
            self.assertEqual(code, 2)
            self.assertIn("use --force", out)
            code, out = run_cli("ai-style", "warm academic handout", "--save",
                                "--name", "My Warm Style", "--force")
            self.assertEqual(code, 0)

    def test_refine_flag_calls_refinement_after_generation(self):
        calls = []

        def fake_generate(description, **kwargs):
            calls.append(("generate", description))
            return self._result()

        def fake_refine(previous, feedback, **kwargs):
            calls.append(("refine", feedback))
            refined = self._result()
            refined["name"] = "Refined Handout"
            refined["feedback"] = feedback
            refined["revision"] = 1
            return refined

        with patch.object(ai_styles, "generate_style_preset", side_effect=fake_generate), \
                patch.object(ai_styles, "refine_style_preset", side_effect=fake_refine):
                code, out = run_cli("ai-style", "warm handout", "--refine", "more contrast")
        self.assertEqual(code, 0)
        self.assertEqual([kind for kind, _text in calls],
                         ["generate", "generate", "generate", "refine"])
        self.assertEqual(calls[0], ("generate", "warm handout"))
        self.assertEqual(calls[-1], ("refine", "more contrast"))
        self.assertIn("Candidate 1:", out)
        self.assertIn("Candidate 3:", out)
        self.assertIn("Name: Refined Handout", out)
        self.assertIn("Refinement 1: more contrast", out)

    def test_candidates_compare_and_pick(self):
        def fake_candidates(description, count=2, **kwargs):
            first = self._result()
            second = self._result()
            second["name"] = "Cool Handout"
            second["settings"] = {"css.var.body-size": "12pt"}
            first["candidate"], second["candidate"] = 1, 2
            return [first, second]

        with patch.object(ai_styles, "generate_style_candidates", side_effect=fake_candidates):
            code, out = run_cli("ai-style", "warm handout", "--candidates", "2", "--pick", "2")
            self.assertEqual(code, 0)
            self.assertIn("Candidate 1: Warm Handout", out)
            self.assertIn("Candidate 2: Cool Handout", out)
            self.assertIn("Name: Cool Handout", out)
            code, out = run_cli("ai-style", "warm handout", "--candidates", "2", "--pick", "3")
            self.assertEqual(code, 2)
            self.assertIn("out of range", out)
            code, out = run_cli("ai-style", "warm handout", "--candidates", "2", "--json")
            self.assertEqual(code, 0)
            self.assertIn('"picked": 1', out)
            self.assertIn('"candidates"', out)

    def test_prompt_presets_history_and_restore(self):
        preset = ai_styles.prompt_preset("warm-academic")
        calls = []

        def fake_generate(description, **kwargs):
            calls.append(description)
            return self._result()

        with patch.object(ai_styles, "generate_style_preset", side_effect=fake_generate):
            code, out = run_cli("ai-style", "--list-prompts")
            self.assertEqual(code, 0)
            self.assertIn("warm-academic", out)
            code, out = run_cli("ai-style", "--prompt-preset", "warm-academic")
            self.assertEqual(code, 0)
            self.assertEqual(calls[0], preset["description"])
            code, out = run_cli("ai-style", "--prompt-preset", "missing")
            self.assertEqual(code, 2)
            self.assertIn("Unknown prompt preset", out)
            code, out = run_cli("ai-style", "--history")
            self.assertEqual(code, 0)
            self.assertIn("Warm Handout", out)
            code, out = run_cli("ai-style", "--restore", "1", "--json")
            self.assertEqual(code, 0)
            self.assertIn('"name": "Warm Handout"', out)
            self.assertIn('"content.body_size_pt"', out)
            self.assertIn('11.0', out)
            code, out = run_cli("ai-style", "--restore", "9")
            self.assertEqual(code, 2)
            self.assertIn("out of range", out)
            code, out = run_cli("ai-style", "--restore", "1", "--save", "--name",
                                "Restored Style")
            self.assertEqual(code, 0)
            self.assertIn("Saved style preset: Restored Style", out)

    def test_provider_save_list_fetch_models_and_delete(self):
        from mdprint import ai_providers
        code, out = run_cli("ai-style", "--save-provider", "OpenAI",
                            "--base-url", "https://api.openai.com/v1",
                            "--model", "gpt-4o-mini", "--api-key", "sk-secret")
        self.assertEqual(code, 0)
        self.assertIn("Saved provider: OpenAI", out)
        self.assertNotIn("sk-secret", out)
        saved = ai_providers.get_provider("OpenAI")
        self.assertEqual(saved["api_key"], "sk-secret")
        self.assertEqual(saved["model"], "gpt-4o-mini")
        code, out = run_cli("ai-style", "--list-providers")
        self.assertEqual(code, 0)
        self.assertIn("OpenAI", out)
        self.assertIn("API key saved", out)
        self.assertNotIn("sk-secret", out)
        seen = []

        def fake_models(**kwargs):
            seen.append(kwargs)
            return ["gpt-4o-mini", "gpt-4o"]

        with patch.object(ai_styles, "list_models", side_effect=fake_models):
            code, out = run_cli("ai-style", "--provider", "OpenAI", "--list-models")
            self.assertEqual(code, 0)
            self.assertIn("1. gpt-4o-mini", out)
            self.assertEqual(seen[-1]["api_key"], "sk-secret")
            code, out = run_cli("ai-style", "--provider", "OpenAI", "--list-models", "--json")
            self.assertEqual(code, 0)
            self.assertIn('"gpt-4o"', out)
        code, out = run_cli("ai-style", "--provider", "missing")
        self.assertEqual(code, 2)
        self.assertIn("Unknown provider", out)
        code, out = run_cli("ai-style", "--delete-provider", "OpenAI")
        self.assertEqual(code, 0)
        self.assertIn("Deleted provider: OpenAI", out)
        self.assertIsNone(ai_providers.get_provider("OpenAI"))

    def test_json_and_errors(self):
        with patch.object(ai_styles, "generate_style_preset",
                          side_effect=ai_styles.AIUnavailable("no endpoint")):
            code, out = run_cli("ai-style", "modern report")
            self.assertEqual(code, 2)
            self.assertIn("AI style failed: no endpoint", out)
        with patch.object(ai_styles, "generate_style_preset", return_value=self._result()):
            code, out = run_cli("ai-style", "modern report", "--json")
            self.assertEqual(code, 0)
            self.assertIn('"name": "Warm Handout"', out)
            self.assertNotIn('"job"', out)


if __name__ == "__main__":
    unittest.main()
