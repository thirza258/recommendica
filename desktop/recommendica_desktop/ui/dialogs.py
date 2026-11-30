"""Dialogs and report rendering for the main window."""

from __future__ import annotations

import difflib
import html
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from PyQt6.QtCore import QSettings, Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..library import DocumentLibrary, LibraryError
from ..paths import Workspace

ICONS = {"error": "✗", "warning": "⚠", "info": "ℹ"}
STATUS = {"ok": ("✓", "#15803d"), "preserved": ("⚠ preserved", "#b45309"), "changed": ("✗", "#b91c1c")}

TARGETS = [
    ("docx", "Word document (.docx)"),
    ("md", "Markdown (.md)"),
    ("latex-folder", "LaTeX project folder"),
    ("pdf", "PDF"),
]


# ── Convert ─────────────────────────────────────────────────────────────────


@dataclass
class ConvertRequest:
    source: str  # "current" or "file"
    path: str
    target: str


class ConvertDialog(QDialog):
    """PRD §15: choose what to convert and into what."""

    def __init__(self, parent: QWidget | None, *, has_current: bool) -> None:
        super().__init__(parent)
        self.setWindowTitle("Convert Document")
        self.setMinimumWidth(520)
        self.source = QComboBox()
        if has_current:
            self.source.addItem("The open paper", "current")
        self.source.addItem("A file on disk…", "file")
        self.path = QLineEdit()
        self.path.setPlaceholderText("paper.tex, project.zip, thesis.docx or notes.md")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        path_row = QHBoxLayout()
        path_row.addWidget(self.path, 1)
        path_row.addWidget(browse)
        self.path_widget = QWidget()
        self.path_widget.setLayout(path_row)
        path_row.setContentsMargins(0, 0, 0, 0)

        self.target = QComboBox()
        for value, label in TARGETS:
            self.target.addItem(label, value)

        guarantees = QLabel(
            "Equations, citations, cross-references and LaTeX that a format cannot show are always kept: "
            "as Word equations, Word citations and fields, or as LaTeX source text. A report lists every approximation."
        )
        guarantees.setWordWrap(True)
        guarantees.setStyleSheet("color: palette(placeholder-text);")

        form = QFormLayout()
        form.addRow("From:", self.source)
        form.addRow("", self.path_widget)
        form.addRow("To:", self.target)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        convert = buttons.addButton("Convert", QDialogButtonBox.ButtonRole.AcceptRole)
        convert.setDefault(True)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(guarantees)
        layout.addWidget(buttons)
        self.source.currentIndexChanged.connect(self._update)
        self._update()

    def _update(self) -> None:
        self.path_widget.setVisible(self.source.currentData() == "file")

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a document", str(Path.home()), "Documents (*.docx *.md *.markdown *.txt *.tex *.zip);;All files (*)")
        if path:
            self.path.setText(path)

    def _accept(self) -> None:
        if self.source.currentData() == "file" and not Path(self.path.text()).is_file():
            QMessageBox.warning(self, "Convert", "Choose a file to convert.")
            return
        self.accept()

    def request(self) -> ConvertRequest:
        return ConvertRequest(self.source.currentData(), self.path.text(), self.target.currentData())


# ── Version history ─────────────────────────────────────────────────────────


def _document_text(doc: dict[str, Any] | None) -> list[str]:
    """Comparable lines of a saved paper: the LaTeX source, or the text of
    each visual block."""
    if not doc:
        return []
    if doc.get("kind") == "latex":
        lines = str(doc.get("source") or "").splitlines()
        for entry in doc.get("files") or []:
            if isinstance(entry, dict) and str(entry.get("name", "")).endswith((".tex", ".bib")):
                lines += [f"── {entry['name']} ──", *str(entry.get("content") or "").splitlines()]
        return lines
    from ..engine.model import block_inlines, inline_text
    from ..engine.tiptap import from_paper

    try:
        model = from_paper(doc)
    except ValueError:
        return []
    lines = [inline_text(model.metadata.title)]
    for block in model.walk_blocks():
        text = inline_text(block_inlines(block)) or getattr(block, "latex", "") or getattr(block, "source", "")
        if text:
            lines.append(text)
    return lines


