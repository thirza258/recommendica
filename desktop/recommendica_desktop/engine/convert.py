"""Conversion entry points used by the app and the command line.

Each converter turns the canonical model into one format and reports what
happened (PRD §42/§45): ``export_visual`` takes a paper as the editor sees it
(``visualContent`` from the page, or a saved visual ``paper.json``).
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any, Callable

from .docx_writer import Rasterizer, write_docx
from .markdown_writer import write_markdown
from .model import Diagnostic, Document
from .report import ConversionReport, describe
from .tiptap import from_tiptap

FORMATS = {"docx": "Word document", "md": "Markdown"}


def visual_document(value: dict[str, Any]) -> Document:
    """The canonical model of ``{title, settings, content, bib, preamble}``."""
    return from_tiptap(
        value.get("content") if isinstance(value.get("content"), dict) else None,
        bib=str(value.get("bib") or ""),
        settings=value.get("settings") if isinstance(value.get("settings"), dict) else {},
        title=str(value.get("title") or ""),
        preamble=str(value.get("preamble") or value.get("latexPreamble") or ""),
        source={"format": "recommendica-visual", "title": str(value.get("title") or "")},
    )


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


def export_visual(
    value: dict[str, Any],
    target: Path,
    format_name: str,
    assets: Any,
    *,
    rasterize: Rasterizer | None = None,
) -> ConversionReport:
    """Writes the paper to ``target`` as ``docx`` or ``md`` and reports.

    ``assets`` resolves figure sources (``AssetStore.read``). The original
    paper is never modified; the output is written atomically.
    """
    if format_name not in FORMATS:
        raise ValueError(f"Unknown format: {format_name}")
    document = visual_document(value)
    resolve: Callable[[str], Any] = assets.read
    extra: list[Diagnostic] = []
    notice = str(value.get("notice") or "").strip()
    if notice:
        extra.append(Diagnostic("info", notice))
    if format_name == "docx":
        result = write_docx(document, resolve, rasterize=rasterize)
        _write_atomic(target, result.data)
        extra.extend(result.diagnostics)
    else:
        folder = f"{target.stem}_files"
        result_md = write_markdown(document, resolve, files_folder=folder, bib_name=f"{target.stem}.bib")
        for name, data in result_md.files.items():
            _write_atomic(target.parent / name, data)
        _write_atomic(target, result_md.text.encode("utf-8"))
        extra.extend(result_md.diagnostics)
    return describe(document, input_label=str(value.get("title") or "paper"), output=str(target), format_name=FORMATS[format_name], diagnostics=extra)


def describe_visual(value: dict[str, Any]) -> ConversionReport:
    """What the open paper contains, before any export."""
    document = visual_document(value)
    extra = [Diagnostic("info", str(value["notice"]))] if value.get("notice") else []
    return describe(document, input_label=str(value.get("title") or "paper"), format_name="Canonical document model", diagnostics=extra)
