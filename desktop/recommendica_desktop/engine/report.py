"""Conversion reports (PRD §16) and fidelity checks (PRD §17).

A report lists what a document contains, what the conversion noticed, and
where the output went. A fidelity check compares two canonical models of the
same paper (before and after a round trip) category by category: it does not
expect byte-for-byte equality, only that the semantics survived.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from .model import (
    Citation,
    CrossRef,
    Diagnostic,
    Document,
    Equation,
    Figure,
    Footnote,
    Heading,
    Paragraph,
    RawBlock,
    RawInline,
    Table,
    inline_text,
    statistics,
)

LABELS = {
    "sections": "Sections",
    "paragraphs": "Paragraphs",
    "equations": "Equations",
    "figures": "Figures",
    "tables": "Tables",
    "lists": "Lists",
    "citations": "Citations",
    "crossrefs": "Cross-references",
    "footnotes": "Footnotes",
    "raw": "LaTeX kept as source",
}


@dataclass
class FidelityRow:
    category: str
    #: "ok", "preserved" (kept, but as raw source), or "changed".
    status: str
    detail: str = ""


@dataclass
class ConversionReport:
    title: str
    input: str
    output: str = ""
    format: str = ""
    statistics: dict[str, int] = field(default_factory=dict)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    fidelity: list[FidelityRow] | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "input": self.input,
            "output": self.output,
            "format": self.format,
            "statistics": {LABELS.get(key, key): value for key, value in self.statistics.items()},
            "diagnostics": [item.to_json() for item in self.diagnostics],
            "fidelity": None if self.fidelity is None else [vars(row) for row in self.fidelity],
        }


def describe(document: Document, *, input_label: str, output: str = "", format_name: str = "", diagnostics: list[Diagnostic] | None = None) -> ConversionReport:
    return ConversionReport(
        title=document.title_text() or input_label,
        input=input_label,
        output=output,
        format=format_name,
        statistics=statistics(document),
        diagnostics=list(document.diagnostics) + list(diagnostics or []),
    )


# ── Fidelity ────────────────────────────────────────────────────────────────


def _normal(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _math(latex: str) -> str:
    return re.sub(r"\s+|\\[,;:!]|\\quad|\\qquad", "", latex)


def _collect(document: Document) -> dict[str, Any]:
    sections, paragraphs, equations, figures, tables, raw, labels = [], [], [], [], [], [], set()
    citations: Counter[str] = Counter()
    refs: Counter[str] = Counter()
    notes: list[str] = []
    for block in document.walk_blocks():
        if isinstance(block, Heading):
            sections.append((block.level, _normal(inline_text(block.content))))
            if block.label:
                labels.add(block.label)
        elif isinstance(block, Paragraph):
            text = _normal(inline_text(block.content))
            if text:
                paragraphs.append(text)
        elif isinstance(block, Equation):
            equations.append(_math(block.latex))
            if block.label:
                labels.add(block.label)
        elif isinstance(block, Figure):
            figures.append(_normal(inline_text(block.caption)))
            if block.label:
                labels.add(block.label)
        elif isinstance(block, Table):
            tables.append((len(block.rows), block.column_count, _normal(inline_text(block.caption))))
            if block.label:
                labels.add(block.label)
        elif isinstance(block, RawBlock):
            raw.append(_normal(block.source))
    for item in document.walk_inlines():
        if isinstance(item, Citation):
            citations.update(item.keys)
        elif isinstance(item, CrossRef):
            refs[item.target] += 1
        elif isinstance(item, Footnote):
            notes.append(_normal(item.text))
        elif isinstance(item, RawInline):
            raw.append(_normal(item.source))
    meta = document.metadata
    return {
        "metadata": (_normal(inline_text(meta.title)), [_normal(inline_text(line)) for line in meta.authors], [_normal(inline_text(block.content)) for block in meta.abstract if isinstance(block, Paragraph)]),
        "sections": sections,
        "paragraphs": paragraphs,
        "equations": equations,
        "figures": figures,
        "tables": tables,
        "citations": citations,
        "crossrefs": refs,
        "labels": labels,
        "footnotes": notes,
        "raw": raw,
    }


def _difference(before: list[Any], after: list[Any]) -> str:
    lost = Counter(map(str, before)) - Counter(map(str, after))
    gained = Counter(map(str, after)) - Counter(map(str, before))
    parts = []
    if lost:
        parts.append(f"{sum(lost.values())} changed or missing")
    if gained:
        parts.append(f"{sum(gained.values())} new or altered")
    return ", ".join(parts)


def compare(before: Document, after: Document) -> list[FidelityRow]:
    a, b = _collect(before), _collect(after)
    rows: list[FidelityRow] = []

    def row(category: str, left: Any, right: Any, *, count: int | None = None) -> None:
        if left == right:
            rows.append(FidelityRow(category, "ok", f"{count if count is not None else len(left)} kept"))
        else:
            rows.append(FidelityRow(category, "changed", _difference(list(left), list(right)) if isinstance(left, (list, Counter, set)) else "differs"))

    rows.append(FidelityRow("Metadata", "ok", "title, authors and abstract kept") if a["metadata"] == b["metadata"] else FidelityRow("Metadata", "changed", "title, authors or abstract differ"))
    row("Sections", a["sections"], b["sections"])
    row("Paragraphs", a["paragraphs"], b["paragraphs"])
    row("Equations", a["equations"], b["equations"])
    row("Citations", sorted(a["citations"].elements()), sorted(b["citations"].elements()), count=sum(a["citations"].values()))
    row("Figures", a["figures"], b["figures"])
    row("Tables", a["tables"], b["tables"])
    row("Cross-references", sorted(a["crossrefs"].elements()), sorted(b["crossrefs"].elements()), count=sum(a["crossrefs"].values()))
    row("Labels", sorted(a["labels"]), sorted(b["labels"]))
    row("Footnotes", a["footnotes"], b["footnotes"])
    if a["raw"] or b["raw"]:
        same = Counter(a["raw"]) == Counter(b["raw"])
        rows.append(FidelityRow("Custom LaTeX", "preserved" if same else "changed", f"{len(a['raw'])} kept as LaTeX source" if same else _difference(a["raw"], b["raw"])))
    return rows


def fidelity_report(value: dict[str, Any]) -> ConversionReport:
    """The PRD §17 check for the open paper: its visual model before and after
    a LaTeX round trip (``roundTrip`` in the page API)."""
    from .convert import visual_document

    before = visual_document(value["before"])
    after = visual_document(value["after"])
    report = describe(before, input_label=str(value.get("title") or ""), format_name="LaTeX ↔ visual round trip")
    report.fidelity = compare(before, after)
    for notice in (value.get("notices") or []):
        if notice:
            report.diagnostics.append(Diagnostic("info", str(notice)))
    return report
