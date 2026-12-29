"""Golden-PDF regression suite: a small corpus of Markdown built into real PDFs.

Four classes of defect reached the tree in one session that a *text-level* test missed
completely: a ``Table:`` caption printed twice, a floated span silently dropped from the
page, a ``{page}`` token that double-counted the offset, and a chapter map that stopped at
the last heading.  A test that only inspects the HTML cannot see any of them, because the
PDF stage — typesetting, stamping, imposition — is exactly where they appear.

So each golden is built in two modes (``pages`` and ``labels`` at eight per sheet) and the
*summary* of the resulting PDF is compared against a stored expectation rather than its
bytes: the page count, the extracted text (runs of whitespace collapsed, first 2000
characters), how often the golden's distinctive word appears, and the number of vector
drawings on page 1.  That combination catches a doubled caption, a dropped span, a lost or
added guide line and a page pulled onto the wrong sheet.

Generate the expectations from a known-good tree (never by hand)::

    MDPRINT_UPDATE_GOLDEN=1 python -m unittest tests.test_golden_pdfs

A normal run compares and fails with a readable diff of the first differing line.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

GOLDEN = Path(__file__).resolve().parent / "golden"
EXPECTED = GOLDEN / "expected"
UPDATE = os.environ.get("MDPRINT_UPDATE_GOLDEN") == "1"

#: how far the extracted text is trimmed before it is compared (characters).
TEXT_LIMIT = 2000
#: the width the text is wrapped to when a difference is reported, so the diff is line-based.
DIFF_WIDTH = 100
#: one distinctive word per golden, counted in the extracted text — this is what a doubled
#: caption or a duplicated paragraph trips.  Words are invented and case-insensitive so that a
#: style which upper-cases a heading still counts the same.
#:
#: key is the fixture stem (``tests/golden/<stem>.md``); ``content`` sets ``Job.content`` (both
#: modes), ``content_pages`` / ``content_labels`` add settings for one mode only, and ``sheet``
#: sets ``Job.sheet``.  A setting that only makes sense on a full page (a wide margin, for one)
#: must stay out of ``content``: the ``labels`` card is a 52 mm cell, and a 40 mm margin there
#: makes the page size unsolvable.
FIXTURES: dict[str, dict] = {
    "01_plain": {"word": "Nimbuswalk"},
    "02_table_caption": {"word": "NEBULA-7"},
    "03_code_lines": {"word": "SCANFENCE", "content": {"code_line_numbers": True}},
    "04_image_caption": {"word": "RIDGEMARK"},
    "05_footnotes": {"word": "FOOTMINT"},
    "06_figrefs": {"word": "BENCHMARK47", "content": {"caption_numbers": "document"}},
    "07_frontmatter": {"word": "TITLEBANNER"},
    "08_running_head": {
        # the marker lives on page 1 so that both the full document and the labels card (which
        # is page 1 repeated) count it; a marker on a later page would leave the labels mode
        # counting zero and proving nothing.
        "word": "HEADMARK",
        # a big enough type that the small fixture spans pages, and a break per chapter: together
        # they put a page *after* the last heading, which is exactly where the chapter map used
        # to stop.  Both are full-page settings, so they stay out of the labels card, whose cell
        # is a 52 mm sliver — type this large there fragments every word.
        "content": {"caption_numbers": "section", "chapter_breaks": True},
        "content_pages": {"body_size_pt": 24.0, "margins_mm": [40, 40, 40, 40]},
        "sheet": {"running_head": "{chapter} \u00b7 {page}/{pages}",
                  "running_head_position": "header-center"},
    },
}

#: (mode name, sheet overrides).  ``labels`` is the eight-up grid the task asks for.
MODES: tuple[tuple[str, dict], ...] = (
    ("pages", {}),
    ("labels", {"pages_per_sheet": 8}),
)


def collapse(text: str) -> str:
    """Every run of whitespace becomes a single space, then the result is trimmed."""
    return re.sub(r"\s+", " ", text).strip()


def summarise(pdf_path: str | Path, word: str) -> dict:
    """The four things a golden checks, read off a built PDF with PyMuPDF."""
    import pymupdf as fitz

    doc = fitz.open(pdf_path)
    try:
        pages = doc.page_count
        raw = "\n".join(page.get_text() for page in doc)
        drawings = len(doc[0].get_drawings()) if pages else 0
    finally:
        doc.close()
    return {
        "pages": pages,
        "drawings": drawings,                       # vector paths on page 1 (guides, rules …)
        "word_count": raw.lower().count(word.lower()),
        "text": collapse(raw)[:TEXT_LIMIT],
    }


def build(stem: str, spec: dict, mode: str, sheet_extra: dict, outdir: str) -> str:
    """Build one golden in one mode into ``outdir``; return the print PDF's path."""
    from mdprint import pipeline, presets

    job = presets.default_job()
    # The golden corpus was generated with the classic two-column look; keep the
    # baseline pinned so a change to the app's default format preset does not
    # silently reflow the reference PDFs.
    job.content.columns = 2
    # The stored expectations are Chromium output.  Leaving the renderer on "auto"
    # lets a transient warm-browser failure fall back to WeasyPrint, whose
    # hyphenation changes the extracted text and page count under load.
    job.renderer = "chromium"
    job.mode = mode
    settings = dict(spec.get("content") or {})
    settings.update(spec.get(f"content_{mode}") or {})     # a per-mode override wins
    for key, value in settings.items():
        setattr(job.content, key, value)
    sheet = {"sheet_identify": "off", **(spec.get("sheet") or {})}
    sheet.update(sheet_extra)
    for key, value in sheet.items():
        setattr(job.sheet, key, value)
    job.inputs = [str(GOLDEN / f"{stem}.md")]
    job.output_dir = outdir
    result = pipeline.build_job(job, progress=lambda *_a: None)[0]
    if not result.print_pdf:
        raise AssertionError(f"{stem}/{mode}: build produced no PDF ({result.warnings})")
    return result.print_pdf


