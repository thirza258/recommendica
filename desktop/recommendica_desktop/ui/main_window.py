"""Recommendica Desktop's main window.

::

    ┌──────────────────────────────────────────────────────────────┐
    │ Recommendica   File  Edit  View  Convert  Tools  Help        │
    ├────────────┬─────────────────────────────────────────────────┤
    │ Documents  │            Write editor (web page)              │
    │ + New      │                                                 │
    │ Recent …   │                                                 │
    ├────────────┴─────────────────────────────────────────────────┤
    │ Visual │ LaTeX │ Split │ Conversion │ Preview │ Compile      │
    └──────────────────────────────────────────────────────────────┘

The editor itself is the Write app, unchanged. This window adds what a
desktop app owes its user: files on disk, native menus and dialogs,
conversions to Word and Markdown, local compilation, version history, and
noticing when a project changes outside the app.
"""

from __future__ import annotations

import json
import logging
import mimetypes
import re
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from PyQt6.QtCore import QEvent, QFileSystemWatcher, QMimeData, QObject, QSettings, QStandardPaths, Qt, QTimer, QUrl
from PyQt6.QtGui import QAction, QDesktopServices, QDragEnterEvent, QDragMoveEvent, QDropEvent, QKeySequence
from PyQt6.QtWebChannel import QWebChannel
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QApplication,
    QDockWidget,
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QTextBrowser,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from ..assets import AssetStore
from ..bridge import DesktopBridge, PageCalls
from ..library import DocumentLibrary, LibraryError, safe_relative_path
from ..paths import Workspace
from ..server import DesktopServer
from .jobs import JobQueue, JobsPanel
from .sidebar import DocumentsSidebar
from .web import EditorPage, handle_download, make_profile

log = logging.getLogger(__name__)

DOCUMENT_FILTER = "Documents (*.docx *.md *.markdown *.txt *.tex *.zip);;Word (*.docx);;Markdown (*.md *.markdown);;LaTeX (*.tex *.zip);;All files (*)"
STAGE_LIMIT = 250_000_000


#: Dropped files the shell opens or imports. Anything else (pictures) goes
#: to the editor page, which places it in the paper.
DROPPED_DOCUMENTS = frozenset({".tex", ".ltx", ".bib", ".docx", ".md", ".markdown", ".txt", ".zip", ".pdf"})


PREVIEW_PLACEHOLDER = """<!doctype html><meta name="color-scheme" content="light dark">
<body style="font: 14px -apple-system, 'Segoe UI', sans-serif; display: grid; place-items: center; height: 90vh; margin: 0; opacity: .7">
<p>Choose <b>Preview</b> to see this paper as a PDF.</p></body>"""


def dropped_paths(mime: QMimeData) -> list[Path]:
    """Local files and folders in a drag, or nothing if any item is not one."""
    if not mime.hasUrls() or not mime.urls():
        return []
    paths = [Path(url.toLocalFile()) for url in mime.urls() if url.isLocalFile()]
    return paths if len(paths) == len(mime.urls()) else []


def documents_in_drop(paths: list[Path]) -> list[Path]:
    """The drop, when the shell should take it: a folder or a document."""
    if any(path.is_dir() or path.suffix.lower() in DROPPED_DOCUMENTS for path in paths):
        return paths
    return []


def _document_id(url: QUrl) -> str:
    match = re.match(r"^write/([^/?#]+)$", url.fragment())
    return match.group(1) if match else ""


def _safe_name(title: str) -> str:
    return re.sub(r"[^\w\- ]+", "", title).strip() or "paper"


