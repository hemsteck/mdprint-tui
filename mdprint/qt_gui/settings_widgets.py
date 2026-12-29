"""Accordion sections and compact setting rows for the Qt settings sidebar."""
from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QSlider,
    QTabWidget,
    QToolBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import colour as colour_values
from ..validation import parse_entry
from .density import LABEL_WIDTH, PIN_SIZE, SLIDER_FIELD_WIDTH, current_metrics

__all__ = ['LABEL_WIDTH', 'PIN_SIZE', 'SLIDER_FIELD_WIDTH', 'SettingRow', 'CollapsibleSection', 'SettingsAccordion', 'SectionTabsHost']

class SettingRow(QWidget):
    """One setting: aligned label, typed control, optional slider and compact pin."""
    changed = Signal(str, object)
    pin_changed = Signal(str, bool)
    explain_requested = Signal(str)
    inherit_requested = Signal(str)
    reset_requested = Signal(str)

    def __init__(self, field):
        super().__init__()
        self.field = field
        self._metrics = m = current_metrics()
        self.setToolTip(field.help)
        self.title_label = field_name = QLabel(field.label)
        field_name.setWordWrap(True)
        field_name.setFixedWidth(m.label_width)
        field_name.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.pin = QToolButton()
        self.pin.setText('📌')
        self.pin.setCheckable(True)
        self.pin.setAutoRaise(True)
        self.pin.setFixedSize(m.pin_size, m.pin_size)
        self.pin.setToolTip('Pin this value — presets will not overwrite it')
        self.pin.setAccessibleName(f'Pin {field.label}')
        self.pin.toggled.connect(lambda checked: self.pin_changed.emit(field.key, checked))
        path = None
        self.control: QCheckBox | QLineEdit | QComboBox | QPlainTextEdit
        self.slider = None
        if field.kind == 'bool':
            self.control = QCheckBox()
            self.control.toggled.connect(self._edited)
        elif field.kind == 'enum':
            self.control = QComboBox()
            self.control.addItems([str(choice) for choice in field.choices])
            self.control.currentTextChanged.connect(self._edited)
        elif field.kind == 'multiline':
            text = self.control = QPlainTextEdit()
            text.setMaximumHeight(95)
            text.textChanged.connect(lambda: self._edited(text.toPlainText()))
        else:
            self.control = QLineEdit()
            self.control.textChanged.connect(self._edited)
            if field.kind == 'path':
                path = QToolButton()
                path.setText('…')
                path.setAutoRaise(True)
                path.setFixedWidth(m.path_width)
                path.setAccessibleName(f'Browse for {field.label}')
                path.clicked.connect(self._browse)
            elif field.kind == 'slider':
                self.control.setFixedWidth(m.slider_width)
                self.slider = QSlider(Qt.Orientation.Horizontal)
                self.slider.setRange(0, round((field.hi - field.lo) / field.step))
                self.slider.setAccessibleName(f'Adjust {field.label}')
                self.slider.valueChanged.connect(self._slider_moved)
                self.control.textChanged.connect(self._sync_slider)
            elif field.kind == 'color':
                path = QToolButton()
                path.setText('Colour…')
                path.setAutoRaise(True)
                path.setAccessibleName(f'Choose {field.label}')
                path.clicked.connect(self._choose_color)
        self.control.setAccessibleName(field.label)
        self._base_tooltip = field.help
        self._inherited = ''
        self._slider_pending = None
        self._slider_timer = QTimer(self)
        self._slider_timer.setSingleShot(True)
        self._slider_timer.setInterval(400)
        self._slider_timer.timeout.connect(self._flush_slider)
        self.control.setToolTip(field.help)
        self.control.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.control.customContextMenuRequested.connect(self._menu)
        holder = self._holder = QWidget()
        row = self._row_layout = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(m.layout_spacing)
        row.addWidget(self.control, 1)
        if self.slider:
            row.addWidget(self.slider, 1)
        if path:
            row.addWidget(path)
        self._path_button = path
        self.error = QLabel()
        self.error.setObjectName('fieldError')
        self.error.setWordWrap(True)
        self.error.hide()
        self._error = ''
        layout = self._layout = QGridLayout(self)
        layout.setContentsMargins(0, m.row_padding_v, 0, m.row_padding_v)
        layout.setHorizontalSpacing(6)
        layout.setVerticalSpacing(m.row_spacing)
        layout.addWidget(field_name, 0, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(holder, 0, 1)
        layout.addWidget(self.pin, 0, 2, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        layout.addWidget(self.error, 1, 1, 1, 2)
        layout.setColumnStretch(1, 1)
        field_name.setBuddy(self.control)
        self.pin.setVisible(field.group != 'job')

    def apply_density(self, metrics=None):
        """Refresh row geometry after a compact/comfortable density switch."""
        m = metrics or current_metrics()
        self._metrics = m
        self.title_label.setFixedWidth(m.label_width)
        self.pin.setFixedSize(m.pin_size, m.pin_size)
        if self._path_button is not None:
            self._path_button.setFixedWidth(m.path_width)
        if self.slider is not None:
            self.control.setFixedWidth(m.slider_width)
        self._layout.setContentsMargins(0, m.row_padding_v, 0, m.row_padding_v)
        self._layout.setVerticalSpacing(m.row_spacing)
        self._layout.setHorizontalSpacing(6)
        self._row_layout.setSpacing(m.layout_spacing)
        self._row_layout.invalidate()
        self.updateGeometry()

    def _menu(self, pos):
        menu = self.control.createStandardContextMenu() if isinstance(self.control, (QLineEdit, QPlainTextEdit)) else QMenu(self)
        action = menu.addAction('Explain setting')
        action.triggered.connect(lambda: self.explain_requested.emit(self.field.key))
        if self.field.group == 'format':
            inherited = menu.addAction('Restore inherited setting')
            inherited.triggered.connect(lambda: self.inherit_requested.emit(self.field.key))
            reset = menu.addAction('Restore field default')
            reset.triggered.connect(lambda: self.reset_requested.emit(self.field.key))
        menu.exec(self.control.mapToGlobal(pos))
        menu.deleteLater()

    def _browse(self):
        if not isinstance(self.control, QLineEdit):
            return
        if self.field.key in {'css.extra_css_file'}:
            value, _ = QFileDialog.getOpenFileName(self, self.field.label, self.control.text())
        else:
            value = QFileDialog.getExistingDirectory(self, self.field.label, self.control.text())
        if value:
            self.control.setText(value)

    def _edited(self, value):
        if self._slider_pending is not None:
            self._slider_timer.stop()
            self._slider_pending = None
        self.changed.emit(self.field.key, value)

    def _slider_moved(self, step):
        value = self.field.lo + step * self.field.step
        text = f'{value:.8g}'
        with QSignalBlocker(self.control):
            self.control.setText(text)
        self._sync_slider(text)
        self._slider_pending = text
        self._slider_timer.start()

    def _flush_slider(self):
        if self._slider_pending is None:
            return
        value = self._slider_pending
        self._slider_pending = None
        self._slider_timer.stop()
        self.changed.emit(self.field.key, value)

    def _sync_slider(self, value):
        if self.slider is None:
            return
        try:
            parsed = parse_entry(self.field, value)
        except (ValueError, TypeError):
            return
        number = self.field.default if parsed in ('', None) else float(parsed)
        with QSignalBlocker(self.slider):
            self.slider.setValue(round((number - self.field.lo) / self.field.step))

    def _choose_color(self):
        value = self.control.text().strip()
        normalised = colour_values.normalise_colour(value)
        color = QColor(normalised or value)
        if not color.isValid():
            color = QColor(f'#{value}')
        chosen = QColorDialog.getColor(color if color.isValid() else QColor('black'), self, self.field.label)
        if chosen.isValid():
            self.control.setText(chosen.name())

    def set_value(self, value, pinned):
        if self._slider_pending is not None:
            self._slider_timer.stop()
            self._slider_pending = None
        text = '' if value is None else str(value)
        with QSignalBlocker(self.control), QSignalBlocker(self.pin):
            if isinstance(self.control, QCheckBox):
                self.control.setChecked(bool(value))
            elif isinstance(self.control, QComboBox):
                if self.control.findText(text) == -1:
                    self.control.addItem(text)
                self.control.setCurrentText(text)
            elif isinstance(self.control, QPlainTextEdit):
                self.control.setPlainText(text)
            else:
                self.control.setText(text)
            self.pin.setChecked(pinned)
        self._sync_slider(text)
        self.set_error('')

    def set_inherited(self, value):
        """Show the inherited stylesheet value when the input itself is empty."""
        text = str(value or '').strip()
        self._inherited = text
        note = f'Inherited: {text}' if text else ''
        if isinstance(self.control, QLineEdit):
            self.control.setPlaceholderText(note)
        elif isinstance(self.control, QPlainTextEdit):
            self.control.setPlaceholderText(note)
        self._refresh_tooltip(text)

    def _refresh_tooltip(self, extra=''):
        parts = [self._base_tooltip]
        if self._inherited:
            parts.append(f'Inherited: {self._inherited}')
        if extra:
            parts.append(extra)
        tooltip = '\n\n'.join(parts)
        self.setToolTip(tooltip)
        self.control.setToolTip(tooltip)

    def set_error(self, error):
        error = error or ''
        if getattr(self, '_error', None) == error:
            return
        self._error = error
        self.error.setText(error)
        self.error.setVisible(bool(error))
        self.control.setProperty('invalid', bool(error))
        self.control.style().unpolish(self.control)
        self.control.style().polish(self.control)

class CollapsibleSection(QWidget):
    """A titled group whose body can be expanded/collapsed from its header."""

    def __init__(self, title: str, *, expanded: bool=True, parent=None):
        super().__init__(parent)
        self._metrics = m = current_metrics()
        self.toggle = QToolButton()
        self.toggle.setText(title)
        self.toggle.setCheckable(True)
        self.toggle.setChecked(expanded)
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)
        self.toggle.setAccessibleName(f'Toggle {title} settings')
        self.toggle.toggled.connect(self._toggled)
        self.body = QWidget()
        self.layout_body = QVBoxLayout(self.body)
        self.layout_body.setContentsMargins(0, 0, 0, m.section_body_bottom)
        self.layout_body.setSpacing(0)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = self._header = QHBoxLayout()
        header.setContentsMargins(m.section_header_h, m.section_header_v, m.section_header_h, m.section_header_v)
        header.addWidget(self.toggle)
        header.addStretch(1)
        layout.addLayout(header)
        layout.addWidget(self.body)
        self.body.setVisible(expanded)

    def _toggled(self, checked: bool):
        self.body.setVisible(checked)
        self.toggle.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow)

    def apply_density(self, metrics=None):
        m = metrics or current_metrics()
        self._metrics = m
        self.layout_body.setContentsMargins(0, 0, 0, m.section_body_bottom)
        self._header.setContentsMargins(m.section_header_h, m.section_header_v, m.section_header_h, m.section_header_v)
        self.updateGeometry()

    def add_widget(self, widget: QWidget):
        self.layout_body.addWidget(widget)

    def set_expanded(self, expanded: bool):
        if self.toggle.isChecked() != expanded:
            self.toggle.setChecked(expanded)

    @property
    def expanded(self) -> bool:
        return self.toggle.isChecked()

