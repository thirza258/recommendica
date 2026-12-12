"""Account lifecycle helpers: verification, reset, export and deletion."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from ..models import (
    Annotation,
    EmailVerificationToken,
    PasswordResetToken,
    ProjectMembership,
    ResearchProfile,
    ResearchProject,
    UserPreference,
)

User = get_user_model()


def _hash(raw):
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def ensure_profile(user):
    profile, _ = ResearchProfile.objects.get_or_create(user=user)
    UserPreference.objects.get_or_create(user=user)
    return profile


def issue_email_verification(user):
    profile = ensure_profile(user)
    raw = secrets.token_urlsafe(32)
    EmailVerificationToken.objects.create(
        user=user,
        token_hash=_hash(raw),
        expires_at=timezone.now() + timedelta(hours=48),
    )
    link = f"{settings.PLATFORM_FRONTEND_URL}/#/verify-email?token={raw}"
    send_mail(
        subject="Verify your Recommendica email",
        message=(
            "Confirm your email address to finish setting up your research workspace.\n\n"
            f"{link}\n\nThis link expires in 48 hours. If you did not register, ignore this email."
        ),
        from_email=settings.PLATFORM_EMAIL_FROM,
        recipient_list=[user.email],
        fail_silently=True,
    )
    return raw


def issue_password_reset(user):
    raw = secrets.token_urlsafe(32)
    # Invalidate older unused tokens so only the newest link works.
    PasswordResetToken.objects.filter(user=user, used_at__isnull=True).update(
        used_at=timezone.now()
    )
    PasswordResetToken.objects.create(
        user=user,
        token_hash=_hash(raw),
        expires_at=timezone.now() + timedelta(hours=2),
    )
    link = f"{settings.PLATFORM_FRONTEND_URL}/#/reset-password?token={raw}"
    send_mail(
        subject="Reset your Recommendica password",
        message=(
            "Use this link to choose a new password (valid for two hours):\n\n"
            f"{link}\n\nIf you did not request this, no action is needed."
        ),
        from_email=settings.PLATFORM_EMAIL_FROM,
        recipient_list=[user.email],
        fail_silently=True,
    )
    return raw


def consume_token(model, raw, user=None):
    token = model.objects.filter(
        token_hash=_hash(raw or ""), used_at__isnull=True,
        expires_at__gt=timezone.now(),
    ).first()
    if token and user is not None and token.user_id != user.id:
        return None
    return token


def export_user_data(user):
    """Portable JSON snapshot of the user's own platform data."""
    profile = getattr(user, "research_profile", None)
    preferences = getattr(user, "preferences", None)
    projects = ResearchProject.objects.filter(owner=user)
    shared = ResearchProject.objects.filter(
        memberships__user=user, memberships__status="active"
    ).exclude(owner=user)
    return {
        "exported_at": timezone.now().isoformat(),
        "account": {
            "id": user.id,
            "email": user.email,
            "username": user.get_username(),
            "date_joined": user.date_joined.isoformat(),
        },
        "profile": {
            "display_name": profile.display_name if profile else "",
            "institution": profile.institution if profile else "",
            "academic_field": profile.academic_field if profile else "",
            "orcid_id": profile.orcid_id if profile else "",
            "research_interests": profile.research_interests if profile else [],
            "public_visibility": profile.public_visibility if profile else False,
        },
        "preferences": {
            "language": preferences.preferred_language if preferences else "en",
            "theme": preferences.theme if preferences else "system",
            "citation_style": preferences.citation_style if preferences else "apa",
            "notification_preferences": preferences.notification_preferences
            if preferences else {},
        },
        "projects": [_project_snapshot(project) for project in projects],
        "shared_projects": [
            {"id": str(project.id), "title": project.title, "role": "member"}
            for project in shared
        ],
        "notes": [
            {
                "id": str(note.id),
                "project_id": str(note.project_id),
                "title": note.title,
                "content": note.content,
                "tags": note.tags,
                "created_at": note.created_at.isoformat(),
            }
            for note in user.research_notes.all()
        ],
        "library": [
            {
                "paper_id": str(item.paper_id),
                "title": item.paper.canonical_title,
                "doi": item.paper.doi,
                "project_id": str(item.project_id) if item.project_id else None,
            }
            for item in user.library_items.select_related("paper")
        ],
        "manuscripts": [
            {
                "id": str(manuscript.id),
                "title": manuscript.title,
                "status": manuscript.status,
                "current_version": manuscript.current_version.version_number
                if manuscript.current_version else 0,
            }
            for manuscript in user.manuscripts.all()
        ],
        "course_progress": [
            {
                "course_id": progress.course.stable_slug,
                "completed_lessons": progress.completed_lessons,
                "completed_at": progress.completed_at.isoformat()
                if progress.completed_at else None,
            }
            for progress in user.course_progress.select_related("course")
        ],
        "annotations": [
            {
                "id": str(annotation.id),
                "document_id": str(annotation.document_id),
                "page_number": annotation.page_number,
                "selected_text": annotation.selected_text,
                "content": annotation.content,
            }
            for annotation in user.annotations.all()
        ],
        "deletion_policy": "Deleting the account transfers shared projects to another active "
        "editor where possible; solo projects and their private files are removed.",
    }


def _project_snapshot(project):
    return {
        "id": str(project.id),
        "title": project.title,
        "description": project.description,
        "status": project.status,
        "research_domain": project.research_domain,
        "objectives": project.objectives,
        "questions": [
            {"id": str(question.id), "question": question.question}
            for question in project.research_questions.all()
        ],
        "tasks": [
            {"id": str(task.id), "title": task.title, "status": task.status}
            for task in project.tasks.all()
        ],
        "documents": [
            {
                "id": str(document.id),
                "filename": document.original_filename,
                "status": document.processing_status,
            }
            for document in project.documents.all()
        ],
    }


@transaction.atomic
def delete_account(user):
    """Delete an account under the documented transfer-first policy.

    Shared projects move to another active editor; projects with no other
    active member are removed together with their private files (the model
    cascade follows).  An audit event is retained with no personal payload.
    """
    from ..models import AuditEvent

    AuditEvent.objects.create(
        actor=None,
        action="account.deleted",
        resource_type="user",
        resource_id=str(user.id),
        metadata={"policy": "transfer_shared_then_delete_solo"},
    )
    transferred = []
    deleted = []
    for project in ResearchProject.objects.filter(owner=user):
        replacement = (
            project.memberships.filter(
                status=ProjectMembership.STATUS_ACTIVE,
                role__in=[ProjectMembership.ROLE_EDITOR, ProjectMembership.ROLE_OWNER],
            )
            .exclude(user=user)
            .select_related("user")
            .order_by("created_at")
            .first()
        )
        if replacement:
            new_owner = replacement.user
            update_fields = ["owner", "updated_at"]
            # Slugs are unique per owner; transferring a project must not
            # collide with a project the new owner already has.
            if ResearchProject.objects.filter(
                owner=new_owner, slug=project.slug
            ).exclude(pk=project.pk).exists():
                project.slug = f"{project.slug[:100]}-{str(project.id)[:8]}"
                update_fields.append("slug")
            project.owner = new_owner
            project.save(update_fields=update_fields)
            transferred.append({"project_id": str(project.id), "to": replacement.user_id})
        else:
            deleted.append(str(project.id))
            project.delete()
    user.delete()
    return {"transferred_projects": transferred, "deleted_projects": deleted}