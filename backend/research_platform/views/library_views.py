"""Personal research library: imports, uploads, documents, annotations, exports."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re

from django.conf import settings
from django.db.models import Q, Sum
from django.http import FileResponse
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from ..models import (
    Annotation,
    Collection,
    DocumentPage,
    DocumentPassage,
    Job,
    LibraryItem,
    Paper,
    ProjectMembership,
    ResearchDocument,
)
from ..serializers import (
    AnnotationSerializer,
    CollectionSerializer,
    DocumentPageSerializer,
    DocumentPassageSerializer,
    LibraryItemSerializer,
    PaperSerializer,
    ResearchDocumentSerializer,
)
from ..services import providers
from ..services.evidence import overlap_score, tokenize
from ..services.ingestion import retry_document
from ..services.jobs import create_job, dispatch, request_cancel
from ..services.permissions import get_project_for_role, record_activity
from .common import AuthenticatedView, accessible_project_ids, error, paginated, serializer_error


# ── Import parsing ───────────────────────────────────────────────────────────
def _split_authors(value):
    if isinstance(value, list):
        return [item for item in value if item]
    if not value:
        return []
    authors = re.split(r"\s+and\s+|;", str(value))
    cleaned = []
    for author in authors:
        author = author.strip()
        if not author:
            continue
        if "," in author:
            last, first = [part.strip() for part in author.split(",", 1)]
            author = f"{first} {last}".strip()
        cleaned.append({"name": author, "affiliations": []})
    return cleaned


def parse_bibtex(text):
    entries = []
    position = 0
    while True:
        start = text.find("@", position)
        if start == -1:
            break
        match = re.match(r"@(\w+)\s*\{", text[start:])
        if not match:
            position = start + 1
            continue
        body_start = start + match.end()
        depth = 1
        index = body_start
        while index < len(text) and depth:
            if text[index] == "{":
                depth += 1
            elif text[index] == "}":
                depth -= 1
            index += 1
        body = text[body_start : index - 1]
        key, _, fields_text = body.partition(",")
        fields = {}
        for field_match in re.finditer(
            r"(\w+)\s*=\s*(\{(?:[^{}]|\{[^{}]*\})*\}|\"[^\"]*\"|[^,\n]+)",
            fields_text,
        ):
            name = field_match.group(1).lower()
            value = field_match.group(2).strip()
            if value.startswith("{") and value.endswith("}"):
                value = value[1:-1]
            elif value.startswith('"') and value.endswith('"'):
                value = value[1:-1]
            fields[name] = re.sub(r"[{}]", "", value).strip()
        entries.append(fields)
        position = index
    return entries


def parse_ris(text):
    entries = []
    current = {}
    last_tag = None
    for line in text.splitlines():
        if line.startswith("ER  -"):
            if current:
                entries.append(current)
            current = {}
            last_tag = None
            continue
        match = re.match(r"^([A-Z][A-Z0-9])\s{2}-\s?(.*)$", line)
        if match:
            tag, value = match.group(1), match.group(2).strip()
            last_tag = tag
            current.setdefault(tag, []).append(value)
        elif last_tag and line.strip():
            current[last_tag][-1] += " " + line.strip()
    if current:
        entries.append(current)
    return entries


def _item_from_fields(title, authors, year, doi, venue, abstract, keywords,
                      url="", provider="import"):
    return {
        "provider": provider,
        "provider_id": (doi or title)[:300],
        "title": title,
        "abstract": abstract or "",
        "publication_year": year,
        "authors": authors,
        "doi": (doi or "").lower().replace("https://doi.org/", ""),
        "url": url,
        "venue": venue or "",
        "publication_type": "",
        "keywords": keywords or [],
        "raw": {"source": provider},
    }


def items_from_bibtex(text):
    items = []
    for fields in parse_bibtex(text):
        title = fields.get("title", "")
        if not title:
            continue
        year = fields.get("year") or fields.get("date")
        match = re.search(r"(19|20)\d{2}", str(year or ""))
        items.append(
            _item_from_fields(
                title=title,
                authors=_split_authors(fields.get("author")),
                year=int(match.group(0)) if match else None,
                doi=fields.get("doi", ""),
                venue=fields.get("journal") or fields.get("booktitle") or "",
                abstract=fields.get("abstract", ""),
                keywords=[k.strip() for k in re.split(r"[,;]", fields.get("keywords", "")) if k.strip()],
                url=fields.get("url", ""),
                provider="bibtex",
            )
        )
    return items


def items_from_ris(text):
    items = []
    for record in parse_ris(text):
        titles = record.get("TI") or record.get("T1") or []
        title = titles[0] if titles else ""
        if not title:
            continue
        year_values = record.get("PY") or record.get("Y1") or []
        year_match = re.search(r"(19|20)\d{2}", " ".join(year_values))
        authors = record.get("AU") or record.get("A1") or []
        items.append(
            _item_from_fields(
                title=title,
                authors=_split_authors([{"name": name} for name in authors]),
                year=int(year_match.group(0)) if year_match else None,
                doi=(record.get("DO") or [""])[0],
                venue=(record.get("JO") or record.get("T2") or [""])[0],
                abstract=(record.get("AB") or [""])[0],
                keywords=(record.get("KW") or []),
                url=(record.get("UR") or [""])[0],
                provider="ris",
            )
        )
    return items


def items_from_csl(data):
    records = data if isinstance(data, list) else data.get("items", [])
    items = []
    for record in records or []:
        title = record.get("title", "")
        if not title:
            continue
        authors = []
        for author in record.get("author", []) or []:
            name = " ".join(
                part for part in [author.get("given"), author.get("family")] if part
            ).strip()
            if name:
                authors.append({"name": name, "affiliations": []})
        issued = (record.get("issued") or {}).get("date-parts") or [[None]]
        year = issued[0][0] if issued and issued[0] else None
        items.append(
            _item_from_fields(
                title=title,
                authors=authors,
                year=year,
                doi=record.get("DOI", ""),
                venue=record.get("container-title", ""),
                abstract=record.get("abstract", ""),
                keywords=record.get("keyword", "").split(",") if record.get("keyword") else [],
                url=record.get("URL", ""),
                provider="csl_json",
            )
        )
    return items


def _import_items(request, items, project):
    if project is not None:
        get_project_for_role(request.user, project.id, ProjectMembership.ROLE_EDITOR)
    papers = providers.upsert_papers(items)
    seen = set()
    created = []
    for paper in papers:
        if paper.id in seen:
            continue
        seen.add(paper.id)
        item, was_created = LibraryItem.objects.get_or_create(
            user=request.user, project=project, paper=paper
        )
        created.append(
            {
                "library_item_id": str(item.id),
                "paper_id": str(paper.id),
                "title": paper.canonical_title,
                "doi": paper.doi,
                "was_new": was_created,
            }
        )
    return {
        "imported": created,
        "count": len(created),
        "duplicates_consolidated": len(items) - len(created),
    }


def _project_from(request):
    project_id = request.data.get("project_id") or request.query_params.get("project_id")
    if not project_id:
        return None
    return get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)


class LibraryListCreateView(AuthenticatedView):
    def get(self, request):
        queryset = LibraryItem.objects.filter(user=request.user).select_related(
            "paper", "document", "project", "collection"
        )
        project_id = request.query_params.get("project_id")
        if project_id:
            get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
            queryset = queryset.filter(project_id=project_id)
        collection_id = request.query_params.get("collection_id")
        if collection_id:
            queryset = queryset.filter(collection_id=collection_id)
        if request.query_params.get("q"):
            term = request.query_params["q"]
            queryset = queryset.filter(
                Q(paper__canonical_title__icontains=term)
                | Q(paper__abstract__icontains=term)
                | Q(paper__doi__icontains=term)
            )
        return paginated(request, queryset, LibraryItemSerializer)

    def post(self, request):
        paper_id = request.data.get("paper_id")
        if not paper_id:
            return error("paper_id is required. Use an import endpoint for identifiers.")
        paper = Paper.objects.filter(pk=paper_id).first()
        if paper is None:
            return error("Paper not found.", status.HTTP_404_NOT_FOUND)
        project = _project_from(request)
        if project is not None:
            get_project_for_role(request.user, project.id, ProjectMembership.ROLE_EDITOR)
        collection = None
        if request.data.get("collection_id"):
            collection = Collection.objects.filter(
                pk=request.data["collection_id"], owner=request.user
            ).first()
        item, created = LibraryItem.objects.get_or_create(
            user=request.user, project=project, paper=paper,
            defaults={"collection": collection},
        )
        return Response(
            LibraryItemSerializer(item).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class LibraryImportView(AuthenticatedView):
    """Metadata import: DOI, BibTeX, RIS, CSL JSON or CSV."""

    def post(self, request):
        project = _project_from(request)
        fmt = (request.data.get("format") or "").lower()
        if request.data.get("doi") or fmt == "doi":
            identifier = (request.data.get("doi") or request.data.get("identifier") or "").strip()
            if not identifier:
                return error("A DOI is required.")
            try:
                item = providers.fetch_paper(identifier)
            except providers.ProviderError as exc:
                return Response(
                    {"error": str(exc), "code": "provider_error"},
                    status=status.HTTP_502_BAD_GATEWAY,
                )
            return Response(_import_items(request, [item], project),
                            status=status.HTTP_201_CREATED)
        if fmt in {"bibtex", "bib"}:
            text = request.data.get("content") or ""
            if len(text) > 5_000_000:
                return error("BibTeX payload is too large.")
            return Response(_import_items(request, items_from_bibtex(text), project),
                            status=status.HTTP_201_CREATED)
        if fmt == "ris":
            text = request.data.get("content") or ""
            return Response(_import_items(request, items_from_ris(text), project),
                            status=status.HTTP_201_CREATED)
        if fmt in {"csl", "csl_json", "json"}:
            data = request.data.get("content") or request.data.get("items")
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except json.JSONDecodeError:
                    return error("Invalid CSL JSON.")
            return Response(_import_items(request, items_from_csl(data or []), project),
                            status=status.HTTP_201_CREATED)
        return error("Unsupported import format. Use doi, bibtex, ris, csl_json or csv.")


class LibraryImportFileView(AuthenticatedView):
    parser_classes = [MultiPartParser, FormParser]
    throttle_scope = "platform-upload"

    def post(self, request):
        upload = request.FILES.get("file")
        if not upload:
            return error("No file was uploaded.")
        project = _project_from(request)
        if project is None:
            return error("project_id is required for metadata file import.")
        get_project_for_role(request.user, project.id, ProjectMembership.ROLE_EDITOR)
        filename = os.path.basename(upload.name or "import")
        extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        raw = upload.read()
        if len(raw) > 5_000_000:
            return error("Metadata file is too large.")
        text = raw.decode("utf-8", errors="replace")
        if extension in {"bib", "bibtex"}:
            items = items_from_bibtex(text)
        elif extension == "ris":
            items = items_from_ris(text)
        elif extension == "json":
            try:
                items = items_from_csl(json.loads(text))
            except json.JSONDecodeError:
                return error("Invalid JSON import file.")
        elif extension == "csv":
            reader = csv.DictReader(io.StringIO(text))
            items = []
            for row in reader:
                title = row.get("title") or row.get("Title")
                if not title:
                    continue
                items.append(
                    _item_from_fields(
                        title=title,
                        authors=_split_authors(row.get("authors") or row.get("Authors")),
                        year=int(row["year"]) if (row.get("year") or "").isdigit() else None,
                        doi=row.get("doi") or "",
                        venue=row.get("venue") or row.get("journal") or "",
                        abstract=row.get("abstract") or "",
                        keywords=[k.strip() for k in re.split(r"[,;]", row.get("keywords") or "") if k.strip()],
                        provider="csv",
                    )
                )
        else:
            return error("Unsupported metadata file type.")
        return Response(_import_items(request, items, project), status=status.HTTP_201_CREATED)


# ── Documents ────────────────────────────────────────────────────────────────
def _document_for_user(user, document_id, minimum=ProjectMembership.ROLE_VIEWER):
    document = ResearchDocument.objects.filter(
        pk=document_id, deleted_at__isnull=True
    ).select_related("paper", "project").first()
    if document is None:
        return None
    if document.project_id:
        get_project_for_role(user, document.project_id, minimum)
    elif document.uploaded_by_id != user.id and not user.is_staff:
        return None
    return document


# The type a stored document is served as, by extension. Never the type the
# uploader's browser claimed: that is attacker-controlled, and served back as
# Content-Type it could make the site render an upload as HTML.
DOCUMENT_MIME_TYPES = {
    "pdf": "application/pdf",
    "txt": "text/plain",
    "md": "text/markdown",
    "tex": "application/x-tex",
    "bib": "application/x-bibtex",
    "ris": "application/x-research-info-systems",
    "json": "application/json",
    "csv": "text/csv",
}


def document_mime_type(filename):
    extension = filename.rsplit(".", 1)[-1].lower() if "." in (filename or "") else ""
    return DOCUMENT_MIME_TYPES.get(extension, "application/octet-stream")


class DocumentListCreateView(AuthenticatedView):
    parser_classes = [MultiPartParser, FormParser]
    throttle_scope = "platform-upload"

    def get(self, request):
        project_id = request.query_params.get("project_id")
        if project_id:
            project = get_project_for_role(
                request.user, project_id, ProjectMembership.ROLE_VIEWER
            )
            queryset = project.documents.filter(deleted_at__isnull=True)
        else:
            queryset = ResearchDocument.objects.filter(
                deleted_at__isnull=True,
            ).filter(
                Q(project_id__in=accessible_project_ids(request.user))
                | Q(project__isnull=True, uploaded_by=request.user)
            )
        if request.query_params.get("status"):
            queryset = queryset.filter(processing_status=request.query_params["status"])
        return paginated(
            request, queryset.select_related("paper", "project"), ResearchDocumentSerializer
        )

    def post(self, request):
        upload = request.FILES.get("file")
        if not upload:
            return error("No file was uploaded.")
        project_id = request.data.get("project_id")
        if not project_id:
            return error("project_id is required.")
        project = get_project_for_role(
            request.user, project_id, ProjectMembership.ROLE_EDITOR
        )
        filename = os.path.basename(upload.name or "document.pdf")
        extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if extension not in settings.PLATFORM_ALLOWED_DOCUMENT_EXTENSIONS:
            return error(
                f"Unsupported file type '.{extension}'. Allowed: "
                + ", ".join(sorted(settings.PLATFORM_ALLOWED_DOCUMENT_EXTENSIONS))
            )
        if upload.size > settings.PLATFORM_MAX_DOCUMENT_BYTES:
            return error("File exceeds the maximum document size.")
        quota = int(getattr(settings, "PLATFORM_STORAGE_QUOTA_BYTES", 0) or 0)
        if quota:
            used = (
                ResearchDocument.objects.filter(
                    uploaded_by=request.user, deleted_at__isnull=True
                ).aggregate(total=Sum("file_size"))["total"]
                or 0
            )
            if used + upload.size > quota:
                return Response(
                    {
                        "error": "This upload would exceed your private storage quota.",
                        "code": "storage_quota_exceeded",
                        "used_bytes": used,
                        "quota_bytes": quota,
                    },
                    status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                )
        digest = hashlib.sha256()
        for chunk in upload.chunks():
            digest.update(chunk)
        file_hash = digest.hexdigest()
        upload.seek(0)
        if extension == "pdf":
            signature = upload.read(5)
            upload.seek(0)
            if signature[:4] != b"%PDF":
                return error("The uploaded file is not a valid PDF.")
        duplicate = ResearchDocument.objects.filter(
            uploaded_by=request.user, file_hash=file_hash, deleted_at__isnull=True
        ).first()
        if duplicate and not request.data.get("force"):
            return Response(
                {
                    "duplicate": True,
                    "document": ResearchDocumentSerializer(duplicate).data,
                    "message": "This exact file is already in your library. "
                    "Send force=true to upload it again.",
                },
                status=status.HTTP_409_CONFLICT,
            )
        document = ResearchDocument.objects.create(
            project=project,
            uploaded_by=request.user,
            file=upload,
            original_filename=filename[:300],
            file_hash=file_hash,
            mime_type=document_mime_type(filename),
            file_size=upload.size,
            processing_status=ResearchDocument.STATUS_QUEUED,
        )
        job, _ = create_job(
            user=request.user,
            project_id=project.id,
            job_type=Job.TYPE_INGEST_DOCUMENT,
            payload={"document_id": str(document.id)},
        )
        dispatch(job)
        record_activity(project, request.user, "document.imported", "document", document.id,
                        {"filename": filename})
        return Response(
            {
                "document": ResearchDocumentSerializer(document).data,
                "job_id": str(job.id),
                "job_status": job.status,
            },
            status=status.HTTP_201_CREATED,
        )


class DocumentDetailView(AuthenticatedView):
    def get(self, request, document_id):
        document = _document_for_user(request.user, document_id)
        if document is None:
            return error("Document not found.", status.HTTP_404_NOT_FOUND)
        return Response(ResearchDocumentSerializer(document).data)

    def delete(self, request, document_id):
        document = _document_for_user(
            request.user, document_id, ProjectMembership.ROLE_EDITOR
        )
        if document is None:
            return error("Document not found.", status.HTTP_404_NOT_FOUND)
        from django.utils import timezone

        document.deleted_at = timezone.now()
        document.processing_status = ResearchDocument.STATUS_CANCELLED
        document.save(update_fields=["deleted_at", "processing_status", "updated_at"])
        for job in Job.objects.filter(
            job_type=Job.TYPE_INGEST_DOCUMENT,
            payload__document_id=str(document.id),
            status__in=[Job.STATUS_QUEUED, Job.STATUS_RUNNING],
        ):
            request_cancel(job.id)
        # Remove extracted text and private annotations with the document.
        document.pages.all().delete()
        document.annotations.all().delete()
        try:
            document.file.delete(save=False)
        except Exception:
            pass
        if document.project_id:
            record_activity(document.project, request.user, "document.deleted",
                            "document", document.id)
        return Response({"message": "Document deleted."}, status=status.HTTP_204_NO_CONTENT)


class DocumentRetryView(AuthenticatedView):
    def post(self, request, document_id):
        document = _document_for_user(
            request.user, document_id, ProjectMembership.ROLE_EDITOR
        )
        if document is None:
            return error("Document not found.", status.HTTP_404_NOT_FOUND)
        job = retry_document(document)
        return Response(
            {"job_id": str(job.id), "status": document.processing_status},
            status=status.HTTP_202_ACCEPTED,
        )


class DocumentCancelView(AuthenticatedView):
    def post(self, request, document_id):
        document = _document_for_user(
            request.user, document_id, ProjectMembership.ROLE_EDITOR
        )
        if document is None:
            return error("Document not found.", status.HTTP_404_NOT_FOUND)
        jobs = Job.objects.filter(
            user=request.user,
            job_type=Job.TYPE_INGEST_DOCUMENT,
            payload__document_id=str(document.id),
            status__in=[Job.STATUS_QUEUED, Job.STATUS_RUNNING],
        )
        cancelled = sum(request_cancel(job.id) for job in jobs)
        document.processing_status = ResearchDocument.STATUS_CANCELLED
        document.save(update_fields=["processing_status", "updated_at"])
        return Response({"cancelled_jobs": cancelled})


class DocumentDownloadView(AuthenticatedView):
    def get(self, request, document_id):
        document = _document_for_user(request.user, document_id)
        if document is None:
            return error("Document not found.", status.HTTP_404_NOT_FOUND)
        try:
            handle = open(document.file.path, "rb")
        except (FileNotFoundError, ValueError):
            return error("Document file is unavailable.", status.HTTP_410_GONE)
        # The type comes from the extension, not the stored mime_type: rows
        # written before the allowlist hold whatever the uploader claimed.
        response = FileResponse(
            handle,
            as_attachment=True,
            filename=document.original_filename or "document.pdf",
            content_type=document_mime_type(document.original_filename),
        )
        response["X-Content-Type-Options"] = "nosniff"
        return response


class DocumentPagesView(AuthenticatedView):
    def get(self, request, document_id):
        document = _document_for_user(request.user, document_id)
        if document is None:
            return error("Document not found.", status.HTTP_404_NOT_FOUND)
        return paginated(
            request, document.pages.all(), DocumentPageSerializer, page_size=50
        )


class DocumentPassagesView(AuthenticatedView):
    def get(self, request, document_id):
        document = _document_for_user(request.user, document_id)
        if document is None:
            return error("Document not found.", status.HTTP_404_NOT_FOUND)
        queryset = document.passages.all()
        if request.query_params.get("q"):
            terms = tokenize(request.query_params["q"])
            passages = [
                passage for passage in queryset
                if overlap_score(terms, passage.text) > 0
            ]
            return Response(
                {
                    "results": DocumentPassageSerializer(passages[:100], many=True).data,
                    "query": request.query_params["q"],
                }
            )
        return paginated(request, queryset, DocumentPassageSerializer, page_size=100)


class DocumentAnnotationsView(AuthenticatedView):
    def get(self, request, document_id):
        document = _document_for_user(request.user, document_id)
        if document is None:
            return error("Document not found.", status.HTTP_404_NOT_FOUND)
        queryset = document.annotations.filter(user=request.user)
        return paginated(request, queryset, AnnotationSerializer)

    def post(self, request, document_id):
        document = _document_for_user(request.user, document_id)
        if document is None:
            return error("Document not found.", status.HTTP_404_NOT_FOUND)
        serializer = AnnotationSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        annotation = serializer.save(user=request.user, document=document)
        return Response(AnnotationSerializer(annotation).data, status=status.HTTP_201_CREATED)


class AnnotationDetailView(AuthenticatedView):
    def patch(self, request, annotation_id):
        annotation = Annotation.objects.filter(
            pk=annotation_id, user=request.user
        ).first()
        if annotation is None:
            return error("Annotation not found.", status.HTTP_404_NOT_FOUND)
        serializer = AnnotationSerializer(annotation, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error(serializer)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, annotation_id):
        deleted, _ = Annotation.objects.filter(
            pk=annotation_id, user=request.user
        ).delete()
        if not deleted:
            return error("Annotation not found.", status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ── Collections and search ───────────────────────────────────────────────────
class CollectionListCreateView(AuthenticatedView):
    def get(self, request):
        queryset = Collection.objects.filter(owner=request.user)
        if request.query_params.get("project_id"):
            get_project_for_role(
                request.user, request.query_params["project_id"], ProjectMembership.ROLE_VIEWER
            )
            queryset = queryset.filter(project_id=request.query_params["project_id"])
        return paginated(request, queryset, CollectionSerializer)

    def post(self, request):
        project = _project_from(request)
        if project is not None:
            get_project_for_role(
                request.user, project.id, ProjectMembership.ROLE_EDITOR
            )
        serializer = CollectionSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        collection = serializer.save(owner=request.user, project=project)
        return Response(CollectionSerializer(collection).data, status=status.HTTP_201_CREATED)


class CollectionDetailView(AuthenticatedView):
    def patch(self, request, collection_id):
        collection = Collection.objects.filter(
            pk=collection_id, owner=request.user
        ).first()
        if collection is None:
            return error("Collection not found.", status.HTTP_404_NOT_FOUND)
        serializer = CollectionSerializer(collection, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error(serializer)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, collection_id):
        deleted, _ = Collection.objects.filter(
            pk=collection_id, owner=request.user
        ).delete()
        if not deleted:
            return error("Collection not found.", status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)


class LibrarySearchView(AuthenticatedView):
    def get(self, request):
        query = (request.query_params.get("q") or "").strip()
        if not query:
            return error("q is required.")
        terms = tokenize(query)
        project_id = request.query_params.get("project_id")
        if project_id:
            project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
            documents = ResearchDocument.objects.filter(
                project=project, deleted_at__isnull=True
            )
        else:
            documents = ResearchDocument.objects.filter(
                deleted_at__isnull=True
            ).filter(
                Q(project_id__in=accessible_project_ids(request.user))
                | Q(project__isnull=True, uploaded_by=request.user)
            )
        passages = DocumentPassage.objects.filter(
            document__in=documents
        ).select_related("document", "document__paper")[:8000]
        scored = []
        for passage in passages:
            score = overlap_score(terms, passage.text)
            if score <= 0:
                continue
            scored.append((score, passage))
        scored.sort(key=lambda pair: -pair[0])
        return Response(
            {
                "query": query,
                "results": [
                    {
                        **DocumentPassageSerializer(passage).data,
                        "score": round(score, 4),
                        "document_id": str(passage.document_id),
                        "document_title": passage.document.original_filename,
                        "paper_id": str(passage.document.paper_id)
                        if passage.document.paper_id else None,
                        "paper_title": passage.document.paper.canonical_title
                        if passage.document.paper else "",
                    }
                    for score, passage in scored[:50]
                ],
            }
        )


class LibraryExportView(AuthenticatedView):
    def post(self, request):
        fmt = request.data.get("format", "bibtex")
        job, _ = create_job(
            user=request.user,
            project_id=None,
            job_type=Job.TYPE_EXPORT,
            payload={"kind": "library", "format": fmt},
        )
        dispatch(job)
        return Response(
            {"job_id": str(job.id), "status": job.status},
            status=status.HTTP_202_ACCEPTED,
        )

class LibraryImportDOIView(AuthenticatedView):
    """POST /library/import/doi/"""

    def post(self, request):
        identifier = (request.data.get("doi") or request.data.get("identifier") or "").strip()
        if not identifier:
            return error("A DOI is required.")
        project = _project_from(request)
        try:
            item = providers.fetch_paper(identifier)
        except providers.ProviderError as exc:
            return Response(
                {"error": str(exc), "code": "provider_error"},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(_import_items(request, [item], project), status=status.HTTP_201_CREATED)


class LibraryImportBibTeXView(AuthenticatedView):
    """POST /library/import/bibtex/"""

    def post(self, request):
        content = request.data.get("content") or request.data.get("bibtex") or ""
        project = _project_from(request)
        return Response(
            _import_items(request, items_from_bibtex(content), project),
            status=status.HTTP_201_CREATED,
        )
