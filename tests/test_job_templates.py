"""M01 templates/variants inheritance, merge, three-way diff and provenance timeline."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from mdprint import cli, job_templates, presets, provenance
from mdprint.job_ops import MergeConflict
from mdprint.job_templates import JobTemplate
from mdprint.spec import Job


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


class TemplateCliTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = self.root / "templates.json"
        self._old_store = os.environ.get("MDPRINT_TEMPLATES")
        os.environ["MDPRINT_TEMPLATES"] = str(self.store)

    def tearDown(self):
        if self._old_store is None:
            os.environ.pop("MDPRINT_TEMPLATES", None)
        else:
            os.environ["MDPRINT_TEMPLATES"] = self._old_store
        self.temp.cleanup()

    def run_cli(self, args):
        import contextlib
        import io

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(args)
        return code, out.getvalue(), err.getvalue()

    def test_templates_cli_save_apply_merge_diff_delete(self):
        base = presets.default_job()
        base.content.columns = 2
        base_path = self.root / "base.json"
        base.save(base_path)
        code, out, _ = self.run_cli(["templates", "save", "report", "--job", str(base_path)])
        self.assertEqual(code, 0)
        self.assertIn("Saved template", out)
        left = base.clone()
        left.content.columns = 3
        left_path = self.root / "left.json"
        left.save(left_path)
        right = base.clone()
        right.content.columns = 4
        right.content.toc = True
        right_path = self.root / "right.json"
        right.save(right_path)
        self.assertEqual(self.run_cli(["templates", "save", "report", "--variant", "left",
                                       "--job", str(left_path)])[0], 0)
        self.assertEqual(self.run_cli(["templates", "save", "report", "--variant", "right",
                                       "--job", str(right_path)])[0], 0)
        code, out, _ = self.run_cli(["templates", "list", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"report": ["left", "right"]})
        code, out, _ = self.run_cli(["templates", "show", "report", "--variant", "left", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(Job.from_dict(json.loads(out)).content.columns, 3)
        code, out, _ = self.run_cli(["templates", "diff", "report", "--left", "left",
                                     "--right", "right"])
        self.assertEqual(code, 0)
        report = json.loads(out)
        self.assertIn("content.columns", report["conflicts"])
        code, out, _ = self.run_cli(["templates", "merge", "report", "--left", "left",
                                     "--right", "right", "--new-name", "merged"])
        self.assertEqual(code, 0)
        self.assertIn("Merged", out)
        code, out, _ = self.run_cli(["templates", "apply", "report", "--variant", "merged"])
        self.assertEqual(code, 0)
        merged = Job.from_dict(json.loads(out))
        self.assertTrue(merged.content.toc)
        self.assertEqual(merged.content.columns, 4)
        code, out, _ = self.run_cli(["templates", "apply", "report", "--variant", "merged",
                                     "-o", str(self.root / "applied.json")])
        self.assertEqual(code, 0)
        self.assertTrue((self.root / "applied.json").is_file())
        self.assertEqual(self.run_cli(["templates", "delete", "report"])[0], 0)
        self.assertEqual(self.run_cli(["templates", "list", "--json"])[1].strip(), "{}")
        code, _, err = self.run_cli(["templates", "show", "missing"])
        self.assertEqual(code, 2)
        self.assertIn("Unknown template", err)


if __name__ == "__main__":
    unittest.main()
