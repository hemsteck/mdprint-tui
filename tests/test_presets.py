"""Preset store tests: full-value apply, create/update/delete/rename, import/export.

The user preset file is redirected with MDPRINT_PRESETS so no test touches the
real ``%LOCALAPPDATA%/mdprint/presets.json``.
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from mdprint import presets
from mdprint.spec import Job


class PresetStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.environ.get("MDPRINT_PRESETS")
        os.environ["MDPRINT_PRESETS"] = str(Path(self._tmp.name) / "presets.json")

    def tearDown(self):
        if self._old is None:
            os.environ.pop("MDPRINT_PRESETS", None)
        else:
            os.environ["MDPRINT_PRESETS"] = self._old
        self._tmp.cleanup()

    # ------------------------------------------------------------------ defaults
    def test_default_job_is_a4_four_columns(self):
        """A fresh session is DIN A4 with four text columns, single-sided."""
        job = presets.default_job()
        self.assertEqual(job.mode, "pages")
        self.assertEqual(job.sheet.paper, "A4")
        self.assertEqual(job.sheet.pages_per_sheet, 1)
        self.assertFalse(job.sheet.duplex, "single-sided by default")
        self.assertEqual(job.content.columns, 4, "four columns by default")
        from mdprint import geometry
        from mdprint.styles import get_style
        geom = geometry.resolve(job, get_style(None))
        self.assertEqual(geom.page_w_mm, 210.0)
        self.assertEqual(geom.page_h_mm, 297.0)
        self.assertFalse(geom.duplex)

    def test_default_job_is_the_default_output_plus_default_format(self):
        from mdprint.spec import DEFAULT_FORMAT_PRESET, DEFAULT_OUTPUT_PRESET
        base = presets.get_preset(DEFAULT_OUTPUT_PRESET)
        look = presets.get_preset(DEFAULT_FORMAT_PRESET)
        combined = presets.apply_to_job(base, look, kind="format")
        job = presets.default_job()
        self.assertEqual(job.mode, combined.mode)
        self.assertEqual(job.sheet.paper, combined.sheet.paper)
        self.assertEqual(job.content.columns, combined.content.columns)
        self.assertEqual(job.content.body_size_pt, combined.content.body_size_pt)

    def test_builtin_presets_available(self):
        store = presets.all_presets()
        for name in ("a4-1sheet", "a7-booklet-a4", "zine-a4",
                     "pocketfold-a4", "nup-4-handout"):
            self.assertIn(name, store)
            self.assertTrue(presets.is_builtin(name))
        # the legacy German name still resolves through the alias mechanism
        self.assertEqual(presets.get_preset("a4-1seite").sheet.paper, "A4")

    # ------------------------------------------------------------------ kinds
    def test_built_in_presets_declare_their_kind(self):
        from mdprint.spec import PRESET_KIND, PRESET_KINDS
        for name, kind in PRESET_KIND.items():
            self.assertIn(kind, PRESET_KINDS, name)
        # the print set-ups are output, the column presets are looks
        for name in ("a7-booklet-a4", "zine-a4", "pocketfold-a4", "nup-4-handout"):
            self.assertEqual(PRESET_KIND[name], "output")
        for name in ("a4-2column", "a4-3column"):
            self.assertEqual(PRESET_KIND[name], "format")

    def test_kind_lists_are_disjoint_for_builtins(self):
        output = set(presets.all_presets("output"))
        fmt = set(presets.all_presets("format"))
        self.assertIn("a7-booklet-a4", output)
        self.assertNotIn("a7-booklet-a4", fmt)
        self.assertIn("a4-3column", fmt)
        self.assertNotIn("a4-3column", output)

    def test_module_round_trip_keeps_pins_and_other_scopes(self):
        source = Job()
        source.content.table_scale = 0.82
        source.content.table_banding = "accent"
        source.content.body_size_pt = 13
        source.css.extra_css = "p { color: red }"
        source.sheet.paper = "A3"
        presets.save_preset("Tuned tables", source, "format", module="tables")
        archive = presets.export_presets(Path(self._tmp.name) / "export.json")
        self.assertTrue(presets.delete_preset("Tuned tables"))
        self.assertEqual(presets.import_presets(archive), ["Tuned tables"])
        recipe = presets.get_preset("Tuned tables")
        self.assertEqual(presets.style_module(recipe), "tables")
        self.assertNotIn("Tuned tables", presets.all_presets("format"))
        self.assertEqual(set(presets.as_blob(recipe)), {"kind", "module", "content"})

        base = presets.default_job()
        base.content.code_wrap = False
        applied, changes = presets.compose_module(base, recipe, locks={"content.table_banding"})
        self.assertEqual(applied.content.table_scale, 0.82)
        self.assertEqual(applied.content.table_banding, base.content.table_banding)
        self.assertTrue(next(change for change in changes if change.key == "content.table_banding").pinned)
        self.assertEqual(applied.sheet, base.sheet)
        self.assertEqual(applied.css, base.css)
        self.assertEqual(applied.content.body_size_pt, base.content.body_size_pt)
        self.assertFalse(applied.content.code_wrap)
        with self.assertRaisesRegex(ValueError, "style module"):
            presets.apply_to_job(base, recipe)

    def test_modules_apply_in_order_and_keep_sparse_values(self):
        base = presets.default_job()
        base.content.table_banding = "accent"
        base.content.code_wrap = False
        applied = presets.selected(base, "a7-booklet-a4", "a4-3column",
                                   ("Compact tables", "Ruled tables", "Wrapped code"))
        self.assertEqual(applied.mode, "booklet")
        self.assertEqual(applied.content.columns, 3)
        self.assertEqual(applied.content.table_scale, 0.9)
        self.assertEqual(applied.content.table_banding, "shade")
        self.assertEqual(applied.content.cell_pad_mm, 0.4)
        self.assertTrue(applied.content.code_wrap)
        with self.assertRaisesRegex(ValueError, "another preset scope"):
            presets.save_preset("Ruled tables", base, "format", module="code")

    def test_an_output_preset_leaves_the_look_alone(self):
        job = presets.default_job()                     # A4, 4 columns
        job.css.style_id = "13-zine-punk"
        job.content.leading = 1.42
        merged = presets.apply_to_job(job, presets.get_preset("a7-booklet-a4"))
        self.assertEqual(merged.mode, "booklet")
        self.assertEqual(merged.sheet.pages_per_sheet, 16)
        self.assertEqual(merged.content.columns, 4, "the look must survive")
        self.assertEqual(merged.content.leading, 1.42)
        self.assertEqual(merged.css.style_id, "13-zine-punk")

    def test_a_format_preset_leaves_the_print_setup_alone(self):
        job = presets.apply_to_job(presets.default_job(),
                                   presets.get_preset("a7-booklet-a4"))
        merged = presets.apply_to_job(job, presets.get_preset("a4-3column"))
        self.assertEqual(merged.mode, "booklet", "the set-up must survive")
        self.assertEqual(merged.sheet.pages_per_sheet, 16)
        self.assertEqual(merged.content.columns, 3)
        self.assertEqual(merged.content.body_size_pt, 6.0)

    def test_store_blob_carries_only_its_kind(self):
        job = presets.default_job()
        presets.save_preset("look", job, kind="format")
        presets.save_preset("setup", job, kind="output")
        blob = json.loads(Path(os.environ["MDPRINT_PRESETS"]).read_text(encoding="utf-8"))
        look, setup = blob["presets"]["look"], blob["presets"]["setup"]
        self.assertEqual(look["kind"], "format")
        self.assertEqual(setup["kind"], "output")
        self.assertIn("content", look)
        self.assertNotIn("paper", look["sheet"])
        self.assertIn("running_head", look["sheet"])
        self.assertIn("sheet", setup)
        self.assertNotIn("content", setup, "a set-up must not pin the columns")
        self.assertEqual(presets.kind_of(job=presets.get_preset("look")), "format")
        self.assertIn("look", presets.all_presets("format"))
        self.assertIn("setup", presets.all_presets("output"))

    def test_legacy_preset_requires_a_kind(self):
        legacy = {"mode": "nup", "sheet": {"paper": "A5"}, "content": {"columns": 5}}
        self.assertEqual(presets.kind_of(legacy, "old"), "both")
        with self.assertRaises(ValueError):
            presets.apply_to_job(presets.default_job(), Job.from_dict(legacy))
        merged = presets.apply_to_job(presets.default_job(), Job.from_dict(legacy), "output")
        self.assertEqual(merged.content.columns, 4)
        merged = presets.apply_to_job(merged, Job.from_dict(legacy), "format")
        self.assertEqual(merged.mode, "nup")
        self.assertEqual(merged.sheet.paper, "A5")
        self.assertEqual(merged.content.columns, 5)

        path = presets.store_path()
        path.write_text(json.dumps({"presets": {"old": legacy}}), encoding="utf-8")
        presets.rename_preset("old", "renamed")
        stored = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(stored["presets"]["renamed"], legacy)
        for kind in ("format", "output"):
            projected = presets.all_presets(kind)["renamed"]
            self.assertEqual(presets.identity("renamed", projected), presets.legacy_identity("old"))

    def test_pocketmod_preset_is_gone(self):
        # the PocketMod is the zine preset; a stale preset name must not resolve
        self.assertNotIn("pocketmod-a4", presets.all_presets())
        with self.assertRaises(KeyError):
            presets.get_preset("pocketmod-a4")

    # ------------------------------------------------------------------ capture/apply
    def test_apply_loads_every_value(self):
        job = presets.default_job()
        job.inputs = ["C:/tmp/a.md"]
        job.output_dir = "C:/tmp/out"
        job.open_after = True
        target = Job.from_dict(presets.get_preset("a7-booklet-a4").to_dict())
        target.content.columns = 2
        target.content.body_size_pt = 7.5
        target.content.leading = 1.15
        target.content.variables = {"--mdp-page-tint": "#ffeecc"}
        target.css.extra_css = "h1 { color: red; }"
        target.css.style_id = "13-zine-punk"
        target.sheet.page_numbers = "off"
        target.renderer = "edge"

        merged = presets.apply_to_job(job, target, "output")
        merged = presets.apply_to_job(merged, target, "format")
        self.assertEqual(merged.mode, "booklet")
        self.assertEqual(merged.content.columns, 2)
        self.assertEqual(merged.content.body_size_pt, 7.5)
        self.assertEqual(merged.content.leading, 1.15)
        self.assertEqual(merged.content.variables["--mdp-page-tint"], "#ffeecc")
        self.assertEqual(merged.css.extra_css, "h1 { color: red; }")
        self.assertEqual(merged.css.style_id, "13-zine-punk")
        self.assertEqual(merged.sheet.page_numbers, "off")
        self.assertEqual(merged.renderer, job.renderer)
        # session values survive
        self.assertEqual(merged.inputs, ["C:/tmp/a.md"])
        self.assertEqual(merged.output_dir, "C:/tmp/out")
        self.assertTrue(merged.open_after)

    def test_capture_drops_session_fields(self):
        job = presets.default_job()
        job.inputs = ["x.md"]
        job.output_dir = "out"
        captured = presets.capture(job)
        self.assertEqual(captured.inputs, [])
        self.assertEqual(captured.output_dir, "")
        self.assertEqual(captured.mode, "pages")

    # ------------------------------------------------------------------ CRUD
    def test_save_update_delete_roundtrip(self):
        job = presets.default_job()
        job.content.columns = 3
        path = presets.save_preset("meine-3-spalten", job, "format")
        self.assertTrue(Path(path).is_file())
        self.assertIn("meine-3-spalten", presets.all_presets())
        self.assertFalse(presets.is_builtin("meine-3-spalten"))

        # update: change a value and write it back
        job2 = presets.get_preset("meine-3-spalten")
        self.assertEqual(job2.content.columns, 3)
        job2.content.columns = 1
        job2.sheet.paper = "A5"
        presets.save_preset("meine-3-spalten", job2)
        reloaded = presets.get_preset("meine-3-spalten")
        self.assertEqual(reloaded.content.columns, 1)
        self.assertEqual(reloaded.sheet.paper, "A4")

        self.assertTrue(presets.delete_preset("meine-3-spalten"))
        self.assertNotIn("meine-3-spalten", presets.all_presets())
        self.assertFalse(presets.delete_preset("meine-3-spalten"))

    def test_user_preset_can_shadow_a_builtin(self):
        job = presets.default_job()
        job.sheet.paper = "A3"
        job.content.columns = 5
        presets.save_preset("a4-1sheet", job, "output")        # same name as a built-in
        self.assertEqual(presets.get_preset("a4-1sheet").sheet.paper, "A3")
        self.assertEqual(presets.get_preset("a4-1sheet").content.columns, 0)
        # deleting the shadow restores the built-in definition
        presets.delete_preset("a4-1sheet")
        self.assertEqual(presets.get_preset("a4-1sheet").content.columns, 0)
        self.assertEqual(presets.get_preset("a4-1sheet").sheet.paper, "A4")

    def test_builtin_cannot_be_deleted(self):
        self.assertFalse(presets.delete_preset("zine-a4"))
        self.assertIn("zine-a4", presets.all_presets())

    def test_rename(self):
        job = presets.default_job()
        presets.save_preset("alt", job, "format")
        original = presets.identity("alt", presets.get_preset("alt"))
        presets.rename_preset("alt", "neu")
        names = presets.all_presets()
        self.assertIn("neu", names)
        self.assertNotIn("alt", names)
        self.assertEqual(presets.identity("neu", presets.all_presets("format")["neu"]), original)
        presets.save_preset("alt", job, "format")
        self.assertNotEqual(presets.identity("alt", presets.get_preset("alt")), original)
        with self.assertRaises(KeyError):
            presets.rename_preset("gibtsnicht", "egal")

    def test_empty_name_rejected(self):
        with self.assertRaises(ValueError):
            presets.save_preset("   ", presets.default_job())

    # ------------------------------------------------------------------ import/export
    def test_export_import_roundtrip(self):
        job = presets.default_job()
        job.content.columns = 4
        job.css.style_id = "05-journal-serif"
        presets.save_preset("vier-spalten", job, "format")
        target = Path(self._tmp.name) / "share.json"
        presets.export_presets(target)
        blob = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(blob["version"], presets.STORE_VERSION)
        self.assertIn("vier-spalten", blob["presets"])
        self.assertNotIn("inputs", blob["presets"]["vier-spalten"])
        self.assertNotIn("preset_ids", blob)

        presets.delete_preset("vier-spalten")
        touched = presets.import_presets(target)
        self.assertEqual(touched, ["vier-spalten"])
        back = presets.get_preset("vier-spalten")
        self.assertEqual(back.content.columns, 4)
        self.assertEqual(back.css.style_id, "05-journal-serif")

    def test_import_keep_does_not_overwrite(self):
        job = presets.default_job()
        job.content.columns = 2
        presets.save_preset("p", job, "format")
        original = presets.identity("p", presets.get_preset("p"))
        other = presets.default_job()
        other.content.columns = 7
        share = Path(self._tmp.name) / "other.json"
        presets.export_presets(share, names=[])
        share.write_text(json.dumps({"version": 1, "presets": {
            "p": presets.capture(other).to_dict()}}), encoding="utf-8")
        self.assertEqual(presets.import_presets(share, overwrite=False), [])
        self.assertEqual(presets.get_preset("p").content.columns, 2)
        self.assertEqual(presets.import_presets(share, overwrite=True), ["p"])
        self.assertEqual(presets.get_preset("p").content.columns, 7)
        self.assertEqual(presets.kind_of(job=presets.get_preset("p")), "format")
        self.assertEqual(presets.identity("p", presets.get_preset("p")), original)

    def test_corrupt_store_is_ignored(self):
        Path(os.environ["MDPRINT_PRESETS"]).write_text("{ not json", encoding="utf-8")
        self.assertEqual(presets.user_presets(), {})
        self.assertIn("a7-booklet-a4", presets.all_presets())

    def test_import_review_validates_the_whole_batch_against_the_current_store(self):
        source = Path(self._tmp.name) / "import.json"
        source.write_text(json.dumps({"presets": {
            "Existing": {"kind": "format", "content": {"columns": 5}},
            "Fresh": {"kind": "format", "module": "tables", "content": {"table_rules": "all"}},
            "Malformed": "invalid",
        }}), encoding="utf-8")
        job = presets.default_job()
        presets.save_preset("Existing", job, "output")
        review = presets.review_import(source)
        self.assertEqual([name for name, _ in review.rejected], ["Malformed"])
        self.assertIn("another preset scope", review.conflict("Existing"))
        with self.assertRaisesRegex(ValueError, "another preset scope"):
            presets.apply_import(review, {"Existing": "Existing", "Fresh": "Fresh"})
        with self.assertRaisesRegex(ValueError, "More than one preset"):
            presets.apply_import(review, {"Existing": "Fresh", "Fresh": "Fresh"})
        self.assertNotIn("Fresh", presets.all_presets())

        presets.save_preset("Copy", job, "format")
        with self.assertRaisesRegex(ValueError, "changed"):
            presets.apply_import(review, {"Existing": "Copy", "Fresh": "Fresh"})
        self.assertNotIn("Fresh", presets.all_presets())
        self.assertEqual(presets.apply_import(review, {"Existing": "New style", "Fresh": "Fresh"}),
                         ["Fresh", "New style"])
        self.assertEqual(presets.kind_of(job=presets.get_preset("Existing")), "output")
        self.assertEqual(presets.get_preset("New style").content.columns, 5)
        self.assertEqual(presets.style_module(presets.get_preset("Fresh")), "tables")

    def test_describe_mentions_mode_and_kind(self):
        text = presets.describe("a4-1sheet", presets.get_preset("a4-1sheet"))
        self.assertIn("pages", text)
        self.assertIn("built-in", text)
        self.assertIn("print set-up", text)
        look = presets.describe("a4-2column", presets.get_preset("a4-2column"))
        self.assertIn("2 columns", look)
        self.assertIn("look", look)


if __name__ == "__main__":
    unittest.main()
