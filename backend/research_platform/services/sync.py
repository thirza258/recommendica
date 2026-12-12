"""Idempotent desktop/web synchronization.

Changes are envelopes keyed by a client id.  A stale edit is reported as a
conflict with the server's current version; it is never applied silently over
newer work.  Pulling changes never deletes a local file by itself: deletions
are explicit operations the desktop must confirm.
"""

from __future__ import annotations

from datetime import datetime

from django.db import transaction
from django.utils.dateparse import parse_datetime

from ..models import (
    Annotation,
    Course,
    CourseProgress,
    LibraryItem,
    Manuscript,
    ProjectMembership,
    ResearchDocument,
    ResearchNote,
    SyncChange,
    SyncDevice,
)
from . import manuscripts as manuscript_service
from .permissions import get_project_for_role

SUPPORTED_ENTITIES = {
    "note",
    "annotation",
    "manuscript",
    "reading_progress",
    "course_progress",
}


class SyncPermissionError(PermissionError):
    pass


def _server_version(user, entity_type, entity_id):
    if entity_type == "manuscript":
        manuscript = Manuscript.objects.filter(pk=entity_id).first()
        if manuscript and manuscript.current_version:
            return manuscript.current_version.version_number
        return 0
    return SyncChange.objects.filter(
        user=user, entity_type=entity_type, entity_id=str(entity_id),
        status=SyncChange.STATUS_APPLIED,
    ).count()


def _snapshot(entity_type, entity_id):
    if entity_type == "manuscript":
        manuscript = Manuscript.objects.filter(pk=entity_id).first()
        if manuscript and manuscript.current_version:
            return {
                "title": manuscript.title,
                "version_number": manuscript.current_version.version_number,
                "plain_text": manuscript.current_version.plain_text,
                "latex_content": manuscript.current_version.latex_content,
                "editor_content": manuscript.current_version.editor_content,
            }
    if entity_type == "note":
        note = ResearchNote.objects.filter(pk=entity_id).first()
        if note:
            return {"title": note.title, "content": note.content, "tags": note.tags}
    return {}


def _require_project(user, project_id, minimum=ProjectMembership.ROLE_EDITOR):
    if not project_id:
        raise SyncPermissionError("A project is required for this change.")
    return get_project_for_role(user, project_id, minimum)


def apply_change(user, *, device=None, project_id=None, entity_type, entity_id,
                 operation, payload=None, client_change_id, base_version=None,
                 client_updated_at=None):
    if entity_type not in SUPPORTED_ENTITIES:
        raise ValueError(f"Unsupported sync entity: {entity_type}")
    if not client_change_id:
        raise ValueError("client_change_id is required for idempotency.")
    existing = SyncChange.objects.filter(
        user=user, client_change_id=client_change_id
    ).first()
    if existing:
        return existing, False

    project = _require_project(
        user,
        project_id,
        ProjectMembership.ROLE_VIEWER
        if entity_type == "reading_progress"
        else ProjectMembership.ROLE_EDITOR,
    )
    current_version = _server_version(user, entity_type, entity_id)
    conflict = None
    if base_version is not None and int(base_version) != current_version:
        conflict = {
            "reason": "stale_base_version",
            "expected_base_version": int(base_version),
            "server_version": current_version,
            "server_snapshot": _snapshot(entity_type, entity_id),
            "message": "The server has newer work for this item. Resolve the conflict "
            "explicitly; nothing was overwritten.",
        }

    status = SyncChange.STATUS_APPLIED
    server_version = current_version
    if conflict:
        status = SyncChange.STATUS_CONFLICT
    else:
        try:
            with transaction.atomic():
                server_version = _apply_entity(
                    user, project, entity_type, entity_id, operation, payload or {}
                )
        except Exception as exc:
            status = SyncChange.STATUS_REJECTED
            conflict = {"reason": "apply_failed", "message": str(exc)}

    change = SyncChange.objects.create(
        user=user,
        device=device,
        project=project,
        client_change_id=client_change_id[:120],
        entity_type=entity_type,
        entity_id=str(entity_id),
        operation=operation[:20],
        payload=payload or {},
        base_version=base_version,
        server_version=int(server_version or 0),
        client_updated_at=parse_datetime(client_updated_at)
        if isinstance(client_updated_at, str)
        else client_updated_at,
        status=status,
        conflict=conflict or {},
    )
    return change, True


