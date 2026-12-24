# Style contract (mdprint)

Every file in `mdprint/styles/` except `00_base.css` is a **selectable style**.
The generator loads, in this order:

1. `00_base.css` (unless `css.disable_base_css`)
2. the selected style file (unless `css.disable_style_css`)
3. a generated `:root { … }` override block built from `ContentSpec`
4. `css.extra_css_file`, then `css.extra_css` (raw text, last word wins)

## Hard rules for a style file

* **No `@page` rule** — the generator strips any `@page` blocks and injects an
  exact literal one (CSS variables are not accepted in `@page` descriptors).
* No `@import`, no remote `url()`, no fonts fetched from the network.
* All tunable values must be `--mdp-*` variables declared in `:root`. A style may
  add private variables (e.g. `--sw-rail`) but every size/spacing/colour that the
  user could realistically retune must route through a `--mdp-*` variable, so the
  generated override block can win **without `!important`**.
* Avoid `!important` on anything derived from a `--mdp-*` variable.
* Do not change `--mdp-page-w/h` or `--mdp-margin-*`: geometry comes from the
  mode/paper resolver. (They may be listed for documentation value only.)
* Never edit other files; styles are self-contained fragments.

## Block patterns (`mdprint/styles/patterns/`)

Patterns are data-driven fragments listed in `patterns.json`, each with a CSS file
of the same id. Rules must be scoped to `main.mdp-pattern-<id>` (the renderer adds
that class only while the pattern is enabled), use only print units (`mm`, `pt`),
and never declare geometry (`width`, `height`, `margin*`, `position`) or at-rules.
Options are typed choices in `patterns.json`; resolved values reach CSS as
`--mdp-pat-<id>-<option>` variables emitted in the pattern fragment, which the
assembler places after the selected style and before the generated job `:root`.

## What a style is allowed to do

* Set `:root` variables (typography, colour, rhythm, decoration).
* Add decoration rules for the HTML the renderer emits:
  `body`, `main`, `h1…h6`, `p`, `ul/ol/li`, `blockquote`, `pre.mdp-code`
  (`.mdp-wide`, `.mdp-long`, `.mdp-wrap`), `table/th/td`, `img`, `hr`, `dl/dt/dd`,
  `kbd`, `mark`, `figure/figcaption`, `.mdp-title-block`, `nav.mdp-toc`,
  `.mdp-frontmatter`, `li.mdp-task`, `.mdp-box`.
* Use the helper classes `main.mdp-numbered`, `main.mdp-plain-headings`,
  `main.mdp-no-decoration`, `main.mdp-nobox`, `.mdp-num`, `.mdp-center`.

## Fonts

Only fonts actually installed on the machine can render. On this Windows box the
reliably present families are:

`Segoe UI` (Light/Semilight/Regular/Semibold/Bold/Black), `Bahnschrift`
(variable, DIN-like, `font-stretch` works), `Cambria`, `Constantia`, `Georgia`,
`Palatino Linotype`, `Corbel`, `Candara`, `Calibri`, `Tahoma`, `Verdana`,
`Trebuchet MS`, `Times New Roman`, `Arial`, `Cascadia Mono`, `Cascadia Code`,
`Consolas`, `Courier New`.

Therefore a style's stack must list, in order: an optional dropped-in face
(e.g. `"Inter"`, `"Roboto Condensed Light"`, `"Linux Libertine"`, `"Go"` — these
become available when the user points `css.font_dir` at a folder of
.ttf/.otf files, which the generator turns into `@font-face` rules), then one of
the installed families above, then a generic family. Never rely on a font that is
absent from both lists.

## Density and precision

Styles are judged on *distinction* and *precision*, not on how many rules they
contain: each one must be recognisably different in at least three of —
typeface class (serif/sans/mono/condensed), heading system, column device
(rules, rails, tabs, frames), table treatment, list treatment, code treatment,
colour use (monochrome vs one accent vs tints), rhythm (tight block vs airy
paragraphs). Use physical units (`mm`, `pt`) for print geometry, never `px`.
