"""Research Academy catalogue synchronization and server-side progress."""

from __future__ import annotations

from django.utils import timezone

from ..models import Course, CourseProgress, Lesson


def sync_catalog(catalog):
    """Create or update courses and lessons by stable slug.

    Existing course/lesson IDs are never renamed or deleted: learner progress
    is keyed on those slugs.
    """
    created_courses = 0
    updated_courses = 0
    created_lessons = 0
    for position, entry in enumerate(catalog):
        course, created = Course.objects.update_or_create(
            stable_slug=entry["id"],
            defaults={
                "title": entry.get("title", entry["id"])[:300],
                "category": entry.get("category", "")[:120],
                "description": entry.get("description", ""),
                "position": position,
                "published": entry.get("published", True),
            },
        )
        created_courses += int(created)
        updated_courses += int(not created)
        for lesson_position, lesson in enumerate(entry.get("lessons", [])):
            _, lesson_created = Lesson.objects.update_or_create(
                course=course,
                stable_slug=lesson["id"],
                defaults={
                    "title": lesson.get("title", lesson["id"])[:300],
                    "minutes": int(lesson.get("minutes", 5)),
                    "objectives": [lesson["objective"]] if lesson.get("objective") else [],
                    "practical_route": (lesson.get("practicePrompt") or lesson.get("practical_route") or "")[:300],
                    "position": lesson_position,
                    "content": {
                        "objective": lesson.get("objective", ""),
                        "practice_prompt": lesson.get("practicePrompt", ""),
                    },
                },
            )
            created_lessons += int(lesson_created)
    return {
        "courses_created": created_courses,
        "courses_updated": updated_courses,
        "lessons_created": created_lessons,
    }


def academy_catalog(user=None):
    courses = []
    progress_by_course = {}
    if user and user.is_authenticated:
        progress_by_course = {
            progress.course_id: progress
            for progress in CourseProgress.objects.filter(user=user)
        }
    for course in Course.objects.filter(published=True).prefetch_related("lessons"):
        lessons = [
            {
                "id": lesson.stable_slug,
                "title": lesson.title,
                "minutes": lesson.minutes,
                "objectives": lesson.objectives,
                "practical_route": lesson.practical_route,
                "position": lesson.position,
            }
            for lesson in course.lessons.all()
        ]
        progress = progress_by_course.get(course.id)
        courses.append(
            {
                "id": course.stable_slug,
                "title": course.title,
                "category": course.category,
                "description": course.description,
                "lessons": lessons,
                "progress": {
                    "completed_lessons": progress.completed_lessons if progress else [],
                    "bookmarked_lessons": progress.bookmarked_lessons if progress else [],
                    "completed_at": progress.completed_at.isoformat()
                    if progress and progress.completed_at else None,
                    "certificate_issued_at": progress.certificate_issued_at.isoformat()
                    if progress and progress.certificate_issued_at else None,
                }
                if progress
                else None,
            }
        )
    return courses


def _certify_if_complete(progress, course):
    lesson_slugs = set(course.lessons.values_list("stable_slug", flat=True))
    completed = set(progress.completed_lessons or [])
    if lesson_slugs and lesson_slugs.issubset(completed):
        now = timezone.now()
        if progress.completed_at is None:
            progress.completed_at = now
        if progress.certificate_issued_at is None:
            progress.certificate_issued_at = now
        progress.save(
            update_fields=["completed_at", "certificate_issued_at", "updated_at"]
        )


def update_progress(user, course_slug, *, completed_lessons=None,
                    bookmarked_lessons=None, merge=True):
    course = Course.objects.filter(stable_slug=course_slug).first()
    if course is None:
        raise ValueError("Course not found.")
    valid = set(course.lessons.values_list("stable_slug", flat=True))
    progress, _ = CourseProgress.objects.get_or_create(user=user, course=course)
    completed = set(progress.completed_lessons or []) if merge else set()
    completed.update(set(completed_lessons or []) & valid)
    progress.completed_lessons = sorted(completed)
    bookmarks = set(progress.bookmarked_lessons or []) if merge else set()
    bookmarks.update(set(bookmarked_lessons or []) & valid)
    progress.bookmarked_lessons = sorted(bookmarks)
    progress.last_accessed_at = timezone.now()
    progress.save(
        update_fields=[
            "completed_lessons", "bookmarked_lessons", "last_accessed_at", "updated_at",
        ]
    )
    _certify_if_complete(progress, course)
    return progress


def merge_anonymous_progress(user, entries):
    """Opt-in migration of browser-stored progress into the account."""
    results = []
    for entry in entries or []:
        course_slug = entry.get("course_id") or entry.get("course_slug")
        if not course_slug:
            continue
        try:
            progress = update_progress(
                user,
                course_slug,
                completed_lessons=entry.get("completed_lessons") or [],
                bookmarked_lessons=entry.get("bookmarked_lessons") or [],
                merge=True,
            )
            results.append(
                {
                    "course_id": course_slug,
                    "completed_lessons": progress.completed_lessons,
                    "status": "merged",
                }
            )
        except ValueError as exc:
            results.append({"course_id": course_slug, "status": "skipped", "reason": str(exc)})
    return results