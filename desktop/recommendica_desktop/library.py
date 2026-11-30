"""The papers on this computer.

The editor saves a paper as one JSON document (``PaperDocument`` in
``frontend/src/write/documents.ts``). This library stores it in a form that
stays useful outside the app:

* **Visual papers** go into a ``Documents/<id>.rec/`` package holding the
  editor's ``paper.json`` and the canonical ``document.json`` derived from it.
* **LaTeX papers** are plain project folders: ``main.tex``, ``references.bib``,
  figures and any other files, readable by any TeX tool and by Git. Papers
  created in the app live in ``Projects/``; a folder opened from disk is
  edited in place. Only the editor's own settings live in the index.

Nothing is deleted outright. Removed papers, files the editor dropped from a
project, and earlier versions all go to ``Backups/``.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from .assets import AssetStore, TYPES as IMAGE_TYPES, data_url, sniff_image
from .paths import Workspace

log = logging.getLogger(__name__)

ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{5,63}$")
MAIN_FILE = "main.tex"

# Mirrors TEXT_EXTENSIONS and BINARY_TYPES in importing/latexProject.ts.
TEXT_EXTENSIONS = frozenset(
    """tex ltx latex bib bbl sty cls bst bbx cbx lbx dbx def cfg clo fd ins dtx ist txt csv tsv dat tikz pgf
    gnuplot md bibtex py m r jl c h cpp hpp java js ts sh json xml yaml yml toml sql hs rs go lua lst asy mp mf""".split()
)
FIGURE_TYPES = {"pdf": "application/pdf", "eps": "application/postscript", "ps": "application/postscript"}
SKIPPED_FOLDERS = frozenset({"__MACOSX", "node_modules", "__pycache__"})
MAX_TEXT_BYTES = 8_000_000
MAX_BINARY_BYTES = 30_000_000
MAX_PROJECT_BYTES = 250_000_000
MAX_PROJECT_FILES = 3000

SNAPSHOT_INTERVAL = 10 * 60
SNAPSHOTS_KEPT = 100


class LibraryError(Exception):
    """A problem to show the person, worded for them."""


@dataclass
class Snapshot:
    name: str
    created: float
    title: str


# ── Paths and names ─────────────────────────────────────────────────────────


def safe_relative_path(name: str) -> PurePosixPath:
    """A project-relative path from the editor, refused when it could escape.

    Names come from the page, and the page renders content from imported
    papers, so they are treated as untrusted: no absolute paths, no ``..``,
    no drive letters, no hidden folders such as ``.git``.
    """
    if not isinstance(name, str) or not name or "\x00" in name or "\\" in name or len(name) > 400:
        raise LibraryError(f"“{name}” is not a usable file name.")
    path = PurePosixPath(name)
    if path.is_absolute() or ":" in path.parts[0]:
        raise LibraryError(f"“{name}” must be a path inside the project.")
    for part in path.parts:
        if part in {"", ".", ".."} or part.startswith("."):
            raise LibraryError(f"“{name}” is not a usable file name.")
    return path


def _inside(root: Path, relative: PurePosixPath) -> Path:
    target = (root / Path(*relative.parts)).resolve()
    if not target.is_relative_to(root.resolve()):
        raise LibraryError(f"“{relative}” is outside the project folder.")
    return target


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _write_if_changed(path: Path, data: bytes) -> bool:
    try:
        if path.is_file() and path.stat().st_size == len(data) and path.read_bytes() == data:
            return False
    except OSError:
        pass
    _write_atomic(path, data)
    return True


def _snapshot_order(path: Path) -> tuple[str, int]:
    """Oldest first: ``20261130T161300`` before ``20261130T161300-1``."""
    base, _, counter = path.stem.partition("-")
    return base, int(counter) if counter.isdigit() else 0


def slug(text: str, limit: int = 48) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()
    return cleaned[:limit].strip("-") or "paper"


def latex_excerpt(source: str, limit: int = 160) -> str:
    """Readable text from LaTeX for the papers list (like latexExcerpt in TS)."""
    body = source.split("\\begin{document}", 1)[-1]
    body = re.sub(r"(?<!\\)%.*", "", body)
    body = re.sub(r"\\(begin|end)\{[^}]*\}", " ", body)
    body = re.sub(r"\\[A-Za-z@]+\*?(\[[^\]]*\])?", " ", body)
    body = re.sub(r"[{}$\\]", " ", body)
    text = re.sub(r"\s+", " ", body).strip()
    return text[:limit]


def plain_text(node: Any, limit: int = 160) -> str:
    """Readable text from editor JSON for the papers list."""
    parts: list[str] = []

    def walk(value: Any) -> None:
        if sum(len(part) for part in parts) > limit * 2 or not isinstance(value, dict):
            return
        if value.get("type") == "text" and isinstance(value.get("text"), str):
            parts.append(value["text"])
        for child in value.get("content") or []:
            walk(child)
        if value.get("type") in {"paragraph", "heading", "paperTitle", "paperAbstract"}:
            parts.append(" ")

    walk(node)
    return re.sub(r"\s+", " ", "".join(parts)).strip()[:limit]


# ── Finding a LaTeX project's main file ─────────────────────────────────────

_DOCUMENTCLASS = re.compile(r"^[^%\n]*\\documentclass\s*(\[[^\]]*\])?\s*\{\s*([^}]*)\}", re.MULTILINE)


def _strip_comments(text: str) -> str:
    return re.sub(r"(?<!\\)%.*", "", text)


def find_main_file(folder: Path) -> Path | None:
    """The file that defines the document: ``\\documentclass`` and a body."""
    candidates: list[tuple[int, int, str, Path]] = []
    for path in _project_files(folder, text_only=True):
        if path.suffix.lower() not in {".tex", ".ltx", ".latex"}:
            continue
        try:
            text = _strip_comments(path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        match = _DOCUMENTCLASS.search(text)
        if not match or match.group(2).strip() in {"standalone", "subfiles"}:
            continue
        complete = "\\begin{document}" in text
        relative = path.relative_to(folder).as_posix()
        preferred = 0 if path.name == MAIN_FILE else 1
        candidates.append((0 if complete else 1, preferred, f"{relative.count('/'):03d}{relative}", path))
    candidates.sort()
    return candidates[0][3] if candidates else None


def _project_files(folder: Path, *, text_only: bool = False):
    """The project's own files. A folder opened from disk is untrusted, and a
    symbolic link in it may point anywhere on this computer (``refs.bib`` to
    a key file, say), so links that leave the folder are skipped: their
    content would otherwise land in the paper and in its exports."""
    root = folder.resolve()
    count = 0
    # os.walk does not descend into linked folders (followlinks=False).
    for directory, folders, files in os.walk(folder):
        folders[:] = sorted(name for name in folders if not name.startswith(".") and name not in SKIPPED_FOLDERS)
        for name in sorted(files):
            if name.startswith("."):
                continue
            path = Path(directory) / name
            extension = path.suffix.lower().lstrip(".")
            if extension in TEXT_EXTENSIONS or (not text_only and (extension in IMAGE_EXTENSIONS or extension in FIGURE_TYPES)):
                try:
                    if not path.resolve().is_relative_to(root):
                        log.warning("Skipping %s: it links outside the project folder", path)
                        continue
                except OSError:
                    continue
                count += 1
                if count > MAX_PROJECT_FILES:
                    return
                yield path


IMAGE_EXTENSIONS = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp", "svg": "image/svg+xml"}


def title_of_source(source: str) -> str:
    match = re.search(r"\\title\s*(?:\[[^\]]*\])?\s*\{((?:[^{}]|\{[^{}]*\})*)\}", _strip_comments(source))
    if not match:
        return ""
    title = re.sub(r"\\\\|\\(?:newline|thanks\{[^}]*\})", " ", match.group(1))
    title = re.sub(r"\\[A-Za-z]+\*?\s*", "", title)
    return re.sub(r"\s+", " ", title.replace("{", "").replace("}", "")).strip()


# ── The library ─────────────────────────────────────────────────────────────


class DocumentLibrary:
    def __init__(self, workspace: Workspace, assets: AssetStore) -> None:
        self.workspace = workspace.ensure()
        self.assets = assets
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.workspace.library / "index.sqlite", check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._db:
            self._db.execute(
                """CREATE TABLE IF NOT EXISTS papers (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    template TEXT NOT NULL,
                    created INTEGER NOT NULL,
                    updated INTEGER NOT NULL,
                    excerpt TEXT NOT NULL DEFAULT '',
                    location TEXT NOT NULL DEFAULT '',
                    external INTEGER NOT NULL DEFAULT 0,
                    main_file TEXT NOT NULL DEFAULT 'main.tex',
                    meta TEXT NOT NULL DEFAULT '{}',
                    owned TEXT NOT NULL DEFAULT '[]'
                )"""
            )

    # ── Reading ──────────────────────────────────────────────────────────
    def summaries(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM papers ORDER BY updated DESC").fetchall()
        return [
            {
                "id": row["id"],
                "title": row["title"],
                "kind": row["kind"],
                "template": row["template"],
                "createdAt": row["created"],
                "updatedAt": row["updated"],
                "excerpt": row["excerpt"],
            }
            for row in rows
        ]

    def location(self, doc_id: str) -> Path | None:
        """Where a paper lives on disk: its package or project folder."""
        row = self._row(doc_id)
        if row is None:
            return None
        if row["kind"] == "latex" and row["location"]:
            return Path(row["location"])
        return self._package(doc_id)

    def main_file(self, doc_id: str) -> str:
        row = self._row(doc_id)
        return row["main_file"] if row is not None else MAIN_FILE

    def is_external(self, doc_id: str) -> bool:
        row = self._row(doc_id)
        return bool(row and row["external"])

    def get(self, doc_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._row(doc_id)
            if row is None:
                return None
            if row["kind"] == "visual":
                path = self._package(doc_id) / "paper.json"
                try:
                    return json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    log.exception("Could not read %s", path)
                    return None
            doc, owned = self._read_project(row)
            with self._db:
                self._db.execute("UPDATE papers SET owned = ? WHERE id = ?", (json.dumps(sorted(owned)), doc_id))
            return doc

    # ── Writing ──────────────────────────────────────────────────────────
    def put(self, doc: dict[str, Any]) -> None:
        """Saves a paper from the editor. Raises LibraryError with a reason."""
        doc_id = doc.get("id")
        if not isinstance(doc_id, str) or not ID_PATTERN.match(doc_id):
            raise LibraryError("The paper has no valid id.")
        kind = doc.get("kind") if doc.get("kind") in {"visual", "latex"} else "visual"
        with self._lock:
            row = self._row(doc_id)
            # Switching editors rewrites the paper in the other form, so the
            # version before it is always kept (PRD §48), not only every 10 min.
            self._snapshot_if_due(doc_id, row, force=row is not None and row["kind"] != kind)
            if kind == "visual":
                self._put_visual(doc, row)
            else:
                self._put_project(doc, row)

    def remove(self, doc_id: str) -> None:
        """Takes a paper out of the library. Its files go to Backups/, except a
        folder opened from disk, which is left exactly where it is."""
        with self._lock:
            row = self._row(doc_id)
            if row is None:
                return
            stamp = time.strftime("%Y%m%dT%H%M%S")
            trash = self.workspace.backups / doc_id / f"removed-{stamp}"
            package = self._package(doc_id)
            if package.exists():
                (trash / "package").parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(package), str(trash / "package"))
            if row["location"] and not row["external"]:
                folder = Path(row["location"])
                if folder.exists() and folder.is_relative_to(self.workspace.projects):
                    (trash / "project").parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(folder), str(trash / "project"))
            with self._db:
                self._db.execute("DELETE FROM papers WHERE id = ?", (doc_id,))

    def open_project_folder(self, folder: Path, doc_id: str) -> str:
        """Registers a LaTeX project folder to edit in place; returns its id."""
        folder = folder.expanduser().resolve()
        if not folder.is_dir():
            raise LibraryError(f"“{folder}” is not a folder.")
        main = find_main_file(folder)
        if main is None:
            raise LibraryError("This folder has no LaTeX file with \\documentclass, so there is no paper to open.")
        root = main.parent
        with self._lock:
            # The paper is kept at its main file's folder, which may be inside
            # the folder picked; either one means it is already open. A paper
            # switched to the visual editor still remembers its folder.
            for row in self._db.execute("SELECT id, location FROM papers WHERE location != ''"):
                if Path(row["location"]) in {folder, root}:
                    return row["id"]
        source = main.read_text(encoding="utf-8", errors="replace")
        now = int(time.time() * 1000)
        meta = {"settings": {}, "template": "latex-project"}
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO papers (id, kind, title, template, created, updated, excerpt, location, external, main_file, meta, owned)"
                " VALUES (?, 'latex', ?, 'latex-project', ?, ?, ?, ?, 1, ?, ?, '[]')",
                (doc_id, title_of_source(source) or root.name, now, now, latex_excerpt(source), str(root), main.name, json.dumps(meta)),
            )
        return doc_id

    # ── Version history ──────────────────────────────────────────────────
    def snapshots(self, doc_id: str) -> list[Snapshot]:
        folder = self.workspace.backups / doc_id / "versions"
        found: list[Snapshot] = []
        if folder.is_dir():
            for path in sorted(folder.glob("*.json"), key=_snapshot_order, reverse=True):
                try:
                    title = json.loads(path.read_text(encoding="utf-8")).get("title", "")
                except (OSError, ValueError):
                    continue
                found.append(Snapshot(path.stem, path.stat().st_mtime, title))
        return found

    def snapshot_document(self, doc_id: str, name: str) -> dict[str, Any] | None:
        if not re.fullmatch(r"[0-9T]{15}(-\d+)?", name):
            return None
        path = self.workspace.backups / doc_id / "versions" / f"{name}.json"
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def save_snapshot(self, doc_id: str) -> str | None:
        """Keeps the current version of a paper; returns the snapshot name."""
        with self._lock:
            doc = self.get(doc_id)
            if doc is None:
                return None
            return self._write_snapshot(doc_id, doc)

    def restore(self, doc_id: str, name: str) -> None:
        snapshot = self.snapshot_document(doc_id, name)
        if snapshot is None:
            raise LibraryError("That version is no longer available.")
        with self._lock:
            # The version being replaced becomes a version itself.
            self.save_snapshot(doc_id)
            snapshot["updatedAt"] = int(time.time() * 1000)
            self.put(snapshot)

    # ── Internals ────────────────────────────────────────────────────────
    def _row(self, doc_id: str) -> sqlite3.Row | None:
        if not isinstance(doc_id, str) or not ID_PATTERN.match(doc_id):
            return None
        with self._lock:
            return self._db.execute("SELECT * FROM papers WHERE id = ?", (doc_id,)).fetchone()

    def _package(self, doc_id: str) -> Path:
        return self.workspace.documents / f"{doc_id}.rec"

    def _upsert(self, doc: dict[str, Any], *, kind: str, excerpt: str, location: str, external: int, main_file: str, meta: dict[str, Any], owned: list[str]) -> None:
        now = int(time.time() * 1000)
        title = doc.get("title") if isinstance(doc.get("title"), str) and doc.get("title", "").strip() else "Untitled paper"
        with self._db:
            self._db.execute(
                """INSERT INTO papers (id, kind, title, template, created, updated, excerpt, location, external, main_file, meta, owned)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET kind = excluded.kind, title = excluded.title, template = excluded.template,
                     updated = excluded.updated, excerpt = excluded.excerpt, location = excluded.location,
                     external = excluded.external, main_file = excluded.main_file, meta = excluded.meta, owned = excluded.owned""",
                (
                    doc["id"],
                    kind,
                    title,
                    doc.get("template") if isinstance(doc.get("template"), str) else "blank",
                    int(doc.get("createdAt") or now),
                    int(doc.get("updatedAt") or now),
                    excerpt,
                    location,
                    external,
                    main_file,
                    json.dumps(meta),
                    json.dumps(sorted(owned)),
                ),
            )

    def _put_visual(self, doc: dict[str, Any], row: sqlite3.Row | None) -> None:
        if row is not None and row["kind"] == "latex":
            # The paper was switched from LaTeX to visual. Its project folder
            # stays on disk as it was; the visual paper gets its own package.
            log.info("Paper %s switched to the visual editor; %s is kept", doc["id"], row["location"])
        package = self._package(doc["id"])
        payload = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        _write_if_changed(package / "paper.json", payload)
        self._write_canonical(package, doc)
        # A paper switched from LaTeX keeps its project folder on record, so
        # switching back writes to the same folder (in place, for Git users).
        self._upsert(
            doc,
            kind="visual",
            excerpt=plain_text(doc.get("content")),
            location=row["location"] if row is not None else "",
            external=row["external"] if row is not None else 0,
            main_file=row["main_file"] if row is not None else MAIN_FILE,
            meta={},
            owned=json.loads(row["owned"] or "[]") if row is not None else [],
        )

    def _write_canonical(self, package: Path, doc: dict[str, Any]) -> None:
        """The canonical model beside the editor JSON (PRD: paper.rec/document.json)."""
        try:
            from .engine.tiptap import from_paper

            model = from_paper(doc)
            _write_if_changed(package / "document.json", json.dumps(model.to_json(), ensure_ascii=False, indent=1).encode("utf-8"))
        except Exception:  # noqa: BLE001 - the editor's save must not fail because of the derived copy
            log.exception("Could not derive the canonical document for %s", doc.get("id"))

    def _put_project(self, doc: dict[str, Any], row: sqlite3.Row | None) -> None:
        external = bool(row is not None and row["external"])
        if row is not None and row["location"]:
            folder = Path(row["location"])
            main_file = row["main_file"]
            previous_owned = set(json.loads(row["owned"] or "[]"))
        else:
            base = slug(str(doc.get("title") or "paper"))
            folder = self.workspace.projects / f"{base}-{doc['id'][:8]}"
            main_file = MAIN_FILE
            previous_owned = set()
        folder.mkdir(parents=True, exist_ok=True)

        files = doc.get("files") if isinstance(doc.get("files"), list) else []
        assets = doc.get("assets") if isinstance(doc.get("assets"), list) else []
        planned: dict[PurePosixPath, bytes] = {safe_relative_path(main_file): str(doc.get("source") or "").encode("utf-8")}
        for entry in files:
            if not isinstance(entry, dict) or not isinstance(entry.get("content"), str):
                continue
            planned[safe_relative_path(entry.get("name", ""))] = entry["content"].encode("utf-8")
        for entry in assets:
            if not isinstance(entry, dict):
                continue
            name = safe_relative_path(entry.get("name", ""))
            found = self.assets.read(str(entry.get("dataUrl") or ""))
            if found is None:
                log.warning("Skipping figure %s: its data is not available", name)
                continue
            planned[name] = found[1]

        total = sum(len(data) for data in planned.values())
        if total > MAX_PROJECT_BYTES:
            raise LibraryError("This project is larger than 250 MB and was not saved.")
        for relative, data in planned.items():
            _write_if_changed(_inside(folder, relative), data)

        names = {path.as_posix() for path in planned}
        removed = previous_owned - names
        if removed:
            stamp = time.strftime("%Y%m%dT%H%M%S")
            for name in sorted(removed):
                try:
                    relative = safe_relative_path(name)
                    source = _inside(folder, relative)
                except LibraryError:
                    continue
                if source.is_file():
                    target = self.workspace.backups / doc["id"] / f"removed-files-{stamp}" / Path(*relative.parts)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(source), str(target))

        meta = {key: value for key, value in doc.items() if key not in {"source", "files", "assets"}}
        self._upsert(
            doc,
            kind="latex",
            excerpt=latex_excerpt(str(doc.get("source") or "")),
            location=str(folder),
            external=1 if external else 0,
            main_file=main_file,
            meta=meta,
            owned=sorted(names),
        )

    def _read_project(self, row: sqlite3.Row) -> tuple[dict[str, Any], set[str]]:
        folder = Path(row["location"])
        meta: dict[str, Any] = json.loads(row["meta"] or "{}")
        main_name = row["main_file"]
        main_path = folder / main_name
        try:
            source = main_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            source = ""
        files: list[dict[str, str]] = []
        assets: list[dict[str, Any]] = []
        owned = {main_name}
        total = 0
        if folder.is_dir():
            for path in _project_files(folder):
                relative = path.relative_to(folder).as_posix()
                if relative == main_name:
                    continue
                try:
                    size = path.stat().st_size
                except OSError:
                    continue
                extension = path.suffix.lower().lstrip(".")
                limit = MAX_TEXT_BYTES if extension in TEXT_EXTENSIONS else MAX_BINARY_BYTES
                if size > limit or total + size > MAX_PROJECT_BYTES:
                    log.warning("Skipping %s: too large", path)
                    continue
                total += size
                if extension in TEXT_EXTENSIONS:
                    files.append({"name": relative, "content": path.read_text(encoding="utf-8", errors="replace")})
                elif extension in IMAGE_EXTENSIONS:
                    data = path.read_bytes()
                    if sniff_image(data) is None:
                        continue
                    assets.append({"name": relative, "type": IMAGE_TYPES.get(sniff_image(data) or "png", "image/png"), "dataUrl": self.assets.put(data), "size": size})
                else:
                    media_type = FIGURE_TYPES[extension]
                    assets.append({"name": relative, "type": media_type, "dataUrl": data_url(media_type, path.read_bytes()), "size": size})
                owned.add(relative)
        doc = {
            **meta,
            "id": row["id"],
            "title": row["title"],
            "kind": "latex",
            "template": row["template"],
            "createdAt": row["created"],
            "updatedAt": max(row["updated"], int(main_path.stat().st_mtime * 1000) if main_path.exists() else 0),
            "source": source,
            "files": files,
            "assets": assets,
        }
        return doc, owned

    def _snapshot_if_due(self, doc_id: str, row: sqlite3.Row | None, *, force: bool = False) -> None:
        """Before a save, keeps the version on disk if the last snapshot is old,
        so autosave never immediately overwrites the only recoverable copy."""
        if row is None:
            return
        folder = self.workspace.backups / doc_id / "versions"
        latest = max((path.stat().st_mtime for path in folder.glob("*.json")), default=0.0) if folder.is_dir() else 0.0
        if not force and time.time() - latest < SNAPSHOT_INTERVAL:
            return
        current = self.get(doc_id)
        if current is not None:
            self._write_snapshot(doc_id, current)

    def _write_snapshot(self, doc_id: str, doc: dict[str, Any]) -> str:
        folder = self.workspace.backups / doc_id / "versions"
        folder.mkdir(parents=True, exist_ok=True)
        name = time.strftime("%Y%m%dT%H%M%S")
        path = folder / f"{name}.json"
        counter = 1
        while path.exists():
            path = folder / f"{name}-{counter}.json"
            counter += 1
        _write_atomic(path, json.dumps(doc, ensure_ascii=False).encode("utf-8"))
        kept = sorted(folder.glob("*.json"), key=_snapshot_order)
        for old in kept[:-SNAPSHOTS_KEPT]:
            old.unlink(missing_ok=True)
        return path.stem

