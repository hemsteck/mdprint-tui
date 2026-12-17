# mdprint Qt roadmap

The first release goal is a denser, predictable print layout. Keep Qt as the workbench and improve pagination underneath it. Restore the earlier desktop tools that help users choose a style, verify a sheet, or move a job between machines.

The [Vivliostyle implementation roadmap](VIVLIOSTYLE-ROADMAP.md) covers the renderer, Tkinter style and CSS parity, and the layout release tests.

## What Qt already does

Qt opens and reorders Markdown files, combines them or builds separate PDFs, and applies separate style and imposition presets with comparisons and pinned fields. It validates dimensions inline, marks stale proofs, and builds and opens the exact print PDF in one action. It has reader and sheet previews with thumbnails, bookmarks, search, a linked sheet map, clickable preflight findings, and a print confirmation with stock, copies, duplex edge, actual-size scaling, and sheet count. Build comparison links page and zoom between the last two proofs. Dense column comparison estimates pages, sheets, and column width for nearby counts. [Workbench](../mdprint/qt_gui/window.py) · [Settings](../mdprint/qt_gui/settings.py) · [Print confirmation](../mdprint/qt_gui/print_dialog.py)

## Now · Layout and proof correctness

1. **Plan fluid columns before drawing.** Dense can lay out a table across two or three columns and run prose alongside it. It commits earlier prose to one column before seeing the table, which leaves holes above the table. Give the paginator measured blocks, legal breakpoints, and enough lookahead to balance preceding material across the table's columns. Reserve space for the table and let later text continue through the remaining lanes. Keep the visual reading order, heading relationships, and table row order explicit in the plan. [Dense paginator](../mdprint/dense.py) · [Sample Markdown](../examples/dense-print-sample.md)
2. **Give trees and tables their own width controls.** Let users compare automatic, single-, two-, and three-column widths per block. Show where an oversized cell or unbroken path wraps. Keep long tables in source order with repeated headers, and handle a row taller than one page. Print a Markdown details summary as a caption and include its contents. The large benchmark needed manual cleanup of those captions. [Block measurement](../mdprint/dense_content.py) · [Markdown rendering](../mdprint/mdrender.py)
3. **Finish style support alongside the fluid planner.** Qt exposes the shared style and CSS settings. Give each control a renderer-specific explanation, resolve fonts and spacing before the planner measures text, and show the actual renderer and embedded faces in the proof. Add a dedicated variable editor and show the assembled CSS for stylesheet-based jobs. The field inventory records what applies today and what is missing. [Qt style and CSS inventory](QT-STYLE-CSS.md)
4. **Count and proof the job before exporting.** Today the initial sheet map shows the geometry and an example face, and Auto draft shows a small reader proof. Add a background count and an imposed draft with page order, blanks, faces, and sheet count. Label provisional counts until the full document is measured. Reuse measured reader pages when a duplex or folding change leaves their geometry and typography intact. Keep **Build & preview** as the action that saves the PDF. [Plan in Qt](../mdprint/qt_gui/window.py) · [Draft and count pipeline](../mdprint/pipeline.py)
5. **Catch clipping and source defects before print.** Extend the current clickable preflight with source lint, a jump to the file and line, and a highlight on the main proof for overflow, bleed, or image placement. Preserve the last valid proof when an edit fails. Identify the affected block and field when an invalid layout prevents a build. [Qt preflight](../mdprint/qt_gui/preflight_panel.py) · [Markdown lint](../mdprint/lint.py) · [PDF preflight](../mdprint/preflight.py)

**Release check.** Fill the avoidable gap above the first wide table in the bundled sample. On the larger table-and-tree benchmark, preserve 21 headings, 87 data rows, and all 18 tree blocks, with zero margin overflow. Compare page count, printed sheets, and path wrapping at the same A4 margins and type size. The observed reference was 8 pages in Dense, 7 in the Prince prototype, and 8 in Prince with wider trees. Reject any density gain that drops text or changes reading order.

