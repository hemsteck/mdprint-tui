"""Named Qt workspace layouts stored as portable base64 JSON (Qt-free encoding)."""
from __future__ import annotations

import base64
import json
import re

VERSION = 1
PREFIX = 'workspaces/'
MAX_NAME = 60
_BAD_NAME = re.compile('[<>:"/\\\\|?*\\x00-\\x1f]')

def clean_name(name) -> str:
    value = str(name or '').strip()
    if not value:
        raise ValueError('Workspace layout name cannot be empty.')
    if len(value) > MAX_NAME:
        raise ValueError(f'Workspace layout name must be at most {MAX_NAME} characters.')
    if _BAD_NAME.search(value):
        raise ValueError('Workspace layout name cannot contain < > : " / \\ | ? * or control characters.')
    if value in {'.', '..'}:
        raise ValueError('Workspace layout name is reserved.')
    return value

def _encode_bytes(value) -> str:
    if value is None:
        return ''
    if isinstance(value, memoryview):
        value = value.tobytes()
    if isinstance(value, bytearray):
        value = bytes(value)
    if isinstance(value, str):
        return value
    return base64.b64encode(bytes(value)).decode('ascii')

def _decode_bytes(text, field: str) -> bytes:
    if not text:
        return b''
    try:
        return base64.b64decode(str(text).encode('ascii'), validate=True)
    except (ValueError, TypeError) as error:
        raise ValueError(f'Workspace layout has invalid {field} data.') from error

def encode_state(*, geometry, panels, preview: int=0, preview_tab: str='', documents_visible: bool=True, imposition_visible: bool=True, settings_visible: bool=True, style_visible: bool=True, blocks_visible: bool=True, document_visible: bool=True, modules_visible: bool=True, design_visible: bool=True, vivliostyle_visible: bool=True) -> str:
    style_visible = bool(style_visible) and bool(design_visible)
    payload = {'version': VERSION, 'layout_version': 2, 'geometry': _encode_bytes(geometry), 'panels': _encode_bytes(panels), 'preview': int(preview or 0), 'preview_tab': str(preview_tab or ''), 'documents_visible': bool(documents_visible), 'imposition_visible': bool(imposition_visible), 'settings_visible': bool(settings_visible), 'style_visible': bool(style_visible), 'blocks_visible': bool(blocks_visible), 'document_visible': bool(document_visible), 'modules_visible': bool(modules_visible), 'vivliostyle_visible': bool(vivliostyle_visible)}
    return json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False)

def decode_state(text) -> dict:
    if isinstance(text, bytes):
        text = text.decode('utf-8', errors='replace')
    try:
        payload = json.loads(str(text or ''))
    except ValueError as error:
        raise ValueError('Workspace layout data is not valid JSON.') from error
    if not isinstance(payload, dict):
        raise ValueError('Workspace layout data must be an object.')
    version = payload.get('version')
    if version != VERSION:
        raise ValueError(f'Unsupported workspace layout version: {version!r}.')
    try:
        preview = int(payload.get('preview', 0))
    except (TypeError, ValueError):
        preview = 0
    legacy_design = bool(payload.get('design_visible', True))
    return {'version': VERSION, 'layout_version': int(payload.get('layout_version', 1) or 1), 'geometry': _decode_bytes(payload.get('geometry', ''), 'geometry'), 'panels': _decode_bytes(payload.get('panels', ''), 'panels'), 'preview': max(0, preview), 'preview_tab': str(payload.get('preview_tab', '') or ''), 'documents_visible': bool(payload.get('documents_visible', True)), 'imposition_visible': bool(payload.get('imposition_visible', True)), 'settings_visible': bool(payload.get('settings_visible', True)), 'style_visible': bool(payload.get('style_visible', legacy_design)), 'blocks_visible': bool(payload.get('blocks_visible', True)), 'document_visible': bool(payload.get('document_visible', True)), 'modules_visible': bool(payload.get('modules_visible', True)), 'vivliostyle_visible': bool(payload.get('vivliostyle_visible', True))}

def _key(name: str) -> str:
    return PREFIX + clean_name(name)

def list_names(settings) -> list[str]:
    """Stored workspace names, case-insensitively sorted."""
    try:
        keys = list(settings.allKeys()) if hasattr(settings, 'allKeys') else list(settings.childKeys())
    except (AttributeError, TypeError):
        keys = []
    names = []
    for key in keys:
        text = str(key)
        if text.startswith(PREFIX):
            name = text[len(PREFIX):]
            if name:
                names.append(name)
    return sorted(dict.fromkeys(names), key=lambda value: (value.casefold(), value))

def get(settings, name: str) -> dict | None:
    raw = settings.value(_key(name))
    if not raw:
        return None
    try:
        return decode_state(raw)
    except ValueError:
        return None

def save(settings, name: str, state_text: str) -> str:
    clean = clean_name(name)
    decode_state(state_text)
    settings.setValue(PREFIX + clean, state_text)
    sync = getattr(settings, 'sync', None)
    if callable(sync):
        sync()
    return clean

def delete(settings, name: str) -> bool:
    clean = clean_name(name)
    key = PREFIX + clean
    if not settings.value(key):
        return False
    settings.remove(key)
    sync = getattr(settings, 'sync', None)
    if callable(sync):
        sync()
    return True

def exists(settings, name: str) -> bool:
    try:
        return bool(settings.value(_key(name)))
    except ValueError:
        return False
__all__ = ['MAX_NAME', 'PREFIX', 'VERSION', 'clean_name', 'decode_state', 'delete', 'encode_state', 'exists', 'get', 'list_names', 'save']
