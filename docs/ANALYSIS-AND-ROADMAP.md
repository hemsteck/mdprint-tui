# mdprint — code & product analysis, improvement backlog and roadmap

> **Status at v1.11.0** (this document was written at v1.3.0; everything below is kept as the
> original analysis, with a running status. Where a claim turned out to be *wrong*, it is
> recorded as wrong rather than quietly deleted — see **Corrections**.)
>
> **Done since v1.3.0:** the whole of Phases 0, 1 and Phase 2's `Session` half; creep and
> signatures; SVG sheet maps; `watch`; the proof sheet and the verso/recto spread; SVG export;
> RTL; WeasyPrint as a verified second renderer; Pygments syntax colour; the settings rework
> (6 tabs, 146 settings, `--set` and `mdprint settings`); GitHub- and Obsidian-flavoured
> Markdown; and the finishing options (footnote shape/numbering, table rules and widths, code
> line numbers, list numbering, page-break keeps, named blocks).
>
> **Currently open:** the `gui/app.py` split (2,638 LOC, still one class) · true 90° page
> rotation outside `nup` · imposition PNG export · a separate cover stock · `mdprint serve` ·
> figure/table numbering and cross-references · running heads · page labels · real bleed with
> marks outside the trim · work-and-turn · labels/cards mode · tiling · the remaining fold
> templates · baseline grid · sidenotes · per-page footnotes via WeasyPrint · micro-justification
> · colour management — and `docs/architecture.md`, which does not exist yet.
>
> **Current size:** 16.0 kLOC in `mdprint/` (~6.9 kLOC of that in `gui/`), 146 settings,
> 142 CLI flags, 19 subcommands, 17 styles, 40 test modules.

### Corrections (claims this document — and the work it described — got wrong)

| Claim | Reality (measured) |
|:--|:--|
| "15 of 16 catalogue styles list a first face that is not installed, so most first builds silently render in the fallback" (item 17 below) | A CSS stack is *for* falling through: 15/16 lead with a download, **0/16 lack an installed face**. Nothing renders in a generic family. The real bug was underneath: **`mdprint check`'s font warning had never fired**, because it read `override_vars` (what the *job* states) instead of the effective table (what the *style* declares). Fixed in 1.11.0 by `cssbuild.effective_vars`, with the warning reserved for "nothing in this stack is installed" and a build-time note for the substitution. |
| "Four options are exposed in the UI/CLI/presets but consumed nowhere" (B6), and a later audit of mine claiming "14 fields no code reads" | **0 of 146 settings are unread.** The real defect was in the writers: `--set` raised `AttributeError` on every *virtual* field key (`content.scale_mode`, the margin pair, the preview page count) and on every bare top-level key (`output_dir`, `renderer`, …), because it wrote attributes directly instead of using the conversion the GUI and TUI share. Fixed in 1.10.0, guarded by `tests/test_fields.py`. |
| "The last complete suite run" (quoted in status reports) | There has been no complete suite run in a single process for a long time: two GUI modules stall inside a Tk `update()` in `setUp` — the same operation sequence completes in **1.44 s** outside the unittest runner. The suite now names the hung test and dumps every thread's stack (`MDPRINT_TEST_TIMEOUT`), so the next attempt to fix it starts from evidence instead of a guess. |

### Architecture (verified, not as-documented)

Scope of this inspection: the whole repository at `C:\Users\Administrator\Documents\mdprint-tui`
(commit `c71751a`, working tree clean). Read: all 29 modules under `mdprint/` (`~12,020` LOC),
`tests/` (24 modules, 421 test functions), `tools/`, `README.md`, `docs/folding.md`,
`requirements.txt`, `mdprint.cmd`, `.gitignore`.
Executed: `doctor`, `styles`, `plan`, a real Edge build, the browser-free test subset
(`test_geometry test_impose test_folds test_presets test_speed_tier` → **91 passed**), module
imports for both front ends, and targeted probes for the findings below. Nothing here is
inferred from the README alone — every defect B1–B11 was reproduced or read in source.

---

## 1. What the program is

A Markdown → **print-ready, already-imposed** PDF engine. It typesets one Markdown file onto a
*logical page*, then imposes those logical pages onto *physical sheets* (booklet signatures,
N-up, one-sheet zines, gate folds). The imposition is the product; the markdown rendering is
ordinary. Two front ends (a Tkinter GUI, a Textual TUI) and one CLI sit on top of the same
engine.

