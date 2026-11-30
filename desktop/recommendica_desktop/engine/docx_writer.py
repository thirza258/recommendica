"""The canonical model → a real Word document (.docx).

Written directly as Office Open XML, because a usable academic document
needs parts python-docx does not write: footnotes, Office Math, Word's own
citation fields and source list, numbered captions and cross-references.

What Word gets:

* headings in Word's Heading 1–6 styles, numbered by a multilevel list
  linked to the styles (so Word renumbers when sections move);
* equations as Office Math, numbered with a SEQ field; LaTeX that has no Word
  equivalent stays visible as LaTeX text, with a warning;
* figures and tables with "Figure n:"/"Table n:" captions (Caption style,
  SEQ fields), and cross-references as REF fields to bookmarks;
* citations as Word citation fields backed by a Word source list, so Word's
  References tab can manage them, with the reference list in a
  BIBLIOGRAPHY field formatted in the paper's citation style;
* footnotes as real footnotes; lists as real numbered and bulleted lists;
* LaTeX blocks (TikZ, custom environments) in a "LaTeX Source" paragraph
  style, kept verbatim so importing the file again can restore them.

The writer is deterministic: the same document gives the same bytes.
"""

from __future__ import annotations

import io
import re
import struct
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable
from xml.sax.saxutils import escape, quoteattr

from .bibtex import Entry, author_year_label, format_reference, parse_bibtex, word_source_type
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
    TableCell,
    Text,
    inline_text,
)
from .omml import Unsupported, latex_to_omml, lines_to_omml, parse_macros

#: Resolves a figure ``src`` to ``(media type, bytes)``, or None.
AssetResolver = Callable[[str], "tuple[str, bytes] | None"]
#: Turns an image Word cannot show (SVG, WebP) into PNG bytes, or None.
Rasterizer = Callable[[bytes, str], "bytes | None"]

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
}
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
FIXED_TIME = (1980, 1, 1, 0, 0, 0)

PAGE = {"a4": (11906, 16838), "letter": (12240, 15840)}
MARGIN = {"narrow": 1080, "normal": 1440, "wide": 1800}
FONTS = {"cm": "Cambria", "times": "Times New Roman", "palatino": "Palatino Linotype", "sans": "Calibri"}
EMU_PER_TWIP = 635

_INVALID_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


#: Namespace of the custom XML part that carries the paper's own LaTeX
#: preamble (packages, macros) through Word. The Write editor's Word importer
#: reads it back (frontend/src/write/importing/docx.ts), so raw LaTeX blocks
#: kept in the "LaTeX Source" style still compile after a round trip.
PREAMBLE_NAMESPACE = "https://recommendica.nevatal.id/ns/latex-preamble"
BIBLIOGRAPHY_NAMESPACE = "http://schemas.openxmlformats.org/officeDocument/2006/bibliography"
CUSTOM_XML = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/customXml"


def _text(value: str) -> str:
    return escape(_INVALID_XML.sub("", value))


def _attr(value: str) -> str:
    return quoteattr(_INVALID_XML.sub("", value))


# ── Image sizes from the bytes ──────────────────────────────────────────────


def image_size(data: bytes, media_type: str) -> tuple[int, int] | None:
    """Pixel width and height of PNG, JPEG, GIF, WebP or SVG data."""
    try:
        if data.startswith(b"\x89PNG"):
            return struct.unpack(">II", data[16:24])
        if data[:6] in (b"GIF87a", b"GIF89a"):
            return struct.unpack("<HH", data[6:10])
        if data.startswith(b"\xff\xd8"):
            index = 2
            while index < len(data) - 9:
                if data[index] != 0xFF:
                    index += 1
                    continue
                marker = data[index + 1]
                length = struct.unpack(">H", data[index + 2:index + 4])[0]
                if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}:
                    height, width = struct.unpack(">HH", data[index + 5:index + 9])
                    return width, height
                index += 2 + length
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            chunk = data[12:16]
            if chunk == b"VP8X":
                return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
            if chunk == b"VP8L":
                bits = int.from_bytes(data[21:25], "little")
                return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
            if chunk == b"VP8 ":
                width, height = struct.unpack("<HH", data[26:30])
                return width & 0x3FFF, height & 0x3FFF
        if media_type == "image/svg+xml":
            head = data[:4000].decode("utf-8", "replace")
            box = re.search(r'viewBox\s*=\s*["\']\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', head)
            if box:
                return int(float(box.group(1))), int(float(box.group(2)))
            width = re.search(r'\bwidth\s*=\s*["\']([\d.]+)', head)
            height = re.search(r'\bheight\s*=\s*["\']([\d.]+)', head)
            if width and height:
                return int(float(width.group(1))), int(float(height.group(1)))
    except (struct.error, ValueError, IndexError):
        return None
    return None


# ── Numbering of figures, tables, equations and sections ────────────────────


@dataclass
class _Target:
    kind: str  # section, figure, table, equation
    number: str
    bookmark: str


def _number_targets(document: Document, numbered_headings: bool) -> dict[str, _Target]:
    targets: dict[str, _Target] = {}
    counters = {"figure": 0, "table": 0, "equation": 0}
    sections = [0] * 6
    bookmark_index = 0

    def register(keys: list[str], kind: str, number: str) -> None:
        nonlocal bookmark_index
        bookmark_index += 1
        target = _Target(kind, number, f"_Ref{100000 + bookmark_index}")
        for key in keys:
            if key and key not in targets:
                targets[key] = target

    for block in document.blocks:
        if isinstance(block, Heading):
            if block.numbered and numbered_headings:
                level = min(block.level, 6) - 1
                sections[level] += 1
                for deeper in range(level + 1, 6):
                    sections[deeper] = 0
                number = ".".join(str(value) for value in sections[: level + 1])
            else:
                number = inline_text(block.content)
            register([block.label, block.anchor, block.id], "section", number)
        elif isinstance(block, Figure):
            counters["figure"] += 1
            register([block.label, block.anchor, block.id], "figure", str(counters["figure"]))
        elif isinstance(block, Table) and (block.caption or block.label):
            counters["table"] += 1
            register([block.label, block.anchor, block.id], "table", str(counters["table"]))
        elif isinstance(block, Equation) and block.numbered:
            counters["equation"] += 1
            register([block.label, block.anchor, block.id], "equation", str(counters["equation"]))
    return targets


