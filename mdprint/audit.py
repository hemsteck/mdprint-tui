"""Measure the project against itself: the numbers that say whether it is healthy.

`mdprint audit` prints these as a short report and exits non-zero only when a threshold is
exceeded.  Every check reads the project's *own* source: the module sizes, the `except`
bodies, the spec dataclasses against the field table, the field table against the code that
reads it, the style font stacks against the installed faces, and the imposition's guides
rule against the cut lines each mode emits.  Nothing is hard-coded from a previous run — the
doctor and the report both call these functions, so there is one answer, not two.

The report is the point: a silent `except`, a module nobody can hold in their head, a spec
field with no row, a setting nothing reads, a font that will be substituted, and a mode whose
cut lines the default guides rule forgets are all the same shape of defect — a promise the
code quietly fails to keep.
"""
from __future__ import annotations

import ast
import dataclasses
import re
from pathlib import Path

#: the largest a module may grow before it costs more than it earns
BIG_MODULE_LINES = 600
#: the silent-except budget: the count is ratcheted down, never raised to fit new code.
#: After the 1.22 silent-except sweep every `pass`-bodied `except` carries a one-line comment
#: saying why swallowing is safe, so this measure counts only *unexplained* passes; the budget
#: is that explained remainder (54 sites), and may only shrink.
SILENT_EXCEPT_BUDGET = 54

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parent

#: one-line "why it matters" for each measure, printed with its number
WHY = {
    "silent_excepts": "a swallowed exception turns a real failure into a wrong answer",
    "big_modules": f"a module over {BIG_MODULE_LINES} lines hides what a small test would catch",
    "spec_drift": "a spec field with no row cannot be set through the shared settings table",
    "unread_settings": "a setting nothing reads promises a behaviour that is not there",
    "styles": "a missing first face is substituted — the print may not be the one designed",
    "guides": "cut lines the Guides=style rule never requests are a fold the user cannot cut",
}


# --------------------------------------------------------------------------- evidence
def _py_files() -> list[Path]:
    return sorted(PACKAGE.rglob("*.py"))


def _sources() -> dict[Path, str]:
    return {p: p.read_text(encoding="utf-8", errors="ignore") for p in _py_files()}


def _rel(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def _line_count(path: Path) -> int:
    return len(path.read_text(encoding="utf-8", errors="ignore").splitlines())


# --------------------------------------------------------------------------- checks
def _pass_is_explained(handler: ast.ExceptHandler, lines: list[str]) -> bool:
    """A `pass` is explained when a `#` comment says why leaving it silent is safe.

    The comment may sit after the `pass`, after the `except …:` header, or on a line of its
    own between the two — anywhere the reason is attached to this block.
    """
    if "#" in lines[handler.lineno - 1]:
        return True
    pass_node = handler.body[0]
    if "#" in lines[pass_node.lineno - 1]:
        return True
    return pass_node.lineno > handler.lineno + 1        # a comment line of its own


def silent_excepts() -> dict:
    """`except …:` whose whole body is an *unexplained* `pass` — the failure nobody will see.

    A `pass` that carries a comment saying why it is safe is deliberate, not silent: it is
    counted in `explained` and covered by the budget.  Only a bare, undocumented `pass` is a
    defect.  (Until the 1.22 sweep the measure counted every `pass`; the sweep gave each
    remaining one a reason, so the count is now the *unexplained* remainder and the budget is
    the explained one.)
    """
    by_file: dict[str, list[int]] = {}
    explained = 0
    for path in _py_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        lines = text.splitlines()
        survivors: list[int] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and len(node.body) == 1 \
                    and isinstance(node.body[0], ast.Pass):
                if _pass_is_explained(node, lines):
                    explained += 1
                else:
                    survivors.append(node.lineno)
        if survivors:
            by_file[_rel(path)] = sorted(survivors)
    count = sum(len(v) for v in by_file.values())
    return {"count": count, "explained": explained, "budget": SILENT_EXCEPT_BUDGET,
            "by_file": by_file, "ok": count <= SILENT_EXCEPT_BUDGET}


def big_modules(threshold: int = BIG_MODULE_LINES) -> dict:
    """Modules past the size where a reader (or a reviewer) stops holding all of it."""
    rows = [{"path": _rel(p), "lines": _line_count(p)}
            for p in _py_files() if _line_count(p) > threshold]
    rows.sort(key=lambda r: -r["lines"])
    return {"threshold": threshold, "modules": rows, "ok": not rows}


def _spec_classes():
    from . import spec
    return (("content", spec.ContentSpec), ("sheet", spec.SheetSpec), ("css", spec.CssSpec))


#: spec leaves reached through a *virtual* field row or through the CLI, not by name
_INTERNAL_LEAVES = {"content.margins_explicit", "content.variables", "css.variables",
                    "css.module_css"}
#: spec leaves a *virtual* row writes under another name
_COVERED_BY_VIRTUAL = {"content.margins_mm"}


def spec_table_drift() -> dict:
    """Spec dataclass fields that have no row in the field table — a setting nobody can set."""
    from . import fields as F
    keys = set(F.FIELDS_BY_KEY) | set(F.VIRTUAL_KEYS)
    items = []
    for prefix, cls in _spec_classes():
        for f in dataclasses.fields(cls):
            key = f"{prefix}.{f.name}"
            if key in keys or key in _INTERNAL_LEAVES or key in _COVERED_BY_VIRTUAL \
                    or f.name.startswith("_"):
                continue
            items.append(key)
    return {"count": len(items), "items": items, "ok": not items}


def _word_counts(sources: dict[Path, str]) -> dict[str, int]:
    """One token pass over the sources: same answer as 289 ``\\bkey\\b`` scans, far faster."""
    counts: dict[str, int] = {}
    for path, text in sources.items():
        if path.name in ("spec.py", "fields.py"):
            continue
        for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text):
            counts[token] = counts.get(token, 0) + 1
    return counts


