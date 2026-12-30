"""Workbench v8 Slice 4: visual style-module composer (graph, nesting, conflicts, live sample)."""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import cssbuild, geometry, presets, styles
from ..preset_scope import STYLE_MODULES

SCOPE_ORDER = ['page', 'type', 'blocks', 'tables', 'code']
SCOPE_DEPENDENCIES = {'type': ('page',), 'blocks': ('type',), 'tables': ('type',), 'code': ('type',)}
TEAL = '#5fe0bd'
ORANGE = '#e0a35c'
RED = '#ff6b6b'
INK = '#d8e8e4'


def _scope(name, catalog=None):
    catalog = catalog if catalog is not None else presets.all_presets()
    recipe = catalog.get(name)
    return presets.style_module(recipe) if recipe is not None else ''


def _scope_label(scope):
    return STYLE_MODULES.get(scope, (scope or 'style', ()))[0]


def _recipe_keys(name, catalog=None):
    catalog = catalog if catalog is not None else presets.all_presets()
    recipe = catalog.get(name)
    if recipe is None:
        return frozenset()
    fields = getattr(recipe, '_preset_fields', None)
    return frozenset(str(key) for key in (fields or ()))


def module_graph(names, nesting=None):
    """Build a graph model: nested scope columns, dependency/conflict/nest edges."""
    nesting = dict(nesting or {})
    catalog = presets.all_presets()
    nodes = []
    for order, name in enumerate(names):
        scope = _scope(name, catalog)
        parent = nesting.get(name) if nesting.get(name) != name else ''
        nodes.append({
            'name': name,
            'scope': scope,
            'scope_label': _scope_label(scope),
            'order': order,
            'keys': sorted(_recipe_keys(name, catalog)),
            'parent': parent or '',
        })
    conflicts = []
    for left_index, left in enumerate(nodes):
        for right in nodes[left_index + 1:]:
            shared = sorted(set(left['keys']) & set(right['keys']))
            if shared:
                conflicts.append({
                    'a': left['name'], 'b': right['name'], 'keys': shared,
                    'message': f"Conflict: {left['name']} ↔ {right['name']} share {', '.join(shared)}",
                })
    edges = []
    for target_scope, dependency_scopes in SCOPE_DEPENDENCIES.items():
        for source_scope in dependency_scopes:
            if any(node['scope'] == source_scope for node in nodes) and any(node['scope'] == target_scope for node in nodes):
                edges.append({'kind': 'dependency', 'source': source_scope, 'target': target_scope})
    for conflict in conflicts:
        edges.append({'kind': 'conflict', 'source': conflict['a'], 'target': conflict['b'], 'keys': conflict['keys']})
    for node in nodes:
        if node['parent']:
            edges.append({'kind': 'nest', 'source': node['parent'], 'target': node['name']})
    return {'nodes': nodes, 'edges': edges, 'conflicts': conflicts, 'nesting': nesting}


