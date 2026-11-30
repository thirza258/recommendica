"""The canonical model → Markdown that Pandoc understands.

Front matter in YAML, ``$…$``/``$$…$$`` math, ``[@key]`` citations with a
``.bib`` file beside the text, ``@label`` cross-references (pandoc-crossref),
``[^n]`` footnotes, pipe tables with ``Table:`` captions, and LaTeX blocks as
raw ``{=latex}`` code so ``pandoc paper.md -o paper.tex`` keeps them.
Figures are written as image files in a ``<name>_files`` folder.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .docx_writer import AssetResolver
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
    PageBreak,
    Paragraph,
    Quote,
    RawBlock,
    RawInline,
    Table,
    Text,
    inline_text,
)

EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/webp": "webp", "image/svg+xml": "svg"}


@dataclass
class MarkdownResult:
    text: str
    #: Files to write beside the Markdown: {relative path: bytes}.
    files: dict[str, bytes] = field(default_factory=dict)
    diagnostics: list[Diagnostic] = field(default_factory=list)


def _escape(text: str) -> str:
    text = re.sub(r"([\\`*_\[\]<>|$])", r"\\\1", text)
    return text


def _yaml(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


class MarkdownWriter:
    def __init__(self, document: Document, resolve: AssetResolver, files_folder: str, bib_name: str) -> None:
        self.doc = document
        self.resolve = resolve
        self.files_folder = files_folder
        self.bib_name = bib_name
        self.files: dict[str, bytes] = {}
        self.notes: list[str] = []
        self.diagnostics: list[Diagnostic] = []
        self.figures = 0
        self.raw = 0

    # ── Inline ───────────────────────────────────────────────────────────
    def inlines(self, items: list[Inline]) -> str:
        out: list[str] = []
        for item in items:
            if isinstance(item, Text):
                out.append(self.text(item))
            elif isinstance(item, LineBreak):
                out.append("\\\n")
            elif isinstance(item, InlineMath):
                out.append(f"${item.latex.strip()}$")
            elif isinstance(item, Citation):
                keys = [key for key in item.keys if key]
                if not keys:
                    continue
                if item.command in {"citet", "textcite", "Citet"}:
                    out.append("; ".join(f"@{key}" for key in keys))
                else:
                    cites = "; ".join(f"@{key}" for key in keys)
                    prefix = f"{item.prefix} " if item.prefix else ""
                    suffix = f", {item.suffix}" if item.suffix else ""
                    out.append(f"[{prefix}{cites}{suffix}]")
            elif isinstance(item, CrossRef):
                out.append(f"@{item.target}" if item.target else "??")
            elif isinstance(item, Footnote):
                self.notes.append(item.text)
                out.append(f"[^{len(self.notes)}]")
            elif isinstance(item, RawInline):
                self.raw += 1
                out.append(f"`{item.source}`{{=latex}}")
        return "".join(out)

    def text(self, item: Text) -> str:
        if "code" in item.marks:
            fence = "``" if "`" in item.text else "`"
            body = f"{fence}{item.text}{fence}"
        else:
            body = _escape(item.text)
            if not body.strip():
                return body
            leading = body[: len(body) - len(body.lstrip())]
            trailing = body[len(body.rstrip()):]
            core = body.strip()
            if "bold" in item.marks:
                core = f"**{core}**"
            if "italic" in item.marks:
                core = f"*{core}*"
            if "strike" in item.marks:
                core = f"~~{core}~~"
            if "superscript" in item.marks:
                core = f"^{core}^"
            elif "subscript" in item.marks:
                core = f"~{core}~"
            body = leading + core + trailing
        if item.href:
            body = f"[{body}]({item.href})"
        return body

    # ── Blocks ───────────────────────────────────────────────────────────
    def blocks(self, blocks: list[Block], indent: str = "") -> list[str]:
        parts: list[str] = []
        for block in blocks:
            text = self.block(block, indent)
            if text is not None:
                parts.append(text)
        return parts

    def block(self, block: Block, indent: str = "") -> str | None:  # noqa: C901 - one case per block type
        if isinstance(block, Paragraph):
            text = self.inlines(block.content).strip()
            return indent + text.replace("\n", "\n" + indent) if text else None
        if isinstance(block, Heading):
            label = f" {{#{block.label}}}" if block.label else ""
            unnumbered = " {-}" if not block.numbered and not label else ""
            return f"{'#' * max(1, min(6, block.level))} {self.inlines(block.content).strip()}{label}{unnumbered}"
        if isinstance(block, Equation):
            label = f" {{#{block.label}}}" if block.label else ""
            latex = block.latex.strip()
            if block.env and block.env not in {"equation", "equation*", "displaymath"}:
                latex = f"\\begin{{{block.env}}}{block.env_arg}\n{latex}\n\\end{{{block.env}}}"
            return f"$$\n{latex}\n$${label}"
        if isinstance(block, Figure):
            return self.figure(block)
        if isinstance(block, Table):
            return self.table(block)
        if isinstance(block, ListBlock):
            lines = []
            for number, item in enumerate(block.items, start=block.start):
                marker = f"{number}. " if block.ordered else "- "
                children = self.blocks(item, indent + " " * len(marker))
                if not children:
                    lines.append(indent + marker.rstrip())
                    continue
                first = children[0][len(indent) + len(marker):] if children[0].startswith(indent + " " * len(marker)) else children[0].lstrip()
                lines.append(indent + marker + first)
                lines.extend(children[1:])
            return "\n".join(lines)
        if isinstance(block, Quote):
            inner = "\n\n".join(self.blocks(block.content))
            return "\n".join(f"> {line}" if line else ">" for line in inner.split("\n"))
        if isinstance(block, CodeBlock):
            fence = "````" if "```" in block.text else "```"
            return f"{fence}{block.language}\n{block.text}\n{fence}"
        if isinstance(block, RawBlock):
            self.raw += 1
            fence = "````" if "```" in block.source else "```"
            return f"{fence}{{=latex}}\n{block.source}\n{fence}"
        if isinstance(block, PageBreak):
            return "```{=latex}\n\\newpage\n```"
        if isinstance(block, HorizontalRule):
            return "* * *"
        if isinstance(block, BibliographyBlock):
            return "# References {-}\n\n::: {#refs}\n:::"
        return None

    def figure(self, block: Figure) -> str:
        self.figures += 1
        caption = self.inlines(block.caption).strip()
        found = self.resolve(block.src) if block.src else None
        if found is not None:
            media_type, data = found
            name = f"{self.files_folder}/figure-{self.figures}.{EXTENSIONS.get(media_type, 'png')}"
            self.files[name] = data
            target = name
        elif block.src.startswith("https://"):
            target = block.src
        else:
            self.diagnostics.append(Diagnostic("warning", "A figure's image is not available; only its caption was written.", node_id=block.id or None))
            target = ""
        attributes = []
        if block.label:
            attributes.append(f"#{block.label}")
        if block.width and block.width != 100:
            attributes.append(f"width={block.width}%")
        suffix = f"{{{' '.join(attributes)}}}" if attributes else ""
        return f"![{caption}]({target}){suffix}"

    def table(self, block: Table) -> str:
        columns = max(1, block.column_count)
        if any(cell.colspan > 1 or cell.rowspan > 1 for row in block.rows for cell in row):
            self.diagnostics.append(Diagnostic("warning", "Merged table cells were split; Markdown tables have no spans.", node_id=block.id or None))

        def cell_text(cell) -> str:
            text = " ".join(self.inlines(child.content).strip() for child in cell.content if isinstance(child, Paragraph))
            return text.replace("|", "\\|").replace("\n", " ") or " "

        rows = [[cell_text(cell) for cell in row] + [" "] * (columns - len(row)) for row in block.rows]
        if not rows:
            return ""
        header, body = rows[0], rows[1:]
        lines = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * columns) + "|"]
        lines += ["| " + " | ".join(row[:columns]) + " |" for row in body]
        caption = self.inlines(block.caption).strip()
        label = f" {{#{block.label}}}" if block.label else ""
        if caption or label:
            lines += ["", f"Table: {caption}{label}"]
        return "\n".join(lines)

    # ── Whole document ───────────────────────────────────────────────────
    def write(self) -> MarkdownResult:
        meta = self.doc.metadata
        front = ["---"]
        if meta.title:
            front.append(f"title: {_yaml(inline_text(meta.title))}")
        if meta.authors:
            front.append("author:")
            front.extend(f"  - {_yaml(inline_text(line))}" for line in meta.authors)
        if meta.keywords:
            words = [word.strip() for word in re.split(r"[,;]", inline_text(meta.keywords)) if word.strip()]
            front.append("keywords: [" + ", ".join(_yaml(word) for word in words) + "]")
        if meta.abstract:
            front.append("abstract: |")
            for line in "\n\n".join(self.blocks(meta.abstract)).split("\n"):
                front.append(f"  {line}" if line else "")
        if self.doc.bibtex.strip():
            front.append(f"bibliography: {_yaml(self.bib_name)}")
            self.files[self.bib_name] = self.doc.bibtex.encode("utf-8")
            if self.doc.settings.get("citationStyle") == "apa":
                front.append("csl: apa.csl")
        if self.doc.preamble.strip():
            front.append("header-includes: |")
            front.extend(f"  {line}" for line in self.doc.preamble.strip().split("\n"))
        front.append("---")
        body = self.blocks(self.doc.blocks)
        text = "\n".join(front) + "\n\n" + "\n\n".join(part for part in body if part.strip())
        if self.notes:
            text += "\n\n" + "\n".join(f"[^{index}]: {note}" for index, note in enumerate(self.notes, start=1))
        if self.raw:
            self.diagnostics.append(
                Diagnostic("info", f"{self.raw} LaTeX construct{'s were' if self.raw != 1 else ' was'} kept as raw LaTeX ({{=latex}}), which Pandoc passes to LaTeX unchanged.")
            )
        return MarkdownResult(text.rstrip() + "\n", self.files, self.diagnostics)


def write_markdown(document: Document, resolve: AssetResolver, *, files_folder: str = "figures", bib_name: str = "references.bib") -> MarkdownResult:
    return MarkdownWriter(document, resolve, files_folder, bib_name).write()
