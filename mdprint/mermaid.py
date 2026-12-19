"""Render Mermaid fences to cached static SVG with an offline Mermaid CLI.

The CLI (``mmdc`` from ``@mermaid-js/mermaid-cli``) is discovered from
``MDPRINT_MERMAID_CLI`` or PATH.  Generated SVGs are cached by source + CLI path, so
repeated builds and proof comparisons reuse the same diagram without invoking Node.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

from .cache import cache_dir


class MermaidError(RuntimeError):
    """Mermaid source could not be rendered offline."""


def find_cli() -> str:
    explicit = (os.environ.get("MDPRINT_MERMAID_CLI") or os.environ.get("MERMAID_CLI") or "").strip()
    if explicit:
        candidate = Path(explicit).expanduser()
        if candidate.is_file():
            return str(candidate)
        found = shutil.which(explicit)
        if found:
            return found
        return ""
    for name in ("mmdc", "mmdc.cmd", "mmdc.exe", "mmdc.bat"):
        found = shutil.which(name)
        if found:
            return found
    return ""


def render(source: str, *, cli: str = "", timeout: int = 90) -> Path:
    """Render Mermaid source to a cached SVG file; raise MermaidError on failure."""
    text = str(source or "").strip("\n")
    if not text.strip():
        raise MermaidError("Empty Mermaid block.")
    executable = cli or find_cli()
    if not executable:
        raise MermaidError(
            "Mermaid CLI (mmdc) not found; install @mermaid-js/mermaid-cli or set MDPRINT_MERMAID_CLI.")
    digest = hashlib.sha256(f"{executable}\0{text}".encode("utf-8")).hexdigest()[:24]
    folder = cache_dir() / "mermaid"
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / f"{digest}.svg"
    if output.is_file() and output.stat().st_size > 0:
        return output
    source_file = folder / f"{digest}.mmd"
    source_file.write_text(text + "\n", encoding="utf-8")
    try:
        subprocess.run(
            [executable, "-i", str(source_file), "-o", str(output), "-b", "transparent"],
            check=True, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as error:
        raise MermaidError(f"Mermaid CLI not executable: {executable}") from error
    except subprocess.TimeoutExpired as error:
        raise MermaidError(f"Mermaid CLI timed out after {timeout}s.") from error
    except subprocess.CalledProcessError as error:
        detail = " ".join((error.stderr or error.stdout or "").split())[-240:]
        raise MermaidError(f"Mermaid CLI failed: {detail or 'exit code ' + str(error.returncode)}") from error
    except OSError as error:
        raise MermaidError(f"Could not run Mermaid CLI: {error}") from error
    if not output.is_file() or output.stat().st_size == 0:
        raise MermaidError("Mermaid CLI produced no SVG output.")
    return output