class ModuleGraphWidget(QWidget):
    """Paints nested scope columns, module nodes, dependency arrows and conflicts."""

    def __init__(self):
        super().__init__()
        self.model = {'nodes': [], 'edges': [], 'conflicts': []}
        self.setObjectName('moduleComposerGraph')
        self.setAccessibleName('Module dependency graph')
        self.setMinimumHeight(210)
        self.setMinimumWidth(380)

    def set_graph(self, model):
        self.model = model or {'nodes': [], 'edges': [], 'conflicts': []}
        self.update()

    def _columns(self):
        present = [scope for scope in SCOPE_ORDER if any(node['scope'] == scope for node in self.model.get('nodes', []))]
        extra = sorted({node['scope'] for node in self.model.get('nodes', []) if node['scope'] not in SCOPE_ORDER})
        return present + extra

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.fillRect(self.rect(), QColor('#1a2a34'))
            nodes = self.model.get('nodes', [])
            if not nodes:
                painter.setPen(QColor(INK))
                painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, 'Add style modules to compose the graph')
                return
            columns = self._columns()
            conflict_names = set()
            for conflict in self.model.get('conflicts', []):
                conflict_names.update((conflict['a'], conflict['b']))
            margin = 8
            col_w = max(120, min(170, int((self.width() - margin * (len(columns) + 1)) / max(1, len(columns)))))
            gap = max(10, int((self.width() - margin * 2 - col_w * len(columns)) / max(1, len(columns) - 1))) if len(columns) > 1 else 0
            boxes = {}
            for col_index, scope in enumerate(columns):
                x = margin + col_index * (col_w + gap)
                column_nodes = [node for node in nodes if node['scope'] == scope]
                box_h = 30 + len(column_nodes) * 34 + 8
                painter.setPen(QPen(QColor('#3e5563'), 1))
                painter.setBrush(QColor('#20323c'))
                painter.drawRoundedRect(x, 8, col_w, box_h, 5, 5)
                painter.setPen(QColor(TEAL))
                painter.drawText(x + 6, 23, _scope_label(scope)[:20])
                boxes[scope] = (x, 8, col_w, box_h)
                for row, node in enumerate(column_nodes):
                    indent = 14 if node.get('parent') else 0
                    nx = x + 5 + indent
                    ny = 32 + row * 34
                    nw = col_w - 10 - indent
                    color = RED if node['name'] in conflict_names else ORANGE if node['name'] == 'MISSING' else '#2b4350'
                    painter.setPen(QPen(QColor(color), 2 if node['name'] in conflict_names else 1))
                    painter.setBrush(QColor('#263c47'))
                    painter.drawRoundedRect(nx, ny, nw, 27, 3, 3)
                    painter.setPen(QColor(INK))
                    label = node['name']
                    painter.drawText(nx + 4, ny + 18, painter.fontMetrics().elidedText(label, Qt.TextElideMode.ElideRight, nw - 8))
                    if node.get('parent'):
                        painter.setPen(QColor(TEAL))
                        painter.drawLine(x + 3, ny + 13, nx, ny + 13)
            # Dependency arrows between scope boxes.
            for edge in self.model.get('edges', []):
                if edge.get('kind') != 'dependency':
                    continue
                source = boxes.get(edge['source'])
                target = boxes.get(edge['target'])
                if not source or not target:
                    continue
                sx, sy, sw, sh = source
                tx, ty, tw, th = target
                sy_mid = sy + sh // 2
                ty_mid = ty + th // 2
                painter.setPen(QPen(QColor(TEAL), 2))
                if tx >= sx + sw:
                    painter.drawLine(QPoint(sx + sw, sy_mid), QPoint(tx - 4, ty_mid))
                    painter.drawLine(QPoint(tx - 4, ty_mid), QPoint(tx - 10, ty_mid - 4))
                    painter.drawLine(QPoint(tx - 4, ty_mid), QPoint(tx - 10, ty_mid + 4))
                else:
                    painter.drawLine(QPoint(sx, sy_mid), QPoint(tx + tw + 4, ty_mid))
                    painter.drawLine(QPoint(tx + tw + 4, ty_mid), QPoint(tx + tw + 10, ty_mid - 4))
                    painter.drawLine(QPoint(tx + tw + 4, ty_mid), QPoint(tx + tw + 10, ty_mid + 4))
            # Legend.
            legend = '→ dependency   red = conflict   indented = nested under module'
            painter.setPen(QColor('#a8c0cb'))
            painter.drawText(8, self.height() - 6, legend)
        finally:
            painter.end()

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(520, 220)


def build_sample_html(job, names):
    """Build a small live rich-text sample from the composed job's effective CSS variables."""
    style = styles.get_style(job.effective_style_id(), job.css.style_dir or None)
    geom = geometry.resolve(job, style)
    variables = cssbuild.effective_vars(job, style, geom)

    def _pt_px(value, default):
        text = str(value or '').strip()
        try:
            if text.endswith('pt'):
                return max(6.0, float(text[:-2]) * 1.3333)
            if text.endswith('px'):
                return max(6.0, float(text[:-2]))
            return float(text)
        except ValueError:
            return default

    body = _pt_px(variables.get('--mdp-body-size'), 13.0)
    code = _pt_px(variables.get('--mdp-code-size'), body * 0.9)
    accent = variables.get('--mdp-accent', '#176354')
    ink = variables.get('--mdp-ink', '#111111')
    font = variables.get('--mdp-body-font', 'Georgia, serif')
    scale = float(getattr(job.content, 'headings_scale', 1.0) or 1.0)
    table_scale = float(getattr(job.content, 'table_scale', 1.0) or 1.0)
    banding = str(getattr(job.content, 'table_banding', 'off') or 'off')
    band_color = '#eef3f5' if banding != 'off' else '#ffffff'
    table_pad = max(2, int(round(4 * table_scale)))
    module_css = ' '.join(str(value) for value in (job.css.module_css or {}).values() if value)
    extra = f'{job.css.extra_css or ""} {module_css}'.strip()
    border = '2px solid #cc543c' if 'callout' in extra.lower() or 'border' in extra.lower() else '1px solid #8a9aa5'
    modules = ', '.join(names) if names else 'none (baseline)'
    return (
        f"<html><body style='font-family:{font}; color:{ink}; font-size:{body:.1f}px;'>"
        f"<h1 style='color:{accent}; font-size:{body * 1.75 * scale:.1f}px; margin:4px 0;'>Module composer sample</h1>"
        f"<p style='font-size:{body:.1f}px;'>Applied stack: <b>{modules}</b>. Body text shows the composed type size and colour.</p>"
        f"<h2 style='color:{accent}; font-size:{body * 1.35 * scale:.1f}px; margin:4px 0;'>Table and code</h2>"
        f"<table border='{border}' cellspacing='0' cellpadding='{table_pad}' style='border-collapse:collapse; font-size:{body:.1f}px;'>"
        f"<tr style='background:{band_color};'><th align='left'>Module</th><th align='left'>Scope</th></tr>"
        f"<tr><td>Tables</td><td>banding {banding}</td></tr>"
        f"<tr style='background:{band_color};'><td>Code</td><td><code style='font-size:{code:.1f}px;'>print(&quot;hello&quot;)</code></td></tr></table>"
        f"<blockquote style='border-left:3px solid {accent}; margin:6px 0; padding-left:8px;'>A quote block follows the composed accent.</blockquote>"
        f"<pre style='font-size:{code:.1f}px; background:#f1f1f1; padding:4px;'>def sample():\n    return 'module stack'</pre>"
        f"</body></html>"
    )


