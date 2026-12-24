"""Shared M11 EditorSession: baseline, dirty state, transactions and undo/redo."""
from __future__ import annotations

import unittest

from mdprint.qt_gui.editor_session import (
    Change,
    EditorSession,
    Transaction,
    format_saved_tooltip,
)


class BaselineTest(unittest.TestCase):
    def test_capture_sets_saved_baseline_and_clears_dirty(self):
        session = EditorSession()
        session.capture_baseline({"quick.override.content.accent_color": "#111111",
                                  "css.inline": "p { color: red; }"})
        self.assertEqual(session.saved("quick.override.content.accent_color"), "#111111")
        self.assertEqual(session.current("css.inline"), "p { color: red; }")
        self.assertFalse(session.dirty())
        session.set("quick.override.content.accent_color", "#222222")
        self.assertTrue(session.dirty("quick.override.content.accent_color"))
        self.assertTrue(session.dirty())
        session.capture_baseline({"quick.override.content.accent_color": "#222222"},
                                 prefix="quick.")
        self.assertFalse(session.dirty())

    def test_capture_with_prefix_removes_stale_keys(self):
        session = EditorSession()
        session.capture_baseline({"css.override:--mdp-a": "1", "quick.x": "keep"},
                                 prefix="css.")
        session.capture_baseline({"css.override:--mdp-b": "2"}, prefix="css.")
        self.assertEqual(session.saved("css.override:--mdp-a"), None)
        self.assertEqual(session.saved("css.override:--mdp-b"), "2")
        self.assertEqual(session.saved("quick.x"), "keep")
        self.assertFalse(session.has_baseline_prefix("css.override:--mdp-a"))
        self.assertTrue(session.has_baseline_prefix("css.override:--mdp-b"))

    def test_snapshots_are_copies_and_tooltips_are_deterministic(self):
        session = EditorSession()
        session.capture_baseline({"value": "saved"})
        snapshot = session.snapshot
        snapshot["value"] = "mutated"
        self.assertEqual(session.current("value"), "saved")
        self.assertEqual(session.saved_tooltip("value", "Base"), "Base")
        session.set("value", "new")
        self.assertEqual(session.saved_tooltip("value", "Base"), "Base\nSaved: saved")
        self.assertEqual(format_saved_tooltip("Base", "saved", True), "Base\nSaved: saved")
        self.assertEqual(format_saved_tooltip("Base", "saved", False), "Base")
        self.assertEqual(format_saved_tooltip("Base", "", True), "Base")


class HistoryTest(unittest.TestCase):
    def test_set_undo_redo_and_redo_cleared_by_new_edit(self):
        session = EditorSession()
        session.capture_baseline({"a": "one"})
        session.set("a", "two")
        self.assertTrue(session.can_undo)
        self.assertFalse(session.can_redo)
        tx = session.undo()
        self.assertIsInstance(tx, Transaction)
        self.assertEqual(session.current("a"), "one")
        self.assertTrue(session.can_redo)
        self.assertFalse(session.can_undo)
        session.redo()
        self.assertEqual(session.current("a"), "two")
        self.assertFalse(session.can_redo)
        session.set("a", "three")
        self.assertFalse(session.can_redo)
        changed = session.undo()
        self.assertEqual(changed.changes[0], Change("a", "two", "three"))

    def test_transaction_groups_changes_and_rollback_restores_values(self):
        session = EditorSession()
        session.capture_baseline({"a": "one", "b": "two"})
        with session.transaction("pair"):
            session.set("a", "A")
            session.set("b", "B")
        self.assertEqual(session.changed_keys(), {"a", "b"})
        transaction = session.undo()
        self.assertEqual(transaction.name, "pair")
        self.assertEqual(session.current("a"), "one")
        self.assertEqual(session.current("b"), "two")
        session.redo()
        self.assertEqual(session.current("a"), "A")
        with self.assertRaises(RuntimeError):
            with session.transaction("broken"):
                session.set("a", "failed")
                session.set("new", "temporary")
                raise RuntimeError("nope")
        self.assertEqual(session.current("a"), "A")
        self.assertEqual(session.current("new"), None)
        self.assertTrue(session.dirty("a"))

    def test_nested_begin_is_refused_and_noop_transaction_adds_no_history(self):
        session = EditorSession()
        session.capture_baseline({"a": 1})
        session.begin("outer")
        with self.assertRaises(RuntimeError):
            session.begin("inner")
        session.rollback()
        with session.transaction("noop"):
            session.set("a", 1)
        self.assertFalse(session.can_undo)
        self.assertFalse(session.dirty())

    def test_subscribers_are_notified_on_edit_undo_and_redo(self):
        session = EditorSession()
        calls = []
        unsubscribe = session.subscribe(lambda: calls.append(session.dirty()))
        session.capture_baseline({"a": "1"})
        session.set("a", "2")
        session.undo()
        session.redo()
        unsubscribe()
        session.set("a", "3")
        self.assertEqual(calls, [False, True, False, True])
        self.assertTrue(session.dirty())


if __name__ == "__main__":
    unittest.main()
