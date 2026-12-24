# Goal: mdprint next optimization round — filtered GitHub Markdown search and workflow polish

This goal supersedes the completed style-system goal for the active queue. It focuses on
making mdprint faster and more pleasant for daily document work, starting with GitHub
import filtering and then the highest-value workflow improvements surfaced by the
recurring Telegram check-ins.

## Mission

1. **GitHub Markdown search filtering** — let the user narrow GitHub repository and
   Markdown-file searches before anything is downloaded:
   - filter by filename/path text or glob (e.g. `docs/**`, `*README*`, `*.md`),
   - folder/subdirectory scope (with/without recursive), Markdown-only switch covering
     `.md`, `.markdown`, `.mdown`, `.mkd` and text variants where safe,
   - exclude patterns with sensible defaults (`.git/`, `node_modules/`, `vendor/`,
     build/cache folders) and editable user patterns,
   - minimum/maximum file size, optional sort (path, name, size, recently updated),
   - live result counts and select-all-filtered / clear-selection actions,
   - remembered last filter plus named filter presets, persisted in the normal app
     preferences/store (never credentials),
   - matching CLI flags and `--json` output on the GitHub search/fetch command,
   - cache lookup keys include the effective filter so filtered and unfiltered fetches
     do not collide, and existing readme/all/subdir modes keep working unchanged.
2. **Other cool functionality** — after the filter core works, implement the highest
   value improvements from the user's Telegram answers and the roadmap/missing catalog
   (candidates: GitHub result previews/snippets, batch actions, recent-job/filter
   quick switching, faster import workflow, better search ergonomics, and any new
   ideas the user selects). Each addition gets tests and documentation and preserves
   existing job/preset/recipe formats and CLI/renderer behaviour unless explicitly
   documented.
3. **Verification loop** — run ruff, audit, full offscreen suite, rebuild both portable
   packages and smoke-test GUI plus auto/chromium/weasyprint/vivliostyle under minimal
   PATH; update README/ROADMAP/MISSING-FEATURES/CHANGELOG/ARCHITECTURE and the plan.

## Constraints

- Keep core (`mdprint/*.py` outside `qt_gui/`) Qt-free and importable without PySide6;
  Qt work belongs in controllers/services/subscribed views.
- Never persist GitHub tokens or credentials; use existing env/dialog credential flow.
- Preserve compatibility facades, job/preset/recipe formats and external behaviour.
- Tests and docs accompany every slice; commit and push coherent slices to origin/main.
- Stop only for unavailable external dependency/credential, physical-printer-only check,
  or a genuine product decision needing user approval.
