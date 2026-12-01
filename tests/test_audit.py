"""The audit measured against itself: every number is recomputed here, independently.

A report that only agrees with its own implementation proves nothing, so each check is
re-derived from the source in a different way (a regex where the audit uses the AST, a
fresh line count, an independent read of the field table and the CSS) and the two must
match.  The CLI, the generated docs and the doctor's health line are exercised too.
"""
from __future__ import annotations

import ast
import contextlib
import io
import json
import re
import unittest
from pathlib import Path
from unittest import mock

from mdprint import audit
from mdprint.cli import main

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "mdprint"

#: `except …:` whose next line is a bare `pass` with no explanation — no `#` comment on the
#: header line and none after the `pass` (an explained `pass` is deliberate, not silent).
#: Found by a regex so it does not simply repeat the audit's AST walk.
_SILENT_EXCEPT = re.compile(
    r"^[ \t]*except\b[^\n]*:[ \t]*\n[ \t]*pass[ \t]*(?:\n|$)", re.M)


def run_cli(*argv: str) -> tuple[int, str]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = main(list(argv))
    return code, buffer.getvalue()


class SilentExceptTest(unittest.TestCase):
    def test_regex_count_matches_the_audit(self):
        per: dict[str, int] = {}
        for path in sorted(PKG.rglob("*.py")):
            n = len(_SILENT_EXCEPT.findall(path.read_text(encoding="utf-8", errors="ignore")))
            if n:
                per[path.relative_to(ROOT).as_posix()] = n

        data = audit.silent_excepts()
        self.assertEqual(data["count"], sum(per.values()))
        self.assertEqual({p: len(v) for p, v in data["by_file"].items()}, per)

    def test_every_listed_line_really_is_a_bare_pass(self):
        for path, lines in audit.silent_excepts()["by_file"].items():
            tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
            bare = {node.lineno for node in ast.walk(tree)
                    if isinstance(node, ast.ExceptHandler) and len(node.body) == 1
                    and isinstance(node.body[0], ast.Pass)}
            self.assertEqual(set(lines), bare, path)

    def test_the_budget_is_a_threshold(self):
        data = audit.silent_excepts()
        self.assertEqual(data["ok"], data["count"] <= data["budget"])


class BigModuleTest(unittest.TestCase):
    def test_the_flagged_modules_are_independently_measured(self):
        expected = []
        for path in sorted(PKG.rglob("*.py")):
            lines = len(path.read_text(encoding="utf-8", errors="ignore").splitlines())
            if lines > audit.BIG_MODULE_LINES:
                expected.append((path.relative_to(ROOT).as_posix(), lines))
        expected.sort(key=lambda row: -row[1])

        data = audit.big_modules()
        self.assertEqual([(r["path"], r["lines"]) for r in data["modules"]], expected)
        for row in data["modules"]:
            self.assertGreater(row["lines"], data["threshold"])


class SpecDriftTest(unittest.TestCase):
    def test_reported_fields_have_no_row(self):
        import dataclasses

        from mdprint import spec
        from mdprint.tui import fields as F

        keys = set(F.FIELDS_BY_KEY) | set(F.VIRTUAL_KEYS)
        owners = {"content": spec.ContentSpec, "sheet": spec.SheetSpec, "css": spec.CssSpec}
        for key in audit.spec_table_drift()["items"]:
            self.assertNotIn(key, keys, f"{key} already has a row")
            prefix, _dot, leaf = key.partition(".")
            names = {f.name for f in dataclasses.fields(owners[prefix])}
            self.assertIn(leaf, names, key)


class UnreadSettingsTest(unittest.TestCase):
    def test_reported_keys_are_read_by_nothing(self):
        from mdprint.tui import fields as F

        sources = {p: p.read_text(encoding="utf-8", errors="ignore")
                   for p in PKG.rglob("*.py") if p.name not in ("spec.py", "fields.py")}
        for key in audit.unread_settings()["items"]:
            self.assertNotIn(key, F.VIRTUAL_KEYS, f"{key} is a virtual row, not unread")
            leaf = key.rpartition(".")[2]
            hits = sum(len(re.findall(rf"\b{re.escape(leaf)}\b", text))
                       for text in sources.values())
            self.assertEqual(hits, 0, key)


