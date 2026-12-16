# 30 proposed improvements for mdprint

Items marked **Implemented** are available in the desktop app. The remaining items are proposals.

## Before printing

1. **Flag stale previews.** Implemented. When a file or setting changes, mark the displayed PDF as out of date until the next successful build.
2. **Confirm the print target.** Implemented. Show the PDF name, printer, paper, copies and scaling in one dialog before sending a job.
3. **Show preflight findings beside the preview.** Implemented. Open the affected face or setting. Image findings highlight the affected region in the sheet sidebar.
4. **Estimate paper use.** The print dialog shows physical sheets per copy and the total for the requested copies. Separate reporting of blank backs remains proposed.
5. **Calibrate duplex alignment.** Print a two-sided test pattern, then save measured horizontal and vertical offsets per printer.
6. **Check printable margins.** Compare the imposed cells and trim marks with the selected printer’s printable area.

## Files and builds

7. **Reorder input files.** Add Move Up and Move Down buttons and keyboard shortcuts. Show the resulting chapter order before combining.
8. **Preview output names.** List the files a build will create and flag duplicate names or existing files before rendering.
9. **Track each input.** Show queued, rendering, finished and failed states alongside each file, with an Open PDF action per result.
10. **Cancel long builds.** Stop between documents, retain completed results and label unfinished inputs.
11. **Retry failed inputs.** Reuse the original settings and skip successful documents when retrying a batch.
12. **Watch source files from the desktop.** Reuse the CLI watcher and offer a choice between refreshing the preview and rebuilding the PDF.

## Preview and layout

13. **Compare revisions side by side.** Synchronize zoom and scrolling between the last two builds and offer a page-by-page difference view.
14. **Navigate by heading.** Populate a preview outline from PDF bookmarks and jump to a chapter with one click.
15. **Link sheet cells to reader pages.** Select an imposed cell to open its logical page, with a way back to the same sheet.
16. **Simulate folding.** Step through a booklet or zine fold and show which numbered panels meet after each step.
17. **Preview actual font substitutions.** Display a sample of the selected typeface and its installed fallback using the current document’s text.
18. **Add a grayscale proof.** Toggle a grayscale view to check table shading, links and diagrams before monochrome printing.

## Settings and accessibility

19. **Explain a setting in place.** Implemented. Bring the information from `mdprint explain` into a context menu showing the effective value and its source.
20. **Compare presets before applying.** Implemented. Show the old and new values and which changes pinned settings will block.
21. **Show validation beside the field.** Implemented. Mark malformed dimensions immediately and give an example in the units the user entered.
22. **Save workspace layouts.** Offer named arrangements for a laptop screen and a large external display, including pane sizes.
23. **Recover unsaved work.** Save a temporary job after edits and offer recovery after an unexpected exit.
24. **Make keyboard navigation discoverable.** Add a searchable shortcut list and show where focus will move between panes.

## Reliability and distribution

25. **Probe the renderer with a real page.** Verify A4 dimensions and expected text before recommending a detected browser. Offer WeasyPrint if the probe fails.
26. **Test both rendering engines in CI.** Run the same short documents through Edge and WeasyPrint and report page count, heading positions and missing text separately.
27. **Make font tests portable.** Use a small licensed fixture font for deterministic layout tests and separate platform-specific font discovery checks.
28. **Verify packaged builds automatically.** Install a wheel in a fresh environment and smoke-test the portable executable outside the checkout.
29. **Measure responsiveness on large jobs.** Track time to first preview, peak memory and page navigation latency on a fixed 200-page fixture.
30. **Offer a redacted diagnostic report.** Let users review and remove document names, local paths and printer identifiers before copying diagnostics.
