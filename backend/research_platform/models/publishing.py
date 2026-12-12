"""Manuscript production, citations, publication venues and peer review."""

from django.conf import settings
from django.db import models

from .core import TimestampedModel, UUIDModel


class Manuscript(UUIDModel):
    STATUS_DRAFT = "draft"
    STATUS_REVIEW = "internal_review"
    STATUS_REVISION = "revision"
    STATUS_SUBMITTED = "submitted"
    STATUS_ACCEPTED = "accepted"
    STATUS_PUBLISHED = "published"
    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_REVIEW, "Internal review"),
        (STATUS_REVISION, "Revision"),
        (STATUS_SUBMITTED, "Submitted"),
        (STATUS_ACCEPTED, "Accepted"),
        (STATUS_PUBLISHED, "Published"),
    ]

    project = models.ForeignKey(
        "research_platform.ResearchProject", on_delete=models.CASCADE,
        related_name="manuscripts",
    )
    title = models.CharField(max_length=400, default="Untitled manuscript")
    abstract = models.TextField(blank=True)
    keywords = models.JSONField(default=list, blank=True)
    authors = models.JSONField(default=list, blank=True)
    template_key = models.CharField(max_length=60, blank=True)
    word_limit = models.PositiveIntegerField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    current_version = models.ForeignKey(
        "research_platform.ManuscriptVersion", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="current_for",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
        related_name="manuscripts",
    )
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]


class ManuscriptVersion(UUIDModel):
    manuscript = models.ForeignKey(
        Manuscript, on_delete=models.CASCADE, related_name="versions"
    )
    version_number = models.PositiveIntegerField()
    editor_content = models.JSONField(default=dict, blank=True)
    latex_content = models.TextField(blank=True)
    plain_text = models.TextField(blank=True)
    content_hash = models.CharField(max_length=64, blank=True, db_index=True)
    checkpoint_name = models.CharField(max_length=160, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-version_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["manuscript", "version_number"], name="unique_manuscript_version"
            )
        ]


class ManuscriptComment(UUIDModel):
    STATUS_OPEN = "open"
    STATUS_RESOLVED = "resolved"
    STATUS_CHOICES = [(STATUS_OPEN, "Open"), (STATUS_RESOLVED, "Resolved")]

    manuscript = models.ForeignKey(
        Manuscript, on_delete=models.CASCADE, related_name="comments"
    )
    version = models.ForeignKey(
        ManuscriptVersion, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="comments",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="manuscript_comments"
    )
    content = models.TextField()
    location = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_OPEN)

    class Meta:
        ordering = ["created_at"]


class ManuscriptClaim(UUIDModel):
    STATUS_NOT_REVIEWED = "not_reviewed"
    STATUS_SUPPORTED = "supported"
    STATUS_PARTIALLY_SUPPORTED = "partially_supported"
    STATUS_CONTRADICTED = "contradicted"
    STATUS_UNSUPPORTED = "unsupported"
    STATUS_CHOICES = [
        (STATUS_NOT_REVIEWED, "Not yet reviewed"),
        (STATUS_SUPPORTED, "Supported"),
        (STATUS_PARTIALLY_SUPPORTED, "Partially supported"),
        (STATUS_CONTRADICTED, "Contradicted"),
        (STATUS_UNSUPPORTED, "Unsupported"),
    ]

    manuscript = models.ForeignKey(
        Manuscript, on_delete=models.CASCADE, related_name="claims"
    )
    version = models.ForeignKey(
        ManuscriptVersion, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="claims",
    )
    claim_text = models.TextField()
    location = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=24, choices=STATUS_CHOICES, default=STATUS_NOT_REVIEWED
    )
    reviewer_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["created_at"]