def _apply_entity(user, project, entity_type, entity_id, operation, payload):
    if entity_type == "note":
        if operation == "delete":
            ResearchNote.objects.filter(
                pk=entity_id, project=project, author=user
            ).update(deleted_at=__import__("django.utils.timezone", fromlist=["now"]).now())
            return SyncChange.objects.filter(
                user=user, entity_type=entity_type, entity_id=str(entity_id)
            ).count() + 1
        note = ResearchNote.objects.filter(pk=entity_id).first()
        if note is not None:
            if note.author_id != user.id or note.project_id != project.id:
                raise SyncPermissionError("This note does not belong to you in this project.")
        else:
            note = ResearchNote.objects.create(
                pk=entity_id, project=project, author=user, title="Untitled note"
            )
        note.title = payload.get("title", note.title)[:240]
        note.content = payload.get("content", note.content)
        note.tags = payload.get("tags", note.tags)
        note.save(update_fields=["title", "content", "tags", "updated_at"])
        return SyncChange.objects.filter(
            user=user, entity_type=entity_type, entity_id=str(entity_id)
        ).count() + 1

    if entity_type == "annotation":
        document = ResearchDocument.objects.filter(
            pk=payload.get("document_id"), project=project, deleted_at__isnull=True
        ).first()
        if not document:
            raise SyncPermissionError("Document not found in this project.")
        annotation = Annotation.objects.filter(pk=entity_id).first()
        if annotation is not None and annotation.user_id != user.id:
            raise SyncPermissionError("Annotations belong to their author.")
        if annotation is None:
            annotation = Annotation(pk=entity_id, user=user, document=document)
        annotation.document = document
        annotation.page_number = payload.get("page_number")
        annotation.selected_text = payload.get("selected_text", "")
        annotation.position_data = payload.get("position_data", {})
        annotation.annotation_type = payload.get("annotation_type", "highlight")
        annotation.color = payload.get("color", "")
        annotation.content = payload.get("content", "")
        annotation.tags = payload.get("tags", [])
        annotation.save()
        return SyncChange.objects.filter(
            user=user, entity_type=entity_type, entity_id=str(entity_id)
        ).count() + 1

    if entity_type == "manuscript":
        manuscript = Manuscript.objects.filter(pk=entity_id, project=project).first()
        if not manuscript:
            raise SyncPermissionError("Manuscript not found in this project.")
        try:
            version, _ = manuscript_service.save_version(
                manuscript,
                user,
                editor_content=payload.get("editor_content"),
                latex_content=payload.get("latex_content"),
                plain_text=payload.get("plain_text"),
                base_version=payload.get("base_version"),
                checkpoint_name=payload.get("checkpoint_name", ""),
                title=payload.get("title"),
                abstract=payload.get("abstract"),
            )
        except manuscript_service.ManuscriptVersionConflict as exc:
            raise SyncPermissionError(str(exc)) from exc
        return version.version_number

    if entity_type == "reading_progress":
        item = LibraryItem.objects.filter(
            pk=entity_id, user=user, project=project
        ).first()
        if not item:
            raise SyncPermissionError("Library item not found.")
        item.reading_progress = float(payload.get("reading_progress", item.reading_progress))
        item.save(update_fields=["reading_progress"])
        return SyncChange.objects.filter(
            user=user, entity_type=entity_type, entity_id=str(entity_id)
        ).count() + 1

    if entity_type == "course_progress":
        course_ref = payload.get("course_id") or payload.get("course_slug")
        course = Course.objects.filter(stable_slug=course_ref).first()
        if course is None:
            course = Course.objects.filter(pk=course_ref).first()
        if course is None:
            raise ValueError("Course not found for synchronized progress.")
        progress, _ = CourseProgress.objects.get_or_create(user=user, course=course)
        completed = set(progress.completed_lessons or [])
        completed.update(payload.get("completed_lessons") or [])
        progress.completed_lessons = sorted(completed)
        bookmarks = set(progress.bookmarked_lessons or [])
        bookmarks.update(payload.get("bookmarked_lessons") or [])
        progress.bookmarked_lessons = sorted(bookmarks)
        progress.save(
            update_fields=["completed_lessons", "bookmarked_lessons", "updated_at"]
        )
        return SyncChange.objects.filter(
            user=user, entity_type=entity_type, entity_id=str(entity_id)
        ).count() + 1

    raise ValueError(f"Unsupported entity: {entity_type}")


def get_or_create_device(user, device_id, name="", platform=""):
    device, _ = SyncDevice.objects.get_or_create(
        user=user, device_id=device_id[:120],
        defaults={"name": name[:160], "platform": platform[:60]},
    )
    from django.utils import timezone

    device.last_seen_at = timezone.now()
    device.save(update_fields=["last_seen_at"])
    return device


def pull_changes(user, *, project_id=None, since=None):
    queryset = SyncChange.objects.filter(user=user)
    if project_id:
        queryset = queryset.filter(project_id=project_id)
    if since:
        parsed = parse_datetime(since) if isinstance(since, str) else since
        if parsed:
            queryset = queryset.filter(updated_at__gt=parsed)
    changes = queryset.order_by("created_at")[:1000]
    return {
        "changes": [
            {
                "client_change_id": change.client_change_id,
                "entity_type": change.entity_type,
                "entity_id": change.entity_id,
                "operation": change.operation,
                "status": change.status,
                "server_version": change.server_version,
                "payload": change.payload,
                "conflict": change.conflict,
                "created_at": change.created_at.isoformat(),
            }
            for change in changes
        ],
        "server_time": datetime.utcnow().isoformat() + "Z",
        "deletion_policy": "Deletions are explicit operations; a synchronizing client must "
        "never remove local files without user confirmation.",
    }


def push_changes(user, *, device_id="", project_id=None, changes=None):
    device = get_or_create_device(user, device_id or "unknown") if device_id else None
    results = []
    for payload in changes or []:
        try:
            change, created = apply_change(
                user,
                device=device,
                project_id=project_id,
                entity_type=payload.get("entity_type"),
                entity_id=payload.get("entity_id"),
                operation=payload.get("operation", "upsert"),
                payload=payload.get("payload") or {},
                client_change_id=payload.get("client_change_id"),
                base_version=payload.get("base_version", (payload.get("payload") or {}).get("base_version")),
                client_updated_at=payload.get("client_updated_at"),
            )
            results.append(
                {
                    "client_change_id": change.client_change_id,
                    "status": change.status,
                    "server_version": change.server_version,
                    "conflict": change.conflict,
                }
            )
        except Exception as exc:
            results.append(
                {
                    "client_change_id": payload.get("client_change_id"),
                    "status": "rejected",
                    "error": str(exc),
                }
            )
    return {"results": results, "applied": sum(1 for r in results if r["status"] == "applied")}


def run_sync_job(job):
    from ..models import Job

    job = Job.objects.get(pk=job.id)
    changes = (job.payload or {}).get("changes") or []
    return push_changes(
        job.user,
        device_id=(job.payload or {}).get("device_id", ""),
        project_id=job.project_id,
        changes=changes,
    )