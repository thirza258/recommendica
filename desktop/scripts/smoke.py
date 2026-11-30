"""Drives Recommendica Desktop end to end on a throwaway workspace.

Usage::

    .venv/bin/python scripts/smoke.py OUTPUT_DIR [--steps home,project,...]

It starts the real app (window, server, editor page), runs the PRD §54
workflow as far as this computer allows, saves a screenshot after each step
into OUTPUT_DIR, and prints what it checked. Nothing touches ~/Recommendica:
the workspace is a temporary folder.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

OUTPUT = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="recommendica-smoke-"))
OUTPUT.mkdir(parents=True, exist_ok=True)
WORK = Path(tempfile.mkdtemp(prefix="recommendica-smoke-home-"))
os.environ["RECOMMENDICA_HOME"] = str(WORK / "workspace")

PROJECT_TEX = r"""\documentclass{article}
\usepackage{amsmath}
\usepackage{graphicx}
\usepackage{tikz}
\newcommand{\R}{\mathbb{R}}
\title{Retrieval Practice in Introductory Courses}
\author{A. Researcher\\ University of Somewhere}
\begin{document}
\maketitle
\begin{abstract}
We study weekly quizzes and final-exam scores.
\end{abstract}
\section{Introduction}\label{sec:intro}
Retrieval practice improves recall~\cite{roediger2006}. We model scores in Eq.~\eqref{eq:model}.
\begin{equation}
y_i = \beta_0 + \beta_1 q_i + \varepsilon_i, \quad \varepsilon_i \in \R
\label{eq:model}
\end{equation}
\section{Method}\label{sec:method}
Students completed up to ten quizzes.\footnote{Quizzes were optional.}
\begin{tikzpicture}
\draw (0,0) -- (2,1) node[right] {trend};
\end{tikzpicture}
\begin{table}[t]
\centering
\caption{Mean scores by group.}\label{tab:scores}
\begin{tabular}{lrr}
\hline
Group & $n$ & Mean \\
\hline
Few quizzes & 201 & 68.2 \\
Many quizzes & 211 & 74.5 \\
\hline
\end{tabular}
\end{table}
\section{Results}
Table~\ref{tab:scores} shows a difference of $6.3$ points.
\bibliographystyle{plain}
\bibliography{references}
\end{document}
"""

BIB = r"""@article{roediger2006,
  author = {Roediger, Henry L. and Karpicke, Jeffrey D.},
  title = {Test-Enhanced Learning},
  journal = {Psychological Science},
  year = {2006},
  volume = {17},
  pages = {249--255},
  doi = {10.1111/j.1467-9280.2006.01693.x}
}
"""


def main() -> int:
    from PyQt6.QtCore import QCoreApplication, Qt, QTimer
    from PyQt6.QtWidgets import QApplication

    from recommendica_desktop.app import _channel_script
    from recommendica_desktop.assets import AssetStore
    from recommendica_desktop.library import DocumentLibrary
    from recommendica_desktop.paths import default_workspace, web_root
    from recommendica_desktop.server import DesktopServer
    from recommendica_desktop.ui.main_window import MainWindow
    from recommendica_desktop.ui.style import apply_style

    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv[:1])
    app.setOrganizationName("RecommendicaSmoke")
    app.setApplicationName("Recommendica Desktop Smoke")
    workspace = default_workspace().ensure()
    assets = AssetStore(workspace.assets)
    library = DocumentLibrary(workspace, assets)
    server = DesktopServer(web_root(), assets, _channel_script(), preferred_port=47391)
    server.start()
    apply_style(app)
    window = MainWindow(workspace, library, assets, server)
    window.resize(1440, 900)
    window.show()

    project = WORK / "paper-project"
    project.mkdir()
    (project / "main.tex").write_text(PROJECT_TEX, encoding="utf-8")
    (project / "references.bib").write_text(BIB, encoding="utf-8")

    results: dict[str, object] = {"workspace": str(workspace.root), "project": str(project)}
    steps: list[tuple[str, int, callable]] = []

    def shot(name: str) -> None:
        window.grab().save(str(OUTPUT / f"{name}.png"))
        results.setdefault("shots", []).append(str(OUTPUT / f"{name}.png"))

    def js(script: str, store: str) -> None:
        window.page.runJavaScript(script, lambda value: results.__setitem__(store, value))

    def step_home() -> None:
        shot("01-home")

    def step_open_project() -> None:
        window.open_project_folder(str(project))

    def step_latex_open() -> None:
        results["current_id"] = window.current_id
        js("document.querySelector('.cm-editor') ? 'latex-editor' : (document.querySelector('.ProseMirror') ? 'visual-editor' : 'none')", "editor_after_open")
        js("document.querySelectorAll('.write-preview .paper-sheet, .latex-preview, [aria-label=\"Rendered preview\"] *').length", "preview_nodes")
        shot("02-latex-project")

    def step_to_visual() -> None:
        window.switch_mode("visual")

    def step_visual() -> None:
        js("document.querySelector('.ProseMirror') ? 'visual-editor' : 'none'", "editor_after_switch")
        js("(document.querySelector('.ProseMirror')||{innerText:''}).innerText.slice(0,400)", "visual_text")
        js("(document.querySelector('.write-save-state')||{textContent:''}).textContent.trim()", "save_label")
        shot("03-visual")

    def step_edit() -> None:
        # Type into the first paragraph of the visual editor, like a person.
        window.page.runJavaScript(
            """(function(){var p=[...document.querySelectorAll('.ProseMirror p')].find(e=>/Retrieval practice/.test(e.textContent));
            if(!p)return false;var r=document.createRange();r.selectNodeContents(p);r.collapse(false);
            var s=getSelection();s.removeAllRanges();s.addRange(r);document.execCommand('insertText',false,' Edited on the desktop.');return true})()""",
            lambda value: results.__setitem__("edited", value),
        )

    def step_back_to_latex() -> None:
        window.switch_mode("latex")

    def step_check_disk() -> None:
        text = (project / "main.tex").read_text(encoding="utf-8")
        results["tikz_kept_on_disk"] = "\\begin{tikzpicture}" in text and "node[right] {trend}" in text
        results["preamble_kept_on_disk"] = "\\usepackage{tikz}" in text and "\\newcommand{\\R}{\\mathbb{R}}" in text
        results["edit_on_disk"] = "Edited on the desktop." in text
        results["bib_on_disk"] = (project / "references.bib").exists()
        shot("04-latex-again")

    def step_external_edit() -> None:
        # Another program (an editor, git pull) changes main.tex.
        main = project / "main.tex"
        main.write_text(main.read_text(encoding="utf-8") + "\n% edited in another program\n", encoding="utf-8")

    def step_external_check() -> None:
        js("[...document.querySelectorAll('.write-banner')].map(e => e.textContent.trim()).join(' | ')", "external_banner")
        shot("04b-changed-on-disk")

    def step_reload_click() -> None:
        window.page.runJavaScript(
            "(function(){var b=[...document.querySelectorAll('.write-banner button')].find(e=>e.textContent.trim()==='Reload');if(!b)return false;b.click();return true})()",
            lambda value: results.__setitem__("reload_clicked", value),
        )

    def step_reload_scroll() -> None:
        window.page.runJavaScript("(function(){var s=document.querySelector('.cm-scroller');if(s)s.scrollTop=s.scrollHeight;})()")

    def step_reload_check() -> None:
        js("(document.querySelector('.cm-content')||{textContent:''}).textContent.includes('edited in another program')", "reload_shows_disk_edit")
        js("document.querySelectorAll('.write-banner').length", "banners_after_reload")

    def step_export_docx() -> None:
        target = OUTPUT / "paper.docx"

        def ready(value: dict) -> None:
            from recommendica_desktop.engine.convert import export_visual

            report = export_visual(value, target, "docx", assets)
            results["docx"] = str(target)
            results["docx_report"] = report.to_json()

        window._with_visual_content(window.current_id, ready)  # noqa: SLF001

    def step_export_md() -> None:
        target = OUTPUT / "paper.md"

        def ready(value: dict) -> None:
            from recommendica_desktop.engine.convert import export_visual

            export_visual(value, target, "md", assets)
            results["markdown"] = str(target)

        window._with_visual_content(window.current_id, ready)  # noqa: SLF001

    def step_report() -> None:
        window.show_conversion_report()

    def step_report_shot() -> None:
        shot("05-conversion-report")

    def step_fidelity() -> None:
        window.check_fidelity()

    def step_fidelity_shot() -> None:
        shot("06-fidelity")

    def step_preview() -> None:
        window.preview_pdf()

    def step_preview_shot() -> None:
        shot("07-pdf-preview")
        preview = Path(tempfile.gettempdir()) / f"recommendica-preview-{window.current_id}.pdf"
        results["preview_pdf"] = preview.exists() and preview.stat().st_size > 1000

    def step_drop() -> None:
        # The exported Word file, dropped on the editor like from Finder.
        from PyQt6.QtCore import QMimeData, QPointF, QUrl
        from PyQt6.QtGui import QDragEnterEvent, QDropEvent

        results["papers_before_drop"] = len(library.summaries())
        results["id_before_drop"] = window.current_id
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(OUTPUT / "paper.docx"))])
        target = window.view.focusProxy() or window.view
        point = QPointF(400, 300)
        enter = QDragEnterEvent(point.toPoint(), Qt.DropAction.CopyAction, mime, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(target, enter)
        results["drop_accepted"] = enter.isAccepted()
        drop = QDropEvent(point, Qt.DropAction.CopyAction, mime, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(target, drop)

    def step_drop_check() -> None:
        summaries = library.summaries()
        results["papers_after_drop"] = len(summaries)
        results["dropped_paper_open"] = bool(window.current_id) and window.current_id != results.get("id_before_drop")
        results["dropped_paper"] = next(({"title": item["title"], "kind": item["kind"]} for item in summaries if item["id"] == window.current_id), None)
        location = library.location(window.current_id) if window.current_id else None
        dropped = (location / "main.tex").read_text(encoding="utf-8") if location and (location / "main.tex").is_file() else ""
        results["dropped_keeps_preamble"] = "\\usepackage{tikz}" in dropped and "\\newcommand{\\R}{\\mathbb{R}}" in dropped
        results["dropped_keeps_tikz"] = "\\begin{tikzpicture}" in dropped
        shot("08-dropped-docx")

    def step_finish() -> None:
        (OUTPUT / "results.json").write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
        print(json.dumps(results, indent=2, default=str))
        app.quit()

    steps = [
        ("home", 0, step_home),
        ("open", 500, step_open_project),
        ("latex", 6000, step_latex_open),
        ("to-visual", 500, step_to_visual),
        ("visual", 5000, step_visual),
        ("edit", 500, step_edit),
        ("back", 2500, step_back_to_latex),
        ("disk", 5000, step_check_disk),
        ("external", 500, step_external_edit),
        ("external-check", 3000, step_external_check),
        ("reload-click", 500, step_reload_click),
        ("reload-scroll", 5000, step_reload_scroll),
        ("reload-check", 1000, step_reload_check),
        ("docx", 500, step_export_docx),
        ("md", 4000, step_export_md),
        ("report", 3000, step_report),
        ("report-shot", 3000, step_report_shot),
        ("fidelity", 500, step_fidelity),
        ("fidelity-shot", 6000, step_fidelity_shot),
        ("preview", 500, step_preview),
        ("preview-shot", 8000, step_preview_shot),
        ("drop", 500, step_drop),
        ("drop-check", 7000, step_drop_check),
        ("finish", 500, step_finish),
    ]
    only = os.environ.get("SMOKE_STEPS")
    if only:
        wanted = set(only.split(","))
        steps = [step for step in steps if step[0] in wanted or step[0] == "finish"]

    def run_from(index: int) -> None:
        if index >= len(steps):
            return
        name, delay, action = steps[index]

        def go() -> None:
            try:
                action()
            except Exception as error:  # noqa: BLE001
                results[f"error:{name}"] = repr(error)
            run_from(index + 1)

        QTimer.singleShot(delay, go)

    started = time.monotonic()

    def begin() -> None:
        results["page_ready_seconds"] = round(time.monotonic() - started, 2)
        QTimer.singleShot(1500, lambda: run_from(0))

    window.when_ready(begin)
    QTimer.singleShot(180_000, app.quit)
    code = app.exec()
    from PyQt6 import sip

    sip.delete(window)
    server.stop()
    return code


if __name__ == "__main__":
    sys.exit(main())
