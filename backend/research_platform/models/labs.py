"""Datasets, statistics analyses, experiments and isolated notebooks."""

from django.conf import settings
from django.db import models

from .core import UUIDModel


class Dataset(UUIDModel):
    project = models.ForeignKey(
        "research_platform.ResearchProject", on_delete=models.CASCADE, related_name="datasets"
    )
    name = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="datasets"
    )
    current_version = models.ForeignKey(
        "research_platform.DatasetVersion", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="current_for",
    )
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(fields=["project", "name"], name="unique_dataset_name")
        ]


class DatasetVersion(UUIDModel):
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="versions")
    version = models.PositiveIntegerField(default=1)
    storage_key = models.CharField(max_length=500)
    file_hash = models.CharField(max_length=64, db_index=True)
    format = models.CharField(max_length=24, default="csv")
    row_count = models.PositiveIntegerField(null=True, blank=True)
    column_count = models.PositiveIntegerField(null=True, blank=True)
    schema = models.JSONField(default=dict, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(fields=["dataset", "version"], name="unique_dataset_version")
        ]


class StatAnalysis(UUIDModel):
    """A reproducible statistical result with its assumptions and limits."""

    project = models.ForeignKey(
        "research_platform.ResearchProject", on_delete=models.CASCADE,
        related_name="stat_analyses",
    )
    dataset_version = models.ForeignKey(
        DatasetVersion, on_delete=models.CASCADE, related_name="analyses"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="stat_analyses"
    )
    analysis_type = models.CharField(max_length=60)
    variables = models.JSONField(default=dict, blank=True)
    configuration = models.JSONField(default=dict, blank=True)
    assumptions = models.JSONField(default=dict, blank=True)
    results = models.JSONField(default=dict, blank=True)
    interpretation_limits = models.TextField(blank=True)
    warnings = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-created_at"]


class Experiment(UUIDModel):
    STATUS_PLANNED = "planned"
    STATUS_RUNNING = "running"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_PLANNED, "Planned"),
        (STATUS_RUNNING, "Running"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
    ]

    project = models.ForeignKey(
        "research_platform.ResearchProject", on_delete=models.CASCADE,
        related_name="experiments",
    )
    dataset_version = models.ForeignKey(
        DatasetVersion, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="experiments",
    )
    name = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    configuration = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_PLANNED)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="experiments"
    )

    class Meta:
        ordering = ["-updated_at"]


class ExperimentRun(UUIDModel):
    STATUS_QUEUED = "queued"
    STATUS_RUNNING = "running"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_QUEUED, "Queued"),
        (STATUS_RUNNING, "Running"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    experiment = models.ForeignKey(
        Experiment, on_delete=models.CASCADE, related_name="runs"
    )
    parameters = models.JSONField(default=dict, blank=True)
    metrics = models.JSONField(default=dict, blank=True)
    environment = models.JSONField(default=dict, blank=True)
    code_version = models.CharField(max_length=120, blank=True)
    random_seed = models.BigIntegerField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_QUEUED)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    result_artifacts = models.JSONField(default=list, blank=True)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["experiment", "status"])]


class NotebookSession(UUIDModel):
    """A record of an isolated notebook execution request.

    Execution is only enabled when a deployment provides an isolated runtime
    (separate container/process with quotas).  The default deployment refuses
    to execute arbitrary notebooks inside the Django process.
    """

    STATUS_REQUESTED = "requested"
    STATUS_DISABLED = "disabled"
    STATUS_RUNNING = "running"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_REQUESTED, "Requested"),
        (STATUS_DISABLED, "Disabled"),
        (STATUS_RUNNING, "Running"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
    ]

    project = models.ForeignKey(
        "research_platform.ResearchProject", on_delete=models.CASCADE,
        related_name="notebook_sessions",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
        related_name="notebook_sessions",
    )
    notebook_key = models.CharField(max_length=500)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_REQUESTED)
    resource_limits = models.JSONField(default=dict, blank=True)
    output = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]