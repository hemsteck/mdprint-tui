# mypy for mdprint

`mypy` is declared in the `dev` extra but had no config, so it had never run. This is the
first, deliberately bounded slice: a config plus one fixed group of modules. **Not**
`--strict` yet — the codebase predates type checking.

## Config

`[tool.mypy]` in `pyproject.toml`:

```toml
[tool.mypy]
python_version = "3.10"      # the project floor (pinned by Python310SyntaxTest)
files = ["mdprint"]
ignore_missing_imports = true
warn_unused_ignores = false
check_untyped_defs = true
```

Run it with `./.venv/Scripts/python.exe -m mypy` (no CLI args; config drives it).

## Progress

| | errors | files |
|---|---|---|
| before (first real run) | **395** | 24 |
| after this slice | **385** | 21 |

10 errors cleared, 3 modules made clean; no new errors introduced.

## Cleared this slice

| module | before | after | how |
|---|---|---|---|
| `mdprint/pdfops.py` | 7 | 0 | index loops over `fitz.Document` (`doc[i]`) instead of iterating it — the stubs have no `__iter__`; `(doc.metadata or {})` for the possibly-`None` metadata |
| `mdprint/dialects.py` | 2 | 0 | separate `section_body` var so a `str \| None` result is narrowed before reuse; `level is not None` guard before `<=` |
| `mdprint/serve.py` | 1 | 0 | annotate `self.last_result: pipeline.BuildResult \| None` |
| `mdprint/session.py`, `mdprint/units.py`, `mdprint/keys.py` | 0 | 0 | already clean |

No `# type: ignore` was used — every fix is a real annotation or narrowing.

## Errors per module (after)

| module | errors |
|---|---|
| `gui/layout.py` | 144 |
| `gui/swatch_ctl.py` | 51 |
| `gui/presets_ui.py` | 48 |
| `gui/widgets.py` | 43 |
| `tui/app.py` | 23 |
| `gui/app.py` | 17 |
| `pipeline.py` | 11 |
| `cache.py` | 11 |
| `gui/theme.py` | 5 |
| `warmbrowser.py` | 4 |
| `mdrender.py` | 4 |
| `impose.py` | 4 |
| `cssbuild.py` | 4 |
| `tui/fields.py` | 3 |
| `overlay.py` | 3 |
| `check.py` | 3 |
| `gui/fontpicker.py` | 2 |
| `cli.py` | 2 |
| `styles.py` | 1 |
| `proof.py` | 1 |
| `folds.py` | 1 |

Everything else (including `pdfops.py`, `dialects.py`, `serve.py`, `session.py`,
`units.py`, `keys.py`) is at 0.

## Five largest remaining clusters (by error code)

1. **`[attr-defined]` — 267.** By far the dominant one; mostly Tk/Tkinter wrapper objects
   whose stubs miss attrs. `gui/layout.py` 139 (lines 36–651), `gui/swatch_ctl.py` 47
   (35–218), `gui/presets_ui.py` 46 (23–239), `tui/app.py` 12 (198–566),
   `gui/widgets.py` 7 (471–826), `pipeline.py` 6 (455–523). Next natural slice: `gui/`.
2. **`[assignment]` — 39.** `gui/widgets.py` 13 (110–1485), `gui/app.py` 7 (154–1182),
   `tui/app.py` 6 (196–617), `cssbuild.py` 2, `tui/fields.py` 2, `impose.py` 2.
3. **`[arg-type]` — 28.** `gui/widgets.py` 9 (all line 73), `gui/app.py` 7 (908–1314),
   `gui/theme.py` 3 (line 349), `tui/app.py` 3, `cssbuild.py` 2, `gui/layout.py` 2.
4. **`[operator]` — 15.** `cache.py` 9 (107–225), `impose.py` 2 (282–286),
   `gui/widgets.py` 2, `mdrender.py` 1, `check.py` 1. `cache.py` is the smallest,
   self-contained candidate for the next non-GUI slice.
5. **`[misc]` — 15.** `gui/widgets.py` 8 (344–1726), `pipeline.py` 2 (399–402),
   `gui/layout.py` 2, plus one each in `overlay.py`, `tui/fields.py`, `gui/app.py`.

Remaining tail: `[union-attr]` 4, `[has-type]` 4, `[func-returns-value]` 4,
`[call-arg]` 3, and 1 each of `[var-annotated]`, `[return-value]`, `[override]`,
`[no-redef]`, `[dict-item]`, `[call-overload]`.
