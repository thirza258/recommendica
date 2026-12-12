"""Research Academy catalogue and server-side learning progress."""

from django.conf import settings
from django.db import models

from .core import TimestampedModel, UUIDModel


class Course(UUIDModel):
    stable_slug = models.SlugField(max_length=120, unique=True)
    title = models.CharField(max_length=300)
    category = models.CharField(max_length=120, blank=True)
    description = models.TextField(blank=True)
    published = models.BooleanField(default=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "title"]

    def __str__(self):
        return self.title


class Lesson(UUIDModel):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="lessons")
    stable_slug = models.SlugField(max_length=160)
    title = models.CharField(max_length=300)
    content = models.JSONField(default=dict, blank=True)
    objectives = models.JSONField(default=list, blank=True)
    practical_route = models.CharField(max_length=300, blank=True)
    position = models.PositiveIntegerField(default=0)
    minutes = models.PositiveSmallIntegerField(default=5)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(fields=["course", "stable_slug"], name="unique_lesson_slug")
        ]

    def __str__(self):
        return f"{self.course.title} — {self.title}"


class CourseProgress(TimestampedModel):
    """Progress is authoritative server-side for authenticated learners.

    ``completed_lessons`` stores stable lesson slugs because course IDs are
    permanent; anonymous progress remains in the browser and can be merged
    with the opt-in migration endpoint.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="course_progress"
    )
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="progress_records")
    completed_lessons = models.JSONField(default=list, blank=True)
    bookmarked_lessons = models.JSONField(default=list, blank=True)
    last_accessed_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    certificate_issued_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "course"], name="unique_course_progress")
        ]