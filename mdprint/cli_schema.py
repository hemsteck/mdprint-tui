"""CLI commands for generated schema and TOML/YAML/INI settings exchange."""
from __future__ import annotations

import json
from pathlib import Path


def cmd_schema(args) -> int:
    from .settings_schema import job_json_schema, registry_metadata, settings_schema

    if getattr(args, "registry_hash", False):
        print(json.dumps(registry_metadata(), indent=2 if not getattr(args, "compact", False) else None,
                         ensure_ascii=False))
        return 0
    want_json = bool(getattr(args, "json", False))
    data = settings_schema() if getattr(args, "settings", False) else job_json_schema()
    if getattr(args, "output", ""):
        target = Path(args.output).expanduser()
        target.write_text(json.dumps(data, indent=None if getattr(args, "compact", False) else 2,
                                     ensure_ascii=False), encoding="utf-8")
        print(f"Wrote {target}")
        return 0
    if want_json or getattr(args, "settings", False):
        print(json.dumps(data, indent=None if getattr(args, "compact", False) else 2,
                         ensure_ascii=False))
        return 0
    meta = registry_metadata()
    print("mdprint job schema")
    print(f"  schema version : {meta['schema_version']}")
    print(f"  token version  : {meta['token_version']}")
    print(f"  token count    : {meta['token_count']}")
    print(f"  registry hash  : {meta['registry_hash']}")
    print("Use `mdprint schema --json` for the machine-readable JSON Schema.")
    return 0


def _settings_job(path: str):
    from .spec import Job
    if path:
        return Job.load(Path(path).expanduser())
    from . import presets
    return presets.default_job()


def cmd_settings_export(args) -> int:
    from .settings_io import export_settings, export_settings_file

    job = _settings_job(getattr(args, "job", "") or "")
    if getattr(args, "output", ""):
        target = export_settings_file(job, args.output, getattr(args, "format", "") or None)
        print(f"Wrote {target}")
        return 0
    print(export_settings(job, getattr(args, "format", "") or "toml"), end="")
    return 0


def cmd_settings_import(args) -> int:
    from .settings_io import import_settings_file

    base = _settings_job(getattr(args, "base", "") or "")
    job = import_settings_file(args.input, base=base, fmt=getattr(args, "format", "") or None)
    if getattr(args, "output", ""):
        path = job.save(args.output)
        print(f"Wrote {path}")
        return 0
    print(job.to_json())
    return 0


def add_schema_commands(sub) -> None:
    """Register `schema`, `settings-export` and `settings-import` on a subparser set."""
    p_schema = sub.add_parser("schema", help="print the generated job/settings JSON Schema")
    p_schema.add_argument("--json", action="store_true", help="machine-readable JSON Schema")
    p_schema.add_argument("--settings", action="store_true", help="flat settings schema map")
    p_schema.add_argument("--registry-hash", action="store_true",
                          help="print registry hash, token version and schema version")
    p_schema.add_argument("--compact", action="store_true", help="no indentation")
    p_schema.add_argument("-o", "--output", default="", help="write schema to this file")
    p_schema.set_defaults(func=cmd_schema)

    p_export = sub.add_parser("settings-export", help="export job settings as TOML, YAML or INI")
    p_export.add_argument("--format", choices=("toml", "yaml", "ini"), default="toml")
    p_export.add_argument("--job", default="", help="job JSON to read (default: default job)")
    p_export.add_argument("-o", "--output", default="", help="output file (default: stdout)")
    p_export.set_defaults(func=cmd_settings_export)

    p_import = sub.add_parser("settings-import", help="import TOML/YAML/INI settings into a job JSON")
    p_import.add_argument("input", help="settings file (TOML, YAML or INI)")
    p_import.add_argument("--format", choices=("toml", "yaml", "ini"), default="",
                          help="override format detection from the file suffix")
    p_import.add_argument("--base", default="", help="base job JSON (default: fresh job)")
    p_import.add_argument("-o", "--output", default="", help="write job JSON here (default: stdout)")
    p_import.set_defaults(func=cmd_settings_import)
