# Platform v13 delivery

- **96 — Renderer capability matrix & fallback preview** (`mdprint/renderer_matrix.py`): 12-feature capability table for Chromium/Vivliostyle/WeasyPrint, job/Markdown feature inference, gap checks, scored fallback recommendation, non-mutating preview and deep-copied fallback job.
- **107 — Preflight rule packs** (`mdprint/preflight_packs.py`): validated JSON packs over preflight profiles, severity overrides (allow/warn/block/note), plain-language explanations, fix metadata, safe-fix application, built-in/profile pack generation, save/load and SARIF 2.1.0 + evaluation wrappers.
- **105 — Plugin API** (`mdprint/plugins.py`): validated manifest schema (id, semantic version, API v1, kinds style/block/renderer/preflight_pack), sandboxed path resolution, directory discovery, duplicate/error reporting, CSS/JSON/optional Python entry loading with restricted defaults, style application to jobs.
- **110 — Provider/model routing per AI task** (`mdprint/ai_router.py`): routes for style/layout/translation/review with fallback chains, per-task redaction toggle, redaction of emails/phones/secrets/IBAN/Windows paths, token/cost estimates, response cache + disk cache, provider fallback history.
- **116 — Multilingual edition studio** (`mdprint/editions.py`): stable structural segment extraction, per-language status badges (translated/stale/missing/needs_attention), state sidecar, translation memory exact/partial suggestions, glossary warnings, save translation, bilingual and per-language Markdown bundles with manifest.

Tests: `tests/test_platform_v13.py` (9 tests). Baseline 89/97/98 kept intact.

CLI surface (`mdprint/cli_platform.py`): `renderers` (matrix/check), `rulepacks` (list/evaluate JSON/SARIF), `plugins` (discover/load with sandbox), `ai-route` (routes/estimate/redacted preview), `editions` (status/update/bundles). Tests cover all five commands.
