# Portable Windows executable

`mdprint` builds a **standalone Windows console executable** with
[PyInstaller](https://pyinstaller.org): no Python install is needed on the target machine.

Two forms are produced from one spec:

| Artifact | What it is |
| --- | --- |
| `dist/mdprint.exe` | One portable executable (PySide6 + PyMuPDF + Python + WeasyPrint/GTK; Chromium rendering uses system Edge/Chrome) |
| `dist/mdprint-portable/` | Self-contained folder with the executable, Qt/Python libraries, bundled Chromium, Node/Vivliostyle CLI and WeasyPrint + GTK/Pango — all renderers work offline |

The all-renderers package keeps settings, font favourites, print history, AI providers and
caches inside `mdprint-data/` and `_internal/.cache/` beside the executable, so the folder
can be copied to another Windows PC (or a USB stick) and carries its state with it.

Run the executable without arguments to open the desktop window. The console remains available for automation. `--help`, `--version`, `styles`, `doctor`,
`audit`, `build`, and the rest all print to the terminal.

## Build it

Prerequisites (once):

```bash
# from the repository root, in git-bash
.venv/Scripts/python.exe -m pip install -e '.[qt]' pyinstaller
```

Build — the wrapper is the supported entry point:

```bash
bash packaging/build.sh              # both artifacts (default)
bash packaging/build.sh --onefile    # only dist/mdprint.exe
bash packaging/build.sh --onefolder  # only dist/mdprint-portable/
bash packaging/build.sh --clean      # wipe build/ and dist/, then build both
```

Under the hood each form is one PyInstaller run against the single spec:

```bash
# one-folder
.venv/Scripts/python.exe -m PyInstaller --noconfirm --distpath dist --workpath build packaging/mdprint.spec
# one-file
MDPRINT_ONEFILE=1 .venv/Scripts/python.exe -m PyInstaller --noconfirm --distpath dist --workpath build packaging/mdprint.spec
```

PyInstaller is a native Windows program, so the wrapper passes it **relative** paths
(`--distpath dist`) — absolute MSYS paths such as `/c/Users/...` are not translated.

Files involved:

* `packaging/mdprint.spec` — the PyInstaller recipe (one spec, both forms).
* `packaging/mdprint_launcher.py` — the frozen entry point; calls `mdprint.cli.main`
  and forces the standard streams to UTF-8 (see *Gotchas* below).
* `packaging/mdprint.ico` — the exe icon, generated once from `mdprint/qt_gui/icon-256.png`.
* `packaging/build.sh` — the git-bash build wrapper.

## How the code finds its bundled data (the frozen-safe part)

mdprint reads its style catalogue from `mdprint/styles/*.css` and `catalog.json`
**beside its own code**. Under PyInstaller the data files are unpacked into the bundle
(`sys._MEIPASS` for one-file, the `_internal` folder for one-folder), so a path derived
only from the source layout can point at nothing — the trap this packaging step exists to
close.

`mdprint/paths.py` states the resolution in one place:

* `paths.resource_dir("styles")` returns `<repo>/mdprint/styles` from a checkout and
  `<_MEIPASS>/mdprint/styles` in a bundle.
* `mdprint/styles.py` uses it for `STYLE_DIR`, so `mdprint styles` and every build find
  the catalogue in both worlds.

The spec collects the data **into** the `mdprint/` package folder in the bundle
(`"mdprint/styles"`), which is exactly the directory `paths.package_dir()` resolves to.
Because the resolution lives in `paths.py` **and** the data lands where `Path(__file__)`
points, no other module needed a change: `mdprint.audit` (which also globs `styles/*.css`)
keeps working unmodified.

## What is bundled

* The whole `mdprint` package and the libraries it needs at runtime:
  `markdown-it-py`, `mdit-py-plugins`, **PyMuPDF**, `linkify-it-py`,
  Pygments, and the standard library.
* PySide6 with Qt PDF, Qt Print Support, and the platform plugins.
* The styles under `mdprint/styles/` and the icon under `mdprint/qt_gui/`.
* **The package's own `.py` sources**, collected under `mdprint/src/`. `mdprint audit` —
  and the `audit` line of `mdprint doctor` — is the package inspecting its *own source*
  (it walks `*.py` files to count silent excepts, oversized modules and settings nothing
  reads). A frozen build keeps the code in the PYZ archive where no file walk can see it,
  so the check would mis-report every setting as "unread". Shipping the sources as plain
  data (nothing imports from `mdprint/src/`, so it cannot shadow the frozen package) makes
  the exe's audit output **identical** to a source checkout's.

## Vivliostyle offline runtime

The Windows packaging job stages Node, Vivliostyle CLI 11.6.1 and Chromium in the
portable build. The packaged renderer runs from those files. For a local Windows
package, prepare the same directory with an unpacked Chromium distribution that
contains chrome.exe and the Node executable you want to ship.

```bash
.venv/Scripts/python.exe packaging/stage_vivliostyle.py --node path/to/node.exe --browser-dir path/to/chromium --out path/to/staged-vivliostyle
MDPRINT_VIVLIOSTYLE_BUNDLE=path/to/staged-vivliostyle bash packaging/build.sh --onefolder
```

Staging downloads npm packages on the build machine. The finished bundle is the
unit to distribute. For a source checkout, install the CLI separately and put
vivliostyle on PATH, or set MDPRINT_VIVLIOSTYLE to its executable and
MDPRINT_VIVLIOSTYLE_BROWSER to Chromium.

## Bundled renderers (all-renderer package)

The one-folder build can carry every renderer mdprint offers, with no external runtime on
the target machine:

* **Chromium / Edge CDP renderer.** When `MDPRINT_VIVLIOSTYLE_BUNDLE` is staged, the
  Chromium inside `_internal/vivliostyle/browser/` is also the primary CDP browser.
  `render.find_browser()` checks bundled locations first (`_MEIPASS/vivliostyle/browser`,
  `browser/`, `runtime/chromium/`, `runtime/browser/`, `chromium/`) and only then PATH
  and the usual Edge/Chrome install roots. `MDPRINT_BROWSER` or `--browser PATH` overrides
  both. The bundled copy is launched with `--no-sandbox` (the Windows sandbox rejects an
  executable extracted inside the portable folder) and uses the reliable one-shot print
  path instead of the warm CDP browser; system Edge/Chrome keeps the warm renderer.
* **Vivliostyle.** `packaging/stage_vivliostyle.py` stages Node + `@vivliostyle/cli`
  11.6.1 + Chrome for Testing; the spec bundles that directory as `vivliostyle/`.
  `MDPRINT_VIVLIOSTYLE_BUNDLE` also lets a source checkout use the same staged directory.
* **WeasyPrint.** Installed in the build venv and bundled with its Python dependencies
  (cffi, Pillow, FontTools, tinycss2, cssselect2, pydyf, pyphen, tinyhtml5, zopfli).
  The spec explicitly collects the Windows GTK3 Runtime DLLs and `etc/fonts` from
  `MDPRINT_GTK_RUNTIME` (default `C:\Program Files\GTK3-Runtime Win64`).
  `render._prepare_weasyprint()` adds the bundle directory to the DLL search path and
  points `FONTCONFIG_FILE` at the bundled `fonts.conf` before importing WeasyPrint.
  `mdprint doctor` reports `weasyprint   True` in the package.

Build the all-renderer folder (stop running `mdprint.exe` instances first):

```bash
cd /c/Users/Administrator/Documents/mdprint-tui
.venv/Scripts/python.exe packaging/stage_vivliostyle.py \
  --node "C:/Program Files/nodejs/node.exe" \
  --browser-dir "C:/Users/Administrator/AppData/Local/ms-playwright/chromium-1248/chrome-win64" \
  --out D:/mdprint-vivliostyle
MDPRINT_ONEFILE=0 MDPRINT_VIVLIOSTYLE_BUNDLE="D:/mdprint-vivliostyle" \
  .venv/Scripts/python.exe -m PyInstaller --noconfirm --clean \
  --distpath dist --workpath F:/mdprint-build packaging/mdprint.spec
```

The resulting `dist/mdprint-portable/` is about 1 GB (Chrome for Testing + Node +
Vivliostyle + GTK are the bulk). `mdprint.exe` there still opens the Qt GUI with no
arguments and supports the CLI. `MDPRINT_DATA_DIR` overrides the portable
`mdprint-data/` settings directory; a frozen build always uses `mdprint-data` next to the
exe when that location is writable and falls back to `%LOCALAPPDATA%\mdprint` otherwise.

## Verified run (outside the repository)

The exe was copied to a scratch directory outside the repo and exercised there:

```bash
SCRATCH="C:/Users/Administrator/AppData/Local/Temp/mdprint-exe-test"
cp dist/mdprint.exe "$SCRATCH/mdprint.exe"
cd "$SCRATCH"
```

```
$ ./mdprint.exe --version
mdprint 1.22.0
                                                       exit 0

$ ./mdprint.exe styles | head
id                   family      name              pt     density  use
01-ieee-compact      Technical   IEEE Compact      5.00   5        A4/A5 conference paper, A7 booklet
02-blueprint-nested  Technical   Blueprint Nested  4.80   4        A7/A6 technical booklet, A4 plan
03-ledger-mono       Technical   Ledger Mono       4.60   5        A7/A6 ledger, A4 accounts
...                                                            exit 0

$ ./mdprint.exe doctor
health:
  renderer        yes (chromium: msedge.exe)
  fonts           body text: 'Inter' is not installed, using 'Segoe UI'
  settings store  writable — C:\Users\Administrator\AppData\Local\mdprint\presets.json
  audit           1 hard failure(s): big modules: 4 over 900 lines (widgets.py, app.py, cli.py, mdrender.py)

python       3.14.9
browser      C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe
styles       16
folds        True
weasyprint   False
tmp          C:\Users\ADMINI~1\AppData\Local\Temp
warm_renderer True
cache_mb     0.0
                                                       exit 0
```

(Audit reports the same "4 big modules" as a source checkout — the sources are bundled, so
the self-check is faithful. It is a project-health measure, not a failure of the exe.)

A real document was then built from the scratch directory:

```bash
$ ./mdprint.exe build some.md --mode nup --out out
  [fonts    ] body text: 'Inter' is not installed, using 'Segoe UI'
  [fonts    ] headings: 'Inter' is not installed, using 'Segoe UI'
  [layout   ] nup: 148.50x210.00mm logical (2 columns) on A4 297x210mm landscape, 2x1 per side, duplex, typo scaling x1.41
  [render   ] 395 characters Markdown → 31,928 characters HTML
  [pdf      ] msedge.exe (warm, 3.11s)
  [pages    ] 1 logical pages at 148.50x210.00mm
  [outline  ] 1 bookmarks
  [impose   ] 1 sheets, 3 empty slots
  [files    ] some_nup_09-swiss-minimal.css, some_nup_09-swiss-minimal_Montage.txt, some_nup_09-swiss-minimal.job.json

some.md: some_nup_09-swiss-minimal.pdf | Reading pages: some_nup_09-swiss-minimal_Leseseiten.pdf | 1 logical pages → 1 sheets (2x1 per printed side)
                                                       exit 0
```

The PDF was confirmed real with PyMuPDF from the project venv:

```
some_nup_09-swiss-minimal.pdf: 2 page(s), 841.9x595.3pt        # A4 landscape duplex sheet (front+back)
   page1 text: Portable mdprint test This document proves the standalone exe renders a real PDF. A HEADING ...
some_nup_09-swiss-minimal_Leseseiten.pdf: 1 page(s), 421.0x595.0pt   # 148.5x210mm reading page
```

The emitted `some_nup_09-swiss-minimal.css` starts with `/* --- 00_base.css --- */`,
confirming the **bundled** stylesheet (not a source-tree file) drove the render.

## Measured sizes and start-up times

Measured on this machine (Windows 11, Python 3.14.9, PyInstaller 6.22.3):

| | one-file `dist/mdprint.exe` | one-folder `dist/mdprint-portable/` |
| --- | --- | --- |
| size | 39,033,021 B (~37.2 MiB) | 78,978,701 B (~75.3 MiB), launcher 9,666,617 B |
| `--version` start | 3.53 / 3.89 / 3.55 s | 0.54 / 0.53 / 0.57 s |

The one-file exe is roughly **7× slower to start** because it unpacks ~38 MB into a fresh
`%TEMP%\_MEIxxxx` folder on every launch. Ship the one-file for portability; prefer the
one-folder when start-up matters.

## Known limits and gotchas

* **One-file first-start extraction.** Every run of the one-file exe extracts the whole
  bundle to a temporary folder and deletes it at exit — expect a few seconds of delay and
  a short burst of disk I/O at each launch. The one-folder build avoids this entirely.
* **Antivirus false positives are common.** An unsigned one-file PyInstaller bootloader
  is a frequent heuristic hit (Defender, SmartScreen, corporate AV), because the pattern —
  a self-extracting, self-modifying exe — is also a malware technique. Code-sign the exe,
  or distribute the one-folder build, if this matters. Users may also see a SmartScreen
  "unknown publisher" prompt.
* **Renderer dependencies vary.** See [Vivliostyle offline runtime](#vivliostyle-offline-runtime)
  and [external renderer dependencies](#external-renderer-dependencies) above.
* **The scratch cache.** `mdprint` writes previews and the warm-browser profile under a
  `.cache` folder resolved from the package location — for a bundle that is inside
  `_MEIPASS`. For one-file that folder is the per-run temp extraction (cleared on exit,
  so it never accumulates); for one-folder it sits inside the app folder. Point
  `MDPRINT_CACHE` at a writable directory to relocate it.
* **Unicode output on redirected streams.** mdprint's help and status text contain
  non-ASCII glyphs (`→`, `—`). When stdout is a pipe or a file, Windows Python defaults to
  the ANSI code page and argparse's `--help` would raise `UnicodeEncodeError`. The bundle's
  entry point reconfigures stdout/stderr to UTF-8 (`errors="replace"`) before the CLI runs,
  so `--help` and every report survive redirection. This is scoped to the exe — importing
  mdprint as a library never touches a caller's streams.
* **`audit` needs the bundled sources.** If you trim the `mdprint/src/` entries from the
  spec's `datas`, `mdprint audit` (and doctor's audit line) will report every setting as
  "unread" — the sources are what it reads.

## Rebuilding from a dirty tree

`build/` is PyInstaller's work directory and `dist/` holds the artifacts; both are
regenerated and are **not** committed. To start clean:

```bash
bash packaging/build.sh --clean
```
