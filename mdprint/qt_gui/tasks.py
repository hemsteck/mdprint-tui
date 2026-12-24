"""Shared TaskService: cancellation tokens, progress and stale-result rejection."""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field


class Cancelled(Exception):
    """Raised when a cancelled task checks its token."""


@dataclass
class CancelToken:
    event: threading.Event = field(default_factory=threading.Event)
    key: str = ""
    generation: int = 0
    progress: object = None

    @property
    def cancelled(self) -> bool:
        return self.event.is_set()

    def cancel(self) -> None:
        self.event.set()

    def check(self) -> None:
        if self.event.is_set():
            raise Cancelled(self.key)


class TaskService:
    """Bounded task runner; a newer key supersedes older results (stale rejection)."""

    def __init__(self, *, max_workers: int = 2, on_progress=None, on_result=None, on_error=None):
        self.max_workers = max(1, int(max_workers))
        self.on_progress = on_progress
        self.on_result = on_result
        self.on_error = on_error
        self._lock = threading.Lock()
        self._generations: dict[str, int] = {}
        self._tokens: dict[str, CancelToken] = {}
        self._threads: list[threading.Thread] = []
        self._sem = threading.Semaphore(self.max_workers)

    def submit(self, fn, *args, key: str = "", **kwargs) -> CancelToken:
        task_key = key or uuid.uuid4().hex
        with self._lock:
            generation = self._generations.get(task_key, 0) + 1
            self._generations[task_key] = generation
            previous = self._tokens.get(task_key)
            if previous is not None:
                previous.cancel()
            token = CancelToken(key=task_key, generation=generation)
            token.progress = lambda value: self.on_progress(task_key, value) if self.on_progress else None
            self._tokens[task_key] = token

        def runner():
            with self._sem:
                if token.cancelled:
                    return
                try:
                    result = fn(token, *args, **kwargs)
                except Cancelled:
                    return
                except Exception as error:  # report task failures without killing the service
                    if self._is_current(token):
                        if self.on_error:
                            self.on_error(task_key, error)
                    return
                if self._is_current(token) and self.on_result:
                    self.on_result(task_key, result)
            with self._lock:
                if self._tokens.get(task_key) is token:
                    self._tokens.pop(task_key, None)

        thread = threading.Thread(target=runner, daemon=True, name=f"mdprint-task-{task_key}")
        self._threads.append(thread)
        thread.start()
        return token

    def _is_current(self, token: CancelToken) -> bool:
        with self._lock:
            return (not token.cancelled
                    and self._generations.get(token.key) == token.generation)

    def cancel(self, key: str) -> None:
        with self._lock:
            token = self._tokens.get(key)
            if token is not None:
                token.cancel()

    def cancel_all(self) -> None:
        with self._lock:
            for token in self._tokens.values():
                token.cancel()

    def wait(self, timeout: float = 5.0) -> None:
        for thread in list(self._threads):
            thread.join(timeout)

    def pending(self) -> list[str]:
        with self._lock:
            return [key for key, token in self._tokens.items()
                    if not token.cancelled and token.generation == self._generations.get(key)]


__all__ = ["CancelToken", "Cancelled", "TaskService"]
