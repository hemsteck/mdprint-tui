"""Lock store, locked-value round-trip and style swatches (no Tk, no window)."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from mdprint import presets, render, swatch
from mdprint.tui import fields as F

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SAMPLE = FIXTURES / "sample.md"


def have_renderer() -> bool:
    return render.find_browser() is not None


class LockStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_p = os.environ.get("MDPRINT_PRESETS")
        self._old_l = os.environ.get("MDPRINT_LOCKS")
        os.environ["MDPRINT_PRESETS"] = str(Path(self._tmp.name) / "presets.json")
        os.environ["MDPRINT_LOCKS"] = str(Path(self._tmp.name) / "locks.json")

    def tearDown(self):
        for key, old in (("MDPRINT_PRESETS", self._old_p), ("MDPRINT_LOCKS", self._old_l)):
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old
        self._tmp.cleanup()

    def test_locks_next_to_presets_by_default(self):
        os.environ.pop("MDPRINT_LOCKS", None)
        self.assertEqual(presets.locks_path().name, "locks.json")
        self.assertEqual(presets.locks_path().parent, presets.store_path().parent)

    def test_roundtrip_and_clear(self):
        self.assertEqual(presets.load_locks(), set())
        path = presets.save_locks({"content.columns", "sheet.paper", "sheet.paper"})
        self.assertTrue(Path(path).is_file())
        self.assertEqual(presets.load_locks(), {"content.columns", "sheet.paper"})
        presets.save_locks(set())
        self.assertEqual(presets.load_locks(), set())
        self.assertFalse(Path(path).is_file(), "empty lock set removes the file")

    def test_corrupt_and_foreign_formats(self):
        Path(os.environ["MDPRINT_LOCKS"]).write_text("{ kaputt", encoding="utf-8")
        self.assertEqual(presets.load_locks(), set())
        Path(os.environ["MDPRINT_LOCKS"]).write_text('["sheet.paper"]', encoding="utf-8")
        self.assertEqual(presets.load_locks(), {"sheet.paper"})

    def test_heading_reports_keys(self):
        presets.save_locks({"content.columns"})
        info = presets.heading()
        self.assertEqual(info["count"], 1)
        self.assertIn("content.columns", info["locked"])


class LockedValuesTest(unittest.TestCase):
    """The value round-trip every front end uses when a preset is applied."""

    def test_roundtrip_every_field_kind(self):
        job = presets.default_job()
        F.set_value(job, "content.columns", "4")
        F.set_value(job, "content.body_size_pt", "7.5")
        F.set_value(job, "sheet.duplex", True)
        F.set_value(job, "sheet.paper", "A5")
        F.set_value(job, "name_suffix", "probe")
        F.set_value(job, "output_dir", "C:/tmp/ausgabe")
        F.set_value(job, "css.extra_css", "h1 { color: red; }")
        F.set_value(job, "content.margins_explicit", "10,8,12,6")
        F.set_value(job, "content.scale_mode", "manuell")
        keys = ["content.columns", "content.body_size_pt", "sheet.duplex", "sheet.paper",
                "name_suffix", "output_dir", "css.extra_css", "content.margins_explicit",
                "content.scale_mode"]
        keep = F.get_locked_values(job, keys)
        self.assertEqual(len(keep), len(keys))

        # now disturb every value, as a preset load would — an output preset moves the
        # print set-up, a look preset moves the columns
        disturbed = presets.apply_to_job(job, presets.get_preset("a7-booklet-a4"))
        disturbed = presets.apply_to_job(disturbed, presets.get_preset("a4-3column"))
        self.assertNotEqual(F.get_value(disturbed, "content.columns"),
                            F.get_value(job, "content.columns"))
        restored = F.set_locked_values(disturbed, keep)
        self.assertEqual(restored, sorted(keys))
        for key in keys:
            self.assertEqual(F.get_value(disturbed, key), keep[key], key)

    def test_unknown_keys_are_ignored(self):
        job = presets.default_job()
        restored = F.set_locked_values(job, {"gibts.nicht": 1, "content.columns": 2})
        self.assertEqual(restored, ["content.columns"])
        self.assertEqual(job.content.columns, 2)

    def test_broken_value_does_not_stop_the_rest(self):
        job = presets.default_job()

        class Boom:
            pass

        restored = F.set_locked_values(job, {"sheet.duplex": Boom(), "content.columns": 3})
        self.assertIn("content.columns", restored)
        self.assertEqual(job.content.columns, 3)


@unittest.skipUnless(have_renderer(), "no Chromium/Edge for rendering")
class SwatchTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def job(self, **kw) -> "object":
        job = presets.default_job()
        job.css.style_dir = str(FIXTURES / "styles")
        for key, value in kw.items():
            F.set_value(job, key, value)
        return job

    def test_sample_written_once_and_stable(self):
        first = swatch.sample_path(self.dir)
        self.assertTrue(first.is_file())
        self.assertEqual(first.read_text(encoding="utf-8"), swatch.SWATCH_TEXT)
        mtime = first.stat().st_mtime
        self.assertEqual(swatch.sample_path(self.dir), first)
        self.assertEqual(first.stat().st_mtime, mtime)

    def test_key_changes_with_style_and_settings(self):
        job = self.job()
        base = swatch.swatch_key(job, "t-plain")
        self.assertNotEqual(base, swatch.swatch_key(job, "t-air"))
        job.content.columns = 3
        self.assertNotEqual(base, swatch.swatch_key(job, "t-plain"))
        job.content.columns = 1
        job.sheet.paper = "A5"
        self.assertNotEqual(base, swatch.swatch_key(job, "t-plain"))
        job.sheet.paper = "A4"
        job.content.variables = {"--mdp-accent": "#ff0000"}
        self.assertNotEqual(base, swatch.swatch_key(job, "t-plain"))

    def test_catalogue_tier_survives_typography_changes(self):
        """The gallery compares styles, not body sizes: cards must not re-render."""
        job = self.job()
        base = swatch.swatch_key(job, "t-plain", tier="catalogue")
        job.content.body_size_pt = 9.5
        job.content.leading = 1.7
        job.content.margins_mm = (20, 20, 20, 20)
        job.content.variables = {"--mdp-accent": "#ff0000"}
        job.css.variables = {"--mdp-rule": "1px"}
        self.assertEqual(base, swatch.swatch_key(job, "t-plain", tier="catalogue"),
                         "typography must not invalidate catalogue cards")
        # ... but the pane's exact sample does follow the settings
        exact = swatch.swatch_key(job, "t-plain")
        job.content.body_size_pt = 7.0
        self.assertNotEqual(exact, swatch.swatch_key(job, "t-plain"))

    def test_catalogue_tier_follows_paper_and_columns(self):
        """Paper and columns change what the cards show — those still invalidate."""
        job = self.job()
        base = swatch.swatch_key(job, "t-plain", tier="catalogue")
        job.content.columns = 3
        self.assertNotEqual(base, swatch.swatch_key(job, "t-plain", tier="catalogue"))
        job.content.columns = 1
        job.sheet.paper = "A5"
        self.assertNotEqual(base, swatch.swatch_key(job, "t-plain", tier="catalogue"))

    def test_tiers_do_not_collide(self):
        job = self.job()
        self.assertNotEqual(swatch.swatch_key(job, "t-plain"),
                            swatch.swatch_key(job, "t-plain", tier="catalogue"))
        from mdprint.styles import get_style
        style = get_style("t-plain", str(FIXTURES / "styles"))
        exact_pdf, exact_png = swatch.swatch_paths(job, style, self.dir, "t-plain")
        cat_pdf, cat_png = swatch.swatch_paths(job, style, self.dir, "t-plain",
                                               tier="catalogue")
        self.assertNotEqual(exact_png, cat_png)
        self.assertNotEqual(exact_pdf, cat_pdf)

    def test_renders_a_page_and_caches_it(self):
        from mdprint.styles import get_style
        style = get_style("t-plain", str(FIXTURES / "styles"))
        job = self.job()
        png = swatch.swatch_png(job, style, self.dir, height_px=420)
        self.assertTrue(png.is_file())
        from PIL import Image
        with Image.open(png) as image:
            self.assertLessEqual(abs(image.height - 420), 12,
                                 f"swatch height {image.height} does not match the request")
        pdf_path, png_path = swatch.swatch_paths(job, style, self.dir, style.id)
        self.assertEqual(png, png_path)
        self.assertTrue(pdf_path.is_file())
        import pymupdf as fitz
        doc = fitz.open(str(swatch.swatch_pdf(job, style, self.dir, style.id)))
        try:
            self.assertIn("Typography sample", doc[0].get_text())
        finally:
            doc.close()
        # second call must reuse the cached bitmap
        mtime = png.stat().st_mtime
        self.assertEqual(swatch.swatch_png(job, style, self.dir), png)
        self.assertEqual(png.stat().st_mtime, mtime)

    def test_prewarm_reports_and_stops(self):
        from mdprint.styles import get_style
        styles = [get_style("t-plain", str(FIXTURES / "styles")),
                  get_style("t-air", str(FIXTURES / "styles"))]
        job = self.job()
        seen: list[str] = []
        done = swatch.prewarm(job, self.dir, styles,
                              progress=lambda sid, info: seen.append(sid))
        self.assertEqual(sorted(done), sorted(s.id for s in styles))
        self.assertEqual(sorted(seen), sorted(s.id for s in styles))
        # should_stop aborts before rendering the second style
        other = Path(self._tmp.name) / "stop"
        seen.clear()
        calls = {"n": 0}

        def stop():
            calls["n"] += 1
            return calls["n"] > 1

        swatch.prewarm(job, other, styles, progress=lambda sid, info: seen.append(sid),
                       should_stop=stop)
        self.assertLess(len(seen), len(styles))


if __name__ == "__main__":
    unittest.main()
