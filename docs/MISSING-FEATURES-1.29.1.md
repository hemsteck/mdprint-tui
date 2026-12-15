---
title: "mdprint 1.29.1 — missing features and acceptance criteria"
created: 2026-12-15
type: feature-backlog
scope: "mdprint-tui at ac28cb2"
coverage: "CLI, job schema, rendering, planning, checking, bundling and print workflows"
status: final
---

# Missing features in mdprint 1.29.1

**Start with dependency-aware rebuilding and portable job replay.** Both need the same answer: which source, image, style and settings produced this PDF? Collect that information once. Then use it to rebuild after edits, move a project and recover a damaged sheet without guessing.

This is a proposed backlog, not a list of broken promises. “Missing” means no complete user-facing workflow was identified in the reviewed command surface, job schema, documentation and relevant implementation. Individual building blocks often exist. The [engineering roadmap](ROADMAP-1.29.1.md) covers defects in existing behavior; references such as R2 point there. Proposed names and formats below are not available commands.

## What is already there

- `mdprint/spec.py:18–29,233–280` already has pages, N-up, repeated labels, booklet, zine and pocketfold, plus aliases. Duplex, flip, signatures, creep, bleed and trim marks are not new requests.
- `mdprint/cli_commands.py` already exposes build, print, watch, check, plan, preflight, lint, diff, print history and preset tools. A separate Tk GUI, Textual TUI and small-screen service exist. A second application shell is not a priority.
- `mdprint/pipeline.py:374–419` saves extras, stable job JSON and the previous job, collects assets and applies preflight warnings. `mdprint/bundle.py` already creates ZIPs with sources, assets, CSS, job and a README. The gap is verified, relocatable replay.
- `mdprint/check.py:189–247` verifies imposed cells; `mdprint/proof.py` makes a proof sheet. `mdprint/preflight.py` checks font embedding and image resolution. These are complementary to, not replacements for, visual comparison and physical calibration.

## Selection guide

Priority reflects the likely cost of a wrong print and how much existing work can be reused. **S** means a narrow extension, **M** crosses a few components, **L** needs a new workflow or device/renderer validation. Sizes are relative, not time estimates.

| ID | User outcome | Priority | Size | Start after |
|---|---|---|---|---|
| F01 | Rebuild when a picture or stylesheet changes | First | M | R2, R7 |
| F02 | Move and replay an entire publication | First | M | R1–R3, F01 inventory |
| F03 | Apply a print policy before dispatch | First | M | R4, R5 |
| F04 | See page-level visual changes | Next | M | R8 |
| F05 | Reprint a damaged physical sheet | Next | M | R4, retained final PDF |
| F06 | Calibrate front/back placement per printer | Next | L | R4, F03 |
| F07 | Produce a manual-duplex print pack | Next | M | F05, feed-direction test |
| F08 | Print a different label in each cell | Next | L | R2, stable label geometry |
| F09 | Assemble chapters with section rules | Later | L | F02 |
| F10 | Estimate stock and cost before printing | Later | S | R4, reliable sheet counts |
| F11 | Resume interrupted batch exports | Later | M | F02, R5–R6 |
| F12 | Diagnose font substitutions against a reference | Later | M | F02, F04 useful |

## First release candidates

### F01 — Dependency-aware watch

**Current limit:** `mdprint/cli_commands.py:205–226` constructs the watch set from `job.inputs`; `mdprint/cli_support.py:295` snapshots those paths. A local image or custom stylesheet can change while the Markdown remains untouched. `pipeline.resolve_assets` already supplies part of the inventory.

**Minimum useful version:** build a dependency list per input. Include each Markdown file, resolved local image, selected CSS file and explicitly loaded job file. Track missing local references too, so creating the image repairs the preview. Keep generated output and cache directories out of the set. Display the cause of a rebuild. Coalesce editor save bursts and refresh the list after a successful parse; retain the previous list on failure.

**First test:** extend `tests/test_watch.py`. Replace only the image, then only the stylesheet. Each settled edit triggers one build and the resulting raster changes. Delete and restore the image; the watcher recovers. Writing the generated PDF must not start another build. Use a fake clock for loop tests and one bounded renderer smoke test.

**Boundary:** track local dependencies only. No recursive watch over the entire workspace and no automatic print on change.

### F02 — Portable publication manifest and verified replay

**Current limit:** `mdprint/bundle.py:23–39,90–146` writes a file listing and suggests a rebuild with the first input. `mdprint/cli_support.py:119–124` replaces stored inputs when positional inputs are supplied. A first-file command therefore cannot by itself express the original ordered multi-input job. A settings digest is not a file inventory.

