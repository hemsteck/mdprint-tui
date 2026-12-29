"""One-click imposition mode cards for the left-hand Imposition dock."""
from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QGridLayout, QLabel, QPushButton, QWidget

MODE_CARDS: tuple[tuple[str, str, str], ...] = (
    ('booklet', 'Booklet', 'Fold sheets into booklet signatures with automatic page ordering.'),
    ('nup', 'N-up', 'Place several logical pages on each sheet for handouts.'),
    ('zine', 'Zine', 'One-sheet folded mini zine / PocketMod layout.'),
    ('pocketfold', 'Pocketfold', 'Gate-fold leaflet with pocket flaps.'),
)


class ModeCards(QWidget):
    """Four compact cards that switch the job's imposition mode in one click."""

    mode_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('imposition_mode_cards')
        self.setAccessibleName('Imposition quick modes')
        layout = QGridLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)
        title = QLabel('Quick modes')
        title.setObjectName('mode_cards_title')
        layout.addWidget(title, 0, 0, 1, 2)
        self.buttons: dict[str, QPushButton] = {}
        for index, (mode, label, tooltip) in enumerate(MODE_CARDS):
            button = QPushButton(label, self)
            button.setObjectName(f'mode_card_{mode}')
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setAccessibleName(f'{label} mode')
            button.setToolTip(tooltip)
            button.clicked.connect(lambda _checked=False, value=mode: self.mode_requested.emit(value))
            layout.addWidget(button, 1 + index // 2, index % 2)
            self.buttons[mode] = button
        self.set_mode('')

    def set_mode(self, mode: str) -> None:
        for key, button in self.buttons.items():
            with QSignalBlocker(button):
                button.setChecked(key == mode)


__all__ = ['MODE_CARDS', 'ModeCards']
