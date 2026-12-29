"""Right-hand options sidebar registry and chrome.

The options panel is split into native docks: **Imposition** on the left and
**Layout** (Output, Page), **Style** (Type, Style), **Blocks** and **Document**
on the right, with engine-only fields in the bottom **Vivliostyle** dock.  This
module holds the shared registry and the lightweight per-panel QWidget chrome;
the shared editing state, undo history and validation stay in ``SettingsPanel``.
"""
from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .settings_widgets import CollapsibleSection, SettingsAccordion

ENGINE_ONLY_KEYS = ('renderer', 'content.wide_table_flow', 'content.table_page_floats', 'content.column_rule')
SIDEBAR_TABS = (('Imposition', ('output', 'job'), ('Sheet',)), ('Output', ('job',), ('Output',)), ('Page', ('format',), ('Layout', 'Scaling')), ('Type', ('format',), ('Body text', 'Headings', 'Paragraphs', 'Colour')), ('Style', ('format',), ('Style',)), ('Blocks', ('format',), ('Lists', 'Code', 'Tables', 'Quotes & figures')), ('Document', ('format',), ('Document', 'CSS')), ('Vivliostyle', ('engine',), ('Engine and flow',)))
SIDEBAR_PANELS = (('imposition', 'Imposition', ('Imposition',), 'output'), ('layout', 'Layout', ('Output', 'Page'), ''), ('style', 'Style', ('Type', 'Style'), 'format'), ('blocks', 'Blocks', ('Blocks',), ''), ('document', 'Document', ('Document',), ''), ('vivliostyle', 'Vivliostyle', ('Vivliostyle',), ''))
TAB_GROUP = {'Imposition': 'output', 'Output': 'job'}

def panel_spec(name: str):
    for spec in SIDEBAR_PANELS:
        if spec[0] == name:
            return spec
    raise KeyError(f'Unknown sidebar panel: {name}')

def panel_for_tab(title: str):
    for spec in SIDEBAR_PANELS:
        if title in spec[2]:
            return spec
    return None

def tab_spec(title: str):
    for spec in SIDEBAR_TABS:
        if spec[0] == title:
            return spec
    raise KeyError(f'Unknown sidebar tab: {title}')

class SidebarTabsProxy:
    """Compatibility view over both accordions for callers using ``settings.tabs``."""

    def __init__(self, accordions):
        self._tabs = list(accordions)

    def _locate(self, index: int):
        index = int(index)
        if index < 0:
            raise IndexError(index)
        for tabs in self._tabs:
            count = tabs.count()
            if index < count:
                return (tabs, index)
            index -= count
        raise IndexError(index)

    def count(self) -> int:
        return sum((tabs.count() for tabs in self._tabs))

    def tabText(self, index: int) -> str:
        tabs, local = self._locate(index)
        return tabs.tabText(local)

    def setTabText(self, index: int, text: str) -> None:
        tabs, local = self._locate(index)
        tabs.setTabText(local, text)

    def currentIndex(self) -> int:
        offset = 0
        for tabs in self._tabs:
            if tabs.hasFocus():
                return offset + tabs.currentIndex()
            offset += tabs.count()
        first = self._tabs[0] if self._tabs else None
        return first.currentIndex() if first is not None else -1

    def setCurrentIndex(self, index: int) -> None:
        tabs, local = self._locate(index)
        tabs.setCurrentIndex(local)

    def widget(self, index: int):
        tabs, local = self._locate(index)
        return tabs.widget(local)

class StyleSplitTabs(QWidget):
    """Show Typography above Style as two stacked scroll groups (not one long tab)."""

    DISPLAY_TITLES = {'Type': 'Typography', 'Style': 'Style'}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('style_split_tabs')
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        root.addWidget(self.splitter)
        self._pages: list[tuple[str, QScrollArea]] = []
        self._headers: list[QLabel] = []
        self._groups: list[QWidget] = []
        self._layouts: dict[str, QVBoxLayout] = {}
        self._current = 0

    def addItem(self, page, title):
        display = self.DISPLAY_TITLES.get(title, title)
        group = QWidget()
        group.setObjectName(f'group_{title.lower()}')
        layout = QVBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = QLabel(display)
        header.setObjectName('style_group_header')
        header.setStyleSheet('QLabel#style_group_header { font-weight: 700; padding: 2px 4px; }')
        layout.addWidget(header)
        layout.addWidget(page, 1)
        self.splitter.addWidget(group)
        self._pages.append((title, page))
        self._headers.append(header)
        self._groups.append(group)
        self._layouts[title] = layout
        self.setCurrentIndex(0)

    def attach_extra(self, title: str, widget: QWidget) -> None:
        layout = self._layouts.get(title)
        if layout is not None and widget is not None:
            layout.insertWidget(1, widget)
            widget.show()

    def count(self) -> int:
        return len(self._pages)

    def tabText(self, index: int) -> str:
        return self._headers[int(index)].text()

    def setTabText(self, index: int, text: str) -> None:
        text = str(text)
        if text.startswith('Type'):
            text = 'Typography' + text[4:]
        self._headers[int(index)].setText(text)

    def currentIndex(self) -> int:
        return self._current

    def setCurrentIndex(self, index: int) -> None:
        if 0 <= int(index) < len(self._pages):
            self._current = int(index)

    def widget(self, index: int):
        return self._pages[int(index)][1]

    def focus_page(self, index: int) -> None:
        self.setCurrentIndex(index)
        if 0 <= int(index) < len(self._pages):
            self._pages[int(index)][1].setFocus()

