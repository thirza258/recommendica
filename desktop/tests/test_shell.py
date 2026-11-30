"""Pieces of the window that do not need a screen."""

from __future__ import annotations


import pytest

pytest.importorskip("PyQt6.QtWebEngineWidgets")

from PyQt6.QtCore import QMimeData, QUrl  # noqa: E402

from conftest import PNG  # noqa: E402
from recommendica_desktop.assets import AssetStore, data_url  # noqa: E402
from recommendica_desktop.library import LibraryError  # noqa: E402
from recommendica_desktop.ui.main_window import documents_in_drop, dropped_paths, write_project  # noqa: E402


def test_dropped_documents_go_to_the_shell_and_pictures_to_the_editor(tmp_path):
    folder = tmp_path / "project"
    folder.mkdir()
    assert documents_in_drop([tmp_path / "paper.docx"]) == [tmp_path / "paper.docx"]
    assert documents_in_drop([folder]) == [folder]
    assert documents_in_drop([tmp_path / "Figure.PNG"]) == []
    assert documents_in_drop([tmp_path / "plot.png", tmp_path / "main.tex"]) == [tmp_path / "plot.png", tmp_path / "main.tex"]


def test_only_drags_of_local_files_count(tmp_path):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(tmp_path / "a.docx")), QUrl("https://example.com/b.docx")])
    assert dropped_paths(mime) == []
    mime.setUrls([QUrl.fromLocalFile(str(tmp_path / "a.docx"))])
    assert dropped_paths(mime) == [tmp_path / "a.docx"]
    assert dropped_paths(QMimeData()) == []


def test_project_export_writes_every_file(tmp_path):
    store = AssetStore(tmp_path / "assets")
    value = {
        "source": "\\documentclass{article}",
        "files": [{"name": "references.bib", "content": "@misc{a}"}, {"name": "sections/intro.tex", "content": "Intro"}],
        "assets": [{"name": "figures/a.png", "dataUrl": data_url("image/png", PNG)}, {"name": "figures/gone.png", "dataUrl": "/api/v1/assets/missing.png"}],
    }
    assert write_project(value, tmp_path / "out", store) == 4
    assert (tmp_path / "out" / "sections" / "intro.tex").read_text() == "Intro"
    assert (tmp_path / "out" / "figures" / "a.png").read_bytes() == PNG


def test_project_export_refuses_names_that_leave_the_folder_before_writing(tmp_path):
    value = {"source": "x", "files": [{"name": "ok.tex", "content": "fine"}, {"name": "../escape.tex", "content": "no"}]}
    with pytest.raises(LibraryError):
        write_project(value, tmp_path / "out", AssetStore(tmp_path / "assets"))
    assert not (tmp_path / "escape.tex").exists()
    assert not (tmp_path / "out" / "main.tex").exists() and not (tmp_path / "out" / "ok.tex").exists()