## Next · Restore desktop tools and finish the print workflow

| Missing or partial in Qt | What to ship |
|---|---|
| **Style gallery and font picker** | Restore the Tk gallery and searchable font picker with favourites. Show a short sample from the current document at its actual point size. Distinguish the requested font from the face embedded by the selected renderer. Reuse the style and font services. [Swatches](../mdprint/swatch.py) · [Fonts](../mdprint/fonts.py) |
| **Preset management** | Add rename, delete, import, and export around the existing Apply, Details, and Save actions. Preserve separate imposition and style ownership through JSON round trips. Preview field changes and collisions before replacing a preset. [Preset store](../mdprint/presets.py) |
| **Control sheet and plan export** | Restore the Tk control sheet in Qt. Use the existing cell verification and report generator. Export the current scaled sheet map as SVG with optional type-area guides. Let users open the finished PDF directly from the workbench. [Control sheet](../mdprint/check.py) · [Sheet map](../mdprint/planview.py) |
| **Proof comparison across revisions** | Extend the latest-two comparison with independent file selection, linked position, a jump to the first changed page, and a text or image difference view. Let users compare two column counts or renderers before applying the winner. [Qt comparison](../mdprint/qt_gui/comparison.py) · [PDF diff](../mdprint/pdfdiff.py) |
| **Batch control** | Add per-document progress, cancel between documents, retain completed outputs, and retry failed inputs. Show the planned output paths and collisions before rendering. Add opt-in rebuild-on-save alongside the existing draft refresh. [Qt worker](../mdprint/qt_gui/work.py) · [Build pipeline](../mdprint/pipeline.py) |
| **Physical printer proof** | Check the selected device's printable area as well as the PDF's stock size. Report used blanks and blank backs distinctly from copies and sheets. Add a calibration sheet and per-printer duplex offsets, followed by a test print of selected physical sheets. Preserve front and back pairs when printing a duplex range. [Print confirmation](../mdprint/qt_gui/print_dialog.py) · [Print backends](../mdprint/printout.py) |

**Release check.** A user can choose a typeface from a rendered sample, exchange both preset kinds, export a verification sheet, retry one failed book in a batch, and confirm the physical stock and printable area before sending a duplex job.

## Later · Repeat jobs, review, and distribution

| Missing or partial in Qt | What to ship |
|---|---|
| **Job recovery and history** | Add recent jobs, recoverable unsaved edits, and a build and print history backed by the existing log. Include the exact file, settings, and result. Show one-click open and rebuild actions. [Print log](../mdprint/printlog.py) |
| **Rebuild bundle** | Expose the CLI's bundle export in Qt and add an import-and-review flow. Include Markdown, referenced local assets, settings, and CSS. Verify that a bundle rebuilds from another folder. [Bundle implementation](../mdprint/bundle.py) |
| **Finishing and review aids** | Add grayscale, facing-page and front/back proof views, and step-by-step folds for modes with a verified sequence. Add a keyboard-shortcut reference, live theme selection, and named panel layouts. Qt already remembers one window geometry and splitter layout. [Preview](../mdprint/qt_gui/preview.py) · [Fold templates](../mdprint/folds.py) |
| **Optional Prince renderer** | Prototype a local renderer adapter after the planner defines block widths and reading order. Show discovery and version information in Qt. Run the same table, path, and print-geometry fixtures for Dense and Prince. Antenna House remains unverified. |
| **Packaged Qt verification and diagnostics** | Extend the existing Windows packaged smoke test with real draft and build checks on Linux and Windows. Track time to first useful proof and peak memory on a large job. Restore cache management and a copyable diagnostic report with a preview of included paths and printer names. [CI](../.github/workflows/ci.yml) · [Cache management](../mdprint/cache.py) |

This audit covers the Qt workbench and Dense changes in the current checkout, the CLI features still in the repository, and the previous Tk desktop where relevant.