Five modes: `pages`, `nup`, `booklet`, `zine` (this **is** the PocketMod), `pocketfold`.

### Architecture (verified, not as-documented)

```
spec.py ── Job{ContentSpec, SheetSpec, CssSpec}        ← single source of truth (JSON in/out)
tui/fields.py ── 74 declarative Field rows             ← drives CLI flags, TUI form, GUI form
      │
geometry.resolve(job, style) ─► Geometry(page/sheet/grid/margins/scale)
cssbuild.override_vars ─► :root CSS vars + @page literal + ENGINE_BEHAVIOUR
mdrender.build_html ─► <main> markup (frontmatter, TOC, code fit, table spans, figures, drop caps)
render.render_html_to_pdf ─► Edge/Chrome (warm CDP browser, one-shot fallback, WeasyPrint last)
pdfops ─► size normalisation, page numbers, watermark, guides, crop marks
overlay ─► type-area guide rectangles (shared by Tk preview and PDF stamp — one implementation)
impose.build_plan/render_plan ─► Plan(sheets→faces→cells) + show_pdf_page + links + /Rotate
pipeline.build_file/build_job ─► files on disk (print PDF, Leseseiten PDF, CSS, Montage, job.json)
check.py ─► control sheet: build with overlay + prove every cell + measure + report
```

Support: `presets.py` (output/format kinds, locks), `swatch.py` (style samples), `cache.py`
(budget/prune), `fonts.py` (GDI enumeration + favourites), `folds.py` (verified fold templates +
a fold *simulator*), `warmbrowser.py` (hand-rolled RFC-6455 WebSocket speaking CDP — no
third-party dependency), `planview.py`, `paper.py`, `styles.py`.

### Strengths worth protecting

* **One option table, three front ends.** `tui/fields.py` + `spec.py` mean the GUI, TUI and CLI
  cannot drift. This is the single best design decision in the tree.
* **Overlay is one implementation** used by both the Tk preview and the PDF stamp
  (`overlay.py`), so the window cannot promise something the paper omits. The
  `test_overlay_never_adds_text` invariant (guides are strokes only, never text) is exactly the
  right kind of test.
* **`mdprint check` is a real sign-off**, not a smoke test: it re-derives the plan and proves,
  cell by cell, that each imposed panel holds the planned logical page (180° accepted), that
  planned blanks are blank, and that page sizes are uniform.
* **A warm CDP renderer in stdlib only** (`warmbrowser.py`) — 0.65–0.75 s/render vs 1.93 s cold,
  with the port read back from the browser's own `DevToolsActivePort` rather than probed.
* **Verification culture**: objective form-verification tooling (`tools/win_capture.py`,
  `gui_layout_check.py`, `preview_speed.py`), load-gated timing tests (`tests/speed.py`), and
  documented pitfalls. 91 browser-free tests pass in 1.9 s — the pure logic is well covered.
* **Fold correctness is actually proven** — `folds.py` carries a fold simulator whose self-test
  rebuilds the published zine map from the fold, and the pocketfold is honestly declared
  unverifiable-by-folding rather than faked.

---

## 2. Defects (reproduced)

Severity: **H**igh = wrong behaviour/breaks install; **M**edium = user-visible or trust; **L**ow = cosmetic/consistency.

### B1 — H — Cache keys use Python's randomized `hash()`, so the style-sample and preview caches **never hit across runs**
`mdprint/swatch.py:93`, `mdprint/pipeline.py:347, 380, 415`.
Every cache "stamp" is `abs(hash(raw)) % 10**N`. Since Python 3.3 the hash of `str`/`bytes` is
salted by `PYTHONHASHSEED`, which is per-process. Proof — same job, three processes:

```
7447776419
3822682064
7484094443      # swatch_key(default_job(), "09-swiss-minimal") — changes every run
```

Consequences: the README's "cached by a key derived from style + settings, so the pane shows the
cached sample" is only true *within one process*; a restart re-renders all 16 samples and the
page-count render; `.cache/swatches` fills with duplicates, which is precisely the 201 MB/3310-file
bloat that `cache.prune` exists to mop up. **Fix:** a stable digest, e.g.
`hashlib.blake2b(raw.encode(), digest_size=8).hexdigest()`. This one change makes the documented
caching and the cache budget both do their jobs. Add a regression test that spawns two
interpreters and asserts the key is equal (a single-process test cannot catch this).

