"""Versioned job JSON schema migrations.

Every saved job carries ``schema_version``.  Older documents (which predate the
field, so version 0) are upgraded by a small chain of pure data migrations before
``Job`` is constructed.  The report returned with the migrated data is kept on the
job (``job.migration_report``) and ``Job.load`` writes a one-time ``.vN.bak`` copy
of the original file before returning a migrated job.
"""
from __future__ import annotations

import copy

JOB_SCHEMA_VERSION = 3


def _v0_to_v1(data: dict) -> list[dict]:
    """Version 0 was unversioned JSON; v1 only introduces the version stamp."""
    return []


def _v1_to_v2(data: dict) -> list[dict]:
    """v2 normalises legacy mode spellings into their current names."""
    aliases = {"pocketmod": "zine", "cards": "labels", "badges": "labels"}
    changes: list[dict] = []
    requested = str(data.get("mode", "") or "").strip().lower()
    if requested in aliases and data.get("mode") != aliases[requested]:
        data["mode"] = aliases[requested]
        changes.append({"path": "mode", "old": requested, "new": aliases[requested]})
    return changes


def _v2_to_v3(data: dict) -> list[dict]:
    """v3 introduces ``content.patterns``; existing jobs get an empty ordered mapping."""
    content = data.get("content")
    if not isinstance(content, dict):
        content = {}
        data["content"] = content
    if "patterns" in content:
        return []
    content["patterns"] = {}
    return [{"path": "content.patterns", "old": None, "new": {}}]


MIGRATIONS = {0: _v0_to_v1, 1: _v1_to_v2, 2: _v2_to_v3}


def migrate_job_data(data: dict) -> tuple[dict, dict]:
    """Return ``(migrated_data, report)`` without mutating the caller's dict."""
    working = copy.deepcopy(dict(data or {}))
    raw_version = working.get("schema_version", 0)
    try:
        version = int(raw_version or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid job schema version: {raw_version!r}") from exc
    if version < 0:
        raise ValueError(f"Invalid job schema version: {raw_version!r}")
    if version > JOB_SCHEMA_VERSION:
        raise ValueError(
            f"Job schema version {version} is newer than supported version {JOB_SCHEMA_VERSION}."
        )
    original = version
    changes: list[dict] = []
    while version < JOB_SCHEMA_VERSION:
        migration = MIGRATIONS.get(version)
        if migration is None:
            raise ValueError(f"No migration registered for job schema version {version}.")
        changes.extend(migration(working) or [])
        new_version = version + 1
        working["schema_version"] = new_version
        changes.append({"path": "schema_version", "old": version, "new": new_version})
        version = new_version
    report = {"from": original, "to": version, "changes": changes}
    return working, report


def backup_path(path, from_version: int):
    """Where ``Job.load`` keeps the original of a migrated job file."""
    from pathlib import Path

    p = Path(path)
    return p.with_name(f"{p.name}.v{int(from_version)}.bak")
