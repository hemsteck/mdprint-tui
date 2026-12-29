"""Style catalogue and font choice tools for Qt."""
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import fonts
from ..styles import load_styles
from .gallery_thumbs import style_thumbnail
from .preview import PdfPane
from .specimen_gallery import SpecimenGallery

VIBES: dict[str, tuple[str, ...]] = {
    'calm': ('minimal', 'quiet', 'clean', 'calm', 'subtle', 'soft'),
    'bold': ('bold', 'brutal', 'contrast', 'poster', 'display', 'heavy'),
    'dense': ('dense', 'compact', 'technical', 'manual', 'reference', 'grid'),
    'airy': ('airy', 'open', 'spacious', 'light', 'minimal', 'calm'),
    'editorial': ('editorial', 'magazine', 'book', 'serif', 'classic', 'journal'),
    'technical': ('technical', 'manual', 'mono', 'code', 'grid', 'reference'),
    'warm': ('warm', 'earthy', 'paper', 'vintage', 'retro', 'cream'),
    'modern': ('modern', 'sans', 'swiss', 'clean', 'minimal', 'contemporary'),
}


def style_vibes(style) -> list[str]:
    haystack = ' '.join((style.id, style.name, style.family, style.description, style.face, *style.tags)).casefold()
    return [vibe for vibe, terms in VIBES.items() if any(term in haystack for term in terms)]


class CatalogueDialog(QDialog):

    def __init__(self, parent, title, placeholder):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(540, 430)
        self.layout = QVBoxLayout(self)
        self.search = QLineEdit(placeholderText=placeholder)
        self.items = QListWidget()
        self.detail = QLabel(wordWrap=True)
        self.detail.setTextFormat(Qt.TextFormat.PlainText)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        for widget in (self.search, self.items, self.detail, self.buttons):
            self.layout.addWidget(widget)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.items.itemDoubleClicked.connect(lambda _item: self.accept())
        self.items.currentItemChanged.connect(self._selection)

    def _selection(self, *_):
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(self.items.currentItem() is not None)

    def selected(self):
        item = self.items.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def add(self, label, value):
        item = QListWidgetItem(label)
        item.setData(Qt.ItemDataRole.UserRole, value)
        self.items.addItem(item)

