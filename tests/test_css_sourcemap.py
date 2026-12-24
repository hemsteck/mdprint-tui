"""External CSS source map, line diagnostics and Qt live watching."""
from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from mdprint import presets
from mdprint.css_sourcemap import (
    SourceMap,
    add_source_comments,
    external_css_status,
    parse_external_errors,
    read_external,
    source_map,
    strip_source_comments,
)
from mdprint.cssbuild.assembly import build_css
from mdprint.cssbuild.diagnostics import diagnose_css_file
from mdprint.geometry import resolve
from mdprint.qt_gui.css_inspection import external_line_badge, stylesheet_source_map
from mdprint.styles import load_styles


class SourceMapCoreTest(unittest.TestCase):
    def setUp(self):
        self.job = presets.default_job()
        self.style = load_styles()[0]
        self.geom = resolve(self.job, self.style)
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.css_file = self.root / "custom.css"
        self.css_file.write_text("/* marker */\nmark { color: red; }\n", encoding="utf-8")
        self.job.css.extra_css_file = str(self.css_file)

    def tearDown(self):
        self.tmp.cleanup()

    def test_map_matches_built_css_and_locates_external_file_line(self):
        smap = source_map(self.job, self.style, self.geom)
        self.assertEqual(smap.text, build_css(self.job, self.style, self.geom))
        labels = [span.label for span in smap.spans]
        self.assertIn("Selected style", labels)
        self.assertIn("CSS file", labels)
        self.assertIn("Job settings", labels)
        line_number = next(index for index, line in enumerate(smap.text.splitlines(), start=1)
                           if "/* marker */" in line)
        location = smap.locate(line_number)
        self.assertEqual(location.label, "CSS file")
        self.assertEqual(location.file, str(self.css_file))
        self.assertEqual(location.line, 1)
        self.assertTrue(external_line_badge(smap, "CSS file").startswith("External file · line "))
        direct = stylesheet_source_map(self.job, self.style, self.geom)
        self.assertEqual(direct.text, smap.text)

    def test_source_comments_are_optional_and_round_trip(self):
        smap = source_map(self.job, self.style, self.geom)
        annotated = add_source_comments(smap.text, smap)
        self.assertIn(f"/* source: {self.css_file}:1 */", annotated)
        self.assertEqual(strip_source_comments(annotated), smap.text)
        self.assertEqual(SourceMap.from_parts([], []).text, "\n")

    def test_external_file_syntax_error_reports_correct_line_and_column(self):
        bad = self.root / "bad.css"
        bad.write_text("p { color: red;\n\nh1 { color: ; }\n", encoding="utf-8")
        self.css_file.write_text(bad.read_text(encoding="utf-8"), encoding="utf-8")
        found = diagnose_css_file(bad)
        self.assertTrue(found)
        self.assertEqual(found[0].source, str(bad))
        self.assertGreaterEqual(found[0].line, 1)
        issues = parse_external_errors(bad.read_text(encoding="utf-8"), str(bad))
        self.assertTrue(all("line" in issue and "column" in issue for issue in issues))

    def test_missing_external_file_is_a_plain_message(self):
        missing = self.root / "missing.css"
        status = external_css_status(missing)
        self.assertTrue(status["missing"])
        self.assertEqual(status["message"], f"CSS file not found: {missing}")
        text, status2 = read_external(missing)
        self.assertEqual(text, "")
        self.assertTrue(status2["missing"])
        found = diagnose_css_file(missing)
        self.assertIn("Could not read CSS file", found[0].message)
        self.assertNotIn("Traceback", found[0].message)


class ExternalCssQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def _wait(self, predicate, timeout=3.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.app.processEvents()
            if predicate():
                return True
            time.sleep(0.01)
        return predicate()

    def test_two_saves_produce_two_reloads_and_rapid_saves_debounce(self):
        from mdprint.qt_gui.external_css import ExternalCssWatcher

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "live.css"
            path.write_text("p { color: red; }\n", encoding="utf-8")
            watcher = ExternalCssWatcher(str(path), debounce_ms=40)
            loaded = []
            watcher.loaded.connect(lambda text, _status: loaded.append(text))
            watcher.read_now()
            watcher.wait(2)
            self._wait(lambda: len(loaded) == 1)
            self.assertIn("red", loaded[0])
            path.write_text("p { color: blue; }\n", encoding="utf-8")
            watcher.notify_changed()
            self._wait(lambda: len(loaded) == 2)
            self.assertIn("blue", loaded[-1])
            before = len(loaded)
            path.write_text("p { color: green; }\n", encoding="utf-8")
            watcher.notify_changed()
            watcher._timer.stop()
            path.write_text("p { color: black; }\n", encoding="utf-8")
            watcher.notify_changed()
            self._wait(lambda: len(loaded) == before + 1)
            self.assertIn("black", loaded[-1])
            self.assertEqual(len(loaded), before + 1)

    def test_missing_file_notifies_plain_error_and_bar_shows_status(self):
        from mdprint.qt_gui.external_css import ExternalCssBar, ExternalCssWatcher
        from mdprint.qt_gui.notifications import NotificationCentre

        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "gone.css"
            centre = NotificationCentre()
            watcher = ExternalCssWatcher(str(missing), notifications=centre, debounce_ms=20)
            failed = []
            watcher.failed.connect(failed.append)
            watcher.read_now()
            watcher.wait(2)
            self._wait(lambda: bool(failed))
            self.assertEqual(failed[0], f"CSS file not found: {missing}")
            self.assertEqual(centre.latest.severity, "error")
            self.assertNotIn("Traceback", centre.latest.message)
            bar = ExternalCssBar()
            bar.set_path(str(missing))
            bar.update_status(watcher.status, watching=False)
            self.assertIn("not found", bar.status.text())
            self.assertEqual(bar.read_options(), {"auto_reload": True, "rebuild_draft": False})
            bar.deleteLater()

    def test_stale_result_is_rejected_when_newer_read_requested(self):
        from mdprint.qt_gui.external_css import ExternalCssWatcher

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "live.css"
            path.write_text("p { color: red; }\n", encoding="utf-8")
            watcher = ExternalCssWatcher(str(path), debounce_ms=20)
            loaded = []
            watcher.loaded.connect(lambda text, _s: loaded.append(text))
            watcher._request_generation = 5
            watcher._result_ready((4, ("p { color: old; }", {"missing": False, "bytes": 1})))
            self.assertEqual(loaded, [])
            watcher._result_ready((5, ("p { color: new; }", {"missing": False, "bytes": 1})))
            self.assertEqual(len(loaded), 1)
            self.assertIn("new", loaded[0])


if __name__ == "__main__":
    unittest.main()
