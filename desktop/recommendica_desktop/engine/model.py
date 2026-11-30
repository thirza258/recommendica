"""The canonical academic document model.

Every format is converted into this model and out of it; none of LaTeX,
DOCX, Markdown or the editor's JSON is treated as the source of truth for a
conversion. The model is deliberately small and flat, like Pandoc's: a list
of blocks with headings among them, rather than nested sections, so every
format's notion of structure maps onto it without guessing.

Each block and each inline object (math, citation, cross-reference, footnote,
raw LaTeX) gets a stable ``id`` such as ``section-introduction`` or
``equation-3``, assigned deterministically from the content by
:func:`assign_ids`. Anything a format could not represent is kept as a
``RawBlock``/``RawInline`` with its original source, never dropped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterator, Literal, Union

SCHEMA = "recommendica.document/1"

Severity = Literal["info", "warning", "error"]


@dataclass
class Diagnostic:
    """What a conversion noticed (PRD §45: ConversionDiagnostic)."""

    severity: Severity
    message: str
    source: str | None = None
    line: int | None = None
    column: int | None = None
    node_id: str | None = None

    def to_json(self) -> dict[str, Any]:
        value: dict[str, Any] = {"severity": self.severity, "message": self.message}
        if self.source:
            value["source"] = self.source
        if self.line is not None or self.column is not None:
            value["location"] = {key: item for key, item in (("line", self.line), ("column", self.column)) if item is not None}
        if self.node_id:
            value["nodeId"] = self.node_id
        return value


# ── Inline content ──────────────────────────────────────────────────────────

MARKS = ("bold", "italic", "underline", "strike", "code", "superscript", "subscript", "highlight")


@dataclass
class Text:
    text: str
    marks: tuple[str, ...] = ()
    href: str | None = None
    color: str | None = None
    kind: str = field(default="text", init=False)


@dataclass
class InlineMath:
    latex: str
    id: str = ""
    kind: str = field(default="math", init=False)


@dataclass
class Citation:
    keys: list[str]
    #: The LaTeX command that made it (``cite``, ``citep``, ``citet``...).
    command: str = ""
    prefix: str = ""
    suffix: str = ""
    id: str = ""
    kind: str = field(default="citation", init=False)


@dataclass
class CrossRef:
    #: The label or anchor of the figure, table, equation or section.
    target: str
    command: str = ""
    id: str = ""
    kind: str = field(default="ref", init=False)


@dataclass
class Footnote:
    text: str
    #: The footnote's LaTeX when it holds more than plain text.
    latex: str = ""
    id: str = ""
    kind: str = field(default="footnote", init=False)


@dataclass
class RawInline:
    source: str
    format: str = "latex"
    id: str = ""
    kind: str = field(default="raw-inline", init=False)


@dataclass
class LineBreak:
    kind: str = field(default="break", init=False)


Inline = Union[Text, InlineMath, Citation, CrossRef, Footnote, RawInline, LineBreak]


# ── Blocks ──────────────────────────────────────────────────────────────────


@dataclass
class Heading:
    level: int
    content: list[Inline]
    numbered: bool = True
    #: The LaTeX label, when the section has one.
    label: str = ""
    #: The editor's anchor for cross-references.
    anchor: str = ""
    id: str = ""
    kind: str = field(default="heading", init=False)


@dataclass
class Paragraph:
    content: list[Inline]
    align: str | None = None
    id: str = ""
    kind: str = field(default="paragraph", init=False)


@dataclass
class Equation:
    latex: str
    numbered: bool = True
    label: str = ""
    anchor: str = ""
    #: The display environment (``equation``, ``align``, ``gather``...).
    env: str = ""
    env_arg: str = ""
    id: str = ""
    kind: str = field(default="equation", init=False)


@dataclass
class Figure:
    #: A ``data:`` URL, an ``/api/v1/assets/...`` URL, or an https link.
    src: str
    caption: list[Inline] = field(default_factory=list)
    alt: str = ""
    #: Width as a percentage of the text width.
    width: int = 80
    label: str = ""
    anchor: str = ""
    path: str = ""
    wide: bool = False
    id: str = ""
    kind: str = field(default="figure", init=False)


@dataclass
class TableCell:
    content: list["Block"]
    header: bool = False
    colspan: int = 1
    rowspan: int = 1
    align: str | None = None


@dataclass
class Table:
    rows: list[list[TableCell]]
    caption: list[Inline] = field(default_factory=list)
    label: str = ""
    anchor: str = ""
    wide: bool = False
    id: str = ""
    kind: str = field(default="table", init=False)

    @property
    def column_count(self) -> int:
        return max((sum(cell.colspan for cell in row) for row in self.rows), default=0)


@dataclass
class ListBlock:
    items: list[list["Block"]]
    ordered: bool = False
    start: int = 1
    id: str = ""
    kind: str = field(default="list", init=False)


@dataclass
class Quote:
    content: list["Block"]
    id: str = ""
    kind: str = field(default="quote", init=False)


@dataclass
class CodeBlock:
    text: str
    language: str = ""
    id: str = ""
    kind: str = field(default="code", init=False)


@dataclass
class RawBlock:
    """Source a format could not represent, kept verbatim so it survives."""

    source: str
    format: str = "latex"
    id: str = ""
    kind: str = field(default="raw", init=False)


@dataclass
class PageBreak:
    id: str = ""
    kind: str = field(default="page-break", init=False)


@dataclass
class HorizontalRule:
    id: str = ""
    kind: str = field(default="rule", init=False)


@dataclass
class BibliographyBlock:
    """Where the reference list goes."""

    id: str = ""
    kind: str = field(default="bibliography", init=False)


Block = Union[Heading, Paragraph, Equation, Figure, Table, ListBlock, Quote, CodeBlock, RawBlock, PageBreak, HorizontalRule, BibliographyBlock]


@dataclass
class Metadata:
    title: list[Inline] = field(default_factory=list)
    #: One entry per line of the author block: names, affiliations, e-mails.
    authors: list[list[Inline]] = field(default_factory=list)
    abstract: list[Block] = field(default_factory=list)
    keywords: list[Inline] = field(default_factory=list)


@dataclass
class Document:
    metadata: Metadata = field(default_factory=Metadata)
    blocks: list[Block] = field(default_factory=list)
    #: The reference database as BibTeX (cited and uncited entries).
    bibtex: str = ""
    #: Page and citation settings (the editor's PaperSettings).
    settings: dict[str, Any] = field(default_factory=dict)
    #: LaTeX preamble statements the author wrote (macros, packages).
    preamble: str = ""
    #: Where this document came from: {"format": ..., "path": ...}.
    source: dict[str, Any] = field(default_factory=dict)
    diagnostics: list[Diagnostic] = field(default_factory=list)

    # ── Traversal ────────────────────────────────────────────────────────
    def walk_blocks(self) -> Iterator[Block]:
        """Every block, depth first: metadata abstract, then the body."""
        yield from _walk_blocks(self.metadata.abstract)
        yield from _walk_blocks(self.blocks)

    def walk_inlines(self) -> Iterator[Inline]:
        for inlines in (self.metadata.title, self.metadata.keywords, *self.metadata.authors):
            yield from inlines
        for block in self.walk_blocks():
            yield from block_inlines(block)

    def title_text(self) -> str:
        return inline_text(self.metadata.title)

    def warn(self, message: str, *, node_id: str | None = None, severity: Severity = "warning") -> None:
        self.diagnostics.append(Diagnostic(severity, message, node_id=node_id))

    # ── Serialization (document.json) ────────────────────────────────────
    def to_json(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "metadata": {
                "title": [_inline_json(item) for item in self.metadata.title],
                "authors": [[_inline_json(item) for item in line] for line in self.metadata.authors],
                "abstract": [_block_json(block) for block in self.metadata.abstract],
                "keywords": [_inline_json(item) for item in self.metadata.keywords],
            },
            "settings": self.settings,
            "preamble": self.preamble,
            "blocks": [_block_json(block) for block in self.blocks],
            "bibtex": self.bibtex,
            "source": self.source,
            "diagnostics": [item.to_json() for item in self.diagnostics],
        }


def _walk_blocks(blocks: list[Block]) -> Iterator[Block]:
    for block in blocks:
        yield block
        if isinstance(block, ListBlock):
            for item in block.items:
                yield from _walk_blocks(item)
        elif isinstance(block, Quote):
            yield from _walk_blocks(block.content)
        elif isinstance(block, Table):
            for row in block.rows:
                for cell in row:
                    yield from _walk_blocks(cell.content)


def block_inlines(block: Block) -> list[Inline]:
    if isinstance(block, (Heading, Paragraph)):
        return block.content
    if isinstance(block, (Figure, Table)):
        return block.caption
    return []


def inline_text(inlines: list[Inline]) -> str:
    parts: list[str] = []
    for item in inlines:
        if isinstance(item, Text):
            parts.append(item.text)
        elif isinstance(item, InlineMath):
            parts.append(item.latex)
        elif isinstance(item, LineBreak):
            parts.append(" ")
        elif isinstance(item, Citation):
            parts.append("[" + ", ".join(item.keys) + "]")
        elif isinstance(item, CrossRef):
            parts.append(item.target)
        elif isinstance(item, RawInline):
            parts.append(item.source)
    return "".join(parts)


def _fields(node: Any) -> dict[str, Any]:
    value: dict[str, Any] = {"type": node.kind}
    for name, item in vars(node).items():
        if name == "kind":
            continue
        if item in ("", None, (), []) and name not in {"content", "rows", "items", "keys"}:
            continue
        value[name] = item
    return value


def _inline_json(node: Inline) -> dict[str, Any]:
    value = _fields(node)
    if isinstance(node, Text) and node.marks:
        value["marks"] = list(node.marks)
    return value


def _block_json(node: Block) -> dict[str, Any]:
    value = _fields(node)
    if isinstance(node, (Heading, Paragraph)):
        value["content"] = [_inline_json(item) for item in node.content]
    elif isinstance(node, (Figure, Table)):
        value["caption"] = [_inline_json(item) for item in node.caption]
        if isinstance(node, Table):
            value["rows"] = [
                [
                    {k: v for k, v in {"header": cell.header, "colspan": cell.colspan, "rowspan": cell.rowspan, "align": cell.align}.items() if v not in (None, False, 1)}
                    | {"content": [_block_json(child) for child in cell.content]}
                    for cell in row
                ]
                for row in node.rows
            ]
    elif isinstance(node, ListBlock):
        value["items"] = [[_block_json(child) for child in item] for item in node.items]
    elif isinstance(node, Quote):
        value["content"] = [_block_json(child) for child in node.content]
    return value


# ── Stable ids ──────────────────────────────────────────────────────────────

_PREFIX = {
    "heading": "section",
    "paragraph": "paragraph",
    "equation": "equation",
    "figure": "figure",
    "table": "table",
    "list": "list",
    "quote": "quote",
    "code": "code",
    "raw": "raw",
    "page-break": "page-break",
    "rule": "rule",
    "bibliography": "bibliography",
    "math": "math",
    "citation": "citation",
    "ref": "ref",
    "footnote": "footnote",
    "raw-inline": "raw-inline",
}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48]


def assign_ids(document: Document) -> Document:
    """Gives every block and inline object an id that depends only on the
    document's content and order, so the same paper always gets the same ids.
    Ids already present are kept."""
    used: set[str] = set()
    counters: dict[str, int] = {}

    def claim(candidate: str) -> str:
        unique, suffix = candidate, 2
        while unique in used:
            unique = f"{candidate}-{suffix}"
            suffix += 1
        used.add(unique)
        return unique

    def next_id(node: Any, hint: str = "") -> None:
        if getattr(node, "id", None):
            node.id = claim(node.id)
            return
        prefix = _PREFIX.get(node.kind, node.kind)
        counters[prefix] = counters.get(prefix, 0) + 1
        node.id = claim(f"{prefix}-{_slug(hint)}" if hint and _slug(hint) else f"{prefix}-{counters[prefix]}")

    for block in document.walk_blocks():
        if isinstance(block, Heading):
            next_id(block, inline_text(block.content))
        else:
            next_id(block)
        for item in block_inlines(block):
            if not isinstance(item, (Text, LineBreak)):
                next_id(item)
    return document


# ── Statistics (for conversion reports) ─────────────────────────────────────


def statistics(document: Document) -> dict[str, int]:
    counts = {
        "sections": 0,
        "paragraphs": 0,
        "equations": 0,
        "figures": 0,
        "tables": 0,
        "lists": 0,
        "citations": 0,
        "crossrefs": 0,
        "footnotes": 0,
        "raw": 0,
    }
    for block in document.walk_blocks():
        if isinstance(block, Heading):
            counts["sections"] += 1
        elif isinstance(block, Paragraph):
            counts["paragraphs"] += 1
        elif isinstance(block, Equation):
            counts["equations"] += 1
        elif isinstance(block, Figure):
            counts["figures"] += 1
        elif isinstance(block, Table):
            counts["tables"] += 1
        elif isinstance(block, ListBlock):
            counts["lists"] += 1
        elif isinstance(block, RawBlock):
            counts["raw"] += 1
    for item in document.walk_inlines():
        if isinstance(item, Citation):
            counts["citations"] += len(item.keys)
        elif isinstance(item, CrossRef):
            counts["crossrefs"] += 1
        elif isinstance(item, Footnote):
            counts["footnotes"] += 1
        elif isinstance(item, RawInline):
            counts["raw"] += 1
    return counts