### B2 — H — `mdit_py_plugins` is imported but not declared as a dependency
`mdprint/mdrender.py:10-11` imports `deflist_plugin`/`footnote_plugin`; `requirements.txt` lists only
`markdown-it-py`, `PyMuPDF`, `textual`. Verified: `mdit_py_plugins` is **installed 0.7.0 here**
(left over), but a clean `pip install -r requirements.txt` yields an `ImportError` on the first
render (footnotes and definition lists are unconditional). **Fix:** add `mdit-py-plugins>=0.4,<1`
and add a test that imports every module in the package.

### B3 — M — The typeset HTML is hard-coded `lang="de"`
`mdprint/mdrender.py:381,384` (`html_document(..., lang: str = "de")`). Chromium uses the document
language for hyphenation and `lang`-sensitive line breaking, so English documents are hyphenated
with German rules while the interface is English. **Fix:** derive `lang` from the front matter
(`lang:`/`sprache:`) with an `en`/configurable default, and add a `--lang` flag.

### B4 — M — The GUI build worker shares the live `Job` with the UI thread
`mdprint/gui/app.py:1768` (`job = self.job`) then `pipeline.build_file(job, md, ...)`, while every
other worker (auto-preview `:1715`, page count `:1158`, swatch `:1269`) correctly uses
`presets.capture(self.job)` — a snapshot. `build_file` also mutates the job
(`job.sheet.pages_per_sheet = _default_pages_per_sheet(job)`, `pipeline.py:109`). So a build running
in the background reads and writes fields the main thread is editing. **Fix:** snapshot for the
build worker too (`job = presets.capture(self.job)`), matching the others.

### B5 — M — The "recent PDF" / Open-PDF path can open the *reading copy* instead of the print sheet
`mdprint/gui/app.py:1923-1924`: `_recent_pdf` filters with `not p.stem.endswith("Reading pages")`,
but the reader PDF is named `..._Leseseiten.pdf` (German stem). The filter is a no-op, and the
reader file is often written last, so it wins `max(mtime)` — Ctrl+O / *Open PDF* / the manual
preview can then show `_Leseseiten.pdf` rather than the imposed sheet the user expects.
**Fix:** exclude `_Leseseiten` (and any known reader suffix from `pipeline`), or drive the choice
from `BuildResult.reader_pdf`/`print_pdf` instead of a fresh directory glob.

### B6 — M — Four options are exposed in the UI/CLI/presets but consumed nowhere
Verified by grep (0 uses outside `spec.py`/`fields.py`):
`SheetSpec.cover_page`, `SheetSpec.fold_marks_on_folded`, `ContentSpec.hanging_indent_mm`,
`Job.heading_max_chars`. They appear as fields, are serialised into presets (`presets.JOB_FIELDS`,
`KIND_PARTS`), and do nothing. `heading_max_chars` is even listed in the `format` preset group.
**Fix:** implement or remove. `heading_max_chars` looks like a de-hyphenation/heading-overflow
idea that was never wired; `cover_page` and `fold_marks_on_folded` are self-explanatory features
worth one small implementation each.

### B7 — M — The TOC has no page numbers, but its field help promises them  ✅ **fixed in 1.3.0**
`mdprint/tui/fields.py:250-251` ("built from h1–h3, with page numbers where they can be resolved")
vs `mdrender._heading_ids_and_toc` (`:290-316`), which emits only `<a href="#slug">` entries.
CSS `target-counter(page)` is never used. **Fix:** either implement page-numbered TOC (needs a
two-pass render: build → read the logical PDF outline pages → re-typeset the TOC), or correct the
help text. The two-pass version reuses `pdfops.resolve_outline_pages`, which already exists.

### B8 — M — German user-facing strings remain in the GUI, CLI and launcher
The project's stated policy is "every user-visible string is English". Reproduced offenders:
`gui/app.py:713` ("eigenes Preset"), `:953` ("… gefunden"), `:1078` ("{count} fest:"),
`:1224` ("mdprint – Cache leeren"), `:1343` ("lassen sich jetzt visuell vergleichen."),
`:1776` ("fertig:"), `:1898` ("fertig"), `:1905` ("Erzeugt:"), `:1954` ("Quelle:"),
`:2036` ("Markdown zu druckfertigen PDFs"), `:2047` ("Preset aktualisieren"), `:856/:871`
("Import/Export fehlgeschlagen"), `:2023/:2026` ("CSS geschrieben/fehlgeschlagen");
`tui/app.py:4-9` (docstring tab names) and the `tab-variablen` id; `mdprint.cmd` all-German
("Erstinstallation", "Fehler beim Erzeugen"). `tools/translate_gui.py` and the skill's
`scan_hardcoded_strings.py` exist for exactly this sweep. **Fix:** re-run the scanner over
`mdprint/` (not `.venv`) and translate; keep the *data* names (`_Leseseiten`, `_Montage`,
`_Kontrolle`) as they are.