class ModuleComposerPanel(QWidget):
    """Visual module composer wired to the ModulesPanel stack and Apply pipeline."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.names = []
        self.nesting = {}
        self._updating = False
        self.setObjectName('moduleComposerPanel')
        self.setAccessibleName('Visual style-module composer')
        root = QVBoxLayout(self)
        root.setContentsMargins(5, 5, 5, 5)
        root.setSpacing(4)
        root.addWidget(QLabel('Module composer · stack, nest and preview style modules'))
        add_row = QHBoxLayout()
        self.choice = QComboBox()
        self.choice.setAccessibleName('Module to add to composer')
        catalog = presets.all_presets()
        for name in sorted(catalog):
            scope = _scope(name, catalog)
            if scope:
                self.choice.addItem(f'{name} · {_scope_label(scope)}', name)
        self.add_button = QPushButton('Add')
        self.add_button.setAccessibleName('Add module to composer graph')
        self.add_button.clicked.connect(self.add_selected)
        add_row.addWidget(self.choice, 1)
        add_row.addWidget(self.add_button)
        root.addLayout(add_row)
        order_row = QHBoxLayout()
        self.up_button = QPushButton('Up')
        self.up_button.setAccessibleName('Move selected composer module up')
        self.up_button.clicked.connect(lambda: self.move_index(self.current_index(), -1))
        self.down_button = QPushButton('Down')
        self.down_button.setAccessibleName('Move selected composer module down')
        self.down_button.clicked.connect(lambda: self.move_index(self.current_index(), 1))
        self.remove_button = QPushButton('Remove')
        self.remove_button.setAccessibleName('Remove selected composer module')
        self.remove_button.clicked.connect(self.remove_selected)
        self.nest_combo = QComboBox()
        self.nest_combo.setAccessibleName('Parent module for nesting')
        self.nest_button = QPushButton('Nest under')
        self.nest_button.setAccessibleName('Nest selected module under parent')
        self.nest_button.clicked.connect(self._nest_clicked)
        self.unnest_button = QPushButton('Unnest')
        self.unnest_button.setAccessibleName('Unnest selected module')
        self.unnest_button.clicked.connect(self._unnest_clicked)
        for widget in (self.up_button, self.down_button, self.remove_button):
            order_row.addWidget(widget)
        order_row.addWidget(self.nest_combo, 1)
        order_row.addWidget(self.nest_button)
        order_row.addWidget(self.unnest_button)
        root.addLayout(order_row)
        self.module_list = QComboBox()
        self.module_list.setAccessibleName('Module selected in composer')
        self.module_list.currentIndexChanged.connect(self._selection_changed)
        root.addWidget(self.module_list)
        self.flow_host = QWidget()
        self.flow_layout = QVBoxLayout(self.flow_host)
        self.flow_layout.setContentsMargins(0, 0, 0, 0)
        self.graph = ModuleGraphWidget()
        self.flow_layout.addWidget(self.graph)
        # Embed the graph as the primary view; module_list selection drives operations.
        root.addWidget(self.flow_host)
        self.conflict_label = QLabel('No conflicts.')
        self.conflict_label.setObjectName('moduleComposerConflicts')
        self.conflict_label.setWordWrap(True)
        self.conflict_label.setAccessibleName('Module conflict summary')
        root.addWidget(self.conflict_label)
        self.sample_caption = QLabel('Live sample · baseline')
        self.sample_caption.setObjectName('moduleComposerSampleCaption')
        root.addWidget(self.sample_caption)
        self.sample_view = QTextBrowser()
        self.sample_view.setObjectName('moduleComposerSample')
        self.sample_view.setAccessibleName('Live rendered module sample')
        self.sample_view.setMinimumHeight(130)
        self.sample_view.setOpenLinks(False)
        root.addWidget(self.sample_view, 1)
        self.apply_button = QPushButton('Apply stack')
        self.apply_button.setAccessibleName('Apply composer module stack')
        self.apply_button.clicked.connect(self.apply_stack)
        self.refresh_button = QPushButton('Refresh from Modules')
        self.refresh_button.setAccessibleName('Refresh composer from module stack')
        self.refresh_button.clicked.connect(self.refresh)
        action_row = QHBoxLayout()
        action_row.addWidget(self.refresh_button)
        action_row.addStretch(1)
        action_row.addWidget(self.apply_button)
        root.addLayout(action_row)
        self.status = QLabel('Build the stack, nest modules under a parent, then apply to the job.')
        self.status.setObjectName('moduleComposerStatus')
        self.status.setWordWrap(True)
        root.addWidget(self.status)

    def modules_panel(self):
        style_dock = getattr(self.host, 'style_dock', None)
        return getattr(style_dock, 'modules', None) if style_dock is not None else None

    def current_index(self):
        return self.module_list.currentIndex()

    def refresh(self):
        panel = self.modules_panel()
        if panel is not None:
            self.names = list(panel.enabled_modules())
        self.nesting = {child: parent for child, parent in self.nesting.items() if child in self.names and parent in self.names}
        self._rebuild()

    def _rebuild(self):
        self._updating = True
        try:
            model = self.graph_model()
            selected = self.module_list.currentText()
            self.module_list.blockSignals(True)
            self.module_list.clear()
            for node in model['nodes']:
                prefix = '↳ ' if node.get('parent') else ''
                self.module_list.addItem(f"{prefix}{node['name']} · {node['scope_label']}", node['name'])
            index = self.module_list.findText(selected)
            if index < 0 and self.module_list.count():
                index = 0
            self.module_list.setCurrentIndex(index if index >= 0 else -1)
            self.module_list.blockSignals(False)
            parents = ['(none)'] + [name for name in self.names]
            self.nest_combo.clear()
            self.nest_combo.addItems(parents)
            self.nest_combo.setAccessibleName('Parent module for nesting')
            self.graph.set_graph(model)
            if model['conflicts']:
                self.conflict_label.setStyleSheet('color:#ff8a72;')
                self.conflict_label.setText('⚠ ' + ' ⚠ '.join(conflict['message'] for conflict in model['conflicts']))
            else:
                self.conflict_label.setStyleSheet('')
                self.conflict_label.setText('No conflicts in this module stack.')
            self._refresh_sample()
        finally:
            self._updating = False

    def graph_model(self):
        return module_graph(self.names, self.nesting)

    def add_module(self, name):
        name = str(name or '')
        if not _scope(name):
            self.status.setText(f'No modular preset named “{name}”.')
            return False
        if name in self.names:
            self.status.setText(f'“{name}” is already in the composer stack.')
            return False
        self.names.append(name)
        self._rebuild()
        self.status.setText(f'Added {name} · {_scope_label(_scope(name))}')
        return True

    def add_selected(self):
        return self.add_module(self.choice.currentData())

    def remove_module(self, name):
        if name not in self.names:
            return False
        self.names.remove(name)
        self.nesting.pop(name, None)
        for child in [child for child, parent in self.nesting.items() if parent == name]:
            self.nesting.pop(child, None)
        self._rebuild()
        self.status.setText(f'Removed {name}')
        return True

    def remove_selected(self):
        name = self.module_list.currentData()
        if not name and self.current_index() >= 0:
            name = self.names[self.current_index()]
        return bool(name) and self.remove_module(name)

    def move_index(self, index, delta):
        target = index + delta
        if not (0 <= index < len(self.names) and 0 <= target < len(self.names)):
            return False
        self.names[index], self.names[target] = self.names[target], self.names[index]
        self._rebuild()
        self.module_list.setCurrentIndex(target)
        self.status.setText(f'Moved {self.names[target]} to position {target + 1}')
        return True

    def move_module(self, name, delta):
        if name not in self.names:
            return False
        return self.move_index(self.names.index(name), delta)

    def set_nesting(self, child, parent):
        if child not in self.names or child == parent:
            return False
        if parent in ('', None, '(none)'):
            self.nesting.pop(child, None)
        elif parent in self.names:
            self.nesting[child] = parent
        else:
            return False
        self._rebuild()
        self.status.setText(f'Nested {child}' + (f' under {parent}' if parent not in ('', None, '(none)') else ' (top level)'))
        return True

    def _nest_clicked(self):
        child = self.module_list.currentData() or (self.names[self.current_index()] if self.current_index() >= 0 else '')
        parent = self.nest_combo.currentText()
        self.set_nesting(child, parent)

    def _unnest_clicked(self):
        child = self.module_list.currentData() or (self.names[self.current_index()] if self.current_index() >= 0 else '')
        self.set_nesting(child, '(none)')

    def _selection_changed(self, index):
        if self._updating:
            return
        if 0 <= index < len(self.names):
            parent = self.nesting.get(self.names[index], '(none)')
            parent_index = self.nest_combo.findText(parent)
            if parent_index >= 0:
                self.nest_combo.setCurrentIndex(parent_index)

    def _composed_job(self):
        panel = self.modules_panel()
        base = None
        if panel is not None:
            base = getattr(panel, '_base_job', None) or getattr(self.host, 'job', None)
            if base is not None:
                composed, _trace = panel.compose(base, self.names, panel.locks)
                return composed
        return getattr(self.host, 'job', None) or presets.default_job()

    def sample_html(self):
        return build_sample_html(self._composed_job(), list(self.names))

    def _refresh_sample(self):
        html = self.sample_html()
        self.sample_view.setHtml(html)
        active = ' + '.join(self.names) if self.names else 'baseline (no modules)'
        self.sample_caption.setText(f'Live sample · {active}')
        model = self.graph_model()
        if model['conflicts']:
            self.status.setText(f"{len(self.names)} module(s) · {len(model['conflicts'])} conflict(s) · resolve before applying")
        elif self.names:
            self.status.setText(f'{len(self.names)} module(s) · {len(model["edges"])} graph edge(s) · ready to apply')

    def apply_stack(self):
        panel = self.modules_panel()
        if panel is None:
            self.status.setText('No module stack available in this window.')
            return False
        if self.graph_model()['conflicts']:
            self.status.setText('Conflicts highlighted in red — remove or reorder one of the conflicting modules first.')
            return False
        if hasattr(panel, 'set_modules'):
            panel.set_modules(self.names, apply=True)
        else:
            while panel.stack.count():
                panel.stack.takeItem(0)
            for name in self.names:
                panel.add_module(name)
            panel.apply_stack()
        if hasattr(self.host, '_report'):
            self.host._report('Applied composer module stack · ' + (', '.join(self.names) if self.names else 'baseline'))
        if hasattr(self.host, 'record_activity'):
            self.host.record_activity('module', 'Module composer', ', '.join(self.names) or 'baseline')
        self.status.setText(f'Applied {len(self.names)} module(s) from composer')
        return True


class ModuleComposerMixin:
    """Adds the Module composer dock."""

    def _init_module_composer(self):
        self.module_composer_panel = ModuleComposerPanel(self)
        self.module_composer = self.module_composer_panel
        box = QDockWidget('Module composer', self)
        box.setObjectName('module_composer_dock')
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        box.setWidget(self.module_composer_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
        target = getattr(self, 'modules_dock', None) or getattr(self, 'style_dock', None)
        if target is not None:
            self.tabifyDockWidget(target, box)
        box.hide()
        box.visibilityChanged.connect(lambda visible: self.module_composer_panel.refresh() if visible else None)
        self.module_composer_dock = box
        self.module_composer_action = box.toggleViewAction()
        self.module_composer_action.setText('Module composer')
        self.module_composer_action.setToolTip('Visual style-module graph, nesting, conflicts and live sample')
        self.module_composer_action.setObjectName('moduleComposerAction')
        self.module_composer_action.triggered.connect(lambda _checked=False: self.module_composer_panel.refresh())
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace('&', '').lower() == 'view':
                view_menu = menu
                break
        if view_menu is not None:
            view_menu.addAction(self.module_composer_action)


__all__ = ['ModuleComposerMixin', 'ModuleComposerPanel', 'ModuleGraphWidget', 'build_sample_html', 'module_graph']
