"""Project-scoped authorization helpers.

Every read and write of a project resource goes through one of these helpers.
Never trust a project id from the client: resolve it, then check the role.
"""

from django.core.exceptions import ObjectDoesNotExist
from rest_framework.exceptions import NotFound, PermissionDenied

from ..models import (
    AuditEvent,
    ProjectActivity,
    ProjectMembership,
    ResearchProject,
)

ROLE_RANK = {
    ProjectMembership.ROLE_VIEWER: 10,
    ProjectMembership.ROLE_REVIEWER: 20,
    ProjectMembership.ROLE_EDITOR: 30,
    ProjectMembership.ROLE_OWNER: 40,
}


def active_membership(user, project):
    if not user or not user.is_authenticated:
        return None
    return project.memberships.filter(
        user=user, status=ProjectMembership.STATUS_ACTIVE
    ).first()


def project_role(user, project):
    """Return the highest role the user holds on *project*, or ``None``.

    - Owner: project creator.
    - Membership roles: owner/editor/reviewer/viewer.
    - Organisation members may read projects explicitly shared with the
      organisation (``visibility == team``); they do not get edit rights and
      organisation administrators do not gain access to private projects.
    - Platform staff get read-only oversight, never implicit edit rights.
    """

    if user is None or not user.is_authenticated:
        return None
    if project.owner_id == user.id:
        return ProjectMembership.ROLE_OWNER
    membership = active_membership(user, project)
    if membership:
        return membership.role
    if (
        project.visibility == ResearchProject.VISIBILITY_TEAM
        and project.organization_id
        and project.organization.memberships.filter(
            user=user, status="active"
        ).exists()
    ):
        return ProjectMembership.ROLE_VIEWER
    if user.is_staff:
        return ProjectMembership.ROLE_VIEWER
    return None


def can_view(user, project):
    if project.visibility == ResearchProject.VISIBILITY_PUBLIC:
        return True
    return project_role(user, project) is not None


def has_role(user, project, minimum):
    role = project_role(user, project)
    if role is None:
        return False
    return ROLE_RANK.get(role, 0) >= ROLE_RANK[minimum]


def get_visible_project(user, project_id):
    try:
        project = ResearchProject.objects.get(pk=project_id)
    except (ResearchProject.DoesNotExist, ValueError, TypeError):
        raise NotFound("Project not found.")
    if not can_view(user, project):
        # Do not distinguish "does not exist" from "not yours".
        raise NotFound("Project not found.")
    return project


def get_project_for_role(user, project_id, minimum=ProjectMembership.ROLE_VIEWER):
    try:
        project = ResearchProject.objects.get(pk=project_id)
    except (ResearchProject.DoesNotExist, ValueError, TypeError):
        raise NotFound("Project not found.")
    role = project_role(user, project)
    if role is None:
        # Public projects are readable but not writable without membership.
        if minimum == ProjectMembership.ROLE_VIEWER and can_view(user, project):
            return project
        # A non-member must not be able to distinguish "exists but private"
        # from "does not exist".
        raise NotFound("Project not found.")
    if ROLE_RANK.get(role, 0) < ROLE_RANK[minimum]:
        raise PermissionDenied("You do not have permission for this project action.")
    return project


def record_activity(project, actor, action, resource_type="", resource_id="", metadata=None):
    """Append to the project timeline (best-effort, never breaks the request)."""
    try:
        return ProjectActivity.objects.create(
            project=project,
            actor=actor if getattr(actor, "is_authenticated", False) else None,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id or ""),
            metadata=metadata or {},
        )
    except Exception:  # pragma: no cover - telemetry must not fail a write
        import logging

        logging.getLogger(__name__).exception("Could not record project activity")
        return None


def audit(actor, action, *, project=None, organization=None, resource_type="",
          resource_id="", metadata=None, request=None):
    request_id = ""
    ip_address = None
    if request is not None:
        request_id = getattr(request, "request_id", "")
        ip_address = _client_ip(request)
    return AuditEvent.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        project=project,
        organization=organization,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id or ""),
        metadata=metadata or {},
        request_id=request_id,
        ip_address=ip_address,
    )


def _client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        # nginx appends the real address; take the last entry.
        candidate = forwarded.split(",")[-1].strip()
    else:
        candidate = request.META.get("REMOTE_ADDR", "")
    try:
        import ipaddress

        ipaddress.ip_address(candidate)
        return candidate
    except ValueError:
        return None