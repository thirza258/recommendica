"""Research Academy catalogue and learning progress."""

from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Course, CourseProgress
from ..serializers import CourseProgressSerializer, CourseSerializer
from ..services import academy as academy_service
from .common import AuthenticatedView, error, serializer_error


class AcademyCatalogView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(
            {
                "courses": academy_service.academy_catalog(request.user),
                "tracks": [
                    "Research Fundamentals",
                    "Research Methodology",
                    "Literature Review",
                    "Statistics",
                    "Academic Writing",
                    "Scientific Computing",
                    "AI Research",
                    "Publication",
                    "Research Ethics",
                    "Advanced Research",
                ],
                "note": "Course completion certificates record platform progress; they are "
                "not accredited academic qualifications.",
            }
        )


class AcademyCourseView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, course_slug):
        course = Course.objects.filter(stable_slug=course_slug, published=True).prefetch_related(
            "lessons"
        ).first()
        if course is None:
            return error("Course not found.", status_code=404)
        data = CourseSerializer(course).data
        if request.user.is_authenticated:
            progress = CourseProgress.objects.filter(
                user=request.user, course=course
            ).first()
            data["progress"] = CourseProgressSerializer(progress).data if progress else None
        return Response(data)


class AcademyProgressView(AuthenticatedView):
    def get(self, request):
        progress = CourseProgress.objects.filter(user=request.user).select_related("course")
        return Response(
            {
                "progress": [
                    {
                        "course_id": item.course.stable_slug,
                        "completed_lessons": item.completed_lessons,
                        "bookmarked_lessons": item.bookmarked_lessons,
                        "last_accessed_at": item.last_accessed_at.isoformat()
                        if item.last_accessed_at else None,
                        "completed_at": item.completed_at.isoformat()
                        if item.completed_at else None,
                        "certificate_issued_at": item.certificate_issued_at.isoformat()
                        if item.certificate_issued_at else None,
                    }
                    for item in progress
                ]
            }
        )

    def post(self, request):
        course_id = request.data.get("course_id") or request.data.get("course_slug")
        if not course_id:
            return error("course_id is required.")
        try:
            progress = academy_service.update_progress(
                request.user,
                course_id,
                completed_lessons=request.data.get("completed_lessons") or [],
                bookmarked_lessons=request.data.get("bookmarked_lessons") or [],
                merge=request.data.get("merge", True),
            )
        except ValueError as exc:
            return error(str(exc))
        return Response(
            {
                "course_id": course_id,
                "progress": CourseProgressSerializer(progress).data,
                "certificate": bool(progress.certificate_issued_at),
                "note": "Certificates indicate course completion, not an accredited qualification.",
            }
        )


class AcademyMergeProgressView(AuthenticatedView):
    def post(self, request):
        entries = request.data.get("progress") or []
        if not isinstance(entries, list):
            return error("progress must be a list of course entries.")
        return Response(
            {
                "results": academy_service.merge_anonymous_progress(request.user, entries),
                "note": "Only progress for existing stable course and lesson IDs is merged.",
            }
        )