"""Foundation rails: JobDocument, TaskService, notifications and controllers."""
from __future__ import annotations

import threading
import time
import unittest

from mdprint import fields, job_ops, presets
from mdprint.document import HISTORY_LIMIT, JobDocument


class JobDocumentTest(unittest.TestCase):
    def test_history_transactions_and_dirty_state(self):
        doc = JobDocument(presets.default_job())
        self.assertFalse(doc.dirty)
        self.assertTrue(doc.set_value("content.columns", 2))
        self.assertTrue(doc.dirty)
        self.assertEqual(doc.job.content.columns, 2)
        self.assertEqual(doc.undo_count, 1)
        doc.undo()
        self.assertEqual(doc.job.content.columns, 4)
        self.assertEqual(doc.redo_count, 1)
        doc.redo()
        self.assertEqual(doc.job.content.columns, 2)
        self.assertTrue(doc.can_undo())
        doc.mark_saved()
        self.assertFalse(doc.dirty)
        doc.replace(presets.default_job(), record=False)
        doc.mark_saved()
        self.assertFalse(doc.dirty)
        with doc.transaction("spacing"):
            fields.set_value(doc.job, "content.para_gap_mm", "1.5")
        self.assertEqual(doc.job.content.para_gap_mm, 1.5)
        doc.undo()
        self.assertEqual(doc.job.content.para_gap_mm, 0.8)

    def test_history_cap_is_64_and_reasons_fire_listeners(self):
        doc = JobDocument(presets.default_job())
        seen = []
        unsubscribe = doc.subscribe(lambda _doc, reason, _extra: seen.append(reason))
        for index in range(HISTORY_LIMIT + 10):
            doc.set_value("content.columns", 1 + index % 4)
        self.assertLessEqual(doc.undo_count, HISTORY_LIMIT)
        self.assertEqual(doc.undo_count, HISTORY_LIMIT)
        self.assertIn("history", seen)
        self.assertIn("change", seen)
        unsubscribe()
        before = len(seen)
        doc.set_value("content.columns", 3)
        self.assertEqual(len(seen), before)

    def test_clone_diff_merge_and_apply_patch(self):
        doc = JobDocument(presets.default_job())
        other = doc.clone()
        fields.set_value(other, "content.leading", 1.4)
        diff = doc.diff(other)
        self.assertEqual([change.path for change in diff.changes], ["content.leading"])
        merged = doc.merge(other)
        self.assertEqual(merged.content.leading, 1.4)
        before = doc.undo_count
        self.assertFalse(doc.apply_patch(job_ops.diff_jobs(merged, merged)))  # no-op not recorded
        self.assertEqual(doc.undo_count, before)

    def test_settings_panel_capture_uses_document_signature(self):
        from PySide6.QtWidgets import QApplication

        from mdprint.qt_gui.settings import SettingsPanel

        app = QApplication.instance() or QApplication([])
        panel = SettingsPanel(presets.default_job())
        state = panel._capture_state()
        self.assertIn("job", state)
        self.assertIn("applied", state)
        self.assertIn("locks", state)
        self.assertIsInstance(panel._state_signature(state), str)
        self.assertIs(panel.document.job, panel.job)
        panel.deleteLater()
        app.processEvents()


class TaskAndNotificationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_taskservice_reports_results_progress_and_drops_stale_results(self):
        from mdprint.qt_gui.tasks import TaskService

        results, progress, errors = [], [], []
        service = TaskService(
            max_workers=2,
            on_progress=lambda key, value: progress.append((key, value)),
            on_result=lambda key, value: results.append((key, value)),
            on_error=lambda key, error: errors.append((key, str(error))),
        )
        token = service.submit(lambda t: (t.progress(0.5), "ok")[1], key="render")
        service.wait(2)
        self.assertEqual(results, [("render", "ok")])
        self.assertEqual(progress, [("render", 0.5)])
        self.assertFalse(token.cancelled)
        # A newer submission for the same key cancels and supersedes the old one.
        gate = threading.Event()
        service.submit(lambda t: (gate.wait(1), "old")[1], key="same")
        service.submit(lambda t: "new", key="same")
        service.wait(2)
        gate.set()
        self.assertEqual(results[-1], ("same", "new"))
        self.assertEqual(service.pending(), [])
        service.submit(lambda t: 1 / 0, key="bad")
        service.wait(2)
        self.assertEqual(errors[0][0], "bad")

    def test_cancel_prevents_result(self):
        from mdprint.qt_gui.tasks import TaskService

        results = []
        service = TaskService(on_result=lambda key, value: results.append(value))
        gate = threading.Event()
        service.submit(lambda t: (gate.wait(1), "late")[1], key="long")
        service.cancel("long")
        gate.set()
        service.wait(2)
        self.assertEqual(results, [])
        self.assertEqual(service.pending(), [])

    def test_notification_centre_and_controllers(self):
        from mdprint.qt_gui.controllers import AppController

        controller = AppController(presets.default_job())
        seen = []
        controller.notifications.added.connect(lambda item: seen.append(item))
        controller.notifications.notify("warning", "style", "Check contrast",
                                        actions=("Open diagnostics",))
        self.assertEqual(controller.notifications.latest.severity, "warning")
        self.assertEqual(controller.notifications.latest.actions, ("Open diagnostics",))
        self.assertEqual(len(seen), 1)
        self.assertTrue(controller.apply_override("--mdp-accent", "#112233"))
        self.assertEqual(controller.document.job.css.variables["--mdp-accent"], "#112233")
        self.assertEqual(controller.preview.last_reason, "")
        self.assertTrue(controller.preview.pending_reason)
        generation = controller.preview.schedule("newer")
        self.assertIsNone(controller.preview.finish(generation - 1, "stale"))
        self.assertEqual(controller.preview.finish(generation, "fresh"), "fresh")
        self.assertTrue(controller.undo())
        self.assertNotIn("--mdp-accent", controller.document.job.css.variables)
        self.assertTrue(controller.redo())
        self.assertEqual(controller.document.job.css.variables["--mdp-accent"], "#112233")
        self.assertEqual(controller.notifications.history[-1].source, "style")


if __name__ == "__main__":
    unittest.main()