class HistoryDialog(QDialog):
    """PRD §35: local snapshots, with restore and compare."""

    def __init__(self, library: DocumentLibrary, doc_id: str, on_restored: Callable[[], None], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.library = library
        self.doc_id = doc_id
        self.on_restored = on_restored
        self.setWindowTitle("Version History")
        self.resize(900, 560)
        self.versions = QListWidget()
        self.versions.currentItemChanged.connect(lambda *_: self._compare())
        self.diff = QTextBrowser()
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.versions)
        splitter.addWidget(self.diff)
        splitter.setSizes([260, 640])

        save = QPushButton("Save Version Now")
        save.clicked.connect(self._save)
        restore = QPushButton("Restore This Version…")
        restore.clicked.connect(self._restore)
        export = QPushButton("Export Version…")
        export.clicked.connect(self._export)
        folder = QPushButton("Show Backups Folder")
        folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(library.workspace.backups / doc_id))))
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        for button in (save, restore, export, folder):
            buttons.addWidget(button)
        buttons.addStretch(1)
        buttons.addWidget(close)

        note = QLabel("A version is kept automatically before saving when the last one is more than ten minutes old, and before every restore.")
        note.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(note)
        layout.addWidget(splitter, 1)
        layout.addLayout(buttons)
        self._load()

    def _load(self) -> None:
        self.versions.clear()
        for snapshot in self.library.snapshots(self.doc_id):
            stamp = datetime.fromtimestamp(snapshot.created).strftime("%d %b %Y, %H:%M")
            item = QListWidgetItem(f"{stamp}\n{snapshot.title}")
            item.setData(Qt.ItemDataRole.UserRole, snapshot.name)
            self.versions.addItem(item)
        if self.versions.count():
            self.versions.setCurrentRow(0)
        else:
            self.diff.setHtml("<p>No earlier versions yet. Use <b>Save Version Now</b> to keep one.</p>")

    def _selected(self) -> str | None:
        item = self.versions.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _compare(self) -> None:
        name = self._selected()
        if not name:
            return
        old = _document_text(self.library.snapshot_document(self.doc_id, name))
        new = _document_text(self.library.get(self.doc_id))
        lines = list(difflib.unified_diff(old, new, "this version", "current paper", lineterm="", n=2))
        if not lines:
            self.diff.setHtml("<p>This version is the same as the current paper.</p>")
            return
        rows = []
        for line in lines[:4000]:
            color = "#15803d" if line.startswith("+") and not line.startswith("+++") else "#b91c1c" if line.startswith("-") and not line.startswith("---") else "#64748b" if line.startswith("@@") else "inherit"
            rows.append(f'<div style="color:{color};white-space:pre-wrap">{html.escape(line)}</div>')
        self.diff.setHtml(f'<div style="font-family:Menlo,Consolas,monospace;font-size:12px">{"".join(rows)}</div>')

    def _save(self) -> None:
        self.library.save_snapshot(self.doc_id)
        self._load()

    def _restore(self) -> None:
        name = self._selected()
        if not name:
            return
        answer = QMessageBox.question(self, "Restore version", "Replace the current paper with this version?\n\nThe current paper is kept as a version first, so you can go back.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.library.restore(self.doc_id, name)
        except (LibraryError, OSError) as error:
            QMessageBox.warning(self, "Restore version", str(error))
            return
        self.on_restored()
        self._load()

    def _export(self) -> None:
        name = self._selected()
        doc = self.library.snapshot_document(self.doc_id, name) if name else None
        if not doc:
            return
        suffix = ".tex" if doc.get("kind") == "latex" else ".json"
        path, _ = QFileDialog.getSaveFileName(self, "Export version", str(Path.home() / f"{doc.get('title', 'paper')} ({name}){suffix}"))
        if not path:
            return
        if suffix == ".tex":
            Path(path).write_text(str(doc.get("source") or ""), encoding="utf-8")
        else:
            Path(path).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")


# ── Settings ────────────────────────────────────────────────────────────────


class SettingsDialog(QDialog):
    def __init__(self, settings: QSettings, workspace: Workspace, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Settings")
        self.setMinimumWidth(520)
        self.engine = QComboBox()
        for name in ("pdflatex", "xelatex", "lualatex"):
            self.engine.addItem(name, name)
        self.engine.setCurrentIndex(max(0, self.engine.findData(settings.value("compile/engine", "pdflatex", str))))
        self.bibliography = QComboBox()
        for value, label in (("auto", "Automatic (Biber for biblatex, else BibTeX)"), ("bibtex", "BibTeX"), ("biber", "Biber"), ("none", "None")):
            self.bibliography.addItem(label, value)
        self.bibliography.setCurrentIndex(max(0, self.bibliography.findData(settings.value("compile/bibliography", "auto", str))))
        self.latexmk = QCheckBox("Use latexmk when it is installed")
        self.latexmk.setChecked(bool(settings.value("compile/latexmk", True, bool)))
        self.timeout = QSpinBox()
        self.timeout.setRange(20, 1800)
        self.timeout.setSuffix(" s")
        self.timeout.setValue(int(settings.value("compile/timeout", 180, int)))
        self.tex_bin = QLineEdit(settings.value("tex/bin", "", str))
        self.tex_bin.setPlaceholderText("Found automatically (PATH, /Library/TeX/texbin, TeX Live, MiKTeX)")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        bin_row = QHBoxLayout()
        bin_row.addWidget(self.tex_bin, 1)
        bin_row.addWidget(browse)

        shell = QLabel("Shell escape (\\write18) is always off: imported projects are treated as untrusted.")
        shell.setWordWrap(True)
        where = QLabel(f"<code>{html.escape(str(workspace.root))}</code><br>Set the <code>RECOMMENDICA_HOME</code> environment variable to use another folder.")
        where.setWordWrap(True)
        where.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        form = QFormLayout()
        form.addRow("LaTeX engine:", self.engine)
        form.addRow("Bibliography:", self.bibliography)
        form.addRow("", self.latexmk)
        form.addRow("Time limit:", self.timeout)
        form.addRow("TeX bin folder:", bin_row)
        form.addRow("", shell)
        form.addRow("Workspace:", where)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "TeX bin folder", self.tex_bin.text() or "/")
        if folder:
            self.tex_bin.setText(folder)

    def _save(self) -> None:
        self.settings.setValue("compile/engine", self.engine.currentData())
        self.settings.setValue("compile/bibliography", self.bibliography.currentData())
        self.settings.setValue("compile/latexmk", self.latexmk.isChecked())
        self.settings.setValue("compile/timeout", self.timeout.value())
        self.settings.setValue("tex/bin", self.tex_bin.text().strip())
        self.accept()


# ── Reports ─────────────────────────────────────────────────────────────────


def _diagnostics_html(items: list[dict[str, Any]]) -> str:
    if not items:
        return "<p>Nothing was approximated.</p>"
    rows = []
    for item in items:
        location = ""
        if item.get("source") or item.get("location"):
            line = (item.get("location") or {}).get("line")
            location = f' <span style="color:#64748b">{html.escape(str(item.get("source") or ""))}{":" + str(line) if line else ""}</span>'
        rows.append(f"<li>{ICONS.get(item.get('severity', 'info'), '•')} {html.escape(str(item.get('message', '')))}{location}</li>")
    return f"<ul>{''.join(rows)}</ul>"


def report_html(report: dict[str, Any]) -> str:
    parts = [f"<h3>{html.escape(report.get('format') or 'Conversion report')}</h3>"]
    parts.append(f"<p><b>Input:</b> {html.escape(str(report.get('input') or report.get('title') or ''))}")
    if report.get("output"):
        url = QUrl.fromLocalFile(report["output"]).toString()
        parts.append(f"<br><b>Output:</b> <a href=\"{html.escape(url)}\">{html.escape(report['output'])}</a>")
    parts.append("</p>")
    stats = report.get("statistics") or {}
    if stats:
        cells = "".join(f"<tr><td>{html.escape(name)}</td><td align='right'>{value}</td></tr>" for name, value in stats.items())
        parts.append(f"<table cellpadding='3'><tr><th align='left'>Statistics</th><th></th></tr>{cells}</table>")
    fidelity = report.get("fidelity")
    if fidelity:
        rows = []
        for row in fidelity:
            mark, color = STATUS.get(row.get("status", ""), ("?", "inherit"))
            rows.append(f"<tr><td>{html.escape(row['category'])}</td><td style='color:{color}'>{mark}</td><td style='color:#64748b'>{html.escape(row.get('detail', ''))}</td></tr>")
        parts.append(f"<h4>Conversion fidelity</h4><table cellpadding='3'>{''.join(rows)}</table>")
    parts.append("<h4>Notes</h4>" + _diagnostics_html(report.get("diagnostics") or []))
    return "".join(parts)


def compile_html(result: dict[str, Any]) -> str:
    status = "✓ Compiled" if result.get("ok") else ("⚠ Compiled with errors" if result.get("pdf") else "✗ Compilation failed")
    parts = [f"<h3>{status}</h3><p>{result.get('seconds', 0)} s"]
    if result.get("pdf"):
        url = QUrl.fromLocalFile(result["pdf"]).toString()
        parts.append(f' · <a href="{html.escape(url)}">Open PDF</a>')
    parts.append("</p>")
    parts.append(_diagnostics_html(result.get("diagnostics") or []))
    if result.get("commands"):
        parts.append("<p style='color:#64748b'>" + "<br>".join(html.escape(command) for command in result["commands"]) + "</p>")
    log = str(result.get("log") or "")
    tail = "\n".join(log.splitlines()[-200:])
    parts.append(f"<details><summary>Log</summary><pre style='font-size:11px'>{html.escape(tail)}</pre></details>")
    return "".join(parts)