### B9 — L — Dark theme does not recolour canvas-drawn content  ✅ **fixed in 1.3.0**
`gui/theme.py:297-322` swaps widget *options* and `Text` *tags*, but `tk.Canvas` items are not
walked, so `widgets.SheetMap` cells (literal `#ffffff`/`#f2f2f2`/`#555555`), the preview guide
overlay and the ruler labels keep their light colours in dark mode. **Fix:** route canvas item
colours through a palette lookup at draw time, or re-`draw()` on theme switch.

### B10 — L — Duplicate import
`gui/app.py:38-40` imports `render` twice in the same `from .. import (...)` clause.

### B11 — L — CLI/TUI small inconsistencies
`tui/app.py:427` globs `*booklet*.pdf` to find "the last PDF" (wrong for every other mode);
`tui/app.py:304` uses the private `pipeline._default_pages_per_sheet` while the GUI uses the public
`pipeline.default_pages_per_sheet`; `cmd_locks` (cli.py:459) calls `F.get_value(store.default_job(), key)`
in a bare `except Exception: pass`.

### B12 — L — README drift
"282 tests" (there are **421** `test_*` functions in 24 modules); the built-in table names the
default preset `a4-1seite` where the canonical id is `a4-1sheet` (`PRESET_ALIASES` maps the
legacy name); "~4.5 min" understates the full Edge-inclusive run (the skill records 12–20 min);
`README.md:13` uses the legacy `--preset a4-1seite` in an example. `__version__` is `1.0.0` with
no changelog.

---

## 3. Improvement backlog

Ordered by leverage. Each is small enough to land independently.

### Correctness & testing
1. **Stable cache keys** (B1) + a cross-process regression test.
2. **`requirements.txt` completeness** (B2) + an "import every module" test + a
   `pip install -r requirements.txt` CI job in a clean venv.
3. **Snapshot the job for every worker thread** (B4); add a GUI test that edits a field during a
   build and asserts the build used the captured values.
4. **Deterministic PDF output**: `impose.render_plan`/`pdfops` save with `garbage=4, deflate=True`
   but no stable `creationDate`; two builds of identical input differ byte-for-byte. Set a fixed
   doc ID/date when `MDPRINT_REPRODUCIBLE=1` (useful for hashing/regression).
5. **TOC page numbers** (B7) via the existing two-pass outline resolution.
6. **`mdprint check` on `pages` mode** currently warns "no reading-pages PDF"; fold that into the
   findings cleanly instead of a warning.

### Code quality / structure
7. **Consolidate length parsing** — three parsers today: `paper.parse_mm` (unused),
   `geometry._length_var`, `cssbuild.parse_len`. One `mdprint/units.py` with a unit table.
8. **Stable sentinel codes**: `pipeline.count_logical_pages` returns `"gezaehlt"/"cache"/"zu_gross"`
   — a German-coded public API pinned by tests. Convert to an `Enum` with a compat shim.
9. **Split `gui/app.py` (2,159 LOC).** Natural seams: `layout.py` (`_build_left/right`),
   `presets_ui.py`, `preview_ctl.py`, `swatch_ctl.py`, `build_ctl.py`, `theme_ctl.py`. The class
   already has the boundaries in its method comments.
10. **Remove dead code**: `paper.grid_fit`, `paper.parse_mm`, `fonts.is_installed`,
    `presets.heading` (test-only), the duplicate import (B10). Gate with `ruff` (`F401/F811/F841`)
    so they cannot return.
11. **Clarify `Job` vs session**: `inputs/output_dir/open_after` already live outside presets;
    formalise a `Session` wrapper so the GUI stops storing `_preview_pages` on the `Job` instance
    (a documented source of `_collect()` write-back bugs).
12. **Type-check baseline**: `mypy --ignore-missing-imports mdprint` with a per-module allowlist,
    growing over time. Several `# type: ignore` markers point at real coercion gaps
    (`mdrender.py:51`, `widgets.py:180`).

