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

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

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
    (str(ROOT / "mdprint" / "qt_gui" / "icon-256.png"), "mdprint/qt_gui"),
]
datas.extend(collect_data_files("latex2mathml", includes=["unimathsymbols.txt"]))
binaries = []

# GTK/Pango runtime for WeasyPrint: PyInstaller's WeasyPrint hook only resolves libs
# through ctypes.util.find_library, which misses a GTK install that is merely on PATH on
# Windows.  Bundle the DLLs and the Fontconfig configuration explicitly so the portable
# package never depends on a machine-wide GTK installation.
gtk_root = os.environ.get("MDPRINT_GTK_RUNTIME", r"C:\Program Files\GTK3-Runtime Win64")
if gtk_root and Path(gtk_root).is_dir():
    gtk_bin = Path(gtk_root) / "bin"
    if gtk_bin.is_dir():
        for _dll in sorted(gtk_bin.glob("*.dll")):
            binaries.append((str(_dll), "."))
    gtk_etc = Path(gtk_root) / "etc" / "fonts"
    if gtk_etc.is_dir():
        datas.append((str(gtk_etc), "etc/fonts"))

vivliostyle_bundle = os.environ.get("MDPRINT_VIVLIOSTYLE_BUNDLE")
if vivliostyle_bundle:
    bundle_path = Path(vivliostyle_bundle).resolve()
    node_name, chrome_name = ("node.exe", "chrome.exe") if os.name == "nt" else ("node", "chrome")
    required = (node_name, f"browser/{chrome_name}", "node_modules/@vivliostyle/cli/dist/cli.js")
    if any(not (bundle_path / name).is_file() for name in required):
        raise ValueError(f"Incomplete Vivliostyle bundle: {bundle_path}")
    datas.append((str(bundle_path), "vivliostyle"))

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
# Qt is loaded lazily so headless automation does not require a display.
hiddenimports = (
    collect_submodules("mdprint.qt_gui")
    + [
        "pygments",
        "pygments.lexers",
        "pygments.formatters",
        "markdown_it",
        "linkify_it",
        "markdown_it.rules_block",
        "markdown_it.rules_inline",
        "mdit_py_plugins",
        "mdit_py_plugins.deflist",
        "mdit_py_plugins.footnote",
        "mdit_py_plugins.attrs",
        "mdit_py_plugins.container",
        "weasyprint",
    ]
)

# --- exclusions ----------------------------------------------------------------------
# Optional/unused dependencies.  The test and doc machinery is dead weight in a shipped
# tool; WeasyPrint and its GTK/Pango runtime are bundled so every renderer works offline.
excludes = [
    "numpy",
    "matplotlib",
    "pytest",
    "unittest",
    "pydoc_data",
    "tkinter",
    "test",
]

a = Analysis(
    [str(SPEC_DIR / "mdprint_launcher.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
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
