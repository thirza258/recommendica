"""The embedded editor: a persistent web profile and a page that behaves like
part of a desktop app.

* Links to other sites open in the system browser, never inside the app.
* ``window.print()`` (the editor's "PDF (print)" export) saves a PDF through
  a native dialog instead of showing a print preview.
* Downloads (exported .zip, .tex, .html) ask where to save, like any app.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

from PyQt6.QtCore import QStandardPaths, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWebEngineCore import (
    QWebEngineDownloadRequest,
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
)
from PyQt6.QtWidgets import QFileDialog, QWidget

log = logging.getLogger(__name__)

WEBSITE = "https://recommendica.nevatal.id"


def make_profile(storage: Path, parent: QWidget | None = None) -> QWebEngineProfile:
    """A named, on-disk profile so the page's own storage (theme, layout
    preferences) survives restarts. Papers themselves are never stored here."""
    profile = QWebEngineProfile("recommendica-desktop", parent)
    storage.mkdir(parents=True, exist_ok=True)
    profile.setPersistentStoragePath(str(storage / "storage"))
    profile.setCachePath(str(storage / "cache"))
    settings = profile.settings()
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanPaste, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.PdfViewerEnabled, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, False)
    return profile


def _same_origin(url: QUrl, origin: QUrl) -> bool:
    return url.scheme() == origin.scheme() and url.host() == origin.host() and url.port() == origin.port()


def _external(url: QUrl, origin: QUrl) -> QUrl:
    """Where a link that leaves the editor should go. The editor's "Find
    papers on Recommendica" opens the website, not this app's server."""
    if _same_origin(url, origin):
        mapped = QUrl(WEBSITE)
        mapped.setPath(url.path() or "/")
        mapped.setQuery(url.query())
        mapped.setFragment(url.fragment())
        return mapped
    return url


class _LinkCatcher(QWebEnginePage):
    """A page for ``target=_blank`` links: it hands the first URL to the
    system browser and then goes away."""

    def __init__(self, profile: QWebEngineProfile, origin: QUrl, parent: QWebEnginePage) -> None:
        super().__init__(profile, parent)
        self._origin = origin

    def acceptNavigationRequest(self, url: QUrl, kind: QWebEnginePage.NavigationType, main_frame: bool) -> bool:  # noqa: N802
        target = _external(url, self._origin)
        if target.scheme() in {"http", "https", "mailto"}:
            QDesktopServices.openUrl(target)
        self.deleteLater()
        return False


class EditorPage(QWebEnginePage):
    #: (message, success) after a PDF was written.
    pdfSaved = pyqtSignal(str, bool)

    def __init__(self, profile: QWebEngineProfile, origin: str, window: QWidget) -> None:
        super().__init__(profile, window)
        self._origin = QUrl(origin)
        self._window = window
        self._pdf_path = ""
        #: When set, the next print goes here without asking (PDF preview).
        self.preview_path = ""
        self.printRequested.connect(self._print_page)
        self.printRequestedByFrame.connect(self._print_frame)
        self.pdfPrintingFinished.connect(self._printed)

    # ── Navigation ───────────────────────────────────────────────────────
    def acceptNavigationRequest(self, url: QUrl, kind: QWebEnginePage.NavigationType, main_frame: bool) -> bool:  # noqa: N802
        if url.scheme() in {"data", "blob", "about"} or _same_origin(url, self._origin):
            return True
        if url.scheme() in {"http", "https", "mailto"}:
            QDesktopServices.openUrl(url)
        return False

    def createWindow(self, kind: QWebEnginePage.WebWindowType) -> QWebEnginePage:  # noqa: N802
        return _LinkCatcher(self.profile(), self._origin, self)

    def javaScriptConsoleMessage(self, level: QWebEnginePage.JavaScriptConsoleMessageLevel, message: str, line: int, source: str) -> None:  # noqa: N802
        log.debug("page: %s (%s:%s)", message, source, line)

    # ── Printing to PDF ──────────────────────────────────────────────────
    def _ask_pdf_path(self) -> str:
        if self.preview_path:
            path, self.preview_path = self.preview_path, ""
            return path
        title = re.sub(r"\s+—\s+Recommendica.*$", "", self.title() or "paper").strip() or "paper"
        name = re.sub(r"[^\w\- ]+", "", title).strip() or "paper"
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        path, _ = QFileDialog.getSaveFileName(self._window, "Save PDF", str(Path(folder) / f"{name}.pdf"), "PDF (*.pdf)")
        if path and not path.lower().endswith(".pdf"):
            path += ".pdf"
        return path

    def _print_page(self) -> None:
        path = self._ask_pdf_path()
        if path:
            self._pdf_path = path
            self.printToPdf(path)

    def _print_frame(self, frame) -> None:  # QWebEngineFrame
        # The editor prints the paper from a hidden frame, so only the paper
        # (not the editor around it) ends up in the PDF.
        path = self._ask_pdf_path()
        if path:
            self._pdf_path = path
            frame.printToPdf(path)

    def _printed(self, path: str, success: bool) -> None:
        self.pdfSaved.emit(path or self._pdf_path, success)


def handle_download(download: QWebEngineDownloadRequest, parent: QWidget) -> None:
    """Exports from the editor (zip, tex, html, bib) are saved where the person chooses."""
    folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
    suggested = download.suggestedFileName() or download.downloadFileName() or "download"
    path, _ = QFileDialog.getSaveFileName(parent, "Save export", str(Path(folder) / suggested))
    if not path:
        download.cancel()
        return
    target = Path(path)
    download.setDownloadDirectory(str(target.parent))
    download.setDownloadFileName(target.name)
    download.accept()
