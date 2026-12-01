# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for mdprint — a portable, standalone Windows console executable.

One spec builds both shipping forms; pick with the ``MDPRINT_ONEFILE`` environment
variable (the ``packaging/build.sh`` wrapper sets it):

    pyinstaller --noconfirm packaging/mdprint.spec          # one-folder -> dist/mdprint-portable/
    MDPRINT_ONEFILE=1 pyinstaller --noconfirm packaging/mdprint.spec   # one-file   -> dist/mdprint.exe

The **bundled data is the whole point**.  mdprint loads its style catalogue from
``mdprint/styles/*.css`` and ``catalog.json`` beside its code (``mdprint/paths.py``).
PyInstaller unpacks the ``datas`` list under ``sys._MEIPASS``, so the styles are collected
*into* the ``mdprint/`` package folder in the bundle — exactly the directory
``paths.package_dir()`` resolves to in a frozen build.  Without these entries the exe
still starts, but the catalogue is empty and a build renders in the bare fallback style.

WeasyPrint is deliberately excluded: it is an optional fallback renderer and pulls in a
large dependency tree (cffi, Pillow, fontTools, tinycss2, cssselect2, pydyf, pyphen) that
the primary Chromium/Edge CDP renderer never touches.  ``mdprint doctor`` reports it as
absent, which is the honest answer for this bundle.
"""
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

# --- paths ---------------------------------------------------------------------------
# SPECPATH is injected by PyInstaller and points at this file's directory.
SPEC_DIR = Path(SPECPATH)                     # noqa: F821
ROOT = SPEC_DIR.parent                        # repository root

ONEFILE = os.environ.get("MDPRINT_ONEFILE", "0").strip().lower() not in ("", "0", "no", "false")

# --- bundled data --------------------------------------------------------------------
# A directory as the source copies its whole contents into the destination folder, so
# every style (css + catalog.json + CONTRACT.md) travels as one unit.  The destination is
# inside the mdprint package folder, which is where the frozen code looks.
datas = [
    (str(ROOT / "mdprint" / "styles"), "mdprint/styles"),
    (str(ROOT / "mdprint" / "gui" / "icon.png"), "mdprint/gui"),
    (str(ROOT / "mdprint" / "gui" / "icon-256.png"), "mdprint/gui"),
]

# `mdprint audit` — and the audit line of `mdprint doctor` — is the package checking its
# *own* source: it walks `*.py` files to count silent excepts, oversized modules and
# settings that nothing reads.  A frozen build keeps the code in the PYZ archive where no
# file walk can see it, so the self-check would count every setting as "unread" and mis-
# report the exe's health.  Ship the sources as plain data under ``mdprint/src/``: nothing
# imports from that folder (so it cannot shadow the frozen ``mdprint`` package), but the
# audit's ``rglob("*.py")`` finds them and reports exactly what a source checkout reports.
for _py in sorted((ROOT / "mdprint").rglob("*.py")):
    _rel = _py.relative_to(ROOT / "mdprint")
    datas.append((str(_py), str(Path("mdprint") / "src" / _rel.parent)))

# --- hidden imports ------------------------------------------------------------------
# The front ends are imported lazily inside cli.py (and via mdprint.tui/__init__), so the
# static analyser can miss them; collect them explicitly.  Textual pulls its own widgets
# through a hook, but its submodules are cheap to name.
hiddenimports = (
    collect_submodules("mdprint.tui")
    + collect_submodules("mdprint.gui")
    + collect_submodules("textual")
    + collect_submodules("textual.widgets")
    + collect_submodules("rich")
    + [
        "pygments",
        "pygments.lexers",
        "pygments.formatters",
        "markdown_it",
        "markdown_it.rules_block",
        "markdown_it.rules_inline",
        "mdit_py_plugins",
        "mdit_py_plugins.deflist",
        "mdit_py_plugins.footnote",
        "mdit_py_plugins.attrs",
        "mdit_py_plugins.container",
    ]
)

# --- exclusions ----------------------------------------------------------------------
# Optional/never-used dependencies.  WeasyPrint and its tree are the big win; the test
# and doc machinery is dead weight in a shipped tool.
excludes = [
    "weasyprint",
    "pydyf",
    "tinycss2",
    "cssselect2",
    "pyphen",
    "fontTools",
    "cffi",
    "PIL",
    "numpy",
    "matplotlib",
    "pytest",
    "unittest",
    "pydoc_data",
    "tkinter.test",
    "test",
]

a = Analysis(
    [str(SPEC_DIR / "mdprint_launcher.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

icon = str(SPEC_DIR / "mdprint.ico")

if ONEFILE:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name="mdprint",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=True,
        disable_windowed_traceback=False,
        icon=icon,
        onefile=True,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="mdprint",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=True,
        disable_windowed_traceback=False,
        icon=icon,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name="mdprint-portable",
    )
