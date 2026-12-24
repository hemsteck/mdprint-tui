# CSS style doctor

`mdprint/css_doctor.py` (public facade) and `mdprint/cssdoctor/` (Qt-free core)
answer "what is silently wrong with this style?" with stable rule codes, layer and
line locations and, where safe, one-click fixes. The same engine feeds the CLI and
the Qt **Diagnostics** tab.

## Checks

| Code | Severity | Meaning |
| --- | --- | --- |
| `var.unknown` | warning | A `var(--x)` reference that no base, style, job, module or external CSS layer defines. |
| `var.unused` | warning | An authored custom property (content/CSS override or user CSS) never referenced by any `var()`. |
| `declaration.shadowed` | warning | The same property is declared twice in one rule; the later declaration wins. |
| `duplicate.variable` | warning | A custom property is defined by more than one authored layer; the later layer wins. |
| `contrast.low` | warning | Body text, secondary text or accent on the paper colour is below WCAG AA 4.5:1. |
| `unit.missing` | warning | A geometry length (`width`, `font-size`, `margin`, `padding`, `gap`, `letter-spacing`, …) is a bare non-zero number; only `0` may be unitless. |
| `selector.empty` | warning | A user CSS selector matches no element in the supplied draft HTML. |

Each finding carries `code`, `severity`, `layer`, `line`, `column`, `group`,
`variable`, `message` and an optional serialisable `fix`. `mdprint css doctor`
returns exit code `0` for warnings/clean and `1` if an error-severity finding exists
(usage/file errors are `2`).

## Fixes and dry-run safety

Safe fixes are plain JSON actions:

- `{"action": "set", "key": "css.var.mdp-ink-2", "value": "#000000"}` — writes via
  `fields.set_value`, so CSS override/virtual keys behave like every other writer.
- `{"action": "remove", "key": "css.var.mdp-unused", "layer": "css.variables"}` —
  removes an unused or duplicate override (content/CSS layer aware).

Before a fix is offered, `cssdoctor.fixes.dry_run_fix()` compares a proof digest
(job JSON + style definition + effective CSS variables) before and after applying
the fix to a copy. No-op fixes are dropped (`checked_fix`), and failed actions never
mutate the original job.

## CLI

```bash
mdprint css doctor                    # human-readable findings
mdprint css doctor --json             # machine-readable report
mdprint css doctor job.json --json    # saved job
mdprint css doctor notes.md --html draft.html   # include selector.empty checks
```

The JSON object has `version`, `findings` and `summary` (`by_severity`, `by_code`,
`html_checked`).

## Qt

The CSS workspace includes a **Diagnostics** tab (`qt_gui/css_diagnostics.py`):
severity and semantic-group filters, finding table with layer/line/message/fix
columns, **Re-check**, and **Apply fix**. Applying a fix updates the dialog draft's
variable grids and refreshes the preview; cancelling the dialog still discards it.
All controls carry accessible names and finder rows are read-only.
