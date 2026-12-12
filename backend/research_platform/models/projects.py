"""Persistent research projects, membership, questions, tasks and activity."""

from django.conf import settings
from django.db import models
from django.utils.text import slugify

from .core import TimestampedModel, UUIDModel


class ResearchProject(UUIDModel):
    STATUS_PLANNING = "planning"
    STATUS_LITERATURE = "literature_review"
    STATUS_METHODOLOGY = "methodology"
    STATUS_DATA_COLLECTION = "data_collection"
    STATUS_ANALYSIS = "analysis"
    STATUS_WRITING = "writing"
    STATUS_REVISION = "revision"
    STATUS_COMPLETED = "completed"
    STATUS_ARCHIVED = "archived"
    STATUS_CHOICES = [
        (STATUS_PLANNING, "Planning"),
        (STATUS_LITERATURE, "Literature review"),
        (STATUS_METHODOLOGY, "Methodology"),
        (STATUS_DATA_COLLECTION, "Data collection"),
        (STATUS_ANALYSIS, "Analysis"),
        (STATUS_WRITING, "Writing"),
        (STATUS_REVISION, "Revision"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_ARCHIVED, "Archived"),
    ]

    VISIBILITY_PRIVATE = "private"
    VISIBILITY_TEAM = "team"
    VISIBILITY_PUBLIC = "public"
    VISIBILITY_CHOICES = [
        (VISIBILITY_PRIVATE, "Private"),
        (VISIBILITY_TEAM, "Organisation"),
        (VISIBILITY_PUBLIC, "Public"),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="research_projects"
    )
    organization = models.ForeignKey(
        "research_platform.Organization", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="projects",
    )
    title = models.CharField(max_length=240)
    slug = models.SlugField(max_length=140, blank=True)
    description = models.TextField(blank=True)
    research_domain = models.CharField(max_length=160, blank=True)
    objectives = models.TextField(blank=True)
    keywords = models.JSONField(default=list, blank=True)
    methodology = models.TextField(blank=True)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_PLANNING)
    visibility = models.CharField(max_length=16, choices=VISIBILITY_CHOICES, default=VISIBILITY_PRIVATE)
    start_date = models.DateField(null=True, blank=True)
    target_date = models.DateField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    configuration = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "slug"], name="unique_project_slug_per_owner")
        ]
        indexes = [
            models.Index(fields=["owner", "status"]),
            models.Index(fields=["visibility", "status"]),
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:120] or "project"
            slug = base
            index = 2
            while ResearchProject.objects.filter(owner=self.owner, slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base}-{index}"
                index += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class ProjectMembership(TimestampedModel):
    ROLE_OWNER = "owner"
    ROLE_EDITOR = "editor"
    ROLE_REVIEWER = "reviewer"
    ROLE_VIEWER = "viewer"
    ROLE_CHOICES = [
        (ROLE_OWNER, "Owner"),
        (ROLE_EDITOR, "Editor"),
        (ROLE_REVIEWER, "Reviewer"),
        (ROLE_VIEWER, "Viewer"),
    ]

    STATUS_ACTIVE = "active"
    STATUS_INVITED = "invited"
    STATUS_SUSPENDED = "suspended"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_INVITED, "Invited"),
        (STATUS_SUSPENDED, "Suspended"),
    ]

    project = models.ForeignKey(
        ResearchProject, on_delete=models.CASCADE, related_name="memberships"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="project_memberships"
    )
    role = models.CharField(max_length=16, choices=ROLE_CHOICES, default=ROLE_VIEWER)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="sent_project_invitations",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["project", "user"], name="unique_project_membership")
        ]

    def __str__(self):
        return f"{self.user} in {self.project} ({self.role})"


class ResearchQuestion(UUIDModel):
    STATUS_OPEN = "open"
    STATUS_ACTIVE = "active"
    STATUS_ANSWERED = "answered"
    STATUS_ABANDONED = "abandoned"
    STATUS_CHOICES = [
        (STATUS_OPEN, "Open"),
        (STATUS_ACTIVE, "Active"),
        (STATUS_ANSWERED, "Answered"),
        (STATUS_ABANDONED, "Abandoned"),
    ]

    project = models.ForeignKey(
        ResearchProject, on_delete=models.CASCADE, related_name="research_questions"
    )
    question = models.TextField()
    question_type = models.CharField(max_length=40, default="primary")
    hypothesis = models.TextField(blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_OPEN)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["created_at"]


class ProjectMilestone(UUIDModel):
    project = models.ForeignKey(
        ResearchProject, on_delete=models.CASCADE, related_name="milestones"
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    due_date = models.DateField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["due_date", "created_at"]


class ResearchTask(UUIDModel):
    PRIORITY_LOW = "low"
    PRIORITY_MEDIUM = "medium"
    PRIORITY_HIGH = "high"
    PRIORITY_URGENT = "urgent"
    PRIORITY_CHOICES = [
        (PRIORITY_LOW, "Low"),
        (PRIORITY_MEDIUM, "Medium"),
        (PRIORITY_HIGH, "High"),
        (PRIORITY_URGENT, "Urgent"),
    ]

    STATUS_TODO = "todo"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_REVIEW = "review"
    STATUS_DONE = "done"
    STATUS_CHOICES = [
        (STATUS_TODO, "To do"),
        (STATUS_IN_PROGRESS, "In progress"),
        (STATUS_REVIEW, "In review"),
        (STATUS_DONE, "Done"),
    ]

    project = models.ForeignKey(ResearchProject, on_delete=models.CASCADE, related_name="tasks")
    milestone = models.ForeignKey(
        ProjectMilestone, null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks"
    )
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="assigned_research_tasks",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    priority = models.CharField(max_length=12, choices=PRIORITY_CHOICES, default=PRIORITY_MEDIUM)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_TODO)
    due_date = models.DateField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    dependencies = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="dependents")

    class Meta:
        ordering = ["status", "due_date", "created_at"]
        indexes = [models.Index(fields=["project", "status"])]


class ProjectActivity(UUIDModel):
    """Append-only project timeline.  Never edited or deleted by the API."""

    project = models.ForeignKey(
        ResearchProject, on_delete=models.CASCADE, related_name="activities"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
        related_name="project_activities",
    )
    action = models.CharField(max_length=80)
    resource_type = models.CharField(max_length=60, blank=True)
    resource_id = models.CharField(max_length=64, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["project", "created_at"])]

    def __str__(self):
        return f"{self.action} on {self.project}"


class ResearchNote(UUIDModel):
    project = models.ForeignKey(
        ResearchProject, on_delete=models.CASCADE, related_name="notes"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="research_notes"
    )
    title = models.CharField(max_length=240)
    content = models.TextField(blank=True)
    linked_paper = models.ForeignKey(
        "research_platform.Paper", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="notes",
    )
    linked_questions = models.ManyToManyField(ResearchQuestion, blank=True, related_name="notes")
    tags = models.JSONField(default=list, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]