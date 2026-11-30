#!/usr/bin/env python3
"""Self-check for the mdprint selectable stylesheets.

For every style listed in mdprint/styles/catalog.json this script

  1. reads 00_base.css + the style file and wraps a fixed, realistic HTML
     sample in a doctype document with an injected literal @page rule;
  2. renders that document twice with headless Edge -- once at A7
     (74.25mm x 105mm) and once at A4 (210mm x 297mm) -- into per-style PDFs;
  3. asserts each PDF exists, is > 2 KB and has >= 1 page of the exact page
     size, then reports the page count and the first 40 characters of text;
  4. fails loudly (non-zero exit) if a render is missing/empty or if a style
     file contains @page, @import, !important on a --mdp variable, or px units.

Run:  python tools/check_styles.py
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STYLES = ROOT / "mdprint" / "styles"
BASE = STYLES / "00_base.css"
CATALOG = STYLES / "catalog.json"

EDGE = os.environ.get(
    "MDPRINT_EDGE",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
)
SCRATCH = Path(os.environ.get(
    "MDPRINT_SCRATCH",
    r"C:\Users\Administrator\AppData\Local\hermes\cache\scratch",
)) / "mdprint_styles_check"

SIZES = (("A7", 74.25, 105.0), ("A4", 210.0, 297.0))
PT_PER_MM = 72.0 / 25.4
SIZE_TOL_PT = 2.0
MIN_PDF_BYTES = 2048

EXPECTED_IDS = [
    "01-ieee-compact", "02-blueprint-nested", "03-ledger-mono", "04-signal-matrix",
    "05-journal-serif", "06-gazette-four", "07-pocket-reader", "08-atlas-marginalia",
    "09-swiss-minimal", "10-hairline-grid", "11-condensed-index", "12-tabular-report",
    "13-zine-punk", "14-flashcard-large", "15-terminal-sheet", "16-boxed-modular",
]

# --- fixed, realistic content sample -----------------------------------------
CODE_LINE = "+" + "-" * 58 + "+"          # exactly 60 characters


def sample_html() -> str:
    return f"""<main>
