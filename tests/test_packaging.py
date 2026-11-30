"""Packaging invariants: every module imports, and every third-party import is declared.

``mdit_py_plugins`` was imported unconditionally by ``mdrender`` but missing from
``requirements.txt``, so a clean install broke footnotes and definition lists.  These
tests make both halves impossible to regress.
"""
from __future__ import annotations

import ast
import importlib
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
    "textual": "textual",
}


def _modules():
    for path in sorted(PKG.rglob("*.py")):
        name = ".".join(path.relative_to(ROOT).with_suffix("").parts)
        yield name, path


class ImportAllTest(unittest.TestCase):
    def test_every_module_imports(self):
        for name, _path in _modules():
            with self.subTest(module=name):
                importlib.import_module(name)

    def test_both_front_ends_import(self):
        importlib.import_module("mdprint.gui.app")
        importlib.import_module("mdprint.tui.app")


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


if __name__ == "__main__":
    unittest.main()
