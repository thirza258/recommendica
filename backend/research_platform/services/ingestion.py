"""Document ingestion: validation, text extraction, structure, passages, embedding."""

from __future__ import annotations

import hashlib
import io
import logging
import os
import re
from pathlib import Path

import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from ..models import (
    DocumentPage,
    DocumentPassage,
    Paper,
    PaperVersion,
    ResearchDocument,
)
from . import providers
from .jobs import is_cancelled, update_progress

logger = logging.getLogger(__name__)

_HEADING_RE = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*[.)]?\s*)?"
    r"(abstract|introduction|related work|background|literature review|"
    r"theoretical framework|methodology|methods|materials and methods|"
    r"study design|data|datasets|results|findings|analysis|discussion|"
    r"limitations|future work|conclusion|conclusions|references|bibliography|"
    r"acknowledg(?:e)?ments|appendix)\s*:?\s*$",
    re.I,
)
_DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Z0-9]+", re.I)
_ARXIV_RE = re.compile(r"arXiv:\s*(\d{4}\.\d{4,5}(?:v\d+)?)", re.I)
_YEAR_RE = re.compile(r"\b(19[5-9]\d|20[0-4]\d)\b")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


# ── Extraction ───────────────────────────────────────────────────────────────
def _read_pdf(path):
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - dependency is declared
        raise RuntimeError("PDF extraction requires pypdf") from exc
    reader = PdfReader(path)
    pages = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:
            pages.append("")
    metadata = {}
    try:
        metadata = {
            str(key).lstrip("/").lower(): str(value)
            for key, value in (reader.metadata or {}).items()
            if value
        }
    except Exception:
        metadata = {}
    return pages, metadata


def _read_text_file(path):
    raw = Path(path).read_bytes()
    text = raw.decode("utf-8", errors="replace")
    # Form feed is the conventional page boundary in plain-text exports.
    pages = text.split("\f")
    if len(pages) == 1:
        pages = [text]
    return pages, {}


def extract_pages(document):
    """Return (page_texts, metadata) for an uploaded document."""
    path = document.file.path
    suffix = Path(document.original_filename or document.file.name).suffix.lower()
    if suffix == ".pdf" or document.mime_type == "application/pdf":
        # Bound the work a pathological PDF can cause.
        pages, metadata = _read_pdf(path)
        max_pages = int(getattr(settings, "PLATFORM_MAX_PDF_PAGES", 500))
        return pages[:max_pages], metadata
    if suffix in {".txt", ".md", ".tex", ".bib", ".ris", ".json", ".csv"}:
        return _read_text_file(path)
    # Unknown but allowed text type: try UTF-8.
    return _read_text_file(path)


# ── Structure ────────────────────────────────────────────────────────────────
def detect_structure(page_texts):
    """Heuristic section and reference extraction with character offsets."""
    sections = []
    references = []
    global_offset = 0
    in_references = False
    reference_lines = []
    for page_number, text in enumerate(page_texts, start=1):
        lines = text.splitlines()
        local_offset = 0
        for line in lines:
            stripped = line.strip()
            if _HEADING_RE.match(stripped):
                heading = re.sub(r"^\s*(?:\d+(?:\.\d+)*[.)]?\s*)?", "", stripped).strip(" :")
                section_key = heading.lower()
                sections.append(
                    {
                        "title": heading,
                        "key": section_key,
                        "page": page_number,
                        "char_offset": global_offset + local_offset,
                    }
                )
                if section_key in {"references", "bibliography"}:
                    in_references = True
                elif in_references and section_key not in {"appendix"}:
                    in_references = False
            if in_references and stripped:
                reference_lines.append(stripped)
            local_offset += len(line) + 1
        global_offset += len(text) + 1

    doi_lines = []
    for line in reference_lines:
        dois = [match.rstrip(".,;)").lower() for match in _DOI_RE.findall(line)]
        doi_lines.append({"text": line[:2000], "dois": dois})
    references = doi_lines[: int(getattr(settings, "PLATFORM_MAX_REFERENCES", 500))]

    metadata = _extract_front_matter(page_texts)
    return {
        "sections": sections,
        "references": references,
        "extracted_metadata": metadata,
    }


