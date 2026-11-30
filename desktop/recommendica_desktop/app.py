"""Starting Recommendica Desktop."""

from __future__ import annotations

import argparse
import importlib
import logging
import os
import sys
import tempfile
from pathlib import Path

from .assets import AssetStore
from .library import DocumentLibrary
from .paths import default_workspace, web_root
from .server import DEFAULT_PORT, DesktopServer

log = logging.getLogger("recommendica_desktop")


def _channel_script() -> bytes:
    from PyQt6.QtCore import QFile, QIODevice

    # The script is a resource inside the QtWebChannel library, which is only
    # loaded once something imports it.
    importlib.import_module("PyQt6.QtWebChannel")

    resource = QFile(":/qtwebchannel/qwebchannel.js")
    if not resource.open(QIODevice.OpenModeFlag.ReadOnly):
        raise RuntimeError("Qt WebChannel's script is missing from this Qt installation.")
    try:
        return bytes(resource.readAll())
    finally:
        resource.close()


def self_test(report: str) -> int:
    """Checks that a build works and exits: the editor page and Qt WebChannel's
    script are bundled, the local server answers, and Qt WebEngine loads the
    page and runs its scripts. The release workflow runs this on every frozen
    build before publishing it. ``report`` is a file path, or "-" for stdout."""
    from PyQt6.QtCore import QCoreApplication, Qt, QTimer, QUrl
    from PyQt6.QtWidgets import QApplication

    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv[:1])
    lines: list[str] = []
    failed: list[str] = []

    def check(name: str, passed: bool, detail: str = "") -> None:
        lines.append(f"{'ok  ' if passed else 'FAIL'} {name}" + (f": {detail}" if detail else ""))
        if not passed:
            failed.append(name)

    root = web_root()
    check("editor page", (root / "desktop.html").is_file(), str(root))
    try:
        script = _channel_script()
        check("Qt WebChannel script", b"QWebChannel" in script)
    except RuntimeError as error:
        script = b""
        check("Qt WebChannel script", False, str(error))

    if not failed:
        from PyQt6 import sip
        from PyQt6.QtWebEngineWidgets import QWebEngineView

        server = DesktopServer(root, AssetStore(Path(tempfile.mkdtemp(prefix="recommendica-self-test-"))), script, preferred_port=0)
        server.start()
        view = QWebEngineView()
        done = {"finished": False}

        def finish() -> None:
            if not done["finished"]:
                done["finished"] = True
                app.quit()

        def scripts_ran(value: object) -> None:
            check("page scripts run", value == "function", f"typeof QWebChannel = {value}")
            finish()

        def loaded(ok: bool) -> None:
            check("page loads", ok, server.origin)
            if ok:
                view.page().runJavaScript("typeof QWebChannel", scripts_ran)
            else:
                finish()

        def too_slow() -> None:
            if not done["finished"]:
                check("page loads in time", False, "no answer within 90 seconds")
                finish()

        view.loadFinished.connect(loaded)
        view.load(QUrl(f"{server.origin}/"))
        QTimer.singleShot(90_000, too_slow)
        app.exec()
        sip.delete(view)
        server.stop()

    lines.append("passed" if not failed else f"failed: {', '.join(failed)}")
    text = "\n".join(lines) + "\n"
    if report == "-":
        sys.stdout.write(text)
    else:
        Path(report).write_text(text, encoding="utf-8")
    return 0 if not failed else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="recommendica-desktop", description="Recommendica Desktop")
    parser.add_argument("path", nargs="?", help="a .tex file, LaTeX project folder, .docx, .md or .zip to open")
    parser.add_argument("--port", type=int, default=int(os.environ.get("RECOMMENDICA_PORT", DEFAULT_PORT)), help="local port for the editor page")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--self-test", nargs="?", const="-", metavar="REPORT", help="check that this build works, write the result to REPORT (or print it), and exit")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    if args.self_test:
        return self_test(args.self_test)

    from PyQt6.QtCore import QCoreApplication, Qt
    from PyQt6.QtWidgets import QApplication, QMessageBox

    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Recommendica Desktop")
    app.setOrganizationName("Recommendica")
    app.setOrganizationDomain("recommendica.nevatal.id")

    root = web_root()
    if not (root / "desktop.html").is_file():
        QMessageBox.critical(
            None,
            "Recommendica Desktop",
            f"The editor page has not been built.\n\nRun this once:\n    cd frontend && npm run build:desktop\n\n(looked in {root})",
        )
        return 1

    workspace = default_workspace().ensure()
    assets = AssetStore(workspace.assets)
    library = DocumentLibrary(workspace, assets)
    server = DesktopServer(root, assets, _channel_script(), preferred_port=args.port)
    server.start()

    from .ui.main_window import MainWindow
    from .ui.style import apply_style

    apply_style(app)
    window = MainWindow(workspace, library, assets, server)
    window.show()

    if args.path:
        target = Path(args.path).expanduser()
        if target.is_dir() or target.suffix.lower() in {".tex", ".ltx"}:
            folder = target if target.is_dir() else target.parent
            window.when_ready(lambda: window.open_project_folder(str(folder)))
        elif target.is_file():
            window.when_ready(lambda: window.import_documents([str(target)]))

    try:
        return app.exec()
    finally:
        from PyQt6 import sip

        # The window's pages must be gone before the web profile is.
        sip.delete(window)
        server.stop()
