"""Persistent Style gallery bottom dock beside the Styling workbench."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..styles import load_styles
from .gallery_thumbs import style_thumbnail
from .style_tools import VIBES, style_vibes


class StyleGalleryPanel(QWidget):
    """Thumbnail grid with search, vibe filter and apply action."""

    style_chosen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('style_gallery_panel')
        self.setAccessibleName('Style gallery')
        self.job = None
        self.styles = []
        self._thumbs: dict[str, QIcon] = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(2, 2, 2, 2)
        root.setSpacing(2)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Search styles, tags or vibe…')
        self.search.setAccessibleName('Find a style in gallery')
        self.search.setClearButtonEnabled(True)
        row.addWidget(self.search, 1)
        self.vibe = QComboBox()
        self.vibe.setAccessibleName('Gallery vibe filter')
        self.vibe.addItem('All vibes')
        for vibe in VIBES:
            self.vibe.addItem(vibe.capitalize())
        row.addWidget(self.vibe)
        root.addLayout(row)
        self.items = QListWidget()
        self.items.setAccessibleName('Style gallery thumbnails')
        self.items.setViewMode(QListWidget.ViewMode.IconMode)
        self.items.setIconSize(QSize(120, 82))
        self.items.setGridSize(QSize(142, 132))
        self.items.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.items.setMovement(QListWidget.Movement.Static)
        self.items.setWordWrap(True)
        self.items.setSpacing(3)
        root.addWidget(self.items, 1)
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        self.detail = QLabel('Pick a style to apply.')
        self.detail.setWordWrap(True)
        self.apply_button = QPushButton('Apply style')
        self.apply_button.setObjectName('primary')
        self.apply_button.setAccessibleName('Apply gallery style')
        self.apply_button.setEnabled(False)
        footer.addWidget(self.detail, 1)
        footer.addWidget(self.apply_button)
        root.addLayout(footer)
        self.search.textChanged.connect(lambda _text: self.filter())
        self.vibe.currentTextChanged.connect(lambda _text: self.filter())
        self.items.currentItemChanged.connect(self._selection_changed)
        self.items.itemDoubleClicked.connect(lambda _item: self.apply_selected())
        self.apply_button.clicked.connect(self.apply_selected)
        self.refresh_styles()

    def set_job(self, job) -> None:
        folder = (job.css.style_dir or None) if job is not None else None
        self.job = job
        self.refresh_styles(folder)

    def refresh_styles(self, folder=None) -> None:
        if folder is None and self.job is not None:
            folder = self.job.css.style_dir or None
        try:
            self.styles = load_styles(folder)
        except (OSError, ValueError, KeyError):
            self.styles = []
        self._thumbs = {style.id: QIcon(style_thumbnail(style)) for style in self.styles}
        self.filter()

    def filter(self) -> list:
        needle = self.search.text().strip().casefold().split()
        vibe = self.vibe.currentText().casefold()
        selected = self.selected_id()
        self.items.clear()
        for style in self.styles:
            vibes = style_vibes(style)
            if vibe != 'all vibes' and vibe not in vibes:
                continue
            haystack = ' '.join((style.id, style.name, style.family, style.description, style.face, *style.tags, *vibes)).casefold()
            if not all(word in haystack for word in needle):
                continue
            item = QListWidgetItem(self._thumbs.get(style.id, QIcon()), f'{style.name}\n{style.family}')
            item.setData(Qt.ItemDataRole.UserRole, style.id)
            item.setToolTip(f'{style.description}\nTags: {", ".join(style.tags) or "none"}\nVibe: {", ".join(vibes) or "neutral"}')
            self.items.addItem(item)
            if style.id == selected:
                self.items.setCurrentItem(item)
        if self.items.currentItem() is None and self.items.count():
            self.items.setCurrentRow(0)
        self._selection_changed(self.items.currentItem(), None)
        return self.styles

    def selected_id(self) -> str:
        item = self.items.currentItem()
        return str(item.data(Qt.ItemDataRole.UserRole) or '') if item is not None else ''

    def selected_style(self):
        style_id = self.selected_id()
        return next((style for style in self.styles if style.id == style_id), None)

    def _selection_changed(self, current, _previous) -> None:
        style = self.selected_style()
        self.apply_button.setEnabled(style is not None)
        if style is None:
            self.detail.setText('No style matches the filter.' if self.styles else 'Style catalogue unavailable.')
            return
        vibes = ', '.join(style_vibes(style)) or 'neutral'
        self.detail.setText(f'{style.description} · tags: {", ".join(style.tags) or "none"} · vibe: {vibes}')

    def apply_selected(self) -> str:
        style = self.selected_style()
        if style is None:
            return ''
        self.style_chosen.emit(style.id)
        self.detail.setText(f'Applied {style.name}.')
        return style.id


class GalleryDockMixin:
    """Wire the persistent Style gallery dock into the bottom dock group."""

    def _init_gallery_dock(self):
        self.gallery_panel = StyleGalleryPanel(self)
        self.gallery_panel.set_job(self.job)
        self.gallery_panel.style_chosen.connect(self._apply_gallery_style)
        box = QDockWidget('Style gallery', self)
        box.setObjectName('gallery_dock')
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable | QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        box.setWidget(self.gallery_panel)
        self.gallery_dock = box
        self.gallery_dock_panel = self.gallery_panel
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, box)
        if hasattr(self, 'style_dock'):
            self.tabifyDockWidget(self.style_dock, box)
            self.style_dock.raise_()
        if hasattr(self, 'workspace_docks'):
            self.workspace_docks['gallery'] = box
        from PySide6.QtGui import QAction
        action = QAction('Style gallery', self)
        action.setCheckable(True)
        action.setChecked(True)
        self.show_gallery = action
        action.toggled.connect(box.setVisible)
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace('&', '').lower() == 'view':
                menu.addAction(action)
                break
        if hasattr(self, 'style_dock'):
            self.style_dock.gallery_requested.connect(self._show_gallery)
            self.style_dock.modules_requested.connect(self._show_modules_dock)

    def _show_gallery(self):
        self.gallery_dock.show()
        self.gallery_dock.raise_()
        self.show_gallery.blockSignals(True)
        self.show_gallery.setChecked(True)
        self.show_gallery.blockSignals(False)

    def _show_modules_dock(self):
        if hasattr(self, '_reveal_contextual'):
            self._reveal_contextual('modules')
            return
        dock = getattr(self, 'modules_dock', None)
        if dock is not None:
            dock.show()
            dock.raise_()

    def _apply_gallery_style(self, style_id: str):
        if 'css.style_id' in self.settings.rows:
            self.settings._edit('css.style_id', style_id)
            self._report(f'Applied style {style_id}')


__all__ = ['GalleryDockMixin', 'StyleGalleryPanel']
