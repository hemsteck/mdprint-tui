"""Offline Mermaid rendering: CLI discovery, cache reuse, and HTML fallback."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mdprint import cssbuild, geometry, mdrender, mermaid, presets
from mdprint.styles import get_style


class MermaidRenderTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="mdp-mermaid-"))
        self.addCleanup(lambda: shutil.rmtree(self.folder, ignore_errors=True))

    def test_cli_discovery_uses_env_path_then_path_lookup(self):
        fake = self.folder / "mmdc"
        fake.write_text("#!/bin/sh\n", encoding="utf-8")
        with patch.dict("os.environ", {"MDPRINT_MERMAID_CLI": str(fake)}, clear=False), \
                patch("mdprint.mermaid.shutil.which", return_value=None):
            self.assertEqual(mermaid.find_cli(), str(fake))
        with patch.dict("os.environ", {"MDPRINT_MERMAID_CLI": ""}, clear=False), \
                patch("mdprint.mermaid.shutil.which", side_effect=lambda name: "/bin/mmdc" if name == "mmdc" else None):
            self.assertEqual(mermaid.find_cli(), "/bin/mmdc")
        with patch.dict("os.environ", {"MDPRINT_MERMAID_CLI": ""}, clear=False), \
                patch("mdprint.mermaid.shutil.which", return_value=None):
            self.assertEqual(mermaid.find_cli(), "")

    def test_render_caches_svg_by_source_and_cli(self):
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            output = Path(cmd[cmd.index("-o") + 1])
            output.write_text("<svg>diagram</svg>", encoding="utf-8")
            return SimpleNamespace(returncode=0)

        with patch("mdprint.mermaid.cache_dir", return_value=self.folder), \
                patch("mdprint.mermaid.subprocess.run", side_effect=fake_run):
            first = mermaid.render("graph TD\n  A-->B", cli="mmdc")
            second = mermaid.render("graph TD\n  A-->B", cli="mmdc")
            other = mermaid.render("graph LR\n  X-->Y", cli="mmdc")
        self.assertEqual(first, second)
        self.assertNotEqual(first, other)
        self.assertEqual(first.read_text(encoding="utf-8"), "<svg>diagram</svg>")
        self.assertEqual(len(calls), 2)
        self.assertIn("-b", calls[0])

    def test_missing_cli_and_failures_are_readable_errors(self):
        with patch("mdprint.mermaid.cache_dir", return_value=self.folder), \
                patch("mdprint.mermaid.find_cli", return_value=""):
            with self.assertRaises(mermaid.MermaidError) as caught:
                mermaid.render("graph TD\n A-->B")
        self.assertIn("mmdc", str(caught.exception))
        with patch("mdprint.mermaid.cache_dir", return_value=self.folder), \
                patch("mdprint.mermaid.subprocess.run",
                      side_effect=subprocess.CalledProcessError(2, "mmdc", stderr="bad diagram")):
            with self.assertRaises(mermaid.MermaidError) as caught:
                mermaid.render("graph TD\n A-->B", cli="mmdc")
        self.assertIn("bad diagram", str(caught.exception))
        with patch("mdprint.mermaid.cache_dir", return_value=self.folder), \
                patch("mdprint.mermaid.subprocess.run",
                      side_effect=subprocess.TimeoutExpired("mmdc", 1)):
            with self.assertRaises(mermaid.MermaidError):
                mermaid.render("graph TD\n A-->B", cli="mmdc")

    def test_html_uses_auto_rendered_svg_or_falls_back_to_source(self):
        src = self.folder / "doc.md"
        source = "```mermaid title=\"Flow\"\ngraph TD\n  A-->B\n```\n"
        src.write_text(source, encoding="utf-8")
        job = presets.default_job()
        job.inputs = [str(src)]
        job.content.markdown_mermaid = "image"
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        rendered_svg = self.folder / "flow.svg"
        rendered_svg.write_text("<svg/>", encoding="utf-8")
        with patch("mdprint.mermaid.render", return_value=rendered_svg) as render:
            markup, _body, stats = mdrender.build_html(
                source, geom, style, job, 10.0, mdrender.RenderStats())
        render.assert_called_once()
        self.assertIn(rendered_svg.resolve().as_uri(), markup)
        self.assertIn("<figcaption>Flow</figcaption>", markup)
        self.assertNotIn("graph TD", markup)
        self.assertFalse(stats["markdown_warnings"] if isinstance(stats, dict)
                         else stats.markdown_warnings)
        with patch("mdprint.mermaid.render", side_effect=mermaid.MermaidError("no CLI")):
            fallback, _body, stats = mdrender.build_html(
                source, geom, style, job, 10.0, mdrender.RenderStats())
        self.assertIn("graph TD", fallback)
        warnings = stats["markdown_warnings"] if isinstance(stats, dict) else stats.markdown_warnings
        self.assertTrue(any("Mermaid render unavailable" in item for item in warnings))
        # A supplied image= path still bypasses the CLI.
        (self.folder / "manual.svg").write_text("<svg/>", encoding="utf-8")
        manual = "```mermaid image=\"manual.svg\"\nflowchart LR\n X-->Y\n```\n"
        with patch("mdprint.mermaid.render") as render:
            markup, _body, _stats = mdrender.build_html(
                manual, geom, style, job, 10.0, mdrender.RenderStats())
        render.assert_not_called()
        self.assertIn((self.folder / "manual.svg").resolve().as_uri(), markup)


if __name__ == "__main__":
    unittest.main()
