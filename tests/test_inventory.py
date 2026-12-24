"""Licensing and component inventory (M01/M12)."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from mdprint import __version__, cli, inventory


class InventoryTest(unittest.TestCase):
    def test_inventory_has_components_licences_and_renderers(self):
        data = inventory.build_inventory()
        encoded = json.dumps(data, ensure_ascii=False)
        self.assertEqual(data["inventory_version"], 1)
        self.assertEqual(data["mdprint"]["version"], __version__)
        self.assertEqual(data["mdprint"]["schema_version"], 3)
        self.assertEqual(data["mdprint"]["token_count"], 286)
        self.assertEqual(len(data["mdprint"]["registry_hash"]), 64)
        rows = {row["name"]: row for row in data["components"]}
        self.assertIn("mdprint", rows)
        self.assertIn("pymupdf", rows)
        self.assertTrue(rows["pymupdf"]["installed"])
        self.assertTrue(rows["pymupdf"]["version"])
        self.assertTrue(rows["pymupdf"]["license"])
        self.assertIn("PySide6-Essentials", rows)
        self.assertTrue(rows["PySide6-Essentials"]["installed"])
        for key in ("chromium", "weasyprint", "vivliostyle"):
            self.assertIn(key, data["renderers"])
            self.assertIn("available", data["renderers"][key])
        self.assertTrue(data["renderers"]["weasyprint"]["version"])
        self.assertNotIn(str(Path.home()), encoded)

    def test_format_inventory_is_readable(self):
        text = inventory.format_inventory(inventory.build_inventory())
        self.assertIn("mdprint inventory", text)
        self.assertIn("Components:", text)
        self.assertIn("Renderers:", text)
        self.assertIn("pymupdf", text)

    def test_cli_inventory_json_and_output_file(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["inventory", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["mdprint"]["version"], __version__)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "inventory.json"
            quiet = io.StringIO()
            with contextlib.redirect_stdout(quiet):
                code = cli.main(["inventory", "--json", "-o", str(target), "--quiet"])
            self.assertEqual(code, 0)
            self.assertIn("Wrote", quiet.getvalue())
            saved = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(saved["inventory_version"], 1)
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            self.assertEqual(cli.main(["inventory"]), 0)
        self.assertIn("mdprint inventory", text.getvalue())


if __name__ == "__main__":
    unittest.main()
