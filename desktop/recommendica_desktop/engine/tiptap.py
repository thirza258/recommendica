"""The visual editor's ProseMirror JSON → the canonical model.

The node and mark names are those of ``frontend/src/write/visual/schema.ts``
and the TipTap extensions it configures. LaTeX papers reach this module after
the page has run the editor's own lossless LaTeX → visual conversion, so the
desktop has one LaTeX parser (the editor's), not two that drift apart.
"""

from __future__ import annotations

from typing import Any

from .model import (
    BibliographyBlock,
    Block,
    Citation,
    CodeBlock,
    CrossRef,
    Diagnostic,
    Document,
    Equation,
    Figure,
    Footnote,
    Heading,
    HorizontalRule,
    Inline,
    InlineMath,
    LineBreak,
    ListBlock,
    Metadata,
    PageBreak,
    Paragraph,
    Quote,
    RawBlock,
    RawInline,
    Table,
    TableCell,
    Text,
    assign_ids,
)

_MARKS = {
    "bold": "bold",
    "italic": "italic",
    "underline": "underline",
    "strike": "strike",
    "code": "code",
    "superscript": "superscript",
    "subscript": "subscript",
    "highlight": "highlight",
}


def _attrs(node: dict[str, Any]) -> dict[str, Any]:
    value = node.get("attrs")
    return value if isinstance(value, dict) else {}


def _children(node: dict[str, Any]) -> list[dict[str, Any]]:
    value = node.get("content")
    return [child for child in value if isinstance(child, dict)] if isinstance(value, list) else []


def _string(value: Any) -> str:
    return value if isinstance(value, str) else ""


class _Reader:
    def __init__(self) -> None:
        self.diagnostics: list[Diagnostic] = []

    # ── Inline ───────────────────────────────────────────────────────────
    def inlines(self, nodes: list[dict[str, Any]]) -> list[Inline]:
        result: list[Inline] = []
        for node in nodes:
            item = self.inline(node)
            if item is None:
                continue
            # Adjacent text with the same formatting reads as one run.
            previous = result[-1] if result else None
            if isinstance(item, Text) and isinstance(previous, Text) and (previous.marks, previous.href, previous.color) == (item.marks, item.href, item.color):
                previous.text += item.text
            else:
                result.append(item)
        return result

    def inline(self, node: dict[str, Any]) -> Inline | None:
        kind = node.get("type")
        attrs = _attrs(node)
        if kind == "text":
            marks: list[str] = []
            href: str | None = None
            color: str | None = None
            for mark in node.get("marks") or []:
                if not isinstance(mark, dict):
                    continue
                mark_type = mark.get("type")
                mark_attrs = _attrs(mark)
                if mark_type in _MARKS:
                    marks.append(_MARKS[mark_type])
                elif mark_type == "link" and isinstance(mark_attrs.get("href"), str):
                    href = mark_attrs["href"]
                elif mark_type == "textStyle" and isinstance(mark_attrs.get("color"), str):
                    color = mark_attrs["color"]
            return Text(_string(node.get("text")), tuple(dict.fromkeys(marks)), href, color)
        if kind == "hardBreak":
            return LineBreak()
        if kind == "mathInline":
            return InlineMath(_string(attrs.get("latex")))
        if kind == "citation":
            keys = [key for key in attrs.get("keys") or [] if isinstance(key, str) and key]
            return Citation(keys, _string(attrs.get("command")), _string(attrs.get("pre")), _string(attrs.get("post")))
        if kind == "crossRef":
            return CrossRef(_string(attrs.get("target")), _string(attrs.get("command")))
        if kind == "footnote":
            return Footnote(_string(attrs.get("text")), _string(attrs.get("latex")))
        if kind == "rawInline":
            return RawInline(_string(attrs.get("source")))
        text = self.text_of(node)
        if text:
            self.diagnostics.append(Diagnostic("warning", f"Inline “{kind}” was kept as plain text."))
            return Text(text)
        return None

    def text_of(self, node: dict[str, Any]) -> str:
        if node.get("type") == "text":
            return _string(node.get("text"))
        return "".join(self.text_of(child) for child in _children(node))

    # ── Blocks ───────────────────────────────────────────────────────────
    def blocks(self, nodes: list[dict[str, Any]]) -> list[Block]:
        result: list[Block] = []
        for node in nodes:
            result.extend(self.block(node))
        return result

    def block(self, node: dict[str, Any]) -> list[Block]:
        kind = node.get("type")
        attrs = _attrs(node)
        align = attrs.get("textAlign") if attrs.get("textAlign") in {"left", "center", "right", "justify"} else None
        if kind == "paragraph":
            return [Paragraph(self.inlines(_children(node)), align)]
        if kind == "heading":
            level = attrs.get("level") if isinstance(attrs.get("level"), int) else 1
            return [Heading(max(1, min(6, level)), self.inlines(_children(node)), attrs.get("numbered") is not False, _string(attrs.get("label")), _string(attrs.get("id")))]
        if kind == "mathBlock":
            return [
                Equation(
                    _string(attrs.get("latex")),
                    attrs.get("numbered") is not False,
                    _string(attrs.get("label")),
                    _string(attrs.get("id")),
                    _string(attrs.get("env")),
                    _string(attrs.get("envArg")),
                )
            ]
        if kind == "figure":
            caption = next((child for child in _children(node) if child.get("type") == "figcaption"), {})
            width = attrs.get("width") if isinstance(attrs.get("width"), (int, float)) else 80
            return [
                Figure(
                    _string(attrs.get("src")),
                    self.inlines(_children(caption)),
                    _string(attrs.get("alt")),
                    int(max(5, min(100, width))),
                    _string(attrs.get("label")),
                    _string(attrs.get("id")),
                    _string(attrs.get("path")),
                    attrs.get("wide") is True,
                )
            ]
        if kind == "tableFigure":
            children = _children(node)
            caption = next((child for child in children if child.get("type") == "figcaption"), {})
            table = next((child for child in children if child.get("type") == "table"), {})
            return [Table(self.rows(table), self.inlines(_children(caption)), _string(attrs.get("label")), _string(attrs.get("id")), attrs.get("wide") is True)]
        if kind == "table":
            return [Table(self.rows(node))]
        if kind in {"bulletList", "orderedList"}:
            items = [self.blocks(_children(item)) for item in _children(node) if item.get("type") == "listItem"]
            start = attrs.get("start") if isinstance(attrs.get("start"), int) else 1
            return [ListBlock(items, kind == "orderedList", start)]
        if kind == "blockquote":
            return [Quote(self.blocks(_children(node)))]
        if kind == "codeBlock":
            return [CodeBlock(self.text_of(node), _string(attrs.get("language")))]
        if kind == "rawLatex":
            return [RawBlock(_string(attrs.get("source")))]
        if kind == "pageBreak":
            return [PageBreak()]
        if kind == "horizontalRule":
            return [HorizontalRule()]
        if kind == "bibliography":
            return [BibliographyBlock()]
        # Front matter blocks are lifted into the metadata by `read_document`;
        # anywhere else they read as ordinary paragraphs.
        if kind in {"paperTitle", "paperAuthors", "paperKeywords"}:
            return [Paragraph(self.inlines(_children(node)))]
        if kind == "paperAbstract":
            return self.blocks(_children(node))
        text = self.text_of(node)
        self.diagnostics.append(Diagnostic("warning", f"Block “{kind}” is not part of the document model; its text was kept as a paragraph."))
        return [Paragraph([Text(text)])] if text else []

    def rows(self, table: dict[str, Any]) -> list[list[TableCell]]:
        rows: list[list[TableCell]] = []
        for row in _children(table):
            if row.get("type") != "tableRow":
                continue
            cells: list[TableCell] = []
            for cell in _children(row):
                attrs = _attrs(cell)
                cells.append(
                    TableCell(
                        self.blocks(_children(cell)),
                        cell.get("type") == "tableHeader",
                        int(attrs.get("colspan") or 1),
                        int(attrs.get("rowspan") or 1),
                    )
                )
            rows.append(cells)
        return rows


