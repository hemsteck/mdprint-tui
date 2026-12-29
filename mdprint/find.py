"""Unified Qt-free search across commands, settings, styles, presets and docs.

`mdprint find` answers "where is this named?" without opening the GUI: every
result has a kind, id, title, detail and (for docs) line number.  Matching is
case-insensitive AND over whitespace-separated terms, ranked by exact/prefix/
substring hits on ids and titles.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

KINDS = ("all", "command", "setting", "style", "preset", "doc")
SKIP_DOCS = {"MDPRINT-COMPLETE.md"}


def _matches(text: str, terms: list[str]) -> bool:
    low = (text or "").lower()
    return all(term in low for term in terms)


def _score(terms: list[str], *, ident: str = "", title: str = "", haystack: str = "") -> int:
    query = " ".join(terms)
    ident_low = ident.lower()
    title_low = title.lower()
    hay_low = haystack.lower()
    if not all(t in hay_low for t in terms) and not all(t in (ident_low + " " + title_low) for t in terms):
        return 0
    score = 10
    if ident_low == query or title_low == query:
        score = 100
    elif ident_low.startswith(query) or title_low.startswith(query):
        score = 80
    elif query in ident_low or query in title_low:
        score = 70
    elif query in hay_low:
        score = 50
    for term in terms:
        if ident_low == term or title_low == term:
            score += 20
        elif term in ident_low or term in title_low:
            score += 10
    return score


def _commands() -> list[dict]:
    out = []
    try:
        from .cli_parser import build_parser
        parser = build_parser()
        action = next((a for a in parser._actions
                       if isinstance(a, argparse._SubParsersAction)), None)
        if action is None:
            return out
        helps = {ca.dest: (ca.help or "") for ca in action._choices_actions}
        for name, sub in sorted(action.choices.items()):
            help_text = helps.get(name, "") or (sub.description or "")
            options = sorted({opt for act in sub._actions
                              for opt in act.option_strings if opt.startswith("--")})
            detail = help_text + (" · options: " + ", ".join(options) if options else "")
            out.append({"kind": "command", "id": name, "title": f"mdprint {name}",
                        "detail": detail.strip(), "path": "", "line": 0})
    except Exception:
        return out
    return out


def _settings() -> list[dict]:
    out = []
    try:
        from . import fields as F
        for field in F.FIELDS:
            choices = " ".join(str(c) for c in getattr(field, "choices", ()) or ())
            section = getattr(field, "section", "") or getattr(field, "group", "")
            detail = " ".join(str(p) for p in (getattr(field, "help", ""), section, choices) if p)
            out.append({"kind": "setting", "id": field.key, "title": field.label,
                        "detail": detail, "path": "", "line": 0})
    except Exception:
        return out
    return out


def _styles() -> list[dict]:
    out = []
    try:
        from .styles import load_styles
        for style in load_styles():
            detail = " ".join(str(p) for p in (
                style.family, style.description, style.usage, " ".join(style.tags),
                f"{style.density}/5") if p)
            out.append({"kind": "style", "id": style.id, "title": style.name,
                        "detail": detail, "path": "", "line": 0})
    except Exception:
        return out
    return out


def _presets() -> list[dict]:
    out = []
    try:
        from . import presets
        for name, job in sorted(presets.all_presets().items()):
            detail = f"{job.mode} · {job.sheet.paper} · style {job.style_id or 'default'}"
            out.append({"kind": "preset", "id": name, "title": name,
                        "detail": detail, "path": "", "line": 0})
    except Exception:
        return out
    return out


def _doc_files() -> list[tuple[Path, str]]:
    root = Path(__file__).resolve().parent.parent
    files: list[tuple[Path, str]] = []
    for base, label in ((root / "docs", "docs"), (root / "examples", "examples")):
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.md")):
            if path.name in SKIP_DOCS:
                continue
            rel = path.relative_to(root).as_posix()
            files.append((path, rel))
    return files


def _docs() -> list[dict]:
    out = []
    for path, rel in _doc_files():
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        lines = text.splitlines()
        title = next((line.lstrip("# ").strip() for line in lines if line.startswith("#")), path.stem)
        detail_line = next((line.strip() for line in lines if line.strip()), "")
        out.append({"kind": "doc", "id": rel, "title": title, "detail": detail_line,
                    "path": rel, "line": 0, "_text": text, "_lines": lines})
    return out


def _rank_docs(query_terms: list[str], docs: list[dict]) -> list[dict]:
    query = " ".join(query_terms)
    results = []
    for doc in docs:
        text = doc.get("_text", "")
        if not _matches(text, query_terms):
            continue
        best_line = 0
        best_score = -1
        best_detail = doc.get("detail", "")
        for index, line in enumerate(doc.get("_lines", []), 1):
            if not _matches(line, query_terms):
                continue
            low = line.lower()
            score = 40
            if query in low:
                score += 20
            if line.lstrip().startswith("#"):
                score += 15
            if score > best_score:
                best_score, best_line, best_detail = score, index, line.strip()
        if best_line == 0:
            best_line = 1
            best_score = 10
        results.append({"kind": "doc", "id": doc["id"], "title": doc["title"],
                        "detail": best_detail, "path": doc["path"], "line": best_line,
                        "score": best_score})
    return results


def find(query: str, *, kind: str = "all", limit: int = 50) -> dict:
    """Search searchable mdprint labels; returns a JSON-serialisable report."""
    terms = [t for t in (query or "").lower().split() if t]
    limit = max(1, int(limit))
    results: list[dict] = []
    if terms and kind in ("all", "command"):
        for item in _commands():
            hay = f"{item['id']} {item['title']} {item['detail']}"
            score = _score(terms, ident=item["id"], title=item["title"], haystack=hay)
            if score:
                results.append({**item, "score": score})
    if terms and kind in ("all", "setting"):
        for item in _settings():
            hay = f"{item['id']} {item['title']} {item['detail']}"
            score = _score(terms, ident=item["id"], title=item["title"], haystack=hay)
            if score:
                results.append({**item, "score": score})
    if terms and kind in ("all", "style"):
        for item in _styles():
            hay = f"{item['id']} {item['title']} {item['detail']}"
            score = _score(terms, ident=item["id"], title=item["title"], haystack=hay)
            if score:
                results.append({**item, "score": score})
    if terms and kind in ("all", "preset"):
        for item in _presets():
            hay = f"{item['id']} {item['title']} {item['detail']}"
            score = _score(terms, ident=item["id"], title=item["title"], haystack=hay)
            if score:
                results.append({**item, "score": score})
    if terms and kind in ("all", "doc"):
        results.extend(_rank_docs(terms, _docs()))
    order = {name: index for index, name in enumerate(("command", "setting", "style", "preset", "doc"))}
    results.sort(key=lambda r: (-r["score"], order.get(r["kind"], 9), r["id"].lower()))
    results = results[:limit]
    return {"find_version": 1, "query": query, "kind": kind, "count": len(results),
            "results": results}


def format_find(report: dict) -> str:
    """Human-readable search results."""
    lines = [f"mdprint find \"{report['query']}\" — {report['count']} result(s)"]
    for result in report["results"]:
        where = f"  {result['path']}:{result['line']}" if result.get("path") else ""
        detail = f" — {result['detail']}" if result.get("detail") else ""
        lines.append(f"  [{result['kind']:<7}] {result['id']}{where}  {result['title']}{detail}")
    return "\n".join(lines)


def cmd_find(args) -> int:
    """CLI entry point for `mdprint find`."""
    query = " ".join(getattr(args, "query", []) or []).strip()
    if not query:
        print("mdprint find: please provide a non-empty search query")
        return 2
    report = find(query, kind=getattr(args, "kind", "all") or "all",
                  limit=getattr(args, "limit", 50) or 50)
    if getattr(args, "json", False):
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_find(report))
    return 0


__all__ = ["KINDS", "cmd_find", "find", "format_find"]
