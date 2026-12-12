"""Shared primitives: UUID identity, timestamps and durable background jobs."""

import uuid

from django.conf import settings
from django.db import models


class UUIDModel(models.Model):
    """UUID primary key plus creation and modification timestamps.

    New platform records use UUIDs so identifiers remain stable across
    services, clients (web/desktop) and exports.  Legacy ``airecommender``
    models keep their integer keys.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TimestampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Job(UUIDModel):
    """Durable record of a background unit of work.

    Every long-running operation (ingestion, research run, export, sync)
    creates a Job first, so clients can poll a stable identifier instead of
    holding an HTTP connection open.  ``payload`` is intentionally small: the
    domain record holds the data, the job holds its progress.
    """

    STATUS_QUEUED = "queued"
    STATUS_RUNNING = "running"
    STATUS_SUCCEEDED = "succeeded"
    STATUS_FAILED = "failed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_QUEUED, "Queued"),
        (STATUS_RUNNING, "Running"),
        (STATUS_SUCCEEDED, "Succeeded"),
        (STATUS_FAILED, "Failed"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    TYPE_INGEST_DOCUMENT = "ingest_document"
    TYPE_RESEARCH_RUN = "research_run"
    TYPE_SEARCH_ALERT = "search_alert"
    TYPE_EXPORT = "export"
    TYPE_SYNC = "sync"
    TYPE_NOTIFICATION = "notification"
    TYPE_CHOICES = [
        (TYPE_INGEST_DOCUMENT, "Document ingestion"),
        (TYPE_RESEARCH_RUN, "Research run"),
        (TYPE_SEARCH_ALERT, "Search alert"),
        (TYPE_EXPORT, "Export"),
        (TYPE_SYNC, "Synchronization"),
        (TYPE_NOTIFICATION, "Notification"),
    ]

    job_type = models.CharField(max_length=40, choices=TYPE_CHOICES)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_QUEUED)
    progress = models.PositiveSmallIntegerField(default=0)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="platform_jobs",
    )
    project_id = models.UUIDField(null=True, blank=True, db_index=True)
    payload = models.JSONField(default=dict, blank=True)
    result = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True)
    idempotency_key = models.CharField(max_length=128, blank=True, db_index=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "idempotency_key"],
                condition=models.Q(idempotency_key__gt=""),
                name="unique_job_idempotency_per_user",
            )
        ]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["job_type", "status"]),
        ]

    def __str__(self):
        return f"{self.job_type} {self.id} ({self.status})"