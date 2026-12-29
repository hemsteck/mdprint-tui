# mdprint UI v3 — packed workspace variant specs

Reference drawings (exact 3840 × 2160; 12-column grid: 312 px columns, 8 px gutters, top chrome y 0–104, status y 2124–2160):

- `out/fully-packed/variant1-fully-packed.svg|png` · `out/ux-templates/variant1-ux-template.svg|png`
- `out/fully-packed/variant2-fully-packed.svg|png` · `out/ux-templates/variant2-ux-template.svg|png`
- `out/fully-packed/variant5-fully-packed.svg|png` · `out/ux-templates/variant5-ux-template.svg|png`

## Panel inventory (30 panels, all reachable)

Command Deck · Documents · Outline & Pages · Imposition · Proof · Preflight & Findings · Layout · Document · Blocks · Typography · Style · **CSS Workspace** · Style Gallery · Inspect · Modules · Patterns · Workbench · Console · Notes & Annotations · Build History · AI Prompts & Generations · Swatches & CSS Variables · Contextual Engine Bay (More / Vivliostyle) · Workspaces & Options · Fonts & Assets · Presets Library · Paper & Sheet Calculator · Print & Output Queue · Diagnostics & Help · Status.

## Qt slot contracts (implemented in `mdprint/qt_gui/dock_variants.py`)

| Variant | Action | Qt mapping (1600×900 verified) |
|---|---|---|
| **1 · Total Cockpit 4K** | View → Workspace variants → Variant 1; combo item | Left: Documents/Outline, Imposition/Findings (+Calculator tab). Centre: Proof + Workbench strip. Right columns: **CSS Workspace full-height dedicated** (200×833 at x 666), Layout/History (+Presets/Print queue tabs), Blocks/Swatches (+Patterns/Fonts), Style full-height 180×833, Inspect/Notes (+AI Prompts/Diagnostics). |
| **2 · Command Center Matrix** | Variant 2 action; combo item | Left same rails. Centre proof block 338×607 at x 372. Right matrix columns: CSS Workspace/History (190×504 / 190×299), Layout/Swatches (170), Blocks/Gallery (170), Style full-height (170×833), Inspect/Notes (160). |
| **5 · Dense Asset Atlas** | Variant 5 action; combo item | Left same rails. Proof anchor 388×667 at x 352. **CSS Workspace full-height dedicated** 180×833 at x 746; Layout/Swatches 165; Style/Gallery 165; Blocks/Inspect 160; Modules/History(+Print queue)/Notes 160. |

## Option exposure ("when needed")

- Search/Advanced across settings; Outline search filters headings; CSS Workspace has Variables / Inline CSS / StyleBot tabs.
- More overflow: Layout / Blocks / Document always visible; Modules + Vivliostyle appear contextually or from More.
- Workspace selector in Workbench control centre: Standard (all info), Proof, Print check plus V1/V2/V5; Save / Layouts buttons manage named workspaces; Lock / All / CSS quick controls.
- Applied variants autosave (`workspace_autosave/state`) and persist `workspace_variant`; fresh window restores layout + selector.

## Evidence

- `out/slice2-v1.png`, `out/slice3-v2.png`, `out/slice4-v5.png`, `out/slice5-workbench.png`
- Tests: `tests/test_qt_access_suite.py` variant 1/2/5 layout geometry, workbench selector/control centre, persistence/search/focus/resize.