### Onboarding / distribution
13. **Packaging**: add a PEP-621 `pyproject.toml` with a `mdprint` console entry point
    (`mdprint = mdprint.cli:main`), keeping `requirements.txt` for `mdprint.cmd`. Enables
    `pipx install .`, which is the natural distribution step for a tool like this.
14. **CI**: GitHub Actions on `windows-latest` running the browser-free modules on every push
    (fast, no Edge needed) and a scheduled/nightly job for the Edge + TUI + GUI modules; upload
    the `check` report PDF as an artifact on failure. `tests/speed.py` already load-gates timing.
15. **`CHANGELOG.md` + version from metadata**; `mdprint --version` reads `importlib.metadata`.
16. **Docs sync** (B12) + a one-page `docs/architecture.md` distilled from this report.

### UX / product
17. **Font-fallback warning on plain `build`** — `check.py` warns about uninstalled first-choice
    fonts; `build` (CLI and GUI) does not. 15 of 16 catalogue styles list a first face that is not
    installed here, so most first builds silently render in the fallback.
18. **Remember more GUI state**: pane sash positions, last-open tab (already), and per-preset
    sidebar scroll.
19. **TOC / bookmark quality**: expose the resolved outline in `BuildResult` so the GUI can show
    "bookmarks: N (2 headings not found)" instead of silently dropping unfindable headings.
20. **`out/` dev-scratch hygiene** — 15 MB of browser profile + probe scripts sit in `out/`
    (gitignored, but noisy). Move dev scratch to `.cache/dev/` and add a `make clean`.
21. **Empty-`out/_gh_token.txt`** and sibling probe files: harmless (empty) but they look like
    leaked secrets in a listing; delete and add a `.gitignore` comment for token-style scratch.
22. **`--json` everywhere**: `plan`, `build`, `check`, `cache`, `fonts`, `presets` already support
    it; add it to `doctor` and `styles --json` (present) — a machine-readable surface makes the
    tool scriptable from other agents.

---

## 4. Extended roadmap

**Status at v1.11.0** — Phase 0 ✅, Phase 1 ✅, Phase 2 ✅ except the `gui/app.py` split (still
open, above); Phase 3: items 2–6 ✅, items 1 and 7 open.

### Phase 0 — Correctness & hygiene (sprint, ~1–2 days) ✅
B1 (stable keys), B2 (requirements), B5 (reader-vs-print selection), B6 (wire or drop the four
dead options), B3 (`lang`), B8 (English sweep), B10, B12 (docs). All are small and independently
verifiable; B1 and B2 are the two that a user would actually notice today.

### Phase 1 — Distribution & guardrails (2–4 days) ✅
`pyproject.toml` + console script; CI (browser-free on push, full on schedule); `ruff` + a growing
`mypy` allowlist; `CHANGELOG`; the two missing regression tests (cache-key stability, requirements
completeness). Outcome: `pipx install .` works, and B1/B2 cannot regress. The lint gate now covers
`tests/` too and caught a real 3.10-syntax regression the moment it was extended.

### Phase 2 — Architecture — `Session` ✅, `gui/app.py` split ❌
Extract `mdprint/units.py`, `mdprint/keys.py` (stable digests in one place) ✅, reproducible output ✅;
**the `Session` ✅ (v1.10.0)**: `mdprint/session.py` holds the preview page count and where it came
from, the field table takes an optional session, and `presets.apply_to_job` no longer copies the
counter from one job to the next — the GUI used to keep it in `job.__dict__`, i.e. inside the
thing presets serialise.  **Also done:** test mode (`MDPRINT_TEST_MODE`: a widget test builds a
window and nothing else — measured 1.4 s, where it used to sit past 240 s) and a per-test
watchdog with a thread stack dump.
**Still open:** split `gui/app.py` (now 2,638 LOC — it grew while waiting). The seams proposed
here — `layout.py`, `presets_ui.py`, `preview_ctl.py`, `swatch_ctl.py`, `build_ctl.py`,
`theme_ctl.py` — are still the right ones; the class's method clusters are `preset` ×8,
`build` ×8, `swatch` ×4, `sample` ×2, `count` ×2. A mixin-per-cluster move is the low-risk
version, and it would also spread the 58 silent `except` blocks across modules that can be
judged individually.

### Phase 3 — Features the engine is one step from (ongoing, prioritised)
1. **True 90° page rotation** — `Geometry.rotate_page` exists but is consumed only by the `nup`
   `auto_rotate` path; wire it through `impose`/`render` so "landscape content, portrait sheet"
   and 4-up-of-landscape stop being expressed by reshaping the page. (Explicitly asked for by the
   skill notes as the "auto-rotate" request.) — **open**
