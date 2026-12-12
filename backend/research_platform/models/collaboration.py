"""Collaboration, notifications, audit trails and desktop synchronization."""

from django.conf import settings
from django.db import models

from .core import TimestampedModel, UUIDModel


class ProjectInvitation(UUIDModel):
    STATUS_PENDING = "pending"
    STATUS_ACCEPTED = "accepted"
    STATUS_EXPIRED = "expired"
    STATUS_REVOKED = "revoked"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_ACCEPTED, "Accepted"),
        (STATUS_EXPIRED, "Expired"),
        (STATUS_REVOKED, "Revoked"),
    ]

    project = models.ForeignKey(
        "research_platform.ResearchProject", on_delete=models.CASCADE,
        related_name="invitations",
    )
    email = models.EmailField()
    role = models.CharField(max_length=16, default="viewer")
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
        related_name="project_invitations_sent",
    )
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["email", "status"])]


class Notification(UUIDModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="platform_notifications"
    )
    project = models.ForeignKey(
        "research_platform.ResearchProject", null=True, blank=True,
        on_delete=models.CASCADE, related_name="notifications",
    )
    kind = models.CharField(max_length=60)
    title = models.CharField(max_length=300)
    body = models.TextField(blank=True)
    payload = models.JSONField(default=dict, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "read_at"])]


class AuditEvent(UUIDModel):
    """Immutable record of security- and integrity-relevant operations."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
        related_name="platform_audit_events",
    )
    project = models.ForeignKey(
        "research_platform.ResearchProject", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="audit_events",
    )
    organization = models.ForeignKey(
        "research_platform.Organization", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="audit_events",
    )
    action = models.CharField(max_length=120)
    resource_type = models.CharField(max_length=80, blank=True)
    resource_id = models.CharField(max_length=80, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    request_id = models.CharField(max_length=64, blank=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["action", "created_at"])]


class SyncDevice(UUIDModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sync_devices"
    )
    device_id = models.CharField(max_length=120)
    name = models.CharField(max_length=160, blank=True)
    platform = models.CharField(max_length=60, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "device_id"], name="unique_sync_device")
        ]


class SyncChange(UUIDModel):
    """Idempotent change envelope exchanged with local-first clients.

    ``server_version`` increments per entity so a client edit made against a
    stale version is reported as a conflict instead of silently overwriting
    newer server state.
    """

    STATUS_APPLIED = "applied"
    STATUS_CONFLICT = "conflict"
    STATUS_REJECTED = "rejected"
    STATUS_CHOICES = [
        (STATUS_APPLIED, "Applied"),
        (STATUS_CONFLICT, "Conflict"),
        (STATUS_REJECTED, "Rejected"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sync_changes"
    )
    device = models.ForeignKey(
        SyncDevice, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="changes",
    )
    project = models.ForeignKey(
        "research_platform.ResearchProject", null=True, blank=True,
        on_delete=models.CASCADE, related_name="sync_changes",
    )
    client_change_id = models.CharField(max_length=120)
    entity_type = models.CharField(max_length=60)
    entity_id = models.CharField(max_length=80)
    operation = models.CharField(max_length=20)
    payload = models.JSONField(default=dict, blank=True)
    base_version = models.PositiveIntegerField(null=True, blank=True)
    server_version = models.PositiveIntegerField(default=1)
    client_updated_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_APPLIED)
    conflict = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "client_change_id"], name="unique_sync_change_per_user"
            )
        ]
        indexes = [models.Index(fields=["user", "entity_type", "entity_id"])]