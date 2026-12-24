"""Qt tests for the bottom styling workbench: quick style, CSS, modules and AI cards."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mdprint import presets
from mdprint.spec import Job


def have_qt():
    try:
        return importlib.util.find_spec("PySide6.QtPdfWidgets") is not None
    except ModuleNotFoundError:
        return False


@unittest.skipUnless(have_qt(), "install mdprint[qt] for the Qt workbench tests")
class StyleDockTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication
        cls.storage = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.storage.name)
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-style-dock-test"])

    def setUp(self):
        from mdprint.qt_gui.window import MainWindow
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        env = patch.dict(os.environ, MDPRINT_LOCKS=str(self.root / "locks.json"),
                         MDPRINT_PRESETS=str(self.root / "presets.json"),
                         MDPRINT_FONTS=str(self.root / "fonts.json"))
        env.start()
        self.addCleanup(env.stop)
        self.source = self.root / "document.md"
        self.source.write_text("# Document\n\nProof content\n")
        self.window = MainWindow(presets.default_job())
        self.addCleanup(self.close_window)
        self.window.auto.setChecked(False)
        self.window.add_paths([self.source])
        self.app.processEvents()

    def close_window(self):
        self.window.worker.shutdown()
        self.app.processEvents()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def test_bottom_dock_has_four_tabs_and_quick_controls(self):
        from PySide6.QtCore import Qt
        dock = self.window.style_dock
        self.assertEqual(self.window.dockWidgetArea(dock), Qt.DockWidgetArea.BottomDockWidgetArea)
        self.assertEqual([dock.tabs.tabText(index) for index in range(dock.tabs.count())],
                         ["Quick style", "CSS workbench", "Modules", "AI styles"])
        self.assertEqual(len(dock.quick.colors), 7)
        self.assertEqual(len(dock.quick.sliders), 3)
        self.assertIn("content.body_size_pt", dock.quick.sliders)
        self.assertGreater(dock.css.table.rowCount(), 20)
        self.assertGreaterEqual(dock.modules.choice.count(), 4)
        self.assertEqual(dock.ai.generate_button.text(), "Generate 3 styles")

    def test_colour_control_updates_job_and_tooltip_shows_saved_value(self):
        quick = self.window.style_dock.quick
        control = quick.colors["content.accent_color"]
        control._commit("#123456")
        self.app.processEvents()
        self.assertEqual(self.window.job.content.accent_color, "#123456")
        self.assertEqual(control.hex.text(), "#123456")
        self.assertIn("Saved:", control.swatch.toolTip())
        self.assertTrue(control._differs())
        quick.capture_saved(self.window.job)
        quick.sync(self.window.job)
        self.assertFalse(control._differs())
        self.assertNotIn("Saved:", control.swatch.toolTip())

    def test_css_presets_save_and_apply_from_workbench(self):
        from PySide6.QtWidgets import QInputDialog
        panel = self.window.style_dock.css
        self.window.job.css.extra_css = "p { color: teal }"
        self.window.job.css.variables["--mdp-accent"] = "#123456"
        with patch.object(QInputDialog, "getText", return_value=("My CSS", True)):
            panel._save_preset()
        self.assertIn("My CSS", presets.all_presets("css"))
        self.assertNotIn("My CSS", presets.all_presets("format"))
        index = panel.preset_combo.findData("My CSS")
        self.assertGreaterEqual(index, 0)
        panel.preset_combo.setCurrentIndex(index)
        self.window.job.css.extra_css = ""
        panel.apply_selected_preset()
        self.app.processEvents()
        self.assertEqual(self.window.job.css.extra_css, "p { color: teal }")
        self.assertEqual(self.window.job.css.variables["--mdp-accent"], "#123456")

    def test_variable_group_preset_saves_applies_and_undoes(self):
        from PySide6.QtWidgets import QInputDialog
        panel = self.window.style_dock.css
        self.window.job.content.cell_pad_mm = 2.5
        tables_index = panel.group_scope.findData("tables")
        self.assertGreaterEqual(tables_index, 0)
        panel.group_scope.setCurrentIndex(tables_index)
        with patch.object(QInputDialog, "getText", return_value=("Tables: airy", True)):
            panel._save_group_preset()
        self.assertIn("Tables: airy", presets.all_presets("css"))
        self.assertNotIn("Tables: airy", presets.all_presets("format"))
        self.assertEqual(presets.style_group(presets.get_preset("Tables: airy")), "tables")
        index = panel.group_combo.findData("Tables: airy")
        self.assertGreaterEqual(index, 0)
        panel.group_combo.setCurrentIndex(index)
        self.window.job.content.cell_pad_mm = 0.6
        panel.apply_selected_group_preset()
        self.app.processEvents()
        self.assertEqual(self.window.job.css.variables.get("--mdp-cell-pad"), "2.5mm")
        self.assertTrue(any(name in self.window.job.css.variables
                            for name in ("--mdp-cell-pad", "--mdp-table-size")))
        self.assertTrue(self.window.settings.undo())
        self.app.processEvents()
        self.assertNotIn("--mdp-cell-pad", self.window.job.css.variables)

    def test_font_size_slider_updates_job_and_spin(self):
        quick = self.window.style_dock.quick
        control = quick.sliders["content.body_size_pt"]
        control.slider.setValue(int(round(7.0 / control.step)))
        self.app.processEvents()
        self.assertAlmostEqual(self.window.job.content.body_size_pt, 7.0, places=3)
        self.assertAlmostEqual(control.spin.value(), 7.0, places=2)
        self.assertIn("Saved:", control.spin.toolTip())

    def test_css_workbench_override_inherit_and_inline_css(self):
        css = self.window.style_dock.css
        css.select_variable("--mdp-ink")
        self.assertEqual(css.current_var, "--mdp-ink")
        css.override_edit.setText("#112233")
        css.apply_override()
        self.app.processEvents()
        self.assertEqual(self.window.job.css.variables.get("--mdp-ink"), "#112233")
        source = " | ".join(css.table.item(row, 3).text() for row in range(css.table.rowCount())
                            if css.table.item(row, 0).text() == "--mdp-ink")
        self.assertIn("Job override", source)
        css.clear_override()
        self.app.processEvents()
        self.assertNotIn("--mdp-ink", self.window.job.css.variables)
        css.search.setText("body-size")
        self.app.processEvents()
        visible = [css.table.item(row, 0).text() for row in range(css.table.rowCount())
                   if not css.table.isRowHidden(row)]
        self.assertTrue(visible)
        self.assertTrue(all("body" in name.lower() or "size" in name.lower() for name in visible))
        css.search.clear()
        css.inline.setPlainText("p { color: red; }")
        css._apply_inline()
        self.app.processEvents()
        self.assertEqual(self.window.job.css.extra_css, "p { color: red; }")

    def test_modules_enable_reorder_remove_and_live_preview(self):
        modules = self.window.style_dock.modules
        modules.add_module("Ruled tables")
        self.app.processEvents()
        self.assertEqual(self.window.job.content.table_rules, "all")
        modules.add_module("Compact tables")
        self.app.processEvents()
        self.assertEqual(modules.enabled_modules(), ["Ruled tables", "Compact tables"])
        self.assertAlmostEqual(self.window.job.content.table_scale, 0.9)
        modules.stack.setCurrentRow(1)
        modules.move_selected(-1)
        self.app.processEvents()
        self.assertEqual(modules.enabled_modules(), ["Compact tables", "Ruled tables"])
        first = modules.stack.item(0)
        from PySide6.QtCore import Qt
        first.setCheckState(Qt.CheckState.Unchecked)
        self.app.processEvents()
        self.assertEqual(modules.enabled_modules(), ["Ruled tables"])
        self.assertAlmostEqual(self.window.job.content.table_scale, 1.0)
        self.assertEqual(self.window.job.content.table_rules, "all")
        modules.stack.setCurrentRow(0)
        modules.remove_selected()
        modules.stack.setCurrentRow(0)
        modules.remove_selected()
        self.app.processEvents()
        self.assertEqual(modules.enabled_modules(), [])
        self.assertNotEqual(self.window.job.content.table_rules, "all")

    def test_workbench_shares_one_editor_session_and_tracks_dirty_state(self):
        dock = self.window.style_dock
        self.assertIs(dock.quick.session, dock.session)
        self.assertIs(dock.css.session, dock.session)
        self.assertIs(dock.modules.session, dock.session)
        self.assertFalse(dock.is_dirty())
        dock.quick.colors["content.accent_color"]._commit("#123456")
        self.app.processEvents()
        self.assertTrue(dock.session.dirty("quick.override.content.accent_color"))
        self.assertTrue(dock.is_dirty())
        dock.quick.capture_saved(self.window.job)
        self.app.processEvents()
        self.assertFalse(dock.session.dirty("quick.override.content.accent_color"))
        dock.css.select_variable("--mdp-ink")
        dock.css.override_edit.setText("#112233")
        dock.css.apply_override()
        self.app.processEvents()
        self.assertTrue(dock.session.dirty("css.override:--mdp-ink"))
        self.assertTrue(dock.is_dirty())
        dock.css.inline.setPlainText("p { color: blue; }")
        dock.css._apply_inline()
        self.app.processEvents()
        self.assertTrue(dock.session.dirty("css.inline"))

    def test_session_undo_redo_restores_quick_css_and_modules(self):
        dock = self.window.style_dock
        dock.quick.colors["content.accent_color"]._commit("#123456")
        self.app.processEvents()
        self.assertEqual(self.window.job.content.accent_color, "#123456")
        self.assertTrue(dock.undo())
        self.app.processEvents()
        self.assertFalse(self.window.job.content.accent_color)
        self.assertTrue(dock.redo())
        self.app.processEvents()
        self.assertEqual(self.window.job.content.accent_color, "#123456")

        dock.css.select_variable("--mdp-ink")
        dock.css.override_edit.setText("#112233")
        dock.css.apply_override()
        self.app.processEvents()
        self.assertEqual(self.window.job.css.variables.get("--mdp-ink"), "#112233")
        self.assertTrue(dock.undo())
        self.app.processEvents()
        self.assertNotIn("--mdp-ink", self.window.job.css.variables)
        self.assertTrue(dock.redo())
        self.app.processEvents()
        self.assertEqual(self.window.job.css.variables.get("--mdp-ink"), "#112233")

        modules = dock.modules
        modules.add_module("Ruled tables")
        self.app.processEvents()
        self.assertEqual(self.window.job.content.table_rules, "all")
        self.assertTrue(dock.undo())
        self.app.processEvents()
        self.assertEqual(modules.enabled_modules(), [])
        self.assertNotEqual(self.window.job.content.table_rules, "all")
        self.assertTrue(dock.redo())
        self.app.processEvents()
        self.assertEqual(modules.enabled_modules(), ["Ruled tables"])
        self.assertEqual(self.window.job.content.table_rules, "all")

    def test_css_workbench_saved_tooltip_reads_the_session_baseline(self):
        css = self.window.style_dock.css
        css.select_variable("--mdp-ink")
        css.override_edit.setText("#112233")
        css._sync_editor_tooltip()
        self.assertIn("Saved override", css.override_edit.toolTip())
        self.assertIn("(inherited)", css.override_edit.toolTip())
        css.override_edit.setText("")
        css._sync_editor_tooltip()
        self.assertEqual(css.override_edit.toolTip(), "Empty = inherit the stylesheet value")

    def _candidates(self):
        jobs = []
        for name, size, accent in (("Warm Academic", 7.0, "#8b3a2f"),
                                   ("Cool Report", 8.0, "#1f3a5f"),
                                   ("Compact Notes", 6.5, "#226644")):
            job = Job.from_dict(self.window.job.to_dict())
            job.content.body_size_pt = size
            job.content.accent_color = accent
            jobs.append({
                "name": name,
                "description": f"A {name} look",
                "rationale": "Balanced type and accent",
                "settings": {"content.body_size_pt": size, "content.accent_color": accent},
                "job": job,
            })
        return jobs

    def test_ai_panel_shows_three_cards_and_expandable_comparison(self):
        panel = self.window.style_dock.ai
        candidates = self._candidates()
        panel.show_candidates(candidates)
        self.app.processEvents()
        self.assertEqual(len(panel.cards), 3)
        self.assertEqual([card.title.text() for card in panel.cards],
                         ["Warm Academic", "Cool Report", "Compact Notes"])
        self.assertFalse(panel.compare_toggle.isHidden())
        self.assertTrue(panel.comparison.isHidden())
        panel.compare_toggle.setChecked(True)
        self.app.processEvents()
        self.assertFalse(panel.comparison.isHidden())
        self.assertEqual(panel.comparison.columnCount(), 4)
        self.assertGreaterEqual(panel.comparison.rowCount(), 2)
        panel.cards[0].apply_button.click()
        self.app.processEvents()
        self.assertAlmostEqual(self.window.job.content.body_size_pt, 7.0)
        self.assertEqual(self.window.job.content.accent_color, "#8b3a2f")
        self.assertIn("Applied AI style", panel.status.text())

    def test_ai_font_suggestion_confirms_and_calls_installer(self):
        from mdprint import fontinstall
        panel = self.window.style_dock.ai
        candidate = self._candidates()[0]
        candidate["settings"]["content.body_font"] = '"Cormorant Garamond", serif'
        candidate["job"].content.body_font = '"Cormorant Garamond", serif'
        panel.confirm_install = lambda family: True
        with patch.object(fontinstall, "suggested_families", return_value=["Cormorant Garamond"]), \
                patch.object(fontinstall, "install_family",
                             return_value={"family": "Cormorant Garamond",
                                           "files": [{"path": "portable.ttf"}],
                                           "system_paths": ["windows.ttf"]}) as installer:
            panel.show_candidates([candidate])
            self.app.processEvents()
            self.assertFalse(panel.cards[0].install_button.isHidden())
            panel.cards[0].install_button.click()
            self.app.processEvents()
            installer.assert_called_once()
            self.assertEqual(candidate["installed_fonts"], ["Cormorant Garamond"])
            self.assertIn("Installed", panel.status.text())

    def test_ai_save_candidate_creates_unique_preset_names(self):
        panel = self.window.style_dock.ai
        candidate = self._candidates()[0]
        panel.save_candidate(candidate)
        self.assertIn("Warm Academic", presets.all_presets())
        panel.save_candidate(candidate)
        self.assertIn("Warm Academic 2", presets.all_presets())
        self.assertIn("Saved AI style preset", panel.status.text())


if __name__ == "__main__":
    unittest.main()
