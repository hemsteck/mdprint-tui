"""CLI preview of the specimen fixture and gallery cache keys (Idea 6)."""
from __future__ import annotations

import json
import sys
from pathlib import Path


def cmd_gallery(args) -> int:
    from . import geometry, specimen
    from .styles import get_style

    try:
        if getattr(args, "job", ""):
            from .spec import Job

            job = Job.load(Path(args.job).expanduser())
        else:
            from . import presets

            job = presets.default_job()
        style = get_style(getattr(args, "style", "") or job.css.style_id or None)
        geometry.resolve(job, style)
        items = specimen.specimen_items(job, style)
    except (OSError, ValueError, KeyError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if getattr(args, "json", False):
        payload = {"fixture": str(specimen.SPECIMEN_PATH), "groups": list(specimen.GROUP_KEYS),
                   "items": specimen.dumps_items(items)}
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("mdprint gallery — specimen")
    for item in items:
        badge = f" · {item.badge}" if item.badge else ""
        print(f"  {item.label:<16} {item.group:<11} {item.cache_key[:16]}{badge}")
    return 0


def add_gallery_command(sub) -> None:
    parser = sub.add_parser("gallery", help="specimen fixture and gallery cards")
    parser.add_argument("--specimen", action="store_true", help="show the specimen gallery")
    parser.add_argument("--json", action="store_true", help="machine-readable JSON output")
    parser.add_argument("--job", default="", help="job JSON (default: default job)")
    parser.add_argument("--style", default="", help="style ID or name (default: job style)")
    parser.set_defaults(func=cmd_gallery)


__all__ = ["add_gallery_command", "cmd_gallery"]
