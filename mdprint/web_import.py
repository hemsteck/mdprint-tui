"""Website and online README importer: crawl or collect pages into ONE combined Markdown file."""

from __future__ import annotations

import datetime as dt
import hashlib
import re
import time
from collections import deque
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.request import Request, urlopen

from . import v10_tools

ASSET_SUFFIXES = (
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".pdf",
    ".zip",
    ".mp3",
    ".mp4",
    ".ico",
    ".css",
    ".js",
    ".woff",
    ".woff2",
)
SKIP_SCHEMES = ("mailto:", "javascript:", "tel:", "data:", "ftp:")


def default_opener(url, timeout=20):
    request = Request(url, headers={"User-Agent": "mdprint-web-import/1.0"})
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def _decode(raw):
    if isinstance(raw, bytes):
        return raw.decode("utf-8", "replace")
    return str(raw or "")


def normalize_url(url):
    url, _fragment = urldefrag(str(url or "").strip())
    parsed = urlparse(url)
    path = re.sub(r"//+", "/", parsed.path or "/")
    return parsed._replace(path=path, fragment="").geturl()


def same_origin(url, base):
    a, b = urlparse(url), urlparse(base)
    return (a.scheme, a.netloc.lower()) == (b.scheme, b.netloc.lower())


def discover_links(html, base_url):
    """Return same-origin crawlable page links in document order."""
    links = []
    seen = set()
    for href in re.findall(r'<a\b[^>]*href=["\']([^"\']+)["\']', str(html or ""), flags=re.I):
        href = href.strip()
        if not href or href.startswith(SKIP_SCHEMES):
            continue
        absolute = normalize_url(urljoin(base_url, href))
        parsed = urlparse(absolute)
        if parsed.scheme not in {"http", "https"} or not same_origin(absolute, base_url):
            continue
        if Path(parsed.path).suffix.lower() in ASSET_SUFFIXES:
            continue
        if absolute not in seen:
            seen.add(absolute)
            links.append(absolute)
    return links


