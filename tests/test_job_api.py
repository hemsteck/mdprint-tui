"""M01 Job document API: clone/diff/merge/patch, structured validation and schema migrations."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from mdprint import presets
from mdprint.job_migrations import JOB_SCHEMA_VERSION, migrate_job_data
from mdprint.job_ops import Change, JobDiff, MergeConflict
from mdprint.spec import Job


class CloneAndDiffTest(unittest.TestCase):
    def test_clone_is_independent_and_keeps_provenance(self):
        job = presets.default_job()
        job.field_provenance["content.columns"] = "explicit"
        job.css.variables["--mdp-accent"] = "#123456"
        job.block_layouts["para:0"] = {"span": 2}
        copy = job.clone()
        copy.content.columns = 2
        copy.css.variables["--mdp-accent"] = "#000000"
        copy.block_layouts["para:0"]["span"] = 1
        self.assertEqual(job.content.columns, 4)
        self.assertEqual(job.css.variables["--mdp-accent"], "#123456")
        self.assertEqual(job.block_layouts["para:0"]["span"], 2)
        self.assertEqual(copy.field_provenance["content.columns"], "explicit")
        self.assertEqual(job.diff(copy).paths(), ["content.columns", "css.variables.--mdp-accent",
                                                  "block_layouts.para:0.span"])

    def test_diff_is_deterministic_and_skips_runtime_history(self):
        left, right = presets.default_job(), presets.default_job()
        right.setting_sources["content.columns"] = ["changed"]
        right.field_provenance["content.columns"] = "explicit"
        self.assertFalse(left.diff(right))
        right.sheet.orientation = "landscape"
        diff = left.diff(right)
        self.assertEqual(diff.paths(), ["sheet.orientation"])
        self.assertEqual(list(diff)[0], Change("sheet.orientation", "portrait", "landscape"))
        self.assertEqual(diff.to_dict()["changes"][0]["path"], "sheet.orientation")

    def test_dict_add_remove_uses_bracket_quoting_for_dotted_keys(self):
        left, right = Job(), Job()
        left.css.variables["a.b"] = "1"
        right.css.variables["a.b"] = "2"
        right.css.variables["--new"] = "x"
        diff = left.diff(right)
        self.assertEqual(diff.paths(), ["css.variables.--new", 'css.variables["a.b"]'])
        inverse = diff.inverse()
        self.assertEqual(inverse.paths(), ["css.variables.--new", 'css.variables["a.b"]'])
        self.assertFalse(inverse.changes[0].new_present)
        self.assertEqual(inverse.changes[0].old, "x")


class PatchAndMergeTest(unittest.TestCase):
    def test_patch_inverse_round_trips_without_mutating_the_source(self):
        job = presets.default_job()
        changed = job.clone()
        changed.content.columns = 2
        changed.css.variables["--mdp-accent"] = "#112233"
        changed.block_layouts["para:0"] = {"span": 3}
        patch = job.diff(changed)
        patched = job.apply_patch(patch)
        self.assertEqual(patched.to_dict(), changed.to_dict())
        self.assertEqual(job.content.columns, 4)
        restored = patched.apply_patch(patch.inverse())
        self.assertEqual(restored.to_dict(), job.to_dict())
        self.assertEqual(JobDiff.from_dict(patch.to_dict()), patch)

    def test_apply_patch_mapping_and_unknown_path(self):
        job = presets.default_job()
        patched = job.apply_patch({"content.columns": 2, "css.variables.--mdp-accent": "#abcdef"})
        self.assertEqual(patched.content.columns, 2)
        self.assertEqual(patched.css.variables["--mdp-accent"], "#abcdef")
        with self.assertRaises(ValueError):
            job.apply_patch({"content.not_a_field": 1})
        with self.assertRaises(ValueError):
            job.apply_patch({"content.columns": 99})
        self.assertEqual(job.content.columns, 4)

    def test_three_way_merge_applies_disjoint_changes(self):
        base = presets.default_job()
        left = base.clone()
        left.content.columns = 2
        right = base.clone()
        right.css.variables["--mdp-accent"] = "#445566"
        merged = left.merge(right, base=base)
        self.assertEqual(merged.content.columns, 2)
        self.assertEqual(merged.css.variables["--mdp-accent"], "#445566")

    def test_three_way_conflict_policies(self):
        base = presets.default_job()
        left, right = base.clone(), base.clone()
        left.content.columns = 2
        right.content.columns = 3
        self.assertEqual(left.merge(right, base=base, prefer="other").content.columns, 3)
        self.assertEqual(left.merge(right, base=base, prefer="self").content.columns, 2)
        with self.assertRaises(MergeConflict) as caught:
            left.merge(right, base=base, prefer="raise")
        self.assertEqual(caught.exception.paths, ("content.columns",))

    def test_sparse_two_way_merge_applies_non_defaults(self):
        left = presets.default_job()
        other = Job(content=presets.default_job().content.__class__(columns=2))
        merged = left.merge(other)
        self.assertEqual(merged.content.columns, 2)
        self.assertEqual(merged.mode, left.mode)
        with self.assertRaises(ValueError):
            left.merge(other, prefer="bad")


class ValidationFindingsTest(unittest.TestCase):
    def test_structured_findings_and_warning_strings_agree(self):
        job = presets.default_job()
        job.mode = "zine"
        job.sheet.duplex = True
        job.sheet.bleed_mm = 20
        issues = job.validate_findings()
        codes = {issue.code: issue for issue in issues}
        self.assertIn("sheet.bleed_mm.range", codes)
        self.assertEqual(codes["sheet.bleed_mm.range"].severity, "error")
        self.assertEqual(codes["sheet.bleed_mm.range"].key, "sheet.bleed_mm")
        self.assertTrue(codes["sheet.bleed_mm.range"].hint)
        self.assertIn("mode.zine_duplex", codes)
        self.assertEqual(codes["mode.zine_duplex"].severity, "warning")
        with self.assertRaises(ValueError) as caught:
            job.validate()
        self.assertIn("bleed must be between", str(caught.exception))

    def test_validate_warning_messages_are_unchanged(self):
        job = presets.default_job()
        job.sheet.guides = "fold+cut"
        warnings = job.validate()
        self.assertIn("cut guides make sense for folded sheet modes", warnings)
        self.assertEqual([issue.message for issue in job.validate_findings()
                          if issue.severity == "warning"], warnings)
        zine = presets.default_job()
        zine.mode = "zine"
        zine.sheet.duplex = True
        self.assertIn("zine prints single-sided; duplex ignored", zine.validate())


class SchemaMigrationTest(unittest.TestCase):
    def test_current_round_trip_is_lossless(self):
        job = presets.default_job()
        again = Job.from_dict(job.to_dict())
        self.assertEqual(again.to_dict(), job.to_dict())
        self.assertEqual(again.schema_version, JOB_SCHEMA_VERSION)
        self.assertEqual(again.migration_report["changes"], [])

    def test_legacy_document_migrates_with_report(self):
        old = {"mode": "pocketmod", "sheet": {"orientation": "portrait"},
               "content": {"columns": 4}}
        job = Job.from_dict(old)
        report = job.migration_report
        self.assertEqual(report["to"], JOB_SCHEMA_VERSION)
        self.assertEqual(report["from"], 0)
        self.assertIn({"path": "mode", "old": "pocketmod", "new": "zine"}, report["changes"])
        self.assertEqual(job.mode, "zine")
        self.assertEqual(job.schema_version, JOB_SCHEMA_VERSION)
        self.assertIn("pocketmod", " ".join(job.validate()))

    def test_future_schema_version_is_rejected(self):
        with self.assertRaises(ValueError):
            Job.from_dict({"schema_version": JOB_SCHEMA_VERSION + 1})
        with self.assertRaises(ValueError):
            migrate_job_data({"schema_version": -1})

    def test_load_writes_one_time_backup_for_migrated_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy.json"
            legacy = {"mode": "pocketmod", "sheet": {"orientation": "portrait"}}
            path.write_text(json.dumps(legacy), encoding="utf-8")
            job = Job.load(path)
            backup = Path(job.migration_backup)
            self.assertTrue(backup.is_file())
            self.assertEqual(json.loads(backup.read_text(encoding="utf-8")), legacy)
            self.assertEqual(job.mode, "zine")
            # A current job saves with a schema version and loads without a new backup.
            current = Path(tmp) / "current.json"
            job.save(current)
            loaded = Job.load(current)
            self.assertEqual(loaded.migration_backup, "")
            self.assertEqual(loaded.schema_version, JOB_SCHEMA_VERSION)


if __name__ == "__main__":
    unittest.main()