<h1>Signal Integrity in Dense Interconnects</h1>
<p>The receiver samples the channel twice per symbol interval, so the
<strong>timing margin</strong> is bounded by the eye opening rather than the raw
bit rate. See the <a href="#method">method</a>, where
<code>slack = T - t_setup</code> is derived.</p>
<h2>Measurement Setup</h2>
<p>Each lane was driven by a pseudo-random binary sequence and captured for
<em>ten seconds</em> at 32 GS/s across the full connector stack.</p>
<h3>Calibration</h3>
<ul>
<li>Reference plane de-embedded to the probe tip</li>
<li>Skew trimmed to under two picoseconds
<ul><li>per-lane delay matched</li><li>common clock shared</li></ul>
</li>
<li>Noise floor held below -50 dBm</li>
</ul>
<h3>Procedure</h3>
<ol>
<li>Align the trigger to the first edge</li>
<li>Average over 1024 acquisitions</li>
<li>Store the raw and equalised traces</li>
</ol>
<table>
<thead><tr><th>Lane</th><th class="mdp-num">Rate (GS/s)</th><th class="mdp-num">Eye (mV)</th></tr></thead>
<tbody>
<tr><td>0</td><td class="mdp-num">32.0</td><td class="mdp-num">210</td></tr>
<tr><td>1</td><td class="mdp-num">31.8</td><td class="mdp-num">198</td></tr>
<tr><td>2</td><td class="mdp-num">32.1</td><td class="mdp-num">205</td></tr>
</tbody>
</table>
<pre class="mdp-code"><code>{CODE_LINE}
|  CH0 ##################################### 01234567 |
{CODE_LINE}</code></pre>
<blockquote><p>The eye closes fastest at the far-end connector, not at the
transmitter.</p><cite>&mdash; Lab note 12</cite></blockquote>
<hr>
<ul>
<li class="mdp-task"><span class="mdp-box"></span>Recalibrate the fixture</li>
<li class="mdp-task mdp-done-item"><span class="mdp-box mdp-done"></span>Register the sample</li>
</ul>
<p>Inline <code>const bitrate = 32e9;</code> stays monospaced for alignment.</p>
</main>
"""


def build_document(base_css: str, style_css: str, size_mm: tuple[float, float]) -> str:
    w, h = size_mm
    page = f"@page {{ size: {w}mm {h}mm; margin: 3mm; }}"
    return (
        "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        f"<style>\n{page}\n{base_css}\n{style_css}\n</style>\n</head>\n<body>\n"
        f"{sample_html()}</body>\n</html>\n"
    )


# --- static CSS checks -------------------------------------------------------
def strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def static_checks(css: str) -> list[str]:
    errs: list[str] = []
    clean = strip_comments(css)

    if "@page" in clean.lower():
        errs.append("contains an @page rule")
    if "@import" in clean.lower():
        errs.append("contains @import")

    # px units
    if re.search(r"[0-9.]+px", clean, re.I) or re.search(r"(?<![a-z0-9])px(?![a-z0-9])", clean, re.I):
        errs.append("uses px units")

    # !important on a variable-driven declaration
    for decl in re.split(r"[;{}]", clean):
        low = decl.lower()
        if "!important" in low and ("var(--mdp" in decl or "--mdp-" in decl):
            errs.append("!important on a --mdp variable declaration")
            break

    # gross syntax balance
    if clean.count("{") != clean.count("}"):
        errs.append("unbalanced braces")
    if clean.count("(") != clean.count(")"):
        errs.append("unbalanced parentheses")

    return errs


# --- rendering ---------------------------------------------------------------
def render(html_path: Path, pdf_path: Path, ud_dir: Path, size_mm) -> tuple[bool, str]:
    ud_dir.mkdir(parents=True, exist_ok=True)
    if pdf_path.exists():
        try:
            pdf_path.unlink()
        except OSError:
            pass
    uri = "file:///" + html_path.resolve().as_posix()
    cmd = [
        EDGE,
        "--headless",
        "--disable-gpu",
        "--no-first-run",
        "--no-pdf-header-footer",
        "--allow-file-access-from-files",
        "--run-all-compositor-stages-before-draw",
        "--virtual-time-budget=6000",
        f"--user-data-dir={ud_dir}",
        f"--print-to-pdf={pdf_path}",
        uri,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired:
        return False, "edge timed out"
    if not pdf_path.exists():
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-3:]
        return False, "no PDF written" + (" :: " + " | ".join(tail) if tail else "")
    if pdf_path.stat().st_size < MIN_PDF_BYTES:
        return False, f"PDF too small ({pdf_path.stat().st_size} bytes)"
    return True, ""


def inspect_pdf(pdf_path: Path, size_mm) -> tuple[bool, str, int, str]:
    try:
        import pymupdf as fitz
    except ImportError:  # pragma: no cover
        import fitz
    exp_w = size_mm[0] * PT_PER_MM
    exp_h = size_mm[1] * PT_PER_MM
    try:
        doc = fitz.open(pdf_path)
    except Exception as exc:  # noqa: BLE001
        return False, f"cannot open PDF: {exc}", 0, ""
    try:
        if doc.page_count < 1:
            return False, "PDF has no pages", 0, ""
        page = doc.load_page(0)
        rect = page.rect
        if abs(rect.width - exp_w) > SIZE_TOL_PT or abs(rect.height - exp_h) > SIZE_TOL_PT:
            return (False,
                    f"page size {rect.width:.1f}x{rect.height:.1f}pt != "
                    f"{exp_w:.1f}x{exp_h:.1f}pt", doc.page_count, "")
        text = re.sub(r"\s+", " ", page.get_text()).strip()
        return True, "", doc.page_count, text[:40]
    finally:
        doc.close()


# --- catalog -----------------------------------------------------------------
REQUIRED_FIELDS = {"id", "name", "family", "file", "description", "face",
                   "usage", "density", "tags", "default_columns"}


def load_catalog() -> tuple[list[dict], list[str]]:
    errs: list[str] = []
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    if not isinstance(data, list) or len(data) != 16:
        errs.append(f"catalog must be a JSON array of 16 entries (got {len(data)})")
        return data, errs
    ids = [e.get("id") for e in data]
    if ids != EXPECTED_IDS:
        errs.append(f"catalog ids/order wrong:\n  got      {ids}\n  expected {EXPECTED_IDS}")
    for e in data:
        missing = REQUIRED_FIELDS - set(e)
        if missing:
            errs.append(f"{e.get('id')}: catalog entry missing {sorted(missing)}")
        if len(e.get("description", "")) > 110:
            errs.append(f"{e.get('id')}: description > 110 chars")
        if e.get("file") != f"{e.get('id')}.css":
            errs.append(f"{e.get('id')}: file must be '{e.get('id')}.css'")
        if not (1 <= int(e.get("density", 0)) <= 5):
            errs.append(f"{e.get('id')}: density must be 1..5")
        if not isinstance(e.get("tags"), list) or not e.get("tags"):
            errs.append(f"{e.get('id')}: tags must be a non-empty list")
    return data, errs


def main() -> int:
    if not BASE.exists():
        print(f"FATAL: base stylesheet missing: {BASE}")
        return 2

    base_css = BASE.read_text(encoding="utf-8")
    catalog, cat_errs = load_catalog()

    failures: list[str] = list(cat_errs)
    rows: list[tuple[str, str, int, str]] = []

    print("=" * 78)
    print("mdprint style self-check")
    print("=" * 78)
    for err in cat_errs:
        print(f"  CATALOG  {err}")

    for entry in catalog:
        sid = entry.get("id", "?")
        fname = entry.get("file", f"{sid}.css")
        path = STYLES / fname
        file_errs: list[str] = []

        if not path.exists():
            file_errs.append("style file missing")
            style_css = ""
        else:
            style_css = path.read_text(encoding="utf-8")
            file_errs += static_checks(style_css)

        for e in file_errs:
            failures.append(f"{sid}: {e}")

        print(f"\n{'-' * 78}\n{sid}  ({fname})  static: "
              f"{'OK' if not file_errs else 'FAIL: ' + '; '.join(file_errs)}")

        if not style_css:
            continue

        for label, w_mm, h_mm in SIZES:
            size_mm = (w_mm, h_mm)
            html_path = SCRATCH / f"{sid}.{label}.html"
            pdf_path = SCRATCH / f"{sid}.{label}.pdf"
            ud_dir = SCRATCH / f"ud-{sid}-{label}"
            html_path.parent.mkdir(parents=True, exist_ok=True)
            html_path.write_text(build_document(base_css, style_css, size_mm),
                                 encoding="utf-8")

            ok, msg = render(html_path, pdf_path, ud_dir, size_mm)
            if not ok:
                failures.append(f"{sid} [{label}]: {msg}")
                print(f"   {label}: FAIL  {msg}")
                continue

            ok, msg, pages, text = inspect_pdf(pdf_path, size_mm)
            if not ok:
                failures.append(f"{sid} [{label}]: {msg}")
                print(f"   {label}: FAIL  {msg}")
                continue

            rows.append((sid, label, pages, text))
            print(f"   {label}: OK  pages={pages}  text=\"{text}\"")

    print("\n" + "=" * 78)
    print("RESULT TABLE (page counts)")
    print("=" * 78)
    by_style: dict[str, dict[str, int]] = {}
    for sid, label, pages, _ in rows:
        by_style.setdefault(sid, {})[label] = pages
    print(f"{'style':<22}{'A7':>6}{'A4':>6}")
    for sid in EXPECTED_IDS:
        got = by_style.get(sid, {})
        print(f"{sid:<22}{got.get('A7', '-'):>6}{got.get('A4', '-'):>6}")

    print("=" * 78)
    if failures:
        print(f"FAILED ({len(failures)}):")
        for f in failures:
            print(f"  - {f}")
        return 1
    print(f"ALL {len(EXPECTED_IDS)} STYLES PASS in both A7 and A4.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
