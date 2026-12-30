"""Incremental GitHub import updates: detect changed/new files and refresh the cache."""
from __future__ import annotations

import json
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

from .github_import import (
    DEFAULT_EXCLUDES,
    RAW_ROOT,
    GitHubFilter,
    _cached_result,
    _find_cached,
    _get_bytes,
    _local_image_targets,
    _read_metadata,
    _safe_target,
    fetch_repository,
    git_blob_sha,
    list_tree_entries,
    parse_repo_reference,
    repository_info,
    select_markdown,
)


def find_existing_import(reference: str, mode: str='readme', *, branch: str='', subdir: str='', include='', recursive: bool=True, markdown_only: bool=True, exclude=DEFAULT_EXCLUDES, max_size_kb=None, min_size_kb=None, sort: str='path') -> dict | None:
    """Return the cached fetched import matching a repository and filter, without network access."""
    ref = parse_repo_reference(reference)
    owner, repo = (ref['owner'], ref['repo'])
    requested_branch = str(branch or ref['branch'] or '').strip()
    scope = str(subdir if subdir is not None and subdir != '' else ref['subdir']).strip('/')
    normalized_mode = mode if mode in {'readme', 'all'} else 'readme'
    filter_spec = GitHubFilter.from_dict({'include': include, 'subdir': scope, 'recursive': recursive, 'markdown_only': markdown_only, 'exclude': exclude, 'max_size_kb': max_size_kb, 'min_size_kb': min_size_kb, 'sort': sort})
    return _find_cached(owner, repo, requested_branch, normalized_mode, scope, filter_dict=filter_spec.to_dict())


def preview_repository_update(reference: str, mode: str='readme', *, branch: str='', subdir: str='', opener=None, include='', recursive: bool=True, markdown_only: bool=True, exclude=DEFAULT_EXCLUDES, max_size_kb=None, min_size_kb=None, sort: str='path', destination=None) -> dict:
    """Compare a remote repository tree with an existing cached import without downloading files."""
    ref = parse_repo_reference(reference)
    owner, repo = (ref['owner'], ref['repo'])
    requested_branch = str(branch or ref['branch'] or '').strip()
    scope = str(subdir if subdir is not None and subdir != '' else ref['subdir']).strip('/')
    normalized_mode = mode if mode in {'readme', 'all'} else 'readme'
    filter_spec = GitHubFilter.from_dict({'include': include, 'subdir': scope, 'recursive': recursive, 'markdown_only': markdown_only, 'exclude': exclude, 'max_size_kb': max_size_kb, 'min_size_kb': min_size_kb, 'sort': sort})
    filter_dict = filter_spec.to_dict()
    existing = None
    if destination is not None:
        root = Path(destination).expanduser()
        metadata = _read_metadata(root)
        existing = _cached_result(root, metadata, owner=owner, repo=repo, branch=requested_branch, mode=normalized_mode, scope=scope, filter_dict=filter_dict)
    else:
        root = None
        existing = _find_cached(owner, repo, requested_branch, normalized_mode, scope, filter_dict=filter_dict)
        metadata = _read_metadata(Path(existing['root'])) if existing else None
    if existing is None or metadata is None:
        return {'existing': False, 'owner': owner, 'repo': repo, 'root': str(root) if root else '', 'changes': {'added': [], 'changed': [], 'removed': [], 'unchanged': []}, 'files_to_fetch': [], 'manual_excluded': []}
    info = repository_info(owner, repo, opener=opener)
    actual_branch = str(requested_branch or info['default_branch']).strip()
    sha, tree, sizes, blobs = list_tree_entries(owner, repo, actual_branch, opener=opener)
    selected, readme = select_markdown(tree, mode, scope, include=include, recursive=recursive, markdown_only=markdown_only, exclude=exclude, max_size_kb=max_size_kb, min_size_kb=min_size_kb, sort=sort, sizes=sizes)
    manual = {str(path).strip('/') for path in (metadata.get('manual_excluded') or []) if path}
    available = [path for path in selected if str(path).strip('/') not in manual]
    previous = [str(path).strip('/') for path in (metadata.get('files') or [])]
    previous_set = set(previous)
    root_path = Path(existing['root'])
    added = [path for path in available if path not in previous_set]
    changed = []
    unchanged = []
    for path in available:
        if path not in previous_set:
            continue
        local = root_path / path
        if not local.is_file() or (blobs.get(path) and git_blob_sha(local) != blobs.get(path)):
            changed.append(path)
        else:
            unchanged.append(path)
    removed = [path for path in previous if path not in available and path not in manual]
    return {
        'existing': True, 'root': str(root_path), 'owner': owner, 'repo': repo, 'branch': actual_branch,
        'commit': sha, 'tree': sha, 'metadata': metadata, 'info': info, 'selected': available,
        'readme': readme if readme in available else '', 'manual_excluded': sorted(manual),
        'changes': {'added': added, 'changed': changed, 'removed': removed, 'unchanged': unchanged},
        'files_to_fetch': added + changed,
    }