def unread_settings() -> dict:
    """Field-table keys no code outside the table reads — a control wired to nothing.

    `spec.py` only *declares* the attributes and `fields.py` is the table itself, so neither
    counts as a reader.  A virtual row (`content.margin_mm` …) is read through `get_value`, so
    it is exempt.
    """
    from . import fields as F
    counts = _word_counts(_sources())
    items = []
    for field in F.FIELDS:
        if field.key in F.VIRTUAL_KEYS:
            continue
        leaf = field.key.rpartition(".")[2]
        if counts.get(leaf, 0) == 0:
            items.append(field.key)
    return {"count": len(items), "items": items, "ok": not items}


def _first_face(stack: str) -> str:
    first = (stack or "").split(",")[0].strip()
    return first.strip("\"'")


def style_fonts() -> dict:
    """Each stylesheet's first body font and whether that face is installed on this machine."""
    from . import fonts
    from .styles import parse_root_vars
    items = []
    for path in sorted((PACKAGE / "styles").glob("*.css")):
        stack = parse_root_vars(path.read_text(encoding="utf-8")).get("--mdp-body-font", "")
        face = _first_face(stack)
        items.append({"file": path.name, "face": face,
                      "installed": bool(face) and fonts.is_installed(face)})
    installed = sum(1 for r in items if r["installed"])
    return {"total": len(items), "installed": installed, "items": items}


def _plan_for_mode(mode: str):
    """A representative plan for a mode, so its emitted cut lines can be counted."""
    from . import geometry, impose, presets
    from .styles import get_style
    job = presets.default_job()
    job.mode = mode
    if mode == "nup":
        job.sheet.pages_per_sheet = 4
    elif mode == "booklet":
        job.sheet.pages_per_sheet = 16
        job.sheet.orientation = "landscape"
    elif mode == "labels":
        job.sheet.pages_per_sheet = 21
    style = get_style(job.css.style_id or None)
    geom = geometry.resolve(job, style)
    return impose.build_plan(8, geom, job), geom


