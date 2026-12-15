"""Full print-sheet preview of ALL inputs combined, cached by content and settings.

The live 1:1 pane shows one logical page (columns applied, no imposition); the main
preview shows the complete imposed print sheets of every input file concatenated in
list order — the same build path a real print gets, written into the scratch cache so
an unchanged document/settings combination costs nothing on the next edit.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from . import merge, pipeline
from .spec import Job
from .styles import Style, get_style


@dataclass(frozen=True)
class FullPreview:
    print_pdf: Path
    reader_pdf: Path | None
    logical_pages: int
    sheets: int
    cached: bool
    workdir: Path


def preview_key(job: Job, style: Style) -> str:
    """Stable key over every source's path/size/mtime plus the full job and style id."""
    parts = [job.to_json(), style.id]
    for raw in job.inputs:
        path = Path(raw).expanduser()
        try:
            stat = path.stat()
            parts.append(f"{path}|{stat.st_size}|{stat.st_mtime_ns}")
        except OSError:
            parts.append(f"{path}|missing")
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:16]


def _find_print(workdir: Path) -> Path | None:
    candidates = [p for p in workdir.glob("printpreview*.pdf")
                  if "_Leseseiten" not in p.stem]
    return candidates[0] if candidates else None


def render_full_preview(job: Job, *, style: Style | None = None,
                        cache_dir: str | Path | None = None,
                        progress=None) -> FullPreview:
    """Render (or reuse) the full print-sheet preview of all inputs combined.

    Always combines every input, regardless of `job.combine`: the preview shows the
    whole publication.  Cached under ``<cache>/full_preview/<key>/``; a partial or
    failed cache entry is discarded rather than handed out.
    """
    from .cache import cache_dir as default_cache_dir

    if not job.inputs:
        raise ValueError("no input files")
    style = style or get_style(job.css.style_id or job.style_id, job.css.style_dir or None)
    root = Path(cache_dir) if cache_dir else default_cache_dir()
    workdir = root / "full_preview" / preview_key(job, style)

    existing = _find_print(workdir) if workdir.is_dir() else None
    if existing is not None and existing.is_file():
        meta = _read_meta(workdir)
        reader_name = meta.get("reader") or ""
        reader = workdir / reader_name if reader_name else existing
        if not reader.is_file():
            reader = existing
        return FullPreview(existing, reader,
                           int(meta.get("logical_pages") or _page_count(reader)),
                           int(meta.get("sheets") or _page_count(existing)),
                           True, workdir)

    if workdir.exists():
        shutil.rmtree(workdir, ignore_errors=True)
    workdir.mkdir(parents=True, exist_ok=True)

    preview_job = Job.from_dict(job.to_dict())
    preview_job.combine = True                 # the preview combines all inputs
    preview_job.inputs = [str(Path(p).expanduser()) for p in job.inputs]
    preview_job.output_dir = str(workdir)
    preview_job.open_after = False
    preview_job.keep_html = False
    preview_job.sheet.reader_pdf = True        # logical pages give the 1:1 pane its page 1

    try:
        merged = merge.merged_markdown(preview_job, workdir / "gesamt.md")
        result = pipeline.build_file(preview_job, merged, style=style, progress=progress,
                                     emit_extras=False, outdir=workdir,
                                     base="printpreview")
    except Exception:
        shutil.rmtree(workdir, ignore_errors=True)
        raise

    print_pdf = Path(result.print_pdf)
    # pages mode has no separate reader copy: its print PDF *is* the logical page block
    # (1-up, no imposition), so it also feeds the live 1:1 pane.
    reader_pdf = Path(result.reader_pdf) if result.reader_pdf else print_pdf
    _write_meta(workdir, {"print": print_pdf.name, "reader": reader_pdf.name,
                          "logical_pages": int(result.logical_pages),
                          "sheets": int(result.sheets)})
    _prune(root / "full_preview", keep=workdir)
    return FullPreview(print_pdf, reader_pdf, int(result.logical_pages),
                       int(result.sheets), False, workdir)


def _prune(parent: Path, keep: Path, spare: int = 2) -> None:
    """Keep the current preview plus the two most recent others (undo / revert)."""
    try:
        dirs = sorted((p for p in parent.iterdir()
                       if p.is_dir() and p != keep),
                      key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return
    for old in dirs[spare:]:
        shutil.rmtree(old, ignore_errors=True)


def first_pages_pdf(pdf: str | Path, pages: int = 1) -> Path | None:
    """A cached PDF holding only the first ``pages`` of an existing logical PDF."""
    source = Path(pdf)
    if not source.is_file() or pages < 1:
        return None
    target = source.with_name(f"{source.stem}_first{pages}.pdf")
    if target.is_file() and target.stat().st_mtime_ns >= source.stat().st_mtime_ns:
        return target
    try:
        import pymupdf as fitz

        doc = fitz.open(str(source))
    except Exception:
        return None
    try:
        if doc.page_count < 1:
            return None
        keep = min(pages, doc.page_count)
        doc.select(list(range(keep)))
        doc.save(str(target))
    except Exception:
        return None
    finally:
        doc.close()
    return target if target.is_file() else None


def _write_meta(workdir: Path, meta: dict) -> None:
    try:
        (workdir / "preview.json").write_text(json.dumps(meta), encoding="utf-8")
    except OSError:
        pass


def _read_meta(workdir: Path) -> dict:
    try:
        data = json.loads((workdir / "preview.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _page_count(pdf: Path) -> int:
    try:
        import pymupdf as fitz

        doc = fitz.open(str(pdf))
        try:
            return doc.page_count
        finally:
            doc.close()
    except Exception:
        return 0


def _sheet_count(pdf: Path) -> int:
    """Physical sheets: a duplex PDF has both faces as pages, so sheets = pages / 2."""
    pages = _page_count(pdf)
    return max(1, pages // 2) if pages > 1 else pages
