"""Planner and web-import workbench panel (v14)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import planner_calendar, planner_project, web_import


class PlannerWebPanel(QWidget):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.setObjectName("plannerWebPanel")
        self.setAccessibleName("Planner and web import tools")
        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)
        self.tabs.addTab(self._calendar_tab(), "Planner")
        self.tabs.addTab(self._project_tab(), "Project GTD")
        self.tabs.addTab(self._web_tab(), "Web import")
        self.status = QLabel("Generate planners or import a website/README into one Markdown file.")
        root.addWidget(self.status)

    def _calendar_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        row = QHBoxLayout()
        self.kind = QComboBox()
        self.kind.addItems(["month", "year", "week", "habit", "appointments", "notebook"])
        self.kind.setAccessibleName("Planner kind")
        self.year = QSpinBox()
        self.year.setRange(1900, 2200)
        self.year.setValue(2026)
        self.year.setAccessibleName("Planner year")
        self.month = QSpinBox()
        self.month.setRange(1, 12)
        self.month.setValue(1)
        self.month.setAccessibleName("Planner month")
        self.region = QLineEdit("DE")
        self.region.setAccessibleName("Holiday region")
        self.out_path = QLineEdit("out/planner.md")
        self.out_path.setAccessibleName("Planner output Markdown path")
        self.generate_button = QPushButton("Generate")
        self.generate_button.setAccessibleName("Generate planner Markdown")
        self.generate_button.clicked.connect(self.generate_planner)
        for label, field in (
            ("Kind", self.kind),
            ("Year", self.year),
            ("Month", self.month),
            ("Region", self.region),
            ("Out", self.out_path),
        ):
            row.addWidget(QLabel(label))
            row.addWidget(field, 1 if label == "Out" else 0)
        row.addWidget(self.generate_button)
        layout.addLayout(row)
        self.calendar_output = QPlainTextEdit(readOnly=True)
        self.calendar_output.setAccessibleName("Planner Markdown preview")
        layout.addWidget(self.calendar_output)
        return widget

    def _project_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        row = QHBoxLayout()
        self.project_name = QLineEdit("Project")
        self.project_name.setAccessibleName("Project name")
        self.project_tasks = QLineEdit("Clarify scope, Plan next actions, Review progress")
        self.project_tasks.setAccessibleName("Project tasks comma separated")
        self.project_out = QLineEdit("out/project-planner.md")
        self.project_out.setAccessibleName("Project planner output path")
        self.project_button = QPushButton("Generate")
        self.project_button.setAccessibleName("Generate project GTD planner")
        self.project_button.clicked.connect(self.generate_project)
        row.addWidget(QLabel("Name"))
        row.addWidget(self.project_name)
        row.addWidget(QLabel("Tasks"))
        row.addWidget(self.project_tasks, 1)
        row.addWidget(QLabel("Out"))
        row.addWidget(self.project_out, 1)
        row.addWidget(self.project_button)
        layout.addLayout(row)
        self.project_output = QPlainTextEdit(readOnly=True)
        self.project_output.setAccessibleName("Project planner preview")
        layout.addWidget(self.project_output)
        return widget

    def _web_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        row = QHBoxLayout()
        self.web_url = QLineEdit()
        self.web_url.setPlaceholderText("https://example.org or README URL")
        self.web_url.setAccessibleName("Website or README URL")
        self.web_out = QLineEdit("out/website-import.md")
        self.web_out.setAccessibleName("Combined Markdown output path")
        self.web_single = QComboBox()
        self.web_single.addItems(["Full website", "Single README/article"])
        self.web_single.setAccessibleName("Web import mode")
        self.web_button = QPushButton("Import")
        self.web_button.setAccessibleName("Import website into combined Markdown")
        self.web_button.clicked.connect(self.import_web)
        row.addWidget(QLabel("URL"))
        row.addWidget(self.web_url, 1)
        row.addWidget(self.web_single)
        row.addWidget(QLabel("Out"))
        row.addWidget(self.web_out, 1)
        row.addWidget(self.web_button)
        layout.addLayout(row)
        self.web_output = QPlainTextEdit(readOnly=True)
        self.web_output.setAccessibleName("Web import summary")
        layout.addWidget(self.web_output)
        return widget

    def generate_planner(self, out=None):
        result = planner_calendar.generate_planner(
            self.kind.currentText(),
            year=self.year.value(),
            month=self.month.value(),
            region=self.region.text().strip() or "DE",
        )
        self.calendar_output.setPlainText(result["markdown"][:12000])
        target = out or self.out_path.text().strip()
        if target:
            self.written_planner = planner_calendar.write_planner(result, target)
            self.status.setText(f"Planner written · {target}")
        return result

    def generate_project(self, out=None):
        tasks = [part.strip() for part in self.project_tasks.text().split(",") if part.strip()]
        result = planner_project.generate_project_planner(
            self.project_name.text().strip() or "Project", tasks=tasks
        )
        self.project_output.setPlainText(result["markdown"][:12000])
        target = out or self.project_out.text().strip()
        if target:
            self.written_project = planner_project.write_project_planner(result, target)
            self.status.setText(f"Project planner written · {target}")
        return result

    def import_web(self, url=None, out=None, opener=None):
        target_url = url or self.web_url.text().strip()
        target_out = out or self.web_out.text().strip()
        if not target_url or not target_out:
            self.web_output.setPlainText("Enter a URL and output Markdown path.")
            return None
        if self.web_single.currentText().startswith("Single"):
            result = web_import.import_online_readme(target_url, target_out, opener=opener)
        else:
            result = web_import.import_site(target_url, target_out, opener=opener)
        lines = [
            f"Imported {result.get('pages', 0)} page(s) → {result.get('output') or 'nothing'}",
            f"Title: {result.get('title', '')}",
        ] + [f"ERROR {e['url']}: {e['error']}" for e in result.get("errors", [])]
        self.web_output.setPlainText("\n".join(lines))
        self.status.setText(f"Web import · {result.get('pages', 0)} page(s)")
        return result


def init_planner_web_tools(host):
    if getattr(host, "planner_web_panel", None) is not None:
        return host.planner_web_panel
    panel = PlannerWebPanel(host)
    host.planner_web_panel = panel
    state = {"dock": None, "open": False}

    def toggle(checked=None):
        if checked is None:
            checked = not state["open"]
        dock = state["dock"]
        if dock is None and checked:
            dock = QDockWidget("Planner & web import", host)
            dock.setObjectName("planner_web_dock")
            dock.setWidget(panel)
            host.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
            first = next(iter(getattr(host, "_v10_docks", {}).values()), None)
            if first is not None:
                host.tabifyDockWidget(first, dock)
            host.planner_web_dock = dock
            state["dock"] = dock
        if dock is not None:
            dock.setVisible(bool(checked))
            if checked:
                dock.raise_()
        state["open"] = bool(checked)
        host.planner_web_action.setChecked(bool(checked))
        return dock

    host.planner_web_action = host._v10_action(
        "Planner & web import",
        "Paper planners, project GTD planner and website/README importer",
        toggle,
    )
    return panel


__all__ = ["PlannerWebPanel", "init_planner_web_tools"]
