"""Workbench v8 Slice 2: per-file merge planning with reorder, breaks, front matter and flow map."""
from __future__ import annotations

import math
import re
from pathlib import Path

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..mdrender import split_frontmatter

HEADING_RE = re.compile(r'^#{1,6}\s+\S', re.M)
ORANGE = '#e0a35c'
TEAL = '#5fe0bd'
INK = '#d8e8e4'


def inspect_chapter(path):
    """Read a chapter's metadata, heading count, character count and page estimate."""
    file_path = Path(path).expanduser()
    try:
        text = file_path.read_text(encoding='utf-8-sig')
    except OSError as error:
        return {'path': str(file_path), 'name': file_path.name, 'exists': False, 'headings': 0,
                'chars': 0, 'pages': 1, 'has_frontmatter': False, 'error': str(error)}
    metadata, body = split_frontmatter(text)
    headings = len(HEADING_RE.findall(body))
    chars = len(body.strip())
    return {
        'path': str(file_path),
        'name': file_path.name,
        'exists': True,
        'headings': headings,
        'chars': chars,
        'pages': max(1, int(math.ceil(chars / 3500.0))) if chars else 1,
        'has_frontmatter': bool(metadata),
        'title': str(metadata.get('title') or metadata.get('titel') or ''),
        'error': '',
    }


def build_flow(inputs, breaks=None, front_matter_index=0, global_break=False):
    """Return flow entries with join type, heading counts and estimated page starts."""
    breaks = breaks or {}
    entries = []
    page_cursor = 1
    for index, item in enumerate(inputs):
        info = inspect_chapter(item)
        stored = breaks.get(index, breaks.get(str(index)))
        break_before = bool(stored) if stored is not None else bool(global_break) if index > 0 else False
        if index == 0:
            join = 'start'
            start_page = 1
        elif break_before:
            join = 'break'
            start_page = page_cursor
        else:
            join = 'flow'
            start_page = max(entries[-1]['start_page'] if entries else 1, page_cursor - 1)
        entry = {
            'index': index,
            'join': join,
            'break_before': break_before,
            'front_matter': index == int(front_matter_index or 0),
            'start_page': start_page,
            **info,
        }
        entries.append(entry)
        page_cursor = start_page + info['pages']
    for index, entry in enumerate(entries[:-1]):
        entry['next_join'] = entries[index + 1]['join']
    if entries:
        entries[-1]['next_join'] = ''
    return entries


def flow_summary(entries):
    if not entries:
        return 'No input files selected for merging.'
    parts = []
    for entry in entries:
        prefix = '★ ' if entry['front_matter'] else ''
        join = '' if entry['join'] == 'start' else f"[{entry['join']}] "
        parts.append(f"{join}{prefix}{entry['name']} ({entry['headings']} headings · ~p{entry['start_page']})")
    return ' → '.join(parts)


class FlowMapWidget(QWidget):
    """Visual pipeline of chapters, joins, heading counts and estimated page starts."""

    def __init__(self):
        super().__init__()
        self.entries = []
        self.setObjectName('mergeFlowMap')
        self.setAccessibleName('Merge flow map')
        self.setMinimumHeight(118)
        self.setMinimumWidth(340)

    def set_entries(self, entries):
        self.entries = list(entries or [])
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.fillRect(self.rect(), QColor('#1a2a34'))
            entries = self.entries
            if not entries:
                painter.setPen(QColor(INK))
                painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, 'Add files to plan the merge flow')
                return
            gap = 26
            box_w = max(120, min(190, int((self.width() - gap * (len(entries) + 1)) / max(1, len(entries)))))
            box_h = 76
            x = gap
            y = 20
            for index, entry in enumerate(entries):
                bx, by, bw, bh = x, y, box_w, box_h
                border = TEAL if entry.get('front_matter') else ORANGE if not entry.get('exists') else '#3e5563'
                painter.setPen(QPen(QColor(border), 2 if entry.get('front_matter') else 1))
                painter.setBrush(QColor('#22343f'))
                painter.drawRoundedRect(bx, by, bw, bh, 4, 4)
                painter.setPen(QColor(INK))
                painter.drawText(bx + 6, by + 16, entry['name'][:22])
                painter.setPen(QColor('#a8c0cb'))
                painter.drawText(bx + 6, by + 32, f"{entry['headings']} headings · ~{entry['pages']}p")
                painter.setPen(QColor(ORANGE))
                painter.drawText(bx + 6, by + 48, f"starts ~p{entry['start_page']} · {entry['join']}")
                if entry.get('front_matter'):
                    painter.setPen(QColor(TEAL))
                    painter.drawText(bx + 6, by + 64, '★ front matter source')
                elif not entry.get('exists'):
                    painter.setPen(QColor(ORANGE))
                    painter.drawText(bx + 6, by + 64, 'missing file')
                if index + 1 < len(entries):
                    next_entry = entries[index + 1]
                    ax0 = bx + bw
                    ax1 = bx + bw + gap
                    ay = by + bh // 2
                    painter.setPen(QPen(QColor(ORANGE if next_entry.get('break_before') else TEAL), 2))
                    painter.drawLine(QPoint(ax0, ay), QPoint(ax1 - 5, ay))
                    painter.drawLine(QPoint(ax1 - 5, ay), QPoint(ax1 - 11, ay - 4))
                    painter.drawLine(QPoint(ax1 - 5, ay), QPoint(ax1 - 11, ay + 4))
                    label = 'break' if next_entry.get('break_before') else 'flow'
                    painter.setPen(QColor(ORANGE if next_entry.get('break_before') else TEAL))
                    painter.drawText(ax0 + 1, ay - 6, label)
                x += box_w + gap
        finally:
            painter.end()

    def sizeHint(self):
        return QSize(520, 118)


