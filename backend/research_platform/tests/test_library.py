from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.test import APITestCase

from research_platform.models import (
    Annotation,
    Collection,
    DocumentPage,
    DocumentPassage,
    LibraryItem,
    Paper,
    ResearchDocument,
)

from .helpers import PlatformTestCaseMixin, auth_client, make_project, make_user

TEXT = """Hybrid Retrieval for Scientific Question Answering

Abstract
This paper evaluates hybrid retrieval for scientific question answering. We
compare sparse and dense retrieval across a benchmark of research questions and
report accuracy and retrieval quality for each configuration.

1 Introduction
Question answering systems need evidence from scientific literature.

2 Methods
We conducted an experiment comparing BM25 with dense retrieval over 500 papers.

3 Results
We find that hybrid retrieval improves answer accuracy compared with dense-only
retrieval in this benchmark.

4 Discussion
A limitation of this study is the limited number of annotators.

5 Conclusion
Hybrid retrieval is useful for scientific question answering.
"""


class LibraryTests(PlatformTestCaseMixin, APITestCase):
    def setUp(self):
        self.user, token = make_user("librarian@example.com")
        self.client = auth_client(token)
        self.project = make_project(self.user)

    def _upload(self, text=TEXT, filename="paper.txt"):
        upload = SimpleUploadedFile(filename, text.encode("utf-8"), content_type="text/plain")
        return self.client.post(
            "/api/v1/library/documents/",
            {"file": upload, "project_id": str(self.project.id)},
            format="multipart",
        )

    def test_upload_ingestion_creates_pages_passages_and_paper(self):
        response = self._upload()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        document = ResearchDocument.objects.get(pk=response.data["document"]["id"])
        self.assertEqual(document.processing_status, ResearchDocument.STATUS_COMPLETED)
        self.assertIsNotNone(document.paper)
        self.assertEqual(document.paper.canonical_title, "Hybrid Retrieval for Scientific Question Answering")
        self.assertGreater(document.pages.count(), 0)
        self.assertGreater(document.passages.count(), 0)
        self.assertTrue(DocumentPage.objects.filter(document=document).exists())
        self.assertTrue(DocumentPassage.objects.filter(document=document).exists())
        structure = document.structure
        self.assertTrue(any(section["title"].lower() == "results" for section in structure["sections"]))

        detail = self.client.get(f"/api/v1/library/documents/{document.id}/")
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data["download_url"], f"/api/v1/library/documents/{document.id}/download/")
        download = self.client.get(f"/api/v1/library/documents/{document.id}/download/")
        self.assertEqual(download.status_code, status.HTTP_200_OK)
        pages = self.client.get(f"/api/v1/library/documents/{document.id}/pages/")
        self.assertEqual(pages.status_code, status.HTTP_200_OK)
        passages = self.client.get(f"/api/v1/library/documents/{document.id}/passages/")
        self.assertEqual(passages.status_code, status.HTTP_200_OK)

    def test_duplicate_upload_is_rejected_by_hash(self):
        first = self._upload()
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        second = self._upload()
        self.assertEqual(second.status_code, status.HTTP_409_CONFLICT)
        self.assertTrue(second.data["duplicate"])
        self.assertEqual(ResearchDocument.objects.filter(project=self.project).count(), 1)

    def test_unsupported_file_type_is_rejected(self):
        upload = SimpleUploadedFile("malware.exe", b"MZ", content_type="application/octet-stream")
        response = self.client.post(
            "/api/v1/library/documents/",
            {"file": upload, "project_id": str(self.project.id)},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_library_search_and_annotations(self):
        response = self._upload()
        document_id = response.data["document"]["id"]
        search = self.client.get("/api/v1/library/search/?q=hybrid retrieval")
        self.assertEqual(search.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(search.data["results"]), 1)
        self.assertEqual(search.data["results"][0]["document_id"], document_id)

        annotation = self.client.post(
            f"/api/v1/library/documents/{document_id}/annotations/",
            {
                "page_number": 1,
                "selected_text": "Hybrid retrieval is useful",
                "annotation_type": "highlight",
                "color": "yellow",
                "content": "Key conclusion",
            },
            format="json",
        )
        self.assertEqual(annotation.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Annotation.objects.filter(user=self.user).count(), 1)
        listed = self.client.get(f"/api/v1/library/documents/{document_id}/annotations/")
        self.assertEqual(listed.data["count"], 1)

        other_user, other_token = make_user("other-lib@example.com")
        other = auth_client(other_token)
        forbidden = other.get(f"/api/v1/library/documents/{document_id}/download/")
        self.assertEqual(forbidden.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            other.get(f"/api/v1/library/documents/{document_id}/annotations/").status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_bibtex_import_and_library_item(self):
        content = """
        @article{smith2021,
          title = {Retrieval Augmented Generation},
          author = {Smith, Jane and Doe, John},
          year = {2021},
          journal = {Journal of Retrieval},
          doi = {10.5555/rag.2021},
          abstract = {A study of retrieval augmented generation.}
        }
        """
        response = self.client.post(
            "/api/v1/library/import/",
            {"format": "bibtex", "content": content, "project_id": str(self.project.id)},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(LibraryItem.objects.filter(user=self.user).count(), 1)
        paper = Paper.objects.get(doi="10.5555/rag.2021")
        self.assertEqual(paper.publication_year, 2021)
        self.assertEqual(paper.authorships.count(), 2)
        self.assertEqual(paper.authorships.first().author.canonical_name, "Jane Smith")

    def test_doi_import_uses_provider_and_records_provenance(self):
        item = {
            "provider": "crossref",
            "provider_id": "10.7777/doi.2023",
            "title": "A DOI imported paper",
            "abstract": "Abstract",
            "publication_year": 2023,
            "authors": [{"name": "Ada Lovelace", "affiliations": []}],
            "doi": "10.7777/doi.2023",
            "url": "https://doi.org/10.7777/doi.2023",
            "venue": "Journal",
            "publication_type": "journal-article",
            "keywords": [],
            "raw": {"DOI": "10.7777/doi.2023"},
        }
        with mock.patch(
            "research_platform.views.library_views.providers.fetch_paper",
            return_value=item,
        ):
            response = self.client.post(
                "/api/v1/library/import/",
                {"format": "doi", "doi": "10.7777/doi.2023", "project_id": str(self.project.id)},
                format="json",
            )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        paper = Paper.objects.get(doi="10.7777/doi.2023")
        self.assertEqual(paper.source_records.count(), 1)
        self.assertEqual(paper.source_records.first().provider, "crossref")

    def test_collection_crud(self):
        response = self.client.post(
            "/api/v1/library/collections/",
            {"name": "Core papers", "project_id": str(self.project.id)},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        collection_id = response.data["id"]
        listed = self.client.get("/api/v1/library/collections/")
        self.assertEqual(listed.data["count"], 1)
        deleted = self.client.delete(f"/api/v1/library/collections/{collection_id}/")
        self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)