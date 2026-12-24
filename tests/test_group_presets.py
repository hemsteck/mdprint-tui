"""Style-system Idea 3: variable-group presets (varsets)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mdprint import fields as F
from mdprint import preset_scope, presets
from mdprint.presets import GROUP_ATTR, KIND_ATTR
from mdprint.spec import Job


class VariableGroupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = mock.patch.dict("os.environ", {
            "MDPRINT_PRESETS": str(Path(self.tmp.name) / "presets.json"),
            "MDPRINT_LOCKS": str(Path(self.tmp.name) / "locks.json"),
        })
        env.start()
        self.addCleanup(env.stop)

    def test_five_groups_have_disjoint_sparse_variable_sets(self):
        self.assertEqual(list(preset_scope.VARIABLE_GROUPS),
                         ["ink", "type", "rhythm", "tables", "code"])
        self.assertEqual([preset_scope.group_label(name) for name in preset_scope.VARIABLE_GROUPS],
                         ["Ink & paper", "Type", "Rhythm", "Tables", "Code"])
        sets = {name: set(preset_scope.group_keys(name))
                for name in preset_scope.VARIABLE_GROUPS}
        self.assertIn("--mdp-accent", sets["ink"])
        self.assertIn("--mdp-ink-2", sets["ink"])
        self.assertIn("--mdp-body-size", sets["type"])
        self.assertIn("--mdp-para-gap", sets["rhythm"])
        self.assertIn("--mdp-cell-pad", sets["tables"])
        self.assertIn("--mdp-code-bg", sets["code"])
        self.assertTrue(all(sets[name] for name in sets))
        for first in sets:
            for second in sets:
                if first < second:
                    self.assertFalse(sets[first] & sets[second], (first, second))
        with self.assertRaises(ValueError):
            preset_scope.group_keys("missing")

    def test_project_group_is_sparse_css_map_and_format_stays_disjoint(self):
        job = presets.default_job()
        job.content.cell_pad_mm = 2.5
        presets.save_preset("Tables: airy", job, "css", group="tables")
        preset = presets.get_preset("Tables: airy")
        self.assertEqual(presets.kind_of(job=preset), "css")
        self.assertEqual(getattr(preset, GROUP_ATTR), "tables")
        self.assertEqual(set(preset.css.variables), preset_scope.group_keys("tables"))
        self.assertIn("Tables: airy", presets.all_presets("css"))
        self.assertNotIn("Tables: airy", presets.all_presets("format"))
        blob = presets.as_blob(preset, "css")
        self.assertEqual(blob["kind"], "css")
        self.assertEqual(blob["group"], "tables")
        self.assertEqual(set(blob["css"]["variables"]), preset_scope.group_keys("tables"))
        project = preset_scope.project(job, "css", group="tables")
        self.assertEqual(set(project["css"]["variables"]), preset_scope.group_keys("tables"))
        with self.assertRaises(ValueError):
            preset_scope.project(job, "format", group="tables")

    def test_apply_changes_only_group_variables_and_respects_explicit_and_pins(self):
        job = presets.default_job()
        job.content.cell_pad_mm = 2.5
        presets.save_preset("Tables: airy", job, "css", group="tables")
        preset = presets.get_preset("Tables: airy")
        target = presets.default_job()
        updated, changes = preset_scope.compose(target, preset, "css")
        self.assertTrue(changes)
        allowed = preset_scope.group_keys("tables")
        for name, value in updated.css.variables.items():
            self.assertIn(name, allowed)
        self.assertEqual(updated.css.variables["--mdp-cell-pad"], "2.5mm")
        self.assertEqual(target.css.variables, {})
        self.assertEqual(updated.content.columns, target.content.columns)
        self.assertEqual(updated.css.extra_css, "")

        explicit = presets.default_job()
        F.set_value(explicit, "content.cell_pad_mm", "7")
        kept, _changes = preset_scope.compose(explicit, preset, "css")
        self.assertNotIn("--mdp-cell-pad", kept.css.variables)
        self.assertEqual(kept.content.cell_pad_mm, 7.0)

        trace = []
        pinned_target = presets.default_job()
        pinned, changes = preset_scope.compose(
            pinned_target, preset, "css", locks={"content.cell_pad_mm"}, trace=trace)
        self.assertNotIn("--mdp-cell-pad", pinned.css.variables)
        self.assertTrue(any(change.key == "css.var.mdp-cell-pad" and change.pinned
                            for change in trace))
        self.assertTrue(all("--mdp-cell-pad" not in change.key for change in changes))

    def test_group_store_round_trip_and_scope_errors(self):
        job = presets.default_job()
        job.content.body_size_pt = 11.5
        presets.save_preset("Type: roomy", job, "css", group="type")
        presets.save_preset("Ink: warm", job, "css", group="ink")
        self.assertEqual(presets.get_preset("Type: roomy").css.variables["--mdp-body-size"], "11.5pt")
        self.assertEqual(getattr(presets.get_preset("Ink: warm"), GROUP_ATTR), "ink")
        with self.assertRaises(ValueError):
            presets.save_preset("Type: roomy", job, "css", group="ink")
        with self.assertRaises(ValueError):
            presets.save_preset("Bad scope", job, "format", group="tables")
        with self.assertRaises(ValueError):
            presets.save_preset("Mixed", job, "css", module="tables", group="tables")
        payload = {"css": {"variables": {"--mdp-body-size": "12pt"}}, "kind": "css",
                   "group": "tables"}
        with self.assertRaises(ValueError):
            presets._decode(payload)

    def test_export_import_round_trip_keeps_group(self):
        job = presets.default_job()
        job.content.cell_pad_mm = 2.0
        presets.save_preset("Tables: airy", job, "css", group="tables")
        path = Path(self.tmp.name) / "export.json"
        presets.export_presets(path, ["Tables: airy"])
        presets.delete_preset("Tables: airy")
        self.assertNotIn("Tables: airy", presets.all_presets())
        presets.import_presets(path)
        restored = presets.get_preset("Tables: airy")
        self.assertEqual(presets.kind_of(job=restored), "css")
        self.assertEqual(getattr(restored, GROUP_ATTR), "tables")
        self.assertEqual(set(restored.css.variables), preset_scope.group_keys("tables"))
        self.assertEqual(restored.css.variables["--mdp-cell-pad"], "2mm")


if __name__ == "__main__":
    unittest.main()
