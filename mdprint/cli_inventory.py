"""CLI command for the licensing/component inventory."""
from __future__ import annotations

import json
from pathlib import Path


def cmd_inventory(args) -> int:
    from .inventory import build_inventory, format_inventory

    inventory = build_inventory()
    if getattr(args, "json", False):
        text = json.dumps(inventory, indent=2, ensure_ascii=False)
    else:
        text = format_inventory(inventory)
    if getattr(args, "output", ""):
        target = Path(args.output).expanduser()
        target.write_text(text + "\n", encoding="utf-8")
        print(f"Wrote {target}")
        if not getattr(args, "quiet", False):
            print(text)
        return 0
    print(text)
    return 0


def add_inventory_command(sub) -> None:
    parser = sub.add_parser(
        "inventory", help="report mdprint components, versions, licences and renderer availability")
    parser.add_argument("--json", action="store_true", help="machine-readable JSON")
    parser.add_argument("-o", "--output", default="", help="write inventory to this file")
    parser.add_argument("--quiet", action="store_true", help="with -o, do not also print")
    parser.set_defaults(func=cmd_inventory)
