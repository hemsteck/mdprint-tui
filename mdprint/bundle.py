"""`mdprint build --bundle out.zip`: one zip that rebuilds the document somewhere else.

The bundle is the whole recipe: the Markdown source(s), every image they reference (read
from the markup the renderer already produced), the stylesheet the build actually used,
the job JSON that records the settings, and a README that says how to put it back together.

Member names are **relative** (never an absolute path) and mirror the layout on disk, so an
extracted bundle rebuilds as-is: the Markdown sits beside the folders its image links point
into.  The zip is assembled with `zipfile` only — nothing is written to the output folder
beyond the zip itself.
"""
from __future__ import annotations

import hashlib
import json
import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path

README_NAME = "README.txt"
JOB_NAME = "job.json"
CSS_NAME = "style.css"
MANIFEST_NAME = "manifest.json"
MANIFEST_FORMAT = "mdprint-bundle"
MANIFEST_VERSION = 1

README_TEMPLATE = """\
mdprint bundle
==============

Everything this PDF was built from, so it can be rebuilt on another machine.

Contents
--------
{manifest}
Rebuild
-------
    mdprint build {input_args} --job {job_name}

`{job_name}` records the mode, paper, style, typography and imposition settings of the
build (including whether several inputs are combined into one document); `{css_name}` is
the stylesheet that was actually used. If the style named in `{job_name}` is not in your
catalogue, feed the built stylesheet in directly:

    mdprint build {input_args} --job {job_name} --css-file {css_name}

The images keep the relative paths the Markdown links use, so keep this folder's layout
intact when you extract it.
"""


def _arc(folder: str, name: str, used: set[str]) -> str:
    """A unique, relative arcname `folder/name` (a collision gets `_2`, `_3`, …)."""
    candidate = f"{folder}/{name}"
    if candidate not in used:
        return candidate
    stem, dot, ext = name.rpartition(".")
    i = 2
    while f"{folder}/{stem}_{i}{dot}{ext}" in used:
        i += 1
    return f"{folder}/{stem}_{i}{dot}{ext}"


def _relative(path: Path, root: Path) -> str | None:
    """`path` relative to `root` as a posix arcname, or None when it lies outside root."""
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        return None


def _common_root(paths: list[Path]) -> Path:
    """The deepest folder every path sits under, so relative arcnames stay short."""
    parents = [str(p.resolve().parent) for p in paths if p]
    if not parents:
        return Path.cwd()
    try:
        common = os.path.commonpath(parents)
    except ValueError:                   # different drives have no common path
        return Path(parents[0])
    return Path(common) if common else Path(parents[0])


def _style_css(job, results, style) -> str:
    """The stylesheet text the build used: the written `.css` file, else rebuilt now."""
    for result in results or []:
        path = getattr(result, "css_path", "")
        if path and Path(path).is_file():
            return Path(path).read_text(encoding="utf-8")
    from . import cssbuild, geometry
    from .styles import get_style
    style = style or get_style(job.css.style_id or job.style_id, job.css.style_dir or None)
    return cssbuild.build_css(job, style, geometry.resolve(job, style))


def _job_json(job, results) -> str:
    for result in results or []:
        path = getattr(result, "job_path", "")
        if path and Path(path).is_file():
            return Path(path).read_text(encoding="utf-8")
    return job.to_json()



def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_member(name: str) -> bool:
    """Reject absolute paths, drives and parent traversal in archive members."""
    normal = name.replace("\\", "/")
    return bool(normal) and not normal.startswith("/") and ":" not in normal and all(
        part not in ("", ".", "..") for part in normal.split("/") if part != "")