def github_readme_urls(url):
    """Candidate raw README URLs for a GitHub repository page."""
    parsed = urlparse(url)
    if parsed.netloc.lower() not in {"github.com", "www.github.com"}:
        return []
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 2:
        return []
    owner, repo = parts[0], parts[1].removesuffix(".git")
    urls = []
    for branch in ("main", "master"):
        for name in ("README.md", "readme.md", "README.markdown", "README.rst", "README.txt"):
            urls.append(f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{name}")
    return urls


def _markdown_body(result):
    """Strip generated front matter from a clean_html result."""
    text = result.get("markdown", "")
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            return text[end + 5 :].lstrip("\n")
    return text


def _fetch_page(url, opener, destination):
    content_type = ""
    # Try GitHub README raw fallback before treating a repo page as generic HTML.
    if "github.com" in urlparse(url).netloc.lower():
        for candidate in github_readme_urls(url):
            try:
                raw = _decode(opener(candidate))
            except Exception as error:  # try next candidate, remember failure only via caller
                content_type = f"{content_type} {type(error).__name__}"
                continue
            if raw.strip():
                url_used = candidate
                md = raw.strip() + "\n"
                title = (
                    _first_heading(md) or urlparse(url).path.strip("/").split("/")[-1] or "README"
                )
                return {
                    "url": url_used,
                    "title": title,
                    "html": "",
                    "markdown": md,
                    "kind": "readme",
                }
    content = _decode(opener(url))
    if (
        content.lstrip().lower().startswith(("<!doctype html", "<html"))
        or "<html" in content[:500].lower()
        or "<body" in content[:2000].lower()
    ):
        cleaned = v10_tools.clean_html(content, url)
        body = _markdown_body(cleaned)
        body = v10_tools._localise_images(body, destination, base_url=url, opener=opener)
        return {
            "url": url,
            "title": cleaned.get("title") or _first_heading(body) or url,
            "html": content,
            "markdown": body,
            "kind": "html",
        }
    # Plain Markdown/text README.
    markdown = content.strip() + "\n"
    title = _first_heading(markdown) or urlparse(url).path.rstrip("/").split("/")[-1] or "README"
    return {"url": url, "title": title, "html": "", "markdown": markdown, "kind": "readme"}


def _first_heading(markdown):
    match = re.search(r"^\s*#\s+(.+)$", str(markdown or ""), re.M)
    return match.group(1).strip() if match else ""


def _slug(text, used):
    base = re.sub(r"[^a-z0-9]+", "-", str(text or "section").lower()).strip("-") or "section"
    slug = base
    index = 2
    while slug in used:
        slug = f"{base}-{index}"
        index += 1
    used.add(slug)
    return slug


def combine_pages(pages, *, destination, title="", fetched=None):
    """Write an ordered combined Markdown file with TOC, provenance and separators."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fetched = fetched or dt.date.today().isoformat()
    used = set()
    toc = []
    seen_hashes = set()
    unique = []
    for page in pages:
        digest = hashlib.sha256(str(page.get("markdown", "")).strip().encode("utf-8")).hexdigest()
        if digest in seen_hashes:
            continue
        seen_hashes.add(digest)
        unique.append(page)
        slug = _slug(page.get("title", "section"), used)
        page["anchor"] = slug
        toc.append(f"- [{page.get('title', slug)}](#{slug}) · <{page.get('url', '')}>")
    title = title or (unique[0].get("title", "Imported website") if unique else "Imported website")
    lines = [f"# {title}", "", f"> Combined import · {len(unique)} page(s) · fetched {fetched}", ""]
    lines += ["## Contents", ""] + toc + [""]
    for page in unique:
        lines += [
            "---",
            "",
            f"## {page.get('title', 'Section')} {{#{page['anchor']}}}",
            "",
            f"> Source: <{page.get('url', '')}> · fetched {fetched}",
            "",
            str(page.get("markdown", "")).strip(),
            "",
        ]
    destination.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return {
        "output": str(destination),
        "title": title,
        "pages": len(unique),
        "toc": toc,
        "fetched": fetched,
    }


def parse_robots(text, user_agent="*"):
    """Parse robots.txt Disallow/Allow lines for * or the given user-agent token."""
    groups = []
    current = {"agents": [], "rules": []}
    for raw in str(text or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            if not line and current["agents"]:
                groups.append(current)
                current = {"agents": [], "rules": []}
            continue
        key, value = [part.strip() for part in line.split(":", 1)]
        key = key.lower()
        if key == "user-agent":
            if current["agents"] and current["rules"]:
                groups.append(current)
                current = {"agents": [], "rules": []}
            current["agents"].append(value.lower())
        elif key in {"allow", "disallow"} and value is not None:
            current["rules"].append((key, value))
    if current["agents"]:
        groups.append(current)
    token = str(user_agent or "*").lower()
    applicable = [g for g in groups if "*" in g["agents"] or token in g["agents"]]
    if not applicable:
        return []
    rules = []
    for group in applicable:
        rules.extend(group["rules"])
    return rules


def robots_allowed(url, rules):
    """Return whether *url* is allowed by parsed robots rules (longest prefix wins)."""
    path = urlparse(url).path or "/"
    best = None
    for kind, prefix in rules or []:
        if not prefix:
            continue
        if path.startswith(prefix):
            score = len(prefix)
            if best is None or score > best[0] or (score == best[0] and kind == "allow"):
                best = (score, kind)
    return True if best is None else best[1] == "allow"


def import_site(
    start_url,
    destination,
    *,
    opener=None,
    max_pages=25,
    max_depth=2,
    same_origin_only=True,
    include_linked_docs=True,
    delay=0.0,
    title="",
    respect_robots=True,
):
    """Crawl a same-origin website (or collect an online README) into one combined Markdown file."""
    opener = opener or default_opener
    start = normalize_url(start_url)
    destination = Path(destination)
    queue = deque([(start, 0)])
    visited = set()
    pages = []
    errors = []
    robots_rules = None
    if respect_robots:
        parsed = urlparse(start)
        try:
            robots_text = _decode(opener(f"{parsed.scheme}://{parsed.netloc}/robots.txt"))
            robots_rules = parse_robots(robots_text, "mdprint-web-import")
        except Exception as error:
            robots_rules = []
            errors.append(
                {
                    "url": f"{parsed.scheme}://{parsed.netloc}/robots.txt",
                    "error": f"robots unavailable: {type(error).__name__}",
                }
            )
    while queue and len(pages) < max(1, int(max_pages)):
        url, depth = queue.popleft()
        if url in visited:
            continue
        visited.add(url)
        if respect_robots and robots_rules is not None and not robots_allowed(url, robots_rules):
            errors.append({"url": url, "error": "blocked by robots.txt"})
            continue
        try:
            page = _fetch_page(url, opener, destination)
        except Exception as error:  # report each unreachable page
            errors.append({"url": url, "error": f"{type(error).__name__}: {error}"})
            continue
        pages.append(page)
        if include_linked_docs and depth < max_depth and page.get("html"):
            for link in discover_links(page["html"], page.get("url", url)):
                if link not in visited and (not same_origin_only or same_origin(link, start)):
                    queue.append((link, depth + 1))
        if delay:
            time.sleep(delay)
    if not pages:
        return {
            "output": "",
            "pages": 0,
            "toc": [],
            "errors": errors,
            "error": "no pages could be fetched",
        }
    combined = combine_pages(
        pages,
        destination=destination,
        title=title or (pages[0]["title"] if len(pages) == 1 else ""),
        fetched=dt.date.today().isoformat(),
    )
    combined["errors"] = errors
    combined["visited"] = sorted(visited)
    combined["skipped"] = len(visited) - len(pages)
    return combined


def import_online_readme(
    url, destination, *, opener=None, include_linked_docs=False, max_pages=10, max_depth=1, **kwargs
):
    """Import a single online README or a README plus linked same-site docs into one Markdown file."""
    return import_site(
        url,
        destination,
        opener=opener,
        max_pages=max_pages,
        max_depth=max_depth if include_linked_docs else 0,
        include_linked_docs=include_linked_docs,
        **kwargs,
    )


__all__ = [
    "combine_pages",
    "parse_robots",
    "robots_allowed",
    "default_opener",
    "discover_links",
    "github_readme_urls",
    "import_online_readme",
    "import_site",
    "normalize_url",
    "same_origin",
]
