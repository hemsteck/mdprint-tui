"""GitHub and Obsidian dialects, where it matters: the markup, the CSS, and the code fence.

The code-fence cases are the ones that must never break: a `==`, a `%%` or a `![[…]]` inside
a fenced block is text a reader is meant to see, and a substitution that walks the whole
document rewrites it.  That is why there are three layers here (source pass, inline rules,
markup pass) instead of one big regex.
"""
import base64
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint import cssbuild, dialects, geometry, mdrender, presets  # noqa: E402
from mdprint.styles import get_style  # noqa: E402

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg==")

DOCUMENT = """---
title: Dialects
---

> [!NOTE]
> A GitHub alert.

> [!warning] Custom title
> Body of the warned callout.
> > [!bug]
> > A nested Obsidian callout.

An ==important phrase== with a #tag and a [[Inner]] and a
[[Inner#Inner note|the section]] plus a reference^ref1 and a %%hidden comment%% tail.

A bare URL https://example.com/x and ~~struck~~ text.

- [ ] open
- [x] done
- [-] cancelled
- [/] running
- [?] question

![[shot.png|A picture]]

Before.
![[Inner]]

Missing: ![[Nowhere]] and ![[Inner#No Such Section]].

```
==not a highlight== %%not a comment%% ![[not an embed]] #notatag
```

```python
x = 1 == 1  # keep
```
"""

INNER = """# Inner note

Text inlined from the embedded note. %%drop this%%
"""


class DialectTestBase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="mdp-dialect-"))
        (self.dir / "shot.png").write_bytes(PNG)
        (self.dir / "Inner.md").write_text(INNER, encoding="utf-8")
        self.src = self.dir / "m.md"
        self.src.write_text(DOCUMENT, encoding="utf-8")

    def build(self, **content):
        """(job, stats dict, markup, css) — the dict is what `build_html` hands back."""
        job = presets.default_job()
        job.inputs = [str(self.src)]
        job.output_dir = str(self.dir)
        for key, value in content.items():
            setattr(job.content, key, value)
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        _markup, _body, stats = mdrender.build_html(
            self.src.read_text(encoding="utf-8"), geom, style, job, 10.0,
            mdrender.RenderStats())
        markup = _markup
        return job, stats, markup, cssbuild.build_css(job, style, geom)


class DetectionTest(unittest.TestCase):
    def test_plain_prose_is_commonmark(self):
        self.assertEqual(dialects.detect_flavors("# Title\n\nProse.\n"), set())

    def test_obsidian_implies_github(self):
        self.assertEqual(dialects.detect_flavors("a ==b== c"), {"obsidian", "gfm"})

    def test_github_markers_alone(self):
        self.assertEqual(dialects.detect_flavors("> [!note]\n> hi\n"), {"gfm"})
        self.assertEqual(dialects.detect_flavors("- [ ] todo\n"), {"gfm"})
        self.assertEqual(dialects.detect_flavors("a ~~b~~ c\n"), {"gfm"})

    def test_a_fence_does_not_count(self):
        self.assertEqual(dialects.detect_flavors("```\n==x== %%y%%\n```\n"), set())

    def test_plan_honours_an_explicit_dialect(self):
        self.assertTrue(dialects.plan("obsidian", "plain")["obsidian"])
        self.assertFalse(dialects.plan("commonmark", "a ==b==")["gfm"])
        self.assertEqual(dialects.plan("auto", "plain")["dialect"], "commonmark")
        self.assertEqual(dialects.plan("auto", "a ==b==")["dialect"], "obsidian")


class CommentTest(unittest.TestCase):
    def test_inline_and_block_comments_go(self):
        stats = mdrender.RenderStats()
        self.assertEqual(dialects.strip_comments("a %%x%% b", stats), "a  b")
        # the lines a comment occupied stay as empty lines, so every line number after a
        # comment is still the line the author is looking at
        self.assertEqual(dialects.strip_comments("%%\nwhole block\n%%\nafter", stats),
                         "\n\n\nafter")
        self.assertEqual(stats.comments, 2)

    def test_an_unclosed_comment_swallows_the_rest(self):
        # Obsidian's reading of a half-written comment, and the more useful one
        self.assertEqual(dialects.strip_comments("keep %%gone\nmore\n"), "keep \n\n")

    def test_a_fence_is_left_alone(self):
        text = "```\n%%not a comment%%\n```\n"
        self.assertEqual(dialects.strip_comments(text), text)


