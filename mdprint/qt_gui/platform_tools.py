"""Platform v13 GUI: docked platform tools for renderer matrix, rule packs, plugins, AI routing, editions."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import ai_router, editions, plugins, preflight, preflight_packs, presets, renderer_matrix


class PlatformToolsPanel(QWidget):
    """Tabbed workbench surface for Platform v13 features."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.setObjectName("platformToolsPanel")
        self.setAccessibleName(
            "Platform tools: renderers, rule packs, plugins, AI routing, editions"
        )
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.tabs.setAccessibleName("Platform tools tabs")
        layout.addWidget(self.tabs)
        self.tabs.addTab(self._renderer_tab(), "Renderers")
        self.tabs.addTab(self._rules_tab(), "Rule packs")
        self.tabs.addTab(self._plugins_tab(), "Plugins")
        self.tabs.addTab(self._ai_tab(), "AI routing")
        self.tabs.addTab(self._editions_tab(), "Editions")
        self.status = QLabel("Renderer checks, rule packs, plugins, AI routing and editions.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

    def _tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        return widget, layout

    def _renderer_tab(self):
        widget, layout = self._tab()
        row = QHBoxLayout()
        self.renderer_combo = QComboBox()
        self.renderer_combo.addItems(renderer_matrix.ENGINES)
        self.renderer_combo.setAccessibleName("Renderer for capability check")
        self.renderer_check_button = QPushButton("Check current document")
        self.renderer_check_button.setAccessibleName("Check renderer capability gaps and fallback")
        self.renderer_check_button.clicked.connect(self.check_renderers)
        self.matrix_button = QPushButton("Show matrix")
        self.matrix_button.setAccessibleName("Show renderer capability matrix")
        self.matrix_button.clicked.connect(self.show_matrix)
        row.addWidget(QLabel("Renderer"))
        row.addWidget(self.renderer_combo)
        row.addWidget(self.renderer_check_button)
        row.addWidget(self.matrix_button)
        layout.addLayout(row)
        self.renderer_output = QPlainTextEdit(readOnly=True)
        self.renderer_output.setAccessibleName("Renderer capability output")
        layout.addWidget(self.renderer_output)
        return widget

    def _rules_tab(self):
        widget, layout = self._tab()
        row = QHBoxLayout()
        self.profile_combo = QComboBox()
        self.profile_combo.addItems(sorted(preflight.PROFILES))
        self.profile_combo.setAccessibleName("Rule pack base profile")
        self.pdf_input = QLineEdit()
        self.pdf_input.setPlaceholderText("Finished PDF path")
        self.pdf_input.setAccessibleName("PDF path for rule pack evaluation")
        self.rules_button = QPushButton("Evaluate")
        self.rules_button.setAccessibleName("Evaluate PDF with selected rule pack")
        self.rules_button.clicked.connect(self.evaluate_rules)
        row.addWidget(QLabel("Profile"))
        row.addWidget(self.profile_combo)
        row.addWidget(self.pdf_input, 1)
        row.addWidget(self.rules_button)
        layout.addLayout(row)
        self.rules_output = QPlainTextEdit(readOnly=True)
        self.rules_output.setAccessibleName("Rule pack evaluation output")
        layout.addWidget(self.rules_output)
        self.rule_pack = None
        return widget

    def _plugins_tab(self):
        widget, layout = self._tab()
        row = QHBoxLayout()
        self.plugin_dirs = QLineEdit()
        self.plugin_dirs.setPlaceholderText(
            "Plugin directory (optional; default user plugins folder)"
        )
        self.plugin_dirs.setAccessibleName("Plugin directories")
        self.plugins_button = QPushButton("Discover")
        self.plugins_button.setAccessibleName("Discover plugins")
        self.plugins_button.clicked.connect(self.discover_plugins)
        row.addWidget(self.plugin_dirs, 1)
        row.addWidget(self.plugins_button)
        layout.addLayout(row)
        self.plugins_output = QPlainTextEdit(readOnly=True)
        self.plugins_output.setAccessibleName("Plugin discovery output")
        layout.addWidget(self.plugins_output)
        return widget

    def _ai_tab(self):
        widget, layout = self._tab()
        row = QHBoxLayout()
        self.ai_task = QComboBox()
        self.ai_task.addItems(list(ai_router.TASKS))
        self.ai_task.setAccessibleName("AI task for routing estimate")
        self.ai_prompt = QLineEdit("Summarise the document style in one sentence.")
        self.ai_prompt.setAccessibleName("AI routing estimate prompt")
        self.ai_button = QPushButton("Estimate route")
        self.ai_button.setAccessibleName("Estimate AI route and cost")
        self.ai_button.clicked.connect(self.estimate_ai)
        row.addWidget(QLabel("Task"))
        row.addWidget(self.ai_task)
        row.addWidget(self.ai_prompt, 1)
        row.addWidget(self.ai_button)
        layout.addLayout(row)
        self.ai_output = QPlainTextEdit(readOnly=True)
        self.ai_output.setAccessibleName("AI routing output")
        layout.addWidget(self.ai_output)
        self.ai_router = ai_router.AITaskRouter()
        return widget

    def _editions_tab(self):
        widget, layout = self._tab()
        row = QHBoxLayout()
        self.edition_source = QLineEdit()
        self.edition_source.setPlaceholderText("Source Markdown path")
        self.edition_source.setAccessibleName("Edition source Markdown")
        self.edition_lang = QLineEdit()
        self.edition_lang.setPlaceholderText("de=/path/guide.de.md")
        self.edition_lang.setAccessibleName("Edition translation language mapping")
        self.edition_status_button = QPushButton("Status")
        self.edition_status_button.setAccessibleName("Show translation status badges")
        self.edition_status_button.clicked.connect(self.edition_status)
        self.edition_bundle_button = QPushButton("Build bundles")
        self.edition_bundle_button.setAccessibleName(
            "Build bilingual and per-language edition bundles"
        )
        self.edition_bundle_button.clicked.connect(self.edition_bundles)
        row.addWidget(QLabel("Source"))
        row.addWidget(self.edition_source, 1)
        row.addWidget(QLabel("Lang"))
        row.addWidget(self.edition_lang, 1)
        row.addWidget(self.edition_status_button)
        row.addWidget(self.edition_bundle_button)
        layout.addLayout(row)
        self.editions_output = QPlainTextEdit(readOnly=True)
        self.editions_output.setAccessibleName("Edition studio output")
        layout.addWidget(self.editions_output)
        return widget

    def _source_text(self):
        source = self.host.source() if callable(getattr(self.host, "source", None)) else ""
        if source and Path(source).is_file():
            return Path(source).read_text(encoding="utf-8", errors="replace")
        return ""

    def check_renderers(self):
        job = presets.default_job()
        if hasattr(self.host, "job"):
            job = self.host.job
        job.renderer = self.renderer_combo.currentText()
        data = renderer_matrix.capability_check(job, self._source_text())
        preview = renderer_matrix.fallback_preview(job, self._source_text())
        lines = [
            f"Renderer {data['engine']} · compatible={data['compatible']} · recommended={data['recommended_engine']}",
            f"Features: {', '.join(data['requested_features']) or 'none'}",
        ]
        for gap in data["gaps"]:
            lines.append(f"GAP {gap['feature']} ({gap['level']}) · {gap['note']}")
        if preview["changes"]:
            lines.append("Fallback preview: switch renderer to " + preview["recommended_renderer"])
        self.renderer_output.setPlainText("\n".join(lines))
        self.status.setText(
            "Renderer check · " + ("compatible" if data["compatible"] else "fallback recommended")
        )
        return data

    def show_matrix(self):
        matrix = renderer_matrix.renderer_matrix()
        lines = [
            "Feature".ljust(30)
            + "  ".join(engine.title().ljust(12) for engine in matrix["engines"])
        ]
        for feature in matrix["features"]:
            lines.append(
                feature["label"][:29].ljust(30)
                + "  ".join(feature["levels"][engine].ljust(12) for engine in matrix["engines"])
            )
        self.renderer_output.setPlainText("\n".join(lines))
        return matrix

    def evaluate_rules(self, pdf_path=None, pack=None):
        path = pdf_path or self.pdf_input.text().strip()
        if not path:
            self.rules_output.setPlainText("Enter a finished PDF path.")
            return None
        try:
            report = preflight.read(Path(path))
            selected = pack or preflight_packs.pack_for_profile(self.profile_combo.currentText())
            evaluation = preflight_packs.evaluate_report(report, pack=selected)
        except (OSError, ValueError, KeyError) as error:
            self.rules_output.setPlainText(f"Evaluation error: {error}")
            return None
        lines = [
            f"Pack {evaluation['pack']} · blocked {evaluation['blocked']} · warnings {evaluation['warnings']} · ok={evaluation['ok']}"
        ]
        for item in evaluation["findings"]:
            lines.append(
                f"[{item['severity']}] {item['code']}: {item.get('explanation', item['message'])}"
            )
            if item.get("fix"):
                lines.append("  fix: " + item["fix"].get("label", ""))
        self.rules_output.setPlainText("\n".join(lines))
        self.status.setText("Rule pack evaluated · " + evaluation["pack"])
        return evaluation

    def discover_plugins(self, directories=None):
        dirs = (
            directories
            if directories is not None
            else ([self.plugin_dirs.text().strip()] if self.plugin_dirs.text().strip() else None)
        )
        result = plugins.discover_plugins(dirs)
        lines = [
            f"{plugin.id} {plugin.version} · {', '.join(plugin.kinds)} · {plugin.root}"
            for plugin in result["plugins"]
        ]
        lines += [f"ERROR {error['path']}: {error['error']}" for error in result["errors"]]
        self.plugins_output.setPlainText("\n".join(lines) or "No plugins found.")
        self.status.setText(
            f"Plugins discovered · {len(result['plugins'])} loaded, {len(result['errors'])} error(s)"
        )
        return result

    def estimate_ai(self, task=None, prompt=None):
        task = task or self.ai_task.currentText()
        prompt = prompt if prompt is not None else self.ai_prompt.text()
        estimate = self.ai_router.estimate(task, prompt)
        chain = [f"{provider}/{model}" for provider, model in self.ai_router.route(task)]
        redacted = ai_router.redact_text(prompt) if self.ai_router.routes[task].redact else prompt
        lines = [
            f"Chain: {' → '.join(chain)}",
            f"Estimate: {estimate['input_tokens']} in / {estimate['output_tokens']} out tokens · ${estimate['cost_usd']:.6f} · local={estimate['local']}",
            f"Prompt ({'redacted' if redacted != prompt else 'plain'}): {redacted}",
        ]
        self.ai_output.setPlainText("\n".join(lines))
        self.status.setText("AI route estimated · " + task)
        return estimate

    def _edition_studio(self):
        source = self.edition_source.text().strip() or (
            self.host.source() if callable(getattr(self.host, "source", None)) else ""
        )
        if not source:
            self.editions_output.setPlainText("Enter a source Markdown path.")
            return None
        languages = {}
        raw = self.edition_lang.text().strip()
        if raw:
            for item in raw.split(","):
                if "=" in item:
                    code, path = item.split("=", 1)
                    languages[code.strip()] = path.strip()
        return editions.EditionStudio(Path(source).parent, Path(source), languages=languages)

    def edition_status(self, language=None):
        studio = self._edition_studio()
        if studio is None:
            return None
        status = studio.status(language)
        lines = [
            f"{lang}: {report['badge']} · translated {report['translated']} · stale {report['stale']} · missing {report['missing']}"
            for lang, report in status.items()
        ]
        self.editions_output.setPlainText("\n".join(lines) or "No languages configured.")
        self.status.setText("Edition status updated")
        return status

    def edition_bundles(self, language=None, output_dir=None):
        studio = self._edition_studio()
        if studio is None:
            return None
        bundles = studio.build_bundles(language=language, output_dir=output_dir)
        self.editions_output.setPlainText("Editions written:\n" + "\n".join(bundles["files"]))
        self.status.setText("Edition bundles written")
        return bundles


def init_platform_tools(host):
    """Attach a lazy Platform tools dock/action to a MainWindow-like host."""
    if getattr(host, "platform_tools_panel", None) is not None:
        return host.platform_tools_panel
    panel = PlatformToolsPanel(host)
    host.platform_tools_panel = panel
    host.platform_tools = panel
    state = {"dock": None, "open": False}

    def toggle(checked=None):
        if checked is None:
            checked = not state["open"]
        dock = state["dock"]
        if dock is None and checked:
            dock = QDockWidget("Platform tools", host)
            dock.setObjectName("platform_tools_dock")
            dock.setWidget(panel)
            host.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
            first = None
            for other in getattr(host, "_v10_docks", {}).values():
                first = other
                break
            if first is not None:
                host.tabifyDockWidget(first, dock)
            host.platform_tools_dock = dock
            state["dock"] = dock
        if dock is not None:
            dock.setVisible(bool(checked))
            if checked:
                dock.raise_()
        state["open"] = bool(checked)
        host.platform_tools_action.setChecked(bool(checked))
        return dock

    action = host._v10_action(
        "Platform tools", "Renderer matrix, rule packs, plugins, AI routing and editions", toggle
    )
    host.platform_tools_action = action
    return panel


from PySide6.QtCore import Qt  # noqa: E402  (needed by init_platform_tools)

__all__ = ["PlatformToolsPanel", "init_platform_tools"]