class SettingsAccordion(QToolBox):
    """Vertical accordion with QTabWidget-like text aliases for existing callers."""

    def tabText(self, index: int) -> str:
        return self.itemText(index)

    def setTabText(self, index: int, text: str) -> None:
        self.setItemText(index, text)

class SectionTabsHost(QWidget):
    """Show collapsible sections as accordion cards or compact tabs when space is tight."""

    TIGHT_HEIGHT = 540

    def __init__(self, sections, parent=None):
        super().__init__(parent)
        self.setObjectName('section_tabs_host')
        self.sections = list(sections)
        self.tabbed = False
        self._pages: dict[object, QWidget] = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.accordion = QWidget()
        self.accordion_layout = QVBoxLayout(self.accordion)
        self.accordion_layout.setContentsMargins(0, 0, 0, 0)
        self.accordion_layout.setSpacing(0)
        for section in self.sections:
            self.accordion_layout.addWidget(section)
        self.tabs = QTabWidget()
        self.tabs.setObjectName('section_tabs')
        self.tabs.setDocumentMode(True)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.hide()
        root.addWidget(self.accordion)
        root.addWidget(self.tabs)

    def set_tabbed(self, enabled: bool) -> bool:
        enabled = bool(enabled) and len(self.sections) > 1
        if enabled == self.tabbed:
            return self.tabbed
        self.tabbed = enabled
        if enabled:
            self.tabs.clear()
            self._pages.clear()
            for section in self.sections:
                body = section.body
                section_layout = section.layout()
                if section_layout is not None:
                    section_layout.removeWidget(body)
                page = QWidget()
                page_layout = QVBoxLayout(page)
                page_layout.setContentsMargins(0, 0, 0, 0)
                page_layout.setSpacing(0)
                page_layout.addWidget(body)
                self.tabs.addTab(page, section.toggle.text())
                self._pages[section] = page
                body.show()
            self.accordion.hide()
            self.tabs.show()
        else:
            for section in self.sections:
                body = section.body
                page = self._pages.get(section)
                if page is not None and page.layout() is not None:
                    page.layout().removeWidget(body)
                section_layout = section.layout()
                if section_layout is not None:
                    section_layout.addWidget(body)
                body.setVisible(section.expanded)
            for page in self._pages.values():
                page.deleteLater()
            self._pages.clear()
            self.tabs.clear()
            self.tabs.hide()
            self.accordion.show()
        self.sync_visibility()
        return self.tabbed

    def sync_visibility(self) -> None:
        if not self.tabbed:
            return
        for index, section in enumerate(self.sections):
            visible = not section.isHidden()
            self.tabs.setTabVisible(index, visible)
        if self.tabs.isTabVisible(self.tabs.currentIndex()):
            return
        for index in range(self.tabs.count()):
            if self.tabs.isTabVisible(index):
                self.tabs.setCurrentIndex(index)
                break

    def show_section(self, section) -> None:
        if section not in self._pages:
            return
        index = self.sections.index(section)
        self.tabs.setTabVisible(index, True)
        self.tabs.setCurrentIndex(index)
