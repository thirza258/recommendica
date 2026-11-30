"""The Documents sidebar: new paper, recent papers, templates, settings."""

from __future__ import annotations

import time
from typing import Any

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


def relative_time(milliseconds: int, now: float | None = None) -> str:
    seconds = max(0, (now if now is not None else time.time()) - milliseconds / 1000)
    if seconds < 60:
        return "just now"
    for size, unit in ((86400 * 365, "year"), (86400 * 30, "month"), (86400 * 7, "week"), (86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds >= size:
            count = int(seconds // size)
            return f"{count} {unit}{'s' if count != 1 else ''} ago"
    return "just now"


class DocumentsSidebar(QFrame):
    newPaper = pyqtSignal()
    openProject = pyqtSignal()
    importDocument = pyqtSignal()
    showTemplates = pyqtSignal()
    showSettings = pyqtSignal()
    openPaper = pyqtSignal(str)
    #: (action, paper id): "reveal", "history", "remove".
    paperAction = pyqtSignal(str, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("documentsSidebar")
        self.setMinimumWidth(200)
        self.setMaximumWidth(360)

        heading = QLabel("Documents")
        heading.setObjectName("sidebarHeading")

        new_button = QPushButton("+ New paper")
        new_button.setObjectName("primaryButton")
        new_button.clicked.connect(self.newPaper)
        open_button = QPushButton("Open LaTeX project…")
        open_button.clicked.connect(self.openProject)
        import_button = QPushButton("Import document…")
        import_button.clicked.connect(self.importDocument)

        recent = QLabel("Recent")
        recent.setObjectName("sidebarSection")
        self.papers = QListWidget()
        self.papers.setObjectName("paperList")
        self.papers.setIconSize(QSize(0, 0))
        self.papers.setWordWrap(True)
        self.papers.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.papers.itemActivated.connect(lambda item: self.openPaper.emit(item.data(Qt.ItemDataRole.UserRole)))
        self.papers.itemClicked.connect(lambda item: self.openPaper.emit(item.data(Qt.ItemDataRole.UserRole)))
        self.papers.customContextMenuRequested.connect(self._context_menu)

        templates = QPushButton("Templates")
        templates.setObjectName("linkButton")
        templates.clicked.connect(self.showTemplates)
        settings = QPushButton("Settings")
        settings.setObjectName("linkButton")
        settings.clicked.connect(self.showSettings)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 14, 12, 12)
        layout.setSpacing(8)
        layout.addWidget(heading)
        layout.addWidget(new_button)
        layout.addWidget(open_button)
        layout.addWidget(import_button)
        layout.addSpacing(6)
        layout.addWidget(recent)
        layout.addWidget(self.papers, 1)
        layout.addWidget(templates)
        layout.addWidget(settings)

    def set_papers(self, summaries: list[dict[str, Any]], current: str = "") -> None:
        self.papers.clear()
        for summary in summaries:
            kind = "LaTeX" if summary.get("kind") == "latex" else "Visual"
            item = QListWidgetItem(f"{summary.get('title') or 'Untitled paper'}\n{kind} · {relative_time(int(summary.get('updatedAt') or 0))}")
            item.setData(Qt.ItemDataRole.UserRole, summary["id"])
            item.setToolTip(str(summary.get("excerpt") or ""))
            self.papers.addItem(item)
            if summary["id"] == current:
                item.setSelected(True)
        if not summaries:
            empty = QListWidgetItem("No papers yet.\nCreate one or import a document.")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.papers.addItem(empty)

    def select(self, doc_id: str) -> None:
        for index in range(self.papers.count()):
            item = self.papers.item(index)
            item.setSelected(item.data(Qt.ItemDataRole.UserRole) == doc_id)

    def _context_menu(self, position) -> None:
        item = self.papers.itemAt(position)
        doc_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        if not doc_id:
            return
        menu = QMenu(self)
        menu.addAction("Open", lambda: self.openPaper.emit(doc_id))
        menu.addAction("Show in Finder" if _is_mac() else "Show in folder", lambda: self.paperAction.emit("reveal", doc_id))
        menu.addAction("Version history…", lambda: self.paperAction.emit("history", doc_id))
        menu.addSeparator()
        menu.addAction("Remove from library…", lambda: self.paperAction.emit("remove", doc_id))
        menu.exec(self.papers.viewport().mapToGlobal(position))


def _is_mac() -> bool:
    import sys

    return sys.platform == "darwin"
