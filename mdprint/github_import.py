"""Fetch Markdown documentation from a GitHub repository.

Supports a pasted repository link (or ``owner/repo``), repository search through the
public GitHub API, and fetching either the README or every Markdown file in the repo.
Files are cached with their repository-relative paths so relative image links keep
working, and referenced local images can be downloaded too.
"""
from __future__ import annotations

import hashlib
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
from .github_filters import (
    DEFAULT_EXCLUDES,
    FILTER_SORTS,
    MARKDOWN_SUFFIXES,
    TEXT_SUFFIXES,
    FilterOutcome,
    GitHubError,
    GitHubFilter,
    _excluded,
    _include_matches,
    _is_glob,
    _readme_rank,
    filter_paths,
    parse_exclude_patterns,
    parse_include_terms,
    select_markdown,
)

API_ROOT = 'https://api.github.com'
RAW_ROOT = 'https://raw.githubusercontent.com'
USER_AGENT = 'mdprint'
IMAGE_SUFFIXES = ('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.avif')
_GITHUB_URL = re.compile('^(?:https?://)?(?:www\\.)?github\\.com/(?P<owner>[^/\\s#?]+)/(?P<repo>[^/\\s#?]+)(?P<rest>/\\S*)?$', re.IGNORECASE)
_SSH = re.compile('^git@github\\.com:(?P<owner>[^/\\s]+)/(?P<repo>[^/\\s]+?)(?:\\.git)?$', re.IGNORECASE)
_SLUG = re.compile('^(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\\.git)?$')

def parse_repo_reference(text: str) -> dict:
    """Parse a GitHub URL, SSH remote or ``owner/repo`` slug."""
    raw = str(text or '').strip()
    match = _GITHUB_URL.match(raw) or _SSH.match(raw) or _SLUG.match(raw)
    if not match:
        raise ValueError('Enter a GitHub repository link such as https://github.com/owner/repo')
    owner = match.group('owner')
    repo = match.group('repo').removesuffix('.git')
    branch = ''
    subdir = ''
    rest = (match.groupdict().get('rest') or '').strip('/')
    if rest:
        parts = rest.split('/')
        if parts[0] in {'tree', 'blob'} and len(parts) >= 2:
            branch = parts[1]
            subdir = '/'.join(parts[2:])
        else:
            subdir = rest
    return {'owner': owner, 'repo': repo, 'branch': branch, 'subdir': subdir.strip('/'), 'full_name': f'{owner}/{repo}'}

def looks_like_repo_reference(text: str) -> bool:
    try:
        parse_repo_reference(text)
    except ValueError:
        return False
    return True
TOKEN_ENVS = ('MDPRINT_GITHUB_TOKEN', 'GITHUB_TOKEN', 'GH_TOKEN')

def github_token() -> str:
    """Optional GitHub token from the environment (never stored or logged)."""
    for name in TOKEN_ENVS:
        value = os.environ.get(name, '').strip()
        if value:
            return value
    return ''

def auth_source() -> str:
    """Environment variable name supplying a token, or empty string."""
    for name in TOKEN_ENVS:
        if os.environ.get(name, '').strip():
            return name
    return ''

def request_headers(url: str='') -> dict[str, str]:
    """Headers for GitHub API/raw requests, adding auth when a token is configured."""
    headers = {'User-Agent': USER_AGENT, 'Accept': 'application/vnd.github.raw+json' if 'raw.githubusercontent.com' in url else 'application/vnd.github+json'}
    token = github_token()
    if token:
        headers['Authorization'] = f'Bearer {token}'
    return headers

