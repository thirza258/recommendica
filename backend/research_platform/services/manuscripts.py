"""Manuscript versioning, validation and export.

Autosave updates the current version in place; an explicit checkpoint (or the
first save) appends an immutable version.  A stale client edit is rejected with
the current version number instead of overwriting newer work.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from datetime import datetime, timezone
from xml.sax.saxutils import escape as xml_escape

from django.db import transaction

from ..models import Citation, Manuscript, ManuscriptClaim, ManuscriptVersion

REQUIRED_SECTIONS = {
    "introduction": [r"\bintroduction\b"],
    "methods": [r"\bmethods?\b", r"\bmethodology\b", r"\bmaterials and methods\b"],
    "results": [r"\bresults?\b", r"\bfindings\b"],
    "discussion": [r"\bdiscussion\b"],
    "conclusion": [r"\bconclusions?\b"],
    "references": [r"\breferences\b", r"\bbibliography\b"],
}
_SECTION_RE = re.compile(
    r"^\s*(?:#+\s*)?(?:\d+(?:\.\d+)*[.)]?\s*)?"
    r"(abstract|introduction|related work|background|methods?|methodology|"
    r"materials and methods|results?|findings|discussion|conclusions?|"
    r"limitations|future work|references|bibliography|acknowledg(?:e)?ments|appendix)\s*:?\s*$",
    re.I | re.M,
)
_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$", re.I)


class ManuscriptVersionConflict(Exception):
    def __init__(self, current_version, current_version_id):
        super().__init__("The manuscript changed since this edit started.")
        self.current_version = current_version
        self.current_version_id = str(current_version_id) if current_version_id else None


def tip_text(editor_content):
    """Flatten TipTap/ProseMirror JSON into plain text."""
    parts = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "text" and node.get("text"):
                parts.append(node["text"])
            for child in node.get("content", []) or []:
                walk(child)
            if node.get("type") in {"paragraph", "heading", "listItem", "blockquote"}:
                parts.append("\n")
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(editor_content)
    text = "".join(parts)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def content_hash(editor_content=None, latex_content="", plain_text=""):
    payload = json.dumps(
        {
            "editor": editor_content or {},
            "latex": latex_content or "",
            "plain": plain_text or "",
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def save_version(manuscript, user, *, editor_content=None, latex_content=None,
                 plain_text=None, base_version=None, checkpoint_name="",
                 title=None, abstract=None, keywords=None, authors=None):
    with transaction.atomic():
        locked = Manuscript.objects.select_for_update().get(pk=manuscript.pk)
        current = locked.current_version
        current_number = current.version_number if current else 0
        if base_version is not None and int(base_version) != current_number:
            raise ManuscriptVersionConflict(
                current_number, current.id if current else None
            )
        editor_content = editor_content if editor_content is not None else (
            current.editor_content if current else {}
        )
        latex_content = latex_content if latex_content is not None else (
            current.latex_content if current else ""
        )
        if plain_text is None:
            plain_text = tip_text(editor_content) if editor_content else (
                current.plain_text if current else ""
            )
        digest = content_hash(editor_content, latex_content, plain_text)

        if current and current.content_hash == digest and not checkpoint_name:
            version = current
            created = False
        elif current and not checkpoint_name and base_version == current_number:
            # Autosave: replace the current draft rather than appending a row.
            current.editor_content = editor_content
            current.latex_content = latex_content
            current.plain_text = plain_text
            current.content_hash = digest
            current.save(
                update_fields=[
                    "editor_content", "latex_content", "plain_text", "content_hash",
                    "updated_at",
                ]
            )
            version = current
            created = False
        else:
            version = ManuscriptVersion.objects.create(
                manuscript=locked,
                version_number=current_number + 1,
                editor_content=editor_content,
                latex_content=latex_content,
                plain_text=plain_text,
                content_hash=digest,
                checkpoint_name=checkpoint_name,
                created_by=user if getattr(user, "is_authenticated", False) else None,
            )
            created = True
        if title is not None:
            locked.title = title
            locked.save(update_fields=["title", "updated_at"])
        if abstract is not None:
            locked.abstract = abstract
            locked.save(update_fields=["abstract", "updated_at"])
        if keywords is not None:
            locked.keywords = keywords
            locked.save(update_fields=["keywords", "updated_at"])
        if authors is not None:
            locked.authors = authors
            locked.save(update_fields=["authors", "updated_at"])
        if locked.current_version_id != version.id:
            locked.current_version = version
            locked.save(update_fields=["current_version", "updated_at"])
        else:
            locked.save(update_fields=["updated_at"])
    return version, created


def _headings(text):
    found = []
    for match in _SECTION_RE.finditer(text or ""):
        heading = re.sub(r"^#+\s*", "", match.group(1)).strip().lower()
        found.append((match.start(), heading))
    return found


def validate_manuscript(manuscript):
    version = manuscript.current_version
    text = version.plain_text if version else ""
    latex = version.latex_content if version else ""
    checks = []
    errors = []
    warnings = []

    def check(check_id, label, status, detail):
        checks.append({"id": check_id, "label": label, "status": status, "detail": detail})
        if status == "fail":
            errors.append(detail)
        elif status == "warn":
            warnings.append(detail)

    check("title", "Manuscript title", "pass" if manuscript.title.strip() else "fail",
          "Title is present." if manuscript.title.strip() else "Manuscript title is missing.")
    abstract_words = len(manuscript.abstract.split()) if manuscript.abstract else 0
    check(
        "abstract",
        "Abstract",
        "pass" if 100 <= abstract_words <= 350 else "warn" if abstract_words else "fail",
        f"Abstract has {abstract_words} words."
        + ("" if 100 <= abstract_words <= 350 else " Typical limits are 150–300 words."),
    )
    check(
        "keywords",
        "Keywords",
        "pass" if 3 <= len(manuscript.keywords or []) <= 10 else "warn",
        f"{len(manuscript.keywords or [])} keyword(s) defined.",
    )
    body_words = len(text.split())
    if manuscript.word_limit:
        check(
            "word_limit",
            "Word limit",
            "pass" if body_words <= manuscript.word_limit else "fail",
            f"{body_words} words against a limit of {manuscript.word_limit}.",
        )
    else:
        check("word_limit", "Word count", "pass", f"{body_words} words.")

    headings = {heading for _, heading in _headings(text)}
    for section, patterns in REQUIRED_SECTIONS.items():
        present = any(heading in headings for heading in patterns) or (
            section == "references" and manuscript.citations.exists()
        )
        check(
            f"section_{section}",
            f"Section: {section}",
            "pass" if present else "warn",
            f"{section.title()} heading {'found' if present else 'not found'}.",
        )

    citations = list(manuscript.citations.select_related("paper"))
    keys = {citation.citation_key for citation in citations}
    cited_keys = set()
    for match in re.finditer(r"\\cite[a-zA-Z]*\{([^}]+)\}", latex or ""):
        cited_keys.update(key.strip() for key in match.group(1).split(","))
    for match in re.finditer(r"\[([A-Za-z][A-Za-z0-9_:\-.]*(?:\s*,\s*[A-Za-z0-9_:\-.]+)*)\]", text):
        cited_keys.update(key.strip() for key in match.group(1).split(","))
    missing = sorted(cited_keys - keys)
    if missing:
        check("citation_missing", "Citations resolve", "fail",
              f"Cited keys with no bibliography entry: {', '.join(missing[:10])}")
    else:
        check("citation_missing", "Citations resolve", "pass",
              f"{len(keys)} bibliography entr{'y' if len(keys) == 1 else 'ies'}; no dangling keys.")
    uncited = sorted(keys - cited_keys) if cited_keys else []
    if uncited:
        check("citation_uncited", "Uncited references", "warn",
              f"{len(uncited)} bibliography entr{'y is' if len(uncited) == 1 else 'ies are'} not cited in the text.")
    invalid_dois = [
        citation.citation_key for citation in citations
        if (citation.metadata or {}).get("doi")
        and not _DOI_RE.match((citation.metadata or {}).get("doi", ""))
    ]
    if invalid_dois:
        check("citation_doi", "DOI identifiers", "fail",
              f"Invalid DOI format: {', '.join(invalid_dois[:10])}")
    else:
        check("citation_doi", "DOI identifiers", "pass", "No malformed DOI identifiers.")

    duplicate_keys = [
        key for key, count in
        {key: sum(1 for c in citations if c.citation_key == key) for key in keys}.items()
        if count > 1
    ]
    if duplicate_keys:
        check("citation_duplicate", "Duplicate references", "warn",
              f"Duplicate citation keys: {', '.join(duplicate_keys[:10])}")

    figures = [int(value) for value in re.findall(r"\b(?:Figure|Fig\.)\s*(\d+)", text)]
    tables = [int(value) for value in re.findall(r"\bTable\s*(\d+)", text)]
    for label, numbers in (("figure", figures), ("table", tables)):
        if numbers:
            expected = set(range(1, max(numbers) + 1))
            missing_numbers = sorted(expected - set(numbers))
            check(
                f"{label}_numbering",
                f"{label.title()} numbering",
                "warn" if missing_numbers else "pass",
                f"{label.title()} numbering has gaps: {missing_numbers}" if missing_numbers
                else f"{len(set(numbers))} {label}(s) numbered consistently.",
            )

    labels = set(re.findall(r"\\label\{([^}]+)\}", latex or ""))
    refs = set(re.findall(r"\\(?:ref|eqref|autoref)\{([^}]+)\}", latex or ""))
    unresolved = sorted(refs - labels) if refs else []
    if unresolved:
        check("cross_refs", "Cross-references", "fail",
              f"Unresolved LaTeX references: {', '.join(unresolved[:10])}")
    else:
        check("cross_refs", "Cross-references", "pass", "No unresolved LaTeX references.")

    claims = list(manuscript.claims.all())
    counts = {
        status: sum(1 for claim in claims if claim.status == status)
        for status in (
            ManuscriptClaim.STATUS_SUPPORTED,
            ManuscriptClaim.STATUS_PARTIALLY_SUPPORTED,
            ManuscriptClaim.STATUS_CONTRADICTED,
            ManuscriptClaim.STATUS_UNSUPPORTED,
            ManuscriptClaim.STATUS_NOT_REVIEWED,
        )
    }
    if claims:
        check(
            "evidence_coverage",
            "Evidence coverage",
            "warn" if counts[ManuscriptClaim.STATUS_UNSUPPORTED] or counts[ManuscriptClaim.STATUS_NOT_REVIEWED] else "pass",
            f"{counts[ManuscriptClaim.STATUS_SUPPORTED]} supported, "
            f"{counts[ManuscriptClaim.STATUS_PARTIALLY_SUPPORTED]} partial, "
            f"{counts[ManuscriptClaim.STATUS_CONTRADICTED]} contradicted, "
            f"{counts[ManuscriptClaim.STATUS_UNSUPPORTED]} unsupported, "
            f"{counts[ManuscriptClaim.STATUS_NOT_REVIEWED]} not reviewed.",
        )
        contradictions = [
            claim for claim in claims
            if claim.status == ManuscriptClaim.STATUS_CONTRADICTED
        ]
        if contradictions:
            check("contradicted_claims", "Contradictory evidence", "warn",
                  f"{len(contradictions)} claim(s) have contradictory evidence attached.")
    else:
        check("evidence_coverage", "Evidence coverage", "warn",
              "No manuscript claims have been linked to evidence yet.")

    return {
        "manuscript_id": str(manuscript.id),
        "version_id": str(version.id) if version else None,
        "version_number": version.version_number if version else 0,
        "status": "ready" if not errors else "needs_attention",
        "errors": errors,
        "warnings": warnings,
        "checks": checks,
        "counts": {
            "words": body_words,
            "abstract_words": abstract_words,
            "citations": len(citations),
            "claims": len(claims),
            **counts,
        },
        "disclaimer": "These are editorial checks, not a guarantee of scientific correctness "
        "or journal acceptance.",
    }


# ── Export ───────────────────────────────────────────────────────────────────
def _bibtex_for(citation):
    if citation.bibtex:
        return citation.bibtex
    metadata = citation.metadata or {}
    title = metadata.get("title") or (citation.paper.canonical_title if citation.paper else "")
    authors = metadata.get("authors") or ""
    year = metadata.get("year") or (citation.paper.publication_year if citation.paper else "")
    doi = metadata.get("doi") or (citation.paper.doi if citation.paper else "")
    journal = metadata.get("journal") or (citation.paper.journal if citation.paper else "")
    entry_type = "article" if journal else "misc"
    fields = [
        f"  title = {{{title}}},",
        f"  author = {{{authors}}},",
        f"  year = {{{year}}},",
    ]
    if journal:
        fields.append(f"  journal = {{{journal}}},")
    if doi:
        fields.append(f"  doi = {{{doi}}},")
    return f"@{entry_type}{{{citation.citation_key},\n" + "\n".join(fields) + "\n}"


def bibliography(manuscript):
    return "\n\n".join(_bibtex_for(citation) for citation in manuscript.citations.all())


def _markdown(manuscript):
    version = manuscript.current_version
    text = version.plain_text if version else ""
    parts = [f"# {manuscript.title}"]
    if manuscript.authors:
        parts.append(", ".join(
            author.get("name", str(author)) if isinstance(author, dict) else str(author)
            for author in manuscript.authors
        ))
    if manuscript.abstract:
        parts.extend(["## Abstract", manuscript.abstract])
    if manuscript.keywords:
        parts.append(f"**Keywords:** {', '.join(str(k) for k in manuscript.keywords)}")
    parts.append(text)
    if manuscript.citations.exists():
        parts.extend(["## References", bibliography(manuscript)])
    return "\n\n".join(part for part in parts if part)


def _latex(manuscript):
    version = manuscript.current_version
    if version and version.latex_content.strip():
        body = version.latex_content
    else:
        text = version.plain_text if version else ""
        paragraphs = "\n\n".join(
            paragraph
            for paragraph in re.split(r"\n\s*\n", text)
            if paragraph.strip()
        )
        body = (
            "\\documentclass{article}\n"
            "\\usepackage{hyperref}\n"
            f"\\title{{{_latex_escape(manuscript.title)}}}\n"
            "\\begin{document}\n\\maketitle\n"
            + (f"\\begin{{abstract}}{_latex_escape(manuscript.abstract)}\\end{{abstract}}\n" if manuscript.abstract else "")
            + _latex_escape(paragraphs)
            + "\n\\bibliographystyle{plain}\n\\bibliography{references}\n"
            "\\end{document}\n"
        )
    return body


def _latex_escape(value):
    return (
        (value or "")
        .replace("\\", "\\textbackslash{}")
        .replace("&", "\\&")
        .replace("%", "\\%")
        .replace("$", "\\$")
        .replace("#", "\\#")
        .replace("_", "\\_")
        .replace("{", "\\{")
        .replace("}", "\\}")
        .replace("~", "\\textasciitilde{}")
        .replace("^", "\\textasciicircum{}")
    )


def _html(manuscript):
    text = manuscript.current_version.plain_text if manuscript.current_version else ""
    paragraphs = []
    for block in re.split(r"\n\s*\n", text):
        if not block.strip():
            continue
        if _SECTION_RE.match(block.strip()):
            paragraphs.append(f"<h2>{xml_escape(block.strip())}</h2>")
        else:
            paragraphs.append(f"<p>{xml_escape(block.strip())}</p>")
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{xml_escape(manuscript.title)}</title>"
        "<style>body{font-family:Georgia,serif;max-width:800px;margin:40px auto;"
        "line-height:1.6;color:#1f2328}h1{font-size:1.9rem}h2{margin-top:1.6rem}</style>"
        "</head><body>"
        f"<h1>{xml_escape(manuscript.title)}</h1>"
        + (f"<h2>Abstract</h2><p>{xml_escape(manuscript.abstract)}</p>" if manuscript.abstract else "")
        + "".join(paragraphs)
        + (f"<h2>References</h2><pre>{xml_escape(bibliography(manuscript))}</pre>" if manuscript.citations.exists() else "")
        + "</body></html>"
    )


def _docx(manuscript):
    """Minimal but valid OOXML .docx with the manuscript's paragraphs."""
    text = manuscript.current_version.plain_text if manuscript.current_version else ""
    paragraphs = [manuscript.title, manuscript.abstract, text]
    body = []
    for block in paragraphs:
        for line in (block or "").splitlines() or [""]:
            body.append(
                "<w:p><w:r><w:t xml:space=\"preserve\">"
                f"{xml_escape(line)}</w:t></w:r></w:p>"
            )
    document = (
        "<?xml version='1.0' encoding='UTF-8' standalone='yes'?>"
        "<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'>"
        "<w:body>" + "".join(body) + "<w:sectPr/></w:body></w:document>"
    )
    content_types = (
        "<?xml version='1.0' encoding='UTF-8' standalone='yes'?>"
        "<Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'>"
        "<Default Extension='rels' ContentType='application/vnd.openxmlformats-package.relationships+xml'/>"
        "<Default Extension='xml' ContentType='application/xml'/>"
        "<Override PartName='/word/document.xml' "
        "ContentType='application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml'/>"
        "</Types>"
    )
    rels = (
        "<?xml version='1.0' encoding='UTF-8' standalone='yes'?>"
        "<Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'>"
        "<Relationship Id='rId1' Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument' "
        "Target='word/document.xml'/></Relationships>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", rels)
        archive.writestr("word/document.xml", document)
    return buffer.getvalue()


