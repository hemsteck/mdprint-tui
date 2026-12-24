"""M01 generated schema, registry hash, constraint packs and settings import/export."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mdprint import cli, presets, settings_io, settings_schema
from mdprint.spec import Job


class RegistrySchemaTest(unittest.TestCase):
    def test_registry_hash_is_stable_and_tracks_metadata(self):
        first = settings_schema.registry_hash()
        self.assertEqual(len(first), 64)
        self.assertEqual(first, settings_schema.registry_hash())
        meta = settings_schema.registry_metadata()
        self.assertEqual(meta["registry_hash"], first)
        self.assertEqual(meta["token_count"], 286)
        self.assertEqual(meta["schema_version"], 3)
        token = settings_schema.fields.FIELDS[0]
        with mock.patch.object(token, "label", token.label + " changed"):
            self.assertNotEqual(first, settings_schema.registry_hash())
        from mdprint import keys, provenance
        self.assertEqual(provenance.registry_digest(), first)
        self.assertEqual(keys.cache_identity("job"), keys.cache_identity("job"))
        self.assertNotEqual(keys.cache_identity("job"), keys.stable_key("job"))

    def test_job_json_schema_is_generated_from_tokens(self):
        schema = settings_schema.job_json_schema()
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(schema["properties"]["schema_version"]["const"], 3)
        self.assertEqual(schema["properties"]["mode"]["enum"],
                         ["pages", "nup", "labels", "booklet", "zine", "pocketfold"])
        columns = schema["properties"]["content"]["properties"]["columns"]
        self.assertEqual(columns["type"], "integer")
        self.assertEqual(columns["x-mdprint-kind"], "slider")
        self.assertEqual(columns["x-mdprint-css-variables"], ["--mdp-columns"])
        token = settings_schema.fields.FIELDS_BY_KEY["content.columns"]
        self.assertEqual(columns["minimum"], float(token.lo))
        self.assertEqual(columns["maximum"], float(token.hi))
        self.assertEqual(columns["maximum"], 12.0)
        spacing = schema["properties"]["content"]["properties"]["spacing_preset"]
        self.assertEqual(spacing["enum"], ["style", "tight", "normal", "airy"])
        self.assertIn("variables", schema["properties"]["css"]["properties"])
        self.assertIn("module_css", schema["properties"]["css"]["properties"])
        self.assertEqual(schema["x-mdprint-registry-hash"], settings_schema.registry_hash())
        self.assertEqual(schema["properties"]["inputs"]["items"]["type"], "string")
        self.assertEqual(len(json.dumps(schema)), len(json.dumps(schema)))

    def test_flat_settings_schema_covers_every_token(self):
        flat = settings_schema.settings_schema()
        self.assertEqual(len(flat), len(settings_schema.fields.REGISTRY.all()))
        self.assertEqual(flat["content.columns"]["x-mdprint-kind"], "slider")


class ConstraintPackTest(unittest.TestCase):
    def test_pack_warnings_name_code_key_and_hint(self):
        job = presets.default_job()
        self.assertEqual(settings_schema.constraint_pack_issues(job, "a4-dense"), [])
        job.sheet.paper = "A7"
        job.content.body_size_pt = 5.5
        job.content.columns = 6
        issues = settings_schema.constraint_pack_issues(job, "a4-dense")
        codes = {issue.code: issue for issue in issues}
        self.assertIn("pack.a4-dense.paper", codes)
        self.assertIn("pack.a4-dense.body", codes)
        self.assertIn("pack.a4-dense.columns", codes)
        self.assertEqual(codes["pack.a4-dense.paper"].key, "sheet.paper")
        self.assertEqual(codes["pack.a4-dense.paper"].severity, "warning")
        self.assertTrue(codes["pack.a4-dense.paper"].hint)
        self.assertEqual(settings_schema.check_constraint_pack(job, "a7-card")[0].code,
                         "pack.a7-card.body")
        with self.assertRaises(KeyError):
            settings_schema.constraint_pack_issues(job, "missing-pack")


class SettingsIoTest(unittest.TestCase):
    def _job(self):
        job = presets.default_job()
        job.content.columns = 2
        job.content.toc = True
        job.content.margins_mm = [8, 6, 8, 6]
        job.css.variables["--mdp-accent"] = "#112233"
        job.css.variables["a.b"] = "dotted"
        job.block_layouts["para:0"] = {"span": 2}
        job.inputs = ["one.md", "two.md"]
        return job

    def test_round_trip_in_each_format(self):
        job = self._job()
        for fmt in ("toml", "yaml", "ini"):
            with self.subTest(fmt=fmt):
                text = settings_io.export_settings(job, fmt)
                back = settings_io.import_settings(text, fmt)
                self.assertEqual(back.to_dict(), job.to_dict())
                self.assertEqual(back.content.columns, 2)
                self.assertEqual(back.css.variables["a.b"], "dotted")
                self.assertEqual(back.block_layouts["para:0"], {"span": 2})

    def test_sparse_export_and_import_onto_existing_base(self):
        job = self._job()
        text = settings_io.export_settings(job, "toml")
        self.assertIn("columns = 2", text)
        self.assertNotIn("style_dir", text)
        base = Job()
        base.content.spacing_preset = "airy"
        merged = settings_io.import_settings(text, "toml", base=base)
        self.assertEqual(merged.content.columns, 2)
        self.assertEqual(merged.content.spacing_preset, "airy")

    def test_file_suffix_detection_and_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = self._job()
            for name in ("job.toml", "job.yaml", "job.yml", "job.ini"):
                path = Path(tmp) / name
                target = settings_io.export_settings_file(job, path)
                self.assertEqual(target, path)
                self.assertEqual(settings_io.import_settings_file(path).to_dict(), job.to_dict())
            with self.assertRaises(ValueError):
                settings_io.export_settings(job, "xml")
            with self.assertRaises(ValueError):
                settings_io.import_settings("[wrong]\na = 1\n", "ini")


class SchemaCliTest(unittest.TestCase):
    def test_schema_json_command(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["schema", "--json", "--compact"])
        self.assertEqual(code, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["title"], "mdprint job")
        self.assertEqual(data["x-mdprint-schema-version"], 3)

    def test_schema_summary_and_registry_hash(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["schema", "--registry-hash", "--compact"]), 0)
        meta = json.loads(out.getvalue())
        self.assertEqual(meta["registry_hash"], settings_schema.registry_hash())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["schema"]), 0)
        self.assertIn("mdprint job schema", out.getvalue())

    def test_settings_export_import_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "style.yaml"
            job_path = Path(tmp) / "job.json"
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cli.main(["settings-export", "--format", "yaml",
                                           "--output", str(config)]), 0)
            self.assertTrue(config.is_file())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["settings-import", str(config),
                                           "--output", str(job_path)]), 0)
            job = Job.load(job_path)
            self.assertEqual(job.content.columns, 4)
            self.assertEqual(job.mode, "pages")


if __name__ == "__main__":
    unittest.main()
