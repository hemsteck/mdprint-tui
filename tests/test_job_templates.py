"""M01 templates/variants inheritance, merge, three-way diff and provenance timeline."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from mdprint import job_templates, presets, provenance
from mdprint.job_ops import MergeConflict
from mdprint.job_templates import JobTemplate


class TemplateVariantTest(unittest.TestCase):
    def setUp(self):
        self.base = presets.default_job()
        self.template = JobTemplate("report", self.base)

    def test_variant_inheritance_resolves_parent_chain(self):
        compact = self.base.clone()
        compact.content.columns = 2
        self.template.set_variant("compact", compact)
        dark = compact.clone()
        dark.content.toc = True
        dark.css.variables["--mdp-accent"] = "#112233"
        self.template.set_variant("compact-dark", dark, based_on="compact")
        resolved = self.template.resolve("compact-dark")
        self.assertEqual(resolved.content.columns, 2)
        self.assertTrue(resolved.content.toc)
        self.assertEqual(resolved.css.variables["--mdp-accent"], "#112233")
        self.assertEqual(self.template.variant_names(), ["compact", "compact-dark"])

    def test_cycle_and_missing_variant_errors(self):
        self.template.variants["a"] = {"based_on": "b", "changes": {"changes": []}}
        self.template.variants["b"] = {"based_on": "a", "changes": {"changes": []}}
        with self.assertRaises(ValueError):
            self.template.resolve("a")
        with self.assertRaises(KeyError):
            self.template.resolve("missing")

    def test_remove_variant_refuses_orphaning_dependants(self):
        compact = self.base.clone()
        compact.content.columns = 2
        self.template.set_variant("compact", compact)
        self.template.set_variant("child", compact, based_on="compact")
        with self.assertRaises(ValueError):
            self.template.remove_variant("compact")
        self.template.remove_variant("child")
        self.template.remove_variant("compact")
        self.assertEqual(self.template.variants, {})

    def test_merge_variants_three_way_and_conflicts(self):
        left = self.base.clone()
        left.content.columns = 2
        right = self.base.clone()
        right.content.toc = True
        self.template.set_variant("left", left)
        self.template.set_variant("right", right)
        merged = self.template.merge_variants("", "left", "right", name="merged")
        self.assertEqual(merged.content.columns, 2)
        self.assertTrue(merged.content.toc)
        self.assertEqual(self.template.resolve("merged").content.columns, 2)
        conflict_right = self.base.clone()
        conflict_right.content.columns = 3
        self.template.set_variant("conflict", conflict_right)
        with self.assertRaises(MergeConflict):
            self.template.merge_variants("", "left", "conflict", name="bad", prefer="raise")
        chosen = self.template.merge_variants("", "left", "conflict", name="chosen")
        self.assertEqual(chosen.content.columns, 3)
        kept = self.template.merge_variants("", "left", "conflict", name="kept", prefer="self")
        self.assertEqual(kept.content.columns, 2)

    def test_three_way_diff_reports_paths_and_conflicts(self):
        left = self.base.clone()
        left.content.columns = 2
        right = self.base.clone()
        right.content.columns = 3
        right.content.toc = True
        self.template.set_variant("left", left)
        self.template.set_variant("right", right)
        report = self.template.three_way_diff("left", "right")
        self.assertEqual(report["left_changes"], ["content.columns"])
        self.assertEqual(report["right_changes"], ["content.columns", "content.toc"])
        self.assertEqual(report["conflicts"], ["content.columns"])
        self.assertIn("changes", report["diff"])


class TemplateStoreTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "templates.json"
        self._old = os.environ.get("MDPRINT_TEMPLATES")
        os.environ["MDPRINT_TEMPLATES"] = str(self.path)

    def tearDown(self):
        if self._old is None:
            os.environ.pop("MDPRINT_TEMPLATES", None)
        else:
            os.environ["MDPRINT_TEMPLATES"] = self._old
        self.temp.cleanup()

    def test_save_load_round_trip_and_delete(self):
        job = presets.default_job()
        template = JobTemplate("myreport", job)
        variant_job = job.clone()
        variant_job.content.columns = 2
        template.set_variant("compact", variant_job)
        job_templates.save_template(template)
        self.assertEqual(job_templates.list_templates(), ["myreport"])
        loaded = job_templates.get_template("myreport")
        self.assertEqual(loaded.job.to_dict(), job.to_dict())
        self.assertEqual(loaded.resolve("compact").content.columns, 2)
        applied = job_templates.apply_template("myreport", "compact")
        self.assertEqual(applied.content.columns, 2)
        job_templates.delete_template("myreport")
        self.assertEqual(job_templates.list_templates(), [])
        with self.assertRaises(KeyError):
            job_templates.get_template("myreport")


class ProvenanceTimelineTest(unittest.TestCase):
    def test_timeline_combines_history_and_current_origin(self):
        job = presets.default_job()
        provenance.record_event(job, "content.columns", "preset a4-4column")
        provenance.mark(job, "content.columns", provenance.EXPLICIT)
        timeline = provenance.timeline(job, "content.columns")
        self.assertEqual(timeline["content.columns"][0],
                         {"kind": "history", "source": "preset a4-4column"})
        self.assertEqual(timeline["content.columns"][-1],
                         {"kind": "current", "source": provenance.EXPLICIT})
        self.assertIn("content.columns", provenance.timeline(job))

    def test_history_is_bounded(self):
        job = presets.default_job()
        for index in range(40):
            provenance.record_event(job, "content.columns", f"edit {index}")
        history = job.setting_sources["content.columns"]
        self.assertEqual(len(history), provenance.MAX_TIMELINE_ENTRIES)
        self.assertEqual(history[0], "edit 8")
        self.assertEqual(history[-1], "edit 39")


if __name__ == "__main__":
    unittest.main()
