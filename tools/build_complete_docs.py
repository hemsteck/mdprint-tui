"""Build docs/MDPRINT-COMPLETE.md: the combined mdprint reading order with TOC.

Run from the repo root:
    env -u PYTHONPATH ./.venv/Scripts/python.exe tools/build_complete_docs.py

The generated file is deterministic: it embeds the hand-written project/root
Markdown docs in a curated reading order, injects stable anchors before their
H2 sections and writes a nested clickable table of contents.  It excludes the
generated combined file itself, examples/demo fixtures, packaging and test
fixtures, generated build output and third-party content.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "MDPRINT-COMPLETE.md"

#: (relative source path, part title, 1-3 line summary) in reading order.
DOCS: tuple[tuple[str, str, str], ...] = (
    ("README.md", "I — Orientation",
     "What mdprint does, quick commands, workbench tour and where to go next."),
    ("docs/ARCHITECTURE.md", "I — Orientation",
     "Package and module ownership, core/Qt boundary and where each subsystem lives."),
    ("docs/INVENTORY.md", "I — Orientation",
     "Directory and module inventory with the project's stable entry points."),
    ("docs/SETTINGS.md", "II — Settings and styling",
     "Reference of every setting: key, label, section, kind, default and help text."),
    ("docs/SETTINGS-IO.md", "II — Settings and styling",
     "Settings import/export, job JSON, templates and schema I/O contracts."),
    ("docs/QT-STYLE-CSS.md", "II — Settings and styling",
     "Qt workbench layout, compact density, style/CSS model, tables, sheet IDs and StyleBot."),
    ("docs/CSS-DOCTOR.md", "II — Settings and styling",
     "Style doctor checks, stable finding codes and safe dry-run fixes."),
    ("mdprint/styles/CONTRACT.md", "II — Settings and styling",
     "Contract for stylesheet modules and tokens consumed by the style system."),
    ("mdprint/styles/specimen.md", "II — Settings and styling",
     "Specimen document exercising the catalogue's style tokens and block vocabulary."),
    ("docs/MYPY.md", "II — Settings and styling",
     "Type-checking policy, annotations and module coverage."),
    ("docs/PREFLIGHT-PROFILES.md", "III — Print quality and output",
     "Preflight profiles, checks and how warnings are promoted or ignored."),
    ("docs/DIAGNOSTICS.md", "III — Print quality and output",
     "Diagnostics reports, audit findings, caches, locks and troubleshooting data."),
    ("docs/ACCESSIBILITY.md", "III — Print quality and output",
     "Accessibility names, focusable controls, shortcut disclosure and checks."),
    ("docs/folding.md", "III — Print quality and output",
     "Folding, imposition geometry, creep and booklet assembly references."),
    ("docs/PORTABLE-EXE.md", "III — Print quality and output",
     "Portable Windows package, launcher targets and startup-flash lesson."),
    ("ROADMAP.md", "IV — Work in progress",
     "Active programme pointers and the delivered capability roadmap."),
    ("MISSING-FEATURES.md", "IV — Work in progress",
     "Known gaps, missing desktop controls and the current design target."),
    ("docs/PRIORITY-BACKLOG.md", "IV — Work in progress",
     "Prioritised backlog and goal baselines for the current round."),
    ("docs/HERMES-GOAL-CODEBASE-RENEWAL.md", "IV — Work in progress",
     "Active top-level goal: full codebase inspection, clutter/dead-code prune, rewrite all samples/tests/roadmaps/docs, +5 CLI features."),
    ("docs/CODEBASE-RENEWAL-PLAN.md", "IV — Work in progress",
     "Ordered slices, safety ledger and targets for the codebase renewal goal."),
    ("docs/HERMES-GOAL-UI-MODULAR-TABLES-VIVLIOSTYLE.md", "IV — Work in progress",
     "Delivered UI goal: compact workbench, sidebars, tables, Vivliostyle panel, sheet IDs, skills, docs and StyleBot."),
    ("docs/UI-MODULAR-TABLES-VIVLIOSTYLE-PLAN.md", "IV — Work in progress",
     "Delivered ordered slice plan and acceptance proofs for the UI goal."),
    ("docs/HERMES-GOAL-DENSE-TABLES-CONTINUATION.md", "IV — Work in progress",
     "Queued P1-1 goal: continuation-page companions, mixed-width bands, measured gap-fix trials, budget ranking and trace."),
    ("docs/DENSE-TABLES-CONTINUATION-PLAN.md", "IV — Work in progress",
     "Ordered slices and acceptance checks for dense tables + continued-table gap filling."),
    ("docs/HERMES-GOAL-STYLE-SYSTEM-8.md", "IV — Work in progress",
     "Style-system programme goal: roles, doctor, Inspector, varsets, patterns and CSS."),
    ("docs/STYLE-SYSTEM-8-PLAN.md", "IV — Work in progress",
     "Ordered plan and delivered checks for the style-system programme."),
    ("docs/HERMES-GOAL-VIVLIOSTYLE-PRODUCTION.md", "IV — Work in progress",
     "Vivliostyle production-hardening goal: bookmarks, measurement, retries and gap closures."),
    ("docs/VIVLIOSTYLE-PRODUCTION-PLAN.md", "IV — Work in progress",
     "Plan and implementation sequence for the Vivliostyle production-hardening goal."),
    ("docs/HERMES-GOAL-NEXT-OPTIMIZATION.md", "V — Archive and history",
     "Earlier optimisation goal retained for decisions and measured baselines."),
    ("docs/HERMES-GOAL-NEXT-ROUND.md", "V — Archive and history",
     "Earlier next-round goal with its problem statement and scope."),
    ("docs/HERMES-GOAL-RESTRUCTURE-M04-M10-M11.md", "V — Archive and history",
     "Restructure goal for modularisation milestones M04, M10 and M11."),
    ("docs/HERMES-GOAL-ROADMAP-M01.md", "V — Archive and history",
     "First roadmap milestone goal and its completion notes."),
    ("docs/HERMES-GOAL-ROADMAP-NEXT.md", "V — Archive and history",
     "Follow-on roadmap goal for the next milestone set."),
    ("docs/ANALYSIS-ROADMAP-2026-12-17.md", "V — Archive and history",
     "Point-in-time roadmap analysis and upstream comparison."),
    ("docs/MODULARISATION-REPORT-2026-12-23.md", "V — Archive and history",
     "Modularisation report for the split of monolithic modules."),
    ("CHANGELOG.md", "VI — Changes",
     "Reverse-chronological record of delivered behaviour and test evidence."),
)


def source_link(source: str) -> str:
    if source.startswith("docs/"):
        return source[len("docs/"):]
    return str(Path("..") / source).replace("\\", "/")


def embed_source(source: str, number: int) -> tuple[str, list[tuple[int, str, str]]]:
    """Return embedded text and (level-2 anchor, title, id) rows."""
    text = (ROOT / source).read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    lines = text.split("\n")
    out: list[str] = []
    sections: list[tuple[int, str, str]] = []
    fenced = False
    index = 0
    for line in lines:
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            fenced = not fenced
        if not fenced and line.startswith("## ") and not line.startswith("###"):
            title = line[3:].strip()
            index += 1
            anchor = f"doc-{number:02d}-h2-{index:03d}"
            out.append(f'<a id="{anchor}"></a>')
            out.append("")
            sections.append((2, title, anchor))
        out.append(line)
    return "\n".join(out).strip(), sections


def build() -> str:
    toc: list[str] = [
        "# mdprint — complete Markdown reading order",
        "",
        f"> Generated by `tools/build_complete_docs.py` from {len(DOCS)} hand-written "
        "project/root Markdown files in curated reading order. Do not hand-edit this file; "
        "edit the source document and regenerate. Excludes archives, third-party content, "
        "examples/demo fixtures, packaging and generated build/test output.",
        "",
        "## Table of contents",
        "",
    ]
    embedded: list[str] = []
    last_part = ""
    for number, (source, part, summary) in enumerate(DOCS, start=1):
        if not (ROOT / source).is_file():
            raise SystemExit(f"missing source document: {source}")
        body, sections = embed_source(source, number)
        if part != last_part:
            toc.extend(["", f"### Part {part}", ""])
            last_part = part
        toc.append(f"{number}. [{source}](#doc-{number:02d}) — {summary}  ")
        for _level, title, anchor in sections:
            toc.append(f"    - [{title}](#{anchor})")
        embedded.extend([
            "---",
            "",
            f'<a id="doc-{number:02d}"></a>',
            "",
            f"## {number:02d} · {source}",
            "",
            f"**Source:** [{source}]({source_link(source)}) · **Summary:** {summary}",
            "",
            body,
            "",
        ])
    return "\n".join(toc + ["", "---", "", *embedded]).rstrip() + "\n"


def main() -> None:
    text = build()
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {OUT} ({len(DOCS)} documents, {len(text):,} chars, "
          f"{text.count(chr(10)):,} lines)")


if __name__ == "__main__":
    main()
