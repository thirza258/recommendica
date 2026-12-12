"""Systematic literature review protocols, screening and extraction."""

from django.conf import settings
from django.db import models

from .core import UUIDModel


class SystematicReview(UUIDModel):
    TYPE_SLR = "systematic_literature_review"
    TYPE_SCOPING = "scoping_review"
    TYPE_MAPPING = "systematic_mapping"
    TYPE_NARRATIVE = "narrative_review"
    TYPE_RAPID = "rapid_review"
    TYPE_CHOICES = [
        (TYPE_SLR, "Systematic literature review"),
        (TYPE_SCOPING, "Scoping review"),
        (TYPE_MAPPING, "Systematic mapping study"),
        (TYPE_NARRATIVE, "Narrative literature review"),
        (TYPE_RAPID, "Rapid review"),
    ]

    STATUS_DRAFT = "draft"
    STATUS_PROTOCOL = "protocol"
    STATUS_SEARCHING = "searching"
    STATUS_SCREENING = "screening"
    STATUS_EXTRACTION = "extraction"
    STATUS_SYNTHESIS = "synthesis"
    STATUS_COMPLETED = "completed"
    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_PROTOCOL, "Protocol defined"),
        (STATUS_SEARCHING, "Searching"),
        (STATUS_SCREENING, "Screening"),
        (STATUS_EXTRACTION, "Data extraction"),
        (STATUS_SYNTHESIS, "Synthesis"),
        (STATUS_COMPLETED, "Completed"),
    ]

    project = models.ForeignKey(
        "research_platform.ResearchProject", on_delete=models.CASCADE, related_name="reviews"
    )
    title = models.CharField(max_length=300)
    review_type = models.CharField(max_length=40, choices=TYPE_CHOICES, default=TYPE_SLR)
    protocol = models.JSONField(default=dict, blank=True)
    protocol_version = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    blind_screening = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="reviews"
    )

    class Meta:
        ordering = ["-updated_at"]


class ReviewProtocolVersion(UUIDModel):
    review = models.ForeignKey(
        SystematicReview, on_delete=models.CASCADE, related_name="protocol_versions"
    )
    version = models.PositiveIntegerField()
    protocol = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    change_note = models.TextField(blank=True)

    class Meta:
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(fields=["review", "version"], name="unique_protocol_version")
        ]


class ReviewSearch(UUIDModel):
    review = models.ForeignKey(
        SystematicReview, on_delete=models.CASCADE, related_name="searches"
    )
    provider = models.CharField(max_length=60)
    search_query = models.TextField()
    filters = models.JSONField(default=dict, blank=True)
    executed_at = models.DateTimeField(auto_now_add=True)
    results_count = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)
    provider_status = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-executed_at"]


class ReviewStudy(UUIDModel):
    SCREENING_PENDING = "pending"
    SCREENING_INCLUDE = "include"
    SCREENING_EXCLUDE = "exclude"
    SCREENING_MAYBE = "maybe"
    SCREENING_DISCUSSION = "needs_discussion"
    SCREENING_CHOICES = [
        (SCREENING_PENDING, "Pending"),
        (SCREENING_INCLUDE, "Include"),
        (SCREENING_EXCLUDE, "Exclude"),
        (SCREENING_MAYBE, "Maybe"),
        (SCREENING_DISCUSSION, "Needs discussion"),
    ]

    FULLTEXT_PENDING = "pending"
    FULLTEXT_ELIGIBLE = "eligible"
    FULLTEXT_EXCLUDED = "excluded"
    FULLTEXT_CHOICES = [
        (FULLTEXT_PENDING, "Pending"),
        (FULLTEXT_ELIGIBLE, "Eligible"),
        (FULLTEXT_EXCLUDED, "Excluded"),
    ]

    review = models.ForeignKey(
        SystematicReview, on_delete=models.CASCADE, related_name="studies"
    )
    paper = models.ForeignKey(
        "research_platform.Paper", on_delete=models.CASCADE, related_name="review_studies"
    )
    source_search = models.ForeignKey(
        ReviewSearch, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="studies",
    )
    duplicate_of = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="duplicates"
    )
    screening_status = models.CharField(
        max_length=20, choices=SCREENING_CHOICES, default=SCREENING_PENDING
    )
    full_text_status = models.CharField(
        max_length=16, choices=FULLTEXT_CHOICES, default=FULLTEXT_PENDING
    )
    full_text_retrieved = models.BooleanField(null=True, blank=True)
    inclusion_reason = models.TextField(blank=True)
    exclusion_reason = models.TextField(blank=True)
    final_decision = models.CharField(
        max_length=20, choices=SCREENING_CHOICES, default=SCREENING_PENDING
    )
    ai_suggestion = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["review", "paper"], name="unique_review_paper")
        ]
        indexes = [models.Index(fields=["review", "screening_status"])]