def build_bundle(zip_path, job, results, *, style=None) -> dict:
    """Write the bundle and report `{path, size, members}` (members in zip order)."""
    zip_path = Path(zip_path).expanduser()
    zip_path.parent.mkdir(parents=True, exist_ok=True)

    inputs = [Path(p).expanduser() for p in (job.inputs or [])]
    inputs = [p for p in inputs if p.is_file()]
    assets: list[Path] = []
    for result in results or []:
        for raw in getattr(result, "assets", []) or []:
            path = Path(raw)
            if path.is_file() and path not in assets:
                assets.append(path)

    root = _common_root(inputs + assets) if (inputs or assets) else Path.cwd()

    members: list[str] = []
    used: set[str] = set()

    def add(arc: str) -> str:
        used.add(arc)
        members.append(arc)
        return arc

    manifest: list[str] = []
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        input_arcs: list[str] = []
        input_entries: list[dict] = []
        for path in inputs:
            arc = _relative(path, root) or _arc("inputs", path.name, used)
            input_arcs.append(arc)
            zf.write(path, add(arc))
            manifest.append(f"  {arc}")
            input_entries.append({"path": arc, "bytes": path.stat().st_size,
                                  "sha256": _sha256_file(path)})
        asset_entries: list[dict] = []
        for path in assets:
            arc = _relative(path, root) or _arc("assets", path.name, used)
            zf.write(path, add(arc))
            manifest.append(f"  {arc}")
            asset_entries.append({"path": arc, "bytes": path.stat().st_size,
                                  "sha256": _sha256_file(path)})
        css_text = _style_css(job, results, style)
        zf.writestr(CSS_NAME, css_text)
        used.add(CSS_NAME)
        members.append(CSS_NAME)
        manifest.append(f"  {CSS_NAME}")
        job_text = _job_json(job, results)
        zf.writestr(JOB_NAME, job_text)
        used.add(JOB_NAME)
        members.append(JOB_NAME)
        manifest.append(f"  {JOB_NAME}")
        css_bytes = css_text.encode("utf-8")
        job_bytes = job_text.encode("utf-8")
        document = {
            "format": MANIFEST_FORMAT,
            "version": MANIFEST_VERSION,
            "created": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "mode": job.mode,
            "renderer": job.renderer,
            "style": job.css.style_id or job.style_id,
            "style_dir": job.css.style_dir,
            "combine": job.combine,
            "inputs": input_entries,
            "assets": asset_entries,
            "stylesheets": [{"path": CSS_NAME, "bytes": len(css_bytes),
                             "sha256": hashlib.sha256(css_bytes).hexdigest()}],
            "job": {"path": JOB_NAME, "bytes": len(job_bytes),
                    "sha256": hashlib.sha256(job_bytes).hexdigest()},
            "members": sorted(used | {MANIFEST_NAME, README_NAME}),
        }
        zf.writestr(MANIFEST_NAME, json.dumps(document, indent=2) + "\n")
        used.add(MANIFEST_NAME)
        members.append(MANIFEST_NAME)
        manifest.append(f"  {MANIFEST_NAME}")
        # every input, in order — a combined job needs all its chapters on the command line
        input_args = " ".join(f'"{arc}"' if " " in arc else arc
                              for arc in input_arcs) or "inputs.md"
        readme = README_TEMPLATE.format(manifest="\n".join(manifest) + "\n",
                                        input_args=input_args, job_name=JOB_NAME,
                                        css_name=CSS_NAME)
        zf.writestr(README_NAME, readme)
        members.insert(0, README_NAME)

    return {"path": str(zip_path), "size": zip_path.stat().st_size, "members": members}

def inspect_bundle(zip_path) -> dict:
    """Validate a bundle and report its manifest without extracting anything."""
    zip_path = Path(zip_path).expanduser()
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        for name in names:
            if not _safe_member(name):
                raise ValueError(f"Unsafe bundle member path: {name!r}")
        if MANIFEST_NAME in names:
            try:
                manifest = json.loads(zf.read(MANIFEST_NAME).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise ValueError(f"Bundle manifest is not valid JSON: {error}") from error
            if manifest.get("format") != MANIFEST_FORMAT:
                raise ValueError("Not an mdprint rebuild bundle")
            version = manifest.get("version")
            if not isinstance(version, int) or version > MANIFEST_VERSION:
                raise ValueError(
                    f"Unsupported bundle version {version!r}; this mdprint reads up to {MANIFEST_VERSION}")
            return {
                "version": version,
                "manifest": manifest,
                "inputs": manifest.get("inputs", []),
                "assets": manifest.get("assets", []),
                "renderer": manifest.get("renderer", ""),
                "style": manifest.get("style", ""),
                "members": names,
                "legacy": False,
            }
        inputs = [name for name in names
                  if name.lower().endswith((".md", ".markdown", ".mdown", ".mkd", ".txt"))
                  and name != README_NAME]
        assets = [name for name in names if name not in {*inputs, CSS_NAME, JOB_NAME, README_NAME}]
        renderer = ""
        style = ""
        if JOB_NAME in names:
            try:
                job = json.loads(zf.read(JOB_NAME).decode("utf-8"))
                renderer = job.get("renderer", "")
                style = (job.get("css") or {}).get("style_id") or job.get("style_id", "")
            except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
                pass
        return {
            "version": 0,
            "manifest": None,
            "inputs": [{"path": name} for name in inputs],
            "assets": [{"path": name} for name in assets],
            "renderer": renderer,
            "style": style,
            "members": names,
            "legacy": True,
        }


def extract_bundle(zip_path, destination) -> list[str]:
    """Safely extract a bundle to `destination`, returning relative member paths."""
    destination = Path(destination).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = info.filename.replace("\\", "/")
            if not _safe_member(name):
                raise ValueError(f"Unsafe bundle member path: {info.filename!r}")
            if info.is_dir():
                continue
            target = (destination / name).resolve()
            if destination not in target.parents and target != destination:
                raise ValueError(f"Bundle member escapes destination: {info.filename!r}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(info))
            written.append(name)
    return written

