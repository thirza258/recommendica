from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.test import APITestCase

from research_platform.models import (
    AuditEvent,
    Dataset,
    Manuscript,
    ProjectMembership,
    ResearchConversation,
    ResearchDocument,
    ResearchMessage,
    ResearchProject,
    SystematicReview,
)

from .helpers import (
    PlatformTestCaseMixin,
    anon_client,
    auth_client,
    make_document,
    make_project,
    make_user,
)


class SecurityTests(PlatformTestCaseMixin, APITestCase):
    def setUp(self):
        self.owner, owner_token = make_user("security-owner@example.com")
        self.viewer, viewer_token = make_user("security-viewer@example.com")
        self.outsider, outsider_token = make_user("security-outsider@example.com")
        self.owner_client = auth_client(owner_token)
        self.viewer_client = auth_client(viewer_token)
        self.outsider_client = auth_client(outsider_token)
        self.project = make_project(self.owner, title="Private project")
        ProjectMembership.objects.create(
            project=self.project, user=self.viewer, role=ProjectMembership.ROLE_VIEWER,
            status=ProjectMembership.STATUS_ACTIVE,
        )

    def test_private_project_resources_are_not_cross_project_accessible(self):
        other_project = make_project(self.outsider, title="Other project")
        dataset = Dataset.objects.create(project=self.project, name="Private data", created_by=self.owner)
        manuscript = Manuscript.objects.create(project=self.project, title="Private manuscript")
        review = SystematicReview.objects.create(project=self.project, title="Private review")
        self.assertEqual(
            self.outsider_client.get(f"/api/v1/datasets/{dataset.id}/").status_code, 404
        )
        self.assertEqual(
            self.outsider_client.get(f"/api/v1/manuscripts/{manuscript.id}/").status_code, 404
        )
        self.assertEqual(
            self.outsider_client.get(f"/api/v1/reviews/{review.id}/").status_code, 404
        )
        self.assertEqual(
            self.outsider_client.get(f"/api/v1/projects/{other_project.id}/dashboard/").status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.owner_client.get(f"/api/v1/projects/{other_project.id}/dashboard/").status_code,
            404,
        )

    def test_unauthenticated_access_is_rejected(self):
        anon = anon_client()
        for path in (
            "/api/v1/projects/",
            "/api/v1/library/",
            "/api/v1/reviews/",
            "/api/v1/manuscripts/",
            "/api/v1/sync/pull/",
            "/api/v1/dashboard/",
        ):
            self.assertEqual(anon.get(path).status_code, status.HTTP_401_UNAUTHORIZED, path)

    def test_documents_are_served_only_through_authenticated_route(self):
        upload = type("Upload", (), {})()
        from django.core.files.uploadedfile import SimpleUploadedFile

        file = SimpleUploadedFile("private.txt", b"Secret research content.", content_type="text/plain")
        response = self.owner_client.post(
            "/api/v1/library/documents/",
            {"file": file, "project_id": str(self.project.id)},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        document_id = response.data["document"]["id"]
        serialized = self.owner_client.get(f"/api/v1/library/documents/{document_id}/")
        self.assertNotIn("/private-media", str(serialized.data))
        self.assertNotIn("file", serialized.data)
        self.assertEqual(
            anon_client().get(f"/api/v1/library/documents/{document_id}/download/").status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            self.outsider_client.get(f"/api/v1/library/documents/{document_id}/download/").status_code,
            404,
        )
        # The media URL is deliberately not routed by Django.
        self.assertEqual(
            anon_client().get("/private-media-not-served/").status_code, 404
        )

    def test_viewer_cannot_upload_documents(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        file = SimpleUploadedFile("viewer.txt", b"Viewer upload", content_type="text/plain")
        response = self.viewer_client.post(
            "/api/v1/library/documents/",
            {"file": file, "project_id": str(self.project.id)},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(ResearchDocument.objects.count(), 0)

    def test_upload_filename_traversal_is_neutralised(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        file = SimpleUploadedFile("../../evil.txt", b"Content", content_type="text/plain")
        response = self.owner_client.post(
            "/api/v1/library/documents/",
            {"file": file, "project_id": str(self.project.id)},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        document = ResearchDocument.objects.get(pk=response.data["document"]["id"])
        self.assertEqual(document.original_filename, "evil.txt")
        self.assertNotIn("..", document.file.name)

    def test_project_audit_log_is_owner_only(self):
        created = self.owner_client.post(
            "/api/v1/projects/",
            {"title": "Audited project"},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        project_id = created.data["id"]
        ProjectMembership.objects.create(
            project_id=project_id, user=self.viewer,
            role=ProjectMembership.ROLE_VIEWER,
            status=ProjectMembership.STATUS_ACTIVE,
        )
        response = self.owner_client.get(f"/api/v1/audit/?project_id={project_id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        actions = [event["action"] for event in response.data["results"]]
        self.assertIn("project.created", actions)
        self.assertEqual(
            self.viewer_client.get(f"/api/v1/audit/?project_id={project_id}").status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_role_cannot_escalate_through_payload(self):
        response = self.viewer_client.post(
            f"/api/v1/projects/{self.project.id}/members/",
            {"email": "security-outsider@example.com", "role": "owner"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(
            ProjectMembership.objects.filter(project=self.project, user=self.outsider).exists()
        )

    def test_manuscript_export_requires_project_access(self):
        manuscript = Manuscript.objects.create(project=self.project, title="Private")
        self.assertEqual(
            self.outsider_client.get(
                f"/api/v1/manuscripts/{manuscript.id}/export/?format=pdf"
            ).status_code,
            404,
        )
        self.assertEqual(
            self.viewer_client.get(
                f"/api/v1/manuscripts/{manuscript.id}/export/?format=pdf"
            ).status_code,
            status.HTTP_200_OK,
        )

    def test_conversation_messages_are_private_to_their_author(self):
        reviewer, reviewer_token = make_user("security-reviewer@example.com")
        ProjectMembership.objects.create(
            project=self.project, user=reviewer, role=ProjectMembership.ROLE_REVIEWER,
            status=ProjectMembership.STATUS_ACTIVE,
        )
        reviewer_client = auth_client(reviewer_token)
        conversation = ResearchConversation.objects.create(project=self.project, user=self.owner)
        ResearchMessage.objects.create(
            conversation=conversation, role=ResearchMessage.ROLE_USER, content="Private question"
        )
        url = f"/api/v1/conversations/{conversation.id}/messages/"

        # A project role alone does not open another member's conversation.
        self.assertEqual(self.viewer_client.get(url).status_code, 404)
        self.assertEqual(reviewer_client.get(url).status_code, 404)
        self.assertEqual(
            reviewer_client.post(url, {"content": "Injected"}, format="json").status_code, 404
        )
        self.assertEqual(self.outsider_client.get(url).status_code, 404)
        self.assertFalse(conversation.messages.filter(content="Injected").exists())

        self.assertEqual(self.owner_client.get(url).status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.owner_client.post(url, {"content": "Follow-up"}, format="json").status_code,
            status.HTTP_201_CREATED,
        )

    def test_document_type_comes_from_the_extension_not_the_upload(self):
        upload = SimpleUploadedFile(
            "notes.txt", b"<script>alert(document.domain)</script>", content_type="text/html"
        )
        response = self.owner_client.post(
            "/api/v1/library/documents/",
            {"file": upload, "project_id": str(self.project.id)},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        document = ResearchDocument.objects.get(pk=response.data["document"]["id"])
        self.assertEqual(document.mime_type, "text/plain")

        download = self.owner_client.get(f"/api/v1/library/documents/{document.id}/download/")
        self.assertEqual(download["Content-Type"], "text/plain")
        self.assertEqual(download["X-Content-Type-Options"], "nosniff")
        self.assertIn("attachment", download["Content-Disposition"])

    def test_download_ignores_a_stored_type_from_before_the_allowlist(self):
        document = make_document(self.project, self.owner)
        ResearchDocument.objects.filter(pk=document.pk).update(mime_type="text/html")
        download = self.owner_client.get(f"/api/v1/library/documents/{document.id}/download/")
        self.assertEqual(download.status_code, status.HTTP_200_OK)
        self.assertEqual(download["Content-Type"], "text/plain")
