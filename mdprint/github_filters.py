"""GitHub Markdown filtering helpers extracted from github_import.py."""
from __future__ import annotations

import fnmatch
import hashlib
import json
import posixpath
from dataclasses import dataclass

MARKDOWN_SUFFIXES = (".md", ".markdown", ".mdown", ".mkd")
TEXT_SUFFIXES = MARKDOWN_SUFFIXES + (".txt", ".rst", ".adoc", ".org")
DEFAULT_EXCLUDES = (".git/", "node_modules/", "vendor/", "dist/", "build/", "_site/",
                    ".venv/", "venv/", "__pycache__/")
FILTER_SORTS = ("path", "name", "size", "size_desc")


class GitHubError(RuntimeError):
    """A readable GitHub request/fetch failure."""


def _readme_rank(path: str) -> int:
    return 0 if posixpath.basename(path).lower() in {
        "readme.md", "readme.markdown", "readme.mdown", "readme.txt"} else 1


def parse_include_terms(value) -> tuple[str, ...]:
    """Whitespace-separated include terms; each may be a substring or glob."""
    if value is None:
        return ()
    if isinstance(value, (list, tuple)):
        return tuple(str(item).strip() for item in value if str(item).strip())
    return tuple(part for part in str(value).split() if part)


def parse_exclude_patterns(value) -> tuple[str, ...]:
    """Comma/semicolon/newline-separated exclude patterns."""
    if value is None:
        return DEFAULT_EXCLUDES
    if isinstance(value, (list, tuple)):
        return tuple(str(item).strip() for item in value if str(item).strip())
    raw = str(value).replace("\n", ",").replace(";", ",")
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def _is_glob(pattern: str) -> bool:
    return any(char in pattern for char in "*?[")


def _excluded(path: str, patterns) -> bool:
    folded = path.casefold()
    for raw in patterns:
        pattern = str(raw or "").strip().strip("/")
        if not pattern:
            continue
        p = pattern.casefold()
        if _is_glob(pattern):
            if fnmatch.fnmatchcase(folded, p) or fnmatch.fnmatchcase(
                    posixpath.basename(folded), p):
                return True
            # A directory glob such as `docs/*` also excludes nested descendants.
            if "/" in p and folded.startswith(p.rstrip("*/") + "/"):
                return True
        elif folded == p or folded.startswith(p + "/"):
            return True
        elif "/" not in p and p in [part.casefold() for part in path.split("/")]:
            return True
    return False


def _include_matches(path: str, terms) -> bool:
    folded = path.casefold()
    base = posixpath.basename(folded)
    for raw in terms:
        term = str(raw or "").strip()
        if not term:
            continue
        t = term.casefold()
        if _is_glob(term):
            if not (fnmatch.fnmatchcase(folded, t) or fnmatch.fnmatchcase(base, t)):
                return False
        elif t not in folded:
            return False
    return True


@dataclass(frozen=True)
class GitHubFilter:
    """Composable Markdown-file selection filter for repository imports."""

    include: str = ""
    subdir: str = ""
    recursive: bool = True
    markdown_only: bool = True
    exclude: tuple[str, ...] = DEFAULT_EXCLUDES
    max_size_kb: float | None = None
    min_size_kb: float | None = None
    sort: str = "path"

    @classmethod
    def from_dict(cls, data: dict | None = None) -> "GitHubFilter":
        data = dict(data or {})
        exclude = data.get("exclude", DEFAULT_EXCLUDES)
        sort = str(data.get("sort") or "path").strip().lower()
        if sort not in FILTER_SORTS:
            sort = "path"
        def size(key):
            value = data.get(key)
            if value in (None, ""):
                return None
            try:
                number = float(value)
            except (TypeError, ValueError):
                return None
            return number if number >= 0 else None
        return cls(
            include=" ".join(parse_include_terms(data.get("include", ""))),
            subdir=str(data.get("subdir") or "").strip().strip("/"),
            recursive=bool(data.get("recursive", True)),
            markdown_only=bool(data.get("markdown_only", True)),
            exclude=parse_exclude_patterns(exclude),
            max_size_kb=size("max_size_kb"),
            min_size_kb=size("min_size_kb"),
            sort=sort,
        )

    def to_dict(self) -> dict:
        return {
            "include": self.include,
            "subdir": self.subdir,
            "recursive": bool(self.recursive),
            "markdown_only": bool(self.markdown_only),
            "exclude": list(self.exclude),
            "max_size_kb": self.max_size_kb,
            "min_size_kb": self.min_size_kb,
            "sort": self.sort,
        }

    @property
    def digest(self) -> str:
        raw = json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def is_default(self) -> bool:
        return self == GitHubFilter()


