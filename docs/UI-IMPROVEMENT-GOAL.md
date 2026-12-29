# Goal — UI improvement: left imposition, split panels, creative workbench

## Objective

Improve the mdprint desktop UI: move Imposition to the left, split and
rearrange the remaining settings panels, split Style and Layout settings into
new dedicated panels, and add creative, productive features selected from a
Telegram survey with the user.

## Fixed directions (from user)

- Move **Imposition** settings to the **left** side of the workspace.
- Split and rearrange the other settings panels.
- Split **Style** and **Layout** settings into new dedicated panels.
- Ask the user on Telegram for new feature ideas; keep the work creative and
  productive without losing existing Qt surfaces or settings.

## Survey

Telegram questionnaire sent to chat `714859385` (see answer log below once
answers arrive); the answers choose the creative features and refine the
panel grouping. Answer log: **pending**.

## Subgoals

1. Collect Telegram survey answers; record chosen panel grouping and features.
2. Move Imposition (Sheet) into a left-side dock; preserve focus, layouts,
   menu visibility and tests.
3. Split and rearrange remaining settings into coherent Layout, Style and
   supporting panels per survey.
4. Deliver the selected creative features with accessibility and Qt tests.
5. Verify (ruff, audit, offscreen Qt suites, startup probe/screenshot, docs)
   and commit/push slices to `origin/main`.

## Verification and constraints

- Preserve all existing Qt surfaces, settings keys, job/preset/schema formats,
  CLI commands and public import facades; core stays Qt-free; modules ≤600 lines.
- No parentless `setVisible(True)`/`show()` startup flashes; no credentials
  persisted; never delete `.venv`, `dist/`, `D:/mdprint-vivliostyle`, user
  jobs/presets/styles/fonts or git history; no portable rebuild unless asked.
- Gate: `ruff check mdprint tests`, `mdprint audit`, offscreen Qt suites
  including workspace/accessibility/startup, startup probe exactly one window
  plus screenshot for visual changes, `mdprint docs --check`; commit and push
  each coherent slice.
