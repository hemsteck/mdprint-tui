"""Tests for mdprint.cache — the scratch-folder budget policy.

Run:  cd <project root> && .venv/Scripts/python.exe -m unittest tests.test_cache -v
"""
import os
import tempfile
import time
import unittest
from pathlib import Path

from mdprint import cache


def touch(path: Path, size: int = 1024, age_s: float = 0.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    if age_s:
        stamp = time.time() - age_s
        os.utime(path, (stamp, stamp))
    return path


class CacheRootTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="mdprint_cache_")
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_env_override(self):
        old = os.environ.get(cache.CACHE_ENV)
        os.environ[cache.CACHE_ENV] = str(self.root)
        self.addCleanup(lambda: (os.environ.__setitem__(cache.CACHE_ENV, old)
                                 if old is not None else os.environ.pop(cache.CACHE_ENV, None)))
        self.assertEqual(cache.cache_dir(), self.root)

    def test_explicit_wins(self):
        self.assertEqual(cache.cache_dir(self.root / "sub"), self.root / "sub")

    def test_default_is_the_project_scratch(self):
        old = os.environ.pop(cache.CACHE_ENV, None)
        self.addCleanup(lambda: os.environ.__setitem__(cache.CACHE_ENV, old)
                        if old is not None else None)
        self.assertEqual(cache.cache_dir().name, ".cache")


class ClassifyTest(unittest.TestCase):
    def test_families(self):
        cases = {
            "swatch_123.png": "swatch",
            "swatch_123.pdf": "swatch",
            "preview_123.html": "preview",
            "preview_123.pdf": "preview",
            "preview_doc_3_138.png": "raster",
            "count_123.html": "count",
            "count_123.pdf": "count",
            "warm-profile-4711": "profile",
            "stilprobe.md": "other",
        }
        for name, want in cases.items():
            self.assertEqual(cache.classify(Path(name)), want, name)

    def test_folder_counts_as_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "swatches").mkdir()
            touch(root / "swatches" / "swatch_9.png")
            self.assertEqual(cache.classify(root / "swatches"), "swatch")
            empty = root / "leer"
            empty.mkdir()
            self.assertEqual(cache.classify(empty), "other")


class StatsTest(unittest.TestCase):
    def test_stats_counts_every_family(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            touch(root / "preview_a.html", 1000)
            touch(root / "preview_a.pdf", 2000)
            touch(root / "swatches" / "swatch_a.png", 500)
            info = cache.stats(root)
            self.assertEqual(info["files"], 3)
            self.assertAlmostEqual(info["bytes"], 3500, delta=5)
            self.assertIn("preview", info["kinds"])
            self.assertIn("swatch", info["kinds"])
            self.assertEqual(info["kinds"]["swatch"]["files"], 1)

    def test_missing_folder_is_empty_not_an_error(self):
        info = cache.stats(Path("does-not-exist-4711"))
        self.assertEqual(info["files"], 0)
        self.assertEqual(info["mb"], 0.0)


class PruneTest(unittest.TestCase):
    """Budget policy: oldest first, never inside the grace period, never a live profile."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="mdprint_cache_")
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def _tree(self):
        """Two old files (2 MB each), one fresh file, and a live profile directory."""
        touch(self.root / "preview_old.html", 2 * cache.MB, age_s=3600)
        touch(self.root / "swatches" / "swatch_old.png", 2 * cache.MB, age_s=1800)
        touch(self.root / "preview_fresh.html", 2 * cache.MB, age_s=5)
        touch(self.root / f"warm-profile-{os.getpid()}" / "lock", 1024, age_s=3600)

    def test_nothing_deleted_below_budget(self):
        self._tree()
        report = cache.prune(self.root, budget_mb=1000)
        self.assertEqual(report["deleted"], 0)
        self.assertTrue((self.root / "preview_old.html").is_file())

    def test_oldest_goes_first_and_not_one_file_more(self):
        self._tree()                                  # 6 MB in total
        report = cache.prune(self.root, budget_mb=5)  # one deletion is enough
        self.assertEqual(report["deleted"], 1)
        self.assertFalse((self.root / "preview_old.html").is_file(),
                         "the oldest entry must be the first to go")
        self.assertTrue((self.root / "swatches" / "swatch_old.png").is_file(),
                        "a second file must only go when the budget demands it")
        self.assertTrue((self.root / "preview_fresh.html").is_file(),
                        "a file inside the grace period must survive")

    def test_prunes_until_it_fits(self):
        self._tree()                                  # 6 MB in total
        report = cache.prune(self.root, budget_mb=3.5)
        self.assertEqual(report["deleted"], 2, "6 MB must shrink to under 3.5 MB")
        self.assertLessEqual(report["kept_mb"], 3.5)
        self.assertTrue((self.root / "preview_fresh.html").is_file())

    def test_live_profile_is_never_deleted(self):
        self._tree()
        cache.prune(self.root, budget_mb=1)
        self.assertTrue((self.root / f"warm-profile-{os.getpid()}").is_dir(),
                        "the running process's browser profile must survive")

    def test_foreign_profile_survives_the_grace_period_then_goes(self):
        touch(self.root / "warm-profile-999999" / "lock", 2 * cache.MB, age_s=60)
        cache.prune(self.root, budget_mb=0.5)
        self.assertTrue((self.root / "warm-profile-999999").is_dir(),
                        "a recent profile may still have a live owner")
        os.utime(self.root / "warm-profile-999999",
                 (time.time() - cache.PROFILE_GRACE_S - 60,) * 2)
        report = cache.prune(self.root, budget_mb=0.5)
        self.assertEqual(report["deleted"], 1)
        self.assertFalse((self.root / "warm-profile-999999").is_dir(),
                         "a stale profile must be reclaimed")

    def test_report_is_describable(self):
        self._tree()
        text = cache.describe(cache.prune(self.root, budget_mb=100))
        self.assertIn("Cache:", text)
        self.assertIn("MB", text)


class ClearTest(unittest.TestCase):
    def test_clear_removes_everything_but_live_profiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            touch(root / "preview_a.pdf", 1024)
            touch(root / "swatches" / "swatch_a.png", 1024)
            touch(root / f"warm-profile-{os.getpid()}" / "lock", 1024)
            report = cache.clear(root)
            self.assertEqual(report["deleted"], 2)
            self.assertFalse((root / "preview_a.pdf").exists())
            self.assertFalse((root / "swatches").exists())
            self.assertTrue((root / f"warm-profile-{os.getpid()}").exists())

    def test_clear_on_missing_folder_is_a_noop(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(cache.clear(Path(tmp) / "nope")["deleted"], 0)


if __name__ == "__main__":
    unittest.main()