2. **Booklet creep / shingling compensation** — ✅ `sheet.creep_mm` / `--creep`, interpolated by leaf
   depth, toward the spine; derived from `sheet.paper_thickness_mm` when left empty. `Plan.creep`
   carries the per-cell shift and the renderer applies it to the final rect.
3. **Multi-signature booklets with spine width** — ✅ `sheet.signature_pages` / `--signature`; each
   signature is its own nested unit with its own page numbering and its own creep depth, and the
   spine is reported per signature and for the whole book.
4. **Cover support** — ✅ the dead `cover_page` is implemented (`pdfops.add_blank_first`, inserted
   *after* page numbering so the cover stays unnumbered). A separate cover *stock* is still open.
5. **Imposition export to SVG/PNG** — ✅ `mdprint plan --svg` (`mdprint/svgexport.py`): vector sheet
   map with a millimetre viewBox, optional type area; no renderer involved. PNG export is still open.
6. **Watch / batch mode** — ✅ `mdprint watch FILE.md` with `--interval`/`--iterations`, tolerant of a
   failing build and of a file that does not exist yet.
7. **Remote/text mode** — a small `mdprint serve` (HTTP) or a richer TUI "plan-only" view for the
   R1/small-screen case, since the GUI is desktop-only and the TUI needs a terminal. — **open**

### Phase 4 — Quality-of-life (ongoing)
Pane-layout persistence; drag-reorder of inputs (TUI already lists them, GUI could); a
"recent jobs" list beside recent files; per-style sample regeneration button on each gallery card;
a docs site generated from `fields.py` (the help strings are already written for every field).

---

## 5. Verification matrix (how to prove the fixes)

| Change | Proof to run |
|:--|:--|
| B1 stable keys | two subprocesses print the same `swatch_key`/preview stamp |
| B2 dependency | `python -m venv /tmp/x && pip install -r requirements.txt && python -c "import mdprint.mdrender"` |
| B4 snapshot | GUI test: start build, edit a field, assert `BuildResult.geometry` matches the captured job |
| B5 reader/print | build a booklet, assert `_recent_pdf()` returns the print PDF, not `_Leseseiten.pdf` |
| B6 options | grep gate in CI: every `spec` field has ≥1 non-`spec/fields` reader, or is listed as intentionally-unwired |
| B3 language | render an English doc with a long word; assert `html lang='en'` |
| regression suite | `python -m unittest tests.test_geometry tests.test_impose tests.test_folds tests.test_presets` (91 pass, 1.9 s) and the Edge modules separately |

### Added in 1.3.0 — how each one is proven

| Change | Proof |
|:--|:--|
| TOC page numbers (B7) | `tests/test_toc_pages.py` (placeholder → real numbers, `??` on a miss) plus a live build where the TOC reads `Alpha 2 · Bravo 3 · Cygnus 4 · Delta 5` and the headings are searched back at exactly those pages |
| Dark map (B9) | `tests/test_gui.py::TestGuiThemeRepaint` — switch to dark, read the canvas item fills, assert the light palette is gone and the dark one is in use |
| Booklet creep | `tests/test_creep.py` — the plan's shift per leaf *and* a synthetic render proving the placed page moves by `creep × PT_PER_MM` |
| Multi-signature | `tests/test_signature.py` — signature 2's grid equals signature 1's plus the offset; padding invents no page numbers; creep restarts per signature |
| SVG sheet map | `tests/test_svg.py` — parse the file, count cells/lines, check the mm viewBox and that a zine has one cut and a gate fold none |
| `mdprint watch` | `tests/test_watch.py` — `cmd_build` replaced by a counter: rebuild on change, survive a raising build, honour `--iterations` |
| Python 3.10 syntax | `tests/test_packaging.py::Python310SyntaxTest` — `ast.parse(..., feature_version=(3, 10))` over every module (an f-string with a multi-line replacement field is 3.12+ only) |

### Preview handling (v1.4) — what it costs and what is left

The live preview is now 500 ms after the last edit (was 1 200) and typesets 9 000 characters
(was 4 200).  Measured with the warm browser, cold cache per run, `README.md` (41 kB):

| budget | a7-booklet-a4 | nup-4-handout |
|:--|:--|:--|
| 4 200 | 0.44 s min / 0.60 s median | 0.38 s min |
| 9 000 | 0.44 s min / 0.45 s median | 0.45 s min |
| 20 000 | 0.56 s min | 0.58 s min |

