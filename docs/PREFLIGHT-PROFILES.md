# Named preflight profiles

`mdprint preflight` and the Qt **Preflight** tab evaluate a finished PDF against a
named policy. The same `mdprint.preflight.evaluate()` engine and stable rule codes are
shared by CLI, Qt and `mdprint serve`.

| Profile | Non-embedded font | PDF base-14 face | Image below warn | Image below floor | Blocking image floor |
| --- | --- | --- | --- | --- | --- |
| `office` (default) | block | warn | warn (< 200 dpi) | block (< 100 dpi) | 100 dpi |
| `proof` | warn | allow | warn (< 200 dpi) | warn (< 100 dpi) | none |
| `print-shop` | block | block | warn (< 300 dpi) | block (< 200 dpi) | 200 dpi |
| `large-format` | block | warn | warn (< 150 dpi) | block (< 72 dpi) | 72 dpi |

Stable rule codes:

- `font.not-embedded` — a non-standard font has no embedded program
- `font.standard-14` — a PDF base-14 face is not embedded (every RIP has it, but strict
  print workflows reject it)
- `image.low-dpi` — image below the profile's warning threshold
- `image.below-floor` — image below the profile's blocking threshold
- `pdf.unreadable` — always blocks: nothing can be verified

Aliases: `default`/`standard` → `office`, `press`/`shop` → `print-shop`,
`banner` → `large-format`.

## CLI

```bash
mdprint preflight finished.pdf
mdprint preflight finished.pdf --profile proof
mdprint preflight finished.pdf --profile print-shop --json
mdprint preflight finished.pdf --profile office --fail-on-warning
```

Exit codes: `0` clean for the profile (warnings allowed unless
`--fail-on-warning`), `1` blocked (or warnings with `--fail-on-warning`), `2` the PDF
cannot be read. JSON output keeps the existing `mdprint preflight --json` report keys
and adds a `profile` object with `profile`, `label`, `ok`, `blocked`, `warnings`,
`findings` (`code`, `severity`, `message`, `face`, `page`, `key`, `hint`), `policy`
and `rules`. The top-level `ok` reflects the selected profile.

## Qt

The **Preflight** tab has a **Profile** combo (`Office / in-house`, `Proof only`,
`Print shop`, `Large format / banner`). Changing it re-renders the finding list
immediately; font/image rows still jump to the affected PDF face, source row or
setting. The profile chosen applies to the review pane; production PDFs are never
modified.

## HTTP

```text
GET /build
GET /preflight?profile=proof
```

`/preflight` returns `{"ok": ..., "profile": {...}}`: `200` when the profile passes,
`409` when it blocks, `404` when nothing is built or the build has no preflight
report, `400` for an unknown profile.

## Build warnings

`mdprint.preflight.build_warnings(report, profile_name="office")` uses the same
profiles. Builds keep the existing `preflight: …` lines for the default office
profile; passing another profile emits `preflight [profile]: …` lines.

## Stock, marks, bleed and content rules

Profiles also carry `stock_policy`, `marks_policy`, `bleed_policy`, `content_policy`
(allow/warn/block) and `required_bleed_mm`. Stable codes are `stock.page-size` (empty or
inconsistent page sizes), `marks.missing`, `bleed.minimum` (measured from PDF media/trim
boxes against the profile minimum; print-shop requires 3 mm) and `content.issue` for
caller-supplied content findings. They appear in `ProfileResult.as_dict()["rules"]` and are
shared by `mdprint preflight --profile`, Qt Preflight and HTTP `GET /preflight`.