# ── The writer ──────────────────────────────────────────────────────────────


@dataclass
class _Relationship:
    id: str
    type: str
    target: str
    external: bool = False


@dataclass
class DocxResult:
    data: bytes
    diagnostics: list[Diagnostic] = field(default_factory=list)


class DocxWriter:
    def __init__(
        self,
        document: Document,
        resolve: AssetResolver,
        *,
        rasterize: Rasterizer | None = None,
        now: datetime | None = None,
    ) -> None:
        self.doc = document
        self.resolve = resolve
        self.rasterize = rasterize
        self.now = now or datetime(2000, 1, 1, tzinfo=timezone.utc)
        settings = document.settings or {}
        self.style = "apa" if settings.get("citationStyle") == "apa" else "ieee"
        self.numbered_headings = settings.get("numberedHeadings") is not False
        self.paper = PAGE.get(str(settings.get("paper") or "a4"), PAGE["a4"])
        self.margin = MARGIN.get(str(settings.get("margins") or "normal"), MARGIN["normal"])
        self.columns = 2 if settings.get("columns") == 2 else 1
        self.font = FONTS.get(str(settings.get("font") or "cm"), "Cambria")
        self.font_size = int(settings.get("fontSize") or 11)
        self.line = float(settings.get("lineSpacing") or 1.15)
        self.indent_paragraphs = settings.get("paragraphStyle", "indent") != "spaced"
        self.macros = parse_macros(document.preamble or "")
        self.entries = {entry.key: entry for entry in parse_bibtex(document.bibtex or "")}
        self.targets = _number_targets(document, self.numbered_headings)
        self.diagnostics: list[Diagnostic] = []
        self.relationships: list[_Relationship] = []
        self.media: list[tuple[str, bytes]] = []
        self.footnotes: list[str] = []
        self.cited: list[str] = []
        self.list_numbers: list[tuple[int, int]] = []  # (abstractNumId, start) per w:num
        self.counters = {"figure": 0, "table": 0, "equation": 0, "drawing": 0}
        self.bibliography_written = False
        self.missing_keys: set[str] = set()
        self.raw_blocks = 0
        self.fallback_equations = 0
        self.unresolved_refs: set[str] = set()

        # Relationships every document has.
        self._rel("http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles", "styles.xml")
        self._rel("http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings", "settings.xml")
        self._rel("http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering", "numbering.xml")
        self._rel("http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes", "footnotes.xml")

    # ── Helpers ──────────────────────────────────────────────────────────
    def _rel(self, kind: str, target: str, external: bool = False) -> str:
        rel_id = f"rId{len(self.relationships) + 1}"
        self.relationships.append(_Relationship(rel_id, kind, target, external))
        return rel_id

    def warn(self, message: str, node_id: str | None = None, severity: str = "warning") -> None:
        self.diagnostics.append(Diagnostic(severity, message, node_id=node_id))  # type: ignore[arg-type]

    @property
    def text_width(self) -> int:
        """Usable width in twips (one column)."""
        width = self.paper[0] - 2 * self.margin
        return width if self.columns == 1 else (width - 720) // 2

    # ── Inline content ───────────────────────────────────────────────────
    def run(self, text: str, marks: tuple[str, ...] = (), *, style: str = "", color: str | None = None, font: str = "") -> str:
        props = []
        # Properties in the schema's order; Word rejects files that mix it up.
        if style:
            props.append(f'<w:rStyle w:val="{style}"/>')
        typeface = "Consolas" if "code" in marks else font
        if typeface:
            props.append(f'<w:rFonts w:ascii="{typeface}" w:hAnsi="{typeface}" w:cs="{typeface}"/>')
        if "bold" in marks:
            props.append("<w:b/>")
        if "italic" in marks:
            props.append("<w:i/>")
        if "strike" in marks:
            props.append("<w:strike/>")
        if color and re.fullmatch(r"#?[0-9A-Fa-f]{6}", color):
            props.append(f'<w:color w:val="{color.lstrip("#").upper()}"/>')
        if "highlight" in marks:
            props.append('<w:highlight w:val="yellow"/>')
        if "underline" in marks:
            props.append('<w:u w:val="single"/>')
        if "superscript" in marks:
            props.append('<w:vertAlign w:val="superscript"/>')
        elif "subscript" in marks:
            props.append('<w:vertAlign w:val="subscript"/>')
        rpr = f"<w:rPr>{''.join(props)}</w:rPr>" if props else ""
        pieces = []
        for index, line in enumerate(text.split("\n")):
            if index:
                pieces.append("<w:br/>")
            for part_index, part in enumerate(line.split("\t")):
                if part_index:
                    pieces.append("<w:tab/>")
                if part:
                    pieces.append(f'<w:t xml:space="preserve">{_text(part)}</w:t>')
        return f"<w:r>{rpr}{''.join(pieces)}</w:r>" if pieces else ""

    def field(self, instruction: str, result_runs: str) -> str:
        """A complex field: Word updates the result; readers see it as is."""
        return (
            '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
            f'<w:r><w:instrText xml:space="preserve"> {_text(instruction)} </w:instrText></w:r>'
            '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
            f"{result_runs}"
            '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
        )

    def inlines(self, items: list[Inline], *, in_note: bool = False) -> str:
        out: list[str] = []
        for item in items:
            if isinstance(item, Text):
                runs = self.run(item.text, item.marks, color=item.color)
                if item.href and re.match(r"^(https?:|mailto:)", item.href, re.IGNORECASE) and runs:
                    rel_id = self._rel("http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", item.href, external=True)
                    styled = runs.replace("<w:r><w:rPr>", '<w:r><w:rPr><w:rStyle w:val="Hyperlink"/>', 1) if "<w:rPr>" in runs else runs.replace("<w:r>", '<w:r><w:rPr><w:rStyle w:val="Hyperlink"/></w:rPr>', 1)
                    out.append(f'<w:hyperlink r:id="{rel_id}" w:history="1">{styled}</w:hyperlink>')
                else:
                    out.append(runs)
            elif isinstance(item, LineBreak):
                out.append("<w:r><w:br/></w:r>")
            elif isinstance(item, InlineMath):
                out.append(self.inline_math(item))
            elif isinstance(item, Citation):
                out.append(self.citation(item))
            elif isinstance(item, CrossRef):
                out.append(self.cross_ref(item))
            elif isinstance(item, Footnote):
                if in_note:
                    out.append(self.run(f" ({item.text})"))
                else:
                    out.append(self.footnote(item))
            elif isinstance(item, RawInline):
                out.append(self.run(item.source, style="LaTeXInline"))
                self.warn("Inline LaTeX was written as LaTeX text.", item.id or None, "info")
        return "".join(out)

    def inline_math(self, item: InlineMath) -> str:
        try:
            return f"<m:oMath>{latex_to_omml(item.latex, self.macros)}</m:oMath>"
        except Unsupported as error:
            self.fallback_equations += 1
            self.warn(f"An inline formula was kept as LaTeX text ({error}).", item.id or None)
            return self.run(f"${item.latex}$", style="LaTeXInline")

    def citation(self, item: Citation) -> str:
        keys = [key for key in item.keys if key]
        known = [key for key in keys if key in self.entries]
        for key in keys:
            if key not in self.entries:
                self.missing_keys.add(key)
        if not known:
            return self.run("[?]" if self.style == "ieee" else "(?)")
        for key in known:
            if key not in self.cited:
                self.cited.append(key)
        textual = item.command in {"citet", "textcite", "Citet", "citeauthor"}
        if self.style == "ieee":
            numbers = ", ".join(str(self.cited.index(key) + 1) for key in known)
            label = f"[{numbers}" + (f", {item.suffix}" if item.suffix else "") + "]"
        else:
            labels = [author_year_label(self.entries[key]) for key in known]
            if textual:
                label = "; ".join(f"{author} ({year})" for author, year in labels)
            else:
                label = "(" + "; ".join(f"{author}, {year}" for author, year in labels) + (f", {item.suffix}" if item.suffix else "") + ")"
        if item.prefix:
            label = f"{item.prefix} {label}"
        instruction = f"CITATION {known[0]} \\l 1033" + "".join(f" \\m {key}" for key in known[1:])
        return self.field(instruction, self.run(label))

    def cross_ref(self, item: CrossRef) -> str:
        target = self.targets.get(item.target)
        if target is None:
            self.unresolved_refs.add(item.target)
            return self.run("??")
        command = item.command.rstrip("*")
        word = {"figure": "Figure", "table": "Table", "section": "Section", "equation": "Eq."}[target.kind]
        # An unnumbered section has no number to point at: name it instead.
        if target.kind == "section" and not re.fullmatch(r"[\d.]+", target.number):
            return self.run(f"\u201c{target.number}\u201d")
        if command == "nameref":
            return self.run(target.number)
        switches = " \\r \\h" if target.kind == "section" else " \\h"
        number = self.field(f"REF {target.bookmark}{switches}", self.run(target.number))
        if target.kind == "equation" and command in {"", "eqref", "autoref", "cref", "Cref"}:
            number = self.run("(") + number + self.run(")")
        # The editor drops the command when it took the word before the
        # reference in ("Section~\ref{...}"); it then shows that word itself.
        if command in {"", "autoref", "cref", "Cref"}:
            return self.run(f"{word}\u00a0") + number
        return number

    def footnote(self, item: Footnote) -> str:
        number = len(self.footnotes) + 1
        body = self.run(" " + item.text) if item.text else ""
        self.footnotes.append(
            f'<w:footnote w:id="{number}"><w:p><w:pPr><w:pStyle w:val="FootnoteText"/></w:pPr>'
            f'<w:r><w:rPr><w:rStyle w:val="FootnoteReference"/></w:rPr><w:footnoteRef/></w:r>{body}</w:p></w:footnote>'
        )
        return f'<w:r><w:rPr><w:rStyle w:val="FootnoteReference"/></w:rPr><w:footnoteReference w:id="{number}"/></w:r>'

    # ── Blocks ───────────────────────────────────────────────────────────
    def paragraph(self, content: str, style: str = "", *, align: str | None = None, extra: str = "") -> str:
        props = []
        if style:
            props.append(f'<w:pStyle w:val="{style}"/>')
        props.append(extra)
        if align in {"center", "right", "justify", "left"}:
            props.append(f'<w:jc w:val="{ {"justify": "both"}.get(align, align) }"/>')
        ppr = "".join(props)
        return f"<w:p>{f'<w:pPr>{ppr}</w:pPr>' if ppr else ''}{content}</w:p>"

    def bookmarked(self, bookmark: str | None, runs: str) -> str:
        if not bookmark:
            return runs
        mark_id = int(bookmark[4:]) - 100000
        return f'<w:bookmarkStart w:id="{mark_id}" w:name="{bookmark}"/>{runs}<w:bookmarkEnd w:id="{mark_id}"/>'

    def _target_bookmark(self, *keys: str) -> str | None:
        for key in keys:
            if key and key in self.targets:
                return self.targets[key].bookmark
        return None

    def blocks(self, blocks: list[Block], *, list_level: int = -1, list_num: int = 0) -> str:
        return "".join(self.block(block, list_level=list_level, list_num=list_num) for block in blocks)

    def block(self, block: Block, *, list_level: int = -1, list_num: int = 0) -> str:  # noqa: C901 - one case per block type
        if isinstance(block, Paragraph):
            content = self.inlines(block.content)
            if list_level >= 0:
                extra = f'<w:numPr><w:ilvl w:val="{list_level}"/><w:numId w:val="{list_num}"/></w:numPr>'
                return self.paragraph(content, "ListParagraph", align=block.align, extra=extra)
            return self.paragraph(content, align=block.align)
        if isinstance(block, Heading):
            level = max(1, min(6, block.level))
            extra = "" if block.numbered or not self.numbered_headings else '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="0"/></w:numPr>'
            bookmark = self._target_bookmark(block.label, block.anchor, block.id)
            return self.paragraph(self.bookmarked(bookmark, self.inlines(block.content)), f"Heading{level}", extra=extra)
        if isinstance(block, Equation):
            return self.equation(block)
        if isinstance(block, Figure):
            return self.figure(block)
        if isinstance(block, Table):
            return self.table(block)
        if isinstance(block, ListBlock):
            return self.list_block(block, list_level + 1)
        if isinstance(block, Quote):
            return "".join(
                self.paragraph(self.inlines(child.content), "Quote") if isinstance(child, Paragraph) else self.block(child)
                for child in block.content
            )
        if isinstance(block, CodeBlock):
            return self.paragraph(self.run(block.text), "SourceCode")
        if isinstance(block, RawBlock):
            self.raw_blocks += 1
            return self.paragraph(self.run(block.source), "LaTeXSource")
        if isinstance(block, PageBreak):
            return '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'
        if isinstance(block, HorizontalRule):
            return '<w:p><w:pPr><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="auto"/></w:pBdr></w:pPr></w:p>'
        if isinstance(block, BibliographyBlock):
            return self.bibliography()
        return ""

    def equation(self, block: Equation) -> str:
        try:
            math = lines_to_omml(block.latex, self.macros)
        except Unsupported as error:
            self.fallback_equations += 1
            self.warn(f"An equation was kept as LaTeX text ({error}).", block.id or None)
            text = f"\\[ {block.latex} \\]" if not block.env else f"\\begin{{{block.env}}}{block.env_arg}\n{block.latex}\n\\end{{{block.env}}}"
            return self.paragraph(self.run(text), "LaTeXSource")
        if not block.numbered:
            return self.paragraph(f"<m:oMathPara><m:oMath>{math}</m:oMath></m:oMathPara>", "Equation", align="center")
        self.counters["equation"] += 1
        bookmark = self._target_bookmark(block.label, block.anchor, block.id)
        number = self.bookmarked(bookmark, self.field("SEQ Equation \\* ARABIC", self.run(str(self.counters["equation"]))))
        tabs = f'<w:tabs><w:tab w:val="center" w:pos="{self.text_width // 2}"/><w:tab w:val="right" w:pos="{self.text_width}"/></w:tabs>'
        return self.paragraph(
            f"<w:r><w:tab/></w:r><m:oMathPara><m:oMath>{math}</m:oMath></m:oMathPara><w:r><w:tab/></w:r>{self.run('(')}{number}{self.run(')')}",
            "Equation",
            extra=tabs,
        )

    def caption(self, kind: str, block: Figure | Table) -> str:
        self.counters[kind] += 1
        word = "Figure" if kind == "figure" else "Table"
        bookmark = self._target_bookmark(block.label, block.anchor, block.id)
        number = self.bookmarked(bookmark, self.field(f"SEQ {word} \\* ARABIC", self.run(str(self.counters[kind]))))
        content = self.run(f"{word} ") + number + self.run(": ") + self.inlines(block.caption)
        return self.paragraph(content, "Caption", extra='<w:keepNext/>' if kind == "table" else "")

    def figure(self, block: Figure) -> str:
        found = self.resolve(block.src) if block.src else None
        drawing = ""
        if found is not None:
            media_type, data = found
            if media_type in {"image/svg+xml", "image/webp"}:
                converted = self.rasterize(data, media_type) if self.rasterize else None
                if converted is None:
                    self.warn(f"A figure ({media_type}) could not be converted for Word and was left out; its caption is kept.", block.id or None)
                    data = b""
                else:
                    media_type, data = "image/png", converted
            if data:
                drawing = self.drawing(data, media_type, block)
        else:
            self.warn("A figure's image is not available; only its caption was written.", block.id or None)
        picture = self.paragraph(drawing or self.run(f"[Figure: {block.alt or 'image not available'}]", ("italic",)), "Figure", align="center", extra="<w:keepNext/>")
        return picture + self.caption("figure", block)

    def drawing(self, data: bytes, media_type: str, block: Figure) -> str:
        extension = {"image/png": "png", "image/jpeg": "jpeg", "image/gif": "gif"}.get(media_type, "png")
        index = len(self.media) + 1
        name = f"image{index}.{extension}"
        self.media.append((name, data))
        rel_id = self._rel("http://schemas.openxmlformats.org/officeDocument/2006/relationships/image", f"media/{name}")
        size = image_size(data, media_type) or (800, 600)
        width_emu = int(self.text_width * EMU_PER_TWIP * max(5, min(100, block.width)) / 100)
        height_emu = int(width_emu * size[1] / max(1, size[0]))
        self.counters["drawing"] += 1
        drawing_id = self.counters["drawing"]
        description = _attr(block.alt or inline_text(block.caption))
        return (
            "<w:r><w:drawing>"
            f'<wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{width_emu}" cy="{height_emu}"/>'
            f'<wp:docPr id="{drawing_id}" name="Figure {drawing_id}" descr={description}/>'
            '<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>'
            '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic>'
            f'<pic:nvPicPr><pic:cNvPr id="{drawing_id}" name="{name}" descr={description}/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rel_id}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{width_emu}" cy="{height_emu}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
            "</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>"
        )

    def table(self, block: Table) -> str:
        columns = max(1, block.column_count)
        width = self.text_width // columns
        grid = "".join(f'<w:gridCol w:w="{width}"/>' for _ in range(columns))
        # Cells spanning rows are written once with vMerge="restart" and as
        # empty "continue" cells in the rows below, as Word expects.
        occupied: dict[tuple[int, int], tuple[int, TableCell]] = {}
        rows_xml = []
        for row_index, row in enumerate(block.rows):
            cells_xml = []
            column = 0
            queue = list(row)
            header_row = bool(row) and all(cell.header for cell in row)
            while column < columns:
                if (row_index, column) in occupied:
                    span, origin = occupied[(row_index, column)]
                    props = f'<w:tcW w:w="{width * span}" w:type="dxa"/>' + (f'<w:gridSpan w:val="{span}"/>' if span > 1 else "") + "<w:vMerge/>"
                    cells_xml.append(f"<w:tc><w:tcPr>{props}</w:tcPr><w:p/></w:tc>")
                    column += span
                    continue
                if not queue:
                    cells_xml.append(f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/></w:tcPr><w:p/></w:tc>')
                    column += 1
                    continue
                cell = queue.pop(0)
                span = max(1, min(cell.colspan, columns - column))
                props = f'<w:tcW w:w="{width * span}" w:type="dxa"/>' + (f'<w:gridSpan w:val="{span}"/>' if span > 1 else "")
                if cell.rowspan > 1:
                    props += '<w:vMerge w:val="restart"/>'
                    for below in range(1, cell.rowspan):
                        occupied[(row_index + below, column)] = (span, cell)
                content = "".join(
                    self.paragraph(self.inlines(child.content), "TableText", align=child.align) if isinstance(child, Paragraph) else self.block(child)
                    for child in cell.content
                ) or "<w:p/>"
                cells_xml.append(f"<w:tc><w:tcPr>{props}</w:tcPr>{content}</w:tc>")
                column += span
            trpr = "<w:trPr><w:tblHeader/></w:trPr>" if header_row else ""
            rows_xml.append(f"<w:tr>{trpr}{''.join(cells_xml)}</w:tr>")
        table = (
            '<w:tbl><w:tblPr><w:tblStyle w:val="AcademicTable"/><w:tblW w:w="0" w:type="auto"/><w:jc w:val="center"/>'
            '<w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" w:noHBand="1" w:noVBand="1"/></w:tblPr>'
            f"<w:tblGrid>{grid}</w:tblGrid>{''.join(rows_xml)}</w:tbl>"
        )
        if block.caption or block.label:
            return self.caption("table", block) + table + "<w:p/>"
        return table + "<w:p/>"

    def list_block(self, block: ListBlock, level: int) -> str:
        level = min(level, 8)
        self.list_numbers.append((2 if block.ordered else 1, block.start if block.ordered else 1))
        num_id = len(self.list_numbers) + 1  # numId 1 is the heading numbering
        out = []
        for item in block.items:
            for index, child in enumerate(item):
                if isinstance(child, Paragraph) and index == 0:
                    out.append(self.block(child, list_level=level, list_num=num_id))
                elif isinstance(child, ListBlock):
                    out.append(self.list_block(child, level + 1))
                elif isinstance(child, Paragraph):
                    out.append(self.paragraph(self.inlines(child.content), "ListParagraph", extra=f'<w:ind w:left="{720 * (level + 1)}"/>'))
                else:
                    out.append(self.block(child))
        return "".join(out)

    def bibliography(self) -> str:
        if self.bibliography_written:
            return ""
        self.bibliography_written = True
        keys = self.cited or list(self.entries)
        if not keys:
            return ""
        heading = self.paragraph(self.run("References"), "Heading1", extra='<w:numPr><w:ilvl w:val="0"/><w:numId w:val="0"/></w:numPr>')
        ordered = keys if self.style == "ieee" else sorted(keys, key=lambda key: (author_year_label(self.entries[key])[0].lower(), self.entries[key].year))
        paragraphs = []
        for index, key in enumerate(ordered):
            text = format_reference(self.entries[key], self.style)
            if self.style == "ieee":
                text = f"[{index + 1}]\t{text}"
            runs = self.run(text)
            if index == 0:
                runs = '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> BIBLIOGRAPHY </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r>' + runs
            if index == len(ordered) - 1:
                runs += '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
            paragraphs.append(self.paragraph(runs, "Bibliography"))
        return heading + "".join(paragraphs)

    # ── Front matter ─────────────────────────────────────────────────────
    def front_matter(self) -> str:
        meta = self.doc.metadata
        out = []
        if meta.title:
            out.append(self.paragraph(self.inlines(meta.title), "Title"))
        for line in meta.authors:
            out.append(self.paragraph(self.inlines(line), "Author"))
        if meta.abstract:
            out.append(self.paragraph(self.run("Abstract"), "AbstractHeading"))
            for block in meta.abstract:
                if isinstance(block, Paragraph):
                    out.append(self.paragraph(self.inlines(block.content), "Abstract"))
                else:
                    out.append(self.block(block))
        if meta.keywords:
            out.append(self.paragraph(self.run("Keywords: ", ("bold",)) + self.inlines(meta.keywords), "Keywords"))
        return "".join(out)

    # ── Package ──────────────────────────────────────────────────────────
    def body(self) -> str:
        content = self.front_matter() + self.blocks(self.doc.blocks)
        if self.cited and not self.bibliography_written:
            content += self.bibliography()
        width, height = self.paper
        cols = f'<w:cols w:num="{self.columns}" w:space="720"/>' if self.columns > 1 else '<w:cols w:space="720"/>'
        section = (
            f'<w:sectPr><w:footnotePr><w:numFmt w:val="decimal"/></w:footnotePr><w:pgSz w:w="{width}" w:h="{height}"/>'
            f'<w:pgMar w:top="{self.margin}" w:right="{self.margin}" w:bottom="{self.margin}" w:left="{self.margin}" w:header="708" w:footer="708" w:gutter="0"/>'
            f"{cols}</w:sectPr>"
        )
        namespaces = " ".join(f'xmlns:{prefix}="{uri}"' for prefix, uri in NS.items())
        return f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document {namespaces}><w:body>{content}{section}</w:body></w:document>'

    def styles(self) -> str:
        size = self.font_size * 2
        line = int(round(self.line * 240))
        font = self.font

        def ppr(**parts: str) -> str:
            """Paragraph properties in the schema's order."""
            order = ("keepNext", "keepLines", "numPr", "pBdr", "shd", "tabs", "spacing", "ind", "contextualSpacing", "jc", "outlineLvl")
            unknown = set(parts) - set(order)
            if unknown:
                raise ValueError(f"Unknown paragraph properties: {unknown}")
            return "".join(parts[name] for name in order if name in parts)

        def para(style_id: str, name: str, pprops: str = "", rpr: str = "", *, based: str = "Normal", next_style: str = "Normal") -> str:
            return (
                f'<w:style w:type="paragraph" w:styleId="{style_id}"><w:name w:val="{name}"/><w:basedOn w:val="{based}"/>'
                f'<w:next w:val="{next_style}"/><w:qFormat/><w:pPr>{pprops}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>'
            )

        no_indent = '<w:ind w:firstLine="0"/>'
        left = '<w:jc w:val="left"/>'
        center = '<w:jc w:val="center"/>'
        mono = '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/>'
        small = f'<w:sz w:val="{size - 2}"/>'
        heading_sizes = {1: 28, 2: 24, 3: 22, 4: 22, 5: 22, 6: 22}
        headings = "".join(
            para(
                f"Heading{level}",
                f"heading {level}",
                ppr(
                    keepNext="<w:keepNext/>",
                    keepLines="<w:keepLines/>",
                    **({"numPr": f'<w:numPr><w:ilvl w:val="{level - 1}"/><w:numId w:val="1"/></w:numPr>'} if self.numbered_headings and level <= 3 else {}),
                    spacing='<w:spacing w:before="240" w:after="120"/>',
                    ind=no_indent,
                    jc=left,
                    outlineLvl=f'<w:outlineLvl w:val="{level - 1}"/>',
                ),
                "<w:b/>" + ("<w:i/>" if level >= 4 else "") + f'<w:sz w:val="{heading_sizes[level]}"/>',
            )
            for level in range(1, 7)
        )
        normal_ppr = ppr(ind='<w:ind w:firstLine="284"/>' if self.indent_paragraphs else no_indent, jc='<w:jc w:val="both"/>')
        after = "0" if self.indent_paragraphs else "120"
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<w:styles xmlns:w="{NS["w"]}">'
            f'<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:eastAsia="{font}" w:cs="{font}"/>'
            f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/><w:lang w:val="en-US"/></w:rPr></w:rPrDefault>'
            f'<w:pPrDefault><w:pPr><w:spacing w:after="{after}" w:line="{line}" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
            f'<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/><w:pPr>{normal_ppr}</w:pPr></w:style>'
            + para("Title", "Title", ppr(spacing='<w:spacing w:before="0" w:after="240"/>', ind=no_indent, jc=center), '<w:sz w:val="36"/>', next_style="Author")
            + para("Author", "Author", ppr(spacing='<w:spacing w:after="60"/>', ind=no_indent, jc=center), "", next_style="Author")
            + para("AbstractHeading", "Abstract Heading", ppr(keepNext="<w:keepNext/>", spacing='<w:spacing w:before="240" w:after="60"/>', ind=no_indent, jc=center), "<w:b/>", next_style="Abstract")
            + para("Abstract", "Abstract", ppr(spacing='<w:spacing w:after="120"/>', ind='<w:ind w:left="567" w:right="567" w:firstLine="0"/>'), small, next_style="Abstract")
            + para("Keywords", "Keywords", ppr(spacing='<w:spacing w:after="240"/>', ind='<w:ind w:left="567" w:right="567" w:firstLine="0"/>'), small)
            + headings
            + para("Caption", "caption", ppr(spacing='<w:spacing w:before="120" w:after="240"/>', ind=no_indent, jc=center), small)
            + para("Figure", "Figure", ppr(keepNext="<w:keepNext/>", spacing='<w:spacing w:before="120" w:after="0"/>', ind=no_indent, jc=center), "")
            + para("Equation", "Equation", ppr(spacing='<w:spacing w:before="120" w:after="120"/>', ind=no_indent), "")
            + para("Quote", "Quote", ppr(ind='<w:ind w:left="567" w:right="567" w:firstLine="0"/>'), "<w:i/>")
            + para("SourceCode", "Source Code", ppr(shd='<w:shd w:val="clear" w:color="auto" w:fill="F3F4F6"/>', spacing='<w:spacing w:after="120" w:line="240" w:lineRule="auto"/>', ind=no_indent, jc=left), mono + '<w:sz w:val="18"/>')
            + para(
                "LaTeXSource",
                "LaTeX Source",
                ppr(
                    pBdr='<w:pBdr><w:left w:val="single" w:sz="12" w:space="6" w:color="14B8A6"/></w:pBdr>',
                    shd='<w:shd w:val="clear" w:color="auto" w:fill="F0FDFA"/>',
                    spacing='<w:spacing w:after="120" w:line="240" w:lineRule="auto"/>',
                    ind=no_indent,
                    jc=left,
                ),
                mono + '<w:sz w:val="18"/>',
            )
            + para("ListParagraph", "List Paragraph", ppr(ind='<w:ind w:left="720" w:firstLine="0"/>', contextualSpacing="<w:contextualSpacing/>"), "")
            + para("TableText", "Table Text", ppr(spacing='<w:spacing w:after="0" w:line="240" w:lineRule="auto"/>', ind=no_indent, jc=left), small)
            + para("Bibliography", "Bibliography", ppr(spacing='<w:spacing w:after="60"/>', ind='<w:ind w:left="567" w:hanging="567"/>', jc=left), small)
            + para("FootnoteText", "footnote text", ppr(spacing='<w:spacing w:after="0" w:line="240" w:lineRule="auto"/>', ind=no_indent, jc=left), '<w:sz w:val="18"/>')
            + '<w:style w:type="character" w:styleId="FootnoteReference"><w:name w:val="footnote reference"/><w:rPr><w:vertAlign w:val="superscript"/></w:rPr></w:style>'
            + '<w:style w:type="character" w:styleId="Hyperlink"><w:name w:val="Hyperlink"/><w:rPr><w:color w:val="1D4ED8"/><w:u w:val="single"/></w:rPr></w:style>'
            + f'<w:style w:type="character" w:styleId="LaTeXInline"><w:name w:val="LaTeX Inline"/><w:rPr>{mono}<w:color w:val="0F766E"/></w:rPr></w:style>'
            + '<w:style w:type="table" w:styleId="AcademicTable"><w:name w:val="Academic Table"/><w:tblPr><w:jc w:val="center"/>'
            '<w:tblBorders><w:top w:val="single" w:sz="12" w:space="0" w:color="auto"/><w:bottom w:val="single" w:sz="12" w:space="0" w:color="auto"/></w:tblBorders>'
            '<w:tblCellMar><w:left w:w="108" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr>'
            '<w:tblStylePr w:type="firstRow"><w:rPr><w:b/></w:rPr><w:tcPr><w:tcBorders><w:bottom w:val="single" w:sz="6" w:space="0" w:color="auto"/></w:tcBorders></w:tcPr></w:tblStylePr></w:style>'
            "</w:styles>"
        )

    def numbering(self) -> str:
        def heading_level(level: int) -> str:
            text = ".".join(f"%{index}" for index in range(1, level + 2))
            return (
                f'<w:lvl w:ilvl="{level}"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:pStyle w:val="Heading{level + 1}"/>'
                f'<w:suff w:val="space"/><w:lvlText w:val="{text}"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="0" w:firstLine="0"/></w:pPr></w:lvl>'
            )

        bullets = ["•", "◦", "▪"]
        bullet_levels = "".join(
            f'<w:lvl w:ilvl="{level}"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="{bullets[level % 3]}"/>'
            f'<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="{720 * (level + 1)}" w:hanging="360"/></w:pPr></w:lvl>'
            for level in range(9)
        )
        formats = ["decimal", "lowerLetter", "lowerRoman"]
        ordered_levels = "".join(
            f'<w:lvl w:ilvl="{level}"><w:start w:val="1"/><w:numFmt w:val="{formats[level % 3]}"/><w:lvlText w:val="%{level + 1}."/>'
            f'<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="{720 * (level + 1)}" w:hanging="360"/></w:pPr></w:lvl>'
            for level in range(9)
        )
        nums = '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
        for index, (abstract, start) in enumerate(self.list_numbers):
            override = f'<w:lvlOverride w:ilvl="0"><w:startOverride w:val="{start}"/></w:lvlOverride>' if abstract == 2 else ""
            nums += f'<w:num w:numId="{index + 2}"><w:abstractNumId w:val="{abstract}"/>{override}</w:num>'
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<w:numbering xmlns:w="{NS["w"]}">'
            f'<w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="multilevel"/>{"".join(heading_level(level) for level in range(3))}</w:abstractNum>'
            f'<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="hybridMultilevel"/>{bullet_levels}</w:abstractNum>'
            f'<w:abstractNum w:abstractNumId="2"><w:multiLevelType w:val="hybridMultilevel"/>{ordered_levels}</w:abstractNum>'
            f"{nums}</w:numbering>"
        )

    def footnotes_part(self) -> str:
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<w:footnotes xmlns:w="{NS["w"]}" xmlns:r="{NS["r"]}" xmlns:m="{NS["m"]}">'
            '<w:footnote w:type="separator" w:id="-1"><w:p><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr><w:r><w:separator/></w:r></w:p></w:footnote>'
            '<w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr><w:r><w:continuationSeparator/></w:r></w:p></w:footnote>'
            f"{''.join(self.footnotes)}</w:footnotes>"
        )

    def settings_part(self) -> str:
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<w:settings xmlns:w="{NS["w"]}" xmlns:m="{NS["m"]}"><w:defaultTabStop w:val="720"/>'
            '<w:characterSpacingControl w:val="doNotCompress"/>'
            '<w:footnotePr><w:footnote w:id="-1"/><w:footnote w:id="0"/></w:footnotePr>'
            '<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat>'
            '<m:mathPr><m:mathFont m:val="Cambria Math"/><m:brkBin m:val="before"/><m:brkBinSub m:val="--"/><m:smallFrac m:val="0"/>'
            '<m:dispDef/><m:lMargin m:val="0"/><m:rMargin m:val="0"/><m:defJc m:val="centerGroup"/><m:wrapIndent m:val="1440"/>'
            '<m:intLim m:val="subSup"/><m:naryLim m:val="undOvr"/></m:mathPr>'
            "</w:settings>"
        )

    def sources_part(self) -> str:
        """Word's source list (References ▸ Manage Sources) for cited entries."""
        sources = []
        for order, key in enumerate(self.cited, start=1):
            entry = self.entries[key]
            people = "".join(
                f"<b:Person><b:Last>{_text(last)}</b:Last>" + (f"<b:First>{_text(first)}</b:First>" if first else "") + "</b:Person>"
                for last, first in entry.authors
                if last != "others"
            )
            fields = [("Tag", key), ("SourceType", word_source_type(entry)), ("Guid", "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, key)).upper() + "}")]
            title = entry.get("title")
            container = entry.get("journal") or entry.get("booktitle")
            for name, value in (
                ("Title", title),
                ("JournalName" if entry.type == "article" else "ConferenceName" if entry.type in {"inproceedings", "conference"} else "BookTitle", container),
                ("Year", entry.get("year")),
                ("Volume", entry.get("volume")),
                ("Issue", entry.get("number")),
                ("Pages", entry.get("pages").replace("--", "-")),
                ("Publisher", entry.get("publisher")),
                ("City", entry.get("address")),
                ("DOI", entry.get("doi")),
                ("URL", entry.get("url")),
            ):
                if value:
                    fields.append((name, value))
            body = "".join(f"<b:{name}>{_text(value)}</b:{name}>" for name, value in fields)
            authors = f"<b:Author><b:Author><b:NameList>{people}</b:NameList></b:Author></b:Author>" if people else ""
            sources.append(f"<b:Source>{body}{authors}<b:RefOrder>{order}</b:RefOrder></b:Source>")
        style = "\\IEEE2006OfficeOnline.xsl" if self.style == "ieee" else "\\APASixthEditionOfficeOnline.xsl"
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<b:Sources SelectedStyle="{style}" xmlns:b="http://schemas.openxmlformats.org/officeDocument/2006/bibliography" '
            f'xmlns="http://schemas.openxmlformats.org/officeDocument/2006/bibliography">{"".join(sources)}</b:Sources>'
        )

    def write(self) -> DocxResult:
        body = self.body()
        if self.missing_keys:
            self.warn(f"Citations without a reference entry were written as “?”: {', '.join(sorted(self.missing_keys))}.")
        if self.unresolved_refs:
            self.warn(f"Cross-references to unknown labels were written as “??”: {', '.join(sorted(self.unresolved_refs))}.")
        if self.raw_blocks:
            self.warn(
                f"{self.raw_blocks} LaTeX block{'s were' if self.raw_blocks != 1 else ' was'} kept as LaTeX source text "
                "(“LaTeX Source” style) because Word cannot show them; importing this file again restores them."
            )
        if self.fallback_equations:
            self.warn(f"{self.fallback_equations} formula{'s' if self.fallback_equations != 1 else ''} stayed as LaTeX text.")
        # Custom XML data parts: Word's bibliography sources, and the
        # paper's own LaTeX preamble. Word keeps both when it saves.
        custom_items: list[tuple[str, str]] = []
        if self.cited:
            custom_items.append((self.sources_part(), BIBLIOGRAPHY_NAMESPACE))
        preamble = (self.doc.preamble or "").strip()
        if preamble:
            custom_items.append(
                (
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                    f'<latexPreamble xmlns="{PREAMBLE_NAMESPACE}">{_text(preamble)}</latexPreamble>',
                    PREAMBLE_NAMESPACE,
                )
            )
        for index in range(1, len(custom_items) + 1):
            self._rel(CUSTOM_XML, f"../customXml/item{index}.xml")

        rels = "".join(
            f'<Relationship Id="{rel.id}" Type="{rel.type}" Target={_attr(rel.target)}' + (' TargetMode="External"' if rel.external else "") + "/>"
            for rel in self.relationships
        )
        content_types = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Default Extension="png" ContentType="image/png"/><Default Extension="jpeg" ContentType="image/jpeg"/>'
            '<Default Extension="gif" ContentType="image/gif"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
            '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
            '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>'
            '<Override PartName="/word/footnotes.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"/>'
            + "".join(
                f'<Override PartName="/customXml/itemProps{index}.xml" ContentType="application/vnd.openxmlformats-officedocument.customXmlProperties+xml"/>'
                for index in range(1, len(custom_items) + 1)
            )
            + '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
            '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
            "</Types>"
        )
        root_rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
            "</Relationships>"
        )
        stamp = self.now.strftime("%Y-%m-%dT%H:%M:%SZ")
        authors = "; ".join(inline_text(line) for line in self.doc.metadata.authors[:1])
        core = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f"<dc:title>{_text(self.doc.title_text())}</dc:title><dc:creator>{_text(authors)}</dc:creator>"
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{stamp}</dcterms:created><dcterms:modified xsi:type="dcterms:W3CDTF">{stamp}</dcterms:modified>'
            "</cp:coreProperties>"
        )
        app = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>Recommendica Desktop</Application></Properties>'
        )
        parts: list[tuple[str, bytes]] = [
            ("[Content_Types].xml", content_types.encode()),
            ("_rels/.rels", root_rels.encode()),
            ("docProps/core.xml", core.encode()),
            ("docProps/app.xml", app.encode()),
            ("word/document.xml", body.encode()),
            ("word/styles.xml", self.styles().encode()),
            ("word/settings.xml", self.settings_part().encode()),
            ("word/numbering.xml", self.numbering().encode()),
            ("word/footnotes.xml", self.footnotes_part().encode()),
            (
                "word/_rels/document.xml.rels",
                (
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                    f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rels}</Relationships>'
                ).encode(),
            ),
        ]
        for index, (xml, schema) in enumerate(custom_items, start=1):
            item_id = "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, f"{self.doc.title_text() or 'paper'}#{schema}")).upper() + "}"
            parts += [
                (f"customXml/item{index}.xml", xml.encode()),
                (
                    f"customXml/itemProps{index}.xml",
                    (
                        '<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n'
                        f'<ds:datastoreItem ds:itemID="{item_id}" xmlns:ds="http://schemas.openxmlformats.org/officeDocument/2006/customXml">'
                        f'<ds:schemaRefs><ds:schemaRef ds:uri="{schema}"/></ds:schemaRefs></ds:datastoreItem>'
                    ).encode(),
                ),
                (
                    f"customXml/_rels/item{index}.xml.rels",
                    (
                        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                        f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/customXmlProps" Target="itemProps{index}.xml"/>'
                        "</Relationships>"
                    ).encode(),
                ),
            ]
        parts += [(f"word/media/{name}", data) for name, data in self.media]

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, data in parts:
                info = zipfile.ZipInfo(name, FIXED_TIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                archive.writestr(info, data)
        return DocxResult(buffer.getvalue(), self.diagnostics)


def write_docx(
    document: Document,
    resolve: AssetResolver,
    *,
    rasterize: Rasterizer | None = None,
    now: datetime | None = None,
) -> DocxResult:
    return DocxWriter(document, resolve, rasterize=rasterize, now=now).write()


def entries_from(document: Document) -> dict[str, Entry]:
    return {entry.key: entry for entry in parse_bibtex(document.bibtex or "")}