So the character budget is nearly free up to 9 000 — the browser's fixed print cost dominates
— which is why the pane can show a *full* sheet.  Perceived update latency after an edit fell
from ~1.8 s (1 200 ms debounce + ~0.6 s render) to ~0.95 s.

Implemented: decoded-image LRU (6), *Fit* dpi snapping to 12 dpi, neighbour prefetch, skip
while minimised, no held file handle.  **Still open, in rough order of value:**

1. **Fold the page count into the auto-preview.** `_maybe_count_pages` currently spends a
   *second* browser render (`pipeline.count_logical_pages`) to learn the real page count for
   the plan.  The auto-preview already typesets 9 000 characters and imposes the first sheet —
   it can return the logical page count it produced, removing a whole render per document (and
   the "estimated" state on the plan).
2. **Key rasters by page content, not by PDF mtime.** A rebuild invalidates every raster even
   for pages that did not change; a content stamp (`get_text()` hash + size) would let "all
   pages" mode reuse them.  Worth ~40 ms per page on a big document.
3. **Progressive painting**: paint at a low dpi immediately, repaint sharp when idle.  A
   96-dpi raster is several times faster than 300 dpi, so edits would land visibly sooner.
4. **Skip the PDF for the 1:1 sample**: it is a single logical page, so the browser's
   `Page.captureScreenshot` (clipped to the page box) would avoid the PDF write/parse/raster
   round-trip.  ~100 ms, but it forks the render path.
5. **Render the sample and the sheet concurrently** (two CDP targets).  Halves wall-clock when
   both panes are live, at the cost of doubling browser CPU — only worth it if the warm
   browser serialises.
6. **Cache the generated CSS per (style, geometry) instead of rebuilding it** on every
   auto-preview.  `cssbuild.build_css` is cheap (<10 ms) but it runs on every keystroke burst.

### The option surface (v1.4) — how each part is proven

| Change | Proof |
|:--|:--|
| The grouping is a property of the table, not of a screenshot | `tests/test_settings.py::GroupingTest` — no key twice, no empty section, every field's section is the one its group claims, the per-element knobs sit with their element, the global controls stay in *Scaling* |
| A field exists end-to-end | `RoundTripTest` walks all 112 fields: the widget value → job → back, every enum choice, an empty box, and (new) that a slider writes a number and never a string |
| A setting reaches the stylesheet | `NewCssSettingTest` — each new field turns into its `--mdp-*` value (a bare hex gets its `#`, a `;`/`{`/`}` value is dropped), and `--mdp-table-break` is checked to be *consumed* by both CSS sources |
| A setting that cannot work as CSS is emitted as markup instead | `test_chapter_breaks_put_a_break_before_each_later_h1` — a break element before h1 #2 and #3 but not #1, and no `--mdp-h1-break` anywhere; a live build went from 1 page to 2 with chapter 2 on page 2 |
| A slider is coupled to a variable that is really used | `test_a_slider_variable_exists_in_the_contract` — every `var=` field's variable is declared in `00_base.css` and read by a rule (this is what found `--mdp-tab-size`, emitted but ignored) |
| The value in force is reported, not guessed | `EffectiveValueTest` + `SliderWidgetTest` — an empty box parks the handle at the value the variable table resolves, the hint names it, the box stays empty and the job keeps `None`; ↺ returns to it |
| Clearing a field cannot break a plan | `test_clearing_a_non_nullable_field_keeps_a_number` + `test_every_field_survives_an_empty_box` — the numeric fields with a real spec default fall back to it instead of `None`, and a plan still builds after every field has been cleared |
| Colour fields are safe | `test_the_colour_swatch_follows_the_box`, `test_a_value_cannot_escape_its_declaration` |

The CLI reaches the new settings through `--css-var NAME=VALUE` (`--css-var accent=1f3a5f` →
`--mdp-accent: #1f3a5f`); adding 22 more flags would have duplicated a table that already has
an escape hatch.