class MainWindow(QMainWindow):
    def __init__(self, workspace: Workspace, library: DocumentLibrary, assets: AssetStore, server: DesktopServer) -> None:
        super().__init__()
        self.workspace = workspace
        self.library = library
        self.assets = assets
        self.server = server
        self.settings = QSettings()
        self.current_id = ""
        self._page_ready = False
        self._after_ready: list[Callable[[], None]] = []
        #: The paper whose PDF preview is on its way, and the one shown.
        self._preview_pending = ""
        self._preview_for = ""
        self._saved_at: dict[str, float] = {}

        self.setWindowTitle("Recommendica")
        self.resize(1440, 920)

        # ── The editor page ──────────────────────────────────────────────
        # The profile belongs to the application, so it outlives the pages
        # that use it (Qt requires pages to go first).
        self.profile = make_profile(workspace.library / "web", QApplication.instance())
        self.profile.downloadRequested.connect(lambda download: handle_download(download, self))
        self.view = QWebEngineView(self)
        self.page = EditorPage(self.profile, server.origin, self)
        self.view.setPage(self.page)
        self.bridge = DesktopBridge(library, self)
        self.channel = QWebChannel(self.page)
        self.channel.registerObject("desktop", self.bridge)
        self.page.setWebChannel(self.channel)
        self.calls = PageCalls(self.page, self.bridge)

        self.bridge.pageIsReady.connect(self._on_page_ready)
        self.bridge.libraryChanged.connect(self.refresh_papers)
        self.bridge.documentSaved.connect(self._on_document_saved)
        self.page.urlChanged.connect(self._on_url_changed)
        self.page.titleChanged.connect(lambda title: self.setWindowTitle(title or "Recommendica"))
        self.page.pdfSaved.connect(self._on_pdf_saved)
        self.page.loadFinished.connect(self._on_load_finished)
        self.setAcceptDrops(True)
        self._drop_target: QObject | None = None
        self.view.installEventFilter(self)

        # ── Layout ───────────────────────────────────────────────────────
        self.sidebar = DocumentsSidebar(self)
        self.sidebar.newPaper.connect(self.new_paper)
        self.sidebar.openProject.connect(self.open_project_folder)
        self.sidebar.importDocument.connect(self.import_documents)
        self.sidebar.showTemplates.connect(self.new_paper)
        self.sidebar.showSettings.connect(self.show_settings)
        self.sidebar.openPaper.connect(self.open_paper)
        self.sidebar.paperAction.connect(self._paper_action)

        workspace_panel = QWidget(self)
        workspace_layout = QVBoxLayout(workspace_panel)
        workspace_layout.setContentsMargins(0, 0, 0, 0)
        workspace_layout.setSpacing(0)
        workspace_layout.addWidget(self.view, 1)

        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.addWidget(self.sidebar)
        splitter.addWidget(workspace_panel)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([250, 1190])
        splitter.setChildrenCollapsible(False)
        self.setCentralWidget(splitter)

        # ── Panels ───────────────────────────────────────────────────────
        self.report_view = QTextBrowser(self)
        self.report_view.setOpenExternalLinks(False)
        self.report_view.anchorClicked.connect(self._on_report_link)
        self.report_dock = self._dock("Conversion", self.report_view, Qt.DockWidgetArea.BottomDockWidgetArea)

        self.compile_view = QTextBrowser(self)
        self.compile_view.setOpenExternalLinks(False)
        self.compile_view.anchorClicked.connect(self._on_report_link)
        self.compile_dock = self._dock("Compile", self.compile_view, Qt.DockWidgetArea.BottomDockWidgetArea)

        self.jobs = JobQueue(self)
        self.jobs_panel = JobsPanel(self.jobs, self)
        self.jobs_panel.openOutput.connect(lambda path: QDesktopServices.openUrl(QUrl.fromLocalFile(path)))
        self.jobs_dock = self._dock("Conversion queue", self.jobs_panel, Qt.DockWidgetArea.BottomDockWidgetArea)
        self.tabifyDockWidget(self.report_dock, self.compile_dock)
        self.tabifyDockWidget(self.compile_dock, self.jobs_dock)

        self.preview_view = QWebEngineView(self)
        self.preview_view.settings().setAttribute(self.preview_view.settings().WebAttribute.PdfViewerEnabled, True)
        self.preview_view.settings().setAttribute(self.preview_view.settings().WebAttribute.PluginsEnabled, True)
        self.preview_dock = self._dock("PDF preview", self.preview_view, Qt.DockWidgetArea.RightDockWidgetArea)

        self._build_mode_bar()
        self._build_menus()
        self.status = self.statusBar()
        self.status.showMessage(f"Papers are saved in {workspace.root}")

        # ── Watching LaTeX projects for changes made outside the app ─────
        self.watcher = QFileSystemWatcher(self)
        self.watcher.fileChanged.connect(self._on_disk_change)
        self.watcher.directoryChanged.connect(self._on_disk_change)
        self._disk_timer = QTimer(self)
        self._disk_timer.setSingleShot(True)
        self._disk_timer.setInterval(600)
        self._disk_timer.timeout.connect(self._notify_disk_change)

        self.refresh_papers()
        self.view.load(QUrl(f"{server.origin}/#write"))

    # ── Building blocks ──────────────────────────────────────────────────
    def _dock(self, title: str, widget: QWidget, area: Qt.DockWidgetArea) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(title.replace(" ", "") + "Dock")
        dock.setWidget(widget)
        dock.setAllowedAreas(Qt.DockWidgetArea.BottomDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea)
        self.addDockWidget(area, dock)
        dock.hide()
        return dock

    def _reveal(self, dock: QDockWidget) -> None:
        """Shows a panel in front, at a readable size the first time."""
        first = dock.isHidden()
        dock.show()
        dock.raise_()
        if not first or dock.isFloating():
            return
        if self.dockWidgetArea(dock) == Qt.DockWidgetArea.RightDockWidgetArea:
            self.resizeDocks([dock], [max(400, int(self.width() * 0.36))], Qt.Orientation.Horizontal)
        else:
            self.resizeDocks([dock], [max(220, int(self.height() * 0.3))], Qt.Orientation.Vertical)

    def _action(self, text: str, handler: Callable[[], object], shortcut: str | QKeySequence.StandardKey | None = None, *, checkable: bool = False) -> QAction:
        action = QAction(text, self)
        if shortcut is not None:
            action.setShortcut(QKeySequence(shortcut) if isinstance(shortcut, str) else shortcut)
        action.setCheckable(checkable)
        action.triggered.connect(lambda _checked=False: handler())
        return action

    def _build_mode_bar(self) -> None:
        bar = QToolBar("Modes", self)
        bar.setObjectName("modeBar")
        bar.setMovable(False)
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        for label, handler, tip in (
            ("Visual", lambda: self.switch_mode("visual"), "Edit like a word processor"),
            ("LaTeX", lambda: self.switch_mode("latex"), "Edit the LaTeX source"),
            ("Split", lambda: self.switch_mode("latex"), "LaTeX source beside its rendered preview"),
            ("Conversion", self.show_conversion_report, "What the paper contains and how well it survives conversion"),
            ("Preview", self.preview_pdf, "Print the paper to PDF and show it"),
            ("Compile", self.compile_current, "Compile with the TeX installation on this computer"),
        ):
            action = bar.addAction(label)
            action.setToolTip(tip)
            action.triggered.connect(lambda _checked=False, run=handler: run())
        self.addToolBar(Qt.ToolBarArea.BottomToolBarArea, bar)

    def _build_menus(self) -> None:
        menus = self.menuBar()

        file_menu = menus.addMenu("&File")
        file_menu.addAction(self._action("New Paper", self.new_paper, QKeySequence.StandardKey.New))
        file_menu.addAction(self._action("Open LaTeX Project Folder…", self.open_project_folder, QKeySequence.StandardKey.Open))
        file_menu.addAction(self._action("Import Document or Project…", self.import_documents, "Ctrl+Shift+O"))
        file_menu.addSeparator()
        export = file_menu.addMenu("Export")
        export.addAction(self._action("PDF…", lambda: self.web_export("pdf"), QKeySequence.StandardKey.Print))
        export.addAction(self._action("Word Document (.docx)…", lambda: self.export_with_engine("docx"), "Ctrl+Shift+E"))
        export.addAction(self._action("Markdown (.md)…", lambda: self.export_with_engine("md")))
        export.addAction(self._action("LaTeX Project Folder…", self.export_project_folder))
        export.addSeparator()
        export.addAction(self._action("LaTeX Project (.zip)…", lambda: self.web_export("zip")))
        export.addAction(self._action("LaTeX File (.tex)…", lambda: self.web_export("tex")))
        export.addAction(self._action("Web Page (.html)…", lambda: self.web_export("html")))
        export.addAction(self._action("Bibliography (.bib)…", lambda: self.web_export("bib")))
        file_menu.addSeparator()
        file_menu.addAction(self._action("Version History…", lambda: self.show_history(self.current_id), "Ctrl+Alt+H"))
        file_menu.addAction(self._action("Show in Finder" if sys.platform == "darwin" else "Show in Folder", lambda: self.reveal(self.current_id)))
        file_menu.addAction(self._action("Back to All Papers", self.new_paper, "Ctrl+Shift+W"))
        file_menu.addSeparator()
        quit_action = self._action("Quit Recommendica", self.close, QKeySequence.StandardKey.Quit)
        quit_action.setMenuRole(QAction.MenuRole.QuitRole)
        file_menu.addAction(quit_action)

        edit_menu = menus.addMenu("&Edit")
        for text, web_action, key in (
            ("Undo", QWebEnginePage.WebAction.Undo, QKeySequence.StandardKey.Undo),
            ("Redo", QWebEnginePage.WebAction.Redo, QKeySequence.StandardKey.Redo),
            (None, None, None),
            ("Cut", QWebEnginePage.WebAction.Cut, QKeySequence.StandardKey.Cut),
            ("Copy", QWebEnginePage.WebAction.Copy, QKeySequence.StandardKey.Copy),
            ("Paste", QWebEnginePage.WebAction.Paste, QKeySequence.StandardKey.Paste),
            ("Select All", QWebEnginePage.WebAction.SelectAll, QKeySequence.StandardKey.SelectAll),
        ):
            if text is None:
                edit_menu.addSeparator()
                continue
            edit_menu.addAction(self._action(text, lambda action=web_action: self.page.triggerAction(action), key))

        view_menu = menus.addMenu("&View")
        view_menu.addAction(self._action("Visual Editor", lambda: self.switch_mode("visual"), "Ctrl+1"))
        view_menu.addAction(self._action("LaTeX Editor", lambda: self.switch_mode("latex"), "Ctrl+2"))
        view_menu.addAction(self._action("PDF Preview", self.preview_pdf, "Ctrl+3"))
        view_menu.addSeparator()
        sidebar_action = self._action("Show Documents Sidebar", lambda: self.sidebar.setVisible(not self.sidebar.isVisible()), "Ctrl+Shift+D", checkable=True)
        sidebar_action.setChecked(True)
        view_menu.addAction(sidebar_action)
        for dock in (self.report_dock, self.compile_dock, self.jobs_dock, self.preview_dock):
            view_menu.addAction(dock.toggleViewAction())
        view_menu.addSeparator()
        view_menu.addAction(self._action("Zoom In", lambda: self.view.setZoomFactor(min(3.0, self.view.zoomFactor() + 0.1)), QKeySequence.StandardKey.ZoomIn))
        view_menu.addAction(self._action("Zoom Out", lambda: self.view.setZoomFactor(max(0.5, self.view.zoomFactor() - 0.1)), QKeySequence.StandardKey.ZoomOut))
        view_menu.addAction(self._action("Actual Size", lambda: self.view.setZoomFactor(1.0), "Ctrl+0"))
        view_menu.addSeparator()
        view_menu.addAction(self._action("Reload Editor", self.view.reload, "Ctrl+Shift+R"))

        convert_menu = menus.addMenu("&Convert")
        convert_menu.addAction(self._action("Convert Document…", self.convert_document, "Ctrl+Shift+K"))
        convert_menu.addAction(self._action("Conversion Report for This Paper", self.show_conversion_report))
        convert_menu.addAction(self._action("Check Round-Trip Fidelity", self.check_fidelity))

        tools_menu = menus.addMenu("&Tools")
        tools_menu.addAction(self._action("Compile with Local TeX", self.compile_current, "Ctrl+B"))
        tools_menu.addAction(self._action("Check TeX Installation", self.check_tex))
        tools_menu.addSeparator()
        tools_menu.addAction(self._action("Open Workspace Folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.workspace.root)))))
        settings_action = self._action("Settings…", self.show_settings, QKeySequence.StandardKey.Preferences)
        settings_action.setMenuRole(QAction.MenuRole.PreferencesRole)
        tools_menu.addAction(settings_action)

        help_menu = menus.addMenu("&Help")
        about = self._action("About Recommendica Desktop", self.show_about)
        about.setMenuRole(QAction.MenuRole.AboutRole)
        help_menu.addAction(about)
        help_menu.addAction(self._action("Recommendica Website", lambda: QDesktopServices.openUrl(QUrl("https://recommendica.nevatal.id/"))))

    # ── Page lifecycle ───────────────────────────────────────────────────
    def _on_load_finished(self, ok: bool) -> None:
        self._filter_drops()
        if not ok:
            self.status.showMessage("The editor page did not load. Check that frontend/dist-desktop was built.")

    # ── Drag and drop ────────────────────────────────────────────────────
    def _filter_drops(self) -> None:
        """Drops land on the web view's render widget, which Qt creates with
        the page; documents dropped there are taken before the page sees them."""
        proxy = self.view.focusProxy()
        if proxy is not None and proxy is not self._drop_target:
            proxy.installEventFilter(self)
            self._drop_target = proxy

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt naming
        if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop) and self._take_drop(event):
            return True
        return super().eventFilter(watched, event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if not self._take_drop(event):
            event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:  # noqa: N802
        if not self._take_drop(event):
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        if not self._take_drop(event):
            event.ignore()

    def _take_drop(self, event: QDropEvent) -> bool:
        paths = documents_in_drop(dropped_paths(event.mimeData()))
        if not paths:
            return False
        event.acceptProposedAction()
        if event.type() == QEvent.Type.Drop:
            QTimer.singleShot(0, lambda: self.open_dropped(paths))
        return True

    def open_dropped(self, paths: list[Path]) -> None:
        """A LaTeX file or folder opens in place; other documents are imported."""
        for path in paths:
            if path.is_dir():
                self.open_project_folder(str(path))
                return
        for path in paths:
            if path.suffix.lower() in {".tex", ".ltx"}:
                self.open_project_folder(str(path.parent))
                return
        files = [path for path in paths if path.is_file() and path.suffix.lower() not in {".pdf", ".bib"}]
        left_out = [path for path in paths if path.suffix.lower() in {".pdf", ".bib"}]
        reasons = []
        if any(path.suffix.lower() == ".bib" for path in left_out):
            reasons.append(
                "A .bib file belongs to a LaTeX project: open the project's folder, or add the file to an open "
                "project with the upload button in the LaTeX editor's Files panel."
            )
        if any(path.suffix.lower() == ".pdf" for path in left_out):
            reasons.append(
                "A PDF is a finished layout rather than an editable source, so Recommendica does not import it. "
                "Open the paper's LaTeX project, Word document or Markdown file instead."
            )
        if not files:
            QMessageBox.information(self, "Not imported", "\n\n".join(reasons))
            return
        if left_out:
            self.status.showMessage(f"Not imported: {', '.join(path.name for path in left_out)}. {reasons[0]}", 12000)
        self.import_documents([str(path) for path in files])

    def _on_page_ready(self) -> None:
        self._page_ready = True
        pending, self._after_ready = self._after_ready, []
        for task in pending:
            task()

    def when_ready(self, task: Callable[[], None]) -> None:
        if self._page_ready:
            task()
        else:
            self._after_ready.append(task)

    def _on_url_changed(self, url: QUrl) -> None:
        self.current_id = _document_id(url)
        self.sidebar.select(self.current_id)
        self._watch_current()
        if self._preview_for and self._preview_for != self.current_id:
            # A PDF of another paper would be mistaken for this one.
            self._preview_for = ""
            self.preview_view.setHtml(PREVIEW_PLACEHOLDER)

    def refresh_papers(self) -> None:
        self.sidebar.set_papers(self.library.summaries(), self.current_id)

    # ── Navigation ───────────────────────────────────────────────────────
    def new_paper(self) -> None:
        self.when_ready(lambda: self.calls.run("window.recommendicaDesktop && window.recommendicaDesktop.home()"))

    def open_paper(self, doc_id: str) -> None:
        if not doc_id:
            return
        self.when_ready(lambda: self.calls.run(f"window.recommendicaDesktop && window.recommendicaDesktop.open({json.dumps(doc_id)})"))

    def _require_current(self) -> str:
        if not self.current_id:
            self.status.showMessage("Open a paper first.", 4000)
        return self.current_id

    def switch_mode(self, kind: str) -> None:
        if not self._require_current():
            return
        command = json.dumps({"type": "switch-mode", "kind": kind})
        self.calls.run(f"window.recommendicaDesktop.command({json.dumps(command)})")

    def web_export(self, format_name: str) -> None:
        """Runs one of the editor's own exports (they arrive as downloads or a print)."""
        if not self._require_current():
            return
        command = json.dumps({"type": "export", "format": format_name})
        self.calls.run(f"window.recommendicaDesktop.command({json.dumps(command)})")

    # ── Opening and importing ────────────────────────────────────────────
    def open_project_folder(self, folder: str | None = None) -> None:
        if not folder:
            folder = QFileDialog.getExistingDirectory(self, "Open a LaTeX project folder", str(Path.home()))
        if not folder:
            return
        try:
            doc_id = self.library.open_project_folder(Path(folder), str(uuid.uuid4()))
        except LibraryError as error:
            QMessageBox.warning(self, "Open LaTeX project", str(error))
            return
        self.refresh_papers()
        self.open_paper(doc_id)
        self.status.showMessage(f"Editing {folder} in place. Changes are saved to its files.", 8000)

    def import_documents(self, paths: list[str] | None = None, then: Callable[[str], None] | None = None) -> None:
        if not paths:
            paths, _ = QFileDialog.getOpenFileNames(self, "Import a document or LaTeX project", str(Path.home()), DOCUMENT_FILTER)
        if not paths:
            return
        files: list[tuple[str, Path, str]] = []
        total = 0
        for value in paths:
            path = Path(value)
            if not path.is_file():
                continue
            total += path.stat().st_size
            files.append((path.name, path, mimetypes.guess_type(path.name)[0] or "application/octet-stream"))
        if total > STAGE_LIMIT:
            QMessageBox.warning(self, "Import", "These files are larger than 250 MB together.")
            return
        token = self.server.staged.stage(files)
        manifest = [{"path": name, "url": f"/desktop/staged/{token}/{index}", "type": media_type} for index, (name, _, media_type) in enumerate(files)]
        self.status.showMessage("Importing…")

        def done(value: Any) -> None:
            self.server.staged.release(token)
            self.refresh_papers()
            title = value.get("title", "") if isinstance(value, dict) else ""
            self.status.showMessage(f"Imported “{title}”.", 6000)
            if then is not None and isinstance(value, dict) and value.get("id"):
                then(str(value["id"]))

        def failed(message: str) -> None:
            self.server.staged.release(token)
            QMessageBox.warning(self, "Import", message)
            self.status.clearMessage()

        self.when_ready(lambda: self.calls.call("importStaged", json.dumps(manifest), on_result=done, on_error=failed))

    # ── Exports through the engine ───────────────────────────────────────
    def _with_visual_content(self, doc_id: str, then: Callable[[dict[str, Any]], None]) -> None:
        """Saves pending edits, then hands over the paper as visual content."""

        def fetch(_flushed: Any = None) -> None:
            self.calls.call("visualContent", doc_id, on_result=then, on_error=lambda message: QMessageBox.warning(self, "Recommendica", message))

        self.calls.call("flush", on_result=fetch, on_error=lambda _message: fetch())

    def export_with_engine(self, format_name: str, doc_id: str = "") -> None:
        doc_id = doc_id or self._require_current()
        if not doc_id:
            return
        suffix = {"docx": ".docx", "md": ".md"}[format_name]
        label = {"docx": "Word document", "md": "Markdown"}[format_name]

        def ready(value: dict[str, Any]) -> None:
            folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
            default = str(Path(folder) / f"{_safe_name(value.get('title') or 'paper')}{suffix}")
            path, _ = QFileDialog.getSaveFileName(self, f"Export {label}", default, f"{label} (*{suffix})")
            if not path:
                return
            if not path.lower().endswith(suffix):
                path += suffix
            self._run_export(value, Path(path), format_name)

        self._with_visual_content(doc_id, ready)

    def _run_export(self, value: dict[str, Any], target: Path, format_name: str) -> None:
        from ..engine.convert import export_visual
        from .raster import qt_rasterize

        assets = self.assets
        title = value.get("title") or "paper"

        def work() -> dict[str, Any]:
            report = export_visual(value, target, format_name, assets, rasterize=qt_rasterize)
            return report.to_json()

        def finished(result: dict[str, Any]) -> None:
            self._show_report(result)
            self.status.showMessage(f"Exported {target.name}", 8000)

        self.jobs.submit(f"{title} → {target.name}", work, on_done=finished, output=str(target))
        self._reveal(self.jobs_dock)

    def export_project_folder(self) -> None:
        doc_id = self._require_current()
        if not doc_id:
            return

        def write(value: dict[str, Any]) -> None:
            folder = QFileDialog.getExistingDirectory(self, "Export the LaTeX project into a folder", str(Path.home()))
            if not folder:
                return
            try:
                written = write_project(value, Path(folder), self.assets)
            except (LibraryError, OSError) as error:
                QMessageBox.warning(self, "Export LaTeX project", str(error))
                return
            self.status.showMessage(f"Wrote {written} files to {folder}", 8000)
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

        self.calls.call("flush", on_result=lambda _value: self.calls.call("latexProject", doc_id, on_result=write, on_error=lambda message: QMessageBox.warning(self, "Recommendica", message)), on_error=lambda message: QMessageBox.warning(self, "Recommendica", message))

    def convert_document(self) -> None:
        from .dialogs import ConvertDialog

        dialog = ConvertDialog(self, has_current=bool(self.current_id))
        if dialog.exec() != ConvertDialog.DialogCode.Accepted:
            return
        request = dialog.request()
        if request.source == "current":
            if request.target in {"docx", "md"}:
                self.export_with_engine(request.target)
            elif request.target == "latex-folder":
                self.export_project_folder()
            elif request.target == "pdf":
                self.web_export("pdf")
            return
        # A file on disk goes through the editor's own importer (Word,
        # Markdown, LaTeX) into the library, then out in the chosen format.
        def converted(doc_id: str) -> None:
            if request.target in {"docx", "md"}:
                self.export_with_engine(request.target, doc_id)
            elif request.target == "latex-folder":
                QTimer.singleShot(800, self.export_project_folder)
            elif request.target == "pdf":
                QTimer.singleShot(1500, lambda: self.web_export("pdf"))

        self.import_documents([request.path], then=converted)

    # ── Reports ──────────────────────────────────────────────────────────
    def show_conversion_report(self) -> None:
        doc_id = self._require_current()
        if not doc_id:
            return
        from ..engine.convert import describe_visual

        self._with_visual_content(doc_id, lambda value: self._show_report(describe_visual(value).to_json()))

    def check_fidelity(self) -> None:
        doc_id = self._require_current()
        if not doc_id:
            return
        from ..engine.report import fidelity_report

        def compare(value: dict[str, Any]) -> None:
            self._show_report(fidelity_report(value).to_json())

        def run(_flushed: Any = None) -> None:
            self.calls.call("roundTrip", doc_id, on_result=compare, on_error=lambda message: QMessageBox.warning(self, "Fidelity", message))

        self.calls.call("flush", on_result=run, on_error=lambda _message: run())

    def _show_report(self, report: dict[str, Any]) -> None:
        from .dialogs import report_html

        self.report_view.setHtml(report_html(report))
        self._reveal(self.report_dock)

    def _on_report_link(self, url: QUrl) -> None:
        if url.scheme() in {"http", "https"}:
            QDesktopServices.openUrl(url)
        elif url.scheme() == "file":
            QDesktopServices.openUrl(url)

    # ── PDF ──────────────────────────────────────────────────────────────
    def preview_pdf(self) -> None:
        if not self._require_current():
            return
        self._preview_pending = self.current_id
        self.page.preview_path = str(Path(tempfile.gettempdir()) / f"recommendica-preview-{self.current_id}.pdf")
        self.web_export("pdf")

    def _on_pdf_saved(self, path: str, success: bool) -> None:
        if not success:
            self.status.showMessage("The PDF could not be written.", 6000)
            return
        if self._preview_pending:
            doc_id, self._preview_pending = self._preview_pending, ""
            self.show_pdf(Path(path), doc_id)
        else:
            self.status.showMessage(f"Saved {path}", 8000)

    def show_pdf(self, path: Path, doc_id: str) -> None:
        url = QUrl.fromLocalFile(str(path))
        url.setQuery(f"t={int(time.time())}")
        self.preview_view.setUrl(url)
        self._preview_for = doc_id
        self._reveal(self.preview_dock)

    # ── Compile ──────────────────────────────────────────────────────────
    def compile_current(self) -> None:
        doc_id = self._require_current()
        if not doc_id:
            return
        from ..compile import CompileProfile, compile_project, find_tex

        installation = find_tex(self.settings.value("tex/bin", "", str))
        if installation is None:
            self.compile_view.setHtml(
                "<h3>No TeX installation found</h3><p>Compiling needs TeX Live, MacTeX or MiKTeX. "
                "Install one, or set its <code>bin</code> folder in Tools ▸ Settings. "
                "Everything else in Recommendica works without it.</p>"
            )
            self._reveal(self.compile_dock)
            return
        profile = CompileProfile.from_settings(self.settings)
        assets = self.assets

        def compile_value(value: dict[str, Any]) -> None:
            title = value.get("title") or "paper"
            build = Path(tempfile.mkdtemp(prefix="recommendica-build-"))

            def work() -> dict[str, Any]:
                write_project(value, build, assets)
                return compile_project(build, installation, profile).to_json()

            def finished(result: dict[str, Any]) -> None:
                from .dialogs import compile_html

                self.compile_view.setHtml(compile_html(result))
                self._reveal(self.compile_dock)
                if result.get("pdf"):
                    self.show_pdf(Path(result["pdf"]), doc_id)

            self.jobs.submit(f"Compile {title}", work, on_done=finished)
            self.status.showMessage("Compiling…", 4000)

        self.calls.call("flush", on_result=lambda _value: self.calls.call("latexProject", doc_id, on_result=compile_value, on_error=lambda message: QMessageBox.warning(self, "Compile", message)), on_error=lambda message: QMessageBox.warning(self, "Compile", message))

    def check_tex(self) -> None:
        from ..compile import describe_installation, find_tex

        installation = find_tex(self.settings.value("tex/bin", "", str))
        QMessageBox.information(self, "TeX installation", describe_installation(installation))

    # ── Library actions ──────────────────────────────────────────────────
    def _paper_action(self, action: str, doc_id: str) -> None:
        if action == "reveal":
            self.reveal(doc_id)
        elif action == "history":
            self.show_history(doc_id)
        elif action == "remove":
            self.remove_paper(doc_id)

    def reveal(self, doc_id: str) -> None:
        location = self.library.location(doc_id) if doc_id else None
        if location is None:
            self.status.showMessage("Open a paper first.", 4000)
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(location if location.is_dir() else location.parent)))

    def show_history(self, doc_id: str) -> None:
        if not doc_id:
            self.status.showMessage("Open a paper first.", 4000)
            return
        from .dialogs import HistoryDialog

        def restored() -> None:
            self.refresh_papers()
            if doc_id == self.current_id:
                self.view.reload()

        def open_history(_value: Any = None) -> None:
            HistoryDialog(self.library, doc_id, restored, self).exec()

        self.calls.call("flush", on_result=open_history, on_error=lambda _message: open_history())

    def remove_paper(self, doc_id: str) -> None:
        external = self.library.is_external(doc_id)
        detail = (
            "The project folder stays on disk exactly as it is; only the library entry is removed."
            if external
            else "Its files are moved to the Backups folder in your workspace, not deleted."
        )
        answer = QMessageBox.question(self, "Remove from library", f"Remove this paper from your library?\n\n{detail}")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.library.remove(doc_id)
        except (LibraryError, OSError) as error:
            QMessageBox.warning(self, "Remove", str(error))
            return
        if doc_id == self.current_id:
            self.new_paper()
        self.refresh_papers()

    # ── Settings and about ───────────────────────────────────────────────
    def show_settings(self) -> None:
        from .dialogs import SettingsDialog

        SettingsDialog(self.settings, self.workspace, self).exec()

    def show_about(self) -> None:
        from .. import __version__

        QMessageBox.about(
            self,
            "Recommendica Desktop",
            f"<h3>Recommendica Desktop {__version__}</h3>"
            "<p>A local-first academic writing and document conversion app.</p>"
            f"<p>Workspace: <code>{self.workspace.root}</code><br>Editor served at <code>{self.server.origin}</code></p>",
        )

    # ── Files changed outside the app ────────────────────────────────────
    def _on_document_saved(self, doc_id: str) -> None:
        self._saved_at[doc_id] = time.monotonic()

    def _watch_current(self) -> None:
        paths = self.watcher.files() + self.watcher.directories()
        if paths:
            self.watcher.removePaths(paths)
        if not self.current_id:
            return
        location = self.library.location(self.current_id)
        if location is None or not location.is_dir() or location.suffix == ".rec":
            return
        watch = [str(location)]
        main = location / self.library.main_file(self.current_id)
        if main.is_file():
            watch.append(str(main))
        watch.extend(str(path) for path in location.glob("*.bib"))
        self.watcher.addPaths(watch)

    def _on_disk_change(self, _path: str) -> None:
        # Re-add files that editors replace on save (atomic renames drop the watch).
        self._watch_current()
        self._disk_timer.start()

    def _notify_disk_change(self) -> None:
        doc_id = self.current_id
        if not doc_id:
            return
        if time.monotonic() - self._saved_at.get(doc_id, 0.0) < 2.5:
            return  # Our own save.
        self.bridge.documentChanged.emit(doc_id)
        self.status.showMessage("The project changed on disk. The editor offers to reload it.", 8000)


def write_project(value: dict[str, Any], folder: Path, assets: AssetStore) -> int:
    """Writes a LaTeX project (``latexProject`` from the page) into a folder.

    Every name is checked before anything is written, so a name that would
    leave the folder stops the export without leaving half a project behind.
    """
    folder.mkdir(parents=True, exist_ok=True)
    root = folder.resolve()

    def target_for(name: str) -> Path:
        relative = safe_relative_path(name)
        target = (root / Path(*relative.parts)).resolve()
        if not target.is_relative_to(root):
            raise LibraryError(f"“{name}” is outside the export folder.")
        return target

    planned: dict[Path, bytes] = {target_for("main.tex"): str(value.get("source") or "").encode("utf-8")}
    for entry in value.get("files") or []:
        if isinstance(entry, dict) and isinstance(entry.get("content"), str):
            planned[target_for(str(entry.get("name")))] = entry["content"].encode("utf-8")
    for entry in value.get("assets") or []:
        if not isinstance(entry, dict):
            continue
        found = assets.read(str(entry.get("dataUrl") or ""))
        if found is not None:
            planned[target_for(str(entry.get("name")))] = found[1]
    for target, data in planned.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return len(planned)
