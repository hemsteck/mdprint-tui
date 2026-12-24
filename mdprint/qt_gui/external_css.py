"""Live external CSS watching: 250 ms debounce, TaskService reads and a status strip."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)

from ..css_sourcemap import mtime_label, read_external
from .tasks import TaskService


class ExternalCssWatcher(QObject):
    """Watch one CSS file; debounce saves and read through TaskService with stale rejection."""

    loaded = Signal(str, object)
    failed = Signal(str)
    status_changed = Signal(object)
    open_requested = Signal(str)

    def __init__(self, path: str = "", *, parent=None, tasks: TaskService | None = None,
                 notifications=None, debounce_ms: int = 250):
        super().__init__(parent)
        self.debounce_ms = int(debounce_ms)
        self.notifications = notifications
        self.tasks = tasks or TaskService(
            max_workers=1,
            on_result=lambda _key, result: self._result_ready(result),
        )
        if tasks is not None and tasks.on_result is None:
            tasks.on_result = lambda _key, result: self._result_ready(result)
        self.path = str(path or "")
        self.auto_reload = True
        self.rebuild_draft = False
        self._watcher = QFileSystemWatcher(self)
        self._watcher.fileChanged.connect(self._file_changed)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._start_read)
        self._request_generation = 0
        self._applied_generation = 0
        self.status: dict = {"path": "", "basename": "", "mtime": "", "bytes": 0,
                             "missing": True, "message": ""}
        self.last_text = ""
        if self.path:
            self.set_path(self.path)

    def set_path(self, path: str):
        self.path = str(path or "")
        if self._watcher.files():
            self._watcher.removePaths(self._watcher.files())
        if self.path:
            p = Path(self.path).expanduser()
            existing = str(p) if p.is_file() else str(p.parent)
            if existing and Path(existing).exists():
                self._watcher.addPath(existing)
            if p.is_file():
                self._watcher.addPath(str(p))
        self.status = {"path": self.path, "basename": Path(self.path).name,
                       "mtime": "", "bytes": 0, "missing": not bool(self.path), "message": ""}
        self.status_changed.emit(dict(self.status))

    @property
    def watching(self) -> bool:
        return bool(self.path) and bool(self.auto_reload)

    def _file_changed(self, _path: str):
        if not self.auto_reload:
            return
        self._timer.start(self.debounce_ms)

    def notify_changed(self):
        """Test/UI hook: behave as if the editor saved the file."""
        if self.auto_reload:
            self._timer.start(self.debounce_ms)

    def _start_read(self):
        self._request_generation += 1
        generation = self._request_generation
        self.tasks.submit(lambda _token: (generation, read_external(self.path)),
                          key="external-css")

    def _result_ready(self, result):
        if not isinstance(result, tuple) or len(result) != 2:
            return
        generation, payload = result
        if generation < self._request_generation:
            return                                   # stale re-read rejected
        text, status = payload
        self.status = dict(status)
        self.status_changed.emit(dict(status))
        if status.get("missing"):
            message = status.get("message") or f"CSS file not found: {self.path}"
            self.failed.emit(message)
            if self.notifications is not None:
                self.notifications.notify("error", "external-css", message)
            return
        self._applied_generation = generation
        if text != self.last_text:
            self.last_text = text
            self.loaded.emit(text, dict(status))
            if self.rebuild_draft:
                self.status["rebuild_requested"] = True

    def read_now(self):
        """Immediate read (Open/Reload button); still goes through TaskService."""
        self._timer.stop()
        self._start_read()

    def wait(self, timeout: float = 3.0):
        self.tasks.wait(timeout)


class ExternalCssBar(QWidget):
    """Status strip: basename, mtime, bytes, watching, auto-reload/reload-draft, Open file."""

    reload_requested = Signal()
    open_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.name = QLabel("No external CSS file")
        self.status = QLabel("")
        self.auto_reload = QCheckBox("Auto-reload on save", checked=True)
        self.rebuild_draft = QCheckBox("Rebuild draft preview on reload")
        self.reload = QPushButton("Reload external CSS")
        self.open = QPushButton("Open file")
        self.reload.clicked.connect(self.reload_requested.emit)
        self.open.clicked.connect(self._open)
        self._path = ""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.name)
        layout.addWidget(self.status, 1)
        layout.addWidget(self.auto_reload)
        layout.addWidget(self.rebuild_draft)
        layout.addWidget(self.reload)
        layout.addWidget(self.open)

    def _open(self):
        if self._path:
            self.open_requested.emit(self._path)

    def set_path(self, path: str):
        self._path = str(path or "")
        self.name.setText(Path(self._path).name if self._path else "No external CSS file")
        self.setEnabled(bool(self._path))

    def update_status(self, status: dict, *, watching: bool = False):
        status = dict(status or {})
        if status.get("missing"):
            self.status.setText(status.get("message") or "missing")
            return
        self.status.setText(f"{mtime_label(status)} · {status.get('bytes', 0)} bytes · "
                            f"{'watching' if watching else 'idle'}")

    def read_options(self) -> dict:
        return {"auto_reload": self.auto_reload.isChecked(),
                "rebuild_draft": self.rebuild_draft.isChecked()}


__all__ = ["ExternalCssBar", "ExternalCssWatcher"]
