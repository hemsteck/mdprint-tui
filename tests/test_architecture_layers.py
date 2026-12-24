"""Architecture guards for the M04/M11/M10 restructure (goal phase 0).

The styling engine is deliberately independent of any desktop toolkit.  Qt editors,
the CSS workbench and the workbench shell may import the engine, but the dependency
must never point the other way, and the Qt package must not reach back into any
legacy UI surface.  mdprint has a Qt desktop, CLI and HTTP service, but no TUI.
These AST checks are cheap and catch an accidental top-level (or lazily imported)
violation before it becomes a circular-import cleanup.
"""
from __future__ import annotations

import ast
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "mdprint"

# Style-engine modules from the M04 workstream: they must stay importable without Qt.
STYLE_CORE = (
    "cssbuild/",
    "style_registry/",
    "proof_inspection.py",
    "css_doctor.py",
    "cssdoctor/",
    "css_keys.py",
    "styles.py",
    "typography.py",
    "setting_info.py",
    "colour.py",
    "fields.py",
    "fields_access.py",
    "spec.py",
    "presets.py",
)

QT_NAMESPACE = "PySide6"
# The CLI's `gui` command is the one deliberate lazy entry point into the Qt app.
GUI_LAUNCHER = ("cli.py", "mdprint.qt_gui.app")


def _module_name(path: Path) -> str:
    return ".".join(path.relative_to(ROOT).with_suffix("").parts)


def _resolve_imports(nodes, package_parts: list[str]) -> set[str]:
    found: set[str] = set()
    for node in nodes:
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                keep = len(package_parts) - (node.level - 1)
                base = package_parts[: max(0, keep)]
                if node.module:
                    found.add(".".join(base + node.module.split(".")))
                else:
                    found.update(".".join(base + [alias.name]) for alias in node.names)
            elif node.module:
                found.add(node.module)
    return found


def _imports(path: Path) -> set[str]:
    """Resolved absolute import targets for *path* (relative imports included)."""
    package_parts = _module_name(path).split(".")[:-1]
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return _resolve_imports(ast.walk(tree), package_parts)


def _top_level_imports(path: Path) -> set[str]:
    package_parts = _module_name(path).split(".")[:-1]
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return _resolve_imports(tree.body, package_parts)


def _style_core_files(name: str) -> list[Path]:
    path = PKG / name.rstrip("/")
    if path.is_dir():
        return sorted(path.rglob("*.py"))
    return [path]


def _is_forbidden(target: str) -> bool:
    return (
        target == QT_NAMESPACE
        or target.startswith(QT_NAMESPACE + ".")
        or target == "mdprint.qt_gui"
        or target.startswith("mdprint.qt_gui.")
    )


class StylingEngineLayeringTest(unittest.TestCase):
    def test_non_gui_modules_never_import_qt_or_qt_gui(self):
        offenders: list[str] = []
        for path in sorted(PKG.rglob("*.py")):
            rel = path.relative_to(PKG)
            if rel.parts and rel.parts[0] == "qt_gui":
                continue
            top_level = _top_level_imports(path)
            for target in sorted(_imports(path)):
                if not _is_forbidden(target):
                    continue
                # Only `cmd_gui` may lazily import the Qt app; never at module import time.
                allowed = (
                    rel.as_posix() == GUI_LAUNCHER[0]
                    and target == GUI_LAUNCHER[1]
                    and target not in top_level
                )
                if not allowed:
                    offenders.append(f"{rel}: imports {target}")
        self.assertEqual(offenders, [], "core/CLI/HTTP code must not depend on Qt/GUI")

    def test_style_core_has_no_ui_dependencies(self):
        offenders: list[str] = []
        for name in STYLE_CORE:
            for path in _style_core_files(name):
                for target in sorted(_imports(path)):
                    if (_is_forbidden(target) or target.startswith("mdprint.tui")
                            or target.startswith("mdprint.gui")):
                        offenders.append(f"{path.relative_to(PKG)}: imports {target}")
        self.assertEqual(offenders, [])

    def test_style_core_imports_without_loading_qt(self):
        command = (
            "import sys; "
            + "; ".join(
                f"import mdprint.{name[:-3] if name.endswith('.py') else name.rstrip('/')}"
                for name in STYLE_CORE)
            + "; assert 'PySide6' not in sys.modules, sorted(m for m in sys.modules if m.startswith('PySide6'))"
        )
        proc = subprocess.run(
            [sys.executable, "-c", command],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)


class ProductSurfaceTest(unittest.TestCase):
    def test_no_tui_package_or_dependency(self):
        self.assertFalse((PKG / "tui").exists(), "mdprint must not ship a terminal UI package")
        for name in ("requirements.txt", "pyproject.toml"):
            text = (ROOT / name).read_text(encoding="utf-8").lower()
            self.assertNotIn("textual", text, f"{name} must not declare the Textual TUI framework")


class QtPackageLayeringTest(unittest.TestCase):
    def test_qt_gui_does_not_import_legacy_tui_or_gui(self):
        offenders: list[str] = []
        for path in sorted((PKG / "qt_gui").rglob("*.py")):
            for target in sorted(_imports(path)):
                if target.startswith("mdprint.tui") or target.startswith("mdprint.gui"):
                    offenders.append(f"{path.name}: imports {target}")
        self.assertEqual(offenders, [], "Qt workbench must use core services, not legacy UI surfaces")


if __name__ == "__main__":
    unittest.main()
