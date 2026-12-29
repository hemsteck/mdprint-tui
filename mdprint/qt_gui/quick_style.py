"""Quick-style controls: colour pickers, font-size sliders and saved-value tooltips."""
from __future__ import annotations

import re

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import (
    QColorDialog,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .. import colour, cssbuild, fields, geometry
from ..styles import get_style
from .css_inspection import field_variable, root_values
from .editor_session import EditorSession, format_saved_tooltip

COLOR_KEYS = ('content.ink_color', 'content.heading_color', 'content.accent_color', 'content.link_color', 'content.muted_color', 'content.rule_color', 'content.code_bg')
SLIDER_KEYS = ('content.body_size_pt', 'content.leading', 'content.headings_scale')

def effective_root(job) -> dict:
    """Effective :root CSS variables for *job* as ``{name: value}`` strings."""
    try:
        style = get_style(job.effective_style_id(), job.css.style_dir or None)
        geom = geometry.resolve(job, style)
        foundation, engine = cssbuild.stylesheet_parts(job, style, geom)
        rows = root_values(foundation + engine, job)
        return {name: str(value) for name, (value, _layer, _important) in rows.items()}
    except (OSError, ValueError, KeyError, RuntimeError):
        return {}

def parse_color(text: str) -> QColor | None:
    normalized = colour.normalise_colour(text)
    return QColor(normalized) if normalized else None

def color_hex(text: str) -> str:
    return colour.normalise_colour(text)

def _number(text: str, fallback: float=0.0) -> float:
    match = re.search('-?\\d+(?:\\.\\d+)?', str(text or ''))
    try:
        return float(match.group(0)) if match else fallback
    except ValueError:
        return fallback

def _field(key: str):
    return fields.FIELDS_BY_KEY[key]

def _field_var(key: str) -> str:
    return field_variable(key)

def _slider_number(job, key: str, effective: dict) -> float:
    field = _field(key)
    raw = fields.get_value(job, key)
    if raw in ('', None):
        raw = effective.get(_field_var(key), '')
    if raw in ('', None):
        return float(field.default)
    return _number(str(raw), float(field.default))

def _saved_tooltip(base: str, saved: str, differs: bool) -> str:
    return format_saved_tooltip(base, saved, differs)

class ColorControl(QWidget):
    """Colour swatch + hex field; saved value is shown only in the tooltip."""
    changed = Signal(str, str)
    message = Signal(str)

    def __init__(self, key: str, parent=None):
        super().__init__(parent)
        self.key = key
        self.field = _field(key)
        self.effective = ''
        self.override = ''
        self.saved_override = ''
        self.saved_effective = ''
        self.label = QLabel(self.field.label)
        self.label.setMinimumWidth(132)
        self.swatch = QPushButton()
        self.swatch.setFixedSize(34, 24)
        self.swatch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.swatch.setAccessibleName(f'{self.field.label} colour swatch')
        self.swatch.clicked.connect(self.pick)
        self.swatch.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.swatch.customContextMenuRequested.connect(self._menu)
        self.hex = QLineEdit(placeholderText='inherit')
        self.hex.setMaximumWidth(104)
        self.hex.setClearButtonEnabled(True)
        self.hex.setAccessibleName(f'{self.field.label} hex value')
        self.hex.editingFinished.connect(self._typed)
        self.hex.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.hex.customContextMenuRequested.connect(self._menu)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 1, 0, 1)
        row.addWidget(self.label)
        row.addWidget(self.swatch)
        row.addWidget(self.hex)
        row.addStretch(1)

    def _differs(self) -> bool:
        return self.override != self.saved_override or (self.effective and self.saved_effective and (self.effective.casefold() != self.saved_effective.casefold()))

    def _refresh(self):
        color = parse_color(self.effective) or parse_color(self.override)
        background = color.name() if color else 'transparent'
        border = '#ff8a00' if self._differs() else '#8a8a8a'
        self.swatch.setStyleSheet(f'background:{background}; border:2px solid {border}; border-radius:3px;')
        base = f'{self.field.label}\n{self.field.help}\nClick the swatch to pick a colour.'
        saved = self.saved_override or self.saved_effective
        self.swatch.setToolTip(_saved_tooltip(base, saved, self._differs()))
        self.hex.setToolTip(_saved_tooltip(base, saved, self._differs()))

    def set_state(self, override: str, effective: str, *, saved_override: str='', saved_effective: str=''):
        self.override = str(override or '').strip()
        self.effective = str(effective or '').strip()
        self.saved_override = str(saved_override or '').strip()
        self.saved_effective = str(saved_effective or '').strip()
        self.hex.blockSignals(True)
        self.hex.setText(self.override)
        self.hex.setPlaceholderText(self.effective or 'inherit')
        self.hex.blockSignals(False)
        self._refresh()

    def pick(self):
        current = parse_color(self.override) or parse_color(self.effective) or QColor('#000000')
        color = QColorDialog.getColor(current, self, self.field.label)
        if color.isValid():
            self._commit(color.name(QColor.NameFormat.HexRgb))

    def _typed(self):
        text = self.hex.text().strip()
        if not text:
            self._commit('')
            return
        color = parse_color(text)
        if color is None:
            self.message.emit(f'{self.field.label}: enter a hex colour such as #1f3a5f')
            self.hex.setText(self.override)
            return
        self._commit(color.name(QColor.NameFormat.HexRgb))

    def _commit(self, value: str):
        value = value.strip()
        if value == self.override:
            return
        self.override = value
        self.hex.setText(value)
        self._refresh()
        self.changed.emit(self.key, value)

    def _menu(self, pos):
        if not self._differs():
            return
        menu = QMenu(self)
        action = QAction(f'Revert to saved value ({self.saved_override or self.saved_effective})', menu)
        action.triggered.connect(lambda: self._commit(self.saved_override))
        menu.addAction(action)
        menu.exec(self.sender().mapToGlobal(pos))

