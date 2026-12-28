# Goal: Next mdprint roadmap round — workspace 4C

## Telegram answer (2026-12-28)

> `4c only, nothing else`

## Selected subgoals

1. **4C — Workspace layouts (both parts)**
   - Named workspace presets with quick restore (`Ctrl+Shift+1…9`, View menu,
     digit keys in Manage workspace layouts, `quick_restore` helper).
   - Compact layout toggle (`Ctrl+Shift+C`) with narrow sidebars and short sidebar
     labels/icons for small screens.
   - Drag-to-rearrange panels: Documents, Proof, Settings and Console are native
     `QDockWidget`s that can be moved, docked, floated and tabbed; panel visibility
     toggles are in the View menu.
   - Auto-save workspace on close and during work, with crash-safe recovery of
     arrangement, dock layout, active proof tab and open documents. A clean close
     marks the autosave clean; an unclean exit is reported as recovered workspace.
2. **Final verification** — ruff, audit, full offscreen suite, portable one-folder and
   one-file rebuild, minimal-PATH GUI + renderer smoke tests, and docs updates.

## Status

- 2026-12-28: Answer recorded. Workspace quick restore, compact layout, dockable/tabbable
  panels and crash-safe workspace autosave implemented with tests in
  `tests/test_workspace_features.py`, `tests/test_workspace_layouts.py` and existing Qt
  suite coverage. User also requested suggestions 6, 7 and 9 implemented in the same
  workspace slice.
