"""Saved searches, alerts and search provenance."""

from django.conf import settings
from django.db import models

from .core import UUIDModel


class ProviderPreference(models.Model):
    PROVIDERS = [
        "arxiv",
        "openalex",
        "crossref",
        "semantic_scholar",
        "pubmed",
        "core",
        "doaj",
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="provider_preferences"
    )
    provider = models.CharField(max_length=40)
    enabled = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "provider"], name="unique_provider_preference")
        ]


class SavedSearch(UUIDModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_searches"
    )
    project = models.ForeignKey(
        "research_platform.ResearchProject", null=True, blank=True,
        on_delete=models.CASCADE, related_name="saved_searches",
    )
    title = models.CharField(max_length=240)
    query = models.TextField()
    filters = models.JSONField(default=dict, blank=True)
    providers = models.JSONField(default=list, blank=True)
    alerts_enabled = models.BooleanField(default=True)
    schedule = models.CharField(max_length=40, default="daily")
    last_run_at = models.DateTimeField(null=True, blank=True)
    last_result_count = models.PositiveIntegerField(default=0)
    paused_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]


class SearchAlert(UUIDModel):
    saved_search = models.ForeignKey(
        SavedSearch, on_delete=models.CASCADE, related_name="alerts"
    )
    executed_at = models.DateTimeField(auto_now_add=True)
    new_count = models.PositiveIntegerField(default=0)
    new_papers = models.JSONField(default=list, blank=True)
    provider_status = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-executed_at"]


class SearchRun(UUIDModel):
    """Reproducible record of a multi-provider search."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="platform_search_runs",
    )
    project = models.ForeignKey(
        "research_platform.ResearchProject", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="search_runs",
    )
    query = models.TextField()
    filters = models.JSONField(default=dict, blank=True)
    providers = models.JSONField(default=list, blank=True)
    provider_status = models.JSONField(default=dict, blank=True)
    results_count = models.PositiveIntegerField(default=0)
    duplicate_count = models.PositiveIntegerField(default=0)
    ranking_config = models.JSONField(default=dict, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "created_at"])]