def _get_bytes(url: str, opener=None, timeout: int=30) -> bytes:
    if opener is not None:
        return opener(url)
    request = urllib.request.Request(url, headers=request_headers(url))
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        detail = ''
        try:
            detail = error.read().decode('utf-8', 'replace')
        except (OSError, AttributeError):
            pass
        if error.code == 404:
            hint = '' if github_token() else ' For a private repository, set GITHUB_TOKEN (or GH_TOKEN / MDPRINT_GITHUB_TOKEN).'
            raise GitHubError('Not found on GitHub (404). Check the repository, branch, folder or file.' + hint) from error
        if error.code in {403, 429} and 'rate limit' in detail.lower():
            hint = '' if github_token() else ' Set GITHUB_TOKEN to raise the rate limit.'
            raise GitHubError('GitHub API rate limit reached. Paste the repository link directly instead of searching, or try again later.' + hint) from error
        if error.code in {401, 403} and github_token():
            raise GitHubError('GitHub refused the configured token. Check that it is valid and has access to this repository.') from error
        snippet = detail.strip().replace('\n', ' ')[:180]
        raise GitHubError(f'GitHub request failed ({error.code}): {snippet or error.reason}') from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise GitHubError(f'Could not reach GitHub: {error}') from error

def _get_json(url: str, opener=None) -> dict:
    data = _get_bytes(url, opener=opener)
    try:
        return json.loads(data.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise GitHubError(f'GitHub returned an unreadable response: {error}') from error

def normalise_topic(topic: str) -> str:
    """Normalise a GitHub topic: lowercase, hyphenated, no leading # or topic:."""
    text = str(topic or '').strip().lower()
    if text.startswith('topic:'):
        text = text[6:]
    text = text.lstrip('#').strip()
    text = re.sub(r'[\s_]+', '-', text)
    text = re.sub(r'[^a-z0-9-]', '', text)
    return text.strip('-')


def parse_search_query(query: str, topic: str = '') -> dict:
    """Split search text into keywords and topic qualifiers (topic:foo, #foo, topic=foo)."""
    terms = []
    topics = []
    for token in str(query or '').split():
        lowered = token.lower()
        if lowered.startswith('topic:'):
            value = normalise_topic(token[6:])
            if value:
                topics.append(value)
            continue
        if lowered.startswith('topic='):
            value = normalise_topic(token[6:])
            if value:
                topics.append(value)
            continue
        if token.startswith('#') and len(token) > 1:
            value = normalise_topic(token)
            if value:
                topics.append(value)
            continue
        terms.append(token)
    if topic:
        value = normalise_topic(topic)
        if value:
            topics.append(value)
    topics = list(dict.fromkeys(topics))
    parts = []
    if terms:
        parts.append(' '.join(terms))
    parts.extend(f'topic:{value}' for value in topics)
    return {'q': ' '.join(parts), 'terms': terms, 'topics': topics}


def updated_cutoff(value: str) -> str:
    """Resolve relative update filters (week/month/year) or an explicit YYYY-MM-DD date."""
    from datetime import date, timedelta
    text = str(value or '').strip().lower()
    if not text:
        return ''
    days = {'week': 7, 'month': 30, 'year': 365, 'day': 1}.get(text)
    if days is not None:
        return (date.today() - timedelta(days=days)).isoformat()
    if len(text) == 10 and text[4] == '-' and text[7] == '-':
        return text
    return ''


def build_search_query(query: str, topic: str='', *, min_stars: int=0, updated_since: str='', archived=None, license_key: str='', language: str='') -> str:
    parsed = parse_search_query(query, topic)
    parts = [parsed['q']] if parsed['q'] else []
    try:
        stars = int(min_stars or 0)
    except (TypeError, ValueError):
        stars = 0
    if stars > 0:
        parts.append(f'stars:>={stars}')
    cutoff = updated_cutoff(updated_since)
    if cutoff:
        parts.append(f'pushed:>={cutoff}')
    if archived is True:
        parts.append('archived:true')
    elif archived is False:
        parts.append('archived:false')
    license_text = str(license_key or '').strip().lower()
    if license_text and license_text != 'any':
        parts.append(f'license:{license_text}')
    language_text = str(language or '').strip()
    if language_text and language_text.lower() != 'any':
        parts.append(f'language:{language_text}')
    return ' '.join(parts)


def search_repositories(query: str, limit: int=10, opener=None, topic: str='', *, min_stars: int=0, updated_since: str='', archived=None, license_key: str='', language: str='', sort: str='stars') -> list[dict]:
    """Search public GitHub repositories by keywords, topic qualifiers and filters."""
    query = str(query or '').strip()
    if not query and not topic and not (license_key or language or min_stars or updated_since or archived is not None):
        raise GitHubError('Enter search words, a topic, or a repository link.')
    q = build_search_query(query, topic, min_stars=min_stars, updated_since=updated_since, archived=archived, license_key=license_key, language=language)
    if not q:
        raise GitHubError('Enter search words, a topic, or a repository link.')
    limit = max(1, min(int(limit), 30))
    api_sort = 'updated' if str(sort or '').lower() in ('updated', 'recent') else 'stars'
    url = f'{API_ROOT}/search/repositories?q={urllib.parse.quote_plus(q)}&per_page={limit}&sort={api_sort}&order=desc'
    data = _get_json(url, opener=opener)
    results = []
    for item in data.get('items', [])[:limit]:
        owner = (item.get('owner') or {}).get('login') or item.get('full_name', '').split('/')[0]
        repo = item.get('name', '')
        license_info = item.get('license') or {}
        results.append({
            'owner': owner, 'repo': repo, 'full_name': item.get('full_name') or f'{owner}/{repo}',
            'description': item.get('description') or '', 'stars': int(item.get('stargazers_count') or 0),
            'default_branch': item.get('default_branch') or 'main',
            'html_url': item.get('html_url') or f'https://github.com/{owner}/{repo}',
            'topics': [str(t) for t in (item.get('topics') or [])],
            'language': str(item.get('language') or ''),
            'license': str(license_info.get('spdx_id') or license_info.get('key') or ''),
            'updated_at': str(item.get('pushed_at') or item.get('updated_at') or ''),
            'archived': bool(item.get('archived', False)),
            'forks': int(item.get('forks_count') or 0),
        })
    return results

def list_branches(owner: str, repo: str, limit: int=100, opener=None) -> list[str]:
    """Branch names of a repository, most recently updated first."""
    if not owner or not repo:
        raise GitHubError('A repository is needed to list branches.')
    data = _get_json(f'{API_ROOT}/repos/{owner}/{repo}/branches?per_page={max(1, min(int(limit), 100))}', opener=opener)
    if not isinstance(data, list):
        raise GitHubError('GitHub returned an unexpected branch list.')
    names = [str(item.get('name') or '').strip() for item in data if isinstance(item, dict)]
    return [name for name in names if name]

def repository_info(owner: str, repo: str, opener=None) -> dict:
    data = _get_json(f'{API_ROOT}/repos/{owner}/{repo}', opener=opener)
    return {'owner': owner, 'repo': repo, 'full_name': data.get('full_name') or f'{owner}/{repo}', 'description': data.get('description') or '', 'default_branch': data.get('default_branch') or 'main', 'html_url': data.get('html_url') or f'https://github.com/{owner}/{repo}'}

def list_tree_entries(owner: str, repo: str, branch: str, opener=None) -> tuple[str, list[str], dict[str, int], dict[str, str]]:
    """Return tree SHA, blob paths, sizes and git blob SHAs (used for incremental updates)."""
    ref = urllib.parse.quote(branch, safe='')
    data = _get_json(f'{API_ROOT}/repos/{owner}/{repo}/git/trees/{ref}?recursive=1', opener=opener)
    sha = str(data.get('sha') or '')
    paths: list[str] = []
    sizes: dict[str, int] = {}
    blobs: dict[str, str] = {}
    for item in data.get('tree', []):
        if item.get('type') == 'blob' and item.get('path'):
            path = str(item['path'])
            paths.append(path)
            if isinstance(item.get('size'), (int, float)):
                sizes[path] = int(item['size'])
            if item.get('sha'):
                blobs[path] = str(item['sha'])
    return (sha, paths, sizes, blobs)


def list_tree_details(owner: str, repo: str, branch: str, opener=None) -> tuple[str, list[str], dict[str, int]]:
    """Return tree SHA, every blob path and known blob sizes (bytes)."""
    sha, paths, sizes, _blobs = list_tree_entries(owner, repo, branch, opener=opener)
    return (sha, paths, sizes)


def git_blob_sha(path: str | Path) -> str:
    """Git blob object SHA-1 of a local file, matching GitHub tree blob SHAs."""
    payload = Path(path).read_bytes()
    return hashlib.sha1(f'blob {len(payload)}\0'.encode('ascii') + payload).hexdigest()
_IMAGE_LINK = re.compile('!\\[[^\\]]*\\]\\(([^)\\s]+)(?:\\s+[\\"\'][^\\"\']*[\\"\'])?\\)')
_HTML_IMAGE = re.compile('<img\\b[^>]*\\bsrc=[\\"\']([^\\"\']+)[\\"\']', re.IGNORECASE)

def _local_image_targets(markdown: str, source_path: str, tree_paths: set[str]) -> list[str]:
    """Resolve relative image references to repository blob paths."""
    found: list[str] = []
    for pattern in (_IMAGE_LINK, _HTML_IMAGE):
        for raw in pattern.findall(markdown):
            target = raw.strip().strip('<>')
            if not target or target.startswith(('data:', '#', '//')) or '://' in target:
                continue
            target = urllib.parse.unquote(target.split('#', 1)[0].split('?', 1)[0])
            if posixpath.splitext(target)[1].lower() not in IMAGE_SUFFIXES:
                continue
            resolved = posixpath.normpath(posixpath.join(posixpath.dirname(source_path), target))
            if resolved.startswith('../') or resolved == '..':
                continue
            if resolved in tree_paths and resolved not in found:
                found.append(resolved)
    return found

def _safe_target(root: Path, relative: str) -> Path:
    target = (root / relative).resolve()
    if root.resolve() not in target.parents and target != root.resolve():
        raise GitHubError(f'Refusing unsafe repository path: {relative!r}')
    return target

def _read_metadata(root: Path) -> dict | None:
    path = root / '_github.json'
    if not path.is_file():
        return None
    try:
        metadata = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return metadata if isinstance(metadata, dict) else None

def _cached_result(root: Path, metadata: dict | None, *, owner: str, repo: str, branch: str, mode: str, scope: str, filter_dict: dict | None=None) -> dict | None:
    if not isinstance(metadata, dict):
        return None
    if metadata.get('repository') != f'{owner}/{repo}':
        return None
    stored_mode = str(metadata.get('mode') or 'readme')
    if stored_mode != (mode if mode in {'readme', 'all'} else 'readme'):
        return None
    if str(metadata.get('subdir') or '').strip('/') != scope:
        return None
    requested_filter = GitHubFilter.from_dict(filter_dict or {}).to_dict()
    stored_filter = GitHubFilter.from_dict(metadata.get('filter') or {}).to_dict() if 'filter' in metadata else GitHubFilter.from_dict({}).to_dict()
    if stored_filter != requested_filter:
        return None
    if 'requested_branch' in metadata:
        requested = str(metadata.get('requested_branch') or '')
        if branch and requested and (requested != branch):
            return None
        if branch and (not requested) and (str(metadata.get('branch') or '') != branch):
            return None
        if not branch and requested:
            return None
    elif branch and str(metadata.get('branch') or '') != branch:
        return None
    files = []
    for relative in metadata.get('files') or []:
        target = root / str(relative)
        if not target.is_file():
            return None
        files.append(str(target))
    assets = []
    for relative in metadata.get('assets') or []:
        target = root / str(relative)
        if not target.is_file():
            return None
        assets.append(str(target))
    actual_branch = str(metadata.get('branch') or branch)
    return {'owner': owner, 'repo': repo, 'branch': actual_branch, 'commit': str(metadata.get('tree') or ''), 'root': str(root), 'files': files, 'paths': list(metadata.get('files') or []), 'assets': assets, 'readme': str(metadata.get('readme') or ''), 'mode': stored_mode, 'filter': stored_filter, 'counts': dict(metadata.get('counts') or {}), 'info': {'owner': owner, 'repo': repo, 'full_name': f'{owner}/{repo}', 'description': '', 'default_branch': actual_branch, 'html_url': f'https://github.com/{owner}/{repo}'}, 'cached': True}

def _find_cached(owner: str, repo: str, branch: str, mode: str, scope: str, filter_dict: dict | None=None) -> dict | None:
    folder = cache_dir() / 'github'
    if not folder.is_dir():
        return None
    best = None
    best_stamp = ''
    for candidate in folder.iterdir():
        if not candidate.is_dir():
            continue
        metadata = _read_metadata(candidate)
        cached = _cached_result(candidate, metadata, owner=owner, repo=repo, branch=branch, mode=mode, scope=scope, filter_dict=filter_dict)
        if cached is None:
            continue
        stamp = str((metadata or {}).get('fetched') or '')
        if best is None or stamp > best_stamp:
            best, best_stamp = (cached, stamp)
    return best

def fetch_repository(reference: str, mode: str='readme', *, destination=None, branch: str='', subdir: str='', include_assets: bool=True, opener=None, max_files: int=200, refresh: bool=False, include='', recursive: bool=True, markdown_only: bool=True, exclude=DEFAULT_EXCLUDES, max_size_kb=None, min_size_kb=None, sort: str='path', only: list[str] | None=None) -> dict:
    """Download a repository's README or filtered Markdown files into a local cache folder.

    An existing matching cache entry (including filter identity) is reused (also offline);
    ``refresh=True`` ignores the cache and downloads again.  ``only`` restricts the download
    to a subset of the filtered repository paths (e.g. files ticked in a preview dialog);
    it takes effect on the download, not on the filter counts.
    """
    ref = parse_repo_reference(reference)
    owner, repo = (ref['owner'], ref['repo'])
    requested_branch = str(branch or ref['branch'] or '').strip()
    scope = str(subdir if subdir is not None and subdir != '' else ref['subdir']).strip('/')
    normalized_mode = mode if mode in {'readme', 'all'} else 'readme'
    wanted = None
    if only:
        wanted = {str(item).strip('/') for item in only if str(item or '').strip()}
    filter_spec = GitHubFilter.from_dict({'include': include, 'subdir': scope, 'recursive': recursive, 'markdown_only': markdown_only, 'exclude': exclude, 'max_size_kb': max_size_kb, 'min_size_kb': min_size_kb, 'sort': sort})
    filter_dict = filter_spec.to_dict()
    if not refresh:
        if destination is not None:
            root = Path(destination).expanduser()
            cached = _cached_result(root, _read_metadata(root), owner=owner, repo=repo, branch=requested_branch, mode=normalized_mode, scope=scope, filter_dict=filter_dict)
            if cached is not None:
                return cached
        else:
            cached = _find_cached(owner, repo, requested_branch, normalized_mode, scope, filter_dict=filter_dict)
            if cached is not None:
                return cached
    info = repository_info(owner, repo, opener=opener)
    branch = str(requested_branch or info['default_branch']).strip()
    sha, tree, sizes = list_tree_details(owner, repo, branch, opener=opener)
    selected, readme = select_markdown(tree, mode, scope, include=include, recursive=recursive, markdown_only=markdown_only, exclude=exclude, max_size_kb=max_size_kb, min_size_kb=min_size_kb, sort=sort, sizes=sizes)
    download = selected
    if wanted is not None:
        download = [p for p in selected if str(p).strip('/') in wanted]
        if not download:
            raise GitHubError("No selected files matched this repository's filtered set; tick files in the preview before fetching.")
        readme = readme if readme in download else ''
    outcome = filter_paths(tree, include=include, subdir=scope, recursive=recursive, markdown_only=markdown_only, exclude=exclude, max_size_kb=max_size_kb, min_size_kb=min_size_kb, sort=sort, sizes=sizes)
    counts = {key: value for key, value in outcome.to_dict().items() if key != 'paths'}
    if len(download) > max_files:
        raise GitHubError(f'This selection has {len(download)} Markdown files; the limit is {max_files}.')
    if destination is None:
        safe_branch = re.sub('[^A-Za-z0-9._-]+', '-', branch).strip('-') or 'branch'
        suffix = '' if filter_spec.is_default() else f'-f{filter_spec.digest[:8]}'
        destination = cache_dir() / 'github' / f'{owner}-{repo}-{safe_branch}-{sha[:8]}{suffix}'
    root = Path(destination).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    tree_set = set(tree)
    files: list[str] = []
    assets: list[str] = []
    for relative in download:
        url = f"{RAW_ROOT}/{owner}/{repo}/{urllib.parse.quote(branch, safe='')}/{urllib.parse.quote(relative, safe='/')}"
        payload = _get_bytes(url, opener=opener)
        target = _safe_target(root, relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        files.append(str(target))
        if include_assets:
            try:
                text = payload.decode('utf-8')
            except UnicodeDecodeError:
                continue
            for asset in _local_image_targets(text, relative, tree_set):
                if asset in assets:
                    continue
                asset_url = f"{RAW_ROOT}/{owner}/{repo}/{urllib.parse.quote(branch, safe='')}/{urllib.parse.quote(asset, safe='/')}"
                asset_target = _safe_target(root, asset)
                asset_target.parent.mkdir(parents=True, exist_ok=True)
                asset_target.write_bytes(_get_bytes(asset_url, opener=opener))
                assets.append(asset)
    metadata = {'repository': f'{owner}/{repo}', 'branch': branch, 'requested_branch': requested_branch, 'tree': sha, 'mode': normalized_mode, 'subdir': scope, 'filter': filter_dict, 'counts': counts, 'readme': readme, 'files': download, 'assets': assets, 'selected': selected, 'manual_excluded': sorted(set(selected) - set(download)) if wanted is not None else [], 'fetched': datetime.now(timezone.utc).replace(microsecond=0).isoformat()}
    (root / '_github.json').write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf-8')
    return {'owner': owner, 'repo': repo, 'branch': branch, 'commit': sha, 'root': str(root), 'files': files, 'paths': [str(p).strip('/') for p in download], 'assets': [str(_safe_target(root, item)) for item in assets], 'readme': readme, 'mode': metadata['mode'], 'filter': filter_dict, 'counts': counts, 'info': info, 'cached': False}

def fetch_repositories(references, mode: str='readme', *, destination=None, branch: str='', subdir: str='', include_assets: bool=True, opener=None, max_files: int=200, refresh: bool=False, include='', recursive: bool=True, markdown_only: bool=True, exclude=DEFAULT_EXCLUDES, max_size_kb=None, min_size_kb=None, sort: str='path', only: list[str] | None=None) -> dict:
    """Fetch several repositories in order and return their combined Markdown file list."""
    refs = [str(item).strip() for item in references if str(item).strip()]
    if not refs:
        raise GitHubError('Give at least one repository link or owner/repo.')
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
            repo_destination = Path(destination).expanduser() / f"{parsed['owner']}-{parsed['repo']}"
        fetched = fetch_repository(reference, mode, destination=repo_destination, branch=branch, subdir=subdir, include_assets=include_assets, opener=opener, max_files=max_files, refresh=refresh, include=include, recursive=recursive, markdown_only=markdown_only, exclude=exclude, max_size_kb=max_size_kb, min_size_kb=min_size_kb, sort=sort, only=only)
        repositories.append(fetched)
        for path in fetched.get('files', []):
            key = str(Path(path)).lower()
            if key not in seen_files:
                files.append(path)
                seen_files.add(key)
        for path in fetched.get('paths', []):
            if path not in paths:
                paths.append(path)
        for path in fetched.get('assets', []):
            key = str(Path(path)).lower()
            if key not in seen_assets:
                assets.append(path)
                seen_assets.add(key)
    return {'repositories': repositories, 'files': files, 'paths': paths, 'assets': assets, 'mode': mode if mode in {'readme', 'all'} else 'readme'}

def add_to_job(job, fetched: dict) -> list[str]:
    """Append fetched Markdown files to a job in order and enable combining."""
    existing = list(job.inputs or [])
    seen = {str(Path(path)).lower() for path in existing}
    added = []
    for path in fetched.get('files', []):
        if str(Path(path)).lower() not in seen:
            existing.append(path)
            seen.add(str(Path(path)).lower())
            added.append(path)
    if added:
        job.inputs = existing
        job.combine = True
    return added

def preview_blob(owner: str, repo: str, branch: str, path: str, *, char_limit: int=800, opener=None) -> dict:
    """Fetch one repository blob and return a lightweight content summary.

    Used by import dialogs to show a snippet and word count *before* downloading a whole
    repository: ``bytes`` is the fetched size, ``words`` an approximate token count and
    ``snippet`` the first ``char_limit`` characters with Markdown markers stripped on the
    first line only.  Raises :class:`GitHubError` on a fetch failure (e.g. a deleted file).
    """
    url = f"{RAW_ROOT}/{owner}/{repo}/{urllib.parse.quote(str(branch or ''), safe='')}/{urllib.parse.quote(str(path), safe='/')}"
    payload = _get_bytes(url, opener=opener)
    try:
        text = payload.decode('utf-8')
    except UnicodeDecodeError:
        text = ''
    stripped = text.replace('`', '').replace('_', '')
    stripped = text.replace('`', '').replace('_', '')
    words = len([part for part in re.split('\\s+', stripped) if part]) if text else 0
    sniff = re.sub('^\\s*(#{1,6}\\s+)?[*_>-]*\\s*[-#]{0,2}', '', text.lstrip(), flags=re.M)
    snippet = re.sub('\\s+', ' ', sniff[:char_limit]).strip()
    if len(text) > char_limit:
        snippet += ' …'
    return {'path': str(path), 'bytes': len(payload), 'words': words, 'snippet': snippet}

def build_fetched_job(fetched: dict, *, output_dir: str='', style: str='', base=None, build_handler=None) -> tuple[object, list]:
    """Build the fetched Markdown files as ONE combined document.

    Returns ``(job, results)``. ``base`` is the starting job (default: the app's
    default job); ``build_handler`` is the pipeline entry point with signature
    ``(job, style=...)`` returning build results (default: ``pipeline.build_job``).
    Sharing this one path keeps the CLI ``--build`` flow and the Qt dialog's
    fetch-and-build identical.
    """
    from . import pipeline, presets
    from .styles import get_style
    job = base if base is not None else presets.default_job()
    add_to_job(job, fetched)
    if output_dir:
        job.output_dir = str(Path(output_dir).expanduser())
    if style:
        job.css.style_id = style
        job.style_id = style
    style_obj = get_style(job.css.style_id or job.style_id, job.css.style_dir or None)
    results = (build_handler if build_handler is not None else pipeline.build_job)(job, style=style_obj)
    return (job, list(results))
from .github_update import find_existing_import, preview_repository_update, update_repository  # noqa: E402

__all__ = ['find_existing_import', 'preview_repository_update', 'update_repository', 'list_tree_entries', 'git_blob_sha', 'normalise_topic', 'parse_search_query', 'build_search_query', 'updated_cutoff', 'API_ROOT', 'DEFAULT_EXCLUDES', 'FILTER_SORTS', 'FilterOutcome', 'GitHubError', 'GitHubFilter', 'IMAGE_SUFFIXES', 'MARKDOWN_SUFFIXES', 'RAW_ROOT', 'TEXT_SUFFIXES', 'TOKEN_ENVS', 'USER_AGENT', '_GITHUB_URL', '_HTML_IMAGE', '_IMAGE_LINK', '_SLUG', '_SSH', '_cached_result', '_excluded', '_find_cached', '_get_bytes', '_get_json', '_include_matches', '_is_glob', '_local_image_targets', '_read_metadata', '_readme_rank', '_safe_target', 'add_to_job', 'auth_source', 'build_fetched_job', 'fetch_repositories', 'fetch_repository', 'filter_paths', 'github_token', 'list_branches', 'list_tree_details', 'looks_like_repo_reference', 'parse_exclude_patterns', 'parse_include_terms', 'parse_repo_reference', 'preview_blob', 'repository_info', 'request_headers', 'search_repositories', 'select_markdown']
