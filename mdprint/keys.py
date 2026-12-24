"""Stable, cross-process cache keys.

Python salts the hash of ``str``/``bytes`` per process (``PYTHONHASHSEED``), so
``hash()`` must never key a cache that outlives a single run.  The sample, preview
and page-count caches are all *read on the next start* — a salted key misses every
time, so the cache only ever grows and the documented "cached sample" never appears.

A digest of the same input is stable across processes, Python versions and machines,
which is what these helpers provide.  Verification: ``tests/test_cache_keys.py``
spawns two interpreters and asserts the key is identical.
"""
from __future__ import annotations

import hashlib

__all__ = ["stable_digest", "stable_key", "cache_identity"]


def _raw(parts) -> bytes:
    return "|".join(str(p) for p in parts).encode("utf-8")


def stable_digest(*parts: object, digits: int = 10) -> str:
    """A fixed-width decimal key, stable across processes (cache filenames)."""
    value = int.from_bytes(hashlib.blake2b(_raw(parts), digest_size=8).digest(), "big")
    return f"{value % (10 ** digits):0{digits}d}"


def stable_key(*parts: object) -> str:
    """A short hex key, stable across processes (cache lookups, dictionaries)."""
    return hashlib.blake2b(_raw(parts), digest_size=8).hexdigest()


def cache_identity(*parts: object) -> str:
    """Cache-key digest including the current token-registry hash.

    Registry metadata changes (kinds, defaults, CSS-variable ownership) can alter
    anything derived from settings, so derived caches should key through this.
    """
    from .settings_schema import registry_hash

    return stable_key("registry", registry_hash(), *parts)
