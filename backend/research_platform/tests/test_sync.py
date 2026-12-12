import uuid

from rest_framework import status
from rest_framework.test import APITestCase

from research_platform.models import (
    Course,
    CourseProgress,
    Lesson,
    Manuscript,
    ResearchNote,
    SyncChange,
    SyncDevice,
)

from .helpers import PlatformTestCaseMixin, auth_client, make_project, make_user


class SyncTests(PlatformTestCaseMixin, APITestCase):
    def setUp(self):
        self.user, token = make_user("sync@example.com")
        self.client = auth_client(token)
        self.project = make_project(self.user, title="Sync project")

    def _push(self, changes, device_id="desktop-1"):
        return self.client.post(
            "/api/v1/sync/push/",
            {
                "project_id": str(self.project.id),
                "device_id": device_id,
                "changes": changes,
            },
            format="json",
        )

    def test_note_push_pull_and_idempotency(self):
        note_id = str(uuid.uuid4())
        change = {
            "client_change_id": "change-1",
            "entity_type": "note",
            "entity_id": note_id,
            "operation": "upsert",
            "payload": {"title": "Reading notes", "content": "An important observation."},
        }
        first = self._push([change])
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(first.data["applied"], 1)
        self.assertEqual(first.data["results"][0]["status"], "applied")
        note = ResearchNote.objects.get(pk=note_id)
        self.assertEqual(note.title, "Reading notes")
        self.assertEqual(note.author_id, self.user.id)
        self.assertEqual(SyncDevice.objects.filter(user=self.user).count(), 1)

        # Replaying the same client change is a no-op, not a duplicate note.
        replay = self._push([change])
        self.assertEqual(replay.data["applied"], 1)
        self.assertEqual(ResearchNote.objects.count(), 1)
        self.assertEqual(SyncChange.objects.count(), 1)

        pull = self.client.get(
            f"/api/v1/sync/pull/?project_id={self.project.id}"
        )
        self.assertEqual(pull.status_code, status.HTTP_200_OK)
        self.assertEqual(len(pull.data["changes"]), 1)
        self.assertIn("never remove local files", pull.data["deletion_policy"])

    def test_stale_base_version_produces_visible_conflict(self):
        note_id = str(uuid.uuid4())
        self._push(
            [
                {
                    "client_change_id": "change-1",
                    "entity_type": "note",
                    "entity_id": note_id,
                    "payload": {"title": "First", "content": "A"},
                }
            ]
        )
        conflict = self._push(
            [
                {
                    "client_change_id": "change-2",
                    "entity_type": "note",
                    "entity_id": note_id,
                    "payload": {"title": "Second", "content": "B"},
                    "base_version": 0,
                }
            ]
        )
        self.assertEqual(conflict.status_code, status.HTTP_200_OK)
        self.assertEqual(conflict.data["results"][0]["status"], "conflict")
        self.assertIn("server_snapshot", conflict.data["results"][0]["conflict"])
        note = ResearchNote.objects.get(pk=note_id)
        self.assertEqual(note.title, "First")
        self.assertEqual(
            SyncChange.objects.filter(status=SyncChange.STATUS_CONFLICT).count(), 1
        )

    def test_manuscript_sync_uses_versioned_checkpoints(self):
        response = self.client.post(
            "/api/v1/manuscripts/",
            {"project_id": str(self.project.id), "title": "Synced manuscript"},
            format="json",
        )
        manuscript_id = response.data["id"]
        applied = self._push(
            [
                {
                    "client_change_id": "ms-1",
                    "entity_type": "manuscript",
                    "entity_id": manuscript_id,
                    "operation": "upsert",
                    "payload": {
                        "plain_text": "Synced content from desktop.",
                        "editor_content": {"type": "doc", "content": []},
                        "base_version": 1,
                        "checkpoint_name": "Desktop checkpoint",
                    },
                }
            ]
        )
        self.assertEqual(applied.data["results"][0]["status"], "applied")
        self.assertEqual(applied.data["results"][0]["server_version"], 2)
        manuscript = Manuscript.objects.get(pk=manuscript_id)
        self.assertEqual(manuscript.current_version.version_number, 2)
        conflict = self._push(
            [
                {
                    "client_change_id": "ms-2",
                    "entity_type": "manuscript",
                    "entity_id": manuscript_id,
                    "payload": {
                        "plain_text": "Stale overwrite",
                        "base_version": 1,
                    },
                }
            ]
        )
        self.assertEqual(conflict.data["results"][0]["status"], "conflict")
        manuscript.refresh_from_db()
        self.assertNotEqual(manuscript.current_version.plain_text, "Stale overwrite")

    def test_course_progress_sync(self):
        course = Course.objects.create(stable_slug="sync-course", title="Sync course")
        Lesson.objects.create(course=course, stable_slug="l1", title="Lesson 1")
        response = self._push(
            [
                {
                    "client_change_id": "course-1",
                    "entity_type": "course_progress",
                    "entity_id": str(uuid.uuid4()),
                    "payload": {
                        "course_id": "sync-course",
                        "completed_lessons": ["l1"],
                    },
                }
            ]
        )
        self.assertEqual(response.data["results"][0]["status"], "applied")
        progress = CourseProgress.objects.get(user=self.user, course=course)
        self.assertEqual(progress.completed_lessons, ["l1"])

    def test_unknown_entity_is_rejected_per_change(self):
        response = self._push(
            [
                {
                    "client_change_id": "bad-1",
                    "entity_type": "not-a-thing",
                    "entity_id": str(uuid.uuid4()),
                    "payload": {},
                }
            ]
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["results"][0]["status"], "rejected")

    def test_device_revocation_endpoint(self):
        self._push(
            [
                {
                    "client_change_id": "c",
                    "entity_type": "note",
                    "entity_id": str(uuid.uuid4()),
                    "payload": {"title": "N"},
                }
            ]
        )
        device = SyncDevice.objects.get(user=self.user)
        response = self.client.post(f"/api/v1/sync/devices/{device.id}/revoke/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        device.refresh_from_db()
        self.assertIsNotNone(device.revoked_at)