"""Research intelligence: conversations, runs, agents, evidence and graph."""

from django.conf import settings
from django.db import models

from .core import UUIDModel


class ResearchConversation(UUIDModel):
    project = models.ForeignKey(
        "research_platform.ResearchProject", on_delete=models.CASCADE,
        related_name="conversations",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="research_conversations"
    )
    title = models.CharField(max_length=300, default="Research conversation")
    source_selection = models.JSONField(default=list, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]


class ResearchMessage(UUIDModel):
    ROLE_USER = "user"
    ROLE_ASSISTANT = "assistant"
    ROLE_SYSTEM = "system"
    ROLE_CHOICES = [(ROLE_USER, "User"), (ROLE_ASSISTANT, "Assistant"), (ROLE_SYSTEM, "System")]

    conversation = models.ForeignKey(
        ResearchConversation, on_delete=models.CASCADE, related_name="messages"
    )
    role = models.CharField(max_length=16, choices=ROLE_CHOICES)
    content = models.TextField()
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["created_at"]


class ResearchRun(UUIDModel):
    STATUS_QUEUED = "queued"
    STATUS_PLANNING = "planning"
    STATUS_RUNNING = "running"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_QUEUED, "Queued"),
        (STATUS_PLANNING, "Planning"),
        (STATUS_RUNNING, "Running"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    project = models.ForeignKey(
        "research_platform.ResearchProject", on_delete=models.CASCADE,
        related_name="research_runs",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="research_runs"
    )
    conversation = models.ForeignKey(
        ResearchConversation, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="runs",
    )
    query = models.TextField()
    plan = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_QUEUED)
    model_configuration = models.JSONField(default=dict, blank=True)
    token_usage = models.JSONField(default=dict, blank=True)
    cost_estimate = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    cancel_requested = models.BooleanField(default=False)
    request_id = models.CharField(max_length=64, blank=True, db_index=True)
    error = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    result_summary = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["project", "status"])]


class ResearchAgentExecution(UUIDModel):
    STATUS_STARTED = "started"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_STARTED, "Started"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    run = models.ForeignKey(
        ResearchRun, on_delete=models.CASCADE, related_name="agent_executions"
    )
    agent_type = models.CharField(max_length=60)
    input = models.JSONField(default=dict, blank=True)
    output = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_STARTED)
    error = models.TextField(blank=True)
    execution_duration_ms = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["created_at"]


class EvidenceClaim(UUIDModel):
    STATUS_PENDING = "pending"
    STATUS_SUPPORTED = "supported"
    STATUS_PARTIALLY_SUPPORTED = "partially_supported"
    STATUS_CONTRADICTED = "contradicted"
    STATUS_UNSUPPORTED = "unsupported"
    STATUS_REVIEW_UNAVAILABLE = "review_unavailable"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_SUPPORTED, "Supported"),
        (STATUS_PARTIALLY_SUPPORTED, "Partially supported"),
        (STATUS_CONTRADICTED, "Contradicted"),
        (STATUS_UNSUPPORTED, "Unsupported"),
        (STATUS_REVIEW_UNAVAILABLE, "Review unavailable"),
    ]

    run = models.ForeignKey(
        ResearchRun, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="evidence_claims",
    )
    project = models.ForeignKey(
        "research_platform.ResearchProject", on_delete=models.CASCADE,
        related_name="evidence_claims",
    )
    claim_text = models.TextField()
    claim_type = models.CharField(max_length=40, default="finding")
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_PENDING)
    reviewer_notes = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="reviewed_evidence_claims",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["project", "status"])]


class EvidenceReference(UUIDModel):
    REL_SUPPORTS = "supports"
    REL_PARTIALLY_SUPPORTS = "partially_supports"
    REL_CONTRADICTS = "contradicts"
    REL_CONTEXTUALIZES = "contextualizes"
    REL_INSUFFICIENT = "insufficient_evidence"
    RELATIONSHIP_CHOICES = [
        (REL_SUPPORTS, "Supports"),
        (REL_PARTIALLY_SUPPORTS, "Partially supports"),
        (REL_CONTRADICTS, "Contradicts"),
        (REL_CONTEXTUALIZES, "Contextualizes"),
        (REL_INSUFFICIENT, "Insufficient evidence"),
    ]

    claim = models.ForeignKey(EvidenceClaim, on_delete=models.CASCADE, related_name="references")
    document = models.ForeignKey(
        "research_platform.ResearchDocument", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="evidence_references",
    )
    paper = models.ForeignKey(
        "research_platform.Paper", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="evidence_references",
    )
    passage = models.ForeignKey(
        "research_platform.DocumentPassage", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="evidence_references",
    )
    page_number = models.PositiveIntegerField(null=True, blank=True)
    excerpt = models.TextField(blank=True)
    relationship_type = models.CharField(
        max_length=24, choices=RELATIONSHIP_CHOICES, default=REL_SUPPORTS
    )
    confidence = models.FloatField(null=True, blank=True)
    reviewer_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["created_at"]