class EmbedTest(unittest.TestCase):
    def test_the_fence_is_left_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            stats = mdrender.RenderStats()
            text = "```\n![[not an embed]]\n```\n"
            self.assertEqual(dialects.resolve_embeds(text, base=Path(tmp), vault=None,
                                                     stats=stats), text)

    def test_a_missing_target_is_visible_and_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            stats = mdrender.RenderStats()
            out = dialects.resolve_embeds("![[Nowhere]]", base=Path(tmp), vault=None,
                                          stats=stats)
            self.assertIn("[embed: Nowhere]", out)
            self.assertEqual(len(stats.embed_warnings), 1)

    def test_cycles_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second = Path(tmp) / "A.md", Path(tmp) / "B.md"
            first.write_text("A text\n\n![[B]]\n", encoding="utf-8")
            second.write_text("B text\n\n![[A]]\n", encoding="utf-8")
            stats = mdrender.RenderStats()
            out = dialects.resolve_embeds("![[A]]", base=Path(tmp), vault=None, stats=stats)
            self.assertIn("A text", out)
            self.assertIn("B text", out)
            self.assertIn("[embed: A]", out)              # the cycle printed, not looped
            self.assertEqual(stats.embeds, 2)

    def test_a_section_embed(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "N.md").write_text("# One\n\nfirst\n\n# Two\n\nsecond\n",
                                            encoding="utf-8")
            stats = mdrender.RenderStats()
            out = dialects.resolve_embeds("![[N#Two]]", base=Path(tmp), vault=None, stats=stats)
            self.assertIn("second", out)
            self.assertNotIn("first", out)

    def test_a_failed_section_is_not_counted_as_an_embed(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "N.md").write_text("# One\n\nfirst\n", encoding="utf-8")
            stats = mdrender.RenderStats()
            out = dialects.resolve_embeds("![[N#Missing]]", base=Path(tmp), vault=None,
                                          stats=stats)
            self.assertIn("[embed: N#Missing]", out)
            self.assertEqual(stats.embeds, 0)


