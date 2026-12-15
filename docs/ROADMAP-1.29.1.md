---
title: "mdprint 1.29.1 — engineering audit, fixes and roadmap"
created: 2026-12-15
type: engineering-review
scope: "mdprint-tui at ac28cb2"
coverage: "Source review, focused unittest runs, CLI probes and PDF inspection on Windows"
status: final
---

# mdprint 1.29.1 — engineering audit and roadmap

**Status: every finding below is fixed** — R3 in 1.30.0, R1, R2 and R4–R9 in 1.31.0.  The
sections that follow are the record of what was wrong at `ac28cb2`; they are kept so the
next session does not re-derive the defects, not as an open backlog.

| ID | Fixed in | What landed | Guards |
|---|---|---|---|
| R1 | 1.31.0 | `build_file(..., outdir=)`; combined destination resolved before the scratch dir (first input's folder when no `--out`); `result.source`/`result.sources` are the chapters, never `gesamt.md` | `tests.test_combine` `test_combined_outputs_survive_without_out`, `test_cli_combined_build_without_out_leaves_its_pdf_after_exit` |
| R2 | 1.31.0 | new `mdprint/merge.py`: per-chapter resolution of inline images, `<img src>`, reference definitions and `![[image.png]]` embeds to quoted root-relative file URLs; colliding reference labels renamed per chapter; missing images warn with chapter and reference; bundle README lists every input | `tests.test_combine` `test_chapter_local_images_keep_identity`, `test_an_obsidian_image_embed_resolves_in_its_own_chapter`, `test_a_missing_chapter_image_names_its_chapter_and_reference`, `test_combined_bundle_rebuilds_away_from_the_originals` |
| R3 | 1.30.0 | flag presence tracking, one override conversion table, `plan_dict.trim_mm` | `tests.test_cli_precedence` |
| R4 | 1.31.0 | `printout.CAPABILITIES` + `_shell_refusal` (shell refuses printer/copies, same decision for dry run and dispatch), `printout.stock_mismatch` refusal in `print_job_results` (also for `serve`), honest shell report wording, `plan_dict.media_mm`/`bleed_mm`/`crop_marks` + plan warning when the sheet outgrows the paper | `tests.test_printout` `ShellRefusalTest`, `StockFitTest`; `tests.test_serve_print` refusal case |
| R5 | 1.31.0 | `build`/`print`/`check --json`: stdout is one JSON document, all human text to stderr; `print --json` is a versioned `{version, dry_run, builds, dispatch}` report | `tests.test_cli.OutputContractTest.test_build_json_is_one_document` |
| R6 | 1.31.0 | failed inputs named with reason on stderr even under `--quiet` and in JSON mode; `print` dispatches nothing if any input failed | `tests.test_cli.OutputContractTest.test_mixed_batch_names_failed_source` |
| R7 | 1.31.0 | bounded `watch` returns the last attempt's status (exception, `SystemExit`, non-zero build); unbounded still returns 0 on Ctrl+C | `tests.test_watch.WatchLoopTest` (status + recovery tests) |
| R8 | 1.31.0 | `pdfdiff.compare` adds `scope.checked`/`scope.not_checked`/`raster`; human report says "no differences in checked properties" and names the limits | `tests.test_pdfdiff` colour-only fixture + scope assertions |
| R9 | 1.31.0 | running-head rows moved to the output group (`_sheet`); binding test writes the virtual margin through `fields.set_value`; stale `widows == 3` and `effective_values` assertions rewritten against `effective_vars`; LivePane tests deiconify / opt out of `TEST_MODE` / read the current layout; scrollregion test pumps the 30 ms timer; readability audit exempts the badge glyph and search wash | `tests.test_settings` (module green) |


**Fix combined documents before expanding the print options.** The same two-file build can return success with no surviving PDF, or leave a readable PDF that is missing its source image. These are separate failures. A test that counts pages will miss both.

This review describes commit `ac28cb2` on `master`. It leaves the [historical analysis](ANALYSIS-AND-ROADMAP.md) intact; that document tracks status through 1.11.0. The [feature backlog](MISSING-FEATURES-1.29.1.md) covers new workflows rather than corrections to existing behavior. All changes below are proposed, not implemented. Paths and line numbers refer to the repository root at the reviewed commit.

## What to do now

| Order | Decision | User benefit | Exit condition |
|---|---|---|---|
| 1 | R1–R2: fix merge output and resource ownership | Keep the document and its pictures | Reopen after process exit; inspect image identity and rebuild an extracted bundle |
| 2 | R3–R4: make effective settings and print capabilities explicit | Avoid an unintended paper size, printer or copy count | Compare parser results with PDF dimensions and dry-run dispatch |
| 3 | R5–R7: separate reports from data and preserve failures | Make scripted runs trustworthy | Parse complete stdout and verify per-input results and exit codes |
| 4 | R8–R9: qualify comparisons and stabilize tests | Stop treating a limited check as proof of equivalence | Color-change fixture and targeted regression jobs pass |

**Until fixed:** always specify a permanent `--out` for combined builds. That only solves retention. For image-heavy chapters, build separately and check actual pictures before printing. Inspect the saved job and PDF dimensions rather than relying on overrides alone. If `print --show` selects `shell`, use a PDF viewer with explicit printer, copies and actual-size controls. Do not treat `diff` success as visual approval.

## Architecture worth retaining

| Boundary | Current responsibility | Where to make the next change |
|---|---|---|
| Configuration | `mdprint/spec.py` holds `Job`, content, sheet and CSS specifications. `mdprint/tui/fields.py` describes controls and virtual fields. | Keep one setting definition for GUI, TUI and commands. Record whether CLI flags were supplied instead of inferring intent from a default. |
| Source and layout | `mdprint/dialects.py`, `mdprint/mdrender.py`, `mdprint/mdpasses.py` and `mdprint/cssbuild.py` turn Markdown and styles into a printable document. | Retain the original directory of each chapter through image resolution. Avoid a second, regex-only Markdown parser. |
| Build | `mdprint/pipeline.py` coordinates render, metadata, logical pages, imposition, extras and warnings. | Separate a temporary render input from the persistent output destination and original source list. |
| Physical output | `mdprint/geometry.py`, `mdprint/impose.py`, `mdprint/marks.py` and `mdprint/pdfops.py` handle placement, marks, boxes, links and outlines. | Reuse `impose.bleed_settings` for planning. Check actual PDF boxes before dispatch. |
| Inspection and delivery | `mdprint/planinfo.py`, `mdprint/check.py`, `mdprint/preflight.py`, `mdprint/pdfdiff.py`, `mdprint/printout.py` and `mdprint/printlog.py` answer different questions. | Distinguish a plausible plan, a valid file, a requested print and a confirmed physical result. |

Do not reopen obsolete work blindly. `mdit-py-plugins` is declared in `pyproject.toml:15`. Three independent calls to `stable_key("demo")` returned `8cf40c6846431c20`. The Tk implementation is already split into controllers; `mdprint/gui/app.py` measured 629 lines. The existing audit checks table drift and unread settings, but cannot show that a given flag affected a finished PDF.

## Findings and proposed regression tests

**H** = wrong or missing output, or an unintended print request. **M** = a misleading result or a broken engineering check. **Observed** means exercised here. **Source risk** means the relevant branch was inspected but its physical outcome was not tested. Each RED/GREEN pair is one suggested change set. Future test names are proposals. Run the indicated module before and after each change with `.venv/Scripts/python.exe -m unittest <module> -v` from the repository root.

### R1 · H · Observed — combined output disappears after success

**Evidence:** `mdprint/pipeline.py:169–175,235–239,551–561`. With two scratch Markdown files, `build a.md b.md --combine --quiet --json` returned 0 and reported two logical pages. After exit, `print_pdf`, `job_path`, `css_path` and `source` all pointed to nonexistent files beneath `mdprint_merge_…`. With explicit `--out`, the PDF survived. `_outdir` defaults to the parent of the temporary merged input. The context manager then removes that directory.

- **RED · `tests.test_combine` · `test_combined_outputs_survive_without_out`:** put inputs in two temporary subfolders, omit `--out`, wait for `build_job` to return, then open every advertised artifact outside the merge context. Expect missing paths today. Add a CLI subprocess variant to catch deferred cleanup.
- **GREEN:** resolve the destination before entering `TemporaryDirectory`. Pass an explicit destination into `build_file` or use a per-build copy of the job, retaining the original serialized settings. Default to the first real input’s parent, preserve explicit output and unique naming. Report original sources, not `gesamt.md`, as durable provenance. Keep scratch cleanup enabled.
- **Acceptance:** two builds leave two usable PDFs; stable job history still works. Check a single input, explicit output, `emit_extras=False`, and the downstream `check` path. Never place a test output next to the real examples: copy the fixture first.

### R2 · H · Observed — merged chapters lose relative images

**Evidence:** `mdprint/pipeline.py:227,419,439–457,553–561`; `mdprint/bundle.py:103–112`. Scratch `a.md` contained `![red](pic.png)` with a 100×100 PNG beside it. Alone, page 1 contained a 100×100 image and the asset list included `pic.png`. Combined with a second chapter and explicit output, page 1 contained only a 14×16 image, the asset list was empty and preflight reported 84 dpi. Both builds exited 0. The merged text keeps the relative reference but the HTML base and asset resolver now point at scratch. Counting images alone gives a false pass.

- **RED · `tests.test_combine` · `test_chapter_local_images_keep_identity`:** give two chapters different `pic.png` files with distinct dimensions and pixel digests. Check each page’s embedded image and the resolved asset list. Include a space in one directory name.
- **GREEN:** resolve local image destinations in the originating chapter before discarding its base. Carry an original-to-resolved asset map through rendering and bundling. Preserve code fences, external URLs, fragments, first-chapter metadata and explicit page breaks. Do not globally replace strings or assume all chapters share one directory.
- **Acceptance:** the combined and standalone images agree by decoded content, not just count. Test reference-style Markdown and supported dialect embeds separately. Extract the ZIP away from the source tree and rebuild both chapters with originals unavailable. A missing local file must name its chapter and reference.

### R3 · H · Observed — the same explicit flags resolve differently

`mdprint/cli.py:104–122`; `mdprint/cli_support.py:19–96,98–133,140–196`; `CHANGELOG.md:27–33`. The documented highest priority is an explicit flag. I passed `--paper a5 --columns 3 --set content.columns=2` to `build_parser` and `job_from_args` with the following bases. These are parsed jobs, not measured A5 PDFs.

| Base | Returned `sheet.paper` | Returned columns | Intended |
|---|---|---:|---|
| Fresh | `a5` | 2 | A5, 3 |
| A4 job saved by the demo build | `A4` | 3 | A5, 3 |
| `--preset a7-booklet-a4` | `A4` | 3 | A5, 3 |

Fresh jobs apply sets last. Loaded jobs and presets reapply only selected flags; the override routine omits paper. Simply assigning every argparse default would erase stored settings.

- **RED · `tests.test_cli.SetLayerTest` · `test_explicit_flags_win_on_every_base`:** parameterize the table above. Add the inverse control: no paper flag must preserve an A5 job; an explicitly supplied default A4 must override it. Cover zero values where legal.
- **GREEN:** distinguish absence from an explicit value at parse time. Select a base once, apply `--set`, then only supplied flags through one conversion path. Preserve positional input replacement. Decide and document whether `--job` replaces a simultaneous preset or the pair is invalid; current branching chooses the job.
- **Acceptance:** verify the saved job, plan, generated page size in pages mode, and subsequent reload. Extend the matrix to orientation, renderer, style and CSS variables before removing duplicate construction code.

### R4 · H · Observed dry run + source risk — print intent is not guaranteed

`mdprint/printout.py:71–86,103–127`, `mdprint/cli_support.py:335–363`, `mdprint/cli_commands.py:255–271`. A Windows dry run with printer `AuditOnly` and three copies returned `tool=shell`, `scaled=None` and only a shell print action plus the PDF path. The real branch calls `os.startfile(path, "print")` with no selected printer or copies. The CLI’s generic success line asserts 100% before warning about the shell. **No physical print was sent.**

A second problem is media fit. The demo with `--mode pages --set sheet.bleed_mm=3 --set sheet.crop_marks=full` produced MediaBox 612.283 × 858.898 pt and TrimBox `[8.504, 8.504, 603.779, 850.394]` pt. The equivalent `plan --pages 4 --json` reported only `A4 210x297mm` and font fallback warnings. Dispatch passes nominal `job.sheet.paper`. Actual clipping depends on driver and stock; it was not observed.

- **RED · `tests.test_printout` · `test_shell_rejects_unrepresentable_requests`:** force the fallback with a mocked OS verb. A named destination or multiple copies must yield an actionable refusal and zero dispatches. Check dry run and execution use the same decision.
- **GREEN:** report backend capabilities before dispatch. Do not claim scale, copies or destination that the backend cannot control. Allow a deliberate default-printer handoff only with honest wording. Share that policy with `serve.JobServer.print_now`.
- **Next RED/GREEN · `tests.test_bleed_marks`:** compare planned trim/media to the actual first page for marks-only, bleed-only, both and neither. Expose dimensions from the existing margin helper in `planinfo.py:47–78`. Check available media before sending; when it cannot fit, offer export or larger stock, not silent scaling. Keep `content.bleed_mm` (edge safety) distinct from `sheet.bleed_mm` (media growth). A normal zero-bleed office job is not inherently an error.

### R5 · M · Observed — JSON output contains prose

`mdprint/cli.py:252–253`; `mdprint/cli_commands.py:167–198,240–272`. Parsing the entire stdout of a successful `build examples/demo.md --quiet --json` with the bleed options above raised `JSONDecodeError` at line 2, column 1. The summary and warning precede the array. `print` also writes human reports before serializing build results; its JSON omits dispatch reports by construction.

- **RED · `tests.test_cli` · `test_build_json_is_one_document`:** capture both streams independently. Run `json.loads(stdout)` without slicing, with and without quiet, warnings, proof and bundle. Include partial failure.
- **GREEN:** reserve stdout for one document in JSON mode. Route progress to stderr or suppress it; keep warnings inside results. Preserve the build array. Introduce a versioned print-report format rather than silently changing existing array consumers. Require an explicit dry-run indicator.

### R6 · M · Observed — partial batches hide the failed input

`mdprint/pipeline.py:562–577` collects per-file failures, but `mdprint/cli_commands.py:181–186` only prints rows with a PDF. A quiet build of `examples/demo.md` plus a nonexistent file returned 1 and printed only the successful demo and its Helvetica warning. The exit code is right; the diagnostic is missing.

- **RED · `tests.test_cli` · `test_mixed_batch_names_failed_source`:** assert exit 1, a readable success PDF, missing filename and reason on stderr, and both structured results in JSON mode.
- **GREEN:** render unsuccessful results explicitly, even under `--quiet`; keep successful outputs. For `print`, make partial dispatch an explicit policy before sending any good files. A failed chapter in a single combined publication should stop that publication.

### R7 · M · Observed — bounded watch reports success on failure

`mdprint/cli.py:298–300`, `mdprint/cli_commands.py:219–237`. `watch <absent-file> --iterations 1` printed `FileNotFoundError` and returned 0. The loop ignores `cmd_build`’s return and catches errors, then returns 0. Keeping an interactive watcher alive is useful; a script still needs an outcome.

- **RED · `tests.test_watch.WatchLoopTest` · `test_bounded_watch_returns_last_status`:** exercise an exception, nonzero return, then failure followed by recovery. Simulate changing snapshots, with no unbounded sleeps.
- **GREEN:** remember the latest completed attempt’s status and return it at the iteration limit. Continue on errors for interactive use. Document last-attempt semantics and Ctrl+C separately. Keep the existing recovery tests.

### R8 · M · Observed — `diff` overstates what it checked

`mdprint/pdfdiff.py:148–175`. Two synthetic PDFs had equal page geometry and blank first pages. Page 2 contained a red rectangle in one and a blue one in the other. `mdprint diff` returned 0 and `result: identical`. The comparison checks text, page sizes, fonts and first-page drawing count, not all rendered content.

- **RED · `tests.test_cli` · `test_diff_names_structural_scope`:** pin the color-only case and require the report to name the limits of comparison. Keep the existing text-change case.
- **GREEN:** label the default result “no differences in checked properties”; add a scope field in JSON without removing legacy keys. Preserve fast exit semantics. Treat pixel comparison as a separate opt-in feature, F04.

### R9 · M · Observed — settings tests need more than a Tk workaround

`tests/test_settings.py:79–82,439–445,824,848`; `.github/workflows/ci.yml:29–40`. Two failures reproduced in isolation in 0.019 s: `sheet.running_head` maps to `format` while its section expects `output`; assigning `ContentSpec.margin_mm` raises `AttributeError`. This is not evidence that every other failure is independent of Tk.

- **RED:** run `tests.test_settings.GroupingTest.test_a_field_lives_in_exactly_one_section` and `tests.test_settings.PrintQualityTest.test_binding_never_eats_the_whole_margin` together. Both already fail; preserve the intent of the assertions.
- **GREEN:** decide whether section or group owns navigation, then align the row or document and test a deliberate exception. Set the virtual margin through the shared fields accessor, then verify effective margins and binding in layout. Do not add an unrelated slot to satisfy an obsolete test.
- **Follow-up:** resolve `sheet.paper` in effective values and the `None` versus `3` default separately. Reproduce pane visibility, spread data, scroll geometry and contrast under a mapped Tk window before classifying them. Separate pure checks from display-dependent ones in CI; do not blanket-skip `test_settings`.

## Release plan and improvement backlog

| Phase | Change sets in order | Gate to advance |
|---|---|---|
| A · Document integrity | R1 destination → R2 chapter resources → extracted bundle replay | No temporary paths in promised artifacts. Each chapter’s image survives. Explicit destinations remain untouched by fallback logic. |
| B · Print intent | R3 override matrix → R4 fallback refusal → physical media reporting | Stored values survive omitted flags. Unsupported requests never reach the OS verb. Dry runs agree with the plan. |
| C · Automation | R5 stream contract → R6 batch diagnostics → R7 watch status | A consumer can parse stdout once, identify failures, and decide whether to retry without scanning prose. |
| D · Trustworthy verification | R8 result wording → R9 deterministic failures → display tests | Publish separate pure, renderer and Tk results. Run the full suite before tagging; investigate each remaining failure rather than copying a historical count. |
| E · Product growth | F01 dependency tracking and F02 portable job replay first; defer expensive new render paths | Demonstrate a clean-room rebuild and an image-only edit without stale output. |

**Engineering improvements across phases**

1. Add a small required Windows render smoke job for combine and media boxes on relevant pull requests. The current full workflow runs on schedule or manual dispatch. Keep the fast lane free of actual printer calls. Test the declared Python 3.10 floor alongside the CI 3.12 target before changing support policy.
2. Use per-test scratch roots and bounded subprocesses. Capture module name, elapsed time, renderer and final status on timeout. Keep a failing PDF and normalized job only for synthetic fixtures; never upload private source documents.
3. Address typing by boundary: start with parsed overrides, `BuildResult`, and the backend report. Follow [MYPY.md](MYPY.md); do not mix repository-wide type edits into output-retention fixes. Inventory `fitz` imports before migrating to `pymupdf`; the installed library emitted a deprecation warning.
4. Make font substitution measurable: record effective faces and compare page counts with a known fixture. `audit` found first-choice fonts for 2 of 17 CSS entries including the base; `doctor` reported 16 styles and Inter falling back to Segoe UI. These are different denominators. A missing first choice is not proof that the PDF lacks embedded fonts.
5. Refresh [README](../README.md) after behavior is pinned. Document safe merge examples, JSON stream policy, nominal versus grown media and the limits of `diff`. Keep [SETTINGS.md](SETTINGS.md) generated from the field table.

## Verification ledger

Windows, project `.venv`, Python 3.14.9, mdprint 1.29.1. Edge detected and warm renderer available. Source size: `git ls-files 'mdprint/*.py' | xargs wc -l` reported 22,022 physical lines, not executable LOC. Imported 65 Python module paths excluding `__main__`. `mdprint audit` exited 0. The build of `examples/demo.md` yielded a readable one-page PDF; extracted text began `mdprint Beispieldokument`. No printer was operated.

| Actual run (`python -m unittest` modules below use the project interpreter) | Result |
|---|---|
| `tests.test_cli.SetLayerTest tests.test_combine.MergeTest tests.test_printout tests.test_watch.InputStateTest tests.test_watch.WatchCliTest` | 21 run, OK, 2 skipped. This does not exercise all new cases above. |
| `tests.test_preflight tests.test_creep tests.test_watch tests.test_settings tests.test_cache_keys` | 163 run in 72.341 s; 8 failures, 2 errors, 1 skipped. All reported failures/errors in `test_settings`. |
| Repeat without `tests.test_settings` | Timed out at 180 s without a final result. Cause unknown; not a pass and not attributed to any particular module. |
| Isolated grouping and binding tests from R9 | 1 failure and 1 error reproduced. |

The runs overlap; do not sum them. The full suite, a clean install, CI runners, visual approval of every style, physical duplex alignment and the proposed fixes were not verified here. The changelog’s full-suite results are historical. For a future release, run `.venv/Scripts/python.exe -m unittest discover -s tests -v` after the focused checks, record skips and exit status, and compare the actual generated PDFs as well as the plan.

## Choose the next change

1. **Recommended:** R1 and R2 as separate commits, starting with post-exit PDF existence.
2. If direct printing is in daily use, prioritize R4’s refusal of unsupported named-printer requests in parallel with R1.
3. If this installation is used mainly by scripts, follow R1 with R3 and R5–R7 before any new CLI features.
