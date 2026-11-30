"""Papers on disk: packages, project folders, versions and path safety."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from conftest import PNG, visual_paper
from recommendica_desktop.assets import AssetStore, data_url
from recommendica_desktop.library import DocumentLibrary, LibraryError, find_main_file, safe_relative_path, title_of_source
from recommendica_desktop.paths import Workspace

PAPER_ID = "0d9c1a52-6f0e-4b8e-9a51-7a2f3c9e1b10"
MAIN = "\\documentclass{article}\n\\title{A Project \\\\ on Disk}\n\\begin{document}\n\\maketitle\nHello.\n\\end{document}\n"


@pytest.fixture
def library(tmp_path: Path) -> DocumentLibrary:
    workspace = Workspace(tmp_path / "workspace")
    return DocumentLibrary(workspace, AssetStore(workspace.assets))


def visual_doc(**changes) -> dict:
    doc = {"id": PAPER_ID, "kind": "visual", "title": "Retrieval Practice", "template": "blank", "createdAt": 1, "updatedAt": 2, "content": visual_paper(), "bib": "", "settings": {}}
    doc.update(changes)
    return doc


def latex_doc(**changes) -> dict:
    doc = {
        "id": PAPER_ID,
        "kind": "latex",
        "title": "Project Paper",
        "template": "blank",
        "createdAt": 1,
        "updatedAt": 2,
        "source": MAIN,
        "files": [{"name": "references.bib", "content": "@misc{a, title={A}}"}, {"name": "sections/intro.tex", "content": "Intro."}],
        "assets": [{"name": "figures/pixels.png", "dataUrl": data_url("image/png", PNG)}],
    }
    doc.update(changes)
    return doc


# ── Visual papers ───────────────────────────────────────────────────────────


def test_visual_paper_is_a_package_with_the_canonical_document(library):
    library.put(visual_doc())
    package = library.workspace.documents / f"{PAPER_ID}.rec"
    assert json.loads((package / "paper.json").read_text())["title"] == "Retrieval Practice"
    canonical = json.loads((package / "document.json").read_text())
    assert canonical["schema"] == "recommendica.document/1"
    assert canonical["metadata"]["title"]
    assert library.get(PAPER_ID)["content"] == visual_paper()
    [summary] = library.summaries()
    assert summary["kind"] == "visual" and summary["title"] == "Retrieval Practice"
    assert summary["excerpt"].startswith("Retrieval Practice in Introductory Courses")


def test_ids_from_the_page_are_checked(library):
    for bad in ["", "../../etc", "a/b/c/d/e/f", "x" * 80, None]:
        with pytest.raises(LibraryError):
            library.put(visual_doc(id=bad))
    assert library.get("../../etc") is None


# ── LaTeX papers ────────────────────────────────────────────────────────────


def test_latex_paper_is_a_plain_project_folder(library):
    library.put(latex_doc())
    folder = library.location(PAPER_ID)
    assert folder.parent == library.workspace.projects and folder.name.startswith("project-paper-")
    assert (folder / "main.tex").read_text() == MAIN
    assert (folder / "references.bib").is_file() and (folder / "sections" / "intro.tex").read_text() == "Intro."
    assert (folder / "figures" / "pixels.png").read_bytes() == PNG
    doc = library.get(PAPER_ID)
    assert doc["source"] == MAIN
    assert sorted(entry["name"] for entry in doc["files"]) == ["references.bib", "sections/intro.tex"]
    [asset] = doc["assets"]
    assert asset["name"] == "figures/pixels.png" and asset["dataUrl"].startswith("/api/v1/assets/")


def test_files_the_editor_drops_are_kept_in_backups(library):
    library.put(latex_doc())
    library.get(PAPER_ID)
    library.put(latex_doc(files=[{"name": "references.bib", "content": "@misc{a, title={A}}"}]))
    folder = library.location(PAPER_ID)
    assert not (folder / "sections" / "intro.tex").exists()
    [kept] = list((library.workspace.backups / PAPER_ID).glob("removed-files-*/sections/intro.tex"))
    assert kept.read_text() == "Intro."


@pytest.mark.parametrize("name", ["../escape.tex", "/etc/passwd", ".git/config", "sections/../../x.tex", "a\\b.tex", "C:/x.tex", "", "dir/.hidden"])
def test_file_names_that_could_escape_are_refused(library, tmp_path, name):
    with pytest.raises(LibraryError):
        safe_relative_path(name)
    with pytest.raises(LibraryError):
        library.put(latex_doc(files=[{"name": name, "content": "owned"}]))
    assert not (tmp_path / "escape.tex").exists() and not (tmp_path / "x.tex").exists()


def test_a_folder_is_edited_in_place(library, tmp_path):
    folder = tmp_path / "my-paper"
    (folder / "figures").mkdir(parents=True)
    (folder / "main.tex").write_text(MAIN)
    (folder / "refs.bib").write_text("@misc{b, title={B}}")
    (folder / "figures" / "plot.png").write_bytes(PNG)
    (folder / ".git").mkdir()
    (folder / ".git" / "HEAD").write_text("ref: refs/heads/main")

    doc_id = library.open_project_folder(folder, PAPER_ID)
    assert doc_id == PAPER_ID and library.is_external(PAPER_ID)
    assert library.summaries()[0]["title"] == "A Project on Disk"
    doc = library.get(PAPER_ID)
    assert [entry["name"] for entry in doc["files"]] == ["refs.bib"]
    assert [entry["name"] for entry in doc["assets"]] == ["figures/plot.png"]

    library.put({**doc, "source": MAIN.replace("Hello.", "Hello, edited.")})
    assert "Hello, edited." in (folder / "main.tex").read_text()
    assert (folder / "refs.bib").read_text() == "@misc{b, title={B}}"
    assert (folder / ".git" / "HEAD").is_file()

    # Opening the same folder again finds the same paper.
    assert library.open_project_folder(folder, "11111111-2222-3333-4444-555555555555") == PAPER_ID
    # Removing it from the library leaves the person's folder alone.
    library.remove(PAPER_ID)
    assert (folder / "main.tex").is_file() and library.get(PAPER_ID) is None


def test_links_that_leave_the_project_are_not_read(library, tmp_path):
    """An untrusted folder can link refs.bib to a key file elsewhere."""
    (tmp_path / "private").mkdir()
    (tmp_path / "private" / "credentials.txt").write_text("SECRET")
    (tmp_path / "private" / "other.tex").write_text(MAIN.replace("Hello.", "Outside."))
    folder = tmp_path / "cloned"
    (folder / "figures").mkdir(parents=True)
    (folder / "main.tex").write_text(MAIN)
    (folder / "refs.bib").write_text("@misc{a}")
    (folder / "notes.txt").symlink_to(tmp_path / "private" / "credentials.txt")
    (folder / "same.bib").symlink_to(folder / "refs.bib")  # stays inside: fine
    (folder / "linked").symlink_to(tmp_path / "private", target_is_directory=True)
    library.open_project_folder(folder, PAPER_ID)
    doc = library.get(PAPER_ID)
    assert sorted(entry["name"] for entry in doc["files"]) == ["refs.bib", "same.bib"]
    assert "SECRET" not in json.dumps(doc)

    # A main file that is a link out of the folder is not a paper here.
    other = tmp_path / "only-link"
    other.mkdir()
    (other / "main.tex").symlink_to(tmp_path / "private" / "other.tex")
    with pytest.raises(LibraryError, match="documentclass"):
        library.open_project_folder(other, "11111111-2222-3333-4444-555555555555")


def test_a_main_file_in_a_subfolder_is_found_once(library, tmp_path):
    folder = tmp_path / "thesis"
    (folder / "src").mkdir(parents=True)
    (folder / "src" / "thesis.tex").write_text(MAIN)
    (folder / "src" / "chapter.tex").write_text("\\documentclass{standalone}\\begin{document}x\\end{document}")
    assert find_main_file(folder) == folder / "src" / "thesis.tex"
    first = library.open_project_folder(folder, PAPER_ID)
    assert library.main_file(first) == "thesis.tex"
    assert library.open_project_folder(folder, "11111111-2222-3333-4444-555555555555") == first
    assert library.open_project_folder(folder / "src", "11111111-2222-3333-4444-555555555556") == first


def test_a_folder_without_latex_is_refused(library, tmp_path):
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "readme.txt").write_text("no paper here")
    with pytest.raises(LibraryError, match="documentclass"):
        library.open_project_folder(tmp_path / "notes", PAPER_ID)


def test_switching_editors_keeps_the_project_folder(library):
    library.put(latex_doc())
    folder = library.location(PAPER_ID)
    library.put(visual_doc())
    assert library.location(PAPER_ID) == library.workspace.documents / f"{PAPER_ID}.rec"
    library.put(latex_doc(source=MAIN.replace("Hello.", "Back again.")))
    assert library.location(PAPER_ID) == folder
    assert "Back again." in (folder / "main.tex").read_text()


def test_switching_editors_always_keeps_the_version_before(library):
    library.put(latex_doc())
    library.save_snapshot(PAPER_ID)  # a recent snapshot: autosave would not take another
    library.put(visual_doc())
    kinds = [library.snapshot_document(PAPER_ID, snapshot.name).get("kind") for snapshot in library.snapshots(PAPER_ID)]
    assert kinds == ["latex", "latex"]
    library.put(latex_doc(source=MAIN.replace("Hello.", "Again.")))
    assert library.snapshot_document(PAPER_ID, library.snapshots(PAPER_ID)[0].name)["kind"] == "visual"


def test_title_comes_from_the_source():
    assert title_of_source("% \\title{Not this}\n\\title[Short]{Long \\emph{Title}\\thanks{Funded}}") == "Long Title"


# ── Versions and removal ────────────────────────────────────────────────────


def test_versions_can_be_saved_compared_and_restored(library):
    library.put(visual_doc(title="First"))
    first = library.save_snapshot(PAPER_ID)
    library.put(visual_doc(title="Second"))
    second = library.save_snapshot(PAPER_ID)
    assert [snapshot.name for snapshot in library.snapshots(PAPER_ID)][:2] == [second, first]
    assert library.snapshot_document(PAPER_ID, first)["title"] == "First"
    assert library.snapshot_document(PAPER_ID, "../../index") is None

    library.restore(PAPER_ID, first)
    assert library.get(PAPER_ID)["title"] == "First"
    # The version that was replaced is itself kept, newest first.
    assert library.snapshot_document(PAPER_ID, library.snapshots(PAPER_ID)[0].name)["title"] == "Second"


def test_autosave_keeps_the_previous_version_when_it_is_old(library, monkeypatch):
    library.put(visual_doc(title="Morning"))
    assert library.snapshots(PAPER_ID) == []
    later = time.time() + 11 * 60
    monkeypatch.setattr(time, "time", lambda: later)
    library.put(visual_doc(title="Afternoon"))
    [snapshot] = library.snapshots(PAPER_ID)
    assert snapshot.title == "Morning"


def test_removed_papers_go_to_backups(library):
    library.put(visual_doc())
    library.put(latex_doc(id="22222222-3333-4444-5555-666666666666"))
    project = library.location("22222222-3333-4444-5555-666666666666")
    library.remove(PAPER_ID)
    library.remove("22222222-3333-4444-5555-666666666666")
    assert library.summaries() == []
    assert list((library.workspace.backups / PAPER_ID).glob("removed-*/package/paper.json"))
    assert list((library.workspace.backups / "22222222-3333-4444-5555-666666666666").glob("removed-*/project/main.tex"))
    assert not project.exists()