class SliderControl(QWidget):
    """Numeric slider + spin box for font size and related typographic controls."""
    changed = Signal(str, str)
    message = Signal(str)

    def __init__(self, key: str, parent=None):
        super().__init__(parent)
        self.key = key
        self.field = _field(key)
        self.step = float(self.field.step or 0.01)
        self.saved_value = None
        self.current_value = None
        self.saved_effective = ''
        self.label = QLabel(self.field.label)
        self.label.setMinimumWidth(132)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName(self.field.label)
        self.slider.setMinimum(int(round(float(self.field.lo) / self.step)))
        self.slider.setMaximum(int(round(float(self.field.hi) / self.step)))
        self.slider.setSingleStep(1)
        self.slider.setPageStep(max(1, int(round(self.step * 10 / self.step))))
        self.spin = QDoubleSpinBox()
        self.spin.setDecimals(2 if self.step < 0.1 else 1)
        self.spin.setRange(float(self.field.lo), float(self.field.hi))
        self.spin.setSingleStep(self.step)
        self.spin.setSuffix(' pt' if self.key.endswith('_pt') else '')
        self.spin.setAccessibleName(f'{self.field.label} value')
        self.slider.valueChanged.connect(self._slider_changed)
        self.spin.valueChanged.connect(self._spin_changed)
        self._slider_pending = None
        self._slider_timer = QTimer(self)
        self._slider_timer.setSingleShot(True)
        self._slider_timer.setInterval(400)
        self._slider_timer.timeout.connect(self._flush_slider)
        self.slider.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.slider.customContextMenuRequested.connect(self._menu)
        self.spin.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.spin.customContextMenuRequested.connect(self._menu)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 1, 0, 1)
        row.addWidget(self.label)
        row.addWidget(self.slider, 1)
        row.addWidget(self.spin)

    def _differs(self) -> bool:
        current = self.current_value
        saved = self.saved_value
        if current is None:
            return False
        if saved is None:
            return False
        return abs(float(current) - float(saved)) > 10 ** (-6)

    def _refresh(self):
        base = f'{self.field.label}\n{self.field.help}'
        saved = ''
        if self.saved_value is not None:
            saved = f'{float(self.saved_value):g}'
            if self.key.endswith('_pt'):
                saved += ' pt'
        elif self.saved_effective:
            saved = self.saved_effective
        tooltip = _saved_tooltip(base, saved, self._differs())
        for widget in (self.slider, self.spin):
            widget.setToolTip(tooltip)
        self.label.setToolTip(tooltip)

    def set_state(self, value: float | None, *, saved_value: float | None=None, saved_effective: str=''):
        if self._slider_pending is not None:
            self._slider_timer.stop()
            self._slider_pending = None
        fallback = float(self.field.default if self.field.default is not None else self.field.lo)
        number = fallback if value is None else float(value)
        self.current_value = number
        if saved_value is not None:
            self.saved_value = float(saved_value)
        elif self.saved_value is None:
            self.saved_value = number
        self.saved_effective = saved_effective
        self._block(True)
        self.slider.setValue(int(round(number / self.step)))
        self.spin.setValue(number)
        self._block(False)
        self._refresh()

    def set_saved(self, saved_value: float | None):
        self.saved_value = None if saved_value is None else float(saved_value)
        self._refresh()

    def _block(self, blocked: bool):
        self.slider.blockSignals(blocked)
        self.spin.blockSignals(blocked)

    def _slider_changed(self, index: int):
        value = round(index * self.step, 6)
        self._block(True)
        self.spin.setValue(value)
        self._block(False)
        self._slider_pending = value
        self._slider_timer.start()

    def _flush_slider(self):
        if self._slider_pending is None:
            return
        value = self._slider_pending
        self._slider_pending = None
        self._slider_timer.stop()
        self._commit(float(value))

    def _spin_changed(self, value: float):
        if self._slider_pending is not None:
            self._slider_timer.stop()
            self._slider_pending = None
        self._block(True)
        self.slider.setValue(int(round(float(value) / self.step)))
        self._block(False)
        self._commit(float(value))

    def _commit(self, value: float):
        value = round(float(value), 6)
        if self.current_value is not None and abs(value - self.current_value) < 10 ** (-6):
            return
        self.current_value = value
        self._refresh()
        self.changed.emit(self.key, f'{value:g}')

    def _menu(self, pos):
        if not self._differs():
            return
        menu = QMenu(self)
        saved = self.saved_value if self.saved_value is not None else self.current_value
        action = QAction(f'Revert to saved value ({float(saved):g})', menu)
        action.triggered.connect(lambda: self._commit(float(saved)))
        menu.addAction(action)
        menu.exec(self.sender().mapToGlobal(pos))

