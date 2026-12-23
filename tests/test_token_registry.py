"""M04 canonical token registry and explicit-vs-default provenance."""
from __future__ import annotations

import json
import unittest

from mdprint import cssbuild, geometry, presets, provenance, tokens
from mdprint import fields as F


class RegistryTest(unittest.TestCase):
    def test_registry_is_the_field_table(self):
        self.assertEqual(F.FIELDS, tokens.REGISTRY.all())
        self.assertEqual(list(F.FIELDS_BY_KEY), [token.key for token in F.FIELDS])
        self.assertEqual(F.VARIABLE_FIELDS, tokens.REGISTRY.variable_fields())
        self.assertEqual(len({token.key for token in F.FIELDS}), len(F.FIELDS))

    def test_every_token_has_a_label_help_and_unit_where_applicable(self):
        for token in tokens.REGISTRY.all():
            with self.subTest(key=token.key):
                self.assertTrue(token.label.strip())
                self.assertTrue(token.help.strip())
                if token.kind != "enum":
                    self.assertIsNone(token.validate(""))
                else:
                    self.assertIsNotNone(token.validate(""))
        self.assertEqual(F.FIELDS_BY_KEY["content.para_gap_mm"].unit, "mm")
        self.assertEqual(F.FIELDS_BY_KEY["content.body_size_pt"].unit, "pt")
        self.assertEqual(F.FIELDS_BY_KEY["content.accent_color"].unit, "colour")
        self.assertEqual(F.FIELDS_BY_KEY["content.leading"].unit, "ratio")
        self.assertEqual(F.FIELDS_BY_KEY["content.body_font"].unit, "font stack")

    def test_css_variable_ownership_is_attached_to_tokens(self):
        for key, names in tokens.CSS_FIELD_VARS.items():
            with self.subTest(key=key):
                token = tokens.REGISTRY.get(key)
                self.assertIsNotNone(token)
                for name in names:
                    self.assertIn(name, token.variables)
                    owner = tokens.REGISTRY.field_for_var(name)
                    self.assertIsNotNone(owner)
                    self.assertIn(name, owner.variables)
        self.assertEqual(tokens.REGISTRY.field_for_var("--mdp-accent").key, "content.accent_color")
        self.assertEqual(F.label_for_var("--mdp-accent"), "Accent")
        self.assertEqual(F.label_for_var("--mdp-columns"), "Text columns")
        self.assertEqual(F.label_for_var("--mdp-unknown"), "")

    def test_defaults_and_docs_rows_come_from_the_registry(self):
        self.assertEqual(tokens.REGISTRY.default("sheet.paper"), "A4")
        self.assertEqual(tokens.REGISTRY.default("content.table_rules"), "style")
        self.assertEqual(tokens.REGISTRY.default("content.margin_mm"), "")
        self.assertEqual(tokens.REGISTRY.default("output_dir"), "")
        rows = tokens.REGISTRY.docs_rows()
        self.assertEqual(len(rows), len(F.FIELDS))
        self.assertEqual(rows[0]["key"], F.FIELDS[0].key)
        self.assertEqual(rows[0]["default"], F.FIELDS[0].spec_default)
        self.assertIn("variables", rows[0])
        self.assertIn("unit", rows[0])


class ValidationTest(unittest.TestCase):
    def test_validation_accepts_valid_and_empty_values(self):
        self.assertIsNone(tokens.REGISTRY.validate("content.columns", "4"))
        self.assertIsNone(tokens.REGISTRY.validate("content.columns", ""))
        self.assertIsNone(tokens.REGISTRY.validate("content.table_rules", "all"))
        self.assertIsNone(tokens.REGISTRY.validate("content.hyphenate", "true"))
        self.assertIsNone(tokens.REGISTRY.validate("content.accent_color", "1f3a5f"))
        self.assertIsNone(tokens.REGISTRY.validate("content.accent_color", ""))

    def test_validation_rejects_bad_kind_choice_range_and_colour(self):
        self.assertIn("whole number", tokens.REGISTRY.validate("content.columns", "4.5"))
        self.assertIn("whole number", tokens.REGISTRY.validate("content.columns", "abc"))
        self.assertIn("between", tokens.REGISTRY.validate("content.columns", "99"))
        self.assertIn("one of", tokens.REGISTRY.validate("content.table_rules", "sideways"))
        self.assertIn("true or false", tokens.REGISTRY.validate("content.hyphenate", "maybe"))
        self.assertIn("colour", tokens.REGISTRY.validate("content.accent_color", "red; }"))
        self.assertIn("unknown", tokens.REGISTRY.validate("content.no_such_key", "1"))


class ProvenanceTest(unittest.TestCase):
    def _vars(self, job):
        from mdprint.styles import get_style
        style = get_style(job.css.style_id or None)
        return cssbuild.effective_vars(job, style, geometry.resolve(job, style))

    def test_default_preset_and_explicit_are_distinguished(self):
        job = presets.default_job()
        self.assertEqual(provenance.source(job, "content.para_gap_mm"), provenance.DEFAULT)
        self.assertEqual(provenance.source(job, "content.columns"), provenance.PRESET)
        self.assertEqual(job.field_provenance["content.columns"], provenance.PRESET)

        F.set_value(job, "content.columns", "2")
        self.assertEqual(provenance.source(job, "content.columns"), provenance.EXPLICIT)

        F.set_value(job, "content.para_gap_mm", "0.8")
        self.assertEqual(provenance.source(job, "content.para_gap_mm"), provenance.EXPLICIT)
        F.set_value(job, "content.para_gap_mm", "")
        self.assertEqual(provenance.source(job, "content.para_gap_mm"), provenance.DEFAULT)

    def test_explicit_value_equal_to_default_beats_the_spacing_knob(self):
        plain = presets.default_job()
        F.set_value(plain, "content.spacing_preset", "airy")
        self.assertAlmostEqual(float(str(self._vars(plain)["--mdp-para-gap"]).removesuffix("mm")),
                               0.8 * 1.35, places=3)
        self.assertAlmostEqual(float(str(self._vars(plain)["--mdp-block-gap"]).removesuffix("mm")),
                               0.9 * 1.35, places=3)

        explicit = presets.default_job()
        F.set_value(explicit, "content.spacing_preset", "airy")
        F.set_value(explicit, "content.para_gap_mm", "0.8")
        F.set_value(explicit, "content.block_gap_mm", "0.9")
        self.assertEqual(self._vars(explicit)["--mdp-para-gap"], "0.8mm")
        self.assertEqual(self._vars(explicit)["--mdp-block-gap"], "0.9mm")

    def test_provenance_is_not_serialised(self):
        job = presets.default_job()
        F.set_value(job, "content.para_gap_mm", "0.8")
        blob = job.to_dict()
        self.assertNotIn("field_provenance", blob)
        self.assertNotIn("field_provenance", json.loads(job.to_json()))
        loaded = type(job).from_json(job.to_json())
        self.assertEqual(loaded.field_provenance, {})
        self.assertNotIn("field_provenance", repr(job))


if __name__ == "__main__":
    unittest.main()
