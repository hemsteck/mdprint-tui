# UI v6 selected workbench features

Implemented on top of UI v4/v5:

1. **Global activity / undo timeline** (`mdprint/qt_gui/activity_timeline.py`)
   - View → Activity timeline dock capturing setting edits, inline CSS, CSS variable edits, StyleBot apply/reset, style-module applies, batch applies, theme studio changes and workspace switches.
   - Each event stores timestamp, kind, label, diff preview, before/after snapshots and a workbench thumbnail.
   - Table with search filter, per-row **Revert** (before snapshot) and **Jump** (event state), plus **Undo state** / **Redo state** stacks and Clear.
2. **Customizable Workbench action ribbon** (`mdprint/qt_gui/workbench_ribbon.py`, `ribbon_editor.py`)
   - Ribbon embedded in the bottom Workbench strip with actions, toggles and settings fields feeding the existing settings pipeline.
   - Customizer dialog to add/remove, drag reorder, group selected items into compact popup menus (“Group as menu…”), and reset to defaults.
   - Profiles per workspace persisted in `workbench_ribbon/<workspace>`; switching workspace loads its profile.
3. **Time-machine scrubber** (`mdprint/qt_gui/time_machine.py`)
   - Bottom Time machine dock with horizontal filmstrip thumbnails for baseline and every recorded change, plus a 0…N slider.
   - Hover/filmstrip/slider preview updates the preview thumbnail/caption without changing state; release or click restores the snapshot.
   - Named snapshots/branches: save at a position, list in branch combo, restore or delete; thumbnails from live workbench grabs with placeholders.
4. **Custom metric dashboard widgets** (`mdprint/qt_gui/metric_dashboard.py`)
   - View → Metric dashboard dock with cards for Pages, Sheets, Ink coverage, Build time, Preflight findings and Proof diff score.
   - Live values and sparkline histories (last 40 changes); refresh on job changes, build completion and dock visibility.
   - Drag cards to rearrange (mime `application/x-mdprint-metric`) or `move_card(key, index)`; order persisted in `metric_dashboard/order`.
   - Click a card to jump to Proof, Style settings, Console or Preflight; `jump_to(metric)`.

Feature tests live in `tests/test_qt_access_suite.py` under `QtAccessibilityTest`; spec written alongside UI v4/v5 specs.
