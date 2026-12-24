# Keyboard shortcuts and accessibility checks

## Keyboard shortcut discovery

**View → Keyboard shortcuts…** (shortcut `Ctrl+Shift+/`) opens a searchable table
of every menu action with its shortcut and menu path. It reports duplicate
shortcuts at the bottom; **Run selected** triggers the chosen action from the
dialog. `mdprint/qt_gui/shortcuts.py` exposes the data layer:

- `action_entries(window)` → entries with `menu`, `label`, `shortcut`, `enabled`,
  `checkable` and the `action` object
- `shortcut_conflicts(entries)` → `{shortcut: [label, …]}` for duplicates
- `ShortcutDialog(entries)` → searchable dialog usable by tests and other windows

## Accessibility check

**View → Accessibility check…** scans the visible interactive widgets under the
main window and lists any control that has no accessible name or label. The check
covers buttons (text/accessible name/tooltip required), text inputs, combo boxes,
sliders, spin boxes and list/table/tree widgets. `mdprint/qt_gui/accessibility.py`
provides `accessibility_findings(root)` and `AccessibilityDialog(root)`.

The workbench main window is kept at **zero findings**; the regression test
`tests/test_qt_accessibility.py` enforces this on every run. Internal Qt children
(`qt_spinbox_lineedit`, `qt_tableview_cornerbutton`) are ignored because they
inherit names from their parent control.

## Current limits

- The dialog shortcuts are discovered from the menu bar; dynamic context-menu-only
  actions are not listed.
- Contrast modes, named workspace layouts and a full focus-order walk remain
  roadmap items (MISSING-FEATURES 7.6).
