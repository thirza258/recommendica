import os

from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.test import APITestCase

from research_platform.models import ResearchDocument

from .helpers import (
    PlatformTestCaseMixin,
    anon_client,
    auth_client,
    make_project,
    make_user,
)

TEXT = """A short research note

Abstract
This document exists to test private storage and quotas in the platform. It
contains enough text for ingestion to produce a page and a passage.

1 Introduction
Research data must remain private.

2 Results
Private storage is removed when the owning project is deleted.
"""


class PlatformHealthAndStorageTests(PlatformTestCaseMixin, APITestCase):
    def setUp(self):
        self.user, token = make_user("storage@example.com")
        self.client = auth_client(token)
        self.project = make_project(self.user)

    def test_platform_health_reports_dependencies(self):
        response = anon_client().get("/api/v1/health/platform/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "ok")
        self.assertTrue(response.data["checks"]["database"]["ok"])
        self.assertTrue(response.data["checks"]["private_storage"]["ok"])
        self.assertIn("research_providers", response.data["checks"])
        self.assertIn("background_execution", response.data["checks"])

    def test_storage_quota_is_enforced(self):
        upload = SimpleUploadedFile("quota.txt", TEXT.encode("utf-8"), content_type="text/plain")
        with self.settings(PLATFORM_STORAGE_QUOTA_BYTES=10):
            response = self.client.post(
                "/api/v1/library/documents/",
                {"file": upload, "project_id": str(self.project.id)},
                format="multipart",
            )
        self.assertEqual(response.status_code, status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
        self.assertEqual(response.data["code"], "storage_quota_exceeded")
        self.assertFalse(ResearchDocument.objects.filter(uploaded_by=self.user).exists())

    def test_deleting_project_removes_private_files(self):
        upload = SimpleUploadedFile("project-file.txt", TEXT.encode("utf-8"), content_type="text/plain")
        response = self.client.post(
            "/api/v1/library/documents/",
            {"file": upload, "project_id": str(self.project.id)},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        document = ResearchDocument.objects.get(pk=response.data["document"]["id"])
        path = document.file.path
        self.assertTrue(os.path.exists(path))
        self.project.delete()
        self.assertFalse(os.path.exists(path))
        self.assertFalse(ResearchDocument.objects.filter(pk=document.id).exists())