"""Style-system Idea 7: Qt-free style doctor, CLI JSON and Diagnostics panel."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from mdprint import cli, css_doctor, geometry, presets
from mdprint import fields as F
from mdprint.cssdoctor import Finding, checked_fix, dry_run_fix, proof_digest
from mdprint.styles import get_style


def _context(job=None):
    job = job or presets.default_job()
    style = get_style(job.css.style_id or None)
    geom = geometry.resolve(job, style)
    return job, style, geom


def _codes(report):
    return [item.code for item in report.findings]


class DoctorRuleTest(unittest.TestCase):
    def test_default_job_is_clean(self):
        job, style, geom = _context()
        report = css_doctor.doctor(job, style=style, geom=geom)
        self.assertEqual(report.findings, ())
        self.assertTrue(report.ok)
        self.assertEqual(report.summary()["findings"], 0)

    def test_unknown_variable_rule(self):
        job, style, geom = _context()
        job.css.extra_css = "p { color: var(--mdp-missing); }"
        report = css_doctor.doctor(job, style=style, geom=geom)
        matches = [item for item in report.findings if item.code == "var.unknown"]
        self.assertEqual(len(matches), 1)
        finding = matches[0]
        self.assertEqual(finding.severity, "warning")
        self.assertEqual(finding.layer, "Inline CSS")
        self.assertEqual(finding.line, 1)
        self.assertEqual(finding.variable, "--mdp-missing")
        self.assertIsNone(finding.fix)

    def test_unused_variable_rule_and_remove_fix(self):
        job, style, geom = _context()
        job.css.variables["--mdp-unused"] = "#ffffff"
        report = css_doctor.doctor(job, style=style, geom=geom)
        matches = [item for item in report.findings if item.code == "var.unused"]
        self.assertEqual(len(matches), 1)
        finding = matches[0]
        self.assertEqual(finding.variable, "--mdp-unused")
        self.assertEqual(finding.fix["action"], "remove")
        self.assertEqual(finding.fix["key"], "css.var.mdp-unused")
        patched = css_doctor.apply_fix(job, finding.fix, style=style, geom=geom)
        self.assertNotIn("--mdp-unused", patched.css.variables)
        self.assertNotIn("var.unused", _codes(
            css_doctor.doctor(patched, style=style, geom=geometry.resolve(patched, style))))

    def test_shadowed_declaration_rule(self):
        job, style, geom = _context()
        job.css.extra_css = "p { color: red; color: blue; }"
        report = css_doctor.doctor(job, style=style, geom=geom)
        matches = [item for item in report.findings if item.code == "declaration.shadowed"]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].layer, "Inline CSS")
        self.assertIn("color", matches[0].message)

    def test_duplicate_variable_across_layers_rule(self):
        job, style, geom = _context()
        job.css.variables["--mdp-ink"] = "#111111"
        job.css.extra_css = ":root { --mdp-ink: #222222; }"
        report = css_doctor.doctor(job, style=style, geom=geom)
        matches = [item for item in report.findings if item.code == "duplicate.variable"]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].variable, "--mdp-ink")
        self.assertIn("CSS overrides", matches[0].message)
        self.assertIn("Inline CSS", matches[0].message)

    def test_low_contrast_rule_and_passing_fix(self):
        job, style, geom = _context()
        F.set_value(job, "content.muted_color", "#dddddd")
        report = css_doctor.doctor(job, style=style, geom=geom)
        matches = [item for item in report.findings if item.code == "contrast.low"]
        self.assertEqual({item.variable for item in matches}, {"--mdp-ink-2"})
        finding = matches[0]
        self.assertEqual(finding.group, "ink")
        self.assertIsNotNone(finding.fix)
        self.assertEqual(finding.fix["action"], "set")
        self.assertEqual(finding.fix["key"], "css.var.mdp-ink-2")
        self.assertGreaterEqual(
            __import__("mdprint").colour.contrast_ratio(finding.fix["value"], "#ffffff"), 4.5)
        preview = dry_run_fix(job, finding.fix, style=style, geom=geom)
        self.assertTrue(preview["changed"])
        patched = css_doctor.apply_fix(job, finding.fix, style=style, geom=geom)
        self.assertEqual(patched.css.variables["--mdp-ink-2"], finding.fix["value"])
        self.assertNotIn("contrast.low", _codes(
            css_doctor.doctor(patched, style=style, geom=geometry.resolve(patched, style))))

    def test_unit_missing_rule_for_geometry_lengths(self):
        job, style, geom = _context()
        job.css.extra_css = "p { margin: 5; padding: 0 2mm; }"
        report = css_doctor.doctor(job, style=style, geom=geom)
        matches = [item for item in report.findings if item.code == "unit.missing"]
        self.assertEqual(len(matches), 1)
        self.assertIn("margin", matches[0].message)
        self.assertIn("5", matches[0].message)

    def test_selector_empty_rule_with_draft_html(self):
        job, style, geom = _context()
        job.css.extra_css = "p.nope { color: red; } p { color: blue; }"
        html = "<html><body><main><p>Hello</p></main></body></html>"
        report = css_doctor.doctor(job, style=style, geom=geom, html=html)
        matches = [item for item in report.findings if item.code == "selector.empty"]
        self.assertEqual(len(matches), 1)
        self.assertIn("p.nope", matches[0].message)
        self.assertTrue(report.html_checked)
        # Without HTML the selector rule does not guess.
        plain = css_doctor.doctor(job, style=style, geom=geom)
        self.assertNotIn("selector.empty", _codes(plain))
        self.assertFalse(plain.html_checked)

    def test_each_fixture_triggers_its_own_code_set(self):
        fixtures = []
        job, style, geom = _context()
        job.css.extra_css = "p { color: var(--mdp-missing); }"
        fixtures.append((job, {"var.unknown"}))
        job, style, geom = _context()
        job.css.variables["--mdp-unused"] = "#ffffff"
        fixtures.append((job, {"var.unused"}))
        job, style, geom = _context()
        job.css.extra_css = "p { color: red; color: blue; }"
        fixtures.append((job, {"declaration.shadowed"}))
        job, style, geom = _context()
        job.css.variables["--mdp-ink"] = "#111111"
        job.css.extra_css = ":root { --mdp-ink: #222222; }"
        fixtures.append((job, {"duplicate.variable"}))
        job, style, geom = _context()
        F.set_value(job, "content.muted_color", "#dddddd")
        fixtures.append((job, {"contrast.low"}))
        job, style, geom = _context()
        job.css.extra_css = "p { margin: 5; }"
        fixtures.append((job, {"unit.missing"}))
        job, style, geom = _context()
        job.css.extra_css = "p.nope { color: red; }"
        fixtures.append((job, {"selector.empty"}, "<html><body><p>hi</p></body></html>"))
        for index, fixture in enumerate(fixtures):
            job, expected = fixture[0], fixture[1]
            html = fixture[2] if len(fixture) > 2 else None
            style = get_style(job.css.style_id or None)
            geom = geometry.resolve(job, style)
            with self.subTest(fixture=index, expected=expected):
                report = css_doctor.doctor(job, style=style, geom=geom, html=html)
                self.assertEqual(set(_codes(report)), expected)


class DoctorFixSafetyTest(unittest.TestCase):
    def test_fix_is_serialisable_and_noop_fix_is_dropped(self):
        job, style, geom = _context()
        finding = Finding("x.test", "warning", "Inline CSS", "noop", line=1,
                          fix={"action": "set", "key": "content.columns", "value": "4"})
        payload = json.loads(json.dumps(finding.to_dict()))
        self.assertEqual(payload["fix"]["key"], "content.columns")
        result = dry_run_fix(job, finding.fix, style=style, geom=geom)
        self.assertFalse(result["changed"])
        cleaned = checked_fix(job, finding, style=style, geom=geom)
        self.assertIsNone(cleaned.fix)
        self.assertEqual(proof_digest(job, style, geom), result["digest_before"])

    def test_apply_fix_accepts_field_and_override_keys(self):
        job, style, geom = _context()
        updated = css_doctor.apply_fix(
            job, {"action": "set", "key": "content.body_size_pt", "value": "11"},
            style=style, geom=geom)
        self.assertEqual(updated.content.body_size_pt, 11.0)
        self.assertEqual(job.content.body_size_pt, preview_default())
        updated = css_doctor.apply_fix(
            job, {"action": "set", "key": "css.var.mdp-ink", "value": "#123456"},
            style=style, geom=geom)
        self.assertEqual(updated.css.variables["--mdp-ink"], "#123456")
        removed = css_doctor.apply_fix(
            job, {"action": "remove", "key": "css.var.mdp-ink"},
            style=style, geom=geom)
        self.assertNotIn("--mdp-ink", removed.css.variables)


def preview_default():
    return presets.default_job().content.body_size_pt


class DoctorCliTest(unittest.TestCase):
    def test_css_doctor_json_reports_findings(self):
        job = presets.default_job()
        job.css.variables["--mdp-unused"] = "#ffffff"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "job.json"
            path.write_text(job.to_json(), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(["css", "doctor", "--job", str(path), "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["version"], 1)
        self.assertIn("var.unused", [item["code"] for item in data["findings"]])
        self.assertIn("by_code", data["summary"])
        self.assertTrue(data["findings"][0]["fix"])

    def test_css_doctor_human_output_and_selector_html(self):
        job = presets.default_job()
        job.css.extra_css = "p.nope { color: red; }"
        with tempfile.TemporaryDirectory() as tmp:
            job_path = Path(tmp) / "job.json"
            job_path.write_text(job.to_json(), encoding="utf-8")
            html_path = Path(tmp) / "draft.html"
            html_path.write_text("<html><body><p>Hello</p></body></html>", encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(["css", "doctor", "--job", str(job_path),
                                 "--html", str(html_path)])
        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertIn("mdprint css doctor", text)
        self.assertIn("selector.empty", text)
        self.assertIn("p.nope", text)

    def test_css_doctor_missing_job_is_usage_error(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = cli.main(["css", "doctor", "--job", "/no/such/job.json"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err.getvalue())


class DoctorPanelQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def _report(self):
        job = presets.default_job()
        F.set_value(job, "content.muted_color", "#dddddd")
        job.css.variables["--mdp-unused"] = "#ffffff"
        style = get_style(job.css.style_id or None)
        return job, style, geometry.resolve(job, style), css_doctor.doctor(
            job, style=style, geom=geometry.resolve(job, style))

    def test_panel_filters_selects_and_emits_fix(self):
        from mdprint.qt_gui.css_diagnostics import CssDiagnosticsPanel

        job, style, geom, report = self._report()
        panel = CssDiagnosticsPanel()
        panel.refresh(job, style, geom)
        self.assertEqual(panel.table.rowCount(), len(report.findings))
        self.assertTrue(any(item.code == "contrast.low" for item in panel.findings))
        self.assertTrue(any(item.code == "var.unused" for item in panel.findings))

        panel.severity_filter.setCurrentIndex(panel.severity_filter.findData("error"))
        self.assertTrue(all(panel.table.isRowHidden(row) for row in range(panel.table.rowCount())))
        panel.severity_filter.setCurrentIndex(0)
        group_index = panel.group_filter.findData("ink")
        self.assertGreaterEqual(group_index, 0)
        panel.group_filter.setCurrentIndex(group_index)
        self.assertFalse(all(panel.table.isRowHidden(row) for row in range(panel.table.rowCount())))
        panel.group_filter.setCurrentIndex(0)

        contrast_row = next(row for row, item in enumerate(panel.findings)
                            if item.code == "contrast.low")
        panel.table.selectRow(contrast_row)
        self.assertTrue(panel.fix_button.isEnabled())
        fixes = []
        panel.fix_requested.connect(fixes.append)
        panel.apply_selected_fix()
        self.assertEqual(len(fixes), 1)
        self.assertEqual(fixes[0]["key"], "css.var.mdp-ink-2")

        rechecks = []
        panel.recheck_requested.connect(lambda: rechecks.append(True))
        panel.recheck()
        self.assertEqual(len(rechecks), 1)
        self.assertEqual(panel.severity_filter.accessibleName(), "Filter findings by severity")
        self.assertEqual(panel.group_filter.accessibleName(), "Filter findings by style group")
        self.assertEqual(panel.table.accessibleName(), "Style diagnostics findings")

    def test_css_workspace_has_diagnostics_tab_and_applies_fix_to_draft(self):
        from mdprint.qt_gui.css_workspace import CssWorkspace
        from mdprint.spec import Job

        job = Job()
        F.set_value(job, "content.muted_color", "#dddddd")
        workspace = CssWorkspace(None, job)
        self.assertIsInstance(workspace.diagnostics_panel, __import__(
            "mdprint.qt_gui.css_diagnostics", fromlist=["CssDiagnosticsPanel"]).CssDiagnosticsPanel)
        tab_titles = [workspace.tabs.tabText(index) for index in range(workspace.tabs.count())]
        self.assertIn("Diagnostics", tab_titles)
        contrast = next(item for item in workspace.diagnostics_panel.findings
                        if item.code == "contrast.low")
        workspace._apply_doctor_fix(contrast.fix)
        self.assertEqual(workspace.draft().css.variables["--mdp-ink-2"], contrast.fix["value"])
        self.assertEqual(job.css.variables, {})


if __name__ == "__main__":
    unittest.main()
