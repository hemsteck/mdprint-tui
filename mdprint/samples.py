"""Bundled sample registry: list, validate and build `examples/*.md` (Qt-free)."""
from __future__ import annotations

import json
from pathlib import Path

from . import presets

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
SPECIMEN = ROOT / "mdprint" / "styles" / "specimen.md"
MAX_MARKDOWN_FILES = 6
MAX_TOTAL_BYTES = 20 * 1024

#: id -> sample metadata.  ``job`` is a small override table applied to a fresh job.
SAMPLES: tuple[dict, ...] = (
    {"id": "demo", "path": "examples/demo.md", "title": "Compact print tour",
     "description": "Headings, lists, table, code, quote, callout and footnote in one short source.",
     "job": {"mode": "pages", "content.columns": 2, "sheet.paper": "A4"}},
    {"id": "demo-long", "path": "examples/demo_long.md", "title": "Long continuation sample",
     "description": "Multi-column reading, repeated table headers and many rows.",
     "job": {"mode": "pages", "content.columns": 2, "sheet.paper": "A4"}},
    {"id": "dense-print-sample", "path": "examples/dense-print-sample.md",
     "title": "Dense print field guide",
     "description": "Compact four-column proof checklist and conversion reference.",
     "job": {"mode": "pages", "content.columns": 4, "content.body_size_pt": 7.5,
             "sheet.paper": "A5", "sheet.orientation": "landscape"}},
    {"id": "github-obsidian-markdown", "path": "examples/github-obsidian-markdown.md",
     "title": "GitHub and Obsidian proof",
     "description": "Paired GitHub/Obsidian syntax showcase with transclusion and embeds.",
     "job": {"mode": "pages", "content.columns": 1, "content.markdown_flavor": "both",
             "content.markdown_math": "mathml", "content.markdown_mermaid": "image"}},
    {"id": "oversize-blocks", "path": "examples/oversize-blocks.md",
     "title": "Oversize block and span showcase",
     "description": "Explicit table spans, compact code and directory tree.",
     "job": {"mode": "pages", "content.columns": 4, "content.body_size_pt": 7.5,
             "sheet.paper": "A5", "sheet.orientation": "landscape"}},
    {"id": "companion", "path": "examples/markdown-fixture/companion.md",
     "title": "Transclusion companion",
     "description": "Support note transcluded by the GitHub/Obsidian sample.",
     "job": {"mode": "pages", "content.columns": 1, "sheet.paper": "A5"}},
)
BY_ID = {item["id"]: item for item in SAMPLES}


def markdown_files() -> list[Path]:
    """Every Markdown file under examples/ (the budget this module guards)."""
    if not EXAMPLES.is_dir():
        return []
    return sorted(EXAMPLES.rglob("*.md"))


def _apply_job(sample: dict, *, outdir: str | Path | None = None, renderer: str = "") -> object:
    job = presets.default_job()
    overrides = sample.get("job") or {}
    for dotted, value in overrides.items():
        target = job
        parts = dotted.split(".")
        for part in parts[:-1]:
            target = getattr(target, part)
        setattr(target, parts[-1], value)
    path = ROOT / sample["path"]
    job.inputs = [str(path)]
    if outdir is not None:
        job.output_dir = str(outdir)
    if renderer and renderer != "sample":
        job.renderer = renderer
    return job


def list_samples() -> dict:
    rows = []
    for sample in SAMPLES:
        path = ROOT / sample["path"]
        rows.append({"id": sample["id"], "path": sample["path"], "title": sample["title"],
                     "description": sample["description"], "exists": path.is_file(),
                     "bytes": path.stat().st_size if path.is_file() else 0,
                     "mode": (sample.get("job") or {}).get("mode", "booklet")})
    files = markdown_files()
    total = sum(p.stat().st_size for p in files if p.is_file())
    return {"samples_version": 1, "count": len(rows), "samples": rows,
            "examples": {"markdown_files": len(files), "total_bytes": total,
                         "max_markdown_files": MAX_MARKDOWN_FILES,
                         "max_total_bytes": MAX_TOTAL_BYTES}}


