"""The print-run log: one record per build, one per actual print.

Everything mdprint produces is reproducible from a job and an input, but *what was run
when* — the sequence of builds, the sheets that came out, and above all the prints that
left the machine — is not recoverable from the output folder.  This module keeps that
history in a single user-level JSON-lines file:

    %LOCALAPPDATA%/mdprint/printlog.jsonl        (Windows)
    $XDG_CONFIG_HOME/mdprint/printlog.jsonl      (fallback)
    ~/.mdprint/printlog.jsonl                    (last resort)

``MDPRINT_PRINTLOG`` overrides the path, so a test never touches the user's own file.

One JSON object per line, in the order things happened.  A ``build`` record says what was
built and with which settings digest (``keys.stable_digest``), a ``print`` record says what
was sent and to which printer — the two questions ``mdprint printlog`` answers.

Writing the log must **never** break a build: a full disk or a read-only folder raises
``OSError`` from here and the caller turns it into a visible warning and carries on.  Nothing
in this module swallows an exception.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
from pathlib import Path

from .keys import stable_digest

__all__ = ["LOG_ENV", "log_path", "notes_path", "record_key", "notes", "set_note",
           "record_note", "read_with_notes", "settings_digest", "record_build",
           "record_print", "record_pdf", "open_record", "describe", "read"]

#: environment override for the log file (tests point this at a scratch folder)
LOG_ENV = "MDPRINT_PRINTLOG"

#: job keys that describe *where/how it ran*, not the setting — left out of the digest
_SESSION_KEYS = frozenset({"inputs", "output_dir", "open_after"})


def log_path() -> Path:
    """Where the print-run log lives (``MDPRINT_PRINTLOG`` wins)."""
    env = os.environ.get(LOG_ENV)
    if env:
        return Path(env).expanduser()
    from . import paths
    return paths.config_dir() / "printlog.jsonl"


def _flatten(data: dict, prefix: str = "") -> dict:
    """Nested spec dicts → dotted leaf keys, so the digest is order- and shape-stable."""
    out: dict = {}
    for key, value in (data or {}).items():
        name = f"{prefix}{key}"
        if isinstance(value, dict):
            out.update(_flatten(value, name + "."))
        else:
            out[name] = value
    return out


def settings_digest(job) -> str:
    """A stable digest of everything that decides a build — the same idea as a cache key.

    Session fields (the input list, the output folder, open-after) are dropped: two builds of
    the same document with the same settings into different folders are the *same* run, and
    the digest has to say so.
    """
    data = job.to_dict() if hasattr(job, "to_dict") else dict(job or {})
    flat = _flatten(data)
    parts = [f"{key}={flat[key]}" for key in sorted(flat)
             if key.split(".", 1)[0] not in _SESSION_KEYS]
    return stable_digest(*parts)


def _timestamp() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def _append(record: dict, path: str | Path | None = None) -> Path:
    """Append one JSON line.  May raise ``OSError`` — the caller warns, the build carries on."""
    target = Path(path) if path else log_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return target


def record_build(result, job, *, path: str | Path | None = None) -> Path:
    """Append one record for a finished build.  Raises ``OSError`` if the log cannot be written."""
    record = {
        "kind": "build",
        "timestamp": _timestamp(),
        "input": Path(str(getattr(result, "source", "") or "")).name,
        "mode": getattr(result, "mode", "") or getattr(job, "mode", ""),
        "style": getattr(result, "style", "") or "",
        "logical_pages": int(getattr(result, "logical_pages", 0) or 0),
        "sheets": int(getattr(result, "sheets", 0) or 0),
        "engine": str(getattr(result, "engine", "") or ""),
        "pdf": str(getattr(result, "print_pdf", "") or ""),
        "reader_pdf": str(getattr(result, "reader_pdf", "") or ""),
        "job_path": str(getattr(result, "job_path", "") or ""),
        "digest": settings_digest(job),
    }
    return _append(record, path)


def record_pdf(record: dict) -> Path | None:
    """The existing proof PDF for a history entry (print build pdf first, then reader)."""
    for key in ("pdf", "reader_pdf"):
        raw = str((record or {}).get(key, "") or "").strip()
        if raw:
            candidate = Path(raw).expanduser()
            if candidate.is_file():
                return candidate
    return None


def _launch(path: Path) -> None:
    if os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        import subprocess

        subprocess.Popen(["xdg-open", str(path)])


def open_record(record: dict, launcher=None) -> Path:
    """Open the proof PDF linked to a history entry, returning its path."""
    path = record_pdf(record)
    if path is None:
        raise FileNotFoundError("No existing proof PDF is linked to this history entry.")
    (launcher or _launch)(path)
    return path


def record_print(report: dict, job=None, *, path: str | Path | None = None) -> Path:
    """Append one record for an actual print.  Raises ``OSError`` if the log cannot be written."""
    record = {
        "kind": "print",
        "timestamp": _timestamp(),
        "pdf": str(report.get("pdf", "") or ""),
        "printer": str(report.get("printer", "") or "") or "(system default)",
        "tool": str(report.get("tool", "") or ""),
        "paper": str(report.get("paper", "") or "") or (getattr(getattr(job, "sheet", None),
                                                              "paper", "") or ""),
        "command": str(report.get("command", "") or ""),
    }
    return _append(record, path)



def notes_path(path: str | Path | None = None) -> Path:
    """Sidecar JSON file holding proof notes keyed by history-record identity."""
    target = Path(path) if path else log_path()
    return target.with_name(target.stem + "-notes.json")


def record_key(record: dict) -> str:
    """Stable identity for a history entry (timestamp + kind + identifying fields)."""
    record = record or {}
    return stable_digest(
        str(record.get("kind", "")), str(record.get("timestamp", "")),
        str(record.get("input", "") or record.get("pdf", "")),
        str(record.get("digest", "")), str(record.get("printer", "")),
        str(record.get("tool", "")))


def notes(path: str | Path | None = None) -> dict[str, str]:
    """Read saved proof notes; a missing or damaged sidecar reads as empty."""
    target = notes_path(path)
    if not target.is_file():
        return {}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return {str(key): str(value) for key, value in data.items() if isinstance(value, str)} \
        if isinstance(data, dict) else {}


def set_note(record: dict, text: str, path: str | Path | None = None) -> Path:
    """Attach or clear a note for one history record; returns the sidecar path."""
    target = notes_path(path)
    stored = notes(path)
    key = record_key(record)
    text = str(text or "").strip()
    if text:
        stored[key] = text
    else:
        stored.pop(key, None)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(stored, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                      encoding="utf-8")
    return target


def record_note(record: dict, path: str | Path | None = None) -> str:
    return notes(path).get(record_key(record), "")


def read_with_notes(path: str | Path | None = None, *, tail: int = 0) -> list[dict]:
    """Read history entries with their saved ``note`` attached when present."""
    stored = notes(path)
    result = []
    for record in read(path, tail=tail):
        note = stored.get(record_key(record))
        result.append({**record, "note": note} if note else record)
    return result


def describe(record: dict) -> str:
    """One line for `mdprint printlog`: a build's shape, or a print's destination."""
    kind = str(record.get("kind", "?"))
    stamp = str(record.get("timestamp", ""))
    if kind == "build":
        text = (f"{stamp}  build  {record.get('input', '?')}  "
                f"{record.get('mode', '')}/{record.get('style', '')}  "
                f"{record.get('logical_pages', 0)}p \u2192 {record.get('sheets', 0)}s  "
                f"engine {record.get('engine', '?')}  #{record.get('digest', '')}")
        return text + (f"  — note: {record['note']}" if record.get("note") else "")
    if kind == "print":
        return (f"{stamp}  print  {record.get('pdf', '?')}  \u2192  "
                f"{record.get('printer', '?')}  "
                f"[{record.get('tool', '')} {record.get('paper', '')}]")
    return f"{stamp}  {kind}"


def read(path: str | Path | None = None, *, tail: int = 0) -> list[dict]:
    """Read the log back, oldest first; ``tail > 0`` keeps only the last ``tail`` records.

    A line that is not valid JSON is skipped, not fatal: a half-written line at the end of a
    crashed run must not stop the whole log from being read.
    """
    target = Path(path) if path else log_path()
    if not target.is_file():
        return []
    records: list[dict] = []
    try:
        text = target.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except ValueError:                  # a torn/edited line: skip it, keep the rest
            continue
    if tail and tail > 0:
        records = records[-tail:]
    return records
