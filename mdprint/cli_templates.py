"""CLI commands for named job templates and variants (M01)."""
from __future__ import annotations

import json
from pathlib import Path


def _load_job(path: str):
    if not path:
        from . import presets
        return presets.default_job()
    from .spec import Job
    return Job.load(Path(path).expanduser())


def cmd_templates(args) -> int:
    from . import job_templates
    from .job_ops import MergeConflict

    command = getattr(args, "templates_command", "") or "list"
    try:
        if command == "list":
            names = job_templates.list_templates()
            if getattr(args, "json", False):
                data = {}
                for name in names:
                    template = job_templates.get_template(name)
                    data[name] = template.variant_names()
                print(json.dumps(data, indent=2, ensure_ascii=False))
                return 0
            if not names:
                print("No templates saved.")
                return 0
            for name in names:
                template = job_templates.get_template(name)
                variants = template.variant_names()
                suffix = f" · variants: {', '.join(variants)}" if variants else ""
                print(f"{name}{suffix}")
            return 0

        if command == "show":
            template = job_templates.get_template(args.name)
            if not getattr(args, "variant", "") and not getattr(args, "json", False):
                print(f"Template: {template.name}")
                print(f"  variants: {', '.join(template.variant_names()) or '(none)'}")
                print(json.dumps(template.job.to_dict(), indent=2, ensure_ascii=False))
                return 0
            resolved = template.resolve(getattr(args, "variant", ""))
            print(resolved.to_json())
            return 0

        if command == "apply":
            job = _load_job(getattr(args, "job", "") or "")
            resolved = job_templates.apply_template(
                args.name, getattr(args, "variant", ""),
                job if getattr(args, "job", "") else None)
            if getattr(args, "output", ""):
                path = resolved.save(args.output)
                print(f"Wrote {path}")
            else:
                print(resolved.to_json())
            return 0

        if command == "save":
            source = _load_job(getattr(args, "job", "") or "")
            variant = getattr(args, "variant", "") or ""
            if variant:
                template = job_templates.get_template(args.name)
                template.set_variant(variant, source, based_on=getattr(args, "based_on", "") or "")
                path = job_templates.save_template(template)
                print(f"Saved variant {variant!r} on template {args.name!r} · {path}")
            else:
                template = job_templates.JobTemplate(args.name, source)
                path = job_templates.save_template(template)
                print(f"Saved template {args.name!r} · {path}")
            return 0

        if command == "delete":
            job_templates.delete_template(args.name)
            print(f"Deleted template {args.name!r}")
            return 0

        if command == "merge":
            template = job_templates.get_template(args.name)
            merged = template.merge_variants(
                getattr(args, "base", "") or "", args.left, args.right,
                name=args.new_name, prefer=getattr(args, "prefer", "other") or "other")
            path = job_templates.save_template(template)
            print(f"Merged {args.left!r} + {args.right!r} → {args.new_name!r} · {path}")
            if getattr(args, "output", ""):
                merged.save(args.output)
                print(f"Wrote {Path(args.output).expanduser()}")
            return 0

        if command == "diff":
            template = job_templates.get_template(args.name)
            result = template.three_way_diff(
                args.left, args.right, base_variant=getattr(args, "base", "") or "")
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
    except (KeyError, ValueError, OSError, MergeConflict) as error:
        print(f"error: {error}", file=__import__("sys").stderr)
        return 2
    print(f"error: unknown templates command {command!r}", file=__import__("sys").stderr)
    return 2


def add_template_commands(sub) -> None:
    """Register the `templates` command group with its subcommands."""
    parser = sub.add_parser("templates", help="list, save, apply and merge job templates/variants")
    inner = parser.add_subparsers(dest="templates_command")
    parser.set_defaults(func=cmd_templates)

    p_list = inner.add_parser("list", help="list saved templates and their variants")
    p_list.add_argument("--json", action="store_true", help="machine-readable output")
    p_list.set_defaults(func=cmd_templates)

    p_show = inner.add_parser("show", help="show a template base or resolved variant")
    p_show.add_argument("name")
    p_show.add_argument("--variant", default="", help="resolve this variant (default: base job)")
    p_show.add_argument("--json", action="store_true", help="print job JSON")
    p_show.set_defaults(func=cmd_templates)

    p_apply = inner.add_parser("apply", help="apply a template/variant (optionally over a job)")
    p_apply.add_argument("name")
    p_apply.add_argument("--variant", default="")
    p_apply.add_argument("--job", default="", help="base job JSON to merge onto")
    p_apply.add_argument("-o", "--output", default="", help="write job JSON here (default: stdout)")
    p_apply.set_defaults(func=cmd_templates)

    p_save = inner.add_parser("save", help="save a job as a template base or a variant")
    p_save.add_argument("name")
    p_save.add_argument("--variant", default="", help="save as this variant on an existing template")
    p_save.add_argument("--based-on", default="", help="parent variant for --variant")
    p_save.add_argument("--job", default="", help="job JSON to save (default: default job)")
    p_save.set_defaults(func=cmd_templates)

    p_delete = inner.add_parser("delete", help="delete a saved template")
    p_delete.add_argument("name")
    p_delete.set_defaults(func=cmd_templates)

    p_merge = inner.add_parser("merge", help="three-way merge two variants into a new variant")
    p_merge.add_argument("name")
    p_merge.add_argument("--base", default="", help="base variant (default: template base)")
    p_merge.add_argument("--left", required=True)
    p_merge.add_argument("--right", required=True)
    p_merge.add_argument("--new-name", required=True, dest="new_name")
    p_merge.add_argument("--prefer", choices=("other", "self", "raise"), default="other")
    p_merge.add_argument("--output", default="", help="also write resolved merged job JSON")
    p_merge.set_defaults(func=cmd_templates)

    p_diff = inner.add_parser("diff", help="three-way diff two variants (JSON summary)")
    p_diff.add_argument("name")
    p_diff.add_argument("--base", default="")
    p_diff.add_argument("--left", required=True)
    p_diff.add_argument("--right", required=True)
    p_diff.set_defaults(func=cmd_templates)
