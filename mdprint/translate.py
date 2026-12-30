"""Automatic Chinese → English translation for Markdown sources (enabled by default)."""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from .ai_modules import AIResponseError, AIUnavailable
from .cache import cache_dir

CHINESE_RE = re.compile('[\u3400-\u4dbf\u4e00-\u9fff]')
TRANSLATE_ENV = 'MDPRINT_TRANSLATE_ZH'
SYSTEM_PROMPT = (
    'Translate Chinese text in this Markdown document to natural English. '
    'Preserve Markdown structure exactly: headings, lists, tables, links, images, HTML tags, '
    'code spans/fences, math, reference definitions and punctuation markers. Keep code, URLs, '
    'file names, placeholders and proper names unchanged. Return only the translated Markdown, '
    'with no commentary or code fence around the answer.'
)


class TranslationUnavailable(RuntimeError):
    """The configured translation model could not be reached or returned no usable text."""


def translation_enabled() -> bool:
    return str(os.environ.get(TRANSLATE_ENV, '1')).strip().lower() not in {'0', 'false', 'no', 'off'}


def chinese_count(text: str) -> int:
    return len(CHINESE_RE.findall(str(text or '')))


def needs_translation(text: str) -> bool:
    """True for documents that are substantially Chinese (not short mixed samples)."""
    if not translation_enabled():
        return False
    source = str(text or '')
    count = chinese_count(source)
    if count < 20:
        return False
    visible = len(re.sub(r'\s+', '', source))
    return bool(visible) and count / visible >= 0.12


def _chunks(text: str, limit: int = 2800) -> list[str]:
    """Split at blank-line boundaries while keeping code fences intact where possible."""
    if len(text) <= limit:
        return [text]
    parts = []
    current = ''
    in_fence = False
    for line in text.splitlines(keepends=True):
        stripped = line.lstrip()
        if stripped.startswith('```'):
            in_fence = not in_fence
        if not in_fence and len(current) + len(line) > limit and current.strip():
            parts.append(current)
            current = line
        else:
            current += line
    if current:
        parts.append(current)
    return parts or [text]


def chat_translate(text: str, *, timeout: int = 90, opener=None) -> str:
    """Translate one Markdown chunk with the saved/configured AI provider."""
    from . import ai_styles

    config = ai_styles.ai_config()
    payload = {
        'model': config['model'],
        'messages': [
            {'role': 'system', 'content': SYSTEM_PROMPT},
            {'role': 'user', 'content': text},
        ],
        'temperature': 0.1,
    }
    try:
        data = ai_styles._post_json(config['endpoint'], payload, config['api_key'], opener=opener, timeout=timeout)
    except (AIUnavailable, AIResponseError) as error:
        raise TranslationUnavailable(str(error)) from error
    if not isinstance(data, dict):
        raise TranslationUnavailable('Translation endpoint returned an unexpected response.')
    try:
        translated = ai_styles._message_text(data).strip()
    except AIResponseError as error:
        raise TranslationUnavailable(str(error)) from error
    if not translated:
        raise TranslationUnavailable('Translation endpoint returned an empty reply.')
    return translated


def _cache_root() -> Path:
    return cache_dir() / 'translations'


def translate_text(text: str, *, opener=None, timeout: int = 90, use_cache: bool = True) -> str:
    if not needs_translation(text):
        return text
    import json

    from . import ai_styles

    model = ai_styles.ai_config().get('model', 'default')
    parts = []
    cache_root = _cache_root() if use_cache else None
    for chunk in _chunks(text):
        if not chinese_count(chunk):
            parts.append(chunk)
            continue
        translated = None
        cache_file = None
        if cache_root is not None:
            key = hashlib.sha256(f'{model}\x00{chunk}'.encode('utf-8')).hexdigest()
            cache_file = cache_root / f'{key}.json'
            if cache_file.is_file():
                try:
                    saved = json.loads(cache_file.read_text(encoding='utf-8'))
                    if isinstance(saved, dict) and isinstance(saved.get('text'), str):
                        translated = saved['text']
                except (OSError, ValueError):
                    translated = None
        if translated is None:
            translated = chat_translate(chunk, timeout=timeout, opener=opener)
            if cache_file is not None:
                try:
                    cache_file.parent.mkdir(parents=True, exist_ok=True)
                    cache_file.write_text(json.dumps({'model': model, 'text': translated}, ensure_ascii=False), encoding='utf-8')
                except OSError:
                    translated = translated
        parts.append(translated)
    return ''.join(parts)


def translate_markdown(text: str, notes: list[str] | None = None, **kwargs) -> str:
    """Translate Chinese Markdown to English; keep the source and add a note on failure."""
    if not needs_translation(text):
        return text
    try:
        return translate_text(text, **kwargs)
    except (TranslationUnavailable, OSError) as error:
        if notes is not None:
            notes.append(f'Chinese text kept — translation unavailable: {error}')
        return text


__all__ = [
    'CHINESE_RE', 'SYSTEM_PROMPT', 'TRANSLATE_ENV', 'TranslationUnavailable', 'chat_translate',
    'chinese_count', 'needs_translation', 'translate_markdown', 'translate_text', 'translation_enabled',
]
