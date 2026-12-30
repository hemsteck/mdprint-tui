"""CLI for planner generators and website/README import."""

from __future__ import annotations

import json
from pathlib import Path

from . import planner_calendar as pc
from . import planner_project as pp
from . import web_import


def _emit(data, args, lines):
    if getattr(args, "json", False):
        print(json.dumps(data, indent=2, ensure_ascii=False, default=str))
    else:
        for line in lines:
            print(line)
    return 0


def _holidays(values):
    result = {}
    for item in values or []:
        if "=" not in item:
            raise ValueError(f"Expected YYYY-MM-DD=NAME, got {item!r}")
        day, name = item.split("=", 1)
        result[day.strip()] = name.strip()
    return result


def cmd_planner(args):
    try:
        result = pc.generate_planner(
            args.kind,
            year=args.year,
            month=args.month,
            start_date=args.start_date,
            weeks=args.weeks,
            region=args.region,
            custom_holidays=_holidays(args.holiday),
            title=args.title,
            habits=[h.strip() for h in args.habits.split(",") if h.strip()]
            if args.habits
            else None,
            template=args.template,
            count=args.count,
            pages=args.pages,
            binding=pc.Binding(
                edge=args.binding_edge,
                duplex=not args.single_sided,
                page_size=args.paper,
                gutter_mm=args.gutter,
            ),
        )
    except (ValueError, KeyError) as error:
        print(f"planner error: {error}")
        return 2
    written = pc.write_planner(result, args.out) if args.out else None
    data = {
        **result["metadata"],
        **({"written": written} if written else {}),
        "markdown_chars": len(result["markdown"]),
    }
    lines = [
        f"Planner {args.kind} · {result['metadata']['year']}/{result['metadata']['month']} · {result['metadata']['pages']} page section(s) · binding {result['metadata']['binding']['binding_edge']}"
    ]
    if written:
        lines.append("Written: " + written["markdown"] + " + " + written["job"])
    return _emit(data, args, lines)


def cmd_project_planner(args):
    spec = {}
    if args.spec:
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    for key in ("name", "owner", "start", "due", "vision"):
        value = getattr(args, key, None)
        if value:
            spec[
                "project"
                if key == "name"
                else ("start_date" if key == "start" else "due_date" if key == "due" else key)
            ] = value
    if args.goal:
        spec["goals"] = args.goal
    if args.weeks:
        spec["weeks"] = args.weeks
    spec.setdefault("project", "Project")
    binding = spec.pop("binding", {}) if isinstance(spec.get("binding"), dict) else {}
    if args.binding_edge:
        binding["edge"] = args.binding_edge
    if args.single_sided:
        binding["duplex"] = False
    binding.setdefault("gutter_mm", args.gutter)
    result = pp.generate_project_planner(**spec, binding=binding)
    written = pp.write_project_planner(result, args.out) if args.out else None
    data = {
        **result["metadata"],
        **({"written": written} if written else {}),
        "markdown_chars": len(result["markdown"]),
    }
    lines = [
        f"Project planner · {result['metadata']['project']} · {result['metadata']['pages']} section(s) · {result['metadata']['tasks']} task(s) · {result['metadata']['milestones']} milestone(s)"
    ]
    if written:
        lines.append("Written: " + written["markdown"] + " + " + written["job"])
    return _emit(data, args, lines)


def cmd_web_import(args):
    try:
        if args.single_readme:
            result = web_import.import_online_readme(
                args.url,
                args.out,
                max_pages=args.max_pages,
                include_linked_docs=not args.no_linked_docs,
                max_depth=args.max_depth,
                title=args.title,
            )
        else:
            result = web_import.import_site(
                args.url,
                args.out,
                max_pages=args.max_pages,
                max_depth=args.max_depth,
                include_linked_docs=not args.no_linked_docs,
                title=args.title,
            )
    except (OSError, ValueError) as error:
        print(f"web-import error: {error}")
        return 2
    lines = [
        f"Imported {result.get('pages', 0)} page(s) → {result.get('output') or 'nothing written'}",
        f"Title: {result.get('title', '')}",
    ]
    for error in result.get("errors", []):
        lines.append(f"  skipped {error['url']}: {error['error']}")
    code = _emit(result, args, lines)
    return code if result.get("pages") else 1


def add_planner_web_commands(sub):
    p = sub.add_parser("planner", help="generate printable paper planners, calendars and trackers")
    p.add_argument(
        "--kind",
        choices=("year", "month", "week", "habit", "appointments", "notebook"),
        default="month",
    )
    p.add_argument("--year", type=int, default=None)
    p.add_argument("--month", type=int, default=1)
    p.add_argument("--start-date", default="")
    p.add_argument("--weeks", type=int, default=4)
    p.add_argument("--region", default="DE")
    p.add_argument("--holiday", action="append", default=[], metavar="DATE=NAME")
    p.add_argument("--title", default="")
    p.add_argument("--habits", default="")
    p.add_argument("--template", choices=("lined", "grid", "dotted"), default="lined")
    p.add_argument("--count", type=int, default=4)
    p.add_argument("--pages", type=int, default=3)
    p.add_argument("--binding-edge", choices=("left", "right", "top", "none"), default="left")
    p.add_argument("--single-sided", action="store_true")
    p.add_argument("--paper", default="A4")
    p.add_argument("--gutter", type=float, default=12.0)
    p.add_argument(
        "--out", default="", help="Markdown output path (also writes matching .job.json)"
    )
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_planner)
    p = sub.add_parser("project-planner", help="generate a printable project and GTD planner")
    p.add_argument(
        "--spec",
        default="",
        help="JSON project spec (name, tasks, milestones, goals, kanban_columns, …)",
    )
    p.add_argument("--name", default="")
    p.add_argument("--owner", default="")
    p.add_argument("--start", default="")
    p.add_argument("--due", default="")
    p.add_argument("--vision", default="")
    p.add_argument("--goal", action="append", default=[])
    p.add_argument("--weeks", type=int, default=4)
    p.add_argument("--binding-edge", choices=("left", "right", "top", "none"), default="")
    p.add_argument("--single-sided", action="store_true")
    p.add_argument("--gutter", type=float, default=12.0)
    p.add_argument(
        "--out", default="", help="Markdown output path (also writes matching .job.json)"
    )
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_project_planner)
    p = sub.add_parser(
        "web-import", help="import a website or online README into one combined Markdown file"
    )
    p.add_argument("url", help="start URL or online README URL")
    p.add_argument("--out", required=True, metavar="FILE.md", help="combined Markdown destination")
    p.add_argument("--single-readme", action="store_true", help="import one README/article only")
    p.add_argument(
        "--no-linked-docs", action="store_true", help="do not crawl same-site linked pages"
    )
    p.add_argument("--max-pages", type=int, default=25)
    p.add_argument("--max-depth", type=int, default=2)
    p.add_argument("--title", default="")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_web_import)


__all__ = ["add_planner_web_commands", "cmd_planner", "cmd_project_planner", "cmd_web_import"]
