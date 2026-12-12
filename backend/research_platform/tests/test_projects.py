from rest_framework import status
from rest_framework.test import APITestCase

from research_platform.models import (
    ProjectMembership,
    ResearchNote,
    ResearchProject,
    ResearchQuestion,
    ResearchTask,
)

from .helpers import PlatformTestCaseMixin, auth_client, make_project, make_user


class ProjectWorkspaceTests(PlatformTestCaseMixin, APITestCase):
    def setUp(self):
        self.owner, self.owner_token = make_user("owner@example.com")
        self.editor, self.editor_token = make_user("editor@example.com")
        self.viewer, self.viewer_token = make_user("viewer@example.com")
        self.outsider, self.outsider_token = make_user("outsider@example.com")
        self.owner_client = auth_client(self.owner_token)
        self.editor_client = auth_client(self.editor_token)
        self.viewer_client = auth_client(self.viewer_token)
        self.outsider_client = auth_client(self.outsider_token)

    def _create_project(self, client=None, title="A research project"):
        response = (client or self.owner_client).post(
            "/api/v1/projects/",
            {
                "title": title,
                "description": "Investigating retrieval systems.",
                "research_domain": "Computer science",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return response.data

    def _add_member(self, project_id, email, role):
        response = self.owner_client.post(
            f"/api/v1/projects/{project_id}/members/",
            {"email": email, "role": role},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_create_list_and_isolation(self):
        project = self._create_project()
        self.assertEqual(project["role"], "owner")
        listing = self.owner_client.get("/api/v1/projects/")
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(listing.data["count"], 1)
        self.assertEqual(self.outsider_client.get("/api/v1/projects/").data["count"], 0)
        detail = self.outsider_client.get(f"/api/v1/projects/{project['id']}/")
        self.assertEqual(detail.status_code, status.HTTP_404_NOT_FOUND)

    def test_role_permissions_are_enforced_server_side(self):
        project = self._create_project()
        self._add_member(project["id"], "editor@example.com", "editor")
        self._add_member(project["id"], "viewer@example.com", "viewer")

        task = {
            "title": "Screen the first 50 papers",
            "priority": "high",
        }
        editor_response = self.editor_client.post(
            f"/api/v1/projects/{project['id']}/tasks/", task, format="json"
        )
        self.assertEqual(editor_response.status_code, status.HTTP_201_CREATED)
        viewer_response = self.viewer_client.post(
            f"/api/v1/projects/{project['id']}/tasks/", task, format="json"
        )
        self.assertEqual(viewer_response.status_code, status.HTTP_403_FORBIDDEN)
        outsider_response = self.outsider_client.post(
            f"/api/v1/projects/{project['id']}/tasks/", task, format="json"
        )
        self.assertEqual(outsider_response.status_code, status.HTTP_404_NOT_FOUND)

        # Viewers can read.
        self.assertEqual(
            self.viewer_client.get(f"/api/v1/projects/{project['id']}/tasks/").status_code,
            status.HTTP_200_OK,
        )

    def test_only_owner_manages_members_and_deletes(self):
        project = self._create_project()
        self._add_member(project["id"], "editor@example.com", "editor")
        response = self.editor_client.post(
            f"/api/v1/projects/{project['id']}/members/",
            {"email": "viewer@example.com", "role": "viewer"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        delete = self.editor_client.delete(f"/api/v1/projects/{project['id']}/")
        self.assertEqual(delete.status_code, status.HTTP_403_FORBIDDEN)
        delete = self.owner_client.delete(f"/api/v1/projects/{project['id']}/")
        self.assertEqual(delete.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(ResearchProject.objects.filter(pk=project["id"]).exists())

    def test_archive_restore_and_duplicate(self):
        project = self._create_project()
        ResearchQuestion.objects.create(project_id=project["id"], question="Does it work?")
        task = ResearchTask.objects.create(project_id=project["id"], title="Pilot")
        ResearchNote.objects.create(
            project_id=project["id"], author=self.owner, title="Idea", content="Test"
        )
        archived = self.owner_client.post(f"/api/v1/projects/{project['id']}/archive/")
        self.assertEqual(archived.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(archived.data["archived_at"])
        restored = self.owner_client.post(f"/api/v1/projects/{project['id']}/restore/")
        self.assertIsNone(restored.data["archived_at"])

        duplicate = self.owner_client.post(f"/api/v1/projects/{project['id']}/duplicate/")
        self.assertEqual(duplicate.status_code, status.HTTP_201_CREATED)
        self.assertNotEqual(duplicate.data["id"], project["id"])
        self.assertEqual(duplicate.data["role"], "owner")
        new_project = ResearchProject.objects.get(pk=duplicate.data["id"])
        self.assertEqual(new_project.research_questions.count(), 1)
        self.assertEqual(new_project.tasks.count(), 1)
        self.assertEqual(new_project.notes.count(), 1)

    def test_activity_timeline_records_actions(self):
        project = self._create_project()
        self.owner_client.post(
            f"/api/v1/projects/{project['id']}/questions/",
            {"question": "What is the effect?"},
            format="json",
        )
        activity = self.owner_client.get(f"/api/v1/projects/{project['id']}/activity/")
        self.assertEqual(activity.status_code, status.HTTP_200_OK)
        actions = [item["action"] for item in activity.data["results"]]
        self.assertIn("project.created", actions)
        self.assertIn("question.created", actions)

    def test_dashboard_counts(self):
        project = self._create_project()
        ResearchQuestion.objects.create(project_id=project["id"], question="Q1")
        ResearchTask.objects.create(project_id=project["id"], title="T1", status="todo")
        response = self.owner_client.get(f"/api/v1/projects/{project['id']}/dashboard/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["counts"]["questions"], 1)
        self.assertEqual(response.data["counts"]["tasks"], 1)
        global_dashboard = self.owner_client.get("/api/v1/dashboard/")
        self.assertEqual(global_dashboard.status_code, status.HTTP_200_OK)
        self.assertEqual(global_dashboard.data["projects"]["active"], 1)

    def test_invitation_acceptance_requires_matching_email(self):
        project = self._create_project()
        response = self.owner_client.post(
            f"/api/v1/projects/{project['id']}/invitations/",
            {"email": "viewer@example.com", "role": "viewer"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        # The raw token is emailed; retrieve the stored hash's row and reissue a
        # token through the same path for the test.
        from research_platform.models import ProjectInvitation
        from research_platform.services.collaboration_tokens import issue_project_invitation

        invitation = ProjectInvitation.objects.get(pk=response.data["id"])
        raw = issue_project_invitation(invitation)
        wrong_user = self.outsider_client.post(
            f"/api/v1/invitations/{raw}/accept/", {}, format="json"
        )
        self.assertEqual(wrong_user.status_code, status.HTTP_403_FORBIDDEN)
        accepted = self.viewer_client.post(
            f"/api/v1/invitations/{raw}/accept/", {}, format="json"
        )
        self.assertEqual(accepted.status_code, status.HTTP_200_OK)
        self.assertTrue(
            ProjectMembership.objects.filter(
                project_id=project["id"], user=self.viewer, status="active"
            ).exists()
        )