class QuickStylePanel(QWidget):
    """Compact colour/type controls driven by the live job."""
    field_changed = Signal(str, str)
    message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.session = EditorSession()
        self.colors: dict[str, ColorControl] = {}
        self.sliders: dict[str, SliderControl] = {}
        self._saved: dict[str, object] = {}
        self._saved_effective: dict[str, str] = {}
        self._baseline_ready = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        intro = QLabel('Quick style · colours with swatches, type sizes with sliders. Hover a control to see a previously saved value when it differs; right-click to revert.')
        intro.setWordWrap(True)
        layout.addWidget(intro)
        columns = QHBoxLayout()
        colour_box = QVBoxLayout()
        colour_box.addWidget(QLabel('Colour'))
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(2)
        for index, key in enumerate(COLOR_KEYS):
            control = ColorControl(key)
            control.changed.connect(self._control_changed)
            control.message.connect(self.message.emit)
            self.colors[key] = control
            grid.addWidget(control, index // 2, index % 2)
        colour_box.addLayout(grid)
        colour_box.addStretch(1)
        type_box = QVBoxLayout()
        type_box.addWidget(QLabel('Type'))
        for key in SLIDER_KEYS:
            control = SliderControl(key)
            control.changed.connect(self._control_changed)
            control.message.connect(self.message.emit)
            self.sliders[key] = control
            type_box.addWidget(control)
        type_box.addStretch(1)
        columns.addLayout(colour_box, 3)
        columns.addLayout(type_box, 2)
        layout.addLayout(columns, 1)

    def bind_session(self, session: EditorSession):
        """Share the workbench session (baseline, dirty state, undo/redo)."""
        self.session = session
        self._baseline_ready = False

    def _control_changed(self, key: str, value: str):
        if key in self.colors:
            self.session.set('quick.override.' + key, str(value))
        elif key in self.sliders:
            try:
                self.session.set('quick.slider.' + key, round(float(value), 6))
            except ValueError:
                pass
        self.field_changed.emit(key, value)

    def sync(self, job, *, capture_saved: bool=False):
        effective = effective_root(job)
        if capture_saved or not self._baseline_ready:
            self.capture_saved(job)
        for key, control in self.colors.items():
            override = str(fields.get_value(job, key) or '')
            current_effective = color_hex(effective.get(_field_var(key), ''))
            if not current_effective:
                current_effective = color_hex(override)
            saved_override = str(self.session.saved('quick.override.' + key, ''))
            saved_effective = str(self.session.saved('quick.effective.' + key, ''))
            self.session.observe('quick.override.' + key, override)
            self.session.observe('quick.effective.' + key, current_effective)
            control.set_state(override, current_effective, saved_override=saved_override, saved_effective=saved_effective)
        for key, control in self.sliders.items():
            number = _slider_number(job, key, effective)
            saved = self.session.saved('quick.slider.' + key)
            saved_effective = str(self.session.saved('quick.effective.' + key, ''))
            self.session.observe('quick.slider.' + key, number)
            self.session.observe('quick.effective.' + key, effective.get(_field_var(key), '') or f'{number:g}')
            control.set_state(number, saved_value=saved, saved_effective=saved_effective)

    def capture_saved(self, job):
        """Remember the current values as the baseline shown in comparison tooltips."""
        effective = effective_root(job)
        self._saved = {}
        self._saved_effective = {}
        baseline: dict[str, object] = {}
        for key in self.colors:
            override = str(fields.get_value(job, key) or '')
            effective_value = color_hex(effective.get(_field_var(key), '')) or override
            self._saved[key] = override
            self._saved_effective[key] = effective_value
            baseline['quick.override.' + key] = override
            baseline['quick.effective.' + key] = effective_value
        for key in self.sliders:
            number = _slider_number(job, key, effective)
            effective_value = effective.get(_field_var(key), '') or f'{number:g}'
            self._saved[key] = number
            self._saved_effective[key] = effective_value
            baseline['quick.slider.' + key] = number
            baseline['quick.effective.' + key] = effective_value
        self.session.capture_baseline(baseline, prefix='quick.')
        self._baseline_ready = True