class ManuscriptClaimEvidence(UUIDModel):
    REL_SUPPORTS = "supports"
    REL_PARTIALLY_SUPPORTS = "partially_supports"
    REL_CONTRADICTS = "contradicts"
    REL_CONTEXTUALIZES = "contextualizes"
    RELATIONSHIP_CHOICES = [
        (REL_SUPPORTS, "Supports"),
        (REL_PARTIALLY_SUPPORTS, "Partially supports"),
        (REL_CONTRADICTS, "Contradicts"),
        (REL_CONTEXTUALIZES, "Contextualizes"),
    ]

    claim = models.ForeignKey(
        ManuscriptClaim, on_delete=models.CASCADE, related_name="evidence_links"
    )
    paper = models.ForeignKey(
        "research_platform.Paper", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="manuscript_claim_links",
    )
    document = models.ForeignKey(
        "research_platform.ResearchDocument", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="manuscript_claim_links",
    )
    page_number = models.PositiveIntegerField(null=True, blank=True)
    excerpt = models.TextField(blank=True)
    relationship_type = models.CharField(
        max_length=24, choices=RELATIONSHIP_CHOICES, default=REL_SUPPORTS
    )
    verification_status = models.CharField(max_length=24, default="unverified")
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["created_at"]


class Citation(UUIDModel):
    manuscript = models.ForeignKey(
        Manuscript, on_delete=models.CASCADE, related_name="citations"
    )
    paper = models.ForeignKey(
        "research_platform.Paper", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="citations",
    )
    citation_key = models.CharField(max_length=120)
    citation_style = models.CharField(max_length=40, default="apa")
    metadata = models.JSONField(default=dict, blank=True)
    bibtex = models.TextField(blank=True)
    is_manual = models.BooleanField(default=False)

    class Meta:
        ordering = ["citation_key"]
        constraints = [
            models.UniqueConstraint(
                fields=["manuscript", "citation_key"], name="unique_manuscript_citation"
            )
        ]


class PublicationVenue(UUIDModel):
    VENUE_JOURNAL = "journal"
    VENUE_CONFERENCE = "conference"
    VENUE_PREPRINT = "preprint_server"
    VENUE_CHOICES = [
        (VENUE_JOURNAL, "Journal"),
        (VENUE_CONFERENCE, "Conference"),
        (VENUE_PREPRINT, "Preprint server"),
    ]

    name = models.CharField(max_length=300)
    venue_type = models.CharField(max_length=20, choices=VENUE_CHOICES, default=VENUE_JOURNAL)
    publisher = models.CharField(max_length=300, blank=True)
    official_url = models.URLField(max_length=1000, blank=True)
    scope = models.TextField(blank=True)
    subject_classification = models.JSONField(default=list, blank=True)
    article_types = models.JSONField(default=list, blank=True)
    open_access = models.BooleanField(null=True, blank=True)
    publication_fee = models.CharField(max_length=200, blank=True)
    indexing = models.JSONField(default=list, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    source = models.CharField(max_length=200, blank=True)
    last_verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["name", "venue_type"], name="unique_venue")
        ]

    def __str__(self):
        return self.name


class VenueChecklistItem(UUIDModel):
    venue = models.ForeignKey(
        PublicationVenue, null=True, blank=True, on_delete=models.CASCADE,
        related_name="checklist_items",
    )
    key = models.CharField(max_length=80)
    label = models.CharField(max_length=300)
    description = models.TextField(blank=True)
    required = models.BooleanField(default=True)
    configuration = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["key"]


class PeerReviewComment(UUIDModel):
    STATUS_OPEN = "open"
    STATUS_ADDRESSED = "addressed"
    STATUS_DISAGREED = "disagreed"
    STATUS_CHOICES = [
        (STATUS_OPEN, "Open"),
        (STATUS_ADDRESSED, "Addressed"),
        (STATUS_DISAGREED, "Respectfully disagreed"),
    ]

    manuscript = models.ForeignKey(
        Manuscript, on_delete=models.CASCADE, related_name="peer_review_comments"
    )
    reviewer_label = models.CharField(max_length=120, default="Reviewer 1")
    content = models.TextField()
    section = models.CharField(max_length=200, blank=True)
    category = models.CharField(max_length=80, blank=True)
    source = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_OPEN)

    class Meta:
        ordering = ["created_at"]