def format_list(report: dict) -> str:
    lines = [f"mdprint samples — {report['count']} sample(s), "
             f"{report['examples']['markdown_files']}/{MAX_MARKDOWN_FILES} Markdown file(s), "
             f"{report['examples']['total_bytes']}/{MAX_TOTAL_BYTES} bytes"]
    for row in report["samples"]:
        mark = "ok" if row["exists"] else "MISSING"
        lines.append(f"  {row['id']:<25} {row['bytes']:>5} B  [{row['mode']}]  "
                     f"{row['title']} — {row['path']} ({mark})")
    return "\n".join(lines)


def _validate_one(sample: dict) -> dict:
    from .geometry import resolve
    from .styles import get_style
    from .typesetting import Document
    from .validation import validation_issues

    path = ROOT / sample["path"]
    result = {"id": sample["id"], "path": sample["path"], "ok": False, "errors": [],
              "warnings": [], "bytes": 0, "words": 0, "dialect": "", "headings": 0}
    if not path.is_file():
        result["errors"].append(f"missing file: {sample['path']}")
        return result
    result["bytes"] = path.stat().st_size
    try:
        job = _apply_job(sample)
        issues = [issue for issue in validation_issues(job)
                  if getattr(issue, "severity", "") == "error"]
        if issues:
            result["errors"].extend(f"{i.code}: {i.message}" for i in issues)
        style = get_style(job.effective_style_id())
        _html, stats = Document(job, path, style, resolve(job, style)).typeset()
        result["words"] = int(stats.get("words") or 0)
        result["dialect"] = str(stats.get("dialect") or "")
        result["headings"] = int(stats.get("headings") or 0)
        result["warnings"] = [str(w) for w in (stats.get("embed_warnings") or [])]
        if result["words"] <= 0:
            result["errors"].append("sample produced no readable words")
    except Exception as error:
        result["errors"].append(f"{type(error).__name__}: {error}")
    result["ok"] = not result["errors"]
    return result


def validate_samples(ids: list[str] | None = None) -> dict:
    selected = _select(ids)
    results = [_validate_one(sample) for sample in selected]
    files = markdown_files()
    total = sum(p.stat().st_size for p in files if p.is_file())
    errors = []
    if len(files) > MAX_MARKDOWN_FILES:
        errors.append(f"{len(files)} Markdown files under examples/ exceeds {MAX_MARKDOWN_FILES}")
    if total > MAX_TOTAL_BYTES:
        errors.append(f"{total} bytes under examples/ exceeds {MAX_TOTAL_BYTES}")
    registered = {s["path"] for s in SAMPLES}
    actual = {p.relative_to(ROOT).as_posix() for p in files}
    extra = sorted(actual - registered)
    if extra:
        errors.append("unregistered sample Markdown file(s): " + ", ".join(extra))
    missing_registered = sorted(registered - actual)
    if missing_registered:
        errors.append("registered sample missing on disk: " + ", ".join(missing_registered))
    specimen = {"exists": SPECIMEN.is_file(), "bytes": SPECIMEN.stat().st_size if SPECIMEN.is_file() else 0}
    try:
        from . import specimen as specimen_mod
        slices = specimen_mod.fixture_slices()
        specimen["groups"] = list(slices)
        specimen["empty_groups"] = [k for k, v in slices.items() if not v.strip()]
    except Exception as error:
        specimen["error"] = str(error)
        errors.append(f"specimen fixture unreadable: {error}")
    if not specimen.get("exists"):
        errors.append("mdprint/styles/specimen.md is missing")
    if specimen.get("empty_groups"):
        errors.append("specimen groups empty: " + ", ".join(specimen["empty_groups"]))
    ok = not errors and all(r["ok"] for r in results)
    return {"samples_version": 1, "ok": ok, "results": results,
            "errors": errors, "examples": {"markdown_files": len(files), "total_bytes": total},
            "specimen": specimen}