def _split_lines(inlines: list[Inline]) -> list[list[Inline]]:
    lines: list[list[Inline]] = [[]]
    for item in inlines:
        if isinstance(item, LineBreak):
            lines.append([])
        else:
            lines[-1].append(item)
    return [line for line in lines if any(not isinstance(item, Text) or item.text.strip() for item in line)]


def from_tiptap(
    content: dict[str, Any] | None,
    *,
    bib: str = "",
    settings: dict[str, Any] | None = None,
    title: str = "",
    preamble: str = "",
    source: dict[str, Any] | None = None,
) -> Document:
    """The canonical model of a visual paper's ProseMirror JSON."""
    reader = _Reader()
    metadata = Metadata()
    body: list[Block] = []
    for node in _children(content or {}):
        kind = node.get("type")
        if kind == "paperTitle" and not metadata.title:
            metadata.title = reader.inlines(_children(node))
        elif kind == "paperAuthors" and not metadata.authors:
            metadata.authors = _split_lines(reader.inlines(_children(node)))
        elif kind == "paperAbstract" and not metadata.abstract:
            metadata.abstract = reader.blocks(_children(node))
        elif kind == "paperKeywords" and not metadata.keywords:
            metadata.keywords = reader.inlines(_children(node))
        else:
            body.extend(reader.block(node))
    if not metadata.title and title.strip():
        metadata.title = [Text(title.strip())]
    document = Document(metadata, body, bib or "", dict(settings or {}), preamble or "", dict(source or {}), reader.diagnostics)
    return assign_ids(document)


def from_paper(paper: dict[str, Any]) -> Document:
    """The canonical model of a saved visual paper (``PaperDocument``)."""
    if paper.get("kind") == "latex" and not isinstance(paper.get("content"), dict):
        raise ValueError("A LaTeX paper must be converted to visual content first.")
    return from_tiptap(
        paper.get("content") if isinstance(paper.get("content"), dict) else None,
        bib=_string(paper.get("bib")),
        settings=paper.get("settings") if isinstance(paper.get("settings"), dict) else {},
        title=_string(paper.get("title")),
        preamble=_string(paper.get("latexPreamble")),
        source={"format": "recommendica-visual", "id": _string(paper.get("id")), "title": _string(paper.get("title"))},
    )
