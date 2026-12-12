"""Export job handlers for manuscripts and libraries."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from django.conf import settings

from ..models import Job, LibraryItem, Manuscript, ResearchDocument
from . import manuscripts as manuscript_service
from .permissions import ROLE_RANK, project_role


def _export_dir():
    path = Path(settings.MEDIA_ROOT) / "exports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def run_export_job(job):
    payload = job.payload or {}
    kind = payload.get("kind")
    if kind == "manuscript":
        manuscript = Manuscript.objects.filter(pk=payload.get("id")).first()
        if not manuscript:
            raise ValueError("Manuscript not found")
        role = project_role(job.user, manuscript.project)
        if role is None or ROLE_RANK.get(role, 0) < ROLE_RANK["viewer"]:
            raise PermissionError("You cannot export this manuscript.")
        data, content_type, extension = manuscript_service.export_manuscript(
            manuscript, payload.get("format", "pdf")
        )
        filename = f"{manuscript.title[:80].replace(' ', '_')}.{extension}"
    elif kind == "library":
        # Library exports only ever contain the requesting user's own items.
        items = LibraryItem.objects.filter(user=job.user).select_related("paper")
        if payload.get("format") == "json":
            data = json.dumps(
                [
                    {
                        "title": item.paper.canonical_title,
                        "doi": item.paper.doi,
                        "year": item.paper.publication_year,
                        "venue": item.paper.venue,
                        "abstract": item.paper.abstract,
                        "project_id": str(item.project_id) if item.project_id else None,
                    }
                    for item in items
                ],
                indent=2,
                ensure_ascii=False,
            ).encode("utf-8")
            content_type, extension = "application/json", "json"
        elif payload.get("format") == "csv":
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(["title", "doi", "year", "venue", "project_id"])
            for item in items:
                writer.writerow(
                    [
                        item.paper.canonical_title,
                        item.paper.doi,
                        item.paper.publication_year,
                        item.paper.venue,
                        item.project_id,
                    ]
                )
            data = buffer.getvalue().encode("utf-8")
            content_type, extension = "text/csv", "csv"
        else:
            from .providers import upsert_papers  # noqa: F401 - keep import local

            entries = []
            for item in items:
                paper = item.paper
                entries.append(
                    "@article{"
                    + (paper.doi or str(paper.id)).replace("/", "_").replace(".", "_")
                    + ",\n"
                    + f"  title = {{{paper.canonical_title}}},\n"
                    + f"  year = {{{paper.publication_year or ''}}},\n"
                    + f"  doi = {{{paper.doi}}},\n"
                    + f"  journal = {{{paper.venue}}},\n"
                    + "}"
                )
            data = "\n\n".join(entries).encode("utf-8")
            content_type, extension = "application/x-bibtex", "bib"
        filename = f"library_export.{extension}"
    else:
        raise ValueError(f"Unknown export kind: {kind}")

    destination = _export_dir() / f"{job.id}.{extension}"
    destination.write_bytes(data)
    return {
        "path": str(Path("exports") / f"{job.id}.{extension}"),
        "filename": filename,
        "content_type": content_type,
        "bytes": len(data),
        "export_kind": kind,
    }


def export_path_from_result(result):
    relative = (result or {}).get("path")
    if not relative:
        return None
    path = Path(settings.MEDIA_ROOT) / relative
    # Resolve and ensure the path stays inside MEDIA_ROOT.
    try:
        resolved = path.resolve()
        root = Path(settings.MEDIA_ROOT).resolve()
        if root not in resolved.parents and resolved != root:
            return None
        return resolved if resolved.exists() else None
    except OSError:
        return None