def _extract_front_matter(page_texts):
    if not page_texts:
        return {}
    first = page_texts[0]
    lines = [line.strip() for line in first.splitlines() if line.strip()]
    title = ""
    for line in lines[:15]:
        if _HEADING_RE.match(line):
            continue
        if 8 <= len(line) <= 250 and not line.lower().startswith(("doi", "arxiv", "http")):
            title = line
            break
    abstract = ""
    match = re.search(
        r"\babstract\b\s*[:.\-]?\s*(.{80,4000}?)(?:\n\s*(?:keywords?|1\.?\s*introduction|introduction)\b)",
        first,
        re.I | re.S,
    )
    if match:
        abstract = re.sub(r"\s+", " ", match.group(1)).strip()
    keywords = []
    keyword_match = re.search(r"\bkeywords?\b\s*[:.\-]?\s*(.+?)(?:\n\n|\n[A-Z0-9])", first, re.I | re.S)
    if keyword_match:
        keywords = [
            token.strip(" .;")
            for token in re.split(r"[,;]", keyword_match.group(1))
            if 2 <= len(token.strip()) <= 60
        ][:12]
    text_sample = "\n".join(page_texts[:2])
    doi_match = _DOI_RE.search(text_sample)
    arxiv_match = _ARXIV_RE.search(text_sample)
    year_match = _YEAR_RE.search(text_sample)
    return {
        "title": title,
        "abstract": abstract,
        "keywords": keywords,
        "doi": doi_match.group(0).rstrip(".,;)").lower() if doi_match else "",
        "arxiv_id": arxiv_match.group(1) if arxiv_match else "",
        "year": int(year_match.group(1)) if year_match else None,
        "first_page_preview": first[:2000],
    }


def _merge_metadata(extracted, pdf_metadata):
    merged = dict(extracted)
    if not merged.get("title") and pdf_metadata.get("title"):
        merged["title"] = pdf_metadata["title"].strip()
    if pdf_metadata.get("author"):
        merged["authors"] = [
            part.strip()
            for part in re.split(r";|,|\band\b", pdf_metadata["author"])
            if part.strip()
        ][:40]
    if not merged.get("year") and pdf_metadata.get("creationdate"):
        year = _YEAR_RE.search(pdf_metadata["creationdate"])
        if year:
            merged["year"] = int(year.group(1))
    return merged


# ── Passages ─────────────────────────────────────────────────────────────────
def build_passages(page_rows):
    """Split pages into overlapping passages that retain exact offsets.

    ``page_rows`` is a list of dicts with page_number, text and char_offset.
    Returns passage dicts ready for bulk creation.
    """
    size = int(getattr(settings, "PLATFORM_PASSAGE_CHARS", 1400))
    overlap = int(getattr(settings, "PLATFORM_PASSAGE_OVERLAP", 180))
    passages = []
    for page in page_rows:
        text = page["text"]
        start = 0
        while start < len(text):
            end = min(len(text), start + size)
            # Prefer a sentence boundary in the final 25% of the window.
            if end < len(text):
                window = text[start:end]
                boundary = max(window.rfind(". "), window.rfind(".\n"), window.rfind("? "), window.rfind("! "))
                if boundary > size * 0.70:
                    end = start + boundary + 1
            chunk = text[start:end].strip()
            if len(chunk) >= 40:
                passages.append(
                    {
                        "page_number": page["page_number"],
                        "text": chunk,
                        "char_start": page["char_offset"] + start,
                        "char_end": page["char_offset"] + end,
                    }
                )
            if end >= len(text):
                break
            start = max(end - overlap, start + 1)
    return passages


def _section_for_offset(sections, offset):
    current = ""
    for section in sections:
        if section["char_offset"] <= offset:
            current = section["title"]
        else:
            break
    return current[:200]


# ── Embeddings ───────────────────────────────────────────────────────────────
def embed_text(text):
    """Return (vector, model, dimensions) using the configured backend.

    ``none`` is a supported, explicit configuration: the library is fully
    searchable lexically and the index metadata records that no vector was
    produced.  It is never faked.
    """
    provider = getattr(settings, "PLATFORM_EMBEDDING_PROVIDER", "none")
    if provider in {"", "none", "disabled"}:
        return None, "", None
    if provider != "ollama":
        raise RuntimeError(f"Unsupported embedding provider: {provider}")
    model = getattr(settings, "PLATFORM_EMBEDDING_MODEL", "embeddinggemma")
    url = getattr(settings, "OLLAMA_EMBEDDING_URL", "http://localhost:11434/api/embeddings")
    response = requests.post(
        url,
        json={"model": model, "prompt": text},
        timeout=float(getattr(settings, "EMBEDDING_TIMEOUT", 60)),
    )
    response.raise_for_status()
    payload = response.json()
    vector = payload.get("embedding") or (payload.get("embeddings") or [None])[0]
    if not vector:
        raise RuntimeError("Embedding backend returned no vector")
    return vector, model, len(vector)


