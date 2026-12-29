# Style and CSS in mdprint Qt

Choose **Vivliostyle** for measured column spans and automatic paired reading and imposed proofs. **Auto** selects an available stylesheet renderer. Chromium and WeasyPrint are also available as explicit choices. The [settings reference](SETTINGS.md) lists the controls and accepted values shared by Qt and the CLI.

The workbench defaults to **compact UI density** (12 px base font, tighter settings rows and 18 px pins); switch between **Compact** and **Comfortable** in **View → UI density** (persisted as `ui_density`). The options are split into two right-hand docks: **Layout** (Imposition, Output, output preset) and **Design** (Type, Page, Blocks, Style, Document, format preset); both have synchronised search and focus routing, and **View** has separate toggles. The global stylesheet is limited to heading/status/primary-button/error/invalid-input/tab metrics; colour states come from the Fusion palette.

Table **Column sizing = auto** uses measured content-proportional columns from `mdprint/table_columns.py` (per-column min/max bounds, balanced slack, optional delimiter-dash weights); **Min/Max column width (mm)** set the bounds. Table width precedence: per-block options / explicit **Table width** override automatic wide-table grading, the span threshold applies only to auto grading, and **Wrap text around tables** floats stay one column and win over the table width strategy.

The bottom dock area is split horizontally: the **Styling workbench** and the new **Vivliostyle** panel are siblings (`View → Vivliostyle` toggles it). The Vivliostyle panel hosts the engine/flow-only settings (PDF renderer, wide-table flow, short-table page floats, column rule) plus **Block layout…**, **Compare table flow…**, **Inspect text flow…** and **Renderer support…** actions. Table width/span controls stay in the Design → Blocks → Tables section with renderer notes pointing to Vivliostyle when the flow planner is needed; workspace layouts and autosave persist `vivliostyle_visible`.

The CSS workbench **Variables** tab adds a **Group** column and style-group filter beside source filtering; every settings section in all sidebars and every CSS variable group starts expanded. The **StyleBot** tab edits one selector's marked `/* mdprint-stylebot: … */` block in Inline CSS (spacing, border/background, size, typography): pick a block in **Live type (1:1)** to hover-outline and click it, map it to the draft HTML selector, then Apply or Reset (undoable). StyleBot writes only `job.css.extra_css` with marked blocks, preserving existing job/CSS formats.

## Choose and edit a style

- Browse the grouped **Layout** and **Design** right sidebars or search by setting name (search synchronises across both sidebars and focus opens the owning dock/tab). The style gallery renders the current document or a sample, and the font picker lists available families. **Live type (1:1)** displays the current reading proof at actual size.
- Open **Modular style presets** to apply table, code, blocks and figures, typography, or reading-layout settings. Review changes and pins before applying a module, or compare reading and imposed proofs. A print recipe can apply a full style and an ordered stack of modules along with imposition and printer calibration.
- Use **CSS variables** in the sidebar for a searchable summary of declared values and sources. Open **Style → CSS workspace** to edit override maps and inline CSS, check diagnostics, and export the assembled stylesheet. The proof inspector can open the Markdown or the CSS workspace for a selected element.

Style presets own type, page margins, content columns, colours, running heads, numbering, watermarks, inline CSS, and variable values. The job owns the renderer and file paths for styles, fonts, external CSS, and the Markdown vault. Imposition presets own stock, duplex, folding, and physical marks.

## Verify the proof

The stylesheet combines base and style rules, generated print and settings rules, and user CSS. The workspace lists top-level `:root` declarations with their `!important` priority and can list rules matched against a selected draft HTML element. Conditional rules and the final renderer cascade may affect the PDF. Compare the draft or use the printed font and geometry in **View → Inspect element** to check the result.

The **Diagnostics** tab in the CSS workspace runs the [style doctor](CSS-DOCTOR.md): unknown/unused variables, shadowed declarations, duplicate layers, low contrast, missing units and empty selectors, with proof-checked safe fixes.

**Inspect element** opens the right-hand Inspector dock with Element, Tokens in effect and Rules cards. Renderer blocks carry `data-mdp-role`, so the selector prefers role + block key, then block key, then the positional fallback. Token overrides commit through the saved-setting history (undoable); **Copy selector**, **Edit sizing** and **Explain CSS** are available from the dock.

**Variable group presets (varsets)** save and apply one group at a time — Ink & paper, Type, Rhythm, Tables or Code — through the CSS preset scope. The CSS workbench shows a **Group presets** row (scope, saved group picker, Apply group, Save group…) and Effective variables has group chips. Apply merges only the group's variables, keeps explicit/pinned values, and one undo restores every changed key.

Active UI programme: [docs/HERMES-GOAL-UI-MODULAR-TABLES-VIVLIOSTYLE.md](HERMES-GOAL-UI-MODULAR-TABLES-VIVLIOSTYLE.md)
+ [ordered plan](UI-MODULAR-TABLES-VIVLIOSTYLE-PLAN.md) — Layout/Design sidebars,
compact density, measured table columns, a split Vivliostyle bottom panel and the
sheet identification overlay. The [Vivliostyle tests](../tests/test_vivliostyle.py) verify column rules, caption placement, code size, heading keeps, and combined-source layout. Follow remaining preview, sizing, and renderer work in the [roadmap](../ROADMAP.md), the active [style-system 7-idea plan](STYLE-SYSTEM-8-PLAN.md), and the [Vivliostyle production-hardening goal](HERMES-GOAL-VIVLIOSTYLE-PRODUCTION.md) (native PDF bookmarks/outline, last-fragment measurement + bounded retry, gap-fix measurement).
