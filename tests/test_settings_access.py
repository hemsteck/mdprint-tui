"""Typed M01 settings accessor and structured per-setting validation."""
from __future__ import annotations

import unittest

from mdprint import presets
from mdprint.session import Session
from mdprint.settings_access import SettingValueError, typed_value, validate_setting
from mdprint.spec import Job


class TypedAccessTest(unittest.TestCase):
    def setUp(self):
        self.job = presets.default_job()
        self.settings = self.job.settings()

    def test_typed_getters_and_setters(self):
        self.assertEqual(self.settings.get_int("content.columns"), 4)
        self.assertAlmostEqual(self.settings.get_float("content.body_size_pt"), 7.5)
        self.assertFalse(self.settings.get_bool("content.toc"))
        self.assertEqual(self.settings.get_str("content.spacing_preset"), "style")
        self.assertEqual(self.settings.set_int("content.columns", 2), 2)
        self.assertEqual(self.job.content.columns, 2)
        self.assertEqual(self.settings.set_float("content.body_size_pt", 8.25), 8.25)
        self.assertEqual(self.job.content.body_size_pt, 8.25)
        self.assertTrue(self.settings.set_bool("content.toc", True))
        self.assertTrue(self.job.content.toc)
        self.assertEqual(self.settings.set_str("content.spacing_preset", "airy"), "airy")
        self.assertEqual(self.job.content.spacing_preset, "airy")
        self.assertEqual(typed_value(self.job, "content.columns"), 2)

    def test_units_are_parsed_before_writing(self):
        self.assertEqual(self.settings.set("content.para_gap_mm", "3mm"), 3.0)
        self.assertEqual(self.job.content.para_gap_mm, 3.0)
        self.assertEqual(self.settings.set("content.body_size_pt", "9.5pt"), 9.5)
        self.assertEqual(self.job.content.body_size_pt, 9.5)

    def test_virtual_keys_keep_their_handlers(self):
        self.settings.set("content.margins_explicit", "8mm,6mm,8mm,6mm")
        self.assertEqual(self.job.content.margins_mm, [8, 6, 8, 6])
        self.settings.set("content.margin_mm", "10mm")
        self.assertEqual(self.job.content.margins_mm, [10, 10, 10, 10])
        self.settings.set("content.scale_mode", "none")
        self.assertFalse(self.job.content.auto_scale)
        self.settings.set("css.var.mdp-accent-2", "#ff0000")
        self.assertEqual(self.job.css.variables["--mdp-accent-2"], "#ff0000")
        self.assertEqual(typed_value(self.job, "css.var.mdp-accent-2"), "#ff0000")

    def test_preview_pages_use_the_session(self):
        session = Session()
        job = presets.default_job()
        settings = job.settings(session)
        self.assertEqual(settings.set_int("sheet.pages_per_sheet_preview", 12), 12)
        self.assertEqual(session.preview_pages, 12)
        self.assertEqual(settings.get_int("sheet.pages_per_sheet_preview"), 12)
        self.assertEqual(job.__dict__.get("_preview_pages"), None)

    def test_provenance_and_timeline(self):
        fresh = self.job.settings()
        self.assertEqual(fresh.source("content.columns"), "preset")
        self.assertEqual(Job().settings().source("content.columns"), "default")
        self.settings.set_int("content.columns", 2)
        self.assertEqual(self.settings.source("content.columns"), "explicit")
        self.job.setting_sources["content.columns"] = ["preset a4-4column", "explicit edit"]
        timeline = self.settings.provenance_timeline()
        self.assertEqual(timeline["content.columns"], ["preset a4-4column", "explicit edit"])
        timeline["content.columns"].append("mutated copy")
        self.assertEqual(len(self.job.setting_sources["content.columns"]), 2)


class SettingValidationTest(unittest.TestCase):
    def setUp(self):
        self.job = presets.default_job()
        self.settings = self.job.settings()

    def test_valid_values_produce_no_issues(self):
        self.assertEqual(validate_setting("content.columns", "3"), [])
        self.assertEqual(self.settings.validate("content.body_size_pt", "9.5pt"), [])
        self.assertEqual(validate_setting("content.spacing_preset", "airy"), [])

    def test_invalid_values_have_code_key_and_hint(self):
        issues = self.settings.validate("content.columns", "2.5")
        self.assertEqual(len(issues), 1)
        issue = issues[0]
        self.assertEqual(issue.code, "setting.invalid")
        self.assertEqual(issue.severity, "error")
        self.assertEqual(issue.key, "content.columns")
        self.assertTrue(issue.message)
        self.assertTrue(issue.hint)
        self.assertFalse(self.job.content.columns == 2)
        with self.assertRaises(SettingValueError) as caught:
            self.settings.set("content.columns", "99")
        self.assertEqual(caught.exception.issue.code, "setting.invalid")
        self.assertEqual(caught.exception.issue.key, "content.columns")
        self.assertEqual(self.job.content.columns, 4)

    def test_unknown_key_is_reported_not_written(self):
        issues = validate_setting("content.not_a_setting", "1")
        self.assertEqual(issues[0].code, "setting.unknown")
        with self.assertRaises(SettingValueError) as caught:
            self.settings.set("content.not_a_setting", "1")
        self.assertEqual(caught.exception.issue.code, "setting.unknown")


if __name__ == "__main__":
    unittest.main()
