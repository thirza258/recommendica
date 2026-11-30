"""Compiling LaTeX projects with the TeX installation on this computer.

* Finds TeX Live, MacTeX or MiKTeX on PATH and in their usual folders.
* Compiles a *copy* of the project in a temporary build folder, never the
  project itself, with ``latexmk`` when available (or engine, BibTeX/Biber,
  engine, engine), a time limit, and shell escape off.
* Imported projects are untrusted (PRD §40): ``\\write18`` is disabled with
  ``-no-shell-escape`` and ``shell_escape=f``, and ``openout_any=p`` stops a
  document from writing files outside the build folder.
* Turns the log into diagnostics: errors with their file and line, undefined
  references and citations, missing packages, overfull boxes.
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .engine.model import Diagnostic

ENGINES = ("pdflatex", "xelatex", "lualatex")
TOOLS = (*ENGINES, "latexmk", "bibtex", "biber")
LATEXMK_FLAGS = {"pdflatex": "-pdf", "xelatex": "-xelatex", "lualatex": "-lualatex"}


@dataclass
class TexInstallation:
    tools: dict[str, Path]
    distribution: str = ""
    version: str = ""

    def has(self, name: str) -> bool:
        return name in self.tools

    def to_json(self) -> dict[str, Any]:
        return {"tools": {name: str(path) for name, path in self.tools.items()}, "distribution": self.distribution, "version": self.version}


def _candidate_folders(extra: str = "") -> list[Path]:
    folders: list[Path] = []
    if extra:
        folders.append(Path(extra).expanduser())
    folders += [Path(entry) for entry in os.environ.get("PATH", "").split(os.pathsep) if entry]
    if sys.platform == "darwin":
        folders += [Path("/Library/TeX/texbin"), Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
    if sys.platform.startswith("linux") or sys.platform == "darwin":
        folders += [Path(path) for path in sorted(glob.glob("/usr/local/texlive/*/bin/*"), reverse=True)]
        folders += [Path("/usr/bin")]
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA", "")
        program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
        folders += [Path(local) / "Programs" / "MiKTeX" / "miktex" / "bin" / "x64", Path(program_files) / "MiKTeX" / "miktex" / "bin" / "x64"]
        folders += [Path(path) for path in sorted(glob.glob(r"C:\texlive\*\bin\*"), reverse=True)]
    seen: set[Path] = set()
    unique = []
    for folder in folders:
        if folder not in seen:
            seen.add(folder)
            unique.append(folder)
    return unique


def find_tex(extra_bin: str = "") -> TexInstallation | None:
    """The TeX tools on this computer, or None when there is no LaTeX engine."""
    suffix = ".exe" if sys.platform == "win32" else ""
    tools: dict[str, Path] = {}
    for folder in _candidate_folders(extra_bin):
        for name in TOOLS:
            if name in tools:
                continue
            path = folder / f"{name}{suffix}"
            if path.is_file() and os.access(path, os.X_OK):
                tools[name] = path
    if not any(engine in tools for engine in ENGINES):
        return None
    installation = TexInstallation(tools)
    engine = next(tools[name] for name in ENGINES if name in tools)
    try:
        quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        first = subprocess.run([str(engine), "--version"], capture_output=True, text=True, timeout=15, **quiet).stdout.splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):
        first = ""
    installation.version = first
    if "MiKTeX" in first:
        installation.distribution = "MiKTeX"
    elif "TeX Live" in first:
        installation.distribution = "MacTeX (TeX Live)" if "/Library/TeX" in str(engine) else "TeX Live"
    else:
        installation.distribution = "TeX"
    return installation


def describe_installation(installation: TexInstallation | None) -> str:
    if installation is None:
        return (
            "No TeX installation was found.\n\nCompiling needs TeX Live (Linux, Windows), MacTeX (macOS) or MiKTeX "
            "(Windows). Everything else in Recommendica works without one."
        )
    lines = [f"{installation.distribution}: {installation.version}".strip(": "), ""]
    for name in TOOLS:
        lines.append(f"{name}: {installation.tools.get(name, 'not found')}")
    return "\n".join(lines)


@dataclass
class CompileProfile:
    engine: str = "pdflatex"
    #: "auto" picks Biber for biblatex documents and BibTeX otherwise.
    bibliography: str = "auto"
    use_latexmk: bool = True
    timeout: int = 180

    @classmethod
    def from_settings(cls, settings: Any) -> "CompileProfile":
        def value(key: str, default: Any, kind: type) -> Any:
            try:
                return settings.value(key, default, kind)
            except TypeError:
                return default

        engine = value("compile/engine", "pdflatex", str)
        bibliography = value("compile/bibliography", "auto", str)
        return cls(
            engine=engine if engine in ENGINES else "pdflatex",
            bibliography=bibliography if bibliography in {"auto", "bibtex", "biber", "none"} else "auto",
            use_latexmk=bool(value("compile/latexmk", True, bool)),
            timeout=max(20, min(1800, int(value("compile/timeout", 180, int)))),
        )


@dataclass
class CompileResult:
    ok: bool
    pdf: str | None
    log: str
    diagnostics: list[Diagnostic] = field(default_factory=list)
    commands: list[list[str]] = field(default_factory=list)
    seconds: float = 0.0
    folder: str = ""

    def to_json(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "pdf": self.pdf,
            "log": self.log[-60_000:],
            "diagnostics": [item.to_json() for item in self.diagnostics],
            "commands": [" ".join(command) for command in self.commands],
            "seconds": round(self.seconds, 1),
            "folder": self.folder,
        }


def _process_options() -> dict[str, Any]:
    """Each run in its own process group, so a time limit can stop the whole
    tree (latexmk starts the engines as its children); no console windows."""
    if sys.platform == "win32":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


def _stop_tree(process: subprocess.Popen[str]) -> None:
    if sys.platform == "win32":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    process.kill()


def _safe_environment(installation: TexInstallation | None = None) -> dict[str, str]:
    environment = dict(os.environ)
    # Kpathsea reads texmf.cnf settings from the environment (TeX Live).
    environment["shell_escape"] = "f"
    environment["openout_any"] = "p"
    environment.pop("TEXMFOUTPUT", None)
    if installation is not None:
        # The folders of the tools found come first, so latexmk (which calls
        # engines and BibTeX/Biber by name) uses this same installation.
        folders = list(dict.fromkeys(str(path.parent) for path in installation.tools.values()))
        environment["PATH"] = os.pathsep.join([*folders, environment.get("PATH", "")])
    return environment


def _uses_biblatex(source: str) -> bool:
    return bool(re.search(r"^[^%\n]*\\usepackage\s*(\[[^\]]*\])?\s*\{[^}]*\bbiblatex\b", source, re.MULTILINE))


def _uses_bibliography(source: str) -> bool:
    return bool(re.search(r"^[^%\n]*\\(bibliography|addbibresource|printbibliography)\b", source, re.MULTILINE))


def compile_project(folder: Path, installation: TexInstallation, profile: CompileProfile, main: str = "main.tex") -> CompileResult:
    """Compiles ``main`` inside ``folder`` (already a private build copy)."""
    started = time.monotonic()
    source = (folder / main).read_text(encoding="utf-8", errors="replace") if (folder / main).is_file() else ""
    engine = profile.engine if installation.has(profile.engine) else next(name for name in ENGINES if installation.has(name))
    no_shell = "--disable-write18" if installation.distribution == "MiKTeX" else "-no-shell-escape"
    stem = Path(main).stem
    pdf = folder / f"{stem}.pdf"
    if pdf.exists():
        pdf.unlink()
    commands: list[list[str]] = []
    output: list[str] = []
    deadline = started + profile.timeout
    environment = _safe_environment(installation)
    log_path = folder / f"{stem}.log"

    def run(command: list[str]) -> int:
        commands.append(command)
        remaining = max(5.0, deadline - time.monotonic())
        try:
            process = subprocess.Popen(
                command,
                cwd=folder,
                env=environment,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                errors="replace",
                **_process_options(),
            )
        except OSError as error:
            output.append(f"{Path(command[0]).name} could not be started: {error}")
            return 127
        try:
            stdout, stderr = process.communicate(timeout=remaining)
        except subprocess.TimeoutExpired as error:
            # The engines latexmk started are stopped with it.
            _stop_tree(process)
            try:
                stdout, _ = process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                stdout = ""
            output.append(stdout or "")
            raise TimeoutError(f"Compiling took longer than {profile.timeout} seconds and was stopped.") from error
        output.append((stdout or "") + (stderr or ""))
        return process.returncode

    def run_engines() -> None:
        engine_command = [str(installation.tools[engine]), no_shell, "-interaction=nonstopmode", "-file-line-error", main]
        run(engine_command)
        wanted = profile.bibliography
        if wanted == "auto":
            wanted = "biber" if _uses_biblatex(source) else "bibtex"
        if wanted != "none" and _uses_bibliography(source) and installation.has(wanted):
            run([str(installation.tools[wanted]), stem])
        run(engine_command)
        run(engine_command)

    diagnostics: list[Diagnostic] = []
    try:
        if profile.use_latexmk and installation.has("latexmk"):
            # latexmk runs the engines itself, each redefined with shell
            # escape off (this form works with old latexmk versions too). The
            # tools are named, not given as paths: a path inside Perl's q//
            # would end the string at its first "/". _safe_environment puts
            # this installation first on PATH.
            overrides: list[str] = []
            for name in ENGINES:
                if installation.has(name):
                    overrides += ["-e", f"${name}=q{{{name} {no_shell} %O %S}}"]
            # -norc: a latexmkrc is Perl that latexmk would run, and an
            # imported project is untrusted.
            command = [str(installation.tools["latexmk"]), "-norc", LATEXMK_FLAGS[engine], "-interaction=nonstopmode", "-file-line-error", "-f", *overrides, main]
            run(command)
            if not log_path.is_file():
                # latexmk did not get as far as running TeX (on MiKTeX it
                # needs Perl, which is often missing): run the engines directly.
                output.append("latexmk did not run TeX; compiling with the engine directly.")
                run_engines()
        else:
            run_engines()
    except TimeoutError as error:
        diagnostics.append(Diagnostic("error", str(error)))

    log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.is_file() else "\n".join(output)
    diagnostics += parse_log(log, main)
    has_pdf = pdf.is_file() and pdf.stat().st_size > 0
    return CompileResult(
        ok=has_pdf and not any(item.severity == "error" for item in diagnostics),
        pdf=str(pdf) if has_pdf else None,
        log=log,
        diagnostics=diagnostics,
        commands=commands,
        seconds=time.monotonic() - started,
        folder=str(folder),
    )


# ── Log parsing ─────────────────────────────────────────────────────────────

_FILE_LINE_ERROR = re.compile(r"^(?:\./)?(?P<file>[^\s:()][^:\n()]*?\.(?:tex|ltx|sty|cls|bib|bbl|aux|cfg|def|clo|tikz)):(?P<line>\d+): (?P<message>.+)$", re.MULTILINE)
_TEX_ERROR = re.compile(r"^! (?P<message>.+?)\n(?:.*\n){0,12}?l\.(?P<line>\d+)", re.MULTILINE)
_MISSING_FILE = re.compile(r"File `(?P<name>[^']+)' not found")
_REFERENCE = re.compile(r"(?:LaTeX|Package \w+) Warning: (?P<kind>Reference|Citation) `(?P<key>[^']+)' on page \S+ undefined(?: on input line (?P<line>\d+))?")
_OVERFULL = re.compile(r"^(?P<what>Overfull \\[hv]box \([^)]*\)) (?:in paragraph|detected) at lines? (?P<line>\d+)", re.MULTILINE)


def parse_log(text: str, main: str = "main.tex") -> list[Diagnostic]:
    """Diagnostics from a TeX log, errors first, without duplicates."""
    diagnostics: list[Diagnostic] = []
    seen: set[tuple[str, str, int | None]] = set()

    def add(severity: str, message: str, source: str | None, line: int | None) -> None:
        key = (severity, message, line)
        if key in seen:
            return
        seen.add(key)
        diagnostics.append(Diagnostic(severity, message, source=source, line=line))  # type: ignore[arg-type]

    for match in _FILE_LINE_ERROR.finditer(text):
        message = match.group("message").strip()
        missing = _MISSING_FILE.search(message)
        if missing:
            name = missing.group("name")
            package = name.rsplit(".", 1)[0]
            hint = f"Install the “{package}” package (TeX Live: tlmgr install {package}; MiKTeX installs it on first use)." if name.endswith((".sty", ".cls")) else "Add the file to the project."
            add("error", f"Missing file {name}. {hint}", match.group("file"), int(match.group("line")))
        else:
            add("error", message.removeprefix("LaTeX Error: "), match.group("file"), int(match.group("line")))

    if not diagnostics:
        for match in _TEX_ERROR.finditer(text):
            add("error", match.group("message").removeprefix("LaTeX Error: ").strip(), main, int(match.group("line")))

    for match in _REFERENCE.finditer(text):
        kind = match.group("kind")
        what = "Undefined reference" if kind == "Reference" else "Undefined citation"
        line = int(match.group("line")) if match.group("line") else None
        add("warning", f"{what}: {match.group('key')}", main, line)
    if "There were undefined references" in text and not any(item.message.startswith("Undefined") for item in diagnostics):
        add("warning", "There were undefined references.", main, None)
    for match in _OVERFULL.finditer(text):
        add("info", f"{match.group('what')}: a line sticks into the margin.", main, int(match.group("line")))

    order = {"error": 0, "warning": 1, "info": 2}
    diagnostics.sort(key=lambda item: order[item.severity])
    return diagnostics


def copy_project(source: Path, build: Path) -> None:
    """A private copy for compiling, so build files never land in the project."""
    shutil.copytree(source, build, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git", "*.aux", "*.log", "*.out", "*.toc", "*.synctex.gz", "*.fdb_latexmk", "*.fls"))
