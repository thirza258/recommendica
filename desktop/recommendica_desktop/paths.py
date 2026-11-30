"""Where Recommendica Desktop keeps its files.

Everything lives under one workspace folder, ``~/Recommendica`` unless the
``RECOMMENDICA_HOME`` environment variable points elsewhere::

    ~/Recommendica/
        Documents/   visual papers, one ``<id>.rec`` package each
        Projects/    LaTeX papers created in the app, as plain project folders
        Templates/   (reserved for user templates)
        Assets/      figures, stored once by content hash
        Backups/     version history snapshots and removed files
        Library/     the SQLite index of all papers
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

WORKSPACE_ENV = "RECOMMENDICA_HOME"
WEB_ROOT_ENV = "RECOMMENDICA_WEB_ROOT"


@dataclass(frozen=True)
class Workspace:
    root: Path

    @property
    def documents(self) -> Path:
        return self.root / "Documents"

    @property
    def projects(self) -> Path:
        return self.root / "Projects"

    @property
    def templates(self) -> Path:
        return self.root / "Templates"

    @property
    def assets(self) -> Path:
        return self.root / "Assets"

    @property
    def backups(self) -> Path:
        return self.root / "Backups"

    @property
    def library(self) -> Path:
        return self.root / "Library"

    def ensure(self) -> "Workspace":
        for folder in (self.documents, self.projects, self.templates, self.assets, self.backups, self.library):
            folder.mkdir(parents=True, exist_ok=True)
        return self


def default_workspace() -> Workspace:
    configured = os.environ.get(WORKSPACE_ENV)
    root = Path(configured).expanduser() if configured else Path.home() / "Recommendica"
    return Workspace(root.resolve())


def web_root() -> Path:
    """The built editor page (``npm run build:desktop`` in ``frontend/``)."""
    configured = os.environ.get(WEB_ROOT_ENV)
    if configured:
        return Path(configured).expanduser().resolve()
    bundled = Path(__file__).resolve().parent / "web"
    if (bundled / "desktop.html").is_file():
        return bundled
    return (Path(__file__).resolve().parents[2] / "frontend" / "dist-desktop").resolve()