class MergePlannerPanel(QWidget):
    """Interactive merge planner: reorder files, per-file breaks, front matter, flow map."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self._updating = False
        self._applying = False
        self._break_by_path = {}
        self._front_path = ''
        self.setObjectName('mergePlannerPanel')
        self.setAccessibleName('Per-file merge planner')
        root = QVBoxLayout(self)
        root.setContentsMargins(5, 5, 5, 5)
        root.setSpacing(4)
        self.title = QLabel('Merge planner · file order, page breaks and front matter')
        self.title.setObjectName('mergePlannerTitle')
        root.addWidget(self.title)
        self.files_list = QListWidget()
        self.files_list.setObjectName('mergePlannerFiles')
        self.files_list.setAccessibleName('Merged files in order (drag to reorder, checkbox breaks before file)')
        self.files_list.setDragEnabled(True)
        self.files_list.setAcceptDrops(True)
        self.files_list.setDropIndicatorShown(True)
        self.files_list.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.files_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.files_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.files_list.setMaximumHeight(150)
        self.files_list.model().rowsMoved.connect(self._rows_moved)
        self.files_list.itemChanged.connect(self._item_changed)
        root.addWidget(self.files_list)
        order_row = QHBoxLayout()
        order_row.setSpacing(3)
        self.front_label = QLabel('Front matter source')
        self.front_combo = QComboBox()
        self.front_combo.setAccessibleName('Front matter source chapter')
        self.front_combo.setToolTip('Choose which file supplies the document front matter (title block/pdf metadata)')
        self.front_combo.currentIndexChanged.connect(self._front_changed)
        self.move_up_button = QPushButton('Move up')
        self.move_up_button.setAccessibleName('Move file up in merge order')
        self.move_up_button.clicked.connect(lambda: self.move_selected(-1))
        self.move_down_button = QPushButton('Move down')
        self.move_down_button.setAccessibleName('Move file down in merge order')
        self.move_down_button.clicked.connect(lambda: self.move_selected(1))
        order_row.addWidget(self.front_label)
        order_row.addWidget(self.front_combo, 1)
        order_row.addWidget(self.move_up_button)
        order_row.addWidget(self.move_down_button)
        root.addLayout(order_row)
        self.flow_map = FlowMapWidget()
        root.addWidget(self.flow_map)
        self.summary = QLabel('No files to merge.')
        self.summary.setObjectName('mergePlannerSummary')
        self.summary.setWordWrap(True)
        root.addWidget(self.summary)
        self.apply_button = QPushButton('Apply merge plan')
        self.apply_button.setAccessibleName('Apply per-file merge plan')
        self.apply_button.clicked.connect(self.apply_plan)
        root.addWidget(self.apply_button)
        self.status = QLabel('Drag to reorder; tick a file to start it on a new page; choose the front-matter source.')
        self.status.setObjectName('mergePlannerStatus')
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        root.addStretch(1)
        self.refresh()

    def paths(self):
        return [str(path) for path in getattr(self.host.job, 'inputs', [])]

    def refresh(self):
        if self._updating:
            return
        self._updating = True
        try:
            paths = self.paths()
            job = self.host.job
            stored = getattr(job, '_merge_page_breaks', None) or {}
            front_index = int(getattr(job, '_merge_front_matter', 0) or 0)
            front_index = max(0, min(front_index, max(0, len(paths) - 1)))
            self._front_path = paths[front_index] if paths else ''
            entries = build_flow(paths, stored, front_index, bool(getattr(job, 'combine_page_break', False)))
            self._break_by_path = {entry['path']: entry['break_before'] for entry in entries}
            self.files_list.clear()
            self.front_combo.blockSignals(True)
            self.front_combo.clear()
            for entry in entries:
                item = QListWidgetItem(
                    f"{entry['name']} · {entry['headings']} headings · ~{entry['pages']}p"
                    + ('  ·  ★ front matter' if entry['front_matter'] else '')
                    + ('' if entry['exists'] else '  ·  MISSING')
                )
                item.setData(Qt.ItemDataRole.UserRole, entry['path'])
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsDragEnabled)
                if entry['index'] == 0:
                    item.setCheckState(Qt.CheckState.Unchecked)
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
                    item.setToolTip('First file starts the document (no leading page break)')
                else:
                    item.setCheckState(Qt.CheckState.Checked if entry['break_before'] else Qt.CheckState.Unchecked)
                    item.setToolTip('Checked = this file starts on a fresh page; unchecked = flows on')
                self.files_list.addItem(item)
                self.front_combo.addItem(entry['name'], entry['index'])
            self.front_combo.setCurrentIndex(front_index if entries else -1)
            self.front_combo.blockSignals(False)
            self.flow_map.set_entries(entries)
            self.summary.setText(flow_summary(entries))
            self.status.setText(
                f"{len(entries)} file(s) · estimated pages {sum(1 for _ in entries) and entries[-1]['start_page'] + entries[-1]['pages'] - 1}"
                if entries else 'Add files to the job to plan a merged document.'
            )
        finally:
            self._updating = False

    def flow_entries(self):
        paths = self.paths()
        breaks = {}
        for row in range(self.files_list.count()):
            item = self.files_list.item(row)
            if row > 0:
                breaks[row] = item.checkState() == Qt.CheckState.Checked
        front = max(0, self.front_combo.currentIndex())
        return build_flow(paths, breaks, front, bool(getattr(self.host.job, 'combine_page_break', False)))

    def _rows_moved(self, *_args):
        if self._updating:
            return
        # Capture current break states and front path before the model finishes settling.
        path_to_break = {}
        for row in range(self.files_list.count()):
            item = self.files_list.item(row)
            path_to_break[item.data(Qt.ItemDataRole.UserRole)] = (item.checkState() == Qt.CheckState.Checked)
        new_order = [self.files_list.item(row).data(Qt.ItemDataRole.UserRole) for row in range(self.files_list.count())]
        self.reorder_inputs(new_order, path_to_break=path_to_break)

    def reorder_inputs(self, order, path_to_break=None):
        """Reorder job inputs by list of paths or indices; preserve front matter/break choices."""
        current = self.paths()
        if not current:
            return False
        by_path = {path: path for path in current}
        reordered = []
        for entry in order:
            if isinstance(entry, int):
                index = entry
                if 0 <= index < len(current):
                    reordered.append(current[index])
            elif str(entry) in by_path:
                reordered.append(str(entry))
        if len(reordered) != len(current):
            # Fill any missing paths from current order.
            reordered += [path for path in current if path not in reordered]
        self.host.job.inputs = reordered
        preserved = dict(path_to_break or self._break_by_path)
        front_path = self._front_path
        new_breaks = {}
        for index, path in enumerate(reordered):
            if index > 0:
                new_breaks[index] = bool(preserved.get(path, False))
        self.host.job._merge_page_breaks = new_breaks
        if front_path in reordered:
            self.host.job._merge_front_matter = reordered.index(front_path)
        else:
            self.host.job._merge_front_matter = 0
        self._applying = True
        try:
            self.refresh()
            self._sync_job_plan()
            if hasattr(self.host, '_report'):
                self.host._report('Merge order updated · ' + ' → '.join(Path(p).name for p in reordered))
            if hasattr(self.host, 'record_activity'):
                self.host.record_activity('merge', 'Merge order changed', ' → '.join(Path(p).name for p in reordered))
        finally:
            self._applying = False
        return True

    def move_selected(self, delta):
        row = self.files_list.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= self.files_list.count():
            return False
        paths = self.paths()
        paths[row], paths[target] = paths[target], paths[row]
        return self.reorder_inputs(paths)

    def _item_changed(self, item):
        if self._updating or self._applying:
            return
        path = item.data(Qt.ItemDataRole.UserRole)
        row = self.files_list.row(item)
        breaks = {}
        for index in range(self.files_list.count()):
            candidate = self.files_list.item(index)
            if index > 0:
                breaks[index] = candidate.checkState() == Qt.CheckState.Checked
        self.host.job._merge_page_breaks = breaks
        self.host.job._merge_front_matter = max(0, self.front_combo.currentIndex())
        entries = build_flow(self.paths(), breaks, self.host.job._merge_front_matter, bool(getattr(self.host.job, 'combine_page_break', False)))
        self.flow_map.set_entries(entries)
        self.summary.setText(flow_summary(entries))
        self.status.setText(f"{Path(path).name} · break before = {'yes' if breaks.get(row, False) else 'no'}")
        self._sync_job_plan()
        return True

    def _front_changed(self, index):
        if self._updating or self._applying:
            return
        if index < 0:
            return
        self.host.job._merge_front_matter = int(index)
        self._front_path = self.paths()[index] if index < len(self.paths()) else ''
        self.refresh()
        self._sync_job_plan()
        self.status.setText(f"Front matter source · {Path(self._front_path).name if self._front_path else '(none)'}")
        return True

    def set_front_matter(self, index):
        index = int(index)
        if not (0 <= index < len(self.paths())):
            return False
        self.front_combo.setCurrentIndex(index)
        return self._front_changed(index)

    def set_break(self, index, value):
        index = int(index)
        if not (0 <= index < self.files_list.count()):
            return False
        item = self.files_list.item(index)
        if index == 0:
            return False
        self._updating = True
        try:
            item.setCheckState(Qt.CheckState.Checked if value else Qt.CheckState.Unchecked)
        finally:
            self._updating = False
        return self._item_changed(item)

    def apply_plan(self):
        if not self.paths():
            self.status.setText('Add files before applying a merge plan.')
            return False
        breaks = {}
        for index in range(self.files_list.count()):
            if index > 0:
                breaks[index] = self.files_list.item(index).checkState() == Qt.CheckState.Checked
        self.host.job._merge_page_breaks = breaks
        self.host.job._merge_front_matter = max(0, self.front_combo.currentIndex())
        self._sync_job_plan()
        self.refresh()
        front = self.front_combo.currentText() or '(first file)'
        breaks_text = ', '.join(f"#{index + 1}" for index, value in breaks.items() if value) or 'none'
        self.status.setText(f"Applied merge plan · front matter: {front} · page breaks before: {breaks_text}")
        if hasattr(self.host, '_report'):
            self.host._report(f'Merge plan applied · front matter {front} · breaks {breaks_text}')
        return True

    def _sync_job_plan(self):
        settings = getattr(self.host, 'settings', None)
        if settings is not None and hasattr(settings, 'job_changed'):
            settings.job_changed.emit()
        if hasattr(self.host, '_autosave_workspace'):
            self.host._autosave_workspace()


class MergePlannerMixin:
    """Adds the Merge planner dock."""

    def _init_merge_planner(self):
        self.merge_planner_panel = MergePlannerPanel(self)
        self.merge_planner = self.merge_planner_panel
        box = QDockWidget('Merge planner', self)
        box.setObjectName('merge_planner_dock')
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        box.setWidget(self.merge_planner_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
        target = getattr(self, 'settings_dock', None) or getattr(self, 'contextual_dock', None)
        if target is not None:
            self.tabifyDockWidget(target, box)
        box.hide()
        box.visibilityChanged.connect(lambda visible: self.merge_planner_panel.refresh() if visible else None)
        self.merge_planner_dock = box
        self.merge_planner_action = box.toggleViewAction()
        self.merge_planner_action.setText('Merge planner')
        self.merge_planner_action.setToolTip('Per-file merge order, page breaks, front matter source and flow map')
        self.merge_planner_action.setObjectName('mergePlannerAction')
        self.merge_planner_action.triggered.connect(lambda _checked=False: self.merge_planner_panel.refresh())
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace('&', '').lower() == 'view':
                view_menu = menu
                break
        if view_menu is not None:
            view_menu.addAction(self.merge_planner_action)
        settings = getattr(self, 'settings', None)
        if settings is not None and hasattr(settings, 'job_changed'):
            settings.job_changed.connect(self._merge_planner_job_changed)

    def _merge_planner_job_changed(self):
        panel = getattr(self, 'merge_planner_panel', None)
        if panel is not None and not panel._applying and panel.isVisible():
            panel.refresh()


__all__ = ['FlowMapWidget', 'MergePlannerMixin', 'MergePlannerPanel', 'build_flow', 'flow_summary', 'inspect_chapter']
