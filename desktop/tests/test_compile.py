"""Compiling, checked with stand-in TeX tools so it runs without a TeX install."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from recommendica_desktop import compile as tex
from recommendica_desktop.compile import CompileProfile, compile_project, describe_installation, find_tex, parse_log

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the stand-in tools are shell scripts")

FAKE_ENGINE = r"""#!/bin/sh
if [ "$1" = "--version" ]; then
  echo "pdfTeX 3.141592653-2.6-1.40.26 (TeX Live 2024)"
  exit 0
fi
echo "$(basename "$0") $*" >> calls.txt
echo "env shell_escape=$shell_escape openout_any=$openout_any" >> calls.txt
for last in "$@"; do :; done
stem="${last%.tex}"
printf '%%PDF-1.4\n%% stand-in\n' > "$stem.pdf"
cat > "$stem.log" <<'LOG'
This is pdfTeX, Version 3.141592653-2.6-1.40.26 (TeX Live 2024)
./main.tex:9: Undefined control sequence.
l.9 \foo
LaTeX Warning: Citation `missing2020' on page 1 undefined on input line 7.
LOG
exit 1
"""

FAKE_BIBTEX = """#!/bin/sh
echo "$(basename "$0") $*" >> calls.txt
"""

# Like latexmk, runs the engine by name (found through PATH).
FAKE_LATEXMK = """#!/bin/sh
echo "latexmk $*" >> calls.txt
echo "PATH=$PATH" >> calls.txt
for last in "$@"; do :; done
pdflatex -no-shell-escape -interaction=nonstopmode "$last"
"""

BROKEN_LATEXMK = """#!/bin/sh
echo "latexmk: Perl is not installed" >&2
exit 2
"""

SOURCE = "\\documentclass{article}\n\\begin{document}\nText~\\cite{missing2020}.\n\\bibliography{refs}\n\\end{document}\n"


def tool(folder: Path, name: str, script: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(script)
    path.chmod(0o755)
    return path


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "build"
    folder.mkdir()
    (folder / "main.tex").write_text(SOURCE)
    return folder


def only(monkeypatch, *folders: Path) -> None:
    monkeypatch.setattr(tex, "_candidate_folders", lambda extra="": list(folders))


# ── Finding TeX ─────────────────────────────────────────────────────────────


def test_no_tex_is_reported_plainly(monkeypatch, tmp_path):
    only(monkeypatch, tmp_path / "empty")
    assert find_tex() is None
    assert "MacTeX" in describe_installation(None) and "MiKTeX" in describe_installation(None)


def test_tex_is_found_with_its_tools(monkeypatch, tmp_path):
    bin_folder = tmp_path / "texbin"
    tool(bin_folder, "pdflatex", FAKE_ENGINE)
    tool(bin_folder, "bibtex", FAKE_BIBTEX)
    (bin_folder / "lualatex").write_text("not executable")
    only(monkeypatch, bin_folder)
    found = find_tex()
    assert found is not None and found.distribution == "TeX Live" and "TeX Live 2024" in found.version
    assert set(found.tools) == {"pdflatex", "bibtex"}
    assert "latexmk: not found" in describe_installation(found)


def test_settings_are_read_with_safe_limits():
    class Settings:
        values = {"compile/engine": "rm -rf", "compile/bibliography": "biber", "compile/latexmk": False, "compile/timeout": 99999}

        def value(self, key, default, kind):
            return kind(self.values.get(key, default))

    profile = CompileProfile.from_settings(Settings())
    assert profile == CompileProfile(engine="pdflatex", bibliography="biber", use_latexmk=False, timeout=1800)


# ── Compiling ───────────────────────────────────────────────────────────────


def test_engine_bibtex_engine_engine_with_shell_escape_off(monkeypatch, tmp_path, project):
    bin_folder = tmp_path / "texbin"
    tool(bin_folder, "pdflatex", FAKE_ENGINE)
    tool(bin_folder, "bibtex", FAKE_BIBTEX)
    only(monkeypatch, bin_folder)
    result = compile_project(project, find_tex(), CompileProfile(use_latexmk=False, timeout=60))

    calls = (project / "calls.txt").read_text().splitlines()
    runs = [line.split()[0] for line in calls if not line.startswith("env ")]
    assert runs == ["pdflatex", "bibtex", "pdflatex", "pdflatex"]
    assert all("-no-shell-escape" in line for line in calls if line.startswith("pdflatex"))
    assert all(line == "env shell_escape=f openout_any=p" for line in calls if line.startswith("env "))
    assert result.pdf == str(project / "main.pdf")
    assert not result.ok  # the log has an error
    first, *rest = result.diagnostics
    assert (first.severity, first.message, first.line) == ("error", "Undefined control sequence.", 9)
    assert any(item.message == "Undefined citation: missing2020" and item.line == 7 for item in rest)


def test_latexmk_runs_the_same_installation_by_name(monkeypatch, tmp_path, project):
    bin_folder = tmp_path / "texbin"
    tool(bin_folder, "pdflatex", FAKE_ENGINE)
    tool(bin_folder, "latexmk", FAKE_LATEXMK)
    only(monkeypatch, bin_folder)
    result = compile_project(project, find_tex(), CompileProfile(timeout=60))

    [command] = result.commands
    override = command[command.index("-e") + 1]
    # A path inside Perl's q// would end the string at its first "/".
    assert override == "$pdflatex=q{pdflatex -no-shell-escape %O %S}"
    assert "-pdf" in command and command[-1] == "main.tex"
    assert command[1] == "-norc"  # a project's latexmkrc is Perl; it is not run
    calls = (project / "calls.txt").read_text()
    assert f"PATH={bin_folder}{os.pathsep}" in calls
    assert "pdflatex -no-shell-escape -interaction=nonstopmode main.tex" in calls
    assert result.pdf is not None


def test_engines_run_directly_when_latexmk_cannot(monkeypatch, tmp_path, project):
    bin_folder = tmp_path / "texbin"
    tool(bin_folder, "pdflatex", FAKE_ENGINE)
    tool(bin_folder, "latexmk", BROKEN_LATEXMK)
    only(monkeypatch, bin_folder)
    result = compile_project(project, find_tex(), CompileProfile(bibliography="none", timeout=60))
    assert [Path(command[0]).name for command in result.commands] == ["latexmk", "pdflatex", "pdflatex", "pdflatex"]
    assert result.pdf is not None


def test_a_run_past_the_time_limit_is_stopped_with_its_children(monkeypatch, tmp_path, project):
    """latexmk runs the engines as its children; the time limit stops them all."""
    bin_folder = tmp_path / "texbin"
    tool(bin_folder, "pdflatex", FAKE_ENGINE)
    tool(bin_folder, "latexmk", '#!/bin/sh\nsleep 60 &\necho $! > child.pid\nwait\n')
    only(monkeypatch, bin_folder)
    started = time.monotonic()
    result = compile_project(project, find_tex(), CompileProfile(timeout=1))
    assert time.monotonic() - started < 20
    assert not result.ok and result.pdf is None
    assert result.diagnostics[0].message == "Compiling took longer than 1 seconds and was stopped."
    assert len(result.commands) == 1  # nothing else runs after the time limit
    child = int((project / "child.pid").read_text())
    for _ in range(40):
        if not _alive(child):
            break
        time.sleep(0.05)
    assert not _alive(child), "the engine latexmk started is still running"


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    # A zombie still answers; it is finished but not yet reaped.
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(state) and not state.startswith("Z")


# ── Reading logs ────────────────────────────────────────────────────────────

LOG = r"""This is pdfTeX, Version 3.141592653-2.6-1.40.26 (TeX Live 2024) (preloaded format=pdflatex)
(./main.tex
LaTeX2e <2023-11-01>
./main.tex:3: LaTeX Error: File `fancyquotes.sty' not found.

