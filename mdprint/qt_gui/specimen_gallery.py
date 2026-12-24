"""Cached specimen gallery: one large active card plus eight group mini cards."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..specimen import fixture_group_text, specimen_items
from .controllers.preview import PreviewController
from .tasks import TaskService


def default_renderer(job, style, group: str, markdown: str) -> str:
    """Render one specimen slice to HTML through the real Markdown renderer."""
    from ..geometry import resolve
    from ..mdrender import build_html

    geom = resolve(job, style)
    markup, _raw, _stats = build_html(markdown, geom, style, job, 10.0)
    return markup


class SpecimenGallery(QWidget):
    """Group mini cards backed by a cache keyed by style + only that group's settings."""

    card_rendered = Signal(str, str)          # group, cache_key
    active_group_changed = Signal(str)

    def __init__(self, parent=None, *, renderer=None, tasks: TaskService | None = None):
        super().__init__(parent)
        self.renderer = renderer or default_renderer
        self.cache: dict[str, str] = {}
        self.items = []
        self.job = None
        self.style = None
        self.active_group = "typography"
        self.rendered_text: dict[str, str] = {}
        self.render_calls: list[str] = []
        generation_holder = {}
        self.preview = PreviewController(None)
        self.tasks = tasks or TaskService(
            max_workers=2,
            on_result=lambda key, result: self._result_ready(key, result),
        )
        if tasks is not None and tasks.on_result is None:
            tasks.on_result = lambda key, result: self._result_ready(key, result)
        generation_holder["preview"] = self.preview
        self.title = QLabel("Specimen")
        self.active = QPlainTextEdit(readOnly=True)
        self.active.setAccessibleName("Active specimen preview")
        self.active.setMinimumHeight(180)
        self.cards = QListWidget()
        self.cards.setAccessibleName("Specimen group cards")
        self.cards.currentRowChanged.connect(self._select_row)
        body = QHBoxLayout()
        body.addWidget(self.active, 3)
        body.addWidget(self.cards, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.title)
        layout.addLayout(body)
        self.status = QLabel("No specimen painted yet.")

    def set_job(self, job, style):
        """Update job/style; next paint uses cache keys to dirty only affected cards."""
        self.job = job
        self.style = style
        self.items = specimen_items(job, style) if style is not None else []

    def paint(self, *, force: bool = False) -> list[str]:
        """Request every card whose cache key changed (or all when forced)."""
        if self.job is None or self.style is None:
            return []
        if not self.items:
            self.items = specimen_items(self.job, self.style)
        requested = []
        with_cards = []
        for item in self.items:
            badge = f" · {item.badge}" if item.badge else ""
            with_cards.append((item, f"{item.label}{badge}"))
            if not force and item.cache_key in self.cache:
                self.rendered_text[item.group] = self.cache[item.cache_key]
                continue
            requested.append(item.group)
            self.render_calls.append(item.group)
            generation = self.preview.schedule(item.group)
            markdown = fixture_group_text(item.group)
            self.tasks.submit(
                lambda _token, j=self.job, s=self.style, g=item.group, md=markdown,
                key=item.cache_key, gen=generation: (gen, g, key, self.renderer(j, s, g, md)),
                key=f"specimen:{item.group}",
            )
        self._fill_cards(with_cards)
        self._show_active()
        self.status.setText(f"{len(requested)} card(s) requested · {len(self.cache)} cached")
        return requested

    def _fill_cards(self, cards):
        self.cards.blockSignals(True)
        self.cards.clear()
        for item, label in cards:
            entry = QListWidgetItem(label)
            entry.setData(Qt.ItemDataRole.UserRole, item.group)
            if item.group in self.rendered_text:
                entry.setToolTip(f"cached · {item.cache_key[:10]}")
            self.cards.addItem(entry)
        self.cards.blockSignals(False)
        row = next((index for index, (item, _label) in enumerate(cards)
                    if item.group == self.active_group), 0)
        if cards:
            self.cards.setCurrentRow(row)

    def _result_ready(self, _key, result):
        if not isinstance(result, tuple) or len(result) != 4:
            return
        generation, group, cache_key, text = result
        if not self.preview.is_current(generation):
            return                               # stale render rejected
        if self.style is None or self.job is None:
            return
        current_key = next((item.cache_key for item in self.items if item.group == group), "")
        if cache_key != current_key:
            return                               # settings changed while rendering
        self.cache[cache_key] = text
        self.rendered_text[group] = text
        self.card_rendered.emit(group, cache_key)
        self._show_active()
        if self.cards.count():
            for row in range(self.cards.count()):
                entry = self.cards.item(row)
                if entry.data(Qt.ItemDataRole.UserRole) == group:
                    entry.setToolTip(f"cached · {cache_key[:10]}")
                    break
        self.status.setText(f"{len(self.cache)} cached")

    def _select_row(self, row: int):
        if row < 0 or row >= self.cards.count():
            return
        group = self.cards.item(row).data(Qt.ItemDataRole.UserRole)
        if group and group != self.active_group:
            self.active_group = group
            self.active_group_changed.emit(group)
            self._show_active()

    def _show_active(self):
        label = next((item.label for item in self.items if item.group == self.active_group),
                     self.active_group)
        self.title.setText(f"Specimen · {label}")
        self.active.setPlainText(self.rendered_text.get(self.active_group, ""))

    def wait(self, timeout: float = 3.0):
        self.tasks.wait(timeout)

    def cached_groups(self) -> list[str]:
        return [group for group in self.rendered_text]

    def close_gallery(self):
        self.tasks.cancel_all()


__all__ = ["SpecimenGallery", "default_renderer"]