class DialectBuildTest(DialectTestBase):
    def test_auto_detects_obsidian(self):
        _j, stats, _m, _c = self.build()
        self.assertEqual(stats["dialect"], "obsidian")

    def test_callouts(self):
        _j, stats, markup, _c = self.build()
        self.assertIn('<blockquote data-mdp-role="quote" class="mdp-callout mdp-callout-note">', markup)
        self.assertIn('<p data-mdp-role="paragraph" class="mdp-callout-title">Custom title</p>', markup)
        self.assertIn("Body of the warned callout.", markup)
        self.assertIn("mdp-callout-caution", markup)          # Obsidian's own `[!bug]`
        self.assertEqual(stats["callouts"], 3)
        self.assertEqual(stats["callout_kinds"], {"note": 1, "warning": 1, "caution": 1})

    def test_a_titleless_callout_keeps_its_body_out_of_the_title(self):
        _j, _s, markup, _c = self.build()
        self.assertNotIn('<p data-mdp-role="paragraph" class="mdp-callout-title">A GitHub alert.</p>', markup)
        self.assertIn('<p data-mdp-role="paragraph">A GitHub alert.</p>', markup)

    def test_obsidian_inline_syntax(self):
        _j, stats, markup, _c = self.build()
        self.assertIn('<mark class="mdp-highlight">important phrase</mark>', markup)
        self.assertIn('<span class="mdp-tag">#tag</span>', markup)
        self.assertIn('<span class="mdp-wikilink">Inner</span>', markup)
        self.assertIn('<span class="mdp-wikilink">the section</span>', markup)
        self.assertNotIn("ref1", markup)                      # the block id is scaffolding
        self.assertNotIn("hidden comment", markup)
        self.assertEqual((stats["highlights"], stats["tags"], stats["wikilinks"]),
                         (1, 1, 2))

    def test_github_bits(self):
        _j, _s, markup, _c = self.build()
        self.assertIn('href="https://example.com/x"', markup)
        self.assertIn("<s>struck</s>", markup)

    def test_task_states(self):
        _j, stats, markup, _c = self.build()
        for cls in ("mdp-done-item", "mdp-cancelled-item", "mdp-progress-item",
                    "mdp-question-item"):
            self.assertIn(cls, markup)
        self.assertEqual(stats["tasks"], 5)

    def test_embeds(self):
        _j, stats, markup, _c = self.build()
        self.assertIn("<img", markup)                          # via the normal figure path
        self.assertIn("Text inlined from the embedded note", markup)
        self.assertNotIn("drop this", markup)                  # a comment inside the embed
        self.assertIn("[embed: Nowhere]", markup)
        self.assertIn("[embed: Inner#No Such Section]", markup)
        self.assertEqual(stats["embeds"], 2)
        self.assertEqual(len(stats["embed_warnings"]), 2)

    def test_a_code_fence_keeps_every_construct(self):
        _j, _s, markup, _c = self.build()
        fence = re.search(r'<pre[^>]*class="mdp-code[^"]*"[^>]*><code>(.*?)</code>', markup, re.S)
        self.assertIsNotNone(fence)
        body = fence.group(1)
        for literal in ("==not a highlight==", "%%not a comment%%", "![[not an embed]]",
                        "#notatag"):
            with self.subTest(literal=literal):
                self.assertIn(literal, body)

    def test_python_double_equals_survives(self):
        _j, _s, markup, _c = self.build()
        plain = re.sub(r"<[^>]+>", "", markup)
        self.assertIn("1 == 1", plain)

    def test_typography_is_smart_only_for_obsidian(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.md"
            path.write_text("A -- B said \"this\" ... done\n", encoding="utf-8")
            for flavor, expect_smart in (("obsidian", True), ("commonmark", False)):
                job = presets.default_job()
                job.inputs = [str(path)]
                job.output_dir = tmp
                job.content.markdown_flavor = flavor
                style = get_style(None)
                geom = geometry.resolve(job, style)
                markup, _b, _s = mdrender.build_html(path.read_text(encoding="utf-8"), geom,
                                                     style, job, 10.0, mdrender.RenderStats())
                with self.subTest(flavor=flavor):
                    self.assertEqual("“" in markup or "–" in markup or "…" in markup,
                                     expect_smart)

    def test_commonmark_switches_both_off(self):
        _j, stats, markup, _c = self.build(markdown_flavor="commonmark")
        self.assertNotIn("mdp-callout", markup)
        self.assertNotIn("mdp-highlight", markup)
        self.assertNotIn("mdp-tag", markup)
        self.assertIn("hidden comment", markup)               # printed as written
        self.assertIn("![[Inner]]", markup)
        self.assertEqual(stats["dialect"], "commonmark")

    def test_the_css_defines_every_look_it_uses(self):
        _j, _s, _m, css = self.build()
        for token in (".mdp-callout", ".mdp-callout-note", ".mdp-callout-caution",
                      ".mdp-callout-neutral", ".mdp-tag", ".mdp-wikilink", ".mdp-highlight",
                      ".mdp-box.mdp-cancelled", ".mdp-box.mdp-progress"):
            with self.subTest(token=token):
                self.assertIn(token, css)
        self.assertIn("color-mix(in srgb, var(--mdp-callout-ink", css)

    def test_every_callout_name_maps_to_a_defined_look(self):
        from mdprint.styles import base_css_text
        css = base_css_text()
        for name, look in dialects.CALLOUT_STYLES.items():
            with self.subTest(name=name):
                self.assertIn(look, dialects.CALLOUT_LOOKS)
                self.assertIn(f".mdp-callout-{look}", css)


class CombinedDialectSampleTest(unittest.TestCase):
    def test_sample_exercises_paired_markdown_features(self):
        from mdprint.typesetting import Document

        source = ROOT / "examples" / "github-obsidian-markdown.md"
        job = presets.default_job()
        job.inputs = [str(source)]
        job.renderer = "vivliostyle"
        job.content.markdown_flavor = "both"
        job.content.markdown_math = "mathml"
        job.content.markdown_mermaid = "image"
        style = get_style(job.effective_style_id())
        html, stats = Document(job, source, style, geometry.resolve(job, style)).typeset()
        self.assertEqual(stats["dialect"], "both")
        for feature in ("tables", "tasks", "callouts", "footnotes", "highlights",
                        "wikilinks", "embeds", "comments", "blockrefs", "images"):
            with self.subTest(feature=feature):
                self.assertGreaterEqual(stats[feature], 2)
        for fence in ("geojson", "topojson", "stl"):
            self.assertEqual(html.count(f'data-lang="{fence}"'), 2)
        self.assertGreaterEqual(html.count("<math "), 4)
        self.assertTrue(all(marker in html for marker in ("COMPANION-ONE", "COMPANION-TWO")))
        self.assertTrue(any("missing-first.pdf" in warning for warning in stats["embed_warnings"]))


class DialectPrintTest(DialectTestBase):
    def test_mathml_and_mermaid_image_use_static_print_markup(self):
        self.src.write_text(
            'Area $x^2$.\n\n```mermaid image="shot.png" title="Flow"\ngraph TD\n```\n',
            encoding="utf-8",
        )
        _, stats, html, _ = self.build(markdown_math="mathml", markdown_mermaid="image")
        self.assertIn("<math ", html)
        self.assertIn("<msup>", html)
        self.assertIn(self.dir.resolve().joinpath("shot.png").as_uri(), html)
        self.assertIn("<figcaption>Flow</figcaption>", html)
        self.assertNotIn("graph TD", html)
        self.assertFalse(stats["markdown_warnings"])

    def test_feature_switches_and_code_policies(self):
        self.src.write_text(
            "> [!TIP] An alert\n\n- [x] A task\n\n[[Note|Alias]]\n\n"
            "| A | B |\n| --- | --- |\n| 1 | 2 |\n\n"
            "Inline $x+1$.\n\n```mermaid\ngraph TD\n```\n\n"
            "```ascii\n+---+   +---+\n```\n\n```\nprint(12)\n```\n",
            encoding="utf-8",
        )
        _, stats, html, css = self.build(
            markdown_flavor="both", markdown_alerts=False, markdown_tasks=False,
            markdown_wikilinks=False, markdown_tables=False, markdown_math="report",
            markdown_mermaid="hide", code_auto_language="python", code_block_pt=9,
            code_block_font="Courier, monospace",
        )
        for absent in ("mdp-callout", "mdp-wikilink", "<table", 'type="checkbox"', "graph TD"):
            self.assertNotIn(absent, html)
        self.assertIn("$x+1$", html)
        self.assertEqual(stats["markdown_warnings"], ["Equation printed as source."])
        self.assertRegex(html, r'<pre[^>]*class="mdp-code mdp-(narrow|wide)" data-lang="ascii"')
        self.assertIn('data-lang="python"', html)
        self.assertIn("--mdp-code-size: 9pt", css)
        self.assertIn("--mdp-code-block-font: Courier, monospace", css)

    def test_everything_prints(self):
        import pymupdf as fitz

        from mdprint import pipeline
        job, _stats, _markup, _css = self.build()
        result = pipeline.build_job(job)[0]
        doc = fitz.open(result.print_pdf)
        try:
            # Column wrapping can split a phrase across extracted PDF lines.
            text = " ".join(" ".join(page.get_text() for page in doc).split())
        finally:
            doc.close()
        for needle in ("A GitHub alert.", "Custom title", "important phrase", "#tag",
                       "Text inlined from the embedded note", "struck", "Missing:"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        for absent in ("hidden comment", "ref1", "%%not a comment%%"):
            with self.subTest(absent=absent):
                if absent.startswith("%%"):
                    self.assertIn(absent, text)               # the fence keeps it
                else:
                    self.assertNotIn(absent, text)


if __name__ == "__main__":
    unittest.main()
