# Shareable diagnostics

`mdprint diagnostics` prints a compact report for bug reports and support. It never
includes API keys, tokens, credentials or printer names unless you pass them as
redaction terms; by default absolute paths are removed.

```bash
mdprint diagnostics                         # human-readable, redacted
mdprint diagnostics --json                  # machine-readable
mdprint diagnostics --job current.json     # include job summary + validation findings
mdprint diagnostics --cache                 # include cache size summary
mdprint diagnostics --redact-terms "Office LaserJet,Brother HL" -o diag.txt
mdprint diagnostics --no-redact             # local use only: keep absolute paths
```

## What is included

- mdprint version, Python version, platform system/release/machine, frozen flag
- schema version, token version, token count, registry hash
- renderer availability: styles, folds, WeasyPrint, warm renderer, browser basename,
  Vivliostyle availability
- optional job summary (mode, paper, renderer, input count) and structured validation
  findings (`code`, `severity`, `key`, `message`)
- audit status and failure sentences (paths in messages are redacted)

## Redaction rules

- the user home directory becomes `<home>`
- `%TEMP%` / `%TMP%` becomes `<temp>`
- Windows drive paths and UNC paths become `<path>/<basename>` (the basename keeps
  failure fingerprints useful without exposing directories)
- terms passed with `--redact-terms` (comma-separated) become `<redacted>`
- `--no-redact` disables these rules and adds the absolute `browser_path`

The report is built by `mdprint.diagnostics.build_report()` and is JSON-serialisable;
`format_report()` renders the same data as text.

## Qt diagnostics dialog

**View → Diagnostics report…** opens a preview dialog for the same report. It can toggle
path/term redaction, include the current job summary and validation findings, include cache
usage, switch between human-readable text and JSON, and edit extra redaction terms
(pre-filled with the default printer and any job calibration printer). The preview is exactly
what **Copy report** or **Save report…** uses; nothing is uploaded or sent automatically.
