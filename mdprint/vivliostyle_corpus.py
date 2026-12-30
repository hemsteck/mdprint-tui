"""Vivliostyle live-runtime regression corpus; skips honestly when runtime missing."""

from __future__ import annotations

import shutil
from pathlib import Path

from . import pipeline, presets, vivliostyle
from . import vivliostyle_hardening as vh


def runtime_available():
    return bool(shutil.which("vivliostyle"))


def markdown_corpus_document():
    return (
        "# Regression corpus proof\n\n## Headings and bookmarks\n\nSection text.\n\n"
        "Body with margin note.^^[Corpus margin note.]\n\n"
        '```python\nprint("' + "x" * 90 + '")\n```\n\n## Second chapter\n\nClosing text.\n'
    )


def html_corpus_fixture():
    return (
        '''<!doctype html><html><head><meta charset="utf-8"><title>Corpus fixture</title>
<style>@page{size:148mm 210mm;margin:15mm}</style></head><body>
<h1 id="top">Regression fixture</h1>
<div data-mdp-sized="true"><p>Outer</p><div data-mdp-sized="true"><p>Nested</p></div></div>
<table><thead><tr><th>Group</th><th>Value</th></tr></thead><tbody>
<tr><td rowspan="2">A</td><td>one</td></tr><tr><td>two</td></tr>
<tr><td rowspan="9">Overflow</td><td>three</td></tr></tbody></table>
<pre class="mdp-code">print("'''
        + "x" * 70
        + '")</pre></body></html>'
        ""
    )


def run_corpus(workdir, timeout=120):
    """Build/audit corpus cases through real Vivliostyle; returns honest skipped status when missing."""
    result = {"runtime": runtime_available(), "cases": [], "summary": ""}
    if not result["runtime"]:
        result["summary"] = "skipped: vivliostyle runtime not found"
        return result
    root = Path(workdir)
    root.mkdir(parents=True, exist_ok=True)
    # Case 1: pipeline Markdown build (bookmarks, sidenote margins, baseline, code lines).
    md = root / "corpus.md"
    md.write_text(markdown_corpus_document(), encoding="utf-8")
    job = presets.default_job()
    job.renderer = "vivliostyle"
    job.inputs = [str(md)]
    job.out = str(root / "out")
    job.content.sidenotes = True
    job.content.columns = 1
    job.content.sidenote_width_mm = 30.0
    job.content.baseline_grid_mm = 3.586
    job.content.body_size_pt = 9.0
    job.content.leading = 1.13
    job.content.margins_mm = [25.0, 45.0, 25.0, 45.0]
    built = pipeline.build_job(job)[0]
    hardening = built.stats.get("vivliostyle_hardening") or {}
    by_code = {item["code"]: item["severity"] for item in hardening.get("findings", [])}
    result["cases"].append(
        {
            "name": "pipeline-bookmarks-sidenotes-baseline-code",
            "pages": getattr(built, "logical_pages", 0),
            "findings": by_code,
            "passed": by_code.get("bookmarks") == "pass"
            and by_code.get("sidenote-margins") == "pass"
            and by_code.get("baseline") == "pass",
        }
    )
    # Case 2: raw HTML fixture rendered directly (nested sizing, merged cells, code-lines).
    html = root / "fixture.html"
    html.write_text(html_corpus_fixture(), encoding="utf-8")
    pdf = root / "fixture.pdf"
    rendered = vivliostyle.render_pdf(html, pdf, timeout=timeout)
    findings = vh.audit_vivliostyle(
        html.read_text(encoding="utf-8"), pdf_path=Path(rendered.get("path", pdf))
    )
    by_code = {item["code"]: item["severity"] for item in findings}
    result["cases"].append(
        {
            "name": "html-merged-cells-nested-sizing-code",
            "pdf": str(rendered.get("path", pdf)),
            "findings": by_code,
            "passed": by_code.get("nested-sizing") == "warning"
            and by_code.get("merged-cells") == "warning"
            and by_code.get("code-lines") == "info",
        }
    )
    passed = sum(1 for case in result["cases"] if case["passed"])
    result["summary"] = f"{passed}/{len(result['cases'])} Vivliostyle corpus case(s) passed"
    return result


__all__ = ["html_corpus_fixture", "markdown_corpus_document", "run_corpus", "runtime_available"]