def update_repository(reference: str, mode: str='readme', *, destination=None, branch: str='', subdir: str='', include_assets: bool=True, opener=None, include='', recursive: bool=True, markdown_only: bool=True, exclude=DEFAULT_EXCLUDES, max_size_kb=None, min_size_kb=None, sort: str='path', only: list[str] | None=None) -> dict:
    """Refresh an existing fetched import: download only changed/new Markdown and assets."""
    preview = preview_repository_update(reference, mode, branch=branch, subdir=subdir, opener=opener, include=include, recursive=recursive, markdown_only=markdown_only, exclude=exclude, max_size_kb=max_size_kb, min_size_kb=min_size_kb, sort=sort, destination=destination)
    if not preview.get('existing'):
        return fetch_repository(reference, mode, destination=destination, branch=branch, subdir=subdir, include_assets=include_assets, opener=opener, include=include, recursive=recursive, markdown_only=markdown_only, exclude=exclude, max_size_kb=max_size_kb, min_size_kb=min_size_kb, sort=sort, only=only)
    owner, repo = (preview['owner'], preview['repo'])
    branch = preview['branch']
    root = Path(preview['root'])
    metadata = dict(preview.get('metadata') or {})
    manual = set(preview.get('manual_excluded') or [])
    selected = list(preview.get('selected') or [])
    if only is not None:
        wanted = {str(item).strip('/') for item in only if str(item or '').strip()}
        manual |= {path for path in selected if path not in wanted}
        selected = [path for path in selected if path not in manual]
    changes = preview['changes']
    if only is not None:
        changes = {'added': [p for p in changes['added'] if p in selected], 'changed': [p for p in changes['changed'] if p in selected], 'removed': [p for p in changes['removed'] if p in selected], 'unchanged': [p for p in changes['unchanged'] if p in selected]}
    fetch_paths = list(changes['added']) + list(changes['changed'])
    root.mkdir(parents=True, exist_ok=True)
    _, tree, _sizes, blobs = list_tree_entries(owner, repo, branch, opener=opener)
    tree_set = set(tree)
    files_map = {}
    assets = [str(path).strip('/') for path in (metadata.get('assets') or [])]
    for relative in selected:
        target = _safe_target(root, relative)
        if relative in fetch_paths:
            url = f"{RAW_ROOT}/{owner}/{repo}/{urllib.parse.quote(branch, safe='')}/{urllib.parse.quote(relative, safe='/')}"
            payload = _get_bytes(url, opener=opener)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
            if include_assets:
                try:
                    text = payload.decode('utf-8')
                except UnicodeDecodeError:
                    text = ''
                for asset in _local_image_targets(text, relative, tree_set):
                    if asset not in assets:
                        assets.append(asset)
        if target.is_file():
            files_map[relative] = str(target)
    for asset in list(assets):
        asset_target = _safe_target(root, asset)
        if not asset_target.is_file() or (blobs.get(asset) and git_blob_sha(asset_target) != blobs.get(asset)):
            url = f"{RAW_ROOT}/{owner}/{repo}/{urllib.parse.quote(branch, safe='')}/{urllib.parse.quote(asset, safe='/')}"
            asset_target.parent.mkdir(parents=True, exist_ok=True)
            asset_target.write_bytes(_get_bytes(url, opener=opener))
    files = [files_map[path] for path in selected if path in files_map]
    metadata.update({
        'branch': branch, 'tree': preview['tree'], 'files': selected, 'assets': assets,
        'selected': selected if only is None else list(preview.get('selected') or selected),
        'manual_excluded': sorted(manual), 'readme': preview.get('readme') or '',
        'fetched': datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    })
    (root / '_github.json').write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf-8')
    return {
        'owner': owner, 'repo': repo, 'branch': branch, 'commit': preview['tree'], 'root': str(root),
        'files': files, 'paths': selected, 'assets': [str(_safe_target(root, item)) for item in assets],
        'readme': metadata['readme'], 'mode': metadata.get('mode', 'readme'), 'filter': metadata.get('filter') or {},
        'counts': metadata.get('counts') or {}, 'info': preview.get('info') or {}, 'cached': False,
        'updated': bool(fetch_paths or changes['removed']), 'changes': changes, 'previous_root': str(root),
    }


__all__ = ["find_existing_import", "preview_repository_update", "update_repository"]