class StyleGallery(CatalogueDialog):
    preview_requested = Signal(object)

    def __init__(self, parent, job):
        super().__init__(parent, 'Choose a style', 'Search by name, family, or tag')
        self.resize(1040, 680)
        self.job = job
        self.proof = PdfPane()
        for widget in (self.search, self.items, self.detail, self.buttons):
            self.layout.removeWidget(widget)
        styles_page = QWidget()
        styles_layout = QVBoxLayout(styles_page)
        styles_layout.setContentsMargins(0, 0, 0, 0)
        styles_layout.addWidget(self.search)
        self.vibe = QComboBox()
        self.vibe.setAccessibleName('Style vibe filter')
        self.vibe.addItem('All vibes')
        for vibe in VIBES:
            self.vibe.addItem(vibe.capitalize())
        self.vibe.currentTextChanged.connect(self._filter)
        styles_layout.addWidget(self.vibe)
        self.items.setAccessibleName('Style gallery thumbnails')
        self.items.setViewMode(QListWidget.ViewMode.IconMode)
        self.items.setIconSize(QSize(150, 100))
        self.items.setGridSize(QSize(188, 166))
        self.items.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.items.setMovement(QListWidget.Movement.Static)
        self.items.setWordWrap(True)
        self.items.setSpacing(6)
        splitter = QSplitter()
        splitter.addWidget(self.items)
        splitter.addWidget(self.proof)
        splitter.setStretchFactor(1, 2)
        styles_layout.addWidget(splitter, 1)
        self.preview_status = QLabel('Render a sample with the current renderer.')
        self.preview_status.setWordWrap(True)
        self.automatic = QCheckBox('Automatic sample', checked=True)
        redraw = QPushButton('Render sample')
        redraw.clicked.connect(self.request_preview)
        actions = QHBoxLayout()
        for widget in (self.automatic, redraw, self.preview_status):
            actions.addWidget(widget)
        styles_layout.addLayout(actions)
        styles_layout.addWidget(self.detail)
        styles_layout.addWidget(self.buttons)
        self.tabs = QTabWidget()
        self.tabs.addTab(styles_page, 'Styles')
        self.specimens = SpecimenGallery(self)
        self.tabs.addTab(self.specimens, 'Specimens')
        self.layout.addWidget(self.tabs, 1)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.timer = QTimer(self, singleShot=True, interval=300)
        self.timer.timeout.connect(self.request_preview)
        self.automatic.toggled.connect(self._selection)
        self.styles = load_styles(job.css.style_dir or None)
        self.thumbnails = {style.id: QIcon(style_thumbnail(style)) for style in self.styles}
        self.search.textChanged.connect(self._filter)
        self._filter('')

    def _tab_changed(self, index):
        if index == 1:
            style = self.selected() or (self.styles[0] if self.styles else None)
            self.specimens.set_job(self.job, style)
            self.specimens.paint()

    def _filter(self, value=''):
        value = str(value or '')
        vibe = self.vibe.currentText().casefold()
        self.items.clear()
        for style in self.styles:
            vibes = style_vibes(style)
            if vibe != 'all vibes' and vibe not in vibes:
                continue
            searchable = ' '.join((style.id, style.name, style.family, style.description, style.face, *style.tags, *vibes)).casefold()
            if all((word in searchable for word in value.casefold().split())):
                self.add(f'{style.name} · {style.family}', style)
                item = self.items.item(self.items.count() - 1)
                item.setIcon(self.thumbnails.get(style.id, QIcon()))
                item.setToolTip(f'{style.description}\nTags: {", ".join(style.tags) or "none"}\nVibe: {", ".join(vibes) or "neutral"}')
        self.items.setCurrentRow(0)
        self._selection()

    def _selection(self, *_):
        super()._selection()
        style = self.selected()
        self.detail.setText(f'{style.description}\n{style.face} · {style.default_columns} columns · tags: {", ".join(style.tags) or "none"}' if style else '')
        if hasattr(self, 'specimens'):
            self.specimens.set_job(self.job, style)
        self.timer.stop()
        self.proof.open(None)
        if style and self.automatic.isChecked():
            self.preview_status.setText(f'Preparing {style.name}…')
            self.timer.start()
        else:
            self.preview_status.setText('Render a sample with the current renderer.')

    def request_preview(self):
        self.timer.stop()
        style = self.selected()
        if style:
            self.preview_status.setText(f'Rendering {style.name}…')
            self.preview_requested.emit(style)

    def show_sample(self, style_id, path, error):
        selected = self.selected()
        if selected and selected.id == style_id:
            self.proof.open(path)
            self.preview_status.setText(error or f'{selected.name} · reader sample')

class FontBrowser(CatalogueDialog):

    def __init__(self, parent, job):
        super().__init__(parent, 'Choose a font', 'Search installed and local font families')
        self.families = fonts.installed() + fonts.folder_families(job.css.font_dir or None)
        self.role = QComboBox()
        for label, key in (('Body', 'content.body_font'), ('Headings', 'content.heading_font'), ('Code', 'content.mono_font')):
            self.role.addItem(label, key)
        self.only_favourites = QCheckBox('Favourites')
        self.favourite = QPushButton('Toggle favourite')
        controls = QHBoxLayout()
        for widget in (self.role, self.only_favourites, self.favourite):
            controls.addWidget(widget)
        self.layout.insertLayout(1, controls)
        self.search.textChanged.connect(self._filter)
        self.only_favourites.toggled.connect(self._filter)
        self.favourite.clicked.connect(self._toggle)
        self._filter()

    def _filter(self, *_):
        previous = self.selected()
        starred = {name.casefold() for name in fonts.favourite_names()}
        self.items.clear()
        for family in fonts.search(self.search.text(), families=self.families, favourites_only=self.only_favourites.isChecked()):
            star = '★ ' if family.name.casefold() in starred else ''
            self.add(f'{star}{family.name} · {family.source}', family)
            if family == previous:
                self.items.setCurrentRow(self.items.count() - 1)
        if self.items.currentRow() < 0:
            self.items.setCurrentRow(0)
        self._selection()

    def _toggle(self):
        selected = self.selected()
        if selected:
            fonts.toggle_favourite(selected.name)
            self._filter()

    def _selection(self, *_):
        super()._selection()
        family = self.selected()
        self.favourite.setEnabled(family is not None)
        if family:
            self.detail.setFont(QFont(family.name, 14))
            label = 'Qt sample' if family.source == 'installed' else 'Local font · check the rendered proof'
            self.detail.setText(f'{label}\nAa Bb 0123456789')
        else:
            self.detail.clear()
