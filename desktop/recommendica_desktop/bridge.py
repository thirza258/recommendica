"""The object the editor page talks to over Qt WebChannel, and the way the
shell asks the page for work in return.

The page's ``DesktopStore`` (``frontend/src/desktop/desktopStore.ts``) calls
the slots below to list, read, save and remove papers. The shell calls the
page's ``window.recommendicaDesktop`` API through :class:`PageCalls`; the page
answers through :meth:`DesktopBridge.deliver`.
"""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QObject, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtWebEngineCore import QWebEnginePage

from .library import DocumentLibrary, LibraryError

log = logging.getLogger(__name__)


class DesktopBridge(QObject):
    #: To the page: a paper changed outside it (watcher, restore, import).
    documentChanged = pyqtSignal(str)
    #: To the shell.
    pageIsReady = pyqtSignal()
    delivered = pyqtSignal(str, str)
    libraryChanged = pyqtSignal()
    #: A paper the page just saved (id); the file watcher ignores our writes.
    documentSaved = pyqtSignal(str)

    def __init__(self, library: DocumentLibrary, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.library = library

    @pyqtSlot(result=str)
    def listDocuments(self) -> str:  # noqa: N802 - name seen by JavaScript
        return json.dumps(self.library.summaries())

    @pyqtSlot(str, result=str)
    def getDocument(self, doc_id: str) -> str:  # noqa: N802
        try:
            doc = self.library.get(doc_id)
        except Exception:  # noqa: BLE001 - the page gets "not found", the log gets the cause
            log.exception("Reading %s failed", doc_id)
            doc = None
        return json.dumps(doc) if doc is not None else "null"

    @pyqtSlot(str, result=str)
    def putDocument(self, payload: str) -> str:  # noqa: N802
        try:
            doc = json.loads(payload)
            if not isinstance(doc, dict):
                return "The paper could not be read."
            self.library.put(doc)
        except LibraryError as error:
            return str(error)
        except (OSError, ValueError) as error:
            log.exception("Saving failed")
            return f"The paper could not be saved: {error}"
        self.documentSaved.emit(str(doc.get("id")))
        self.libraryChanged.emit()
        return ""

    @pyqtSlot(str, result=str)
    def removeDocument(self, doc_id: str) -> str:  # noqa: N802
        try:
            self.library.remove(doc_id)
        except (LibraryError, OSError) as error:
            return str(error)
        self.libraryChanged.emit()
        return ""

    @pyqtSlot(str, str)
    def deliver(self, request_id: str, payload: str) -> None:
        self.delivered.emit(request_id, payload)

    @pyqtSlot()
    def pageReady(self) -> None:  # noqa: N802
        self.pageIsReady.emit()


class PageError(Exception):
    """The page could not do what the shell asked."""


class PageCalls(QObject):
    """Asks the page's ``window.recommendicaDesktop`` API for asynchronous work."""

    def __init__(self, page: QWebEnginePage, bridge: DesktopBridge) -> None:
        super().__init__(page)
        self._page = page
        self._pending: dict[str, tuple[Callable[[Any], None], Callable[[str], None], QTimer]] = {}
        bridge.delivered.connect(self._on_delivered)

    def call(
        self,
        method: str,
        *args: Any,
        on_result: Callable[[Any], None],
        on_error: Callable[[str], None],
        timeout_ms: int = 120_000,
    ) -> None:
        request_id = uuid.uuid4().hex
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: self._fail(request_id, "The editor did not answer in time."))
        self._pending[request_id] = (on_result, on_error, timer)
        timer.start(timeout_ms)
        arguments = ", ".join(json.dumps(value) for value in (request_id, *args))
        script = (
            "(function(){var api=window.recommendicaDesktop;"
            f"if(!api||typeof api.{method}!=='function')return false;api.{method}({arguments});return true;}})()"
        )
        self._page.runJavaScript(script, lambda started: started or self._fail(request_id, "The editor is not ready yet."))

    def run(self, script: str, callback: Callable[[Any], None] | None = None) -> None:
        """Runs a synchronous snippet of the page API."""
        if callback is None:
            self._page.runJavaScript(script)
        else:
            self._page.runJavaScript(script, callback)

    def _fail(self, request_id: str, message: str) -> None:
        pending = self._pending.pop(request_id, None)
        if pending is not None:
            pending[2].stop()
            pending[1](message)

    def _on_delivered(self, request_id: str, payload: str) -> None:
        pending = self._pending.pop(request_id, None)
        if pending is None:
            return
        on_result, on_error, timer = pending
        timer.stop()
        try:
            answer = json.loads(payload)
        except ValueError:
            on_error("The editor sent an unreadable answer.")
            return
        if isinstance(answer, dict) and answer.get("ok"):
            on_result(answer.get("value"))
        else:
            on_error(str(answer.get("error") if isinstance(answer, dict) else "The editor could not do that."))