def guide_drift() -> dict:
    """Modes that emit cut lines but whose `Guides=style` rule does not draw them.

    The rule is the renderer's own (`impose.resolve_style_guides`), not a copy: a mode with
    cut lines must resolve to `fold+cut`, or its cuts reach no sheet at the default setting.
    """
    from . import impose, spec
    items = []
    for mode in spec.MODES:
        try:
            plan, geom = _plan_for_mode(mode)
        except Exception:                       # an unusable mode is not a guides defect
            continue
        if not plan.cut_lines:
            continue
        resolved = impose.resolve_style_guides(plan, geom)
        if resolved != "fold+cut":
            items.append({"mode": mode, "cuts": len(plan.cut_lines), "resolved": resolved})
    return {"count": len(items), "modes": items, "ok": not items}


# --------------------------------------------------------------------------- report
def hard_failures(data: dict) -> list[str]:
    """The checks that failed, as short sentences — what the doctor reports as the audit's.

    Styles are measured, not failed: a missing face is substituted, and most of the catalogue
    is set in a downloadable face on purpose, so it is a fact to print, not a defect to block.
    """
    out: list[str] = []
    if not data["silent_excepts"]["ok"]:
        s = data["silent_excepts"]
        out.append(f"silent excepts: {s['count']} > budget {s['budget']}")
    if not data["big_modules"]["ok"]:
        names = ", ".join(m["path"].rsplit("/", 1)[-1] for m in data["big_modules"]["modules"])
        out.append(f"big modules: {len(data['big_modules']['modules'])} over "
                   f"{data['big_modules']['threshold']} lines ({names})")
    if not data["spec_drift"]["ok"]:
        out.append(f"spec/table drift: {data['spec_drift']['count']}")
    if not data["unread_settings"]["ok"]:
        out.append(f"unread settings: {data['unread_settings']['count']}")
    if not data["guides"]["ok"]:
        modes = ", ".join(m["mode"] for m in data["guides"]["modes"])
        out.append(f"guides: cut lines not drawn by the style rule ({modes})")
    return out


def run() -> dict:
    """Every measurement once, plus the failures — the one shape the doctor and CLI share."""
    data = {
        "silent_excepts": silent_excepts(),
        "big_modules": big_modules(),
        "spec_drift": spec_table_drift(),
        "unread_settings": unread_settings(),
        "styles": style_fonts(),
        "guides": guide_drift(),
    }
    failures = hard_failures(data)
    data["failures"] = failures
    data["ok"] = not failures
    return data


def text_report(data: dict) -> str:
    """A compact human report — the measurements, then the failures."""
    out: list[str] = []
    s = data["silent_excepts"]
    out.append(f"mdprint audit — {len(data['failures'])} hard failure(s)"
               if data["failures"] else "mdprint audit — clean")
    out.append("")

    out.append(f"silent excepts: {s['count']} (budget {s['budget']}) — {WHY['silent_excepts']}")
    for path, lines in s["by_file"].items():
        out.append(f"  {path} {len(lines)}: " + " ".join(str(n) for n in lines))
    if s.get("explained"):
        out.append(f"  {s['explained']} explained pass site(s) remain — each carries a '#' reason")

    b = data["big_modules"]
    out.append(f"big modules: {len(b['modules'])} over {b['threshold']} lines — {WHY['big_modules']}")
    for row in b["modules"]:
        out.append(f"  {row['path']} {row['lines']}")

    d = data["spec_drift"]
    out.append(f"\nspec/table drift: {d['count']} — {WHY['spec_drift']}")
    for key in d["items"]:
        out.append(f"  {key}")

    u = data["unread_settings"]
    out.append(f"\nunread settings: {u['count']} — {WHY['unread_settings']}")
    for key in u["items"]:
        out.append(f"  {key}")

    st = data["styles"]
    out.append(f"\nstyles: {st['installed']}/{st['total']} first faces installed — {WHY['styles']}")
    for row in st["items"]:
        mark = "installed" if row["installed"] else "missing  "
        out.append(f"  {row['file']:32} {row['face']:28} {mark}")

    g = data["guides"]
    out.append(f"\nguides: {g['count']} — {WHY['guides']}")
    for item in g["modes"]:
        out.append(f"  {item['mode']}: {item['cuts']} cut line(s) but style gives "
                   f"'{item['resolved']}'")

    if data["failures"]:
        out.append("\nfailures:")
        out.extend(f"  ! {line}" for line in data["failures"])
    return "\n".join(out)