@dataclass(frozen=True)
class FilterOutcome:
    paths: list[str]
    total: int
    matched: int
    excluded: int
    markdown: int

    def to_dict(self) -> dict:
        return {"total": self.total, "matched": self.matched, "excluded": self.excluded,
                "markdown": self.markdown, "paths": list(self.paths)}


def filter_paths(paths: list[str], *, include="", subdir: str = "", recursive: bool = True,
                 markdown_only: bool = True, exclude=DEFAULT_EXCLUDES,
                 max_size_kb=None, min_size_kb=None, sort: str = "path",
                 sizes: dict[str, int] | None = None) -> FilterOutcome:
    """Apply the composable filter to repository blob paths with counts."""
    spec = GitHubFilter.from_dict({
        "include": include, "subdir": subdir, "recursive": recursive,
        "markdown_only": markdown_only, "exclude": exclude,
        "max_size_kb": max_size_kb, "min_size_kb": min_size_kb, "sort": sort,
    })
    terms = parse_include_terms(spec.include)
    sizes = sizes or {}
    scope = spec.subdir
    matched: list[str] = []
    for raw in paths:
        path = str(raw or "").replace("\\", "/").lstrip("/")
        if not path:
            continue
        if scope:
            if path != scope and not path.startswith(scope + "/"):
                continue
            if not spec.recursive and path != scope:
                rest = path[len(scope) + 1:]
                if "/" in rest:
                    continue
        if spec.markdown_only:
            if posixpath.splitext(path)[1].lower() not in MARKDOWN_SUFFIXES:
                continue
        elif posixpath.splitext(path)[1].lower() not in TEXT_SUFFIXES:
            continue
        if _excluded(path, spec.exclude) or not _include_matches(path, terms):
            continue
        size = sizes.get(path)
        if size is not None:
            if spec.max_size_kb is not None and size > spec.max_size_kb * 1024:
                continue
            if spec.min_size_kb is not None and size < spec.min_size_kb * 1024:
                continue
        matched.append(path)
    if spec.sort == "name":
        matched.sort(key=lambda p: (posixpath.basename(p).casefold(), p.casefold()))
    elif spec.sort == "size":
        matched.sort(key=lambda p: (sizes.get(p, 0), p.casefold()))
    elif spec.sort == "size_desc":
        matched.sort(key=lambda p: (-sizes.get(p, 0), p.casefold()))
    else:
        matched.sort(key=lambda p: p.casefold())
    total = len([p for p in paths if str(p or "").strip()])
    markdown = sum(1 for p in matched
                   if posixpath.splitext(p)[1].lower() in MARKDOWN_SUFFIXES)
    return FilterOutcome(matched, total, len(matched), max(0, total - len(matched)), markdown)


def select_markdown(paths: list[str], mode: str = "readme", subdir: str = "", *,
                    include="", recursive: bool = True, markdown_only: bool = True,
                    exclude=DEFAULT_EXCLUDES, max_size_kb=None, min_size_kb=None,
                    sort: str = "path", sizes: dict[str, int] | None = None) -> tuple[list[str], str]:
    """Pick README or filtered Markdown/text blobs, returning (paths, readme_path)."""
    subdir = str(subdir or "").strip("/")
    outcome = filter_paths(
        paths, include=include, subdir=subdir, recursive=recursive,
        markdown_only=markdown_only, exclude=exclude, max_size_kb=max_size_kb,
        min_size_kb=min_size_kb, sort=sort, sizes=sizes)
    markdown = list(outcome.paths)
    if not markdown:
        where = f" in {subdir}/" if subdir else ""
        raise GitHubError(f"No Markdown files found{where} on this branch.")
    scope_readmes = [path for path in markdown if _readme_rank(path) == 0]
    if scope_readmes:
        readme = sorted(scope_readmes, key=lambda path: (path.count("/"), path.casefold()))[0]
    else:
        # fall back to a README anywhere near the requested scope, still respecting filters
        fallback = filter_paths(
            paths, include=include, subdir="", recursive=True, markdown_only=markdown_only,
            exclude=exclude, max_size_kb=max_size_kb, min_size_kb=min_size_kb,
            sort=sort, sizes=sizes)
        any_readmes = sorted((path for path in fallback.paths if _readme_rank(path) == 0),
                             key=lambda path: (path.count("/"), path.casefold()))
        readme = any_readmes[0] if any_readmes else ""
    if mode == "readme":
        if not readme or readme not in markdown:
            raise GitHubError("This repository has no README markdown file; choose all Markdown files.")
        return [readme], readme
    ordered = ([readme] if readme and readme in markdown else []) + [path for path in markdown
                                                                     if path != readme]
    if sort == "path":
        ordered.sort(key=lambda path: (0 if path == readme else 1, path.casefold()))
    return ordered, readme