**Minimum useful version:** keep the existing ZIP. Add a versioned machine-readable manifest with ordered relative source paths, logical chapter IDs, a normalized job, local asset mappings, content digests, selected style and renderer/version. Preserve the original job for reference but use a portable copy for replay. Resolve resources relative to the extracted project; select a fresh destination rather than the original machine’s output directory.

**First test:** extend `tests/test_bundle.py` with two directories containing identically named images and chapter names containing spaces. Extract elsewhere, make the originals unavailable and rebuild without positional overrides. Verify chapter order, both image identities, page boxes and text. Alter one image and require a clear mismatch before replay. Do not promise identical PDF bytes across different font or browser environments.

**Boundary:** report missing fonts and renderer differences separately. Do not redistribute installed font files automatically. Keep full machine paths out of the portable manifest where possible.

### F03 — Named preflight policies and dispatch gate

**Current limit:** `mdprint/cli_commands.py:626–648` provides standalone preflight; `print` builds and calls `print_job_results`. A report with warnings and a policy that decides whether to send are different capabilities. R4 must establish honest backend and media reporting first.

**Minimum useful version:** provide editable policies such as Office draft and External print shop. Start with existing font and image findings, missing assets, page-box consistency, required bleed and available stock. Each rule returns a stable ID, actual value, expected value, affected pages and action. Evaluate the exact final PDF. Preview blocked jobs without sending; preserve ordinary PDF export. Do not equate these checks with PDF/X certification.

**First test:** use the same synthetic PDF with an unembedded standard font under both policies. One warns, the other blocks. A marks-only margin must not satisfy a requirement for actual bleed. Assert that a blocked job never invokes a printer, including through `serve.JobServer.print_now`. Verify both the JSON reason and the short user message.

**Decision:** default to warnings for new optional shop requirements. Unsupported explicit printer requests should be handled by R4 independently of policy.

## Proofing and paper handling

### F04 — Visual PDF comparison with highlighted regions

**Current limit:** `mdprint/pdfdiff.py:148–175` checks selected properties. In the audit a red rectangle replaced by a blue one on page 2 returned “identical.” Merely counting all drawings would still miss this case.

**Minimum useful version:** retain the fast structural report. Offer an opt-in raster comparison at a recorded resolution, with per-page changed area, bounding rectangles and an optional overlay PDF. Compare page dimensions first. Render one page pair at a time and expose tolerance; never silently ignore a moved page, changed trim box or inserted page.

**First test:** create the red/blue pair from R8, a repeated identical PDF and a one-line layout shift. Only the changed pages should be marked; the red/blue pair must report page 2 even though text is unchanged. Record the rasterizer version to make noisy comparisons diagnosable. Start in `mdprint/pdfdiff.py` with a separate comparison function and a new `tests/test_visual_diff.py`.

### F05 — Selective physical-sheet recovery

**Current limit:** `plan --pages` supplies a logical page count, not a reprint range. `mdprint/impose.py:578–616` already maps logical pages to output locations. `mdprint/printlog.py:90–137` records activity; it is not a recovery tool.

**Minimum useful version:** select an existing output by file or history entry. Show physical sheet, front/back PDF page indices, logical contents and signature. Export a replacement PDF containing the exact original faces, including intentional blanks, boxes and marks. Do not reflow or reimpose a subset of the Markdown. If a stored PDF has changed, require an explicit new selection.

**First test:** build a numbered booklet with blanks. Pick an inner sheet and compare both extracted faces against the corresponding original rasters and boxes. Reject an out-of-range sheet. For simplex jobs select one face only. A reader-page number must never be silently interpreted as a sheet number.

### F06 — Printer registration and usable-area profiles

**Current limit:** flip and booklet creep describe layout. They do not measure how a particular device shifts the reverse face. A proof sheet is not a saved device calibration.

**Minimum useful version:** export a duplex target with labeled corners, rulers, feed arrow and registration crosses. Let the operator enter measured front/back offsets in millimeters. Store a profile by printer, stock, orientation and flip. Show the correction on a proof before applying it to sheet coordinates. Keep it separate from document margins, binding and progressive creep.

**First test:** add `tests/test_registration.py`. Zero offset must leave existing page positions unchanged. A known reverse-face correction moves content and links together without moving trim boxes. Flag any content newly outside the printable region. Verify portrait and landscape separately.

**Physical acceptance:** print and measure a second target on the intended device. Compare before/after residuals to a user-selected tolerance. Do not label a profile calibrated from PDF coordinates alone.

### F07 — Guided manual duplex

**Current limit:** `sheet.duplex` and flip settings describe the intended result. A simplex-only printer also needs an ordered second pass and a reliable reload instruction.

**Minimum useful version:** export front-pass and back-pass PDFs plus a one-page reload guide. Ask whether the printer delivers face up or down and which edge feeds first; offer a numbered test target when unknown. Preserve blank backs to maintain sheet pairing. Require the operator to confirm the reload; no unattended second dispatch.

