"""Esecuzione di funzioni lunghe in un ``QThread`` con avanzamento e annullamento.

La funzione eseguita riceve due argomenti keyword:
``report(done, total, text="")`` e ``is_cancelled() -> bool``.
I segnali di avanzamento sono limitati a ~20 al secondo per non intasare
il ciclo eventi della GUI.
"""
from __future__ import annotations

import threading
import time
import traceback
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QThread, Signal, Slot


class Task(QObject):
    progress = Signal(int, int, str)
    succeeded = Signal(object)
    failed = Signal(str)
    done = Signal()

    def __init__(self, fn: Callable[..., Any], *args: Any, name: str = "") -> None:
        super().__init__()
        self.fn = fn
        self.args = args
        self.name = name
        self._cancel = threading.Event()
        self._last_emit = 0.0
        self.thread: QThread | None = None

    def cancel(self) -> None:
        self._cancel.set()

    def is_cancelled(self) -> bool:
        return self._cancel.is_set()

    def report(self, done: int, total: int, text: str = "") -> None:
        now = time.monotonic()
        if done >= total or now - self._last_emit >= 0.05:
            self._last_emit = now
            self.progress.emit(done, total, text)

    @Slot()
    def run(self) -> None:
        try:
            result = self.fn(*self.args, report=self.report, is_cancelled=self.is_cancelled)
        except Exception as exc:  # noqa: BLE001 - riportato alla GUI
            detail = "".join(traceback.format_exception_only(type(exc), exc)).strip()
            self.failed.emit(detail)
        else:
            self.succeeded.emit(result)
        finally:
            self.done.emit()


def start_task(task: Task, parent: QObject) -> Task:
    """Avvia ``task`` in un nuovo QThread (pulizia automatica al termine)."""
    thread = QThread(parent)
    task.thread = thread
    task.moveToThread(thread)
    thread.started.connect(task.run)
    task.done.connect(thread.quit)
    thread.finished.connect(task.deleteLater)
    thread.finished.connect(thread.deleteLater)
    thread.start()
    return task