# ── Job handler ──────────────────────────────────────────────────────────────
def run_ingestion_job(job):
    document_id = (job.payload or {}).get("document_id")
    try:
        document = ResearchDocument.objects.get(pk=document_id)
    except ResearchDocument.DoesNotExist:
        return {"error": "Document not found", "document_id": document_id}

    if document.deleted_at:
        return {"cancelled": True, "document_id": str(document.id)}

    warnings = []
    try:
        document.processing_status = ResearchDocument.STATUS_EXTRACTING
        document.processing_error = ""
        document.save(update_fields=["processing_status", "processing_error", "updated_at"])
        update_progress(job.id, 10)

        # Recompute the hash: the stored hash is what deduplication trusts.
        digest = hashlib.sha256()
        with open(document.file.path, "rb") as handle:
            for block in iter(lambda: handle.read(1024 * 256), b""):
                digest.update(block)
        actual_hash = digest.hexdigest()
        if document.file_hash and actual_hash != document.file_hash:
            raise RuntimeError("Stored file hash does not match the uploaded bytes")
        document.file_hash = actual_hash
        document.storage_key = document.file.name
        document.save(update_fields=["file_hash", "storage_key", "updated_at"])

        pages, pdf_metadata = extract_pages(document)
        if not pages:
            raise RuntimeError("No extractable text was found in this document")

        update_progress(job.id, 30)
        if is_cancelled(job.id):
            document.processing_status = ResearchDocument.STATUS_CANCELLED
            document.save(update_fields=["processing_status", "updated_at"])
            return {"cancelled": True}

        structure = detect_structure(pages)
        metadata = _merge_metadata(structure["extracted_metadata"], pdf_metadata)
        structure["extracted_metadata"] = metadata

        # Replace previous pages/passages so a retry is idempotent.
        with transaction.atomic():
            document.pages.all().delete()
            DocumentPage.objects.bulk_create(
                [
                    DocumentPage(
                        document=document,
                        page_number=number,
                        text=text,
                        char_offset=offset,
                    )
                    for number, (text, offset) in enumerate(
                        _pages_with_offsets(pages), start=1
                    )
                ]
            )
            page_rows = [
                {
                    "page_number": page.page_number,
                    "text": page.text,
                    "char_offset": page.char_offset,
                }
                for page in document.pages.all()
            ]
            passages = build_passages(page_rows)
            DocumentPassage.objects.bulk_create(
                [
                    DocumentPassage(
                        document=document,
                        page_number=passage["page_number"],
                        section=_section_for_offset(
                            structure["sections"], passage["char_start"]
                        ),
                        text=passage["text"],
                        char_start=passage["char_start"],
                        char_end=passage["char_end"],
                        embedding_model="",
                        index_version=getattr(
                            settings, "PLATFORM_EMBEDDING_INDEX_VERSION", "v1"
                        ),
                    )
                    for passage in passages
                ]
            )
        document.page_count = len(pages)
        document.structure = structure
        document.processing_status = ResearchDocument.STATUS_EMBEDDING
        document.save(
            update_fields=["page_count", "structure", "processing_status", "updated_at"]
        )
        update_progress(job.id, 55)

        # Resolve authoritative metadata.  A provider failure leaves a
        # searchable local document with partial metadata; it never fails
        # ingestion.
        paper = _attach_paper(document, metadata, warnings)

        # Optional embeddings.  Failure degrades to lexical indexing and is
        # recorded, rather than silently claiming vectors exist.
        passages_qs = list(document.passages.all())
        embedded = 0
        if getattr(settings, "PLATFORM_EMBEDDING_PROVIDER", "none") not in {
            "",
            "none",
            "disabled",
        }:
            for index, passage in enumerate(passages_qs):
                if is_cancelled(job.id):
                    document.processing_status = ResearchDocument.STATUS_CANCELLED
                    document.save(update_fields=["processing_status", "updated_at"])
                    return {"cancelled": True}
                try:
                    vector, model, dimensions = embed_text(passage.text)
                except Exception as exc:
                    warnings.append(f"Embedding stopped at passage {index + 1}: {exc}")
                    break
                passage.embedding = vector
                passage.embedding_model = model
                passage.embedding_dimensions = dimensions
                passage.save(
                    update_fields=["embedding", "embedding_model", "embedding_dimensions"]
                )
                embedded += 1
                if index % 10 == 0:
                    update_progress(job.id, 55 + int(35 * (index + 1) / max(1, len(passages_qs))))
        else:
            warnings.append(
                "Vector embeddings are disabled (PLATFORM_EMBEDDING_PROVIDER=none); "
                "passages remain searchable lexically."
            )

        document.processing_status = ResearchDocument.STATUS_COMPLETED
        document.metadata_status = "verified" if metadata.get("doi") else "partial"
        document.processing_error = ""
        document.save(
            update_fields=[
                "processing_status",
                "metadata_status",
                "processing_error",
                "updated_at",
            ]
        )
        update_progress(job.id, 99)
        return {
            "document_id": str(document.id),
            "paper_id": str(paper.id) if paper else None,
            "page_count": document.page_count,
            "passage_count": len(passages_qs),
            "embedded_passages": embedded,
            "warnings": warnings,
        }
    except Exception as exc:
        logger.exception("Ingestion failed for document %s", document_id)
        document.processing_status = ResearchDocument.STATUS_FAILED
        document.processing_error = f"{type(exc).__name__}: {exc}"
        document.save(
            update_fields=["processing_status", "processing_error", "updated_at"]
        )
        raise