class SettingsSidebar(QWidget):
    """One right-hand settings sidebar (search, presets, accordion pages)."""

    def __init__(self, controller, panel_name: str, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.panel_name = panel_name
        spec = panel_spec(panel_name)
        self.title = spec[1]
        self.tab_titles = list(spec[2])
        self.preset_group = spec[3]
        self.frames: list[QWidget] = []
        self.preset_bar_layouts: list[QVBoxLayout] = []
        self.preset_bars: dict[str, QWidget] = {}
        self.sections: dict[tuple[int, str], CollapsibleSection] = {}
        self.section_rows: list[tuple[object, list]] = []
        self.section_hosts: list = []
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.search = QLineEdit(placeholderText='Find a setting across all sections')
        self.search.setAccessibleName('Find a setting')
        self.search.setClearButtonEnabled(True)
        root.addWidget(self.search)
        self.advanced = QCheckBox('Show all settings')
        self.advanced.setChecked(True)
        self.release = QPushButton('Release all pins')
        self.release.setToolTip('Unpin every setting so presets can update it again')
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.addWidget(self.advanced)
        header.addStretch(1)
        header.addWidget(self.release)
        root.addLayout(header)
        self.preset_host = QWidget()
        self.preset_layout = QVBoxLayout(self.preset_host)
        self.preset_layout.setContentsMargins(0, 0, 0, 0)
        self.style_split = panel_name == 'style'
        if not self.style_split:
            root.addWidget(self.preset_host)
        self.tabs = StyleSplitTabs() if self.style_split else SettingsAccordion()
        root.addWidget(self.tabs, 1)
        self.search.textChanged.connect(lambda _text: controller._search_changed(self))
        self.advanced.toggled.connect(lambda _checked: controller._search_changed(self))
        self.release.clicked.connect(controller.release_all_pins)

    def set_search(self, text: str) -> None:
        with QSignalBlocker(self.search):
            self.search.setText(text)

    def set_advanced(self, checked: bool) -> None:
        with QSignalBlocker(self.advanced):
            self.advanced.setChecked(bool(checked))

    def apply_density(self, metrics) -> None:
        for frame in self.frames:
            form = frame.layout()
            if form is not None:
                form.setContentsMargins(metrics.frame_margin_h, metrics.frame_margin_top, metrics.frame_margin_h, metrics.frame_margin_bottom)
                form.setSpacing(metrics.frame_spacing)
        for body in self.preset_bar_layouts:
            body.setContentsMargins(metrics.preset_margin_h, metrics.preset_margin_v, metrics.preset_margin_h, metrics.preset_margin_v)
        for section in self.sections.values():
            section.apply_density(metrics)
        self.update_section_mode()
        self.updateGeometry()

    def update_section_mode(self, force=None) -> bool:
        window = self.window()
        narrow = window is not None and window is not self and window.width() < 1050
        tight = force if force is not None else (narrow or self.height() < self.section_tight_height())
        tabbed = False
        for host in self.section_hosts:
            tabbed = host.set_tabbed(bool(tight)) or tabbed
        return tabbed

    def section_tight_height(self) -> int:
        from .settings_widgets import SectionTabsHost
        return SectionTabsHost.TIGHT_HEIGHT

    def showEvent(self, event):
        super().showEvent(event)
        self.update_section_mode()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_section_mode()
__all__ = ['ENGINE_ONLY_KEYS', 'SIDEBAR_PANELS', 'SIDEBAR_TABS', 'TAB_GROUP', 'SettingsSidebar', 'SidebarTabsProxy', 'StyleSplitTabs', 'panel_for_tab', 'panel_spec', 'tab_spec']
