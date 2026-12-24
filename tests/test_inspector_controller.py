"""InspectorController tests: selection, overrides, proof actions and AppController wiring."""
from __future__ import annotations

import unittest

from mdprint import presets
from mdprint.document import JobDocument
from mdprint.qt_gui.controllers.inspector import InspectorController
from mdprint.qt_gui.controllers.preview import PreviewController
from mdprint.qt_gui.notifications import NotificationCentre


class InspectorControllerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.doc = JobDocument(presets.default_job())
        self.notes = NotificationCentre()
        self.preview = PreviewController(self.doc)
        self.controller = InspectorController(self.doc, preview=self.preview,
                                               notifications=self.notes)
        self.seen = []
        self.controller.element_changed.connect(self.seen.append)

    def test_selection_explain_sizing_and_copy_selector(self):
        self.assertFalse(self.controller.request_explain())
        self.assertEqual(self.notes.latest.severity, "warning")
        self.assertFalse(self.controller.copy_selector())
        element = {"role": "heading", "text": "Title"}
        self.assertIs(self.controller.set_element(element, 'h1[data-mdp-role="heading"]'), element)
        self.assertEqual(self.controller.selector, 'h1[data-mdp-role="heading"]')
        explained, sized, copied = [], [], []
        self.controller.explain_requested.connect(explained.append)
        self.controller.sizing_requested.connect(sized.append)
        self.controller.selector_copied.connect(copied.append)
        self.assertTrue(self.controller.request_explain())
        self.assertTrue(self.controller.request_sizing())
        self.assertEqual(explained, [element])
        self.assertEqual(sized, [element])
        self.assertEqual(self.controller.copy_selector(), 'h1[data-mdp-role="heading"]')
        self.assertEqual(copied, ['h1[data-mdp-role="heading"]'])
        self.controller.clear()
        self.assertIsNone(self.controller.element)
        self.assertEqual(self.controller.selector, "")
        self.assertIsNone(self.seen[-1])

    def test_override_set_undo_redo_and_remove_in_one_undo(self):
        changed = []
        self.controller.override_changed.connect(lambda name, value: changed.append((name, value)))
        self.assertTrue(self.controller.apply_override("--mdp-accent", "#112233"))
        self.assertEqual(self.doc.job.css.variables["--mdp-accent"], "#112233")
        self.assertIn("inspector override --mdp-accent", self.preview.pending_reason)
        self.assertEqual(changed[-1], ("--mdp-accent", "#112233"))
        self.assertEqual(self.notes.latest.source, "inspector")
        # Without -- prefix the variable is normalised.
        self.assertTrue(self.controller.apply_override("mdp-rule", "#444444"))
        self.assertEqual(self.doc.job.css.variables["--mdp-rule"], "#444444")
        self.assertTrue(self.controller.remove_override("--mdp-accent"))
        self.assertNotIn("--mdp-accent", self.doc.job.css.variables)
        self.assertIn("--mdp-rule", self.doc.job.css.variables)
        self.assertFalse(self.controller.remove_override("--mdp-accent"))
        # One undo restores the removed override.
        self.doc.undo()
        self.assertEqual(self.doc.job.css.variables["--mdp-accent"], "#112233")

    def test_invalid_variable_and_missing_value_feedback(self):
        self.assertFalse(self.controller.apply_override("", "#fff"))
        self.assertEqual(self.notes.latest.severity, "error")
        with self.assertRaises(ValueError):
            self.controller.remove_override("   ")

    def test_app_controller_composes_inspector(self):
        from mdprint.qt_gui.controllers import AppController

        app_controller = AppController(presets.default_job())
        self.assertIsInstance(app_controller.inspector, InspectorController)
        self.assertTrue(app_controller.inspector.apply_override("--mdp-accent", "#abcdef"))
        self.assertEqual(app_controller.document.job.css.variables["--mdp-accent"], "#abcdef")
        self.assertEqual(app_controller.inspector.document, app_controller.document)


if __name__ == "__main__":
    unittest.main()
