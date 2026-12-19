"""Local Vivliostyle CLI discovery and PDF rendering."""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import unicodedata
from collections import Counter
from concurrent.futures import CancelledError
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import monotonic

import pymupdf as fitz

from . import pdfops, render


def runtime(browser=None) -> tuple[list[str], Path]:
    staged = os.environ.get("MDPRINT_VIVLIOSTYLE_BUNDLE")
    if staged:
        bundle = Path(staged).expanduser()
    else:
        bundle = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / "vivliostyle"
    node = bundle / ("node.exe" if os.name == "nt" else "node")
    entry = bundle / "node_modules/@vivliostyle/cli/dist/cli.js"
    bundled_browser = bundle / "browser" / ("chrome.exe" if os.name == "nt" else "chrome")
    cli = os.environ.get("MDPRINT_VIVLIOSTYLE")
    if not cli and node.is_file() and entry.is_file():
        command = [str(node), str(entry)]
    else:
        executable = shutil.which(cli or "vivliostyle")
        if not executable:
            raise RuntimeError("Vivliostyle is unavailable. Use the bundled desktop app or set MDPRINT_VIVLIOSTYLE.")
        command = [executable]
    chosen = browser or os.environ.get("MDPRINT_VIVLIOSTYLE_BROWSER")
    if chosen:
        executable_browser = render.find_browser(chosen)
    elif bundled_browser.is_file():
        executable_browser = bundled_browser
    else:
        executable_browser = render.find_browser()
    if not executable_browser:
        raise RuntimeError("Vivliostyle needs a local Chromium browser. Set MDPRINT_VIVLIOSTYLE_BROWSER.")
    return command, executable_browser


def fingerprint():
    command, browser = runtime()
    files = []
    for path in [*command, browser]:
        target = Path(path).resolve()
        stat = target.stat()
        files.append((str(target), stat.st_size, stat.st_mtime_ns))
    return tuple(files)


def _run(command, source, target, browser, timeout, cancelled):
    command = [*command, "build", str(source), "-o", str(target), "--single-doc", "--no-vite-config-file",
               "--host", "127.0.0.1", "--executable-browser", str(browser),
               "--viewer-param", "allowScripts=false", "--timeout", str(max(1, int(timeout)))]
    stop_at = monotonic() + timeout + 5
    with subprocess.Popen(command, cwd=source.parent, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, encoding="utf-8", errors="replace", start_new_session=os.name != "nt") as process:
        try:
            while True:
                if cancelled and cancelled():
                    raise CancelledError()
                if monotonic() >= stop_at:
                    raise RuntimeError(f"Vivliostyle exceeded the {timeout:g}s render limit.")
                try:
                    stdout, stderr = process.communicate(timeout=0.25)
                    break
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if process.poll() is None:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                    if process.poll() is None:
                        process.kill()
                else:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
    if process.returncode or not target.is_file() or not target.stat().st_size:
        details = (stderr.strip() or stdout.strip())[-1600:]
        raise RuntimeError(f"Vivliostyle failed to create a PDF. {details}")
    return stderr


def check_float_pages(pdf, prefix, numbers, *, strip=False):
    locations = {}
    for page in pdf:
        for link in page.get_links():
            uri = link.get("uri") or ""
            if uri.startswith(prefix):
                locations[uri.removeprefix(prefix)] = page.number
                if strip:
                    page.delete_link(link)
    for number in numbers:
        anchor, table, end = (locations.get(f"{number}/{role}") for role in ("anchor", "table", "end"))
        if anchor is None or table is None or end != table or not 0 <= table - anchor <= 1:
            return False
    return True


