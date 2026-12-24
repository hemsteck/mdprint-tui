"""Facade and import smoke tests for the split pipeline package."""
from __future__ import annotations

import unittest
from pathlib import Path


class PipelineSplitTest(unittest.TestCase):
    def test_facade_keeps_public_and_compatibility_api(self):
        from mdprint import pipeline
        from mdprint.pipeline import cache, common, models, report, stages

        self.assertTrue(isinstance(pipeline.BuildResult, type))
        self.assertEqual(pipeline.COUNT_MAX_CHARS, 250_000)
        self.assertEqual(pipeline.RESULT_DIRNAME, "mdprint-out")
        for name in ("build_job", "build_file", "render_first_page", "count_logical_pages",
                     "render_first_sheet", "sheet_first_pages", "_trim_pdf", "resolve_assets",
                     "doctor", "settings_delta", "job_delta", "PAGEBREAK_FENCE",
                     "merged_markdown", "get_style"):
            self.assertTrue(hasattr(pipeline, name), name)
        self.assertEqual(pipeline.merged_markdown, common.merged_markdown)
        self.assertIs(pipeline.BuildResult, models.BuildResult)
        self.assertTrue(cache.__doc__ and report.__doc__ and stages.__doc__)

    def test_split_replaces_monolith_with_focused_modules(self):
        root = Path(__file__).resolve().parent.parent / "mdprint"
        self.assertFalse((root / "pipeline.py").exists())
        package = root / "pipeline"
        for name in ("common", "models", "stages", "cache", "report"):
            path = package / f"{name}.py"
            self.assertTrue(path.is_file(), name)
            self.assertLess(len(path.read_text(encoding="utf-8").splitlines()), 700, name)
        self.assertTrue((package / "__init__.py").is_file())


if __name__ == "__main__":
    unittest.main()
