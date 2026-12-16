"""Packaging invariants: every module imports, and every third-party import is declared.

``mdit_py_plugins`` was imported unconditionally by ``mdrender`` but missing from
``requirements.txt``, so a clean install broke footnotes and definition lists.  These
tests make both halves impossible to regress.
"""
from __future__ import annotations

import ast
import importlib
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "mdprint"

#: import name -> distribution name that must appear in requirements.txt
THIRD_PARTY = {
    "markdown_it": "markdown-it-py",
    "mdit_py_plugins": "mdit-py-plugins",
    "fitz": "PyMuPDF",
    "pymupdf": "PyMuPDF",
    "pygments": "pygments",
}


def _modules():
    for path in sorted(PKG.rglob("*.py")):
        name = ".".join(path.relative_to(ROOT).with_suffix("").parts)
        yield name, path


class ImportAllTest(unittest.TestCase):
    def test_every_module_imports(self):
        qt_installed = importlib.util.find_spec("PySide6") is not None
        for name, _path in _modules():
            if name.startswith("mdprint.qt_gui.") and not qt_installed:
                continue
            with self.subTest(module=name):
                importlib.import_module(name)

    def test_desktop_and_cli_import(self):
        importlib.import_module("mdprint.gui.app")
        importlib.import_module("mdprint.cli")

    def test_cli_is_independent_of_desktop_toolkits(self):
        command = ("import sys; import mdprint.cli; mdprint.cli.build_parser(); "
                   "assert 'tkinter' not in sys.modules and 'PySide6' not in sys.modules")
        subprocess.run([sys.executable, "-c", command], cwd=ROOT, check=True, timeout=30)


class RequirementsTest(unittest.TestCase):
    def test_third_party_imports_are_declared(self):
        req = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
        used: set[str] = set()
        for _name, path in _modules():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name.split(".")[0] for alias in node.names]
                elif (isinstance(node, ast.ImportFrom) and node.level == 0
                      and node.module):
                    names = [node.module.split(".")[0]]
                else:
                    continue
                used.update(n for n in names if n in THIRD_PARTY)
        missing = sorted({THIRD_PARTY[n] for n in used if THIRD_PARTY[n].lower() not in req})
        self.assertEqual(missing, [], f"imported but not in requirements.txt: {missing}")


class Python310SyntaxTest(unittest.TestCase):
    """The package must stay parseable on Python 3.10 (`requires-python = ">=3.10"`).

    Newer syntax is invisible on a modern interpreter: an f-string whose replacement field
    spans lines runs fine on 3.12 and is a SyntaxError on 3.10/3.11.  `ast.parse` with
    `feature_version` is the only cheap way to see it without a second interpreter.
    """

    def test_every_module_parses_as_python_310(self):
        failures = []
        for path in sorted(PKG.rglob("*.py")):
            try:
                ast.parse(path.read_text(encoding="utf-8"), filename=str(path),
                          feature_version=(3, 10))
            except SyntaxError as exc:
                failures.append(f"{path.name}:{exc.lineno}: {exc.msg}")
        self.assertEqual(failures, [], "these modules do not parse on Python 3.10")


if __name__ == "__main__":
    unittest.main()