Type X to quit or <RETURN> to proceed,
./sections/intro.tex:12: Undefined control sequence.
l.12 \mystery
./sections/intro.tex:12: Undefined control sequence.
l.12 \mystery

LaTeX Warning: Reference `fig:missing' on page 2 undefined on input line 40.

Package natbib Warning: Citation `smith2020' on page 2 undefined on input line 41.

Overfull \hbox (12.3pt too wide) in paragraph at lines 55--57
[]\OT1/cmr/m/n/10 A very long line

LaTeX Warning: There were undefined references.
"""


def test_log_errors_warnings_and_hints():
    found = [(item.severity, item.message, item.source, item.line) for item in parse_log(LOG)]
    assert found[0] == ("error", "Missing file fancyquotes.sty. Install the “fancyquotes” package (TeX Live: tlmgr install fancyquotes; MiKTeX installs it on first use).", "main.tex", 3)
    assert found[1] == ("error", "Undefined control sequence.", "sections/intro.tex", 12)
    assert ("warning", "Undefined reference: fig:missing", "main.tex", 40) in found
    assert ("warning", "Undefined citation: smith2020", "main.tex", 41) in found
    assert ("info", "Overfull \\hbox (12.3pt too wide): a line sticks into the margin.", "main.tex", 55) in found
    assert len(found) == 5  # the repeated error is listed once; "There were undefined references" adds nothing new


def test_log_without_file_line_errors_falls_back_to_tex_errors():
    log = "! Missing $ inserted.\n<inserted text>\n                $\nl.17 x^2\n\n"
    [item] = parse_log(log, "paper.tex")
    assert (item.severity, item.message, item.source, item.line) == ("error", "Missing $ inserted.", "paper.tex", 17)


def test_a_clean_log_has_nothing_to_report():
    assert parse_log("This is pdfTeX\nOutput written on main.pdf (3 pages, 81234 bytes).\n") == []