class StyleFontTest(unittest.TestCase):
    def test_first_face_and_installation_are_read_independently(self):
        from mdprint import fonts
        from mdprint.styles import parse_root_vars

        files = sorted((PKG / "styles").glob("*.css"))
        data = audit.style_fonts()
        self.assertEqual(data["total"], len(files))
        self.assertEqual(data["total"], 17, "the catalogue's 16 styles plus 00_base.css")
        by_file = {row["file"]: row for row in data["items"]}
        for path in files:
            stack = parse_root_vars(path.read_text(encoding="utf-8")).get("--mdp-body-font", "")
            face = stack.split(",")[0].strip().strip("\"'") if stack else ""
            self.assertEqual(by_file[path.name]["face"], face, path.name)
            self.assertEqual(by_file[path.name]["installed"],
                             bool(face) and fonts.is_installed(face), path.name)


class GuideTest(unittest.TestCase):
    def test_a_reported_mode_emits_cuts_the_rule_undersells(self):
        from mdprint import impose

        for item in audit.guide_drift()["modes"]:
            plan, geom = audit._plan_for_mode(item["mode"])
            self.assertTrue(plan.cut_lines, item["mode"])
            self.assertNotEqual(impose.resolve_style_guides(plan, geom), "fold+cut")

    def test_no_mode_with_cuts_resolves_to_none(self):
        """The bug labels had: a mode whose cut lines the default rule would not draw at all."""
        from mdprint import impose, spec

        for mode in spec.MODES:
            plan, geom = audit._plan_for_mode(mode)
            if plan.cut_lines:
                self.assertNotEqual(impose.resolve_style_guides(plan, geom), "none", mode)


class ReportTest(unittest.TestCase):
    def test_ok_agrees_with_the_failures(self):
        data = audit.run()
        self.assertEqual(data["failures"], audit.hard_failures(data))
        self.assertEqual(data["ok"], not data["failures"])

    def test_the_report_stays_short(self):
        text = audit.text_report(audit.run())
        self.assertLessEqual(len(text.splitlines()), 60)

    def test_run_is_json_serialisable(self):
        json.dumps(audit.run())


class AuditCliTest(unittest.TestCase):
    def test_exit_code_follows_the_thresholds(self):
        code, out = run_cli("audit")
        self.assertEqual(code, 0 if audit.run()["ok"] else 1)
        self.assertIn("mdprint audit", out)

    def test_json_output_has_every_measure(self):
        code, out = run_cli("audit", "--json")
        self.assertEqual(code, 0 if audit.run()["ok"] else 1)
        blob = json.loads(out)
        for key in ("silent_excepts", "big_modules", "spec_drift", "unread_settings",
                    "styles", "guides", "failures", "ok"):
            self.assertIn(key, blob)


class SettingsDocsTest(unittest.TestCase):
    def test_one_row_per_setting_grouped_by_section(self):
        from mdprint.tui import fields as F

        code, out = run_cli("settings", "--docs")
        self.assertEqual(code, 0)
        self.assertIn("SETTINGS.md", out)
        text = (ROOT / "docs" / "SETTINGS.md").read_text(encoding="utf-8")
        for field in F.FIELDS:
            self.assertIn(f"`{field.key}`", text, field.key)
        for section in F.SECTIONS:
            if F.fields_of_section(section):
                self.assertIn(f"## {section}", text)
        rows = [line for line in text.splitlines() if line.startswith("| `")]
        self.assertEqual(len(rows), len(F.FIELDS))


class DoctorTest(unittest.TestCase):
    def test_health_line_covers_the_four_checks(self):
        from mdprint.cli import _health_line

        line = _health_line({"browser": "C:/x/msedge.exe", "weasyprint": True, "styles": 16},
                            {"failures": []})
        self.assertIn("renderer", line)
        self.assertIn("msedge.exe", line)
        self.assertIn("fonts", line)
        self.assertIn("settings store", line)
        self.assertIn("audit", line)
        self.assertIn("clean", line)

    def test_an_unanswerable_check_prints_unknown(self):
        from mdprint.cli import _health_line

        with mock.patch("mdprint.styles.get_style", side_effect=RuntimeError("boom")):
            line = _health_line({"browser": None}, {"failures": None})
        self.assertIn("unknown", line)                 # fonts and audit both unknown
        self.assertIn("no — no Edge/Chrome", line)     # renderer is answered, not guessed

    def test_the_doctor_command_prints_the_health_block(self):
        code, out = run_cli("doctor")
        self.assertIn("health:", out)
        self.assertIn("renderer", out)
        self.assertIn("settings store", out)


if __name__ == "__main__":
    unittest.main()