def format_validate(report: dict) -> str:
    head = "OK" if report["ok"] else "ATTENTION"
    lines = [f"mdprint samples validate — {head}",
             f"  examples: {report['examples']['markdown_files']}/{MAX_MARKDOWN_FILES} Markdown, "
             f"{report['examples']['total_bytes']}/{MAX_TOTAL_BYTES} bytes; "
             f"specimen {report['specimen'].get('bytes', 0)} bytes"]
    for result in report["results"]:
        status = "ok" if result["ok"] else "FAIL"
        lines.append(f"  {status:<4} {result['id']:<25} {result['bytes']:>5} B  "
                     f"words={result['words']} headings={result['headings']} dialect={result['dialect']}")
        for error in result["errors"]:
            lines.append(f"       error: {error}")
    for error in report["errors"]:
        lines.append(f"  error: {error}")
    return "\n".join(lines)


def build_samples(ids: list[str] | None = None, *, outdir: str | Path = "out/samples",
                  renderer: str = "sample") -> dict:
    from . import pipeline

    selected = _select(ids)
    target = Path(outdir)
    target.mkdir(parents=True, exist_ok=True)
    rows = []
    for sample in selected:
        row = {"id": sample["id"], "ok": False, "pdf": "", "bytes": 0,
               "warnings": [], "errors": []}
        try:
            job = _apply_job(sample, outdir=target, renderer=renderer)
            results = pipeline.build_job(job)
            result = results[0]
            pdf = Path(result.print_pdf)
            row["ok"] = pdf.is_file() and pdf.stat().st_size > 0
            row["pdf"] = str(pdf)
            row["bytes"] = pdf.stat().st_size if pdf.is_file() else 0
            row["warnings"] = [str(w) for w in (result.warnings or []) if w]
            if not row["ok"]:
                row["errors"].append("build produced no print PDF")
        except Exception as error:
            row["errors"].append(f"{type(error).__name__}: {error}")
        rows.append(row)
    ok = all(row["ok"] for row in rows)
    return {"samples_version": 1, "ok": ok, "outdir": str(target), "results": rows}


def format_build(report: dict) -> str:
    head = "OK" if report["ok"] else "ATTENTION"
    lines = [f"mdprint samples build — {head} -> {report['outdir']}"]
    for row in report["results"]:
        if row["ok"]:
            lines.append(f"  ok   {row['id']:<25} {row['bytes']:>7} B  {row['pdf']}")
        else:
            lines.append(f"  FAIL {row['id']:<25} {row['pdf']}")
        for error in row["errors"]:
            lines.append(f"       error: {error}")
        for warning in row["warnings"][:3]:
            lines.append(f"       note: {warning}")
    return "\n".join(lines)


def _select(ids: list[str] | None) -> list[dict]:
    if not ids:
        return list(SAMPLES)
    unknown = [name for name in ids if name not in BY_ID]
    if unknown:
        raise ValueError("unknown sample id(s): " + ", ".join(unknown) +
                         " (known: " + ", ".join(BY_ID) + ")")
    return [BY_ID[name] for name in ids]


def cmd_samples(args) -> int:
    """CLI entry point for `mdprint samples [list|validate|build]`."""
    action = getattr(args, "samples_action", None) or "list"
    as_json = bool(getattr(args, "json", False))
    try:
        if action == "list":
            report = list_samples()
            print(json.dumps(report, indent=2, ensure_ascii=False) if as_json else format_list(report))
            return 0
        ids = list(getattr(args, "ids", []) or [])
        if action == "validate":
            report = validate_samples(ids)
            print(json.dumps(report, indent=2, ensure_ascii=False) if as_json else format_validate(report))
            return 0 if report["ok"] else 1
        if action == "build":
            report = build_samples(ids, outdir=getattr(args, "outdir", "out/samples") or "out/samples",
                                   renderer=getattr(args, "renderer", "sample") or "sample")
            print(json.dumps(report, indent=2, ensure_ascii=False) if as_json else format_build(report))
            return 0 if report["ok"] else 1
    except ValueError as error:
        print(f"mdprint samples: {error}")
        return 2
    except Exception as error:
        print(f"mdprint samples: {type(error).__name__}: {error}")
        return 2
    payload = json.dumps({"samples_version": 1, "ok": False, "error": f"unknown action: {action}"})
    print(payload)
    return 2


__all__ = ["BY_ID", "MAX_MARKDOWN_FILES", "MAX_TOTAL_BYTES", "SAMPLES", "build_samples",
           "cmd_samples", "format_build", "format_list", "format_validate", "list_samples",
           "markdown_files", "validate_samples"]