def _pages_with_offsets(pages):
    offset = 0
    for text in pages:
        yield text, offset
        offset += len(text) + 1


def _attach_paper(document, metadata, warnings):
    title = (metadata.get("title") or "").strip()
    if not title:
        stem = Path(document.original_filename or "document").stem
        title = stem.replace("_", " ").replace("-", " ").strip() or "Untitled document"
    item = {
        "provider": "upload",
        "provider_id": str(document.id),
        "title": title[:500],
        "abstract": metadata.get("abstract") or "",
        "publication_year": metadata.get("year"),
        "authors": [
            {"name": name, "affiliations": []}
            for name in (metadata.get("authors") or [])
        ],
        "doi": metadata.get("doi") or "",
        "arxiv_id": metadata.get("arxiv_id") or "",
        "url": "",
        "venue": "",
        "publication_type": "document",
        "keywords": metadata.get("keywords") or [],
        "raw": {"source": "upload", "filename": document.original_filename},
    }
    # Try to enrich from Crossref when a DOI was detected.
    if metadata.get("doi"):
        try:
            resolved = providers.resolve_doi(metadata["doi"])
            # Provider metadata is authoritative for bibliographic fields;
            # extracted text remains the source for passages.
            item.update(
                {
                    key: resolved.get(key) or item.get(key)
                    for key in (
                        "title",
                        "abstract",
                        "publication_year",
                        "authors",
                        "doi",
                        "arxiv_id",
                        "url",
                        "venue",
                        "publication_type",
                        "keywords",
                    )
                }
            )
            item["provider"] = resolved.get("provider") or "crossref"
            item["provider_id"] = resolved.get("provider_id") or metadata["doi"]
            item["raw"] = resolved.get("raw") or item["raw"]
        except Exception as exc:
            warnings.append(f"DOI metadata resolution failed: {exc}")

    papers = providers.upsert_papers([item])
    if not papers:
        return None
    paper = papers[0]
    document.paper = paper
    version = paper.versions.first()
    if version is None:
        version = PaperVersion.objects.create(
            paper=paper,
            version_type=PaperVersion.VERSION_PREPRINT,
            metadata={"source": "upload"},
        )
    document.version = version
    document.save(update_fields=["paper", "version", "updated_at"])
    return paper


def retry_document(document):
    """Reset a failed document and re-run ingestion."""
    from ..models import Job
    from .jobs import create_job, dispatch

    document.processing_status = ResearchDocument.STATUS_QUEUED
    document.processing_error = ""
    document.save(update_fields=["processing_status", "processing_error", "updated_at"])
    job, _ = create_job(
        user=document.uploaded_by,
        project_id=document.project_id,
        job_type=Job.TYPE_INGEST_DOCUMENT,
        payload={"document_id": str(document.id)},
    )
    dispatch(job)
    return job