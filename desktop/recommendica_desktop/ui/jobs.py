"""The conversion queue (PRD §27): long conversions and compiles run on a
worker thread so typing in the editor never waits for them."""

from __future__ import annotations

import logging
import traceback
from dataclasses import dataclass, field
from typing import Any, Callable

from PyQt6.QtCore import QObject, QRunnable, Qt, QThreadPool, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget

log = logging.getLogger(__name__)


@dataclass
class Job:
    number: int
    label: str
    work: Callable[[], Any]
    on_done: Callable[[Any], None] | None
    output: str = ""
    state: str = "queued"  # queued, running, done, failed, cancelled
    error: str = ""
    result: Any = field(default=None, repr=False)


class _Signals(QObject):
    finished = pyqtSignal(int, object, str)


class _Runner(QRunnable):
    def __init__(self, job: Job, signals: _Signals) -> None:
        super().__init__()
        self.job = job
        self.signals = signals

    def run(self) -> None:
        try:
            result = self.job.work()
        except Exception as error:  # noqa: BLE001 - reported to the person in the queue
            log.error("Job %s failed:\n%s", self.job.label, traceback.format_exc())
            self.signals.finished.emit(self.job.number, None, str(error) or error.__class__.__name__)
            return
        self.signals.finished.emit(self.job.number, result, "")


class JobQueue(QObject):
    changed = pyqtSignal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.jobs: list[Job] = []
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self._signals = _Signals()
        self._signals.finished.connect(self._finished)
        self._counter = 0

    def submit(self, label: str, work: Callable[[], Any], *, on_done: Callable[[Any], None] | None = None, output: str = "") -> Job:
        self._counter += 1
        job = Job(self._counter, label, work, on_done, output)
        self.jobs.append(job)
        self._start(job)
        return job

    def retry(self, number: int) -> None:
        job = self._find(number)
        if job is not None and job.state in {"failed", "cancelled"}:
            job.error = ""
            self._start(job)

    def cancel(self, number: int) -> None:
        """Cancels a job that has not started; a running one finishes, but its
        result is ignored."""
        job = self._find(number)
        if job is not None and job.state in {"queued", "running"}:
            job.state = "cancelled"
            self.changed.emit()

    def _start(self, job: Job) -> None:
        job.state = "running"
        self.changed.emit()
        self._pool.start(_Runner(job, self._signals))

    def _find(self, number: int) -> Job | None:
        return next((job for job in self.jobs if job.number == number), None)

    def _finished(self, number: int, result: object, error: str) -> None:
        job = self._find(number)
        if job is None or job.state == "cancelled":
            return
        if error:
            job.state, job.error = "failed", error
        else:
            job.state, job.result = "done", result
            if job.on_done is not None:
                try:
                    job.on_done(result)
                except Exception:  # noqa: BLE001
                    log.exception("Showing the result of %s failed", job.label)
        self.changed.emit()


_ICONS = {"queued": "○", "running": "●", "done": "✓", "failed": "✗", "cancelled": "–"}


class JobsPanel(QWidget):
    openOutput = pyqtSignal(str)

    def __init__(self, queue: JobQueue, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.queue = queue
        self.list = QListWidget(self)
        self.list.itemDoubleClicked.connect(self._open)
        retry = QPushButton("Retry")
        retry.clicked.connect(lambda: self._with_selected(queue.retry))
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(lambda: self._with_selected(queue.cancel))
        open_output = QPushButton("Open output")
        open_output.clicked.connect(lambda: self._open(self.list.currentItem()))
        buttons = QHBoxLayout()
        buttons.addWidget(open_output)
        buttons.addWidget(retry)
        buttons.addWidget(cancel)
        buttons.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(self.list, 1)
        layout.addLayout(buttons)
        queue.changed.connect(self.refresh)

    def refresh(self) -> None:
        self.list.clear()
        for job in reversed(self.queue.jobs):
            text = f"{_ICONS[job.state]} {job.label}"
            if job.error:
                text += f" — {job.error}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, job.number)
            item.setToolTip(job.output or job.label)
            self.list.addItem(item)

    def _with_selected(self, action: Callable[[int], None]) -> None:
        item = self.list.currentItem()
        if item is not None:
            action(int(item.data(Qt.ItemDataRole.UserRole)))

    def _open(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        job = self.queue._find(int(item.data(Qt.ItemDataRole.UserRole)))  # noqa: SLF001
        if job is not None and job.state == "done" and job.output:
            self.openOutput.emit(job.output)
