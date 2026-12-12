"""Organisations, invitations, notifications, audit, jobs and desktop sync."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db.models import Q
from django.http import FileResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from ..models import (
    AuditEvent,
    Job,
    Notification,
    Organization,
    OrganizationMembership,
    ProjectInvitation,
    ProjectMembership,
    SyncDevice,
)
from ..serializers import (
    AuditEventSerializer,
    JobSerializer,
    NotificationSerializer,
    OrganizationMembershipSerializer,
    OrganizationSerializer,
    ProjectInvitationSerializer,
    SyncDeviceSerializer,
)
from ..services import sync as sync_service
from ..services.collaboration_tokens import hash_token, issue_project_invitation
from ..services.exports import export_path_from_result
from ..services.jobs import request_cancel
from ..services.permissions import audit, get_project_for_role, has_role
from .common import AuthenticatedView, error, paginated, serializer_error

User = get_user_model()


def _hash(raw):
    return hash_token(raw)


def _org_for(request, org_id, admin=False):
    organization = Organization.objects.filter(pk=org_id).first()
    if organization is None:
        return None
    membership = organization.memberships.filter(user=request.user, status="active").first()
    if membership is None:
        return None
    if admin and membership.role != OrganizationMembership.ROLE_ADMIN:
        return None
    return organization


class OrganizationListCreateView(AuthenticatedView):
    def get(self, request):
        organization_ids = OrganizationMembership.objects.filter(
            user=request.user, status="active"
        ).values_list("organization_id", flat=True)
        queryset = Organization.objects.filter(pk__in=organization_ids)
        return paginated(request, queryset, OrganizationSerializer)

    def post(self, request):
        serializer = OrganizationSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        if Organization.objects.filter(slug=serializer.validated_data.get("slug")).exists():
            return error("An organisation with that slug already exists.",
                         status.HTTP_409_CONFLICT)
        organization = serializer.save(created_by=request.user)
        OrganizationMembership.objects.create(
            organization=organization,
            user=request.user,
            role=OrganizationMembership.ROLE_ADMIN,
            status=OrganizationMembership.STATUS_ACTIVE,
            joined_at=timezone.now(),
        )
        return Response(
            OrganizationSerializer(organization).data, status=status.HTTP_201_CREATED
        )


class OrganizationDetailView(AuthenticatedView):
    def get(self, request, organization_id):
        organization = _org_for(request, organization_id)
        if organization is None:
            return error("Organisation not found.", status.HTTP_404_NOT_FOUND)
        return Response(OrganizationSerializer(organization).data)

    def patch(self, request, organization_id):
        organization = _org_for(request, organization_id, admin=True)
        if organization is None:
            return error("Not found or insufficient permission.", status.HTTP_404_NOT_FOUND)
        serializer = OrganizationSerializer(organization, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error(serializer)
        serializer.save()
        return Response(serializer.data)


class OrganizationMembersView(AuthenticatedView):
    def get(self, request, organization_id):
        organization = _org_for(request, organization_id)
        if organization is None:
            return error("Organisation not found.", status.HTTP_404_NOT_FOUND)
        return paginated(
            request,
            organization.memberships.select_related("user"),
            OrganizationMembershipSerializer,
        )

    def post(self, request, organization_id):
        organization = _org_for(request, organization_id, admin=True)
        if organization is None:
            return error("Not found or insufficient permission.", status.HTTP_404_NOT_FOUND)
        email = (request.data.get("email") or "").strip().lower()
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user is None:
            return error("No active account exists for that email.", status.HTTP_404_NOT_FOUND)
        role = request.data.get("role", OrganizationMembership.ROLE_MEMBER)
        if role not in dict(OrganizationMembership.ROLE_CHOICES):
            return error("Invalid organisation role.")
        membership, created = OrganizationMembership.objects.get_or_create(
            organization=organization,
            user=user,
            defaults={
                "role": role,
                "status": OrganizationMembership.STATUS_ACTIVE,
                "joined_at": timezone.now(),
            },
        )
        if not created:
            membership.role = role
            membership.save(update_fields=["role", "updated_at"])
        return Response(
            OrganizationMembershipSerializer(membership).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class ProjectInvitationListCreateView(AuthenticatedView):
    def get(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        return paginated(request, project.invitations.all(), ProjectInvitationSerializer)

    def post(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_OWNER)
        email = (request.data.get("email") or "").strip().lower()
        role = request.data.get("role", ProjectMembership.ROLE_VIEWER)
        if "@" not in email:
            return error("A valid email is required.")
        if role not in {
            ProjectMembership.ROLE_EDITOR,
            ProjectMembership.ROLE_REVIEWER,
            ProjectMembership.ROLE_VIEWER,
        }:
            return error(
                "Invalid project role. Ownership transfer is not supported by this endpoint."
            )
        existing_member = project.memberships.filter(
            user__email__iexact=email, status="active"
        ).exists() or project.owner.email.lower() == email
        if existing_member:
            return error("That person is already on the project.")
        raw = secrets.token_urlsafe(32)
        invitation = ProjectInvitation.objects.create(
            project=project,
            email=email,
            role=role,
            invited_by=request.user,
            token_hash=_hash(raw),
            expires_at=timezone.now() + timedelta(days=7),
        )
        raw = issue_project_invitation(invitation)
        link = f"{__import__('django.conf', fromlist=['settings']).settings.PLATFORM_FRONTEND_URL}/#/invitation?token={raw}"
        send_mail(
            subject=f"Invitation to collaborate on “{project.title}”",
            message=(
                f"{request.user.get_username()} invited you to join the research project "
                f"“{project.title}” as a {role}.\n\n{link}\n\n"
                "The invitation expires in 7 days. If you were not expecting it, ignore this email."
            ),
            from_email=__import__("django.conf", fromlist=["settings"]).settings.PLATFORM_EMAIL_FROM,
            recipient_list=[email],
            fail_silently=True,
        )
        audit(request.user, "project.invitation_sent", project=project,
              resource_type="invitation", resource_id=invitation.id,
              metadata={"email": email, "role": role}, request=request)
        return Response(
            ProjectInvitationSerializer(invitation).data, status=status.HTTP_201_CREATED
        )


class InvitationAcceptView(AuthenticatedView):
    def post(self, request, token):
        invitation = ProjectInvitation.objects.filter(
            token_hash=_hash(token), status=ProjectInvitation.STATUS_PENDING
        ).select_related("project").first()
        if invitation is None or invitation.expires_at < timezone.now():
            if invitation is not None and invitation.expires_at < timezone.now():
                invitation.status = ProjectInvitation.STATUS_EXPIRED
                invitation.save(update_fields=["status", "updated_at"])
            return error("This invitation is invalid or has expired.", code="invalid_invitation")
        if invitation.email.lower() != (request.user.email or "").lower():
            return error(
                "This invitation was sent to a different email address.",
                status.HTTP_403_FORBIDDEN,
            )
        membership, created = ProjectMembership.objects.get_or_create(
            project=invitation.project,
            user=request.user,
            defaults={
                "role": invitation.role,
                "invited_by": invitation.invited_by,
                "status": ProjectMembership.STATUS_ACTIVE,
            },
        )
        if not created and membership.status != ProjectMembership.STATUS_ACTIVE:
            membership.status = ProjectMembership.STATUS_ACTIVE
            membership.role = invitation.role
            membership.save(update_fields=["status", "role", "updated_at"])
        invitation.status = ProjectInvitation.STATUS_ACCEPTED
        invitation.accepted_at = timezone.now()
        invitation.save(update_fields=["status", "accepted_at", "updated_at"])
        audit(request.user, "project.invitation_accepted", project=invitation.project,
              resource_type="invitation", resource_id=invitation.id, request=request)
        return Response(
            {
                "project_id": str(invitation.project_id),
                "title": invitation.project.title,
                "role": membership.role,
                "message": "Invitation accepted.",
            }
        )


class NotificationListView(AuthenticatedView):
    def get(self, request):
        queryset = Notification.objects.filter(user=request.user)
        if request.query_params.get("unread") in {"1", "true"}:
            queryset = queryset.filter(read_at__isnull=True)
        return paginated(request, queryset, NotificationSerializer)


class NotificationReadView(AuthenticatedView):
    def post(self, request, notification_id=None):
        if notification_id:
            updated, _ = Notification.objects.filter(
                user=request.user, pk=notification_id
            ).update(read_at=timezone.now())
            if not updated:
                return error("Notification not found.", status.HTTP_404_NOT_FOUND)
        else:
            Notification.objects.filter(
                user=request.user, read_at__isnull=True
            ).update(read_at=timezone.now())
        return Response(
            {
                "unread_count": Notification.objects.filter(
                    user=request.user, read_at__isnull=True
                ).count()
            }
        )


class AuditEventListView(AuthenticatedView):
    def get(self, request):
        project_id = request.query_params.get("project_id")
        if project_id:
            project = get_project_for_role(
                request.user, project_id, ProjectMembership.ROLE_OWNER
            )
            queryset = AuditEvent.objects.filter(project=project)
        else:
            organization_id = request.query_params.get("organization_id")
            organization = _org_for(request, organization_id, admin=True) if organization_id else None
            if organization is None:
                return error(
                    "project_id (owner) or organization_id (admin) is required.",
                    status.HTTP_400_BAD_REQUEST,
                )
            queryset = AuditEvent.objects.filter(organization=organization)
        return paginated(request, queryset.select_related("actor"), AuditEventSerializer)


class SyncPushView(AuthenticatedView):
    throttle_scope = "platform-research"

    def post(self, request):
        changes = request.data.get("changes")
        if not isinstance(changes, list):
            return error("changes must be a list.")
        project_id = request.data.get("project_id")
        if project_id:
            get_project_for_role(
                request.user, project_id, ProjectMembership.ROLE_VIEWER
            )
        return Response(
            sync_service.push_changes(
                request.user,
                device_id=request.data.get("device_id", ""),
                project_id=project_id,
                changes=changes,
            )
        )


class SyncPullView(AuthenticatedView):
    def get(self, request):
        project_id = request.query_params.get("project_id")
        if project_id:
            get_project_for_role(
                request.user, project_id, ProjectMembership.ROLE_VIEWER
            )
        return Response(
            sync_service.pull_changes(
                request.user,
                project_id=project_id,
                since=request.query_params.get("since"),
            )
        )


class SyncDeviceListCreateView(AuthenticatedView):
    def get(self, request):
        return paginated(
            request, SyncDevice.objects.filter(user=request.user), SyncDeviceSerializer
        )

    def post(self, request):
        device_id = (request.data.get("device_id") or "").strip()
        if not device_id:
            return error("device_id is required.")
        device = sync_service.get_or_create_device(
            request.user,
            device_id,
            name=request.data.get("name", ""),
            platform=request.data.get("platform", ""),
        )
        return Response(
            SyncDeviceSerializer(device).data, status=status.HTTP_201_CREATED
        )


class SyncDeviceRevokeView(AuthenticatedView):
    def post(self, request, device_id):
        device = SyncDevice.objects.filter(pk=device_id, user=request.user).first()
        if device is None:
            return error("Device not found.", status.HTTP_404_NOT_FOUND)
        device.revoked_at = timezone.now()
        device.save(update_fields=["revoked_at"])
        return Response(SyncDeviceSerializer(device).data)


class JobDetailView(AuthenticatedView):
    def get(self, request, job_id):
        job = Job.objects.filter(pk=job_id, user=request.user).first()
        if job is None:
            return error("Job not found.", status.HTTP_404_NOT_FOUND)
        return Response(JobSerializer(job).data)


class JobCancelView(AuthenticatedView):
    def post(self, request, job_id):
        job = Job.objects.filter(pk=job_id, user=request.user).first()
        if job is None:
            return error("Job not found.", status.HTTP_404_NOT_FOUND)
        cancelled = request_cancel(job.id)
        return Response(
            {"cancelled": cancelled, "status": Job.objects.get(pk=job.id).status},
            status=status.HTTP_202_ACCEPTED,
        )


class ExportDownloadView(AuthenticatedView):
    def get(self, request, job_id):
        job = Job.objects.filter(pk=job_id, user=request.user).first()
        if job is None or job.job_type != Job.TYPE_EXPORT:
            return error("Export job not found.", status.HTTP_404_NOT_FOUND)
        if job.status != Job.STATUS_SUCCEEDED:
            return error("Export is not ready.", status.HTTP_409_CONFLICT)
        path = export_path_from_result(job.result)
        if path is None:
            return error("Export file is unavailable.", status.HTTP_410_GONE)
        return FileResponse(
            open(path, "rb"),
            as_attachment=True,
            filename=(job.result or {}).get("filename", path.name),
            content_type=(job.result or {}).get("content_type", "application/octet-stream"),
        )