def _wrapped(text: str) -> list[str]:
    return textwrap.wrap(text, width=DIFF_WIDTH) or [""]


def text_diff(expected: str, got: str) -> str:
    """The first differing line, spelled out, plus a short unified diff of the rest."""
    left, right = _wrapped(expected), _wrapped(got)
    for index, (a, b) in enumerate(zip(left, right)):
        if a != b:
            head = (f"first differing line {index + 1}:\n"
                    f"  expected: {a}\n"
                    f"       got: {b}")
            break
    else:
        head = (f"texts share every wrapped line but differ in length: "
                f"expected {len(expected)} chars, got {len(got)}")
    diff = difflib.unified_diff(left, right, fromfile="expected", tofile="got",
                                lineterm="", n=1)
    return head + "\n--- unified diff ---\n" + "\n".join(list(diff)[:24])


class GoldenPdfTest(unittest.TestCase):
    """Build every golden in both modes and hold its summary against the stored one."""

    def test_every_golden_matches_its_expectation(self):
        from mdprint import render

        if render.find_browser() is None:
            self.skipTest("golden PDFs require Chromium/Edge")
        sources = sorted(p.stem for p in GOLDEN.glob("*.md"))
        self.assertEqual(
            sources, sorted(FIXTURES),
            "tests/golden/*.md and the FIXTURES table have drifted apart — every golden "
            "needs an entry (with its distinctive word) or it is silently untested")
        for stem in sources:
            spec = FIXTURES[stem]
            with self.subTest(fixture=stem):
                self._check_one(stem, spec)

    def _check_one(self, stem: str, spec: dict) -> None:
        got: dict[str, dict] = {}
        with tempfile.TemporaryDirectory(prefix=f"mdp-golden-{stem}-") as tmp:
            for mode, sheet_extra in MODES:
                got[mode] = summarise(build(stem, spec, mode, sheet_extra, tmp), spec["word"])

        path = EXPECTED / f"{stem}.json"
        if UPDATE:
            EXPECTED.mkdir(parents=True, exist_ok=True)
            payload = {"word": spec["word"], "modes": got}
            path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8")
            return
        if not path.is_file():
            self.fail(f"no expectation for {stem} at {path}: generate it with "
                      "MDPRINT_UPDATE_GOLDEN=1 python -m unittest tests.test_golden_pdfs")
        expected = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(expected.get("word"), spec["word"],
                         f"{stem}: the stored expectation was written for a different word")
        self._compare(stem, spec["word"], expected.get("modes") or {}, got)

    def _compare(self, stem: str, word: str, expected: dict, got: dict) -> None:
        for mode, _extra in MODES:
            exp = expected.get(mode)
            self.assertIsNotNone(exp, f"{stem}/{mode}: expectation for this mode is missing")
            cur = got[mode]
            self.assertEqual(exp["pages"], cur["pages"],
                             f"{stem}/{mode}: page count changed ({exp['pages']} \u2192 "
                             f"{cur['pages']})")
            self.assertEqual(exp["drawings"], cur["drawings"],
                             f"{stem}/{mode}: vector drawings on page 1 changed "
                             f"({exp['drawings']} \u2192 {cur['drawings']}) — a guide or rule "
                             "was added or dropped")
            self.assertEqual(exp["word_count"], cur["word_count"],
                             f"{stem}/{mode}: {word!r} appears {exp['word_count']} times in the "
                             f"expectation but {cur['word_count']} now — a caption, note or "
                             "span is printed twice (or was lost)")
            if exp["text"] != cur["text"]:
                self.fail(f"{stem}/{mode}: extracted text changed\n"
                          + text_diff(exp["text"], cur["text"]))


if __name__ == "__main__":
    unittest.main()
