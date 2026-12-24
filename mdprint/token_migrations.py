"""Versioned token-vocabulary migrations for legacy CSS-variable names.

Version 1 establishes the canonical vocabulary.  Older jobs may still carry
renamed or split variable names in their raw variable maps; ``migrate_variables``
maps them forward without touching current names and never overwrites a value a
job has already written under the canonical name.
"""
from __future__ import annotations

from .tokens import TOKEN_VERSION

#: Private variable name -> canonical name (renamed variables).
RENAMES: dict[str, str] = {
    "--mdp-page-width": "--mdp-page-w",
    "--mdp-page-height": "--mdp-page-h",
    "--mdp-paragraph-gap": "--mdp-para-gap",
    "--mdp-block-spacing": "--mdp-block-gap",
}

#: One legacy variable -> the canonical variables it was split into.
SPLITS: dict[str, tuple[str, ...]] = {
    "--mdp-margin": ("--mdp-margin-t", "--mdp-margin-r", "--mdp-margin-b", "--mdp-margin-l"),
    "--mdp-table-rules": ("--mdp-table-rule-h", "--mdp-table-rule-v"),
}


def migrate_variables(mapping: dict | None, *, from_version: int = 0) -> dict[str, str]:
    """Return a migrated copy of a raw variable map.

    ``from_version`` is the vocabulary version that wrote the map; 0 means a
    pre-versioned/legacy job.  A future version raises ``ValueError`` rather than
    silently guessing.
    """
    out = {str(key): str(value) for key, value in (mapping or {}).items()}
    version = int(from_version)
    if version > TOKEN_VERSION:
        raise ValueError(f"token vocabulary version {version} is newer than {TOKEN_VERSION}")
    while version < TOKEN_VERSION:
        if version == 0:
            for old, new in RENAMES.items():
                if old in out:
                    value = out.pop(old)
                    out.setdefault(new, value)
            for old, targets in SPLITS.items():
                if old in out:
                    value = out.pop(old)
                    for target in targets:
                        out.setdefault(target, value)
        version += 1
    return out


def migrate_job(job, *, from_version: int = 0):
    """Migrate both raw-variable maps on *job* in place and return it."""
    if getattr(job, "css", None) is not None:
        job.css.variables = migrate_variables(job.css.variables, from_version=from_version)
    if getattr(job, "content", None) is not None:
        job.content.variables = migrate_variables(job.content.variables, from_version=from_version)
    return job
