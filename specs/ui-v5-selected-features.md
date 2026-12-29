# UI v5 selected workbench features

Implemented on top of UI v4 and the packed variants:

1. **Contextual Properties / Quick Edit** (`mdprint/qt_gui/contextual_properties.py`)
   - View → Properties dock; follows focused setting, picked proof block, CSS variable selection.
   - Quick edits apply through the settings pipeline; CSS variables list/overrides; Jump to CSS Workspace (Variables or StyleBot tab).
2. **Properties pinning, multi-select and batch apply** (`mdprint/qt_gui/properties_batch.py`)
   - Quick tray pins `setting:…`, `variable:…`, `block|selector|prop` entries and persists in `contextual/pinned`.
   - Batch target list with extended selection, shared value, affected-count preview with validation errors, one-transaction apply and one-click undo.
3. **Settings recently changed tray** (`mdprint/qt_gui/settings_recent.py`)
   - View → Recently changed dock; tracks session changes via `SettingsPanel.setting_changed(key, before, after)`.
   - Session-original Before / latest After, search filter, Revert, Jump to control, Clear.
4. **UI Scale & Theme Studio** (`mdprint/qt_gui/theme_studio.py`, `theme.py`)
   - View → Theme studio dock; 75–150% live UI scale; Light, Dark, High contrast, Colour-blind (Okabe-Ito) palettes.
   - Accent picker; named tokens (`bg surface ink line accent warning dark`); JSON export/import; reset; persisted in `ui_theme`, `ui_scale`, `ui_accent`, `ui_tokens`.
5. **Named collapsible tab stacks** (`mdprint/qt_gui/tab_stacks.py`)
   - View → Tab stacks dock; per left/right/bottom sidebar column; rename, collapse/expand, drag tabs between stacks with real dock move; persists `tab_stacks/names` and `tab_stacks/collapsed`.
6. **Collapsible sidebar peek rails** (`mdprint/qt_gui/sidebar_peek.py`)
   - Collapse a column to a narrow labeled rail; hover/click shows an overlay list of its panels over the proof; clicking a panel restores the column and focuses the dock.
   - Collapsed state remembered per workspace in `sidebar_peek/<workspace>`; Expand all peek rails action.

Feature tests live in `tests/test_qt_access_suite.py` under `QtAccessibilityTest`.
