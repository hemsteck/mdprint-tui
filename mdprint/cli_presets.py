"""CLI preset/style command bodies; re-exported by cli_commands."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import cache as cachelib
from .cli_integrations import cmd_ai_style as cmd_ai_style
from .cli_integrations import cmd_github as cmd_github
from .cli_support import (
    _preset_near_miss,
    _setting_value_text,
    job_from_args,
)
from .styles import load_styles, style_table


def cmd_styles(args) -> int:
    if args.json:
        print(json.dumps([s.as_dict() for s in load_styles(args.style_dir)],
                         indent=2, ensure_ascii=False))
    else:
        print(style_table(args.style_dir))
    return 0


def cmd_fonts(args) -> int:
    """Search the installed fonts and manage favourites."""
    from . import fonts
    changed = False
    for name in args.fav or []:
        print(("added to favourites: " if fonts.add_favourite(name)
               else "already a favourite: ") + name)
        changed = True
    for name in args.unfav or []:
        print(("removed from favourites: " if fonts.remove_favourite(name)
               else "not a favourite: ") + name)
        changed = True
    if changed and not (args.query or args.mono or args.kind or args.favourites):
        return 0
    pool = fonts.installed() + fonts.folder_families(args.font_dir)
    rows = fonts.search(" ".join(args.query), families=pool, kind=args.kind,
                        mono=True if args.mono else None,
                        favourites_only=args.favourites)
    if args.favourites:                       # keep favourites that are no longer installed
        have = {r.name.lower() for r in rows}
        rows += [f for f in fonts.favourite_families()
                 if f.name.lower() not in have and not args.query]
    stars = {n.lower() for n in fonts.favourite_names()}
    if args.json:
        print(json.dumps([{"family": f.name, "kind": f.kind, "monospace": f.mono,
                           "source": f.source, "favourite": f.name.lower() in stars,
                           "css": f.stack} for f in rows], indent=2, ensure_ascii=False))
        return 0
    for fam in rows:
        mark = "*" if fam.name.lower() in stars else " "
        note = {"folder": "  (font folder)", "missing": "  (not installed)"}.get(fam.source, "")
        print(f"{mark} {fam.name:<34} {fam.kind:<11}{note}")
    print(f"{len(rows)} font(s)" + ("" if not args.query else f" matching '{' '.join(args.query)}'")
          + f" · {len(stars)} favourite(s) · * = favourite")
    return 0


def cmd_presets(args) -> int:
    """List every preset (built-ins plus your own) with its effective geometry."""
    from . import presets as store
    names = store.all_presets()
    if getattr(args, "json", False):
        print(json.dumps({n: store.as_blob(j) for n, j in names.items()},
                         indent=2, ensure_ascii=False))
        return 0
    print(f"Preset file: {store.store_path()}\n")
    for name, job in sorted(names.items()):
        print(f"{name:20} {store.describe(name, job)}")
    print("\nApply presets:  mdprint build FILE.md --imposition NAME --format-preset NAME --style-module NAME")
    print("Own presets:    mdprint preset-save NAME … · preset-delete NAME")
    return 0


def cmd_locks(args) -> int:
    """Show or change which fields a preset may not overwrite."""
    from . import fields as F
    from . import presets as store
    locked = store.load_locks()
    for key in args.lock or []:
        if key not in F.FIELDS_BY_KEY:
            print(f"unknown field: {key}")
            return 2
        locked.add(key)
    for key in args.unlock or []:
        locked.discard(key)
    if args.clear:
        locked.clear()
    if args.lock or args.unlock or args.clear:
        store.save_locks(locked)
        print(f"Locks saved: {store.locks_path()}")
    print(f"{len(locked)} field(s) locked:")
    for key in sorted(locked):
        field = F.FIELDS_BY_KEY.get(key)
        label = field.label if field else "?"
        value = ""
        try:
            value = f"  (current: {F.get_value(store.default_job(), key)})"
        except (AttributeError, KeyError, TypeError, ValueError):
            pass                          # a key with no readable value still prints its row
        print(f"  {key:32} {label}{value}")
    if not locked:
        print("  — none: presets overwrite every value again")
    print("\nLocks apply in the GUI (“locked” next to the field). "
          "The CLI stays explicit:\nflags always win, locks are not applied there.")
    return 0


def cmd_swatch(args) -> int:
    """Render style swatches to disk (the GUI does this in the background)."""
    from . import presets as store
    from . import swatch
    job = store.selected(store.default_job(), args.imposition, args.format_preset,
                         getattr(args, "style_module", ()))
    if args.paper:
        job.sheet.paper = args.paper
    if args.columns:
        job.content.columns = args.columns
    cache = (Path(args.out) if args.out
             else cachelib.cache_dir() / "swatches")
    styles = load_styles(args.style_dir or None)
    needle = (args.style or "").strip().lower()
    wanted = [s for s in styles
              if not needle or needle in
              f"{s.id} {s.name} {s.family} {' '.join(s.tags)}".lower()]
    if not wanted:
        print("no matching style found")
        return 2

    def progress(style_id, info):
        if isinstance(info, str):
            print(f"  {style_id:22} {info}")
        else:
            print(f"  {style_id:22} {info * 1000:6.0f} ms")

    swatch.prewarm(job, cache, wanted, progress=progress)
    print(f"\nStyle samples: {cache}")
    print(swatch.sample_path(cache))
    return 0


def cmd_preset_save(args) -> int:
    """Save the job described by the given options as a named preset."""
    from . import presets as store
    args.job = getattr(args, "job", "") or ""
    job = job_from_args(args)
    kind = "output" if args.kind == "imposition" else "format"
    module = getattr(args, "module", "")
    try:
        path = store.save_preset(args.name, job, kind, module=module)
    except (ValueError, OSError) as exc:
        print(f"Could not save preset: {exc}", file=sys.stderr)
        return 2
    print(f"Preset saved: {args.name} → {path}")
    print(f"  {store.describe(args.name, store.get_preset(args.name.strip()))}")
    return 0


def cmd_preset_delete(args) -> int:
    from . import presets as store
    if store.delete_preset(args.name):
        print(f"Preset deleted: {args.name}")
        return 0
    if store.is_builtin(args.name):
        print(f"“{args.name}” is a built-in preset (read-only) – "
              f"nothing deleted.")
        return 1
    print(f"Preset not found: {args.name}")
    return 1


def cmd_preset_import(args) -> int:
    from . import presets as store
    skipped = len(store.LAST_SKIPPED)
    try:
        touched = store.import_presets(args.path, overwrite=not args.keep)
    except (OSError, ValueError, TypeError) as error:
        print(f"Could not import presets · {error}", file=sys.stderr)
        return 2
    for name, reason in store.LAST_SKIPPED[skipped:]:
        print(f"Skipped {name} · {reason}", file=sys.stderr)
    print(f"{len(touched)} preset(s) imported: {', '.join(touched) or '—'}")
    return 0 if touched else 1


def cmd_preset_export(args) -> int:
    from . import presets as store
    out = store.export_presets(args.path, names=args.name or None)
    print(f"Presets exported: {out}")
    return 0


def cmd_preset_diff(args) -> int:
    """Which settings two presets disagree about — both values shown.

    Driven entirely off the field table (`mdprint/fields.py`), shared by the GUI, CLI and
    HTTP service, so a new setting shows up here without a second list to keep in step.  A value is
    read through `fields.get_value`, so a virtual row (a view over two spec fields) compares too.
    """
    from . import fields as F
    from . import presets as store

    jobs: dict[str, object] = {}
    for raw in (args.a, args.b):
        try:
            jobs[raw] = store.get_preset(raw)
        except KeyError:
            near = _preset_near_miss(raw)
            print(f"no such preset: {raw}")
            if near:
                print("  did you mean " + ", ".join(near) + "?")
            print("  `mdprint presets` lists every preset")
            return 2
    job_a, job_b = jobs[args.a], jobs[args.b]

    differences: list[dict] = []
    for field in F.FIELDS:
        try:
            value_a = F.get_value(job_a, field.key)
            value_b = F.get_value(job_b, field.key)
        except (AttributeError, KeyError, TypeError, ValueError):
            continue                      # a row with no readable value simply cannot disagree
        if _setting_value_text(value_a) != _setting_value_text(value_b):
            differences.append({"key": field.key, "label": field.label, "kind": field.kind,
                                "a": _setting_value_text(value_a),
                                "b": _setting_value_text(value_b)})

    def label(name, job) -> str:
        kind = store.kind_of(job=job, name=name)
        origin = "built-in" if store.is_builtin(name) else "own"
        return f"{name} ({origin}, {store.kind_text(kind)})"

    if args.json:
        print(json.dumps({"a": args.a, "b": args.b,
                          "kinds": [store.kind_of(job=job_a, name=args.a),
                                    store.kind_of(job=job_b, name=args.b)],
                          "differences": differences, "count": len(differences)},
                         indent=2, ensure_ascii=False))
        return 0

    print("mdprint preset diff")
    print(f"  A: {label(args.a, job_a)}")
    print(f"  B: {label(args.b, job_b)}")
    print()
    if not differences:
        print("  no setting differs \u2014 the two presets agree on every field")
        return 0
    for item in differences:
        print(f"  {item['key']:<32} ({item['label']}): {item['a']}  vs  {item['b']}")
    print(f"\n  {len(differences)} setting(s) differ")
    return 0