class ScreeningDecision(UUIDModel):
    STAGE_TITLE_ABSTRACT = "title_abstract"
    STAGE_FULL_TEXT = "full_text"
    STAGE_CHOICES = [
        (STAGE_TITLE_ABSTRACT, "Title and abstract"),
        (STAGE_FULL_TEXT, "Full text"),
    ]

    study = models.ForeignKey(
        ReviewStudy, on_delete=models.CASCADE, related_name="decisions"
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="screening_decisions"
    )
    stage = models.CharField(max_length=20, choices=STAGE_CHOICES)
    decision = models.CharField(max_length=20, choices=ReviewStudy.SCREENING_CHOICES)
    reason = models.TextField(blank=True)
    comments = models.TextField(blank=True)
    is_blind = models.BooleanField(default=True)
    is_current = models.BooleanField(default=True)
    superseded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["study", "stage", "is_current"])]


class ReviewAssignment(UUIDModel):
    STAGE_TITLE_ABSTRACT = "title_abstract"
    STAGE_FULL_TEXT = "full_text"
    STAGE_CHOICES = [
        (STAGE_TITLE_ABSTRACT, "Title and abstract"),
        (STAGE_FULL_TEXT, "Full text"),
    ]

    review = models.ForeignKey(
        SystematicReview, on_delete=models.CASCADE, related_name="assignments"
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="review_assignments"
    )
    study = models.ForeignKey(
        "research_platform.ReviewStudy", null=True, blank=True,
        on_delete=models.CASCADE, related_name="assignments",
    )
    stage = models.CharField(max_length=20, choices=STAGE_CHOICES, default=STAGE_TITLE_ABSTRACT)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    status = models.CharField(max_length=20, default="assigned")
    due_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["review", "reviewer", "study", "stage"],
                name="unique_review_assignment",
            )
        ]


class DataExtractionSchema(UUIDModel):
    review = models.ForeignKey(
        SystematicReview, on_delete=models.CASCADE, related_name="extraction_schemas"
    )
    version = models.PositiveIntegerField(default=1)
    fields = models.JSONField(default=list, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(fields=["review", "version"], name="unique_extraction_schema")
        ]


class DataExtraction(UUIDModel):
    STATUS_PENDING = "pending"
    STATUS_VERIFIED = "verified"
    STATUS_DISCREPANCY = "discrepancy"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_VERIFIED, "Verified"),
        (STATUS_DISCREPANCY, "Discrepancy"),
    ]

    study = models.ForeignKey(
        ReviewStudy, on_delete=models.CASCADE, related_name="extractions"
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="data_extractions"
    )
    schema_version = models.PositiveIntegerField(default=1)
    extracted_data = models.JSONField(default=dict, blank=True)
    verification_status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    source_links = models.JSONField(default=dict, blank=True)
    notes = models.TextField(blank=True)
    is_current = models.BooleanField(default=True)
    superseded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["study", "reviewer", "is_current"])]


class QualityAssessment(UUIDModel):
    study = models.ForeignKey(
        ReviewStudy, on_delete=models.CASCADE, related_name="quality_assessments"
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quality_assessments"
    )
    assessment_framework = models.CharField(max_length=80)
    results = models.JSONField(default=dict, blank=True)
    overall_judgement = models.CharField(max_length=80, blank=True)
    reviewer_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["study", "reviewer", "assessment_framework"],
                name="unique_quality_assessment",
            )
        ]