"""Fetch Markdown documentation from a GitHub repository.

Supports a pasted repository link (or ``owner/repo``), repository search through the
public GitHub API, and fetching either the README or every Markdown file in the repo.
Files are cached with their repository-relative paths so relative image links keep
working, and referenced local images can be downloaded too.
"""
from __future__ import annotations

import json
import os
import posixpath
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .cache import cache_dir

API_ROOT = "https://api.github.com"
RAW_ROOT = "https://raw.githubusercontent.com"
USER_AGENT = "mdprint"
MARKDOWN_SUFFIXES = (".md", ".markdown", ".mdown", ".mkd")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif")

_GITHUB_URL = re.compile(
    r"^(?:https?://)?(?:www\.)?github\.com/(?P<owner>[^/\s#?]+)/(?P<repo>[^/\s#?]+)"
    r"(?P<rest>/\S*)?$", re.IGNORECASE)
_SSH = re.compile(r"^git@github\.com:(?P<owner>[^/\s]+)/(?P<repo>[^/\s]+?)(?:\.git)?$",
                  re.IGNORECASE)
_SLUG = re.compile(r"^(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?$")


class GitHubError(RuntimeError):
    """A readable GitHub request/fetch failure."""


def parse_repo_reference(text: str) -> dict:
    """Parse a GitHub URL, SSH remote or ``owner/repo`` slug."""
    raw = str(text or "").strip()
    match = _GITHUB_URL.match(raw) or _SSH.match(raw) or _SLUG.match(raw)
    if not match:
        raise ValueError("Enter a GitHub repository link such as https://github.com/owner/repo")
    owner = match.group("owner")
    repo = match.group("repo").removesuffix(".git")
    branch = ""
    subdir = ""
    rest = (match.groupdict().get("rest") or "").strip("/")
    if rest:
        parts = rest.split("/")
        if parts[0] in {"tree", "blob"} and len(parts) >= 2:
            branch = parts[1]
            subdir = "/".join(parts[2:])
        else:
            subdir = rest
    return {"owner": owner, "repo": repo, "branch": branch,
            "subdir": subdir.strip("/"), "full_name": f"{owner}/{repo}"}


def looks_like_repo_reference(text: str) -> bool:
    try:
        parse_repo_reference(text)
    except ValueError:
        return False
    return True


TOKEN_ENVS = ("MDPRINT_GITHUB_TOKEN", "GITHUB_TOKEN", "GH_TOKEN")


def github_token() -> str:
    """Optional GitHub token from the environment (never stored or logged)."""
    for name in TOKEN_ENVS:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def auth_source() -> str:
    """Environment variable name supplying a token, or empty string."""
    for name in TOKEN_ENVS:
        if os.environ.get(name, "").strip():
            return name
    return ""


def request_headers(url: str = "") -> dict[str, str]:
    """Headers for GitHub API/raw requests, adding auth when a token is configured."""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github.raw+json" if "raw.githubusercontent.com" in url
        else "application/vnd.github+json",
    }
    token = github_token()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _get_bytes(url: str, opener=None, timeout: int = 30) -> bytes:
    if opener is not None:
        return opener(url)
    request = urllib.request.Request(url, headers=request_headers(url))
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        detail = ""
        try:
            detail = error.read().decode("utf-8", "replace")
        except (OSError, AttributeError):
            pass
        if error.code == 404:
            hint = "" if github_token() else (
                " For a private repository, set GITHUB_TOKEN (or GH_TOKEN / MDPRINT_GITHUB_TOKEN).")
            raise GitHubError(
                "Not found on GitHub (404). Check the repository, branch, folder or file."
                + hint) from error
        if error.code in {403, 429} and "rate limit" in detail.lower():
            hint = "" if github_token() else (
                " Set GITHUB_TOKEN to raise the rate limit.")
            raise GitHubError(
                "GitHub API rate limit reached. Paste the repository link directly instead of "
                "searching, or try again later." + hint) from error
        if error.code in {401, 403} and github_token():
            raise GitHubError(
                "GitHub refused the configured token. Check that it is valid and has access "
                "to this repository.") from error
        snippet = detail.strip().replace("\n", " ")[:180]
        raise GitHubError(f"GitHub request failed ({error.code}): {snippet or error.reason}") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise GitHubError(f"Could not reach GitHub: {error}") from error


def _get_json(url: str, opener=None) -> dict:
    data = _get_bytes(url, opener=opener)
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise GitHubError(f"GitHub returned an unreadable response: {error}") from error