def _simple_pdf(title, text):
    """A dependency-free text PDF.

    It is intentionally plain: the academic PDF pipeline (LaTeX) remains the
    high-fidelity route; this export exists so no format is a dead end.
    """
    def sanitize(value):
        return (
            value.encode("latin-1", "replace").decode("latin-1")
            .replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        )

    lines = [title, ""]
    for raw in text.splitlines():
        if not raw.strip():
            lines.append("")
            continue
        while len(raw) > 95:
            split = raw.rfind(" ", 0, 95)
            if split <= 0:
                split = 95
            lines.append(raw[:split])
            raw = raw[split:].lstrip()
        lines.append(raw)
    pages = [lines[index : index + 48] for index in range(0, len(lines), 48)] or [[""]]
    objects = []
    font_id = 3
    page_ids = []
    content_ids = []
    next_id = 4
    for page_lines in pages:
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_ids.append(page_id)
        content_ids.append(content_id)
        stream_lines = ["BT", "/F1 11 Tf", "50 760 Td", "14 TL"]
        for line in page_lines:
            stream_lines.append(f"({sanitize(line)}) Tj")
            stream_lines.append("T*")
        stream_lines.append("ET")
        stream = "\n".join(stream_lines)
        objects.append((content_id, f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream"))
        objects.append(
            (
                page_id,
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>",
            )
        )
    objects.insert(0, (font_id, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"))
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects.insert(0, (2, f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>"))
    objects.insert(0, (1, "<< /Type /Catalog /Pages 2 0 R >>"))
    objects.sort(key=lambda item: item[0])
    output = io.BytesIO()
    output.write(b"%PDF-1.4\n")
    offsets = {}
    for object_id, body in objects:
        offsets[object_id] = output.tell()
        output.write(f"{object_id} 0 obj\n{body}\nendobj\n".encode("latin-1"))
    xref_start = output.tell()
    max_id = max(object_id for object_id, _ in objects)
    output.write(f"xref\n0 {max_id + 1}\n".encode())
    output.write(b"0000000000 65535 f \n")
    for object_id in range(1, max_id + 1):
        offset = offsets.get(object_id, 0)
        output.write(f"{offset:010d} 00000 n \n".encode())
    output.write(
        f"trailer\n<< /Size {max_id + 1} /Root 1 0 R >>\nstartxref\n{xref_start}\n%%EOF\n".encode()
    )
    return output.getvalue()


def export_manuscript(manuscript, fmt):
    fmt = (fmt or "").lower()
    if fmt in {"latex", "tex"}:
        return _latex(manuscript).encode("utf-8"), "application/x-tex", "tex"
    if fmt in {"bibtex", "bib"}:
        return bibliography(manuscript).encode("utf-8"), "application/x-bibtex", "bib"
    if fmt in {"markdown", "md"}:
        return _markdown(manuscript).encode("utf-8"), "text/markdown", "md"
    if fmt == "html":
        return _html(manuscript).encode("utf-8"), "text/html", "html"
    if fmt == "docx":
        return _docx(manuscript), (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ), "docx"
    if fmt == "pdf":
        version = manuscript.current_version
        text = _markdown(manuscript) if version else manuscript.title
        return _simple_pdf(manuscript.title, text), "application/pdf", "pdf"
    if fmt == "zip":
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("main.tex", _latex(manuscript))
            archive.writestr("references.bib", bibliography(manuscript))
            archive.writestr(
                "manuscript.json",
                json.dumps(
                    {
                        "title": manuscript.title,
                        "abstract": manuscript.abstract,
                        "keywords": manuscript.keywords,
                        "authors": manuscript.authors,
                        "version": manuscript.current_version.version_number
                        if manuscript.current_version else 0,
                        "exported_at": datetime.now(timezone.utc).isoformat(),
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
            )
            archive.writestr(
                "README.txt",
                "Submission package generated by Recommendica. Compile main.tex with "
                "pdflatex/bibtex. Verify the target venue's current requirements before submitting.",
            )
        return buffer.getvalue(), "application/zip", "zip"
    raise ValueError(
        "Unsupported export format. Choose latex, bibtex, markdown, html, docx, pdf or zip."
    )