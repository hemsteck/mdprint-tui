"""`mdprint build --bundle out.zip`: one zip with the input, its images, the style and the job.

The unit tests pin the two halves independently — reading the on-disk files behind the
markup's `<img>` tags, and assembling a zip whose member names are relative.  The
integration test runs a real `mdprint build --bundle` and inspects the zip it wrote.
"""
from __future__ import annotations

import contextlib
import io
import json
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint import bundle, pipeline, render  # noqa: E402
from mdprint.spec import Job  # noqa: E402

DOC = """# Bundled

![A dot](images/dot.png)

Text with a table.

| a | b |
| - | - |
| 1 | 2 |
"""


def _png(path: Path) -> Path:
    """A minimal, valid 1x1 PNG, so the renderer has a real image to place."""
    w = h = 1
    raw = b"".join(b"\x00" + bytes([200, 30, 30]) * w for _ in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw))
           + chunk(b"IEND", b""))
    path.write_bytes(png)
    return path


def _sample_dir() -> Path:
    folder = Path(tempfile.mkdtemp(prefix="mdp-bundle-"))
    (folder / "images").mkdir()
    (folder / "m.md").write_text(DOC, encoding="utf-8")
    _png(folder / "images" / "dot.png")
    return folder


def render_ok() -> bool:
    return render.find_browser() is not None


class ResolveAssetsTest(unittest.TestCase):
    def test_local_image_sources_become_files(self):
        folder = _sample_dir()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        markup = '<p><img src="images/dot.png" alt="dot"></p>'
        found = pipeline.resolve_assets(markup, folder)
        self.assertEqual([Path(p).name for p in found], ["dot.png"])

    def test_remote_and_inline_sources_are_skipped(self):
        folder = _sample_dir()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        markup = ('<img src="https://example.com/x.png">'
                  '<img src="data:image/png;base64,AAAA">'
                  '<img src="images/dot.png">')
        found = pipeline.resolve_assets(markup, folder)
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].endswith("dot.png"))

    def test_a_repeated_image_is_named_once(self):
        folder = _sample_dir()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        markup = '<img src="images/dot.png"><img src="images/dot.png">'
        self.assertEqual(len(pipeline.resolve_assets(markup, folder)), 1)


class BuildBundleUnitTest(unittest.TestCase):
    def test_the_zip_holds_inputs_assets_style_job_and_a_readme(self):
        folder = _sample_dir()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        md = folder / "m.md"
        img = folder / "images" / "dot.png"
        style_file = folder / "used.css"
        style_file.write_text("/* the built css */\n", encoding="utf-8")
        job_file = folder / "j.json"
        job = Job(inputs=[str(md)])
        job_file.write_text(job.to_json(), encoding="utf-8")
        fake_result = SimpleNamespace(assets=[str(img)], css_path=str(style_file),
                                      job_path=str(job_file))

        target = folder / "b.zip"
        info = bundle.build_bundle(target, job, [fake_result])
        self.assertTrue(target.is_file())
        self.assertGreater(info["size"], 0)

        with zipfile.ZipFile(target) as zf:
            names = zf.namelist()
            self.assertIn("README.txt", names)
            self.assertIn("m.md", names)
            self.assertIn("images/dot.png", names)
            self.assertIn("style.css", names)
            self.assertIn("job.json", names)
            # every member name is relative — never an absolute path
            for name in names:
                self.assertFalse(name.startswith("/"), name)
                self.assertNotIn(":", name, name)
            self.assertIn("mdprint build m.md --job job.json",
                          zf.read("README.txt").decode("utf-8"))
            self.assertIn("manifest.json", names)
            import json
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            self.assertEqual(manifest["format"], bundle.MANIFEST_FORMAT)
            self.assertEqual(manifest["version"], bundle.MANIFEST_VERSION)
            self.assertEqual([entry["path"] for entry in manifest["inputs"]], ["m.md"])
            self.assertEqual([entry["path"] for entry in manifest["assets"]], ["images/dot.png"])
            self.assertEqual(len(manifest["inputs"][0]["sha256"]), 64)
            info = bundle.inspect_bundle(target)
            self.assertFalse(info["legacy"])
            self.assertEqual(info["version"], bundle.MANIFEST_VERSION)
            self.assertEqual(info["inputs"][0]["path"], "m.md")
            extracted = folder / "extracted"
            written = bundle.extract_bundle(target, extracted)
            self.assertIn("m.md", written)
            self.assertTrue((extracted / "images" / "dot.png").is_file())
            self.assertTrue((extracted / "manifest.json").is_file())

    def test_unsafe_archive_members_are_rejected(self):
        folder = _sample_dir()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        bad = folder / "bad.zip"
        with zipfile.ZipFile(bad, "w") as zf:
            zf.writestr("../escape.txt", "no")
        with self.assertRaises(ValueError):
            bundle.inspect_bundle(bad)
        with self.assertRaises(ValueError):
            bundle.extract_bundle(bad, folder / "dest")
        self.assertFalse((folder / "escape.txt").exists())

    def test_legacy_bundle_without_manifest_is_inspected(self):
        folder = _sample_dir()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        legacy = folder / "legacy.zip"
        with zipfile.ZipFile(legacy, "w") as zf:
            zf.write(folder / "m.md", "m.md")
            zf.writestr("job.json", json.dumps({"renderer": "auto", "css": {"style_id": "00_base"}}))
        info = bundle.inspect_bundle(legacy)
        self.assertTrue(info["legacy"])
        self.assertEqual(info["version"], 0)
        self.assertEqual(info["renderer"], "auto")
        self.assertEqual(info["inputs"][0]["path"], "m.md")

    def test_unsupported_future_bundle_version_is_rejected(self):
        folder = _sample_dir()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        future = folder / "future.zip"
        with zipfile.ZipFile(future, "w") as zf:
            zf.writestr("manifest.json", json.dumps({
                "format": bundle.MANIFEST_FORMAT, "version": bundle.MANIFEST_VERSION + 1}))
        with self.assertRaises(ValueError):
            bundle.inspect_bundle(future)


@unittest.skipUnless(render_ok(), "no Chromium/Edge for rendering")
class BuildBundleIntegrationTest(unittest.TestCase):
    def test_build_bundle_writes_a_zip_with_every_part(self):
        from mdprint.cli import main
        folder = _sample_dir()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        md = folder / "m.md"
        out = folder / "out"
        target = folder / "bundle.zip"

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(["build", str(md), "--out", str(out), "--bundle", str(target)])
        text = buffer.getvalue()
        self.assertEqual(code, 0, text)
        self.assertIn("Bundle:", text)

        self.assertTrue(target.is_file())
        with zipfile.ZipFile(target) as zf:
            names = zf.namelist()
            self.assertIn("m.md", names)
            self.assertIn("images/dot.png", names)
            self.assertIn("style.css", names)
            self.assertIn("job.json", names)
            self.assertIn("README.txt", names)
            # the stylesheet that actually went to the renderer, not an empty stub
            self.assertGreater(len(zf.read("style.css")), 1000)


if __name__ == "__main__":
    unittest.main()