**First test:** use distinct front/back identifiers on a short stack with a deliberately blank back. Simulate the supported stack reversals, recombine and compare to the original plan. Reject unknown feed behavior rather than guessing. Share F05’s face mapping, not a second imposition algorithm.

### F08 — Variable-data labels and partial stock

**Current limit:** `mdprint/spec.py:253–256` and `mdprint/impose.py:158–199` describe copies of the first logical page. They are useful for identical labels, not unique records.

**Minimum useful version:** accept a UTF-8 CSV and a Markdown template with named text fields. Preview the column mapping and first populated sheet. Allow a start cell for partially used stock, a per-row quantity and a report of rows that overflow. Treat values as text by default. Keep repeated-label mode unchanged when no data file is selected.

**First test:** use synthetic IDs, accented names, quoted commas, empty values and a long label. Verify each ID lands in its expected cell across a sheet boundary, skipped cells remain empty and overflow names the source row. Compare extracted cell text, not just the plan. Add parser tests separately from `impose` placement tests.

**Boundary:** first ship single-sided records. Paired flashcard backs require a separate mirrored-cell test and physical flip validation.

## Longer-term extensions

### F09 — Chapter-aware publication assembly

`mdprint/pipeline.py:439–457` concatenates in order, keeps the first front matter and inserts page breaks. Extend F02’s ordered chapter records with title override, start on next page or recto, numbering restart and optional divider. Preserve one continuous layout by default. Use resolved page counts, not a guess based on source length.

**Acceptance:** combine chapters with odd and even lengths. Insert a blank only when a recto rule requires one. TOC, bookmarks, page labels and reader-to-sheet mapping must agree after insertion. Warn on conflicting chapter metadata. Defer mixed paper sizes within one imposed signature.

### F10 — Stock and cost estimate

`mdprint/planinfo.py:47–78` exposes counts. Extend the plan with a separate estimate based on physical stock, requested copies, optional spoilage and user-entered costs per sheet and printed side. Distinguish stock from impressions; state how blank backs are charged. Label an estimate based on a supplied page count as provisional.

**Acceptance:** compare a simplex handout, duplex booklet and partly filled label sheet against hand-checked fixtures. Changing copies affects totals, not layout. Missing prices produce quantities only, not invented prices. Never infer actual ink consumption solely from PDF color metadata.

### F11 — Resumable batch export

`mdprint/pipeline.py:537–577` already collects separate build results. Add an opt-in batch record with ordered items, input and dependency digests, effective job, attempt state and output digest. Reuse a successful output only if it still exists and its inputs and settings match. Treat a combined publication as one work item.

**Acceptance:** interrupt a synthetic batch after a successful item, change another item’s image and remove one output. Resume only incomplete, changed or missing products. Preserve input order in the final report. Never repeat a physical print based on a saved batch status.

### F12 — Font substitution and layout drift report

`mdprint/pipeline.py:514–536` already warns on font availability; `mdprint/preflight.py` examines PDF faces. Tie these together with a baseline report per document: requested stack, likely fallback, actual PDF face where identifiable, embedding, page count and first changed heading page. Label uncertain font-to-style attribution instead of guessing.

**Acceptance:** render a fixture in controlled environments with and without the requested face. Report fallback independently from embedding. If metrics change pagination, show the first affected heading and link to an optional F04 proof. No forced font installation or automatic style rewriting.

## Delivery rules and decisions

1. **Use the existing interfaces.** Shared document settings belong in `mdprint/spec.py` and `mdprint/tui/fields.py`; read virtual settings through the common accessors. Device measurements belong in a local printer profile. A one-off reprint selection belongs to the action, not a reusable style preset.
2. **Keep old jobs usable.** New persistent fields should have neutral defaults and load through `Job.from_dict`. Existing output should not change when an extension is off. Preserve English UI strings and stable machine keys.
3. **Test the result at the right layer.** Check decoded images for F01/F02, dispatch calls for F03, pixels for F04, original faces for F05/F07 and measured paper for F06. A screenshot of settings does not prove a printed result.
4. **Choose a track after the first release.** For frequently revised documents choose F04 and F12. For booklet production choose F05–F07. For labels choose F08 before chapter assembly. A complex print queue or a new rendering engine is not a prerequisite for any of these first steps.

## Scope limits

This inventory is grounded in the local checkout, not a comparison with third-party tools or a survey of users. It does not claim that no external script can provide these workflows. No proposed feature was installed or implemented. The [roadmap verification ledger](ROADMAP-1.29.1.md) distinguishes measured behavior from source-based risks and records the incomplete test rerun.