**Startup after the re-cut.** The option table went from 74 to 112 rows, and the start path
(construct + realise + first plan) measures 1.57–2.0 s on this box at ~43 % CPU with the user's
94 Edge processes running, against 1.5 s for a 74-row table on a quiet one. Measured with the
rows removed from the table (`fields_of_tab` patched to return nothing): **0.31 s** with no
rows, **1.03 s** with 59 rows, **1.58 s** with all 112 — so ~10 ms per row under load, of which
one `ttk.Entry` + label + pin checkbox + hint label is ~4 ms of widget creation and ~1 ms of
layout in a plain frame; the rest was the scroll-region cascade (now fixed, −0.4 s) and the
tall-frame layout pass. The absolute threshold stays at 1.5 s rather than being raised: the
arithmetic puts ~38 extra rows at roughly 0.15–0.3 s on a quiet machine, which the budget
absorbs. If start time ever bothers the user, the next step is to build the format blocks
lazily (visible sections first, the rest on idle) — not to raise the number.

---

## 6. Ten-item quick-win list (highest value, lowest risk)

1. Stable cache keys (B1) — one function, three call sites.
2. Add `mdit-py-plugins` to `requirements.txt` (B2).
3. Snapshot the job in the GUI build worker (B4).
4. Fix the reader/print PDF selection (B5).
5. `lang` from front matter + `--lang` (B3).
6. English sweep of GUI/CLI/cmd strings (B8).
7. Wire or delete `cover_page` / `fold_marks_on_folded` / `hanging_indent_mm` / `heading_max_chars` (B6).
8. Remove the duplicate import and the four dead helpers; add `ruff` (B10, I10).
9. `pyproject.toml` + console entry point (I13).
10. Browser-free CI job + the cache-key regression test (I14, I7).

### The dense sidebar, the live pane and the padding pairs (v1.5) — how each is proven

| Change | Proof |
|:--|:--|
| An element scale resizes that element's *text* | `out/_shots/scale_probe.py` builds the same document twice (all scales 1.0 vs 1.6) and reads the font size per element out of the PDF: heading/quote/table/code 1.60×, list 1.60× after `--mdp-list-size` |
| Hints are tooltips, not rows | `test_the_hint_is_a_tooltip_not_a_row` (a string per field, a tooltip per row, opens on demand and closes) + `test_a_tooltip_does_not_outlive_the_window`; the measured effect is 5476 → 3784 px of sidebar |
| The pin is a mark | `test_the_pin_is_a_small_mark` — `▪`, `PIN_OFF` → `PIN_ON` on click, `lock_vars`/`app.locks` still the state anyone reads |
| The value in force is visible | `test_the_value_in_force_is_shown_without_becoming_an_override` — the readout shows `0.34mm` while the box stays empty and the job keeps `None`; overridden → the readout clears and the tooltip says so |
| Padding: all the same or four values | `test_padding_all_the_same_or_four_values` (`"1"`/`"1,2,3,4"`/`"1 2"`/pass-through) + `test_the_four_value_padding_wins_over_the_uniform_one` + the four sliders reported as `setting` in the variable table |
| The live pane is real and costs nothing while hidden | `LivePaneTest` — off by default, leftmost when switched on, worker renders the logical page only when `live` is passed, the choice survives a restart in gui.json |
| Every slider row fits the pane | `test_every_slider_row_is_fully_visible_in_the_sidebar` — every scale mapped, ≥120 px, its ↺ button inside the pane (this is what caught the 100 px squeeze and the sidebar that had to request its width) |

### The audit fixes (v1.5) — two read-only subagents, every claim re-checked

| Finding | Proof it is fixed |
|:--|:--|
| `--mdp-column-width` / `--mdp-table-spacing` were used but declared nowhere | `ContractTest.test_every_variable_used_is_declared_or_emitted` walks every `var(--mdp-…)` in `00_base.css` + `ENGINE_BEHAVIOUR` and fails on one that is neither declared nor emitted |
| `--mdp-quote-indent` was declared and scaled but read by nothing | removed from the base `:root` and `SCALED_LENGTH_VARS`; `test_no_dead_variable_is_scaled` keeps the list honest |
| `sheet.gutter_mm` / `--gutter-mm` did nothing (no reader in geometry, impose, cssbuild, pipeline) | removed from spec/CLI/field table; `test_dead_options_are_gone` pins the absence |
| The style catalogue and sample were unreadable on the light theme (canvas literals at 1.0–1.4:1) | theme-aware `CANVAS_INK` + `_mdp_redraw`; `ContrastTest` asserts ≥4.5:1 for every canvas ink in both themes and that the old literals still fail |
| The style tree's columns (305 px) did not fit its 247 px column and hid "pt" | slimmer columns (118+86+34) plus a horizontal scrollbar; the preset/style labels wrap to their measured width |