class KnowledgeEntity(UUIDModel):
    TYPE_PAPER = "paper"
    TYPE_AUTHOR = "author"
    TYPE_INSTITUTION = "institution"
    TYPE_TOPIC = "topic"
    TYPE_CONCEPT = "concept"
    TYPE_METHODOLOGY = "methodology"
    TYPE_DATASET = "dataset"
    TYPE_MODEL = "model"
    TYPE_ALGORITHM = "algorithm"
    TYPE_RESEARCH_QUESTION = "research_question"
    TYPE_FINDING = "finding"
    TYPE_PROJECT = "project"
    TYPE_CHOICES = [
        (TYPE_PAPER, "Paper"),
        (TYPE_AUTHOR, "Author"),
        (TYPE_INSTITUTION, "Institution"),
        (TYPE_TOPIC, "Research topic"),
        (TYPE_CONCEPT, "Research concept"),
        (TYPE_METHODOLOGY, "Methodology"),
        (TYPE_DATASET, "Dataset"),
        (TYPE_MODEL, "Model"),
        (TYPE_ALGORITHM, "Algorithm"),
        (TYPE_RESEARCH_QUESTION, "Research question"),
        (TYPE_FINDING, "Finding"),
        (TYPE_PROJECT, "Research project"),
    ]

    project = models.ForeignKey(
        "research_platform.ResearchProject", null=True, blank=True,
        on_delete=models.CASCADE, related_name="knowledge_entities",
    )
    entity_type = models.CharField(max_length=32, choices=TYPE_CHOICES)
    name = models.CharField(max_length=300)
    canonical_key = models.CharField(max_length=300, db_index=True)
    metadata = models.JSONField(default=dict, blank=True)
    provenance = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["entity_type", "name"]
        indexes = [models.Index(fields=["project", "entity_type"])]


class KnowledgeRelation(UUIDModel):
    project = models.ForeignKey(
        "research_platform.ResearchProject", null=True, blank=True,
        on_delete=models.CASCADE, related_name="knowledge_relations",
    )
    source = models.ForeignKey(
        KnowledgeEntity, on_delete=models.CASCADE, related_name="outgoing_relations"
    )
    target = models.ForeignKey(
        KnowledgeEntity, on_delete=models.CASCADE, related_name="incoming_relations"
    )
    relation_type = models.CharField(max_length=60)
    provenance = models.JSONField(default=dict, blank=True)
    confidence = models.FloatField(null=True, blank=True)

    class Meta:
        ordering = ["relation_type"]
        constraints = [
            models.UniqueConstraint(
                fields=["source", "target", "relation_type"],
                name="unique_knowledge_relation",
            )
        ]


class GraphView(UUIDModel):
    """A saved, shareable graph exploration configuration."""

    project = models.ForeignKey(
        "research_platform.ResearchProject", on_delete=models.CASCADE,
        related_name="graph_views",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
        related_name="graph_views",
    )
    name = models.CharField(max_length=200)
    configuration = models.JSONField(default=dict, blank=True)
    is_shared = models.BooleanField(default=False)
    share_token = models.CharField(max_length=64, blank=True, db_index=True)

    class Meta:
        ordering = ["-updated_at"]


class GapReport(UUIDModel):
    STATUS_DRAFT = "draft"
    STATUS_REVIEWED = "reviewed"
    STATUS_ACCEPTED = "accepted"
    STATUS_DISMISSED = "dismissed"
    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_REVIEWED, "Reviewed"),
        (STATUS_ACCEPTED, "Accepted for investigation"),
        (STATUS_DISMISSED, "Dismissed"),
    ]

    project = models.ForeignKey(
        "research_platform.ResearchProject", on_delete=models.CASCADE,
        related_name="gap_reports",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
        related_name="gap_reports",
    )
    domain = models.CharField(max_length=240)
    query = models.TextField(blank=True)
    candidate_gaps = models.JSONField(default=list, blank=True)
    corpus = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    reviewer_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]