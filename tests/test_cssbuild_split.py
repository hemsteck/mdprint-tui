"""M04 CSS builder split: façade compatibility, cascade order, diagnostics and migrations."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mdprint import cssbuild, geometry, presets, token_migrations, tokens
from mdprint import fields as F
from mdprint.cssbuild import diagnostics
from mdprint.spec import Job
from mdprint.styles import get_style


def _effective(job):
    style = get_style(job.css.style_id or None)
    return style, geometry.resolve(job, style), cssbuild.effective_vars(job, style, geometry.resolve(job, style))


class FacadeTest(unittest.TestCase):
    def test_public_facade_exports_the_expected_surface(self):
        for name in (
            "ENGINE_BEHAVIOUR", "SCALED_LENGTH_VARS", "SCALED_PAD_VARS", "assemble_stylesheet",
            "at_page_rule", "behaviour_rules", "box_value", "build_css", "css_summary",
            "css_variables", "custom_property_name", "diagnose_css", "diagnose_css_file",
            "effective_vars", "override_vars", "parse_len", "parse_relative", "stylesheet_parts",
        ):
            with self.subTest(name=name):
                self.assertTrue(hasattr(cssbuild, name), name)
        self.assertEqual(cssbuild.parse_len("12mm"), (12.0, "mm"))
        self.assertEqual(cssbuild.box_value("1,2,3,4"), "1mm 2mm 3mm 4mm")

    def test_split_modules_are_importable_independently(self):
        from mdprint.cssbuild import assembly, fonts, overrides, rules, values
        from mdprint.cssbuild import diagnostics as diag

        self.assertIs(values.parse_len, cssbuild.parse_len)
        self.assertIs(fonts._face_rules, cssbuild._face_rules)
        self.assertIs(rules.at_page_rule, cssbuild.at_page_rule)
        self.assertIs(overrides.override_vars, cssbuild.override_vars)
        self.assertIs(assembly.build_css, cssbuild.build_css)
        self.assertTrue(hasattr(diag, "diagnose_css"))


class CascadeOrderTest(unittest.TestCase):
    def test_parts_and_assembled_css_follow_the_documented_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "Face.ttf").write_bytes(b"")
            (folder / "user.css").write_text("p { color: blue; }\n", encoding="utf-8")
            job = presets.default_job()
            job.css.font_dir = str(folder)
            job.css.extra_css_file = str(folder / "user.css")
            job.css.extra_css = "p { color: red; }"
            job.css.module_css = {"blocks": "p { margin: 3.25mm; }"}
            job.content.optical_sizing = "none"
            style = get_style(job.css.style_id or None)
            geom = geometry.resolve(job, style)

            foundation, engine = cssbuild.stylesheet_parts(job, style, geom)
            labels = [label for label, _ in foundation + engine]
            order = ["Font folder", "Base stylesheet", "Selected style", "Job settings",
                     "Typography", "Module · blocks", "CSS file", "Inline CSS"]
            positions = [labels.index(label) for label in order]
            self.assertEqual(positions, sorted(positions), labels)

            css = cssbuild.build_css(job, style, geom)
            markers = [
                "/* --- locally embedded font files",
                "/* --- 00_base.css --- */",
                "/* --- style:",
                "/* --- job overrides (spec) --- */",
                "font-optical-sizing: none",
                "/* --- extra_css_file: user.css --- */",
                "/* --- extra_css (user) --- */",
            ]
            indexes = [css.index(marker) for marker in markers]
            self.assertEqual(indexes, sorted(indexes))
            self.assertGreater(css.index("margin: 3.25mm"), css.index("font-optical-sizing: none"))
            self.assertLess(css.rindex("p { color: red; }"), len(css))

    def test_css_variable_sources_rank_setting_over_style_over_default(self):
        job = presets.default_job()
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        rows = {name: source for name, _value, source in cssbuild.css_variables(job, style, geom)}
        self.assertIn("setting", set(rows.values()))
        self.assertIn("style", set(rows.values()))
        self.assertIn("default", set(rows.values()))
        self.assertEqual(rows["--mdp-columns"], "setting")


class TokenCategoryTest(unittest.TestCase):
    def test_categories_emit_their_canonical_css_variables(self):
        job = presets.default_job()
        F.set_value(job, "content.columns", "3")
        F.set_value(job, "content.margin_mm", "12")
        F.set_value(job, "content.body_size_pt", "9")
        F.set_value(job, "content.leading", "1.2")
        F.set_value(job, "content.para_gap_mm", "1.25")
        F.set_value(job, "content.accent_color", "1f3a5f")
        F.set_value(job, "content.letter_spacing", "0.02em")
        style, _geom, table = _effective(job)
        expected = {
            "--mdp-columns": "3",                           # layout / geometry
            "--mdp-margin-t": "12mm",
            "--mdp-body-size": "9pt",                       # typography
            "--mdp-leading": "1.2",
            "--mdp-para-gap": "1.25mm",                     # rhythm / spacing
            "--mdp-accent": "#1f3a5f",                      # colour / ink
            "--mdp-letter-spacing": "0.02em",
        }
        for name, value in expected.items():
            with self.subTest(variable=name):
                self.assertEqual(table[name], value)
        self.assertEqual(table["--mdp-columns"], str(job.content.columns))

    def test_raw_variables_beat_derived_values(self):
        job = presets.default_job()
        style, _geom, table = _effective(job)
        self.assertEqual(table["--mdp-accent"], style.var("--mdp-accent") or table["--mdp-accent"])
        job.css.variables["--mdp-accent"] = "tomato"
        _style, _geom, table = _effective(job)
        self.assertEqual(table["--mdp-accent"], "tomato")
        job.content.variables["--mdp-para-gap"] = "2.5mm"
        _style, _geom, table = _effective(job)
        self.assertEqual(table["--mdp-para-gap"], "2.5mm")


class DiagnosticsTest(unittest.TestCase):
    def test_clean_css_with_known_variable_has_no_findings(self):
        self.assertEqual(diagnostics.diagnose_css(
            "p { color: var(--mdp-ink); margin: 1mm 0; }", known_vars={"--mdp-ink"}), [])

    def test_malformed_declaration_is_reported(self):
        found = diagnostics.diagnose_css("p { color red; }")
        self.assertTrue(any(item.code == "bad-declaration" for item in found), found)

    def test_unbalanced_braces_are_reported_without_string_comment_false_positives(self):
        missing = diagnostics.diagnose_css("p { color: red;\n")
        self.assertTrue(any(item.code == "unbalanced-brace" and "Unclosed" in item.message
                            for item in missing), missing)
        extra = diagnostics.diagnose_css("p { color: red; } }")
        self.assertTrue(any(item.code == "unbalanced-brace" and "Unexpected" in item.message
                            for item in extra), extra)
        harmless = diagnostics.diagnose_css('p::after { content: "}"; } /* { */')
        self.assertFalse(any(item.code == "unbalanced-brace" for item in harmless), harmless)

    def test_unknown_variables_are_reported_when_the_known_set_is_supplied(self):
        found = diagnostics.diagnose_css("p { color: var(--mdp-missing); }",
                                         known_vars={"--mdp-ink"})
        self.assertTrue(any(item.code == "unknown-variable" and "--mdp-missing" in item.message
                            for item in found), found)
        self.assertTrue(all(item.line == 1 for item in found))
        self.assertEqual(diagnostics.diagnose_css("p { color: var(--mdp-x); }"), [])

    def test_missing_css_file_is_one_readable_diagnostic(self):
        found = diagnostics.diagnose_css_file(Path("does-not-exist-xyz.css"))
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].severity, "error")
        self.assertIn("Could not read CSS file", found[0].message)

    def test_job_diagnostics_cover_modules_and_inline_css_with_sources(self):
        job = presets.default_job()
        job.css.module_css = {"blocks": "p { color: var(--mdp-ink); }"}
        job.css.extra_css = "p { margin: var(--mdp-nope); }"
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        found = diagnostics.diagnose_job(job, style, geom)
        self.assertEqual([item.code for item in found], ["unknown-variable"])
        self.assertEqual(found[0].source, "css.extra_css")
        self.assertIn("--mdp-nope", found[0].message)


class TokenMigrationTest(unittest.TestCase):
    def test_vocabulary_is_versioned_and_future_versions_are_rejected(self):
        self.assertGreaterEqual(tokens.TOKEN_VERSION, 1)
        with self.assertRaises(ValueError):
            token_migrations.migrate_variables({}, from_version=tokens.TOKEN_VERSION + 1)

    def test_renamed_and_split_variables_migrate_forward(self):
        migrated = token_migrations.migrate_variables({
            "--mdp-page-width": "210mm",
            "--mdp-page-height": "297mm",
            "--mdp-paragraph-gap": "1mm",
            "--mdp-margin": "12mm",
            "--mdp-table-rules": "1px solid #999",
            "--mdp-page-w": "999mm",               # canonical value is never overwritten
            "--custom": "keep",
        })
        self.assertEqual(migrated["--mdp-page-w"], "999mm")
        self.assertEqual(migrated["--mdp-page-h"], "297mm")
        self.assertEqual(migrated["--mdp-para-gap"], "1mm")
        for name in ("--mdp-margin-t", "--mdp-margin-r", "--mdp-margin-b", "--mdp-margin-l"):
            self.assertEqual(migrated[name], "12mm")
        self.assertEqual(migrated["--mdp-table-rule-h"], "1px solid #999")
        self.assertEqual(migrated["--mdp-table-rule-v"], "1px solid #999")
        self.assertNotIn("--mdp-page-width", migrated)
        self.assertNotIn("--mdp-margin", migrated)
        self.assertEqual(migrated["--custom"], "keep")
        self.assertEqual(token_migrations.migrate_variables(migrated), migrated)

    def test_job_load_and_css_build_apply_the_migration(self):
        loaded = Job.from_dict({"css": {"variables": {"--mdp-page-width": "10mm"}}})
        self.assertEqual(loaded.css.variables, {"--mdp-page-w": "10mm"})
        job = presets.default_job()
        job.css.variables["--mdp-paragraph-gap"] = "2mm"
        style, _geom, table = _effective(job)
        self.assertEqual(table["--mdp-para-gap"], "2mm")
        self.assertEqual(job.css.variables["--mdp-paragraph-gap"], "2mm")  # non-destructive read

    def test_token_migrate_job_covers_content_variables_too(self):
        job = Job()
        job.content.variables = {"--mdp-block-spacing": "1.5mm"}
        token_migrations.migrate_job(job)
        self.assertEqual(job.content.variables, {"--mdp-block-gap": "1.5mm"})


if __name__ == "__main__":
    unittest.main()