class ReviewResponse(UUIDModel):
    comment = models.ForeignKey(
        PeerReviewComment, on_delete=models.CASCADE, related_name="responses"
    )
    response_text = models.TextField()
    revision_version = models.ForeignKey(
        ManuscriptVersion, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="review_responses",
    )
    status = models.CharField(max_length=16, default="draft")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["created_at"]


class Submission(UUIDModel):
    STATUS_PLANNING = "planning"
    STATUS_PREPARING = "preparing"
    STATUS_READY = "ready_for_submission"
    STATUS_SUBMITTED = "submitted"
    STATUS_UNDER_REVIEW = "under_review"
    STATUS_REVISION = "revision_requested"
    STATUS_ACCEPTED = "accepted"
    STATUS_REJECTED = "rejected"
    STATUS_WITHDRAWN = "withdrawn"
    STATUS_PUBLISHED = "published"
    STATUS_CHOICES = [
        (STATUS_PLANNING, "Planning"),
        (STATUS_PREPARING, "Preparing"),
        (STATUS_READY, "Ready for submission"),
        (STATUS_SUBMITTED, "Submitted"),
        (STATUS_UNDER_REVIEW, "Under review"),
        (STATUS_REVISION, "Revision requested"),
        (STATUS_ACCEPTED, "Accepted"),
        (STATUS_REJECTED, "Rejected"),
        (STATUS_WITHDRAWN, "Withdrawn"),
        (STATUS_PUBLISHED, "Published"),
    ]

    manuscript = models.ForeignKey(
        Manuscript, on_delete=models.CASCADE, related_name="submissions"
    )
    venue = models.ForeignKey(
        PublicationVenue, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="submissions",
    )
    version = models.ForeignKey(
        ManuscriptVersion, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="submissions",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
        related_name="submissions",
    )
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_PLANNING)
    submitted_at = models.DateTimeField(null=True, blank=True)
    deadline = models.DateTimeField(null=True, blank=True)
    target_name = models.CharField(max_length=300, blank=True)
    cover_letter = models.TextField(blank=True)
    corresponding_author = models.CharField(max_length=300, blank=True)
    portal_url = models.URLField(max_length=1000, blank=True)
    files = models.JSONField(default=list, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-updated_at"]


class SubmissionEvent(UUIDModel):
    submission = models.ForeignKey(
        Submission, on_delete=models.CASCADE, related_name="events"
    )
    from_status = models.CharField(max_length=24, blank=True)
    to_status = models.CharField(max_length=24)
    note = models.TextField(blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["created_at"]


class PublicationRecord(TimestampedModel):
    TYPE_JOURNAL = "journal_article"
    TYPE_CONFERENCE = "conference_paper"
    TYPE_PREPRINT = "preprint"
    TYPE_REPORT = "research_report"
    TYPE_CHOICES = [
        (TYPE_JOURNAL, "Journal article"),
        (TYPE_CONFERENCE, "Conference paper"),
        (TYPE_PREPRINT, "Preprint"),
        (TYPE_REPORT, "Research report"),
    ]

    STATUS_SUBMITTED = "submitted"
    STATUS_ACCEPTED = "accepted"
    STATUS_PUBLISHED = "published"
    STATUS_CHOICES = [
        (STATUS_SUBMITTED, "Submitted"),
        (STATUS_ACCEPTED, "Accepted"),
        (STATUS_PUBLISHED, "Published"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="publication_records"
    )
    project = models.ForeignKey(
        "research_platform.ResearchProject", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="publication_records",
    )
    manuscript = models.ForeignKey(
        Manuscript, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="publication_records",
    )
    record_type = models.CharField(max_length=24, choices=TYPE_CHOICES, default=TYPE_JOURNAL)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_SUBMITTED)
    title = models.CharField(max_length=400)
    doi = models.CharField(max_length=200, blank=True)
    venue = models.CharField(max_length=300, blank=True)
    publication_year = models.PositiveSmallIntegerField(null=True, blank=True)
    orcid_synced_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-publication_year", "title"]