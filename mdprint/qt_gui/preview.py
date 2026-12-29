"""PDF navigation and the sheet map for the Qt workbench."""
from pathlib import Path

from PySide6.QtCore import (
    QBuffer,
    QByteArray,
    QIODevice,
    QModelIndex,
    QPointF,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtPdf import QPdfBookmarkModel, QPdfDocument, QPdfSearchModel
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QMenu,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QToolButton,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from ..svgexport import sheet_svg


class PdfPane(QWidget):
    """A PDF viewer that preserves view position during an in-place refresh."""

    def __init__(self):
        super().__init__()
        self.path = None
        self.buffer = None
        self.doc = QPdfDocument(self)
        self.view = QPdfView()
        self.view.setDocument(self.doc)
        self.view.setPageMode(QPdfView.PageMode.SinglePage)
        self.view.setZoomMode(QPdfView.ZoomMode.FitInView)
        self.nav = self.view.pageNavigator()
        self.search = QPdfSearchModel(self)
        self.search.setDocument(self.doc)
        self.view.setSearchModel(self.search)
        self.search_entry = QLineEdit(placeholderText='Find in PDF')
        self.search_entry.setAccessibleName('Find in PDF')
        self.search_entry.setClearButtonEnabled(True)
        self.search_entry.textChanged.connect(self.search.setSearchString)
        self.search_entry.returnPressed.connect(self.next_match)
        self.bookmarks = QPdfBookmarkModel(self)
        self.bookmarks.setDocument(self.doc)
        outline = QTreeView(headerHidden=True)
        outline.setModel(self.bookmarks)
        outline.clicked.connect(self.open_bookmark)
        thumbs = QListView()
        thumbs.setModel(self.doc.pageModel())
        thumbs.setIconSize(QSize(100, 120))
        thumbs.clicked.connect(lambda index: self.jump(index.row()))
        results = QListView()
        results.setModel(self.search)
        results.clicked.connect(lambda index: self.open_match(index.row()))
        self.sidebar = QTabWidget()
        self.issue = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.issue.setAccessibleName('Highlighted image on the proof sheet')
        self.issue_face = None
        self.issue_sidebar_open = False
        self.sidebar.setMinimumWidth(140)
        for widget, title in ((thumbs, 'Pages'), (outline, 'Outline'), (results, 'Matches')):
            self.sidebar.addTab(widget, title)
        self.sidebar.hide()
        split = self.split = QSplitter()
        split.addWidget(self.sidebar)
        split.addWidget(self.view)
        split.setStretchFactor(1, 1)
        self.sidebar.tabBar().setExpanding(False)
        self.page = QSpinBox(minimum=1, maximum=1)
        self.page.setAccessibleName('Page number')
        self.page.valueChanged.connect(lambda value: self.jump(value - 1))
        self.total = QLabel('/ 0')
        self.nav.currentPageChanged.connect(self._page_changed)
        zoom = self.zoom = QComboBox()
        zoom.setAccessibleName('PDF zoom')
        zoom.addItems(['Fit page', 'Fit width', '100%', '150%', '200%'])
        zoom.currentIndexChanged.connect(self.set_zoom)
        browse = self.browse = QToolButton()
        browse.setText('Pages')
        browse.setCheckable(True)
        browse.toggled.connect(self.sidebar.setVisible)
        go = QToolButton()
        go.setText('Find next')
        go.clicked.connect(self.next_match)
        continuous = QCheckBox('Continuous')
        continuous.toggled.connect(self._set_continuous)
        self.bar = QHBoxLayout()
        for control in (browse, self.page, self.total, zoom, continuous, self.search_entry, go):
            self.bar.addWidget(control)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(self.bar)
        self.status = QLabel('Build or open a document to see a PDF.')
        layout.addWidget(self.status)
        layout.addWidget(split, 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        direction = Qt.Orientation.Vertical if self.width() < 580 else Qt.Orientation.Horizontal
        if self.split.orientation() != direction:
            self.split.setOrientation(direction)
            self.split.setSizes([150, 500] if direction == Qt.Orientation.Vertical else [195, 500])

    def add_action(self, label, callback):
        button = QToolButton()
        button.setText(label)
        button.clicked.connect(callback)
        self.bar.addWidget(button)

    def set_bar_visible(self, visible: bool):
        """Hide the per-pane toolbar when a shared PreviewPane toolbar drives it."""
        for index in range(self.bar.count()):
            widget = self.bar.itemAt(index).widget()
            if widget is not None:
                widget.setVisible(visible)

    def _set_continuous(self, enabled):
        mode = QPdfView.PageMode.MultiPage if enabled else QPdfView.PageMode.SinglePage
        self.view.setPageMode(mode)

    def set_zoom(self, index):
        modes = (QPdfView.ZoomMode.FitInView, QPdfView.ZoomMode.FitToWidth)
        if index < len(modes):
            self.view.setZoomMode(modes[index])
        else:
            self.view.setZoomMode(QPdfView.ZoomMode.Custom)
            self.view.setZoomFactor((1.0, 1.5, 2.0)[index - len(modes)])

    def set_actual_size(self):
        """Zoom so one PDF point equals one physical pixel (1:1 screen size)."""
        self.view.setZoomMode(QPdfView.ZoomMode.Custom)
        self.view.setZoomFactor(max(1.0, self.logicalDpiY() / 72.0))
        blocked = self.zoom.blockSignals(True)
        self.zoom.setCurrentIndex(2)
        self.zoom.blockSignals(blocked)

    def _page_changed(self, page):
        blocked = self.page.blockSignals(True)
        self.page.setValue(page + 1)
        self.page.blockSignals(blocked)
        if self.issue_face is not None and page != self.issue_face:
            self.clear_issue()

    def show_issue(self, page, region, text):
        size = self.doc.pagePointSize(page)
        if size.isEmpty():
            return
        size = size.toSize().scaled(220, 280, Qt.AspectRatioMode.KeepAspectRatio)
        thumbnail = self.doc.render(page, size)
        if thumbnail.isNull():
            return
        x, y, w, h = region
        bounds = QRectF(x * size.width(), y * size.height(), w * size.width(), h * size.height())
        painter = QPainter(thumbnail)
        painter.setBrush(QColor(246, 145, 44, 80))
        painter.setPen(QPen(QColor('#9a4900'), 2))
        painter.drawRect(bounds)
        painter.end()
        self.issue.setPixmap(QPixmap.fromImage(thumbnail))
        self.issue.setToolTip(text)
        self.issue_face = page
        if self.sidebar.indexOf(self.issue) < 0:
            self.issue_sidebar_open = self.browse.isChecked()
            self.sidebar.addTab(self.issue, 'Image')
        self.sidebar.setCurrentWidget(self.issue)
        self.browse.setChecked(True)

    def clear_issue(self):
        index = self.sidebar.indexOf(self.issue)
        if index < 0:
            return
        self.issue_face = None
        self.issue.clear()
        self.sidebar.removeTab(index)
        self.browse.setChecked(self.issue_sidebar_open)

    def open(self, path, *, keep_position=True):
        target = Path(path) if path else None
        if target == self.path:
            return
        self.clear_issue()
        page = self.nav.currentPage() if keep_position else 0
        self.doc.close()
        if self.buffer is not None:
            self.buffer.close()
            self.buffer.deleteLater()
            self.buffer = None
        self.path = None
        if target:
            try:
                data = target.read_bytes()
            except OSError as error:
                self.status.setText(f'Could not open {target.name} · {error}')
            else:
                buffer = QBuffer(self)
                buffer.setData(QByteArray(data))
                buffer.open(QIODevice.OpenModeFlag.ReadOnly)
                error = self.doc.load(buffer)
                if error in (None, QPdfDocument.Error.None_):
                    self.path = target
                    self.buffer = buffer
                else:
                    buffer.deleteLater()
                    self.status.setText(f'Could not open {target.name} · {error.name}')
        else:
            self.status.setText('Reading pages are unavailable for this output.')
        self.status.setVisible(self.path is None)
        count = self.doc.pageCount()
        blocked = self.page.blockSignals(True)
        self.page.setMaximum(max(1, count))
        self.page.setEnabled(bool(count))
        self.page.blockSignals(blocked)
        self.total.setText(f'/ {count}')
        self.view.setEnabled(bool(count))
        self.jump(page)

    def jump(self, page, location=None):
        if self.doc.pageCount():
            self.nav.jump(max(0, min(page, self.doc.pageCount() - 1)), location or QPointF(), self.view.zoomFactor())
            self._page_changed(self.nav.currentPage())

    def open_bookmark(self, index):
        role = QPdfBookmarkModel.Role
        self.jump(index.data(role.Page), index.data(role.Location))

    def open_match(self, row):
        link = self.search.resultAtIndex(row)
        self.view.setCurrentSearchResultIndex(row)
        self.jump(link.page(), link.location())

    def next_match(self):
        count = self.search.rowCount(QModelIndex())
        if count:
            self.open_match((self.view.currentSearchResultIndex() + 1) % count)

class PreviewPane(QWidget):
    """One preview surface: tabs plus a shared navigation/zoom toolbar.

    Existing code adds tabs and selects widgets through the QTabWidget subset
    (``addTab``/``indexOf``/``tabText``/``currentWidget``/``setCurrentWidget``),
    so the facade stays source-compatible while the PDF panes share one toolbar
    instead of each carrying a duplicate set of controls.
    """

    def __init__(self):
        super().__init__()
        self.tabs = QTabWidget()
        self._panes: list[PdfPane] = []
        self._actions = QHBoxLayout()
        self._syncing = False
        bar = QHBoxLayout()
        bar.setContentsMargins(4, 2, 4, 2)
        self.previous = QToolButton()
        self.previous.setText('◀')
        self.previous.setToolTip('Previous page')
        self.previous.setAccessibleName('Previous page')
        self.previous.clicked.connect(lambda: self._step(-1))
        self.following = QToolButton()
        self.following.setText('▶')
        self.following.setToolTip('Next page')
        self.following.setAccessibleName('Next page')
        self.following.clicked.connect(lambda: self._step(1))
        self.page = QSpinBox(minimum=1, maximum=1)
        self.page.setAccessibleName('Preview page number')
        self.page.valueChanged.connect(self._page_edited)
        self.total = QLabel('/ 0')
        self.zoom = QComboBox()
        self.zoom.addItems(['Fit page', 'Fit width', '100%', '150%', '200%'])
        self.zoom.setAccessibleName('Preview zoom')
        self.zoom.currentIndexChanged.connect(self._zoom_changed)
        self.actual = QToolButton()
        self.actual.setText('Actual size')
        self.actual.clicked.connect(lambda: self._active() and self._active().set_actual_size())
        self.find = QToolButton()
        self.find.setText('Find')
        self.find.setAccessibleName('Find in preview')
        self.find.clicked.connect(self.focus_search)
        for widget in (self.previous, self.page, self.total, self.following, self.zoom, self.actual, self.find):
            bar.addWidget(widget)
        self.inspect = QToolButton()
        self.inspect.setText('Inspect')
        self.inspect.setAccessibleName('Inspect preview')
        self.inspect.setToolTip('Advanced inspection: Reader & sheet, Live type, Before / after')
        self.inspect.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.inspect_menu = QMenu(self.inspect)
        self.inspect.setMenu(self.inspect_menu)
        self._inspect_entries = []
        bar.addWidget(self.inspect)
        bar.addLayout(self._actions)
        bar.addStretch(1)
        self.title = QLabel('')
        bar.addWidget(self.title)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addLayout(bar)
        layout.addWidget(self.tabs, 1)
        self.tabs.currentChanged.connect(self._sync_from_active)
        self._sync_from_active()

    def addTab(self, widget, label):
        index = self.tabs.addTab(widget, label)
        if isinstance(widget, PdfPane):
            widget.set_bar_visible(False)
            self._register(widget)
        elif isinstance(widget, ProofPair):
            self._register(widget.reader)
            self._register(widget.sheet)
        return index

    def add_action(self, label, callback):
        button = QToolButton()
        button.setText(label)
        button.setAccessibleName(label)
        button.clicked.connect(callback)
        self._actions.addWidget(button)

    def add_inspect(self, label, widget):
        """Add a secondary inspection surface behind the compact Inspect menu."""
        action = self.inspect_menu.addAction(label)
        action.triggered.connect(lambda _checked=False, target=widget: self.setCurrentWidget(target))
        self._inspect_entries.append((label, widget, action))
        return action

    def inspect_labels(self):
        return [label for label, _widget, _action in self._inspect_entries]

    def hide_tab(self, index):
        self.tabs.setTabVisible(index, False)

    def indexOf(self, widget):
        return self.tabs.indexOf(widget)

    def setCurrentWidget(self, widget):
        self.tabs.setCurrentWidget(widget)

    def currentWidget(self):
        return self.tabs.currentWidget()

    def tabText(self, index):
        return self.tabs.tabText(index)

    def setTabText(self, index, text):
        self.tabs.setTabText(index, text)

    def isTabVisible(self, index):
        return self.tabs.isTabVisible(index)

    def setTabVisible(self, index, visible):
        self.tabs.setTabVisible(index, visible)

    def setTabEnabled(self, index, enabled):
        self.tabs.setTabEnabled(index, enabled)

    def count(self):
        return self.tabs.count()

    def widget(self, index):
        return self.tabs.widget(index)

    def setCurrentIndex(self, index):
        self.tabs.setCurrentIndex(index)

    def currentIndex(self):
        return self.tabs.currentIndex()

    def focus_search(self):
        pane = self._active()
        if pane is not None:
            pane.search_entry.setFocus()
            pane.search_entry.selectAll()

    def _register(self, pane: PdfPane):
        if pane in self._panes:
            return
        self._panes.append(pane)
        pane.page.valueChanged.connect(lambda _value, p=pane: self._pane_changed(p))
        pane.nav.currentPageChanged.connect(lambda _page, p=pane: self._pane_changed(p))
        pane.doc.pageCountChanged.connect(lambda _count, p=pane: self._pane_changed(p))
        pane.zoom.currentIndexChanged.connect(lambda _index, p=pane: self._pane_changed(p))

    def _active(self) -> PdfPane | None:
        widget = self.tabs.currentWidget()
        if isinstance(widget, PdfPane):
            return widget
        if isinstance(widget, ProofPair):
            return widget.reader
        return None

    def _pane_changed(self, pane: PdfPane):
        if pane is self._active():
            self._sync_from_active()

    def _step(self, delta: int):
        pane = self._active()
        if pane is not None and pane.doc.pageCount():
            pane.jump(pane.nav.currentPage() + delta)

    def _page_edited(self, value: int):
        if self._syncing:
            return
        pane = self._active()
        if pane is not None and pane.doc.pageCount():
            pane.jump(value - 1)

    def _zoom_changed(self, index: int):
        if self._syncing:
            return
        pane = self._active()
        if pane is not None and index >= 0:
            pane.zoom.setCurrentIndex(index)

    def _sync_from_active(self, *_args):
        pane = self._active()
        self._syncing = True
        try:
            count = pane.doc.pageCount() if pane is not None else 0
            self.page.setMaximum(max(1, count))
            self.page.setEnabled(bool(count))
            self.page.setValue(pane.nav.currentPage() + 1 if count else 1)
            self.total.setText(f'/ {count}')
            if pane is not None:
                self.zoom.setCurrentIndex(pane.zoom.currentIndex())
            for widget in (self.previous, self.following, self.zoom, self.actual, self.find):
                widget.setEnabled(bool(count))
            self.title.setText(self.tabs.tabText(self.tabs.currentIndex()))
        finally:
            self._syncing = False

class ProofPair(QSplitter):
    """Keep reading and imposed views on the same snapshot."""

    def __init__(self):
        super().__init__()
        self.reader, self.sheet = (PdfPane(), PdfPane())
        self.plan = None
        for title, pane in (('Reading PDF', self.reader), ('Imposed sheet PDF', self.sheet)):
            panel = QWidget()
            layout = QVBoxLayout(panel)
            layout.addWidget(QLabel(title))
            layout.addWidget(pane, 1)
            self.addWidget(panel)
        self.reader.add_action('Find on sheet', self.find_on_sheet)
        self.setSizes([500, 500])

    def open(self, sheet, reader, *, keep_position):
        self.reader.open(reader, keep_position=keep_position)
        self.sheet.open(sheet, keep_position=keep_position)

    def find_on_sheet(self):
        if self.plan:
            faces = self.plan.faces_by_page.get(self.reader.nav.currentPage() + 1, ())
            if faces:
                self.sheet.jump(faces[0])

class SheetDiagram(QWidget):
    """Draw the same scaled faces, cuts and folds as the sheet SVG export."""

    def __init__(self):
        super().__init__()
        self.renderer = QSvgRenderer(self)
        self.renderer.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
        self.setMinimumHeight(190)
        self.setAccessibleName('Scaled front and back sheet diagram')

    def load(self, svg):
        if svg:
            self.renderer.load(QByteArray(svg.encode('utf-8')))
        self.setVisible(bool(svg))
        self.update()

    def paintEvent(self, _event):
        if self.renderer.isValid():
            painter = QPainter(self)
            self.renderer.render(painter, QRectF(self.rect().adjusted(6, 6, -6, -6)))
            painter.end()

class SheetMap(QWidget):
    """Navigate the shared imposition plan one face at a time."""
    reader_requested = Signal(int)
    sheet_requested = Signal(int)
    assembly_requested = Signal()

    def __init__(self):
        super().__init__()
        self.faces = []
        self.reader_available = False
        self.plan = self.diagram_plan = self.job = None
        self.sheets_for_faces = []
        self.diagram = SheetDiagram()
        self.type_guides = QCheckBox('Show type area')
        self.type_guides.toggled.connect(self._update_diagram)
        self.face = QComboBox()
        self.face.setAccessibleName('Sheet face')
        self.face.setEnabled(False)
        self.face.currentIndexChanged.connect(self.show_face)
        self.open_face = QPushButton('Open sheet PDF')
        self.open_face.setEnabled(False)
        self.open_face.clicked.connect(lambda: self.sheet_requested.emit(self.face.currentIndex()))
        self.assembly = QPushButton('Assembly steps')
        self.assembly.setEnabled(False)
        self.assembly.clicked.connect(self.assembly_requested)
        toolbar = QHBoxLayout()
        toolbar.addWidget(self.face, 1)
        toolbar.addWidget(self.open_face)
        toolbar.addWidget(self.assembly)
        toolbar.addWidget(self.type_guides)
        self.note = QLabel('Add Markdown to see the sheet plan.')
        self.note.setWordWrap(True)
        self.cells = QGridLayout()
        layout = QVBoxLayout(self)
        layout.addLayout(toolbar)
        layout.addWidget(self.note)
        layout.addWidget(self.diagram, 1)
        layout.addLayout(self.cells)
        self.set_plan(None)

    def set_plan(self, plan, exact=False, reader=False, flip='', *, job=None, provisional=None):
        same = self.plan is plan and self.reader_available == (reader and exact)
        self.diagram_plan = plan or provisional
        self.job = job
        self.type_guides.setEnabled(self.diagram_plan is not None)
        if same:
            self._update_diagram()
            return
        self.plan = plan
        previous = self.face.currentIndex()
        self.face.blockSignals(True)
        self.face.clear()
        self.faces = []
        self.sheets_for_faces = []
        self.reader_available = reader and exact
        self.open_face.setEnabled(bool(exact and plan))
        self.assembly.setEnabled(bool(exact and plan and (plan.fold_lines or plan.cut_lines)))
        if plan:
            for index, sheet in enumerate(plan.sheets, 1):
                for side, face in enumerate(sheet.faces):
                    suffix = (' · Front' if side == 0 else ' · Back') if plan.geom.duplex else ''
                    group = f'Signature {sheet.signature} · ' if plan.signature_pages else ''
                    self.face.addItem(f'{group}Sheet {index}{suffix}')
                    self.faces.append(face)
                    self.sheets_for_faces.append(index - 1)
        self.face.setEnabled(bool(self.faces))
        self.face.setCurrentIndex(max(0, min(len(self.faces) - 1, previous)))
        self.face.blockSignals(False)
        if plan and exact:
            edge = f' Flip on the {flip} edge.' if plan.geom.duplex else ''
            link = ' Select a numbered cell to open its reading page.' if reader else ''
            legend = ' Red lines mark cuts. Grey lines mark folds.' if plan.cut_lines and plan.fold_lines else ''
            self.note.setText(f'{plan.sheet_count} sheets · {plan.blank_slots} blank slots.{edge}{link}{legend}')
        else:
            self.note.setText('Estimated placement · build to verify the page order.' if plan else 'Add Markdown to see the sheet plan.')
        self.show_face(self.face.currentIndex())

    def _update_diagram(self):
        if self.diagram_plan is None or self.job is None:
            self.diagram.load('')
            return
        index = self.face.currentIndex()
        sheet = self.sheets_for_faces[index] if index >= 0 else 0
        self.diagram.load(sheet_svg(self.diagram_plan, self.job, sheet_index=sheet, show_type_area=self.type_guides.isChecked(), show_numbers=bool(self.plan)))

    def show_face(self, index):
        self._update_diagram()
        while (item := self.cells.takeAt(0)):
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        if not 0 <= index < len(self.faces):
            return
        for row, cells in enumerate(self.faces[index]):
            self.cells.setRowStretch(row, 1)
            for column, page in enumerate(cells):
                self.cells.setColumnStretch(column, 1)
                button = QPushButton(f'Page {page}' if page else 'Blank')
                button.setEnabled(bool(page and self.reader_available))
                if page:
                    button.clicked.connect(lambda _checked=False, p=page: self.reader_requested.emit(p - 1))
                self.cells.addWidget(button, row, column, Qt.AlignmentFlag.AlignCenter)