def search_repositories(query: str, limit: int = 10, opener=None) -> list[dict]:
    """Search public GitHub repositories by name, topic or description."""
    query = str(query or "").strip()
    if not query:
        raise GitHubError("Enter search words or a repository link.")
    limit = max(1, min(int(limit), 30))
    url = (f"{API_ROOT}/search/repositories?q={urllib.parse.quote_plus(query)}"
           f"&per_page={limit}&sort=stars&order=desc")
    data = _get_json(url, opener=opener)
    results = []
    for item in data.get("items", [])[:limit]:
        owner = (item.get("owner") or {}).get("login") or item.get("full_name", "").split("/")[0]
        repo = item.get("name", "")
        results.append({
            "owner": owner,
            "repo": repo,
            "full_name": item.get("full_name") or f"{owner}/{repo}",
            "description": item.get("description") or "",
            "stars": int(item.get("stargazers_count") or 0),
            "default_branch": item.get("default_branch") or "main",
            "html_url": item.get("html_url") or f"https://github.com/{owner}/{repo}",
        })
    return results


def list_branches(owner: str, repo: str, limit: int = 100, opener=None) -> list[str]:
    """Branch names of a repository, most recently updated first."""
    if not owner or not repo:
        raise GitHubError("A repository is needed to list branches.")
    data = _get_json(
        f"{API_ROOT}/repos/{owner}/{repo}/branches?per_page={max(1, min(int(limit), 100))}",
        opener=opener)
    if not isinstance(data, list):
        raise GitHubError("GitHub returned an unexpected branch list.")
    names = [str(item.get("name") or "").strip() for item in data if isinstance(item, dict)]
    return [name for name in names if name]


def repository_info(owner: str, repo: str, opener=None) -> dict:
    data = _get_json(f"{API_ROOT}/repos/{owner}/{repo}", opener=opener)
    return {
        "owner": owner,
        "repo": repo,
        "full_name": data.get("full_name") or f"{owner}/{repo}",
        "description": data.get("description") or "",
        "default_branch": data.get("default_branch") or "main",
        "html_url": data.get("html_url") or f"https://github.com/{owner}/{repo}",
    }


def list_tree(owner: str, repo: str, branch: str, opener=None) -> tuple[str, list[str]]:
    """Return the tree commit SHA and every blob path on the branch."""
    ref = urllib.parse.quote(branch, safe="")
    data = _get_json(f"{API_ROOT}/repos/{owner}/{repo}/git/trees/{ref}?recursive=1", opener=opener)
    sha = str(data.get("sha") or "")
    paths = [item["path"] for item in data.get("tree", [])
             if item.get("type") == "blob" and item.get("path")]
    return sha, paths


def _readme_rank(path: str) -> int:
    return 0 if posixpath.basename(path).lower() in {
        "readme.md", "readme.markdown", "readme.mdown", "readme.txt"} else 1


def select_markdown(paths: list[str], mode: str = "readme", subdir: str = "") -> tuple[list[str], str]:
    """Pick README or all Markdown blobs, returning (paths, readme_path)."""
    subdir = str(subdir or "").strip("/")
    scope = [path for path in paths
             if (not subdir or path == subdir or path.startswith(subdir + "/"))]
    markdown = sorted((path for path in scope
                       if posixpath.splitext(path)[1].lower() in MARKDOWN_SUFFIXES),
                      key=lambda path: (path.count("/"), path.casefold()))
    if not markdown:
        where = f" in {subdir}/" if subdir else ""
        raise GitHubError(f"No Markdown files found{where} on this branch.")
    scope_readmes = [path for path in markdown if _readme_rank(path) == 0]
    if scope_readmes:
        readme = sorted(scope_readmes, key=lambda path: (path.count("/"), path.casefold()))[0]
    else:
        # fall back to a README anywhere near the requested scope
        any_readmes = sorted((path for path in paths
                              if posixpath.splitext(path)[1].lower() in MARKDOWN_SUFFIXES
                              and _readme_rank(path) == 0),
                             key=lambda path: (path.count("/"), path.casefold()))
        readme = any_readmes[0] if any_readmes else ""
    if mode == "readme":
        if not readme:
            raise GitHubError("This repository has no README markdown file; choose all Markdown files.")
        return [readme], readme
    ordered = ([readme] if readme else []) + [path for path in markdown if path != readme]
    ordered.sort(key=lambda path: (0 if path == readme else 1, path.casefold()))
    return ordered, readme


