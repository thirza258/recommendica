from django.core.management import call_command
from rest_framework import status
from rest_framework.test import APITestCase

from research_platform.models import Course, CourseProgress
from research_platform.services.academy import sync_catalog

from .helpers import PlatformTestCaseMixin, anon_client, auth_client, make_user

CATALOG = [
    {
        "id": "create-research",
        "title": "Create your first research project",
        "category": "Foundations",
        "description": "Turn a topic into a research question.",
        "lessons": [
            {"id": "research-question", "title": "Research questions", "minutes": 6},
            {"id": "literature-review", "title": "Literature review", "minutes": 7},
        ],
    },
    {
        "id": "statistics-essentials",
        "title": "Make sense of statistics",
        "category": "Data & statistics",
        "description": "Descriptive and inferential statistics.",
        "lessons": [
            {"id": "descriptive", "title": "Descriptive statistics", "minutes": 5},
        ],
    },
]


class AcademyTests(PlatformTestCaseMixin, APITestCase):
    def setUp(self):
        sync_catalog(CATALOG)
        self.user, token = make_user("learner@example.com")
        self.client = auth_client(token)

    def test_catalogue_is_public_and_preserves_stable_ids(self):
        response = anon_client().get("/api/v1/academy/courses/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [course["id"] for course in response.data["courses"]]
        self.assertEqual(ids, ["create-research", "statistics-essentials"])
        first = response.data["courses"][0]
        self.assertEqual([lesson["id"] for lesson in first["lessons"]], ["research-question", "literature-review"])
        self.assertIn("not accredited", response.data["note"])
        # Re-syncing does not duplicate stable records.
        sync_catalog(CATALOG)
        self.assertEqual(Course.objects.count(), 2)
        self.assertEqual(Course.objects.get(stable_slug="create-research").lessons.count(), 2)

    def test_progress_is_server_side_and_issues_certificate(self):
        response = self.client.post(
            "/api/v1/academy/progress/",
            {
                "course_id": "create-research",
                "completed_lessons": ["research-question"],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["progress"]["completed_lessons"], ["research-question"])
        self.assertFalse(response.data["certificate"])
        progress = CourseProgress.objects.get(user=self.user)
        self.assertEqual(progress.completed_lessons, ["research-question"])

        completion = self.client.post(
            "/api/v1/academy/progress/",
            {
                "course_id": "create-research",
                "completed_lessons": ["research-question", "literature-review", "unknown-lesson"],
            },
            format="json",
        )
        self.assertTrue(completion.data["certificate"])
        progress.refresh_from_db()
        self.assertEqual(
            progress.completed_lessons, ["literature-review", "research-question"]
        )
        self.assertIsNotNone(progress.completed_at)
        self.assertIsNotNone(progress.certificate_issued_at)

    def test_anonymous_progress_can_be_merged(self):
        response = self.client.post(
            "/api/v1/academy/progress/merge/",
            {
                "progress": [
                    {
                        "course_id": "create-research",
                        "completed_lessons": ["research-question"],
                        "bookmarked_lessons": ["literature-review"],
                    },
                    {"course_id": "missing-course", "completed_lessons": ["x"]},
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        statuses = {item["course_id"]: item["status"] for item in response.data["results"]}
        self.assertEqual(statuses["create-research"], "merged")
        self.assertEqual(statuses["missing-course"], "skipped")
        progress = CourseProgress.objects.get(user=self.user)
        self.assertEqual(progress.completed_lessons, ["research-question"])
        self.assertEqual(progress.bookmarked_lessons, ["literature-review"])

    def test_sync_academy_command_loads_export(self):
        call_command("sync_academy")
        self.assertGreaterEqual(Course.objects.count(), 10)
        self.assertGreaterEqual(
            sum(course.lessons.count() for course in Course.objects.all()), 60
        )