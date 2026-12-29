"""Consolidated behaviour suite: qt_access (5 original module(s)).
Sources: test_qt_accessibility.py, test_qt_responsive_accessibility.py, test_sidebar_panels.py, test_diagnostics_report_qt.py, test_vivliostyle_panel.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import os
    import tempfile
    from pathlib import Path
    from unittest import mock

    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QWidget

    from mdprint import presets
    from mdprint.qt_gui.accessibility import AccessibilityDialog, accessibility_findings
    from mdprint.qt_gui.shortcuts import ShortcutDialog, action_entries, shortcut_conflicts
    from mdprint.qt_gui.window import MainWindow
    class QtAccessibilityTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtCore import QSettings
            cls.app = QApplication.instance() or QApplication([]); cls.storage = tempfile.TemporaryDirectory()
            cls.addClassCleanup(cls.storage.cleanup); QSettings.setDefaultFormat(QSettings.Format.IniFormat)
            QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.storage.name)
        def setUp(self):
            self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)
            self.env = mock.patch.dict(os.environ, {'MDPRINT_PRESETS': str(self.root / 'presets.json'), 'MDPRINT_LOCKS': str(self.root / 'locks.json'), 'MDPRINT_ACTIVITY': str(self.root / 'activity.jsonl'), 'MDPRINT_PREFS': str(self.root / 'prefs.json')}); self.env.start()
            self.window = MainWindow(presets.default_job())
            self.addCleanup(self.env.stop); self.addCleanup(self.temp.cleanup)
            self.addCleanup(self._clear_shared_prefs)
        def _clear_shared_prefs(self):
            from PySide6.QtCore import QEvent
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
            if app is not None:
                app.removeEventFilter(self.window)
            self.window.close()
            self.window.preferences.clear(); self.window.preferences.sync()
            self.window.deleteLater()
            if app is not None:
                app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
                app.processEvents()
        def test_main_window_interactive_widgets_all_have_names(self):
            findings = accessibility_findings(self.window); self.assertEqual(findings, [], findings)
        def test_accessibility_findings_detect_missing_name_and_dialog_lists_it(self):
            box = QWidget(); edit = QLineEdit(box)
            edit.setAccessibleName(''); labelled = QLineEdit(box)
            labelled.setAccessibleName('Named field'); button = QPushButton('Visible button', box)
            findings = accessibility_findings(box); self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0]['class'], 'QLineEdit'); dialog = AccessibilityDialog(box)
            self.assertEqual(len(dialog.findings), 1); self.assertEqual(dialog.lines.count(), 1)
            self.assertIn('accessible name', dialog.lines.item(0).text()); self.assertEqual(dialog.close_button.text(), 'Close')
            self.assertTrue(button.text()); box.deleteLater()
        def test_shortcut_entries_find_undo_redo_and_no_conflicts(self):
            entries = action_entries(self.window); labels = {entry['label']: entry for entry in entries}
            self.assertIn('Undo', labels); self.assertEqual(labels['Undo']['shortcut'], 'Ctrl+Z')
            self.assertEqual(labels['Redo']['shortcut'], 'Ctrl+Y'); self.assertIn('Keyboard shortcuts…', labels)
            self.assertEqual(shortcut_conflicts(entries), {})
        def test_shortcut_dialog_filters_selects_and_runs_action(self):
            fired = []; action = QAction('Run smoke', self.window)
            action.setShortcut('Ctrl+Alt+T'); action.triggered.connect(lambda: fired.append('ran'))
            entries = [{'menu': 'Test', 'label': 'Run smoke', 'shortcut': 'Ctrl+Alt+T', 'enabled': True, 'checkable': False, 'action': action}, {'menu': 'Test', 'label': 'Other action', 'shortcut': '', 'enabled': True, 'checkable': False, 'action': action}]; self.assertEqual(shortcut_conflicts(entries), {})
            dialog = ShortcutDialog(entries); self.assertEqual(dialog.table.rowCount(), 2)
            self.assertGreaterEqual(dialog.menu_filter.count(), 2); self.assertIn('2 actions', dialog.count_label.text())
            dialog.copy_button.click(); self.assertIn('mdprint keyboard cheat-sheet', self.app.clipboard().text())
            self.assertIn('Copied 2 shortcuts', dialog.count_label.text())
            dialog.filter.setText('smoke'); self.assertEqual(dialog.table.rowCount(), 1)
            dialog.table.selectRow(0); self.assertTrue(dialog.run_button.isEnabled())
            dialog.run_button.click(); self.assertEqual(fired, ['ran'])
            self.assertEqual(dialog.warning.text(), 'No duplicate shortcuts found.')
        def test_shortcut_conflicts_are_reported_in_dialog(self):
            action = QAction('A', self.window); entries = [{'menu': 'M', 'label': 'First', 'shortcut': 'Ctrl+K', 'enabled': True, 'checkable': False, 'action': action}, {'menu': 'M', 'label': 'Second', 'shortcut': 'Ctrl+K', 'enabled': True, 'checkable': False, 'action': action}]
            conflicts = shortcut_conflicts(entries); self.assertEqual(list(conflicts), ['Ctrl+K'])
            dialog = ShortcutDialog(entries); self.assertIn('Shortcut conflicts', dialog.warning.text())
            self.assertIn('First', dialog.warning.text())
        def test_window_opens_shortcuts_and_accessibility_dialogs(self):
            seen = []
            def inspect(dialog):
                seen.append((dialog.table.rowCount(), dialog.warning.text())); return 0
            with mock.patch.object(ShortcutDialog, 'exec', new=inspect):
                self.window.show_shortcuts()
            self.assertEqual(len(seen), 1); self.assertGreater(seen[0][0], 20)
            self.assertEqual(seen[0][1], 'No duplicate shortcuts found.'); shown = []
            def inspect_access(dialog):
                shown.append((dialog.windowTitle(), len(dialog.findings))); return 0
            with mock.patch.object(AccessibilityDialog, 'exec', new=inspect_access):
                self.window.show_accessibility()
            self.assertEqual(shown, [('Accessibility check', 0)], shown)
        def test_extra_panels_registered_and_css_workspace_is_own_panel(self):
            from PySide6.QtCore import Qt
            self.assertEqual(len(self.window.EXTRA_TITLES), 13)
            self.assertEqual(set(self.window.extra_panels), {'css_workspace', 'outline', 'findings', 'history', 'swatches', 'notes', 'ai_prompts', 'patterns', 'fonts', 'presets', 'calculator', 'print_queue', 'diagnostics'})
            panel = self.window.extra_panels['css_workspace']; dock = self.window.extra_docks['css_workspace']
            self.assertEqual(panel.objectName(), 'css_workspace_panel'); self.assertEqual([panel.tabs.tabText(i) for i in range(panel.tabs.count())], ['Variables', 'Inline CSS', 'StyleBot'])
            self.assertEqual(dock.objectName(), 'extra_css_workspace_dock'); self.assertTrue(dock.allowedAreas() == Qt.DockWidgetArea.AllDockWidgetAreas)
            self.assertTrue(dock.features() & dock.DockWidgetFeature.DockWidgetMovable); self.assertTrue(dock.isHidden())
            shown = self.window.show_extra_panel('css_workspace'); self.assertIs(shown, dock); self.assertFalse(dock.isHidden())
            self.window.show(); self.app.processEvents()
            self.assertIn(dock, self.window.tabifiedDockWidgets(self.window.settings_dock))
            panel.inline.setPlainText('p { color: #123456; }'); panel.apply_inline.click()
            self.assertEqual(self.window.job.css.extra_css, 'p { color: #123456; }')
            self.assertFalse(self.window.show_extra_panel('outline').isHidden())
            actions = [action for action in self.window.findChildren(QAction) if action.text() in {title for _, title in self.window.EXTRA_TITLES}]
            self.assertEqual(len(actions), 13)

        def test_variant1_total_cockpit_layout_stacks_rails_and_dedicates_css_workspace(self):
            from PySide6.QtWidgets import QApplication
            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.apply_variant_layout('v1'), 'v1')
            self.assertEqual(self.window.active_variant, 'v1')
            QApplication.processEvents()
            docks = self.window.workspace_docks
            self.assertEqual(self.window.variant1_action.text(), 'Variant 1 · Total Cockpit 4K')
            with self.assertRaises(ValueError):
                self.window.apply_variant_layout('missing')
            documents, outline = docks['documents'], docks['outline']
            imposition, findings = docks['imposition'], docks['findings']
            css, settings, history = docks['css_workspace'], docks['settings'], docks['history']
            blocks, swatches = docks['blocks'], docks['swatches']
            style, inspect, notes = docks['style'], docks['inspect'], docks['notes']
            self.assertEqual(documents.geometry().x(), outline.geometry().x())
            self.assertGreater(outline.geometry().y(), documents.geometry().y())
            self.assertEqual(imposition.geometry().x(), findings.geometry().x())
            self.assertGreater(findings.geometry().y(), imposition.geometry().y())
            self.assertEqual(settings.geometry().x(), history.geometry().x())
            self.assertGreater(history.geometry().y(), settings.geometry().y())
            self.assertEqual(blocks.geometry().x(), swatches.geometry().x())
            self.assertGreater(swatches.geometry().y(), blocks.geometry().y())
            self.assertEqual(inspect.geometry().x(), notes.geometry().x())
            self.assertGreater(notes.geometry().y(), inspect.geometry().y())
            for dock in (css, settings, blocks, style, inspect):
                self.assertTrue(dock.isVisible(), dock.objectName())
            self.assertLess(css.geometry().x(), settings.geometry().x())
            self.assertLess(settings.geometry().x(), blocks.geometry().x())
            self.assertLess(blocks.geometry().x(), style.geometry().x())
            self.assertLess(style.geometry().x(), inspect.geometry().x())
            self.assertNotIn(css, self.window.tabifiedDockWidgets(settings))
            self.assertGreaterEqual(style.geometry().height(), css.geometry().height() - 6)
            for key in ('outline', 'findings', 'history', 'swatches', 'notes', 'patterns', 'fonts', 'presets', 'calculator', 'print_queue', 'diagnostics', 'ai_prompts'):
                self.assertFalse(self.window.extra_docks[key].isHidden(), key)
            self.assertIn(self.window.extra_docks['patterns'], self.window.tabifiedDockWidgets(blocks))
            self.assertIn(self.window.extra_docks["fonts"], self.window.tabifiedDockWidgets(swatches))

        def test_variant2_command_center_matrix_positions_matrix_columns(self):
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.apply_variant_layout("v2"), "v2")
            self.assertEqual(self.window.active_variant, "v2")
            self.assertEqual(self.window.variant2_action.text(), "Variant 2 · Command Center Matrix")
            QApplication.processEvents()
            docks = self.window.workspace_docks
            css, history = docks["css_workspace"], docks["history"]
            settings, swatches = docks["settings"], docks["swatches"]
            blocks, gallery = docks["blocks"], docks["gallery"]
            style, inspect, notes = docks["style"], docks["inspect"], docks["notes"]
            self.assertEqual(css.geometry().x(), history.geometry().x())
            self.assertGreater(history.geometry().y(), css.geometry().y())
            self.assertEqual(settings.geometry().x(), swatches.geometry().x())
            self.assertGreater(swatches.geometry().y(), settings.geometry().y())
            self.assertEqual(blocks.geometry().x(), gallery.geometry().x())
            self.assertGreater(gallery.geometry().y(), blocks.geometry().y())
            self.assertEqual(inspect.geometry().x(), notes.geometry().x())
            self.assertGreater(notes.geometry().y(), inspect.geometry().y())
            for dock in (css, settings, blocks, style, inspect):
                self.assertTrue(dock.isVisible(), dock.objectName())
            self.assertLess(css.geometry().x(), settings.geometry().x())
            self.assertLess(settings.geometry().x(), blocks.geometry().x())
            self.assertLess(blocks.geometry().x(), style.geometry().x())
            self.assertLess(style.geometry().x(), inspect.geometry().x())
            self.assertGreater(style.geometry().height(), swatches.geometry().height())
            self.assertIn(self.window.extra_docks["patterns"], self.window.tabifiedDockWidgets(blocks))
            self.assertIn(self.window.extra_docks["fonts"], self.window.tabifiedDockWidgets(swatches))
            self.assertIn(self.window.extra_docks["print_queue"], self.window.tabifiedDockWidgets(history))
            self.assertEqual(self.window.apply_variant_layout("v1"), "v1")
            self.assertEqual(self.window.active_variant, "v1")

        def test_variant5_dense_asset_atlas_positions_atlas_tiles(self):
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.apply_variant_layout("v5"), "v5")
            self.assertEqual(self.window.active_variant, "v5")
            self.assertEqual(self.window.variant5_action.text(), "Variant 5 · Dense Asset Atlas")
            QApplication.processEvents()
            docks = self.window.workspace_docks
            documents, outline = docks["documents"], docks["outline"]
            imposition, findings = docks["imposition"], docks["findings"]
            css, settings, swatches = docks["css_workspace"], docks["settings"], docks["swatches"]
            style, gallery = docks["style"], docks["gallery"]
            blocks, inspect = docks["blocks"], docks["inspect"]
            modules, history, notes = docks["modules"], docks["history"], docks["notes"]
            self.assertEqual(documents.geometry().x(), outline.geometry().x())
            self.assertGreater(outline.geometry().y(), documents.geometry().y())
            self.assertEqual(imposition.geometry().x(), findings.geometry().x())
            self.assertGreater(findings.geometry().y(), imposition.geometry().y())
            self.assertEqual(settings.geometry().x(), swatches.geometry().x())
            self.assertGreater(swatches.geometry().y(), settings.geometry().y())
            self.assertEqual(style.geometry().x(), gallery.geometry().x())
            self.assertGreater(gallery.geometry().y(), style.geometry().y())
            self.assertEqual(blocks.geometry().x(), inspect.geometry().x())
            self.assertGreater(inspect.geometry().y(), blocks.geometry().y())
            self.assertEqual(history.geometry().x(), notes.geometry().x())
            self.assertGreater(notes.geometry().y(), history.geometry().y())
            for dock in (css, settings, style, blocks, history):
                self.assertTrue(dock.isVisible(), dock.objectName())
            self.assertLess(css.geometry().x(), settings.geometry().x())
            self.assertLess(settings.geometry().x(), style.geometry().x())
            self.assertLess(style.geometry().x(), blocks.geometry().x())
            self.assertLess(blocks.geometry().x(), history.geometry().x())
            self.assertGreater(css.geometry().height(), style.geometry().height())
            self.assertNotIn(css, self.window.tabifiedDockWidgets(settings))
            self.assertIn(modules, self.window.tabifiedDockWidgets(history))
            self.assertIn(self.window.extra_docks["print_queue"], self.window.tabifiedDockWidgets(history))
            self.assertIn(self.window.extra_docks["patterns"], self.window.tabifiedDockWidgets(blocks))
            self.assertIn(self.window.extra_docks["ai_prompts"], self.window.tabifiedDockWidgets(inspect))
            for key in ("outline", "findings", "history", "swatches", "notes", "patterns", "fonts", "presets", "calculator", "print_queue", "diagnostics", "ai_prompts", "css_workspace"):
                self.assertFalse(self.window.extra_docks[key].isHidden(), key)
            self.assertEqual(self.window.apply_variant_layout("v2"), "v2")
            self.assertEqual(self.window.apply_variant_layout("v1"), "v1")

        def test_workbench_workspace_selector_and_control_center(self):
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            combo = self.window.workspace_combo
            self.assertEqual(combo.accessibleName(), "Workspace layout")
            self.assertEqual(
                [combo.itemText(i) for i in range(combo.count())],
                ["Standard", "Proof", "Print check", "Variant 1 · Total Cockpit 4K", "Variant 2 · Command Center Matrix", "Variant 5 · Dense Asset Atlas"],
            )
            self.assertEqual(self.window.workbench_controls.objectName(), "workbenchControls")
            self.assertEqual(self.window.workbench_controls.accessibleName(), "Workbench control center")
            self.assertTrue(self.window.style_dock.isAncestorOf(self.window.workbench_controls))
            self.assertTrue(self.window.ws_all_button.accessibleName())
            self.assertTrue(self.window.ws_lock_button.accessibleName())
            self.assertTrue(self.window.ws_css_button.accessibleName())
            self.assertEqual(self.window.select_workspace("Variant 2 · Command Center Matrix"), "v2")
            QApplication.processEvents()
            self.assertEqual(self.window.active_variant, "v2")
            self.assertEqual(combo.currentText(), "Variant 2 · Command Center Matrix")
            self.assertEqual(self.window.preferences.value("workspace_variant"), "Variant 2 · Command Center Matrix")
            self.assertEqual(self.window.select_workspace("Variant 5 · Dense Asset Atlas"), "v5")
            self.assertEqual(combo.currentText(), "Variant 5 · Dense Asset Atlas")
            self.assertEqual(self.window.select_workspace("Standard"), "Standard")
            self.assertIsNone(self.window.active_variant)
            self.assertEqual(combo.currentText(), "Standard")
            self.assertEqual(self.window.preferences.value("workspace_variant"), "")
            self.window.ws_lock_button.click()
            self.assertTrue(self.window.layout_locked)
            self.assertTrue(self.window.lock_layout_action.isChecked())
            self.window.ws_lock_button.click()
            self.assertFalse(self.window.layout_locked)
            self.window.extra_docks["css_workspace"].hide()
            self.window.ws_css_button.click()
            self.assertFalse(self.window.extra_docks["css_workspace"].isHidden())
            self.window.ws_all_button.click()
            self.assertTrue(all(not dock.isHidden() for dock in self.window.extra_docks.values()))

        def test_variant_layout_persists_search_focus_and_resize(self):
            from PySide6.QtWidgets import QApplication

            from mdprint.qt_gui import workspace_layouts as ui
            from mdprint.qt_gui.window import MainWindow

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.select_workspace("Variant 5 · Dense Asset Atlas"), "v5")
            QApplication.processEvents()
            self.assertIsNotNone(self.window.preferences.value("workspace_autosave/state"))
            self.assertEqual(self.window.active_variant, "v5")
            # Save a named workspace from the variant and restore it from another variant.
            saved_name = ui.save_current(self.window, "V5 atlas snapshot", self.window.preferences)
            self.assertEqual(saved_name, "V5 atlas snapshot")
            self.window.apply_variant_layout("v2")
            QApplication.processEvents()
            ui.restore(self.window, saved_name, self.window.preferences)
            QApplication.processEvents()
            self.assertTrue(self.window.workspace_docks["css_workspace"].isVisible())
            # Outline panel search filters headings and exposes page jump data.
            md = Path(self.temp.name) / "outline.md"
            md.write_text("# Alpha\n## Beta\n# Gamma\n", encoding="utf-8")
            outline = self.window.extra_panels["outline"]
            outline.refresh(type("J", (), {"inputs": [str(md)]})())
            self.assertEqual(outline.items.count(), 3)
            outline.search.setText("beta")
            QApplication.processEvents()
            self.assertEqual([outline.items.item(i).isHidden() for i in range(3)], [True, False, True])
            outline.search.setText("")
            # CSS Workspace opens, switches tabs and applies inline CSS.
            self.window.show_extra_panel("css_workspace")
            css_panel = self.window.extra_panels["css_workspace"]
            css_panel.tabs.setCurrentIndex(1)
            css_panel.inline.setPlainText("p { color: #654321; }")
            css_panel.apply_inline.click()
            self.assertEqual(self.window.job.css.extra_css, "p { color: #654321; }")
            self.assertEqual(css_panel.tabs.currentIndex(), 1)
            # Layout reflows at a smaller window size without collapsing dedicated columns.
            self.window.resize(1280, 760)
            self.window.select_workspace("Variant 2 · Command Center Matrix")
            QApplication.processEvents()
            self.assertGreater(self.window.workspace_docks["css_workspace"].width(), 0)
            self.assertGreater(self.window.workspace_docks["proof"].width(), 0)
            # A fresh window restores the autosaved variant layout and selector state.
            second = MainWindow(presets.default_job())
            self.addCleanup(second.deleteLater)
            second.resize(1600, 900)
            second.show()
            QApplication.processEvents()
            try:
                self.assertEqual(second.active_variant, self.window.active_variant)
                self.assertEqual(second.workspace_combo.currentText(), "Variant 2 · Command Center Matrix")
                self.assertTrue(second.workspace_docks["css_workspace"].isVisible())
            finally:
                second.close()

        def test_dock_tabs_on_top_bigger_drop_zones_and_multicolumn_sidebars(self):
            from PySide6.QtCore import Qt
            from PySide6.QtWidgets import QApplication, QTabWidget

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            for area in (Qt.DockWidgetArea.LeftDockWidgetArea, Qt.DockWidgetArea.RightDockWidgetArea, Qt.DockWidgetArea.BottomDockWidgetArea, Qt.DockWidgetArea.TopDockWidgetArea):
                self.assertEqual(self.window.tabPosition(area), QTabWidget.TabPosition.North)
            self.assertTrue(self.window.isDockNestingEnabled())
            self.assertTrue(self.window.dockOptions() & self.window.DockOption.AllowNestedDocks)
            overlay = self.window.drop_overlay
            self.assertTrue(overlay.isHidden())
            self.assertEqual(overlay.objectName(), "dropZonesOverlay")
            self.assertEqual(overlay.accessibleName(), "Dock drop areas overlay")
            labels = [label for label, _rect in overlay.zones()]
            self.assertIn("Left column 1", labels)
            self.assertIn("Left column 2", labels)
            self.assertIn("Right column 1", labels)
            self.assertIn("Right column 2", labels)
            self.assertIn("Tab into current group", labels)
            self.window.show_drop_areas()
            QApplication.processEvents()
            self.assertTrue(overlay.isVisible())
            self.assertTrue(overlay.active)
            self.window.hide_drop_areas()
            self.assertTrue(overlay.isHidden())
            self.assertFalse(overlay.active)
            self.assertTrue(self.window._is_dock_drag_source(self.window.style_dock))
            self.assertFalse(self.window._is_dock_drag_source(self.window.documents_panel))
            self.assertGreaterEqual(self.window.style_dock.tabs.tabBar().height(), 20)
            self.assertNotEqual(self.window.documents_dock.geometry().x(), self.window.imposition_dock.geometry().x())

        def test_tab_extras_overflow_pin_rename_badge(self):
            from unittest import mock

            from PySide6.QtCore import Qt
            from PySide6.QtTest import QTest
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            bar = self.window._tab_bar_for("right")
            self.assertIsNotNone(bar)
            self.assertGreaterEqual(bar.count(), 2)
            self.window.set_tab_badge("right", "settings", 3)
            self.assertIn("3", self.window._tab_bar_for("right").tabText(0))
            self.window.rename_tab("right", "settings", "Cockpit")
            self.assertIn("Cockpit", self.window._tab_bar_for("right").tabText(0))
            self.window.pin_tab("right", "settings", False)
            self.assertNotIn("⚑", self.window._tab_bar_for("right").tabText(0))
            self.window.pin_tab("right", "settings", True)
            self.assertIn("⚑", self.window._tab_bar_for("right").tabText(0))
            self.assertEqual(self.window.tab_badges("right").get("settings"), 3)
            menu = self.window._tab_menu("right")
            self.assertIsNotNone(menu)
            labels = [action.text() for action in menu.actions()]
            self.assertTrue(any("Cockpit" in label for label in labels))
            self.assertIn("Rename tab…", labels)
            self.assertIn("Set badge count…", labels)
            button = self.window.tab_overflow_buttons["right"]
            self.assertEqual(button.text(), "⌄")
            self.assertTrue(button.accessibleName())
            with mock.patch("mdprint.qt_gui.tab_extras.QInputDialog.getText", return_value=("Rewritten", True)):
                self.window._prompt_rename_tab("right", 0, bar)
                QApplication.processEvents()
            self.assertIn("Rewritten", self.window._tab_bar_for("right").tabText(0))
            self.assertIsNotNone(self.window.preferences.value("tabs/names"))
            self.assertIsNotNone(self.window.preferences.value("tabs/badges"))

        def test_drop_overlay_panel_preview_modifiers_snap_and_escape(self):
            from PySide6.QtCore import QEvent, QPoint, Qt
            from PySide6.QtGui import QKeyEvent
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            overlay = self.window.drop_overlay
            center = self.window.mapToGlobal(self.window.rect().center())
            self.window.show_drop_areas(center, source="Notes")
            QApplication.processEvents()
            self.assertTrue(overlay.active)
            self.assertEqual(overlay.source_title, "Notes")
            self.assertEqual(overlay.mode, "dock")
            self.assertIn(overlay.snap_ratio, (0.25, 0.5, 0.75))
            self.assertFalse(overlay.preview_rect().isEmpty())
            self.assertIn("Shift", overlay.modifier_hint)
            self.assertIn("Ctrl", overlay.modifier_hint)
            self.assertIn("Esc", overlay.modifier_hint)
            self.assertIn("Dock into column", overlay.active_modifier_hint())
            width = overlay.width()
            # Left column, near left edge -> 25% snap with Shift (new column).
            left_edge = overlay.mapToGlobal(QPoint(int(width * 0.03), overlay.height() // 2))
            overlay.move_drag(left_edge, Qt.KeyboardModifier.ShiftModifier)
            self.assertEqual(overlay.mode, "new_column")
            self.assertEqual(overlay.hover_label, "Left column 1")
            self.assertEqual(overlay.snap_ratio, 0.25)
            self.assertIn("New column", overlay.active_modifier_hint())
            self.assertIn("25%", overlay.active_modifier_hint())
            left_preview = overlay.preview_rect()
            self.assertGreater(left_preview.width(), 0)
            # Right column, near outer edge -> 75% snap with Ctrl (add as tab).
            right_edge = overlay.mapToGlobal(QPoint(int(width * 0.96), overlay.height() // 2))
            overlay.move_drag(right_edge, Qt.KeyboardModifier.ControlModifier)
            self.assertEqual(overlay.mode, "tab")
            self.assertEqual(overlay.hover_label, "Right column 2")
            self.assertEqual(overlay.snap_ratio, 0.75)
            self.assertIn("Add as tab", overlay.active_modifier_hint())
            self.assertFalse(overlay.preview_rect().isEmpty())
            # Centre, midpoint -> 50% dock preview.
            mid = overlay.mapToGlobal(QPoint(width // 2, overlay.height() // 2))
            overlay.move_drag(mid, Qt.KeyboardModifier.NoModifier)
            self.assertEqual(overlay.mode, "dock")
            self.assertEqual(overlay.hover_label, "Center / tab group")
            self.assertEqual(overlay.snap_ratio, 0.5)
            # Escape cancels the overlay.
            QApplication.sendEvent(self.window, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
            QApplication.processEvents()
            self.assertFalse(overlay.active)
            self.assertTrue(overlay.isHidden())

        def test_sidebar_column_controls_presets_fit_and_persistence(self):
            from PySide6.QtCore import QSettings
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertGreaterEqual(self.window.sidebar_column_count("left"), 2)
            self.assertGreaterEqual(self.window.sidebar_column_count("right"), 3)
            menu = self.window.sidebar_menu("right")
            top_labels = [action.text() for action in menu.actions()]
            self.assertIn("Columns", top_labels)
            self.assertIn("Width preset", top_labels)
            self.assertIn("Fit columns", top_labels)
            self.assertIn("Remember widths", top_labels)
            columns_menu = menu.actions()[0].menu()
            self.assertEqual([action.text() for action in columns_menu.actions()], ["1 column", "2 columns", "3 columns"])
            preset_menu = menu.actions()[1].menu()
            self.assertEqual([action.text() for action in preset_menu.actions()], ["Narrow", "Balanced", "Wide"])
            self.assertEqual(self.window.set_sidebar_columns("right", 2), 2)
            self.assertEqual(self.window.sidebar_column_count("right"), 2)
            self.assertEqual(str(self.window.preferences.value("sidebars/right/columns")), "2")
            self.assertEqual(self.window.apply_sidebar_width_preset("right", "wide"), "wide")
            self.assertEqual(str(self.window.preferences.value("sidebars/right/preset")), "wide")
            anchors = self.window._sidebar_anchors("right")
            self.assertEqual(len(anchors), 2)
            self.assertTrue(any(anchor.width() >= 250 for anchor in anchors))
            fit_width = self.window.fit_sidebar_columns("right")
            self.assertGreater(fit_width, 100)
            self.window.remember_sidebar_widths("right")
            self.assertTrue(str(self.window.preferences.value("sidebars/widths", "")).strip())
            self.assertEqual(self.window.set_sidebar_columns("right", 1), 1)
            self.assertEqual(self.window.sidebar_column_count("right"), 1)
            self.assertEqual(self.window.set_sidebar_columns("right", 3), 3)
            self.assertEqual(self.window.sidebar_column_count("right"), 3)
            # Persist column count and widths into a fresh window.
            prefs = self.window.preferences
            prefs.setValue("sidebars/right/columns", 2)
            prefs.setValue("sidebars/right/preset", "wide")
            for key in ("workspace_autosave/state", "workspace_autosave/clean"):
                prefs.remove(key)
            prefs.sync()
            second = MainWindow(presets.default_job())
            self.addCleanup(second.deleteLater)
            second.resize(1600, 900)
            second.show()
            from PySide6.QtTest import QTest
            QTest.qWait(30)
            QApplication.processEvents()
            try:
                self.assertEqual(second._sidebar_columns_pref.get("right"), 2)
                self.assertEqual(second._sidebar_presets.get("right"), "wide")
                self.assertTrue(str(second.preferences.value("sidebars/widths", "")).strip())
            finally:
                second.close()
            for key in ("sidebars/right/columns", "sidebars/right/preset", "sidebars/widths", "sidebars/left/columns"):
                prefs.remove(key)
            prefs.sync()

        def test_command_palette_ctrl_k_fuzzy_kinds_keyboard_and_recent(self):
            from PySide6.QtCore import Qt
            from PySide6.QtTest import QTest
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            action = self.window.command_palette_action
            self.assertEqual(action.text(), "Command palette…")
            self.assertEqual(action.shortcut().toString(), "Ctrl+K")
            palette = self.window.show_command_palette()
            QApplication.processEvents()
            self.assertTrue(palette.isVisible())
            self.assertEqual(palette.accessibleName(), "Command palette")
            self.assertEqual(palette.search.accessibleName(), "Search commands and settings")
            self.assertEqual(palette.results.accessibleName(), "Command palette results")
            kinds = {entry["kind"] for entry in palette._entries}
            self.assertEqual(kinds, {"Open", "Go", "Switch", "Run"})
            self.assertTrue(any(entry["title"] == "CSS Workspace" and entry["kind"] == "Open" for entry in palette._entries))
            palette.search.setText("body size")
            labels = [palette.results.item(i).text() for i in range(palette.results.count())]
            self.assertTrue(any("Body size (pt)" in label for label in labels), labels[:5])
            palette.search.setText("variant 5")
            labels = [palette.results.item(i).text() for i in range(palette.results.count())]
            self.assertTrue(any(label.startswith("Switch · Variant 5") for label in labels))
            palette.search.setText("lock layout")
            labels = [palette.results.item(i).text() for i in range(palette.results.count())]
            self.assertTrue(any(label.startswith("Run · Lock layout") for label in labels))
            # Keyboard navigation moves selection; Enter runs.
            row_before = palette.results.currentRow()
            QTest.keyClick(palette.search, Qt.Key.Key_Down)
            QApplication.processEvents()
            if palette.results.count() > 1:
                self.assertNotEqual(palette.results.currentRow(), row_before)
            palette.search.setText("variant 2")
            QApplication.processEvents()
            switch_row = next(
                i for i in range(palette.results.count())
                if palette.results.item(i).text().startswith("Switch · Variant 2")
            )
            palette.results.setCurrentRow(switch_row)
            QTest.keyClick(palette.search, Qt.Key.Key_Return)
            QApplication.processEvents()
            self.assertEqual(self.window.active_variant, "v2")
            recent = self.window.preferences.value("command_palette/recent", [])
            self.assertTrue(any("workspace:Variant 2 · Command Center Matrix" in str(item) for item in recent))
            palette2 = self.window.show_command_palette()
            QApplication.processEvents()
            self.assertIn("Variant 2", palette2.results.item(0).text())
            palette2.reject()

        def test_tab_density_compact_comfortable_large_independent_from_row_density(self):
            from PySide6.QtWidgets import QApplication

            from mdprint.qt_gui import theme

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.tab_size(), "comfortable")
            self.assertEqual([a.text() for a in self.window.tab_size_menu.actions()], ["Compact", "Comfortable", "Large"])
            heights = {}
            for name in ("compact", "comfortable", "large"):
                self.assertEqual(self.window.set_tab_size(name), name)
                QApplication.processEvents()
                self.assertEqual(str(self.window.preferences.value("tab_size")), name)
                self.assertEqual(QApplication.instance().property("mdprint_tab_size"), name)
                self.assertEqual(self.window.tab_size_actions[name].isChecked(), True)
                sheet = QApplication.instance().styleSheet()
                self.assertIn("QTabBar::tab", sheet)
                heights[name] = self.window.style_dock.tabs.tabBar().sizeHint().height()
                self.assertEqual(
                    self.window.preview.tabs.tabBar().sizeHint().height(),
                    self.window.style_dock.tabs.tabBar().sizeHint().height(),
                )
            self.assertLess(heights["compact"], heights["comfortable"])
            self.assertLess(heights["comfortable"], heights["large"])
            self.window.set_tab_size("large")
            theme.set_density("compact", QApplication.instance())
            self.assertEqual(QApplication.instance().property("mdprint_tab_size"), "large")
            self.assertIn("font-size: 15px", QApplication.instance().styleSheet())
            self.window.set_tab_size("comfortable")

        def test_workspace_hotkeys_hud_and_undo_stack(self):
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.workspace_standard_action.shortcut().toString(), "Alt+0")
            self.assertEqual(self.window.variant1_action.shortcut().toString(), "Alt+1")
            self.assertEqual(self.window.variant2_action.shortcut().toString(), "Alt+2")
            self.assertEqual(self.window.variant5_action.shortcut().toString(), "Alt+5")
            self.assertEqual(self.window.workspace_undo_action.shortcut().toString(), "Ctrl+Alt+Z")
            self.assertEqual(self.window.workspace_undo_depth(), 0)
            self.assertFalse(self.window.workspace_undo_action.isEnabled())
            self.assertEqual(self.window.select_workspace("Variant 1 · Total Cockpit 4K"), "v1")
            QApplication.processEvents()
            self.assertEqual(self.window.active_variant, "v1")
            self.assertTrue(self.window.workspace_hud.isVisible())
            self.assertIn("Variant 1", self.window.workspace_hud.text())
            self.assertEqual(self.window.workspace_hud.accessibleName(), "Workspace change HUD")
            self.assertEqual(self.window.workspace_undo_depth(), 1)
            self.assertTrue(self.window.workspace_undo_action.isEnabled())
            self.assertEqual(self.window.select_workspace("Standard"), "Standard")
            QApplication.processEvents()
            self.assertEqual(self.window.active_variant, None)
            self.assertIn("Standard", self.window.workspace_hud.text())
            self.assertEqual(self.window.workspace_undo_depth(), 2)
            self.assertTrue(self.window.undo_workspace_change())
            QApplication.processEvents()
            self.assertEqual(self.window.active_variant, "v1")
            self.assertIn("Variant 1", self.window.workspace_combo.currentText())
            self.assertEqual(self.window.workspace_undo_depth(), 1)
            self.assertTrue(self.window.undo_workspace_change())
            QApplication.processEvents()
            self.assertEqual(self.window.active_variant, None)
            self.assertIn("Standard", self.window.workspace_combo.currentText())
            self.assertEqual(self.window.workspace_undo_depth(), 0)
            self.assertFalse(self.window.workspace_undo_action.isEnabled())
            # Direct hotkey actions also show the HUD and push undo state.
            self.window.variant2_action.trigger()
            QApplication.processEvents()
            self.assertEqual(self.window.active_variant, "v2")
            self.assertIn("Variant 2", self.window.workspace_hud.text())
            self.window.workspace_standard_action.trigger()
            QApplication.processEvents()
            self.assertEqual(self.window.active_variant, None)
            self.assertIn("Standard", self.window.workspace_hud.text())
            self.assertTrue(self.window.undo_workspace_change())
            QApplication.processEvents()
            self.assertEqual(self.window.active_variant, "v2")
            self.window.hide_workspace_hud()

        def test_dock_minimap_model_live_preview_and_double_click_standard(self):
            from PySide6.QtCore import QPoint, Qt
            from PySide6.QtTest import QTest
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.select_workspace("Variant 2 · Command Center Matrix"), "v2")
            QApplication.processEvents()
            self.window.hide_workspace_hud()
            overlay = self.window.drop_overlay
            self.window.show_drop_areas(self.window.mapToGlobal(self.window.rect().center()), source="Notes")
            QApplication.processEvents()
            self.assertTrue(overlay.active)
            minimap = overlay.minimap_rect()
            self.assertFalse(minimap.isEmpty())
            self.assertTrue(overlay.rect().contains(minimap))
            self.assertIn("double-click resets to Standard", overlay.minimap_help)
            model = overlay.minimap_model()
            self.assertEqual(model["title"], overlay.minimap_help)
            self.assertGreaterEqual(len(model["columns"]), 3)
            blocks = [block for column in model["columns"] for block in column["blocks"]]
            self.assertGreaterEqual(len(blocks), 5)
            self.assertEqual(len(model["tree"]), len(model["columns"]))
            self.assertTrue(all(isinstance(line, str) and line for line in model["tree"]))
            self.assertFalse(model["proposed"].isEmpty())
            self.assertTrue(overlay.rect().contains(model["proposed"]))
            # Live move updates proposed slot + mode + ratio.
            left = overlay.mapToGlobal(QPoint(int(overlay.width() * 0.03), overlay.height() // 2))
            overlay.move_drag(left, Qt.KeyboardModifier.ShiftModifier)
            QApplication.processEvents()
            moved = overlay.minimap_model()
            self.assertEqual(moved["mode"], "new_column")
            self.assertEqual(moved["ratio"], 0.25)
            self.assertNotEqual(moved["proposed"], model["proposed"])
            # Double-click on the minimap resets to Standard.
            center = overlay.mapTo(self.window, minimap.center())
            QTest.mouseDClick(self.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center)
            QApplication.processEvents()
            QApplication.processEvents()
            self.assertEqual(self.window.workspace_combo.currentText(), "Standard")
            self.assertIsNone(self.window.active_variant)
            self.assertFalse(overlay.active)
            self.assertTrue(overlay.isHidden())
            self.assertTrue(self.window.reset_workspace_from_minimap())
            self.window.hide_workspace_hud()

        def test_contextual_properties_follow_setting_block_css_and_jump(self):
            import types

            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            panel = self.window.contextual_panel
            self.assertEqual(panel.accessibleName(), "Contextual Properties and Quick Edit")
            self.assertEqual(self.window.contextual_action.text(), "Properties")
            self.assertTrue(self.window.contextual_dock.isHidden())
            self.window.contextual_action.trigger()
            QApplication.processEvents()
            self.assertFalse(self.window.contextual_dock.isHidden())
            row = self.window.settings.rows["content.body_size_pt"]
            row.control.setFocus()
            QApplication.processEvents()
            self.assertEqual(panel.context_kind, "setting")
            self.assertIn("Body size", panel.title_label.text())
            self.assertIn("content.body_size_pt", panel.editors)
            editor = panel.editors["content.body_size_pt"]
            editor.setText("13")
            QApplication.processEvents()
            self.assertEqual(self.window.job.content.body_size_pt, 13.0)
            self.assertEqual(row.control.text(), "13.0")
            panel.jump_css_button.click()
            QApplication.processEvents()
            css_dock = self.window.extra_docks["css_workspace"]
            css_panel = self.window.extra_panels["css_workspace"]
            self.assertFalse(css_dock.isHidden())
            self.assertEqual(css_panel.tabs.currentIndex(), 0)
            # CSS variable selection in the CSS Workspace feeds the contextual panel.
            self.window.job.css.variables["--mdp-ink"] = "#112233"
            css_panel.refresh(self.window.job)
            QApplication.processEvents()
            css_panel.table.selectRow(0)
            QApplication.processEvents()
            self.assertEqual(panel.context_kind, "css_variable")
            self.assertEqual(panel.context_key, "--mdp-ink")
            self.assertIn("--mdp-ink", panel.variables_list.item(0).text())
            panel.variable_editor.setText("#445566")
            QApplication.processEvents()
            self.assertEqual(self.window.job.css.variables["--mdp-ink"], "#445566")
            self.assertIn("Job overrides: 1", panel.overrides_label.text())
            panel.jump_css_button.click()
            QApplication.processEvents()
            self.assertEqual(css_panel.tabs.currentIndex(), 0)
            # Block context + StyleBot quick edits + jump to StyleBot tab.
            self.assertTrue(panel.show_block_context("h2", "Heading 2"))
            self.assertEqual(panel.context_kind, "block")
            self.assertEqual(panel.context_key, "h2")
            self.assertEqual(len(panel.block_editors), 24)
            self.assertTrue(panel.block_actions.isVisible())
            panel.block_editors["margin-top"].setText("4mm")
            panel.block_editors["margin-top"].editingFinished.emit()
            QApplication.processEvents()
            self.assertIn("h2", self.window.job.css.extra_css)
            self.assertIn("4mm", self.window.job.css.extra_css)
            panel.jump_css_button.click()
            QApplication.processEvents()
            self.assertEqual(css_panel.tabs.currentIndex(), 2)
            # Proof block pick updates the contextual panel immediately.
            self.window._live_block_picked(types.SimpleNamespace(description="Picked heading text"))
            QApplication.processEvents()
            self.assertEqual(panel.context_kind, "block")
            self.assertIn("Picked heading text", panel.detail_label.text())
            panel.clear_context()
            self.assertEqual(panel.context_kind, "none")

        def test_contextual_properties_pinning_batch_preview_and_undo(self):
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.window.contextual_action.trigger()
            QApplication.processEvents()
            panel = self.window.contextual_panel
            quick = panel.quick_tray
            # Pin a setting field; it appears in the Quick tray and edits live.
            panel.show_setting_context("content.body_size_pt")
            panel.pin_button.setChecked(True)
            QApplication.processEvents()
            self.assertIn("setting:content.body_size_pt", quick.tokens())
            self.assertIn("setting:content.body_size_pt", quick.editors)
            self.assertIn("setting:content.body_size_pt", str(self.window.preferences.value("contextual/pinned")))
            quick.editors["setting:content.body_size_pt"].setText("11")
            QApplication.processEvents()
            self.assertEqual(self.window.job.content.body_size_pt, 11.0)
            # Pin a CSS variable.
            self.window.job.css.variables["--mdp-ink"] = "#112233"
            self.window.extra_panels["css_workspace"].refresh(self.window.job)
            panel.show_css_context("--mdp-ink")
            panel.pin_button.setChecked(True)
            QApplication.processEvents()
            self.assertIn("variable:--mdp-ink", quick.tokens())
            self.assertIn("variable:--mdp-ink", quick.editors)
            # Pin a block field from the block context and edit it through the Quick tray.
            panel.show_block_context("h2", "Heading 2")
            self.assertEqual(len(panel.block_pin_buttons), 24)
            panel.block_pin_buttons["margin-top"].setChecked(True)
            QApplication.processEvents()
            token = "block|h2|margin-top"
            self.assertIn(token, quick.tokens())
            block_editor = quick.editors[token]
            block_editor.setText("5mm")
            block_editor.editingFinished.emit()
            QApplication.processEvents()
            self.assertIn("margin-top: 5mm", self.window.job.css.extra_css)
            # Unpin restores the Quick tray.
            panel.show_setting_context("content.body_size_pt")
            panel.pin_button.setChecked(False)
            QApplication.processEvents()
            self.assertNotIn("setting:content.body_size_pt", quick.tokens())
            panel.clear_context()
            # Multi-select two CSS variables, preview the affected count and apply one shared value.
            self.window.job.css.variables["--mdp-accent"] = "#000000"
            self.window.extra_panels["css_workspace"].refresh(self.window.job)
            panel.show_css_context("--mdp-ink")
            panel.batch_add_button.click()
            panel.show_css_context("--mdp-accent")
            panel.batch_add_button.click()
            QApplication.processEvents()
            self.assertEqual(
                panel.batch.targets,
                ["variable:--mdp-ink", "variable:--mdp-accent"],
            )
            panel.batch.list.selectAll()
            panel.batch.value.setText("#abcdef")
            QApplication.processEvents()
            preview = panel.batch.update_preview()
            self.assertEqual(preview["count"], 2)
            self.assertEqual(preview["errors"], [])
            self.assertIn("Affected: 2", panel.batch.preview_label.text())
            self.assertIn("#112233 → #abcdef", panel.batch.preview_label.text())
            applied = panel.batch.apply()
            self.assertEqual(applied, 2)
            self.assertEqual(self.window.job.css.variables["--mdp-ink"], "#abcdef")
            self.assertEqual(self.window.job.css.variables["--mdp-accent"], "#abcdef")
            self.assertTrue(panel.batch.undo())
            QApplication.processEvents()
            self.assertEqual(self.window.job.css.variables["--mdp-ink"], "#112233")
            self.assertEqual(self.window.job.css.variables["--mdp-accent"], "#000000")
            self.assertIn("Undid batch", panel.status.text())

        def test_recently_changed_tray_before_after_revert_jump_filter_clear(self):
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.window.contextual_action.trigger()
            QApplication.processEvents()
            panel = self.window.contextual_panel
            recent = self.window.recent_changes
            self.assertEqual(self.window.recent_changes_action.text(), "Recently changed")
            self.assertTrue(self.window.recent_dock.isHidden())
            self.window.recent_changes_action.trigger()
            QApplication.processEvents()
            self.assertFalse(self.window.recent_dock.isHidden())
            self.assertEqual(recent.accessibleName(), "Recently changed settings tray")
            original = self.window.job.content.body_size_pt
            panel.show_setting_context("content.body_size_pt")
            panel.editors["content.body_size_pt"].setText("12")
            QApplication.processEvents()
            entry = recent.entries["content.body_size_pt"]
            self.assertEqual(entry["before"], original)
            self.assertEqual(entry["after"], 12.0)
            self.assertEqual(recent.table.rowCount(), 1)
            self.assertIn("Body size", recent.table.item(0, 0).text())
            self.assertEqual(recent.table.item(0, 1).text(), f"{original:g}")
            self.assertEqual(recent.table.item(0, 2).text(), "12")
            # Second change keeps the session-original before and updates after.
            panel.editors["content.body_size_pt"].setText("14")
            QApplication.processEvents()
            entry = recent.entries["content.body_size_pt"]
            self.assertEqual(entry["before"], original)
            self.assertEqual(entry["after"], 14.0)
            self.assertEqual(entry["count"], 2)
            self.assertIn("content.body_size_pt", recent.revert_buttons)
            self.assertIn("content.body_size_pt", recent.jump_buttons)
            # Search filters rows.
            recent.search.setText("zzz")
            QApplication.processEvents()
            self.assertEqual(recent.table.rowCount(), 0)
            recent.search.setText("body")
            QApplication.processEvents()
            self.assertEqual(recent.table.rowCount(), 1)
            recent.search.setText("")
            QApplication.processEvents()
            # Jump focuses the setting control and contextual panel.
            recent.jump_buttons["content.body_size_pt"].click()
            QApplication.processEvents()
            self.assertFalse(self.window.settings_dock.isHidden())
            self.assertEqual(panel.context_key, "content.body_size_pt")
            # Revert restores the original value and removes the tray entry.
            recent.revert_buttons["content.body_size_pt"].click()
            QApplication.processEvents()
            self.assertEqual(self.window.job.content.body_size_pt, original)
            self.assertNotIn("content.body_size_pt", recent.entries)
            self.assertEqual(recent.table.rowCount(), 0)
            self.assertIn("Reverted", recent.status.text())
            # Batch settings apply is also recorded in the tray.
            panel.show_setting_context("content.block_gap_mm")
            panel.batch_add_button.click()
            panel.batch.value.setText("2.0")
            QApplication.processEvents()
            self.assertEqual(panel.batch.apply(), 1)
            QApplication.processEvents()
            self.assertIn("content.block_gap_mm", recent.entries)
            self.assertEqual(recent.entries["content.block_gap_mm"]["after"], 2.0)
            recent.clear_button.click()
            QApplication.processEvents()
            self.assertEqual(recent.entries, {})
            self.assertEqual(recent.table.rowCount(), 0)

        def test_theme_studio_scale_palettes_accent_tokens_import_export_reset(self):
            import json
            from pathlib import Path

            from PySide6.QtGui import QPalette
            from PySide6.QtWidgets import QApplication

            from mdprint.qt_gui import theme

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.theme_studio_action.text(), "Theme studio")
            self.assertTrue(self.window.theme_studio_dock.isHidden())
            self.window.theme_studio_action.trigger()
            QApplication.processEvents()
            self.assertFalse(self.window.theme_studio_dock.isHidden())
            panel = self.window.theme_studio
            self.assertEqual(panel.accessibleName(), "UI Scale and Theme Studio")
            options = [panel.palette_combo.itemText(i) for i in range(panel.palette_combo.count())]
            self.assertEqual(options, ["Light", "Dark", "High contrast", "Colour-blind (Okabe-Ito)"])
            self.assertEqual((panel.scale_spin.minimum(), panel.scale_spin.maximum(), panel.scale_spin.value()), (75, 150, 100))
            panel.scale_spin.setValue(125)
            QApplication.processEvents()
            self.assertEqual(QApplication.instance().property("mdprint_ui_scale"), 125)
            self.assertEqual(str(self.window.preferences.value("ui_scale")), "125")
            self.assertIn("font-size: 15px", QApplication.instance().styleSheet())
            # High-contrast palette + colour-blind palette choices.
            panel.palette_combo.setCurrentIndex(panel.palette_combo.findData("high_contrast"))
            QApplication.processEvents()
            self.assertEqual(QApplication.instance().property("mdprint_theme"), "high_contrast")
            self.assertEqual(QApplication.instance().palette().color(QPalette.ColorRole.Window).name(), "#000000")
            self.assertEqual(QApplication.instance().property("mdprint_accent"), "#00e5ff")
            self.assertEqual(str(self.window.preferences.value("ui_theme")), "high_contrast")
            panel.palette_combo.setCurrentIndex(panel.palette_combo.findData("color_blind"))
            QApplication.processEvents()
            self.assertEqual(QApplication.instance().property("mdprint_theme"), "color_blind")
            self.assertEqual(QApplication.instance().property("mdprint_accent"), "#0072B2")
            panel.palette_combo.setCurrentIndex(panel.palette_combo.findData("high_contrast"))
            QApplication.processEvents()
            # Accent picker value and live stylesheet preview.
            panel.accent_edit.setText("#ff8800")
            panel.accent_edit.editingFinished.emit()
            QApplication.processEvents()
            self.assertEqual(QApplication.instance().property("mdprint_accent"), "#ff8800")
            self.assertIn("#ff8800", QApplication.instance().styleSheet())
            self.assertEqual(str(self.window.preferences.value("ui_accent")), "#ff8800")
            # Named theme token override.
            for row in range(panel.tokens_table.rowCount()):
                if panel.tokens_table.item(row, 0).text() == "bg":
                    panel.tokens_table.item(row, 1).setText("#123456")
            panel.apply_tokens_button.click()
            QApplication.processEvents()
            self.assertEqual(QApplication.instance().palette().color(QPalette.ColorRole.Window).name(), "#123456")
            self.assertEqual(QApplication.instance().property("mdprint_tokens"), {"bg": "#123456"})
            self.assertIn("bg=#123456", str(self.window.preferences.value("ui_tokens")))
            # Export -> reset -> import round-trip.
            path = Path(self.root) / "theme-profile.json"
            self.assertEqual(self.window.export_theme(str(path)), str(path))
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["theme"], "high_contrast")
            self.assertEqual(data["ui_scale"], 125)
            self.assertEqual(data["accent"], "#ff8800")
            self.assertEqual(data["tokens"], {"bg": "#123456"})
            panel.reset_button.click()
            QApplication.processEvents()
            self.assertEqual(QApplication.instance().property("mdprint_theme"), "light")
            self.assertEqual(QApplication.instance().property("mdprint_ui_scale"), 100)
            self.assertEqual(QApplication.instance().property("mdprint_accent"), theme.DEFAULT_ACCENT)
            self.assertEqual(QApplication.instance().property("mdprint_tokens"), {})
            self.assertEqual(QApplication.instance().palette().color(QPalette.ColorRole.Window).name(), "#edf2f5")
            self.assertEqual(self.window.import_theme(str(path)), 125)
            QApplication.processEvents()
            self.assertEqual(QApplication.instance().property("mdprint_theme"), "high_contrast")
            self.assertEqual(QApplication.instance().property("mdprint_ui_scale"), 125)
            self.assertEqual(QApplication.instance().property("mdprint_accent"), "#ff8800")
            self.assertEqual(QApplication.instance().palette().color(QPalette.ColorRole.Window).name(), "#123456")
            self.assertEqual(self.window.reset_theme_studio(), 100)
            self.assertEqual(QApplication.instance().property("mdprint_ui_scale"), 100)
            self.assertEqual(QApplication.instance().property("mdprint_theme"), "light")

        def test_tab_stacks_named_collapsible_drag_between_columns(self):
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.tab_stacks_action.text(), "Tab stacks")
            self.assertTrue(self.window.tab_stacks_dock.isHidden())
            self.window.tab_stacks_action.trigger()
            QApplication.processEvents()
            self.assertFalse(self.window.tab_stacks_dock.isHidden())
            panel = self.window.tab_stacks
            self.assertEqual(panel.accessibleName(), "Tab stacks per sidebar column")
            stacks = panel.stacks
            self.assertTrue(any(stack["side"] == "left" for stack in stacks))
            self.assertTrue(any(stack["side"] == "right" for stack in stacks))
            self.assertTrue(any(stack["side"] == "bottom" for stack in stacks))
            right = [stack for stack in stacks if stack["side"] == "right"]
            self.assertGreaterEqual(len(right), 2)
            src = next(stack for stack in right if len(stack["keys"]) >= 2)
            tgt = next(stack for stack in right if stack["id"] != src["id"])
            key = src["keys"][-1]
            anchor = tgt["keys"][0]
            box = panel.stack_boxes[src["id"]]
            self.assertTrue(box.list.dragEnabled())
            self.assertTrue(box.list.acceptDrops())
            self.assertEqual(box.list.dragDropMode().name, "DragDrop")
            self.assertEqual(box.list.defaultDropAction().name, "MoveAction")
            # Rename stack and persist.
            box.name_edit.setText("Style group")
            box.name_edit.editingFinished.emit()
            QApplication.processEvents()
            self.assertEqual(panel.stack(src["id"])["name"], "Style group")
            self.assertIn("Style group", str(self.window.preferences.value("tab_stacks/names")))
            # Collapse / expand stack.
            box.collapse_button.click()
            QApplication.processEvents()
            self.assertTrue(panel.stack(src["id"])["collapsed"])
            self.assertTrue(box.list.isHidden())
            self.assertIn(src["id"], str(self.window.preferences.value("tab_stacks/collapsed")))
            box.collapse_button.click()
            QApplication.processEvents()
            self.assertFalse(panel.stack(src["id"])["collapsed"])
            self.assertFalse(box.list.isHidden())
            # Drag a tab from one column stack to another and move the real dock.
            moved = panel.move_tabs(src["id"], tgt["id"], [key])
            self.assertEqual(moved, 1)
            self.assertNotIn(key, panel.stack(src["id"])["keys"])
            self.assertIn(key, panel.stack(tgt["id"])["keys"])
            self.assertEqual(panel.move_tabs(src["id"], tgt["id"], [key]), 0)
            dock = self.window.dock_for_key(key)
            anchor_dock = self.window.dock_for_key(anchor)
            self.assertIn(dock, self.window.tabifiedDockWidgets(anchor_dock))
            self.assertIn("Moved 1 tab", panel.status.text())

        def test_collapsible_sidebar_peek_rails_hover_click_and_workspace_memory(self):
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.peek_collapse_left_action.text(), "Collapse left sidebar column")
            self.assertEqual(self.window.peek_collapse_right_action.text(), "Collapse right sidebar column")
            self.assertEqual(self.window.peek_expand_action.text(), "Expand all peek rails")
            column_id = self.window.collapse_column("left", 0)
            QApplication.processEvents()
            self.assertEqual(column_id, "left:documents")
            self.assertIn(column_id, self.window.peek_rails)
            rail = self.window.peek_rails[column_id]
            self.assertTrue(rail.isVisible())
            self.assertIn("Collapsed sidebar column", rail.accessibleName())
            self.assertTrue(self.window.documents_dock.isHidden())
            self.assertEqual(
                list(self.window.preferences.value(f"sidebar_peek/{self.window._peek_workspace_key()}")),
                ["left:documents"],
            )
            # Hover/click peek opens the overlay listing the column panels.
            self.assertTrue(self.window.peek_column(column_id))
            QApplication.processEvents()
            overlay = self.window.peek_overlay
            self.assertTrue(overlay.isVisible())
            self.assertEqual(overlay.accessibleName(), "Sidebar peek overlay")
            self.assertIn("Peek", overlay.title.text())
            self.assertIn("documents", overlay.buttons)
            self.assertTrue(self.window.rect().contains(overlay.geometry()))
            rail.arrow.click()
            QApplication.processEvents()
            self.assertTrue(overlay.isVisible())
            self.window.hide_peek()
            self.assertFalse(overlay.isVisible())
            # Peeking a panel restores the column and focuses the dock.
            rail.arrow.click()
            QApplication.processEvents()
            self.assertTrue(self.window._open_peeked_panel("documents"))
            QApplication.processEvents()
            self.assertFalse(self.window.documents_dock.isHidden())
            self.assertNotIn(column_id, self.window.peek_rails)
            self.assertFalse(overlay.isVisible())
            self.assertEqual(self.window.preferences.value(f"sidebar_peek/{self.window._peek_workspace_key()}"), [])
            # Per-workspace remembered collapsed state.
            column_id = self.window.collapse_column("left", 0)
            QApplication.processEvents()
            self.assertTrue(self.window.documents_dock.isHidden())
            self.assertEqual(
                self.window.select_workspace("Variant 2 · Command Center Matrix"), "v2"
            )
            QApplication.processEvents()
            self.window.hide_workspace_hud()
            self.assertEqual(self.window.peek_rails, {})
            self.assertFalse(self.window.documents_dock.isHidden())
            self.assertEqual(self.window.select_workspace("Standard"), "Standard")
            QApplication.processEvents()
            self.window.hide_workspace_hud()
            self.assertIn(column_id, self.window.peek_rails)
            self.assertTrue(self.window.documents_dock.isHidden())
            self.assertEqual(
                list(self.window.preferences.value("sidebar_peek/Standard")), ["left:documents"]
            )
            self.window.expand_all_peek_columns()
            QApplication.processEvents()
            self.assertFalse(self.window.documents_dock.isHidden())
            self.assertEqual(self.window.peek_rails, {})

        def test_activity_timeline_diff_revert_jump_undo_redo_and_sources(self):
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.activity_timeline_action.text(), "Activity timeline")
            self.assertTrue(self.window.activity_timeline_dock.isHidden())
            self.window.activity_timeline_action.trigger()
            QApplication.processEvents()
            self.assertFalse(self.window.activity_timeline_dock.isHidden())
            timeline = self.window.activity_timeline
            self.assertEqual(timeline.accessibleName(), "Global activity and undo timeline")
            self.assertEqual(len(timeline.events), 0)
            self.window.contextual_action.trigger()
            QApplication.processEvents()
            panel = self.window.contextual_panel
            original = self.window.job.content.body_size_pt
            panel.show_setting_context("content.body_size_pt")
            panel.editors["content.body_size_pt"].setText("12")
            QApplication.processEvents()
            self.assertEqual(len(timeline.events), 1)
            event1 = timeline.events[-1]
            self.assertEqual(event1["kind"], "setting")
            self.assertIn("content.body_size_pt", event1["detail"])
            self.assertIn(f"{original:g} → 12", event1["detail"])
            self.assertEqual(timeline.table.rowCount(), 1)
            self.assertIn(event1["id"], timeline.jump_buttons)
            self.assertIn(event1["id"], timeline.revert_buttons)
            panel.editors["content.body_size_pt"].setText("14")
            QApplication.processEvents()
            self.assertEqual(len(timeline.events), 2)
            event2 = timeline.events[-1]
            self.assertEqual(self.window.job.content.body_size_pt, 14.0)
            # Revert a single activity restores its before snapshot.
            self.assertTrue(timeline.revert(event2["id"]))
            QApplication.processEvents()
            self.assertEqual(self.window.job.content.body_size_pt, 12.0)
            self.assertIn("Reverted", timeline.status.text())
            # Jump to event state, then undo/redo timeline state.
            self.assertTrue(timeline.jump(event2["id"]))
            QApplication.processEvents()
            self.assertEqual(self.window.job.content.body_size_pt, 14.0)
            self.assertTrue(timeline.undo())
            QApplication.processEvents()
            self.assertEqual(self.window.job.content.body_size_pt, 12.0)
            self.assertTrue(timeline.redo_button.isEnabled())
            self.assertTrue(timeline.redo())
            QApplication.processEvents()
            self.assertEqual(self.window.job.content.body_size_pt, 14.0)
            self.assertTrue(timeline.jump(event1["id"]))
            QApplication.processEvents()
            self.assertEqual(self.window.job.content.body_size_pt, 12.0)
            # CSS variable, theme and workspace sources are captured.
            panel.show_css_context("--mdp-ink")
            panel.variable_editor.setText("#abcdef")
            panel.variable_editor.editingFinished.emit()
            QApplication.processEvents()
            css_events = [event for event in timeline.events if event["kind"] == "css"]
            self.assertTrue(css_events)
            self.assertIn("--mdp-ink", css_events[-1]["label"])
            self.assertIn("#abcdef", css_events[-1]["detail"])
            self.window.apply_theme_studio(scale=110)
            QApplication.processEvents()
            self.assertEqual(timeline.events[-1]["kind"], "theme")
            self.assertIn("110%", timeline.events[-1]["detail"])
            self.assertEqual(self.window.select_workspace("Variant 2 · Command Center Matrix"), "v2")
            QApplication.processEvents()
            self.window.hide_workspace_hud()
            self.assertEqual(timeline.events[-1]["kind"], "workspace")
            self.assertIn("Variant 2", timeline.events[-1]["label"])
            # Filter and clear.
            timeline.search.setText("theme")
            QApplication.processEvents()
            self.assertEqual(timeline.table.rowCount(), 1)
            timeline.search.setText("")
            QApplication.processEvents()
            count = len(timeline.events)
            self.assertGreaterEqual(count, 5)
            timeline.clear_button.click()
            QApplication.processEvents()
            self.assertEqual(timeline.events, [])
            self.assertEqual(timeline.table.rowCount(), 0)
            self.window.reset_theme_studio()
            self.window.select_workspace("Standard")
            QApplication.processEvents()
            self.window.hide_workspace_hud()

        def test_workbench_ribbon_customize_reorder_group_profiles_reset(self):
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            ribbon = self.window.workbench_ribbon
            self.assertEqual(ribbon.accessibleName(), "Customizable Workbench action ribbon")
            self.assertIn("action:build", ribbon.entries)
            self.assertIn("content.body_size_pt", ribbon.field_widgets)
            self.assertTrue(ribbon.isVisible())
            # Field control edits the job through the settings pipeline.
            ribbon.field_widgets["content.body_size_pt"].setValue(12.0)
            QApplication.processEvents()
            self.assertEqual(self.window.job.content.body_size_pt, 12.0)
            # Toggle control mirrors and drives the existing action.
            ribbon.toggle_widgets["toggle:lock"].click()
            QApplication.processEvents()
            self.assertTrue(self.window.lock_layout_action.isChecked())
            self.assertTrue(ribbon.toggle_widgets["toggle:lock"].isChecked())
            ribbon.toggle_widgets["toggle:lock"].click()
            QApplication.processEvents()
            self.assertFalse(self.window.lock_layout_action.isChecked())
            # Customizer dialog.
            self.assertEqual(self.window.ribbon_editor_action.text(), "Customize Workbench ribbon…")
            dialog = self.window.customize_workbench_ribbon()
            QApplication.processEvents()
            self.assertTrue(dialog.isVisible())
            self.assertEqual(dialog.accessibleName(), "Customize Workbench ribbon dialog")
            self.assertGreater(dialog.available_list.count(), 10)
            self.assertEqual(dialog.chosen_list.count(), len(ribbon.entries))
            for row in range(dialog.available_list.count()):
                if "action:show_all" in dialog.available_list.item(row).text():
                    dialog.available_list.setCurrentRow(row)
                    break
            dialog.add_button.click()
            QApplication.processEvents()
            self.assertEqual(ribbon.entries[-1], "action:show_all")
            dialog.move_entry(len(ribbon.entries) - 1, 0)
            QApplication.processEvents()
            self.assertEqual(ribbon.entries[0], "action:show_all")
            # Group two actions into a compact menu.
            self.assertTrue(ribbon.group_items("Print menu", ["action:build", "action:print"]))
            dialog.refresh()
            self.assertIn("Print menu", ribbon.menu_buttons)
            labels = [action.text() for action in ribbon.menu_buttons["Print menu"].menu().actions()]
            self.assertEqual(labels, ["Build proof", "Print…"])
            self.assertIn("@Print menu:action:build,action:print", str(self.window.preferences.value(ribbon._profile_key())))
            # Per-workspace profiles.
            standard_entries = list(ribbon.entries)
            self.assertEqual(self.window.select_workspace("Variant 2 · Command Center Matrix"), "v2")
            QApplication.processEvents()
            self.window.hide_workspace_hud()
            self.assertNotIn("Print menu", ribbon.menu_buttons)
            self.assertTrue(ribbon.add_item("action:timeline"))
            QApplication.processEvents()
            self.assertIn("action:timeline", ribbon.entries)
            self.assertEqual(self.window.select_workspace("Standard"), "Standard")
            QApplication.processEvents()
            self.window.hide_workspace_hud()
            self.assertEqual(self.window.workbench_ribbon.entries, standard_entries)
            self.assertIn("Print menu", self.window.workbench_ribbon.menu_buttons)
            # Reset returns the current profile to defaults.
            dialog.reset_default()
            QApplication.processEvents()
            self.assertEqual(
                self.window.workbench_ribbon.entries,
                ["action:build", "action:print", "action:save", "toggle:lock", "field:content.body_size_pt"],
            )
            self.assertNotIn("Print menu", self.window.workbench_ribbon.menu_buttons)
            dialog.hide()

        def test_time_machine_scrubber_filmstrip_preview_restore_branches(self):
            from PySide6.QtCore import Qt
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.time_machine_action.text(), "Time machine scrubber")
            self.assertTrue(self.window.time_machine_dock.isHidden())
            self.window.time_machine_action.trigger()
            QApplication.processEvents()
            self.assertFalse(self.window.time_machine_dock.isHidden())
            self.assertEqual(self.window.dockWidgetArea(self.window.time_machine_dock), Qt.DockWidgetArea.BottomDockWidgetArea)
            machine = self.window.time_machine
            self.assertEqual(machine.accessibleName(), "Time machine scrubber")
            self.assertEqual(machine.filmstrip.count(), 1)
            self.assertEqual(machine.time_slider.maximum(), 0)
            self.assertEqual(machine.filmstrip.accessibleName(), "Time machine filmstrip thumbnails")
            self.window.contextual_action.trigger()
            QApplication.processEvents()
            panel = self.window.contextual_panel
            original = self.window.job.content.body_size_pt
            panel.show_setting_context("content.body_size_pt")
            panel.editors["content.body_size_pt"].setText("12")
            QApplication.processEvents()
            self.assertEqual(machine.filmstrip.count(), 2)
            self.assertEqual(machine.time_slider.maximum(), 1)
            self.assertEqual(machine.time_slider.minimum(), 0)
            event = self.window._activity_events[-1]
            self.assertIsNotNone(event.get("thumb"))
            self.assertFalse(event["thumb"].isNull())
            self.assertFalse(machine.filmstrip.item(1).icon().isNull())
            # Hover preview updates caption/pixmap without restoring.
            preview = machine.preview_at(0)
            QApplication.processEvents()
            self.assertIsNotNone(preview)
            self.assertIn("Hover preview", machine.preview_caption.text())
            self.assertIn("Original", machine.preview_caption.text())
            self.assertIn("release to restore", machine.status.text())
            self.assertEqual(self.window.job.content.body_size_pt, 12.0)
            self.assertFalse(machine.preview_label.pixmap().isNull())
            # Release/restore moves through snapshots.
            self.assertTrue(machine.restore_at(0))
            QApplication.processEvents()
            self.assertEqual(self.window.job.content.body_size_pt, original)
            self.assertIn("Restored #0", machine.status.text())
            self.assertTrue(machine.restore_at(1))
            QApplication.processEvents()
            self.assertEqual(self.window.job.content.body_size_pt, 12.0)
            panel.editors["content.body_size_pt"].setText("14")
            QApplication.processEvents()
            self.assertEqual(machine.filmstrip.count(), 3)
            # Named snapshot / branch saved at a scrubber position.
            self.assertEqual(machine.save_snapshot("Warm", 2), "Warm")
            self.assertIn("Warm", machine.branches)
            self.assertEqual(machine.branch_combo.currentText(), "Warm")
            self.assertTrue(machine.restore_at(0))
            QApplication.processEvents()
            self.assertEqual(self.window.job.content.body_size_pt, original)
            self.assertTrue(machine.restore_branch("Warm"))
            QApplication.processEvents()
            self.assertEqual(self.window.job.content.body_size_pt, 14.0)
            self.assertIn("Restored branch 'Warm'", machine.status.text())
            # Save/delete through the panel controls.
            machine.snapshot_name_edit.setText("Named")
            machine.save_snapshot_button.click()
            QApplication.processEvents()
            self.assertIn("Named", machine.branches)
            self.assertEqual(machine.branch_combo.currentText(), "Named")
            machine.delete_branch_button.click()
            QApplication.processEvents()
            self.assertNotIn("Named", machine.branches)
            # Slider release restores the selected snapshot.
            machine.time_slider.setValue(1)
            machine.time_slider.sliderReleased.emit()
            QApplication.processEvents()
            self.assertEqual(self.window.job.content.body_size_pt, 12.0)
            self.assertIn("Restored #1", machine.status.text())

        def test_metric_dashboard_cards_live_sparklines_reorder_jump(self):
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.metric_dashboard_action.text(), "Metric dashboard")
            self.assertTrue(self.window.metrics_dashboard_dock.isHidden())
            self.window.metric_dashboard_action.trigger()
            QApplication.processEvents()
            self.assertFalse(self.window.metrics_dashboard_dock.isHidden())
            dash = self.window.metric_dashboard
            self.assertEqual(dash.accessibleName(), "Metric dashboard widgets")
            self.assertTrue(dash.acceptDrops())
            self.assertEqual(
                list(dash.cards),
                ["pages", "sheets", "ink_coverage", "build_time", "preflight_findings", "proof_diff"],
            )
            self.assertEqual(dash.metrics["pages"], 0)
            self.assertEqual(dash.metrics["sheets"], 0)
            self.assertGreater(dash.metrics["ink_coverage"], 0)
            self.assertIsNone(dash.metrics["build_time"])
            self.assertEqual(dash.metrics["preflight_findings"], 0)
            self.assertEqual(dash.metrics["proof_diff"], 0)
            self.assertEqual(dash.cards["build_time"].value_label.text(), "—")
            self.assertEqual(dash.cards["proof_diff"].value_label.text(), "0%")
            self.assertIn("Metric card Pages:", dash.cards["pages"].accessibleName())
            ink_before = dash.metrics["ink_coverage"]
            history_before = len(dash.histories["ink_coverage"])
            self.assertTrue(dash.histories["ink_coverage"])
            # Live update on job change with sparkline history growth.
            self.window.contextual_action.trigger()
            QApplication.processEvents()
            panel = self.window.contextual_panel
            panel.show_setting_context("content.body_size_pt")
            panel.editors["content.body_size_pt"].setText("12")
            QApplication.processEvents()
            self.assertNotEqual(dash.metrics["ink_coverage"], ink_before)
            self.assertEqual(len(dash.histories["ink_coverage"]), history_before + 1)
            self.assertEqual(
                dash.cards["ink_coverage"].value_label.text(),
                f"{dash.metrics['ink_coverage']:.1f}%",
            )
            self.assertEqual(
                dash.cards["ink_coverage"].sparkline.values[-1],
                float(dash.metrics["ink_coverage"]),
            )
            # Rearrange cards and persist order.
            self.assertTrue(dash.move_card("proof_diff", 0))
            self.assertEqual(dash.order[0], "proof_diff")
            self.assertEqual(str(self.window.preferences.value("metric_dashboard/order")).split(",")[0], "proof_diff")
            row, column, _rows, _cols = dash.grid.getItemPosition(dash.grid.indexOf(dash.cards["proof_diff"]))
            self.assertEqual((row, column), (0, 0))
            self.assertTrue(dash.move_card("proof_diff", 2))
            self.assertEqual(dash.order[2], "proof_diff")
            # Clicking cards jumps to the related panel.
            dash.cards["pages"].click()
            QApplication.processEvents()
            self.assertFalse(self.window.proof_dock.isHidden())
            self.assertIn("Jumped · Pages", dash.status.text())
            dash.cards["preflight_findings"].click()
            QApplication.processEvents()
            self.assertIs(self.window.preview.currentWidget(), self.window.preflight)
            self.assertIn("Jumped · Preflight findings", dash.status.text())
            dash.cards["build_time"].click()
            QApplication.processEvents()
            self.assertTrue(self.window.console_dock.isVisible())
            dash.cards["ink_coverage"].click()
            QApplication.processEvents()
            self.assertTrue(self.window.style_settings_dock.isVisible())
            self.assertIn("Jumped · Ink coverage", dash.status.text())

        def test_block_palette_shelf_templates_search_drag_drop_insert_style(self):
            from pathlib import Path

            from PySide6.QtCore import QPointF, Qt
            from PySide6.QtGui import QDropEvent
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.block_shelf_action.text(), "Block palette shelf")
            self.assertTrue(self.window.block_shelf_dock.isHidden())
            self.window.block_shelf_action.trigger()
            QApplication.processEvents()
            self.assertFalse(self.window.block_shelf_dock.isHidden())
            shelf = self.window.block_shelf
            self.assertEqual(shelf.accessibleName(), "Layout block palette shelf")
            self.assertEqual(list(shelf.cards), ["callout", "compare", "gallery", "ledger", "quote"])
            for card in shelf.cards.values():
                self.assertFalse(card.thumb.pixmap().isNull())
                self.assertIn("Block template", card.accessibleName())
            self.assertIn("outline", self.window.block_drop_filters)
            self.assertIn("proof", self.window.block_drop_filters)
            self.assertTrue(self.window.block_drop_filters["outline"].target_widget.acceptDrops())
            self.assertTrue(self.window.block_drop_filters["proof"].target_widget.acceptDrops())
            # Filter templates.
            shelf.search.setText("gallery")
            QApplication.processEvents()
            self.assertEqual(len(shelf.visible_cards()), 1)
            self.assertEqual(shelf.count_label.text(), "1 / 5 block template(s)")
            shelf.search.setText("")
            QApplication.processEvents()
            self.assertEqual(len(shelf.visible_cards()), 5)
            # Prepare a real Markdown source and insert via click.
            doc = Path(self.root) / "block-shelf.md"
            doc.write_text("# Shelf test\n\nIntro paragraph.\n", encoding="utf-8")
            self.window.job.inputs = [str(doc)]
            self.assertTrue(shelf.cards["callout"].click())
            text = doc.read_text(encoding="utf-8")
            self.assertIn("> [!NOTE]", text)
            self.assertIn("Callout body text", text)
            self.assertIn(".mdp-callout", self.window.job.css.extra_css)
            self.assertIn("Inserted Callout box", shelf.status.text())
            self.assertTrue(shelf.insert("callout"))
            self.assertEqual(self.window.job.css.extra_css.count(".mdp-callout {"), 1)
            # Drag/drop mime onto the outline target inserts and styles another block.
            card = shelf.cards["ledger"]
            mime = card.drag_data()
            self.assertTrue(mime.hasFormat(card.panel.MIME_TYPE) if hasattr(card.panel, "MIME_TYPE") else mime.hasFormat("application/x-mdprint-block-template"))
            event = QDropEvent(
                QPointF(8, 8),
                Qt.DropAction.CopyAction,
                mime,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
            outline_target = self.window.block_drop_filters["outline"].target_widget
            drop_filter = self.window.block_drop_filters["outline"]
            self.assertTrue(drop_filter.eventFilter(outline_target, event))
            QApplication.processEvents()
            self.assertIn("mdp-ledger", doc.read_text(encoding="utf-8"))
            self.assertIn(".mdp-ledger", self.window.job.css.extra_css)
            # Other targets and templates.
            self.assertTrue(shelf.insert("gallery", "proof"))
            self.assertTrue(shelf.insert("quote", "proof"))
            self.assertTrue(shelf.insert("compare"))
            for marker in (".mdp-gallery", ".mdp-quote", ".mdp-compare"):
                self.assertIn(marker, self.window.job.css.extra_css)
            self.assertIn("mdp-gallery", doc.read_text(encoding="utf-8"))
            self.assertIn("mdp-quote", doc.read_text(encoding="utf-8"))
            self.assertIn("mdp-compare", doc.read_text(encoding="utf-8"))
            self.assertIn("Inserted Two-column compare", shelf.status.text())

        def test_proof_page_rail_badges_ink_sheet_tags_hover_filter_jump(self):
            from PySide6.QtCore import Qt
            from PySide6.QtWidgets import QApplication, QListWidgetItem

            from mdprint.qt_gui.preflight_panel import Finding

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.proof_page_rail_action.text(), "Proof page rail")
            self.assertTrue(self.window.proof_page_rail_dock.isHidden())
            self.window.proof_page_rail_action.trigger()
            QApplication.processEvents()
            self.assertFalse(self.window.proof_page_rail_dock.isHidden())
            self.assertEqual(
                self.window.dockWidgetArea(self.window.proof_page_rail_dock),
                Qt.DockWidgetArea.LeftDockWidgetArea,
            )
            rail = self.window.proof_page_rail
            self.assertEqual(rail.accessibleName(), "Proof page thumbnail rail")
            self.assertEqual(rail.pages, [])
            for finding in (
                Finding("Font", "Missing font X", face=0),
                Finding("Image", "Low DPI image", face=1),
                Finding("Layout", "Tight margin", face=0),
                Finding("Font", "Fallback glyph", face=1),
            ):
                item = QListWidgetItem(f"{finding.level} · {finding.text}")
                item.setData(Qt.ItemDataRole.UserRole, finding)
                self.window.preflight.items.addItem(item)
            rail.refresh()
            QApplication.processEvents()
            self.assertEqual(len(rail.pages), 2)
            first, second = rail.pages
            self.assertEqual(first["issue_counts"], {"Font": 1, "Layout": 1})
            self.assertEqual(second["issue_counts"], {"Image": 1, "Font": 1})
            self.assertGreater(first["ink"], 0)
            self.assertGreater(first["tint_alpha"], 0)
            self.assertTrue(first["sheet_tag"].startswith("S"))
            self.assertFalse(first["thumb"].isNull())
            self.assertEqual(rail.list.count(), 2)
            self.assertEqual(rail.count_label.text(), "2 page(s)")
            self.assertIn("Font 1", rail.list.item(0).text())
            self.assertIn("S1", rail.list.item(0).text())
            self.assertFalse(rail.list.item(0).icon().isNull())
            options = [rail.filter_combo.itemText(i) for i in range(rail.filter_combo.count())]
            self.assertEqual(options, ["All warnings", "Font", "Image", "Layout"])
            # Hover magnifies the page with issue summary.
            record = rail.hover_page(1)
            QApplication.processEvents()
            self.assertEqual(record["page"], 1)
            self.assertIn("Magnified page 2", rail.magnify_caption.text())
            self.assertIn("ink", rail.magnify_caption.text())
            self.assertIn("Image 1", rail.magnify_caption.text())
            self.assertFalse(rail.magnify_label.pixmap().isNull())
            self.assertIn("Magnified proof page 2", rail.magnify_label.accessibleName())
            # Filter by warning type.
            self.assertTrue(rail.filter_by("Image"))
            QApplication.processEvents()
            self.assertEqual([r["page"] for r in rail.visible_records()], [1])
            self.assertEqual(rail.list.count(), 1)
            self.assertEqual(rail.count_label.text(), "1 / 2 page(s)")
            self.assertIn("filtered by Image", rail.status.text())
            self.assertTrue(rail.filter_by("Font"))
            QApplication.processEvents()
            self.assertEqual(len(rail.visible_records()), 2)
            self.assertTrue(rail.filter_by("All"))
            QApplication.processEvents()
            self.assertEqual(rail.list.count(), 2)
            self.assertFalse(rail.filter_by("Nonexistent"))
            # Click/jump opens the proof at that page.
            self.assertTrue(rail.jump_to_page(1))
            QApplication.processEvents()
            self.assertFalse(self.window.proof_dock.isHidden())
            self.assertIn("Jumped to page 2", rail.status.text())
            self.assertIs(self.window.preview.currentWidget(), self.window.proof_pair)

        def test_proof_diff_overlay_heatmap_blink_nav_split_jump(self):
            from types import SimpleNamespace
            from unittest import mock

            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.proof_diff_action.text(), "Proof diff overlay")
            self.assertTrue(self.window.proof_diff_dock.isHidden())
            self.window.proof_diff_action.trigger()
            QApplication.processEvents()
            self.assertFalse(self.window.proof_diff_dock.isHidden())
            panel = self.window.proof_diff
            self.assertEqual(panel.accessibleName(), "What changed proof diff overlay")
            self.assertEqual(panel.records, [])
            self.assertIn("No previous proof", panel.status.text())
            previous = ((1, "a"), (2, "b"), (3, "c"))
            current = ((1, "a"), (2, "B"), (4, "d"))
            records = panel.analyze_signatures(previous, current)
            QApplication.processEvents()
            self.assertEqual([(r["page"], r["status"]) for r in records], [(1, "changed"), (2, "changed")])
            self.assertTrue(records[0]["regions"])
            for region in records[0]["regions"]:
                self.assertGreaterEqual(region["x"], 0.0)
                self.assertLessEqual(region["x"] + region["w"], 1.0)
                self.assertGreater(region["h"], 0.0)
            self.assertEqual(panel.position_label.text(), "Change 1 / 2 · Page 2")
            self.assertIn("P2 changed", panel.change_list.text())
            self.assertIn("P3 changed", panel.change_list.text())
            self.assertIsNotNone(panel.canvas.record)
            self.assertEqual(panel.canvas.record["page"], 1)
            self.assertIs(panel.canvas.parent(), self.window.preview)
            self.assertFalse(panel.canvas.isHidden())
            self.assertTrue(panel.canvas.isVisible())
            self.assertTrue(panel.canvas.heatmap)
            self.assertFalse(panel.canvas.grab().isNull())
            # Next/previous change navigation and page jumps.
            self.assertTrue(panel.next_change())
            QApplication.processEvents()
            self.assertEqual(panel.current_page, 2)
            self.assertEqual(panel.position_label.text(), "Change 2 / 2 · Page 3")
            self.assertIn("Jumped to changed page 3", panel.status.text())
            self.assertFalse(self.window.proof_dock.isHidden())
            self.assertIs(self.window.preview.currentWidget(), self.window.proof_pair)
            self.assertTrue(panel.next_change())
            QApplication.processEvents()
            self.assertEqual(panel.current_page, 1)
            self.assertEqual(panel.position_label.text(), "Change 1 / 2 · Page 2")
            self.assertTrue(panel.previous_change())
            QApplication.processEvents()
            self.assertEqual(panel.position_label.text(), "Change 2 / 2 · Page 3")
            # Blink timer and phase.
            panel.blink_check.setChecked(True)
            QApplication.processEvents()
            self.assertTrue(panel.blink_timer.isActive())
            self.assertTrue(panel.canvas.blink)
            before = panel.canvas.blink_phase
            panel._blink_tick()
            self.assertNotEqual(panel.canvas.blink_phase, before)
            panel.blink_check.setChecked(False)
            self.assertFalse(panel.blink_timer.isActive())
            self.assertFalse(panel.canvas.blink_phase)
            # Heatmap toggle, overlay toggle, opacity and side-by-side split slider.
            panel.heatmap_check.setChecked(False)
            self.assertFalse(panel.canvas.heatmap)
            panel.heatmap_check.setChecked(True)
            panel.overlay_check.setChecked(False)
            self.assertTrue(panel.canvas.isHidden())
            panel.overlay_check.setChecked(True)
            QApplication.processEvents()
            self.assertFalse(panel.canvas.isHidden())
            panel.opacity_slider.setValue(50)
            self.assertAlmostEqual(panel.canvas.opacity, 0.5)
            panel.split_slider.setValue(30)
            self.assertEqual(panel.canvas.split, 30)
            self.assertEqual(panel.split_label.text(), "Before 30% | After 70%")
            self.assertEqual(panel.split_slider.accessibleName(), "Side-by-side before/after slide control")
            # Live refresh from proof versions.
            self.window.previous = {"": SimpleNamespace(reading=current)}
            with mock.patch.object(self.window, "_current", return_value=SimpleNamespace(reading=previous)):
                refreshed = panel.refresh()
            self.assertEqual([r["page"] for r in refreshed], [1, 2])
            self.window.previous = {}
            self.assertTrue(panel.jump_to_page(1))
            self.assertIn("Jumped to changed page 2", panel.status.text())

        def test_reference_studio_palette_typography_preview_and_token_apply(self):
            from pathlib import Path

            from PySide6.QtGui import QColor, QImage, QPainter
            from PySide6.QtWidgets import QApplication

            self.window.resize(1600, 900)
            self.window.show()
            QApplication.processEvents()
            self.assertEqual(self.window.reference_studio_action.text(), "Reference palette studio")
            self.assertTrue(self.window.reference_studio_dock.isHidden())
            self.window.reference_studio_action.trigger()
            QApplication.processEvents()
            self.assertFalse(self.window.reference_studio_dock.isHidden())
            studio = self.window.reference_studio
            self.assertEqual(studio.accessibleName(), "Reference palette and typography studio")
            self.assertTrue(studio.drop_area.acceptDrops())
            self.assertEqual(studio.drop_area.accessibleName(), "Reference image drop area")
            # Build a small reference image with four clear colour areas.
            image = QImage(80, 80, QImage.Format.Format_RGB32)
            painter = QPainter(image)
            try:
                painter.fillRect(0, 0, 80, 80, QColor("#f5efe2"))
                painter.fillRect(0, 0, 40, 40, QColor("#18324a"))
                painter.fillRect(40, 40, 40, 40, QColor("#c45a34"))
                painter.fillRect(40, 0, 40, 40, QColor("#2e8b84"))
            finally:
                painter.end()
            path = Path(self.root) / "reference.png"
            self.assertTrue(image.save(str(path)))
            extracted = studio.load_image(str(path))
            QApplication.processEvents()
            self.assertIsNotNone(extracted)
            self.assertGreaterEqual(len(extracted["dominants"]), 2)
            self.assertEqual(
                list(extracted["tokens"]),
                ["bg", "surface", "ink", "line", "accent", "warning", "dark"],
            )
            tokens = extracted["tokens"]
            for colour in tokens.values():
                self.assertRegex(colour, r"^#[0-9a-f]{6}$")
            self.assertGreaterEqual(extracted["typography"]["contrast_span"], 4.5)
            safe = [pairing for pairing in extracted["pairings"] if pairing["safe"]]
            self.assertTrue(safe)
            for pairing in safe:
                self.assertGreaterEqual(pairing["ratio"], 4.5)
                self.assertIn(pairing["level"], ("AA", "AAA"))
            typo = extracted["typography"]
            self.assertGreaterEqual(typo["body_pt"], 8.0)
            self.assertLessEqual(typo["body_pt"], 11.5)
            self.assertGreaterEqual(typo["ratio"], 1.15)
            self.assertGreater(typo["h1_pt"], typo["h2_pt"])
            self.assertGreater(typo["h2_pt"], typo["h3_pt"])
            self.assertGreater(typo["h3_pt"], typo["body_pt"])
            self.assertIn(typo["style_hint"], ("Editorial serif", "Modern sans"))
            self.assertEqual(len(studio.swatches), 7)
            self.assertFalse(studio.preview_label.pixmap().isNull())
            self.assertIn("Reference: reference.png", studio.source_label.text())
            self.assertIn("Theme tokens:", studio.tokens_label.text())
            self.assertIn("Suggested type scale:", studio.typography_label.text())
            self.assertIn("Contrast-safe pairings:", studio.pairings_label.text())
            self.assertIn("accent", studio.tokens_label.text())
            # Apply style tokens to the job.
            self.assertTrue(studio.apply_style_tokens())
            QApplication.processEvents()
            self.assertEqual(self.window.job.content.body_size_pt, typo["body_pt"])
            self.assertEqual(self.window.job.content.headings_scale, typo["headings_scale"])
            self.assertEqual(self.window.job.content.heading_color, tokens["ink"])
            self.assertEqual(self.window.job.css.variables["--mdp-accent"], tokens["accent"])
            self.assertEqual(self.window.job.css.variables["--mdp-ink"], tokens["ink"])
            self.assertIn("Applied style tokens", studio.status.text())
            # Apply extracted palette to UI theme tokens.
            self.assertTrue(studio.apply_theme_tokens())
            QApplication.processEvents()
            self.assertEqual(QApplication.instance().property("mdprint_accent"), tokens["accent"])
            theme_tokens = QApplication.instance().property("mdprint_tokens")
            self.assertEqual(theme_tokens["bg"], tokens["bg"])
            self.assertEqual(theme_tokens["ink"], tokens["ink"])
            self.assertIn("Applied extracted palette", studio.status.text())
            # Drop signal reloads a second image and invalid file reports an error.
            studio.drop_area.image_dropped.emit(str(path))
            QApplication.processEvents()
            self.assertIsNotNone(studio.extracted)
            self.assertIsNone(studio.load_image(str(Path(self.root) / "missing.png")))
            self.assertIn("Could not load image", studio.status.text())
            self.window.reset_theme_studio()
    return [QtAccessibilityTest]
expose(globals(), _load_1())
def _load_2():
    import importlib.util
    import os
    from unittest.mock import patch
    def have_qt():
        try:
            return importlib.util.find_spec('PySide6.QtWidgets') is not None
        except ModuleNotFoundError:
            return False
    @unittest.skipUnless(have_qt(), 'install mdprint[qt] for responsive layout tests')
    class ResponsiveAndFocusTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-responsive-test'])
        def _window(self):
            from PySide6.QtCore import Qt
            from PySide6.QtWidgets import QLabel, QMainWindow, QSplitter, QWidget
            window = QMainWindow(); window.resize(1300, 700)
            splitter = window.panels = QSplitter(Qt.Orientation.Horizontal); window.documents_panel = QLabel('Documents')
            window.settings = QLabel('Settings'); splitter.addWidget(window.documents_panel)
            splitter.addWidget(QLabel('Center')); splitter.addWidget(window.settings)
            window.setCentralWidget(splitter); window.show()
            return window
        def test_narrow_window_hides_documents_and_widening_restores_it(self):
            from mdprint.qt_gui.responsive_layout import apply_responsive
            window = self._window(); self.addCleanup(window.deleteLater)
            self.assertEqual(apply_responsive(window, 800), 'narrow'); self.assertFalse(window.documents_panel.isVisible())
            self.assertTrue(window.settings.isVisible()); self.assertEqual(apply_responsive(window, 1400), 'wide')
            self.assertTrue(window.documents_panel.isVisible()); window.documents_panel.setVisible(False)
            apply_responsive(window, 800); apply_responsive(window, 1400)
            self.assertFalse(window.documents_panel.isVisible())
        def test_focus_order_lists_tab_chain_and_finds_unreachable_control(self):
            from PySide6.QtWidgets import QLineEdit, QPushButton, QVBoxLayout, QWidget

            from mdprint.qt_gui.accessibility import focus_order, focus_order_findings
            root = QWidget(); self.addCleanup(root.deleteLater)
            layout = QVBoxLayout(root); first = QPushButton('First')
            second = QLineEdit(); second.setAccessibleName('Second field')
            unreachable = QPushButton('Unreachable'); unreachable.setFocusPolicy(__import__('PySide6.QtCore', fromlist=['Qt']).Qt.FocusPolicy.NoFocus)
            layout.addWidget(first); layout.addWidget(second)
            layout.addWidget(unreachable); root.show()
            rows = focus_order(root); names = [row['name'] for row in rows]
            self.assertIn('First', names); self.assertIn('Second field', names)
            self.assertEqual(focus_order_findings(root), [])
        def test_workspace_layout_round_trips_panel_visibility(self):
            import tempfile
            from pathlib import Path

            from PySide6.QtCore import QSettings

            from mdprint.qt_gui import workspace_layouts as ui
            with tempfile.TemporaryDirectory() as tmp:
                prefs = QSettings(str(Path(tmp) / 'prefs.ini'), QSettings.Format.IniFormat); window = self._window()
                self.addCleanup(window.deleteLater); window.settings.setVisible(False)
                ui.save_current(window, 'Compact', prefs); window.settings.setVisible(True)
                ui.restore(window, 'Compact', prefs); self.assertFalse(window.settings.isVisible())
                self.assertTrue(window.documents_panel.isVisible())
    return [ResponsiveAndFocusTest]
expose(globals(), _load_2())
def _load_3():
    import importlib.util
    import os
    import shutil
    import tempfile
    from pathlib import Path
    from unittest.mock import patch
    def have_qt():
        try:
            return importlib.util.find_spec('PySide6.QtWidgets') is not None
        except ModuleNotFoundError:
            return False
    class SidebarRegistryTest(unittest.TestCase):
        def test_registry_splits_tabs_into_layout_and_design(self):
            from mdprint.qt_gui.sidebar_panels import (
                SIDEBAR_PANELS,
                SIDEBAR_TABS,
                panel_for_tab,
                tab_spec,
            )
            self.assertEqual([p[0] for p in SIDEBAR_PANELS], ['imposition', 'layout', 'style', 'blocks', 'document', 'vivliostyle']); imposition = next((p for p in SIDEBAR_PANELS if p[0] == 'imposition'))
            layout = next((p for p in SIDEBAR_PANELS if p[0] == 'layout'))
            style = next((p for p in SIDEBAR_PANELS if p[0] == 'style')); blocks = next((p for p in SIDEBAR_PANELS if p[0] == 'blocks'))
            document = next((p for p in SIDEBAR_PANELS if p[0] == 'document')); engine = next((p for p in SIDEBAR_PANELS if p[0] == 'vivliostyle'))
            self.assertEqual(imposition[2], ('Imposition',)); self.assertEqual(layout[2], ('Output', 'Page')); self.assertEqual(style[2], ('Type', 'Style'))
            self.assertEqual(blocks[2], ('Blocks',)); self.assertEqual(document[2], ('Document',)); self.assertEqual(engine[2], ('Vivliostyle',))
            self.assertEqual(imposition[3], 'output'); self.assertEqual(style[3], 'format')
            self.assertEqual(layout[3], ''); self.assertEqual(blocks[3], ''); self.assertEqual(document[3], ''); self.assertEqual(engine[3], '')
            self.assertEqual(panel_for_tab('Imposition')[0], 'imposition'); self.assertEqual(panel_for_tab('Page')[0], 'layout')
            self.assertEqual(panel_for_tab('Type')[0], 'style'); self.assertEqual(panel_for_tab('Blocks')[0], 'blocks'); self.assertEqual(panel_for_tab('Document')[0], 'document')
            self.assertEqual(panel_for_tab('Output')[0], 'layout')
            self.assertEqual(panel_for_tab('Vivliostyle')[0], 'vivliostyle'); self.assertIsNone(panel_for_tab('Missing'))
            self.assertEqual(tuple((t[0] for t in SIDEBAR_TABS)), ('Imposition', 'Output', 'Page', 'Type', 'Style', 'Blocks', 'Document', 'Vivliostyle')); self.assertEqual(tab_spec('Type')[1], ('format',))
    @unittest.skipUnless(have_qt(), 'install mdprint[qt] for sidebar tests')
    class SidebarPanelTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-sidebar-tests'])
        def test_panel_rows_search_sync_and_preset_bar_ownership(self):
            from mdprint import presets
            from mdprint.qt_gui.settings import SettingsPanel
            from mdprint.qt_gui.theme import apply_theme
            apply_theme(self.app, 'light', 'compact'); panel = SettingsPanel(presets.default_job())
            self.addCleanup(panel.deleteLater); self.assertEqual([panel.imposition_tabs.tabText(i) for i in range(panel.imposition_tabs.count())], ['Imposition'])
            self.assertTrue(hasattr(panel, 'layout_cards')); self.assertEqual(len(panel.layout_cards.buttons), 8)
            self.assertEqual(panel.layout_cards.buttons['a4-2column'].accessibleName(), 'Two columns layout preset')
            self.assertFalse(panel.layout_cards.buttons['a4-2column'].icon().isNull())
            self.assertTrue(hasattr(panel, 'style_gallery_button')); self.assertEqual(panel.style_gallery_button.accessibleName(), 'Open style gallery')
            self.assertEqual([panel.layout_tabs.tabText(i) for i in range(panel.layout_tabs.count())], ['Output', 'Page'])
            self.assertEqual(panel.style_tabs.tabText(0), 'Typography'); self.assertEqual(panel.style_tabs.tabText(1), 'Style')
            self.assertEqual(panel.style_tabs.__class__.__name__, 'StyleSplitTabs')
            self.assertEqual(panel.style_tabs.count(), 2)
            from mdprint import fields as _fields
            self.assertIn('sheet.sheet_identify', panel.rows); self.assertIn('sheet.pages_per_sheet_preview', panel.rows)
            self.assertEqual({field.key for field in _fields.FIELDS} - set(panel.rows), set())
            self.assertTrue(panel.style_css_button.accessibleName() == 'Open CSS workspace')
            self.assertEqual([panel.blocks_tabs.tabText(i) for i in range(panel.blocks_tabs.count())], ['Blocks'])
            self.assertEqual([panel.document_tabs.tabText(i) for i in range(panel.document_tabs.count())], ['Document'])
            self.assertEqual(list(panel.imposition_sidebar.preset_bars), ['output']); self.assertEqual(list(panel.style_sidebar.preset_bars), ['format'])
            self.assertEqual(list(panel.layout_sidebar.preset_bars), []); self.assertEqual(list(panel.blocks_sidebar.preset_bars), []); self.assertEqual(list(panel.document_sidebar.preset_bars), []); self.assertEqual(list(panel.vivliostyle_sidebar.preset_bars), [])
            self.assertEqual(list(panel.pickers), ['output', 'format']); self.assertEqual(panel.tabs.count(), 8)
            self.assertTrue(hasattr(panel, 'mode_cards')); self.assertEqual(list(panel.mode_cards.buttons), ['booklet', 'nup', 'zine', 'pocketfold'])
            self.assertEqual(panel.mode_cards.buttons['booklet'].accessibleName(), 'Booklet mode')
            self.assertEqual(panel.tabs.tabText(3), 'Typography'); self.assertEqual(panel.tabs.tabText(7), 'Vivliostyle')
            self.assertEqual([panel.vivliostyle_tabs.tabText(i) for i in range(panel.vivliostyle_tabs.count())], ['Vivliostyle']); panel.style_sidebar.search.setText('heading')
            self.assertEqual(panel.search.text(), 'heading'); self.assertEqual(panel.vivliostyle_sidebar.search.text(), 'heading'); self.assertEqual(panel.blocks_sidebar.search.text(), 'heading')
            labels = [panel.style_tabs.tabText(i) for i in range(panel.style_tabs.count())]; self.assertIn('(', next((label for label in labels if label.startswith('Typography'))))
            panel.style_sidebar.search.clear(); self.assertEqual(panel.search.text(), '')
            self.assertEqual(panel.vivliostyle_sidebar.search.text(), ''); self.assertEqual(panel.style_tabs.tabText(0), 'Typography')
            panel.search.setText('paper'); self.assertEqual(panel.style_sidebar.search.text(), 'paper')
            self.assertEqual(panel.vivliostyle_sidebar.search.text(), 'paper'); self.assertIn('(', panel.imposition_tabs.tabText(0))
            panel.search.clear()
            from mdprint.qt_gui.sidebar_panels import ENGINE_ONLY_KEYS
            for key in ENGINE_ONLY_KEYS:
                self.assertIs(panel._row_view[key], panel.vivliostyle_sidebar, key)
            self.assertIs(panel._row_view['sheet.paper'], panel.imposition_sidebar); self.assertIs(panel._row_view['content.body_size_pt'], panel.style_sidebar)
            self.assertIs(panel._row_view['mode'], panel.imposition_sidebar)
            for key in ('content.table_span', 'content.span_wide_tables', 'content.span_min_table_cols', 'content.table_wrap'):
                self.assertIs(panel._row_view[key], panel.blocks_sidebar, key)
            self.assertIs(panel._row_view['output_dir'], panel.layout_sidebar)
    @unittest.skipUnless(have_qt(), 'install mdprint[qt] for sidebar window tests')
    class SidebarWindowTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-sidebar-window-tests'])
        def setUp(self):
            from PySide6.QtCore import QSettings
            self.root = Path(tempfile.mkdtemp()); self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))
            prefs_file = self.root / 'qt-prefs.ini'
            class LocalSettings:
                Format = QSettings.Format; Scope = QSettings.Scope
                @staticmethod
                def defaultFormat():
                    return QSettings.defaultFormat()
                def __new__(cls, *_args, **_kwargs):
                    return QSettings(str(prefs_file), QSettings.Format.IniFormat)
            self.settings_patch = patch('mdprint.qt_gui.window.QSettings', new=LocalSettings); self.settings_patch.start()
            self.addCleanup(self.settings_patch.stop); self.env = patch.dict(os.environ, {'MDPRINT_PRESETS': str(self.root / 'presets.json'), 'MDPRINT_LOCKS': str(self.root / 'locks.json'), 'MDPRINT_ACTIVITY': str(self.root / 'activity.jsonl'), 'MDPRINT_PREFS': str(self.root / 'prefs.json')})
            self.env.start(); self.addCleanup(self.env.stop)
        def _window(self):
            from mdprint import presets
            from mdprint.qt_gui.window import MainWindow
            window = MainWindow(presets.default_job()); window.resize(1500, 900)
            window.show(); self.app.processEvents()
            self.addCleanup(window.deleteLater); self.addCleanup(window.close)
            return window
        def test_two_right_docks_and_view_toggles(self):
            from mdprint.qt_gui.density import metrics
            from mdprint.qt_gui.theme import apply_theme
            apply_theme(self.app, 'light', 'compact'); window = self._window()
            self.assertEqual(window.imposition_dock.windowTitle(), 'Imposition'); self.assertTrue(window.settings_dock.windowTitle().endswith('Layout'))
            self.assertEqual(window.style_settings_dock.windowTitle(), 'Style'); self.assertEqual(window.blocks_dock.windowTitle(), 'Blocks'); self.assertEqual(window.document_dock.windowTitle(), 'Document')
            self.assertEqual(window.modules_dock.windowTitle(), 'Modules')
            self.assertEqual(window.vivliostyle_dock.windowTitle(), 'Vivliostyle'); self.assertEqual(window.vivliostyle_dock.objectName(), 'vivliostyle_dock')
            self.assertIn('imposition', window.workspace_docks); self.assertIn('style', window.workspace_docks); self.assertIn('blocks', window.workspace_docks); self.assertIn('document', window.workspace_docks); self.assertIn('vivliostyle', window.workspace_docks)
            from PySide6.QtCore import Qt
            self.assertEqual(window.dockWidgetArea(window.modules_dock), Qt.DockWidgetArea.BottomDockWidgetArea)
            self.assertEqual(window.dockWidgetArea(window.imposition_dock), Qt.DockWidgetArea.LeftDockWidgetArea)
            self.assertEqual(window.dockWidgetArea(window.documents_dock), Qt.DockWidgetArea.LeftDockWidgetArea)
            self.assertIsNot(window.imposition_dock, window.documents_dock)
            for name in ('settings_dock', 'style_settings_dock', 'blocks_dock', 'document_dock'):
                self.assertEqual(window.dockWidgetArea(getattr(window, name)), Qt.DockWidgetArea.RightDockWidgetArea, name)
            self.assertEqual(set(window.tabifiedDockWidgets(window.settings_dock)), {window.document_dock, window.more_dock})
            self.assertEqual(set(window.tabifiedDockWidgets(window.style_settings_dock)), set())
            self.assertEqual(window.gallery_dock.windowTitle(), 'Style gallery')
            self.assertEqual(window.dockWidgetArea(window.gallery_dock), Qt.DockWidgetArea.BottomDockWidgetArea)
            self.assertIn(window.gallery_dock, window.tabifiedDockWidgets(window.style_dock))
            self.assertEqual(window.more_dock.windowTitle(), 'More')
            self.assertEqual(window.dockWidgetArea(window.more_dock), Qt.DockWidgetArea.RightDockWidgetArea)
            self.assertIn(window.more_dock, window.tabifiedDockWidgets(window.settings_dock))
            self.assertTrue(window.gallery_panel.items.count() >= 1)
            self.assertEqual(window.gallery_panel.vibe.count(), 9)
            self.assertGreaterEqual(window.gallery_panel.apply_selected(), '')
            self.assertTrue(window.more_dock.isVisible()); self.assertTrue(window.modules_dock.isHidden()); self.assertTrue(window.vivliostyle_dock.isHidden())
            self.assertFalse(window.show_vivliostyle.isChecked()); self.assertFalse(window.show_modules.isChecked())
            window.more_panel.modules_button.click(); self.app.processEvents(); self.assertFalse(window.modules_dock.isHidden())
            window.more_panel.vivliostyle_button.click(); self.app.processEvents(); self.assertFalse(window.vivliostyle_dock.isHidden())
            self.assertIn(window.modules_dock, window.tabifiedDockWidgets(window.style_dock))
            self.assertIn(window.vivliostyle_dock, window.tabifiedDockWidgets(window.settings_dock))
            self.assertTrue(window.more_dock.isHidden())
            self.assertTrue(window.show_vivliostyle.isChecked()); self.assertTrue(window.show_modules.isChecked())
            self.assertIs(window.centralWidget(), window.proof_dock)
            self.assertEqual(window.dockWidgetArea(window.proof_dock), Qt.DockWidgetArea.NoDockWidgetArea)
            self.assertEqual(window.dockWidgetArea(window.settings_dock), Qt.DockWidgetArea.RightDockWidgetArea)
            self.assertEqual(window.dockWidgetArea(window.imposition_dock), Qt.DockWidgetArea.LeftDockWidgetArea)
            self.assertEqual(window.dockWidgetArea(window.style_dock), Qt.DockWidgetArea.BottomDockWidgetArea)
            window.settings_dock.raise_(); window.style_dock.raise_(); self.app.processEvents()
            self.assertEqual(window.dockWidgetArea(window.vivliostyle_dock), Qt.DockWidgetArea.RightDockWidgetArea)
            self.assertEqual(window.style_dock.allowedAreas(), Qt.DockWidgetArea.AllDockWidgetAreas)
            self.assertTrue(window.style_dock.features() & window.style_dock.DockWidgetFeature.DockWidgetMovable)
            self.assertTrue(window.style_dock.tabs.isMovable())
            view = next(view for view in window.settings.sidebar_views if getattr(view, 'section_hosts', []))
            self.assertTrue(view.update_section_mode(True))
            hosts = list(view.section_hosts)
            self.assertTrue(any(host.tabbed for host in hosts))
            host = next(host for host in hosts if host.tabbed)
            self.assertFalse(host.set_tabbed(False)); self.assertTrue(host.tabs.isHidden()); self.assertTrue(host.accordion.isVisibleTo(host))
            self.assertTrue(host.set_tabbed(True)); self.assertFalse(host.tabs.isHidden())
            view.update_section_mode(False)
            for dock in window.workspace_docks.values():
                self.assertTrue(dock.features() & dock.DockWidgetFeature.DockWidgetMovable, dock.objectName())
                self.assertEqual(dock.allowedAreas(), Qt.DockWidgetArea.AllDockWidgetAreas, dock.objectName())
            self.assertGreaterEqual(window.imposition_dock.x(), window.documents_dock.x() + window.documents_dock.width() - 2)
            self.assertEqual(window.imposition_dock.height(), window.documents_dock.height())
            self.assertGreaterEqual(window.blocks_dock.height(), window.settings_dock.height() - 4)
            self.assertNotIn(window.blocks_dock, window.tabifiedDockWidgets(window.settings_dock))
            self.assertGreaterEqual(window.style_settings_dock.x(), window.blocks_dock.x() + window.blocks_dock.width() - 2)
            self.assertGreaterEqual(window.style_settings_dock.height(), window.settings_dock.height())
            self.assertGreaterEqual(window.style_dock.x(), window.imposition_dock.x() + window.imposition_dock.width() - 2)
            self.assertLessEqual(window.style_dock.x() + window.style_dock.width(), window.settings_dock.x() + 2)
            self.assertIn('modules', window.workspace_docks); self.assertTrue(window.show_modules.isChecked())
            self.assertTrue(window.settings_dock.features() & window.settings_dock.DockWidgetFeature.DockWidgetMovable)
            self.assertTrue(window.style_settings_dock.features() & window.style_settings_dock.DockWidgetFeature.DockWidgetMovable)
            self.assertTrue(window.imposition_dock.isVisible()); self.assertTrue(window.settings_dock.isVisible()); self.assertTrue(window.style_settings_dock.isVisible())
            self.assertTrue(window.show_imposition.isChecked()); self.assertTrue(window.show_settings.isChecked())
            self.assertTrue(window.show_style.isChecked()); self.assertTrue(window.show_blocks.isChecked()); self.assertTrue(window.show_document.isChecked())
            self.assertTrue(window.show_vivliostyle.isChecked()); self.assertTrue(window.show_modules.isChecked())
            self.assertEqual(window.dockWidgetArea(window.style_dock), Qt.DockWidgetArea.BottomDockWidgetArea)
            window.show_vivliostyle.setChecked(True); self.app.processEvents()
            self.assertFalse(window.vivliostyle_dock.isHidden())
            window.show_vivliostyle.setChecked(False); self.app.processEvents()
            self.assertTrue(window.vivliostyle_dock.isHidden()); self.assertTrue(window.show_vivliostyle.isChecked() is False)
            window.more_panel.vivliostyle_button.click(); self.app.processEvents(); self.assertFalse(window.vivliostyle_dock.isHidden())
            window._bind_and_apply_tab_strips(); self.app.processEvents()
            self.assertEqual(window.tab_order('bottom')[0], 'style')
            self.assertTrue({'style', 'gallery', 'modules', 'console'} <= set(window.tab_order('bottom')))
            self.assertEqual(window.workbench_order()[0], 'Quick edits')
            window.pin_tab('bottom', 'gallery'); self.app.processEvents()
            self.assertEqual(window.pinned_tabs('bottom'), ['gallery'])
            self.assertEqual(window.tab_order('bottom')[:2], ['gallery', 'style'])
            window.pin_tab('bottom', 'gallery', False); self.app.processEvents()
            self.assertEqual(window.pinned_tabs('bottom'), [])
            window.pin_tab('right', 'document'); self.app.processEvents()
            self.assertEqual(window.pinned_tabs('right'), ['settings', 'document'])
            self.assertEqual(window.tab_order('right')[:2], ['settings', 'document'])
            self.assertIn('document', window.preferences.value('tabs/right_pins'))
            window.pin_tab('right', 'document', False); self.app.processEvents()
            self.assertEqual(window.pinned_tabs('right'), ['settings'])
            window.pin_workbench_tab('Quick edits'); self.assertEqual(window.workbench_order()[0], 'Quick edits')
            self.assertTrue(window.lock_layout_action.isCheckable()); self.assertFalse(window.lock_layout_action.isChecked())
            window.lock_layout_action.setChecked(True); self.app.processEvents()
            self.assertTrue(window.layout_locked); self.assertTrue(bool(window.preferences.value('layout_locked', False)))
            self.assertEqual(window.documents_dock.features(), window.documents_dock.DockWidgetFeature.NoDockWidgetFeatures)
            self.assertFalse(window.style_dock.tabs.isMovable())
            window.lock_layout_action.setChecked(False); self.app.processEvents()
            self.assertFalse(window.layout_locked); self.assertTrue(window.style_dock.tabs.isMovable())
            self.assertTrue(window.documents_dock.features() & window.documents_dock.DockWidgetFeature.DockWidgetMovable)
            window.show_imposition.setChecked(False); self.app.processEvents(); self.assertTrue(window.imposition_dock.isHidden())
            window.show_all_action.trigger(); self.app.processEvents()
            self.assertFalse(window.imposition_dock.isHidden()); self.assertFalse(window.documents_dock.isHidden())
            self.assertFalse(window.modules_dock.isHidden()); self.assertFalse(window.vivliostyle_dock.isHidden())
            self.assertTrue(window.more_dock.isHidden())
            self.assertEqual(len({id(dock) for dock in window.workspace_docks.values()}), len(window.workspace_docks))
            window.show_imposition.setChecked(True); self.app.processEvents()
            self.assertEqual([button.text() for button in window.vivliostyle_dock.buttons()], ['Block layout…', 'Compare table flow…', 'Inspect text flow…', 'Renderer support…'])
            window.show_imposition.setChecked(False); self.app.processEvents(); self.assertTrue(window.imposition_dock.isHidden())
            window.show_imposition.setChecked(True); self.app.processEvents(); self.assertTrue(window.imposition_dock.isVisible())
            window.show_style.setChecked(False)
            self.app.processEvents(); self.assertTrue(window.style_settings_dock.isHidden())
            window.show_settings.setChecked(False); self.app.processEvents()
            self.assertTrue(window.settings_dock.isHidden()); window.show_style.setChecked(True)
            window.show_settings.setChecked(True); self.app.processEvents()
            self.assertTrue(window.style_settings_dock.isVisible()); self.assertTrue(window.settings_dock.isVisible())
            self.assertEqual(window.settings.rows['content.body_size_pt'].pin.width(), metrics('compact').pin_size)
            cards = window.settings.mode_cards
            self.assertEqual([cards.buttons[key].text() for key in ('booklet', 'nup', 'zine', 'pocketfold')], ['Booklet', 'N-up', 'Zine', 'Pocketfold'])
            window.settings.rows['sheet.paper'].control.setValue('A5') if hasattr(window.settings.rows['sheet.paper'].control, 'setValue') else None
            window.settings._edit('sheet.paper', 'A5'); messages = []; window.settings.title.connect(messages.append)
            cards.buttons['booklet'].click(); self.app.processEvents()
            self.assertEqual(window.job.mode, 'booklet'); self.assertEqual(window.job.sheet.paper, 'A5')
            self.assertTrue(cards.buttons['booklet'].isChecked()); self.assertIn('a7-booklet-a4', messages[-1])
            self.assertIn('kept sheet.paper', messages[-1])
        def test_resize_handles_grips_shift_collapse_and_double_click_reset(self):
            from PySide6.QtCore import QPoint, Qt
            from PySide6.QtTest import QTest

            from mdprint.qt_gui.theme import apply_theme
            apply_theme(self.app, 'light', 'compact'); window = self._window(); self.app.processEvents()
            docs_geo = window.documents_dock.geometry(); imp_geo = window.imposition_dock.geometry()
            point = QPoint(docs_geo.right() + 1 + max(0, (imp_geo.left() - docs_geo.right() - 2) // 2), docs_geo.center().y())
            sep = window.separator_at(point); self.assertIsNotNone(sep); self.assertEqual(sep['orientation'], 'vertical')
            self.assertGreaterEqual(sep['gap'], 2)
            before = docs_geo.width()
            restored = []
            original_update = window._shift_separator
            def track(descriptor):
                original_update(descriptor); restored.append(True)
            window._shift_separator = track
            QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier, point); self.app.processEvents()
            self.assertTrue(restored); self.assertLessEqual(window.documents_dock.width(), 70)
            docs_geo = window.documents_dock.geometry(); imp_geo = window.imposition_dock.geometry()
            point = QPoint(docs_geo.right() + 1, docs_geo.center().y())
            QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier, point); self.app.processEvents()
            self.assertGreaterEqual(window.documents_dock.width(), before - 12)
            docs_geo = window.documents_dock.geometry(); imp_geo = window.imposition_dock.geometry()
            point = QPoint(docs_geo.right() + 1 + max(0, (imp_geo.left() - docs_geo.right() - 2) // 2), docs_geo.center().y())
            QTest.mouseDClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point); self.app.processEvents()
            self.assertLessEqual(abs(window.documents_dock.width() - window.imposition_dock.width()), 8)
            self.assertIsNotNone(window.separator_at(QPoint(window.documents_dock.geometry().right() + 1, window.documents_dock.geometry().center().y())))
            window.grab()
        def test_proof_preview_two_level_tabs_and_inspect_selector(self):
            from PySide6.QtCore import Qt
            window = self._window(); self.app.processEvents()
            visible = [window.preview.tabText(index) for index in range(window.preview.count()) if window.preview.isTabVisible(index)]
            self.assertEqual(visible[:4], ['Sheet PDF', 'Reading PDF', 'Sheet map', 'Preflight'])
            self.assertFalse(window.preview.isTabVisible(window.before_tab))
            self.assertEqual(window.preview.inspect_labels(), ['Reader & sheet', 'Before / after'])
            self.assertEqual(window.preview.inspect.accessibleName(), 'Inspect preview')
            labels = [action.text() for action in window.preview.inspect_menu.actions()]
            self.assertEqual(labels, ['Reader & sheet', 'Before / after'])
            self.assertEqual(window.inspect_dock.windowTitle(), 'Inspect')
            self.assertEqual(window.dockWidgetArea(window.inspect_dock), Qt.DockWidgetArea.RightDockWidgetArea)
            self.assertIs(window.inspect_sidebar.live_square, window.live_square); self.assertIs(window.inspect_sidebar.live, window.live)
            self.assertGreaterEqual(window.inspect_dock.height(), window.style_settings_dock.height() - 2)
            self.assertEqual(window.live_square.square.width(), window.live_square.square.height())
            window.job.css.variables['--mdp-ink'] = '#123456'; window.job.css.variables['--mdp-accent'] = '#abcdef'; window.live_square.refresh(window.job)
            self.assertIn('#123456', window.live_square.square.toolTip()); self.assertIn('#abcdef', window.live_square.square.toolTip())
            self.assertIn('border: 4px solid #abcdef', window.live_square.styleSheet())
            next(action for action in window.preview.inspect_menu.actions() if action.text() == 'Before / after').trigger(); self.app.processEvents()
            self.assertIs(window.preview.currentWidget(), window.before_after)
            window.preview.setCurrentWidget(window.sheet); self.app.processEvents()
            self.assertIs(window.preview.currentWidget(), window.sheet)
        def test_compact_dock_chrome_drag_grip_and_renderer_auto_tab(self):
            from mdprint.qt_gui.theme import apply_theme
            apply_theme(self.app, 'light', 'compact'); window = self._window(); self.app.processEvents()
            css = self.app.styleSheet(); self.assertIn('QDockWidget::close-button', css); self.assertNotIn('QLabel#status', css)
            self.assertEqual(window.style_dock.drag_grip.text(), '⋮⋮'); self.assertEqual(window.style_dock.drag_grip.accessibleName(), 'Workbench drag grip')
            self.assertTrue(window.vivliostyle_dock.isHidden())
            window.job.renderer = 'vivliostyle'; window._update_context_tabs(); self.app.processEvents()
            self.assertFalse(window.vivliostyle_dock.isHidden()); self.assertTrue(window.show_vivliostyle.isChecked())
            window.job.renderer = 'auto'; window._update_context_tabs(); self.app.processEvents()
            self.assertTrue(window.vivliostyle_dock.isHidden()); self.assertFalse(window.show_vivliostyle.isChecked())
        def test_default_workspaces_standard_all_info_and_legacy_migration(self):
            import json

            from mdprint.qt_gui import workspace_layouts as ui
            window = self._window(); prefs = window.preferences
            names = ui.list_names(prefs); self.assertTrue({'Standard', 'Proof', 'Print check'} <= set(names))
            window.show_imposition.setChecked(False); window.show_style.setChecked(False); window.preview.setCurrentIndex(2); self.app.processEvents()
            ui.restore(window, 'Standard', prefs); self.app.processEvents()
            for key in ('documents', 'imposition', 'settings', 'style', 'blocks', 'document', 'modules', 'vivliostyle', 'style', 'gallery'):
                dock = getattr(window, f'{key}_dock')
                self.assertFalse(dock.isHidden(), key)
            self.assertEqual(window.preview.currentIndex(), 0)
            legacy = json.dumps({'version': 1, 'layout_version': 1, 'geometry': '', 'panels': '', 'preview': 1, 'preview_tab': 'Reading PDF'})
            prefs.setValue('workspaces/Legacy', legacy); prefs.sync()
            migrated = ui.migrate_layouts(window, prefs); self.assertIn('Legacy', migrated)
            state = ui.core.get(prefs, 'Legacy'); self.assertEqual(state['layout_version'], 4); self.assertEqual(state['preview_tab'], 'Reading PDF')
            self.assertTrue({'Standard', 'Proof', 'Print check', 'Legacy'} <= set(ui.list_names(prefs)))
        def test_search_focus_routes_to_owner_dock_and_tab(self):
            window = self._window(); window.show_style.setChecked(False)
            self.app.processEvents(); self.assertTrue(window.style_settings_dock.isHidden())
            window.settings.focus_field('content.body_size_pt'); self.app.processEvents()
            self.assertFalse(window.style_settings_dock.isHidden()); self.assertEqual(window.settings.style_tabs.currentIndex(), 0)
            self.assertEqual(window.settings.style_tabs.tabText(0), 'Typography'); window.show_imposition.setChecked(False)
            self.app.processEvents(); self.assertTrue(window.imposition_dock.isHidden())
            window.settings.focus_field('sheet.paper'); self.app.processEvents()
            self.assertFalse(window.imposition_dock.isHidden())
            self.assertEqual(window.settings.imposition_tabs.currentIndex(), 0); self.assertEqual(window.settings.imposition_tabs.tabText(0), 'Imposition')
            window.show_blocks.setChecked(False); self.app.processEvents(); self.assertTrue(window.blocks_dock.isHidden())
            window.settings.focus_field('content.table_span'); self.app.processEvents()
            self.assertFalse(window.blocks_dock.isHidden()); self.assertEqual(window.settings.blocks_tabs.currentIndex(), 0)
            window.show_settings.setChecked(False); self.app.processEvents(); window.settings.focus_field('output_dir')
            self.app.processEvents(); self.assertFalse(window.settings_dock.isHidden())
            self.assertEqual(window.settings.layout_tabs.tabText(window.settings.layout_tabs.currentIndex()), 'Output')
            window.show_document.setChecked(False); self.app.processEvents(); self.assertTrue(window.document_dock.isHidden())
            window.settings.focus_field('css.extra_css'); self.app.processEvents()
            self.assertFalse(window.document_dock.isHidden()); self.assertEqual(window.settings.document_tabs.currentIndex(), 0)
            window.show_vivliostyle.setChecked(False); self.app.processEvents()
            self.assertTrue(window.vivliostyle_dock.isHidden()); window.settings.focus_field('content.wide_table_flow')
            self.app.processEvents(); self.assertFalse(window.vivliostyle_dock.isHidden())
            self.assertEqual(window.settings.vivliostyle_tabs.currentIndex(), 0); self.assertEqual(window.settings.vivliostyle_tabs.tabText(0), 'Vivliostyle')
            self.assertIs(window.settings._row_view['content.wide_table_flow'], window.vivliostyle_sidebar)
        def test_design_dock_visibility_persists_in_workspace_layout_and_autosave(self):
            from mdprint.qt_gui import workspace_layouts as ui
            window = self._window(); window.show_imposition.setChecked(False)
            self.app.processEvents(); self.assertTrue(window.imposition_dock.isHidden())
            self.assertEqual(ui.save_current(window, 'NoImposition'), 'NoImposition'); window.show_imposition.setChecked(True)
            self.app.processEvents(); self.assertTrue(window.imposition_dock.isVisible())
            state = ui.restore(window, 'NoImposition'); self.app.processEvents()
            self.assertFalse(state['imposition_visible']); self.assertTrue(window.imposition_dock.isHidden())
            window.show_imposition.setChecked(True); self.app.processEvents()
            window.show_style.setChecked(False)
            self.app.processEvents(); self.assertTrue(window.style_settings_dock.isHidden())
            self.assertEqual(ui.save_current(window, 'NoStyle'), 'NoStyle'); window.show_style.setChecked(True)
            self.app.processEvents(); self.assertTrue(window.style_settings_dock.isVisible())
            state = ui.restore(window, 'NoStyle'); self.app.processEvents()
            self.assertFalse(state['style_visible']); self.assertFalse(state['vivliostyle_visible'])
            self.assertTrue(window.style_settings_dock.isHidden()); window.show_style.setChecked(True)
            self.app.processEvents(); window.show_style.setChecked(False)
            self.app.processEvents(); window._autosave_workspace()
            window.show_style.setChecked(True); self.app.processEvents()
            self.assertTrue(window.style_settings_dock.isVisible()); info = ui.restore_autosave(window)
            self.app.processEvents(); self.assertIsNotNone(info)
            self.assertFalse(info['state']['style_visible']); self.assertTrue(window.style_settings_dock.isHidden())
            legacy = ui.core.encode_state(geometry=b'g', panels=b'p', design_visible=False)
            legacy_state = ui.core.decode_state(legacy); self.assertFalse(legacy_state['style_visible'])
        def test_vivliostyle_panel_visibility_persists_and_focus_shows_it(self):
            from mdprint.qt_gui import workspace_layouts as ui
            window = self._window(); self.assertEqual(window.vivliostyle_dock.windowTitle(), 'Vivliostyle')
            window.show_vivliostyle.setChecked(False); self.app.processEvents()
            self.assertTrue(window.vivliostyle_dock.isHidden()); self.assertEqual(ui.save_current(window, 'NoViv'), 'NoViv')
            window.show_vivliostyle.setChecked(True); self.app.processEvents()
            state = ui.restore(window, 'NoViv'); self.app.processEvents()
            self.assertFalse(state['vivliostyle_visible']); self.assertTrue(window.vivliostyle_dock.isHidden())
            window.settings.focus_field('renderer'); self.app.processEvents()
            self.assertFalse(window.vivliostyle_dock.isHidden()); self.assertEqual(window.settings.vivliostyle_tabs.currentIndex(), 0)
            window.show_vivliostyle.setChecked(False); self.app.processEvents()
            window._autosave_workspace(); window.show_vivliostyle.setChecked(True)
            self.app.processEvents(); info = ui.restore_autosave(window)
            self.app.processEvents(); self.assertIsNotNone(info)
            self.assertFalse(info['state']['vivliostyle_visible']); self.assertTrue(window.vivliostyle_dock.isHidden())
    return [SidebarRegistryTest, SidebarPanelTest, SidebarWindowTest]
expose(globals(), _load_3())
def _load_4():
    import json
    import os
    import tempfile
    from pathlib import Path
    from unittest.mock import patch

    from mdprint import diagnostics, presets
    def have_qt():
        try:
            from PySide6.QtWidgets import QApplication
            return True
        except Exception:
            return False
    @unittest.skipUnless(have_qt(), 'install mdprint[qt] for diagnostics dialog tests')
    class DiagnosticsReportDialogTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
                cls.app = QApplication.instance() or QApplication(['mdprint-diag-dialog-test'])
        def test_preview_copy_save_and_include_job_toggle(self):
            from mdprint.qt_gui.diagnostics_report import DiagnosticsReportDialog
            def fake_report(job=None, **kwargs):
                report = {'mdprint': '1.0', 'python': '3.14', 'renderers': {'browser': 'chrome.exe'}}
                if job is not None:
                    report['job'] = {'mode': 'booklet', 'paper': 'A4', 'renderer': 'auto', 'inputs': 1, 'issues': []}
                return report
            with tempfile.TemporaryDirectory() as tmp, patch.object(diagnostics, 'build_report', side_effect=fake_report):
                job = presets.default_job(); dialog = DiagnosticsReportDialog(job)
                self.addCleanup(dialog.deleteLater); self.assertTrue(dialog.redact.isChecked())
                self.assertTrue(dialog.include_job.isChecked()); text = dialog.refresh()
                self.assertIn('mdprint diagnostics', text); self.assertIn('job', text)
                dialog.include_job.setChecked(False); self.assertNotIn('  job\n', dialog.preview.toPlainText())
                dialog.as_json.setChecked(True); blob = json.loads(dialog.preview.toPlainText())
                self.assertIn('renderers', blob); self.assertNotIn('job', blob)
                dialog.as_json.setChecked(False); dialog.terms.setText('Secret Printer')
                dialog.terms.editingFinished.emit(); dialog.include_cache.setChecked(False)
                copied = dialog.copy_report(); self.assertEqual(self.app.clipboard().text(), copied)
                self.assertIn('copied to the clipboard', dialog.status.text()); target = dialog.save_report(Path(tmp) / 'diag.txt')
                self.assertEqual(target, Path(tmp) / 'diag.txt'); self.assertEqual(target.read_text(encoding='utf-8'), copied)
                self.assertIn('Saved diagnostics report', dialog.status.text())
        def test_printer_name_is_redacted_in_preview(self):
            from mdprint.qt_gui.diagnostics_report import DiagnosticsReportDialog
            report = {'mdprint': '1.0', 'renderers': {'browser': 'Secret Printer path'}}
            with patch.object(diagnostics, 'build_report', return_value=report) as build:
                dialog = DiagnosticsReportDialog(None); self.addCleanup(dialog.deleteLater)
                dialog.terms.setText('Secret Printer'); dialog.redact.setChecked(True)
                dialog.refresh()
            kwargs = build.call_args.kwargs; self.assertTrue(kwargs['redact'])
            self.assertIn('Secret Printer', kwargs['extra_terms']); self.assertIn('Secret Printer', dialog.preview.toPlainText())
        def test_redaction_disabled_when_unchecked(self):
            from mdprint.qt_gui.diagnostics_report import DiagnosticsReportDialog
            job = presets.default_job()
            with patch.object(diagnostics, 'build_report', return_value={'mdprint': '1.0', 'renderers': {}}) as build:
                dialog = DiagnosticsReportDialog(job); self.addCleanup(dialog.deleteLater)
                dialog.redact.setChecked(False); dialog.refresh()
            self.assertFalse(build.call_args.kwargs['redact']); self.assertIn('mdprint diagnostics', dialog.preview.toPlainText())
    return [DiagnosticsReportDialogTest]
expose(globals(), _load_4())
def _load_5():
    import importlib.util
    def have_qt():
        try:
            return importlib.util.find_spec('PySide6.QtWidgets') is not None
        except ModuleNotFoundError:
            return False
    class EngineFieldSetTest(unittest.TestCase):
        def test_engine_only_field_set_is_canonical(self):
            from mdprint.qt_gui.sidebar_panels import ENGINE_ONLY_KEYS
            self.assertEqual(ENGINE_ONLY_KEYS, ('renderer', 'content.wide_table_flow', 'content.table_page_floats', 'content.column_rule'))
        def test_engine_fields_have_registry_rows_and_renderer_notes(self):
            from mdprint import fields
            from mdprint.qt_gui.sidebar_panels import ENGINE_ONLY_KEYS
            self.assertEqual(ENGINE_ONLY_KEYS, ('renderer', 'content.wide_table_flow', 'content.table_page_floats', 'content.column_rule')); by_key = fields.FIELDS_BY_KEY
            for key in ENGINE_ONLY_KEYS:
                self.assertIn(key, by_key)
            for key in ('content.table_span', 'content.span_wide_tables', 'content.span_min_table_cols', 'content.table_wrap', 'content.table_layout'):
                self.assertNotIn(key, ENGINE_ONLY_KEYS)
        def test_table_span_controls_carry_vivliostyle_renderer_notes(self):
            from mdprint.setting_info import renderer_note
            for key in ('content.table_span', 'content.span_wide_tables', 'content.span_min_table_cols', 'content.table_wrap'):
                note = renderer_note('chromium', key); self.assertIn('Vivliostyle', note, key)
                self.assertIn('planner', note, key); self.assertIn('Vivliostyle panel', note, key)
                self.assertIn('Vivliostyle', renderer_note('vivliostyle', key), key)
    @unittest.skipUnless(have_qt(), 'install mdprint[qt] for Vivliostyle panel tests')
    class VivliostylePanelTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            cls.app = QApplication.instance() or QApplication(['mdprint-viv-tests'])
        def test_buttons_invoke_the_window_actions(self):
            from PySide6.QtWidgets import QWidget

            from mdprint.qt_gui.vivliostyle_panel import VivliostylePanel
            class Host:
                def __init__(self):
                    self.calls = []
                def edit_block_layout(self):
                    self.calls.append('block')
                def compare_table_flow(self):
                    self.calls.append('compare')
                def show_text_flow(self):
                    self.calls.append('flow')
                def show_capabilities(self):
                    self.calls.append('capabilities')
            host = Host(); panel = VivliostylePanel(QWidget(), host)
            self.addCleanup(panel.deleteLater); self.assertEqual(panel.objectName(), 'vivliostyle_dock')
            self.assertEqual(panel.windowTitle(), 'Vivliostyle')
            for button in panel.buttons():
                self.assertTrue(button.isEnabled(), button.text()); self.assertTrue(button.accessibleName())
                self.assertTrue(button.toolTip())
            for button in panel.buttons():
                button.click()
            self.assertEqual(host.calls, ['block', 'compare', 'flow', 'capabilities'])
        def test_buttons_disable_when_host_lacks_actions(self):
            from PySide6.QtWidgets import QWidget

            from mdprint.qt_gui.vivliostyle_panel import VivliostylePanel
            panel = VivliostylePanel(QWidget(), object()); self.addCleanup(panel.deleteLater)
            self.assertFalse(any((button.isEnabled() for button in panel.buttons())))
    return [EngineFieldSetTest, VivliostylePanelTest]
expose(globals(), _load_5())