_IMAGE_LINK = re.compile(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
_HTML_IMAGE = re.compile(r"<img\b[^>]*\bsrc=[\"']([^\"']+)[\"']", re.IGNORECASE)


def _local_image_targets(markdown: str, source_path: str, tree_paths: set[str]) -> list[str]:
    """Resolve relative image references to repository blob paths."""
    found: list[str] = []
    for pattern in (_IMAGE_LINK, _HTML_IMAGE):
        for raw in pattern.findall(markdown):
            target = raw.strip().strip("<>")
            if not target or target.startswith(("data:", "#", "//")) or "://" in target:
                continue
            target = urllib.parse.unquote(target.split("#", 1)[0].split("?", 1)[0])
            if posixpath.splitext(target)[1].lower() not in IMAGE_SUFFIXES:
                continue
            resolved = posixpath.normpath(posixpath.join(posixpath.dirname(source_path), target))
            if resolved.startswith("../") or resolved == "..":
                continue
            if resolved in tree_paths and resolved not in found:
                found.append(resolved)
    return found


def _safe_target(root: Path, relative: str) -> Path:
    target = (root / relative).resolve()
    if root.resolve() not in target.parents and target != root.resolve():
        raise GitHubError(f"Refusing unsafe repository path: {relative!r}")
    return target


def _read_metadata(root: Path) -> dict | None:
    path = root / "_github.json"
    if not path.is_file():
        return None
    try:
        metadata = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return metadata if isinstance(metadata, dict) else None


def _cached_result(root: Path, metadata: dict | None, *, owner: str, repo: str,
                   branch: str, mode: str, scope: str) -> dict | None:
    if not isinstance(metadata, dict):
        return None
    if metadata.get("repository") != f"{owner}/{repo}":
        return None
    stored_mode = str(metadata.get("mode") or "readme")
    if stored_mode != (mode if mode in {"readme", "all"} else "readme"):
        return None
    if str(metadata.get("subdir") or "").strip("/") != scope:
        return None
    if "requested_branch" in metadata:
        requested = str(metadata.get("requested_branch") or "")
        if branch and requested and requested != branch:
            return None
        if branch and not requested and str(metadata.get("branch") or "") != branch:
            return None
        if not branch and requested:
            return None
    elif branch and str(metadata.get("branch") or "") != branch:
        return None
    files = []
    for relative in metadata.get("files") or []:
        target = root / str(relative)
        if not target.is_file():
            return None
        files.append(str(target))
    assets = []
    for relative in metadata.get("assets") or []:
        target = root / str(relative)
        if not target.is_file():
            return None
        assets.append(str(target))
    actual_branch = str(metadata.get("branch") or branch)
    return {
        "owner": owner,
        "repo": repo,
        "branch": actual_branch,
        "commit": str(metadata.get("tree") or ""),
        "root": str(root),
        "files": files,
        "paths": list(metadata.get("files") or []),
        "assets": assets,
        "readme": str(metadata.get("readme") or ""),
        "mode": stored_mode,
        "info": {"owner": owner, "repo": repo, "full_name": f"{owner}/{repo}",
                 "description": "", "default_branch": actual_branch,
                 "html_url": f"https://github.com/{owner}/{repo}"},
        "cached": True,
    }


def _find_cached(owner: str, repo: str, branch: str, mode: str, scope: str) -> dict | None:
    folder = cache_dir() / "github"
    if not folder.is_dir():
        return None
    best = None
    best_stamp = ""
    for candidate in folder.iterdir():
        if not candidate.is_dir():
            continue
        metadata = _read_metadata(candidate)
        cached = _cached_result(candidate, metadata, owner=owner, repo=repo,
                                branch=branch, mode=mode, scope=scope)
        if cached is None:
            continue
        stamp = str((metadata or {}).get("fetched") or "")
        if best is None or stamp > best_stamp:
            best, best_stamp = cached, stamp
    return best


def fetch_repository(reference: str, mode: str = "readme", *, destination=None, branch: str = "",
                     subdir: str = "", include_assets: bool = True, opener=None,
                     max_files: int = 200, refresh: bool = False) -> dict:
    """Download a repository's README or all Markdown files into a local cache folder.

    An existing matching cache entry is reused (also offline); ``refresh=True`` ignores
    the cache and downloads again.
    """
    ref = parse_repo_reference(reference)
    owner, repo = ref["owner"], ref["repo"]
    requested_branch = str(branch or ref["branch"] or "").strip()
    scope = str(subdir if subdir is not None and subdir != "" else ref["subdir"]).strip("/")
    normalized_mode = mode if mode in {"readme", "all"} else "readme"
    if not refresh:
        if destination is not None:
            root = Path(destination).expanduser()
            cached = _cached_result(root, _read_metadata(root), owner=owner, repo=repo,
                                    branch=requested_branch, mode=normalized_mode, scope=scope)
            if cached is not None:
                return cached
        else:
            cached = _find_cached(owner, repo, requested_branch, normalized_mode, scope)
            if cached is not None:
                return cached
    info = repository_info(owner, repo, opener=opener)
    branch = str(requested_branch or info["default_branch"]).strip()
    sha, tree = list_tree(owner, repo, branch, opener=opener)
    selected, readme = select_markdown(tree, mode, scope)
    if len(selected) > max_files:
        raise GitHubError(f"This selection has {len(selected)} Markdown files; the limit is {max_files}.")
    if destination is None:
        safe_branch = re.sub(r"[^A-Za-z0-9._-]+", "-", branch).strip("-") or "branch"
        destination = cache_dir() / "github" / f"{owner}-{repo}-{safe_branch}-{sha[:8]}"
    root = Path(destination).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    tree_set = set(tree)
    files: list[str] = []
    assets: list[str] = []
    for relative in selected:
        url = (f"{RAW_ROOT}/{owner}/{repo}/{urllib.parse.quote(branch, safe='')}/"
               f"{urllib.parse.quote(relative, safe='/')}")
        payload = _get_bytes(url, opener=opener)
        target = _safe_target(root, relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        files.append(str(target))
        if include_assets:
            try:
                text = payload.decode("utf-8")
            except UnicodeDecodeError:
                continue
            for asset in _local_image_targets(text, relative, tree_set):
                if asset in assets:
                    continue
                asset_url = (f"{RAW_ROOT}/{owner}/{repo}/{urllib.parse.quote(branch, safe='')}/"
                             f"{urllib.parse.quote(asset, safe='/')}")
                asset_target = _safe_target(root, asset)
                asset_target.parent.mkdir(parents=True, exist_ok=True)
                asset_target.write_bytes(_get_bytes(asset_url, opener=opener))
                assets.append(asset)
    metadata = {
        "repository": f"{owner}/{repo}",
        "branch": branch,
        "requested_branch": requested_branch,
        "tree": sha,
        "mode": normalized_mode,
        "subdir": scope,
        "readme": readme,
        "files": selected,
        "assets": assets,
        "fetched": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }
    (root / "_github.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return {
        "owner": owner,
        "repo": repo,
        "branch": branch,
        "commit": sha,
        "root": str(root),
        "files": files,
        "paths": selected,
        "assets": [str(_safe_target(root, item)) for item in assets],
        "readme": readme,
        "mode": metadata["mode"],
        "info": info,
        "cached": False,
    }


def fetch_repositories(references, mode: str = "readme", *, destination=None,
                       branch: str = "", subdir: str = "", include_assets: bool = True,
                       opener=None, max_files: int = 200, refresh: bool = False) -> dict:
    """Fetch several repositories in order and return their combined Markdown file list."""
    refs = [str(item).strip() for item in references if str(item).strip()]
    if not refs:
        raise GitHubError("Give at least one repository link or owner/repo.")
    repositories = []
    files: list[str] = []
    assets: list[str] = []
    paths: list[str] = []
    seen_files: set[str] = set()
    seen_assets: set[str] = set()
    for reference in refs:
        parsed = parse_repo_reference(reference)
        repo_destination = None
        if destination is not None:
            repo_destination = (Path(destination).expanduser()
                                / f"{parsed['owner']}-{parsed['repo']}")
        fetched = fetch_repository(
            reference, mode, destination=repo_destination, branch=branch, subdir=subdir,
            include_assets=include_assets, opener=opener, max_files=max_files,
            refresh=refresh)
        repositories.append(fetched)
        for path in fetched.get("files", []):
            key = str(Path(path)).lower()
            if key not in seen_files:
                files.append(path)
                seen_files.add(key)
        for path in fetched.get("paths", []):
            if path not in paths:
                paths.append(path)
        for path in fetched.get("assets", []):
            key = str(Path(path)).lower()
            if key not in seen_assets:
                assets.append(path)
                seen_assets.add(key)
    return {
        "repositories": repositories,
        "files": files,
        "paths": paths,
        "assets": assets,
        "mode": mode if mode in {"readme", "all"} else "readme",
    }


def add_to_job(job, fetched: dict) -> list[str]:
    """Append fetched Markdown files to a job in order and enable combining."""
    existing = list(job.inputs or [])
    seen = {str(Path(path)).lower() for path in existing}
    added = []
    for path in fetched.get("files", []):
        if str(Path(path)).lower() not in seen:
            existing.append(path)
            seen.add(str(Path(path)).lower())
            added.append(path)
    if added:
        job.inputs = existing
        job.combine = True
    return added