def render_pdf(source: Path, target: Path, *, browser=None, timeout=420, cancelled=None):
    from .flow import FLOAT_LINK

    command, executable_browser = runtime(browser)
    source, target = source.resolve(), target.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    stderr = _run(command, source, target, executable_browser, timeout, cancelled)
    html = source.read_text(encoding="utf-8")
    numbers = re.findall(r'href="' + re.escape(FLOAT_LINK) + r'(\d+)/anchor"', html)
    if numbers:
        with pdfops.open_pdf(target) as pdf:
            placement_ok = check_float_pages(pdf, FLOAT_LINK, numbers)
        if not placement_ok or inspect_content(html, target):
            inline = html.replace("</head>", "<style>.mdp-fluid-float {float:none!important}</style></head>", 1)
            # Keep the fallback source alongside the original so relative assets resolve identically.
            with NamedTemporaryFile(dir=source.parent, suffix=".html", delete=False) as file:
                file.write(inline.encode("utf-8"))
                fallback = Path(file.name)
            try:
                with TemporaryDirectory(dir=target.parent) as temp:
                    alternative = Path(temp) / "inline.pdf"
                    stderr = _run(command, fallback, alternative, executable_browser, timeout, cancelled)
                    alternative.replace(target)
            finally:
                fallback.unlink(missing_ok=True)
        with pdfops.open_pdf(target) as pdf:
            check_float_pages(pdf, FLOAT_LINK, numbers, strip=True)
            pdf.saveIncr()
    with pdfops.open_pdf(target) as pdf:
        creator = pdf.metadata.get("creator", "")
        version = re.search(r"Vivliostyle\.js ([^;]+)", creator)
    engine = f"Vivliostyle {version[1]}" if version else "Vivliostyle"
    return {"engine": engine, "path": target, "bytes": target.stat().st_size, "stderr": stderr}


def inspect_content(html: str, path: Path) -> list[tuple[int | None, str]]:
    """Report likely loss using page boxes, tagged table rows, and text coverage."""
    from .measure import DocumentParser, elements

    def letters(text):
        return Counter(letter for letter in unicodedata.normalize("NFKC", text).casefold() if letter.isalnum())

    findings = []
    expected = len(re.findall(r"<tr(?:\s[^>]*|)>", html, re.IGNORECASE))
    parser = DocumentParser()
    parser.feed(html)
    parser.close()
    body = next(elements(parser.root, {"body"}), None)
    expected_text = letters(body.text()) if body else Counter()
    code = [node for node in elements(parser.root, {"pre"})
            if "mdp-code" in node.attrs.get("class", "").split()]

    def compact(text):
        return "".join(unicodedata.normalize("NFKC", text).split())

    with pdfops.open_pdf(path) as pdf:
        found_text = Counter()
        printed_lines = Counter()
        for page in pdf:
            bounds = fitz.Rect(page.rect)
            bounds += (-1, -1, 1, 1)
            extracted = page.get_text()
            found_text.update(letters(extracted))
            if code:
                printed_lines.update(compact(line) for line in extracted.splitlines())
            if any(not bounds.contains(fitz.Rect(word[:4]))
                   for word in page.get_text("words", clip=fitz.INFINITE_RECT())):
                findings.append((page.number, f"Reading page {page.number + 1} has text outside its page box."))
        if expected and pdf.xref_get_key(pdf.pdf_catalog(), "StructTreeRoot")[0] == "xref":
            actual = sum(pdf.xref_get_key(xref, "S") == ("name", "/TR")
                         for xref in range(1, pdf.xref_length()))
            if actual < expected:
                findings.append((None, f"Vivliostyle tagged {actual} of {expected} expected table rows. "
                                       "Check the tables in this proof."))
        # For unwrapped code, even missing punctuation matters. Compare
        # complete extracted lines, allowing PDF span boundaries within a line.
        if code:
            for index, pre in enumerate(code, 1):
                if "mdp-wrap" in pre.attrs["class"].split():
                    continue
                lines = [compact(line) for line in pre.text().splitlines()]
                missing = []
                for i, line in enumerate(lines, 1):
                    if line and printed_lines[line]:
                        printed_lines[line] -= 1
                    elif line:
                        missing.append(i)
                if missing:
                    findings.append((None, f"Code block {index} · line {missing[0]} could not be verified in full "
                                           f"({len(missing)} unverified). Check for clipping or font substitution."))
        incomplete = sum((expected_text - found_text).values())
        if incomplete:
            findings.append((None, f"The PDF has fewer extractable letters or digits than the rendered source "
                                   f"({incomplete} missing by character count). Check for hidden or clipped content."))
    return findings
