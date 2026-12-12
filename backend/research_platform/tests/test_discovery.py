import json
from datetime import datetime, timezone
from unittest import mock

from rest_framework import status
from rest_framework.test import APITestCase

from research_platform.models import LibraryItem, Notification, Paper, SavedSearch, SearchRun
from research_platform.services import providers
from research_platform.services.alerts import run_saved_search

from .helpers import PlatformTestCaseMixin, auth_client, make_project, make_user


class FakeResponse:
    def __init__(self, payload=None, text="", status_code=200):
        self._payload = payload or {}
        self.text = text
        self.status_code = status_code

    def json(self):
        return self._payload


OPENALEX_PAYLOAD = {
    "meta": {"next_cursor": None},
    "results": [
        {
            "id": "https://openalex.org/W123",
            "title": "Adaptive Retrieval for Research Questions",
            "abstract_inverted_index": {
                "Retrieval": [0],
                "augmentation": [1],
                "improves": [2],
                "answers": [3],
            },
            "publication_year": 2024,
            "doi": "https://doi.org/10.9999/adaptive.2024",
            "authorships": [
                {"author": {"display_name": "Ada Lovelace"}, "institutions": []}
            ],
            "primary_location": {"source": {"display_name": "Journal of Retrieval"}},
            "cited_by_count": 12,
            "open_access": {"is_oa": True},
            "type": "article",
            "concepts": [{"display_name": "Retrieval"}],
            "referenced_works": [],
        }
    ],
}

DOAJ_PAYLOAD = {
    "total": 1,
    "results": [
        {
            "id": "doaj-1",
            "bibjson": {
                "title": "Adaptive Retrieval for Research Questions",
                "abstract": "A duplicate record from DOAJ.",
                "year": "2024",
                "author": [{"name": "Ada Lovelace"}],
                "identifier": [{"type": "doi", "id": "10.9999/adaptive.2024"}],
                "journal": {"title": "Journal of Retrieval"},
                "keywords": ["retrieval"],
            },
        }
    ],
}

ARXIV_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2401.00001v1</id>
    <published>2024-01-01T00:00:00Z</published>
    <title>Adaptive Retrieval for Research</title>
    <summary>We study adaptive retrieval.</summary>
    <author><name>Ada Lovelace</name></author>
    <arxiv:doi>10.9999/adaptive.2024</arxiv:doi>
    <link title="pdf" href="https://arxiv.org/pdf/2401.00001"/>
    <category term="cs.IR"/>
  </entry>
</feed>"""


class DiscoveryTests(PlatformTestCaseMixin, APITestCase):
    def setUp(self):
        self.user, token = make_user("discovery@example.com")
        self.client = auth_client(token)
        self.project = make_project(self.user)

    def test_multi_provider_search_deduplicates_and_preserves_sources(self):
        def fake_get(url, **kwargs):
            if "openalex.org" in url:
                return FakeResponse(OPENALEX_PAYLOAD)
            if "doaj.org" in url:
                return FakeResponse(DOAJ_PAYLOAD)
            raise AssertionError(url)

        with mock.patch("research_platform.services.providers.http_get", side_effect=fake_get):
            response = self.client.post(
                "/api/v1/discovery/search/",
                {
                    "query": "adaptive retrieval",
                    "providers": ["openalex", "doaj"],
                    "project_id": str(self.project.id),
                },
                format="json",
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["duplicate_count"], 1)
        result = response.data["results"][0]
        self.assertEqual(result["doi"], "10.9999/adaptive.2024")
        self.assertEqual({source["provider"] for source in result["sources"]}, {"openalex", "doaj"})
        self.assertIn("ranking", result)
        self.assertEqual(SearchRun.objects.count(), 1)
        self.assertTrue(all(s["ok"] for s in response.data["provider_status"].values()))

    def test_provider_failure_does_not_hide_other_results(self):
        def fake_get(url, **kwargs):
            if "openalex.org" in url:
                return FakeResponse(OPENALEX_PAYLOAD)
            raise providers.ProviderError("upstream unavailable", status_code=503)

        with mock.patch("research_platform.services.providers.http_get", side_effect=fake_get):
            response = self.client.post(
                "/api/v1/discovery/search/",
                {"query": "adaptive retrieval", "providers": ["openalex", "doaj"]},
                format="json",
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertIn("doaj", response.data["failed_providers"])
        self.assertFalse(response.data["provider_status"]["doaj"]["ok"])
        self.assertTrue(response.data["provider_status"]["openalex"]["ok"])

    def test_search_with_import_creates_library_items(self):
        with mock.patch(
            "research_platform.services.providers.http_get",
            return_value=FakeResponse(OPENALEX_PAYLOAD),
        ):
            response = self.client.post(
                "/api/v1/discovery/search/",
                {
                    "query": "adaptive retrieval",
                    "providers": ["openalex"],
                    "project_id": str(self.project.id),
                    "import_to_library": True,
                },
                format="json",
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["imported_paper_ids"]), 1)
        self.assertEqual(Paper.objects.count(), 1)
        self.assertEqual(LibraryItem.objects.filter(user=self.user).count(), 1)
        paper = Paper.objects.first()
        self.assertEqual(paper.source_records.count(), 1)
        self.assertEqual(paper.authorships.first().author.canonical_name, "Ada Lovelace")

    def test_arxiv_parser(self):
        items = providers.ArxivProvider()._parse(ARXIV_XML)
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item.arxiv_id, "2401.00001")
        self.assertEqual(item.doi, "10.9999/adaptive.2024")
        self.assertEqual(item.publication_year, 2024)
        self.assertEqual(item.authors[0]["name"], "Ada Lovelace")
        self.assertTrue(item.open_access)

    def test_ranking_is_reproducible_and_not_citation_only(self):
        items = [
            {"title": "Adaptive retrieval", "abstract": "", "citation_count": 0, "publication_year": 2024},
            {"title": "Unrelated", "abstract": "", "citation_count": 1000, "publication_year": 2024},
        ]
        ranked, config = providers.rank_items(items, "adaptive retrieval")
        self.assertEqual(ranked[0]["title"], "Adaptive retrieval")
        self.assertIn("weights", config)
        ranked_again, _ = providers.rank_items(list(reversed(items)), "adaptive retrieval")
        self.assertEqual(ranked_again[0]["title"], "Adaptive retrieval")

    def test_saved_search_alert_notifies_only_new_papers(self):
        saved = SavedSearch.objects.create(
            user=self.user,
            project=self.project,
            title="Adaptive retrieval alert",
            query="adaptive retrieval",
            providers=["openalex"],
        )
        self.assertTrue(saved.alerts_enabled)
        with mock.patch(
            "research_platform.services.providers.search_and_rank",
            return_value={
                "items": OPENALEX_PAYLOAD["results"],
                "provider_status": {"openalex": {"ok": True}},
                "ranking_config": {"weights": {}},
                "duplicate_count": 0,
            },
        ), mock.patch(
            "research_platform.services.providers.http_get",
            return_value=FakeResponse(OPENALEX_PAYLOAD),
        ):
            first = run_saved_search(saved)
        self.assertEqual(first["new_count"], 1)
        self.assertEqual(Notification.objects.filter(user=self.user).count(), 1)
        with mock.patch(
            "research_platform.services.providers.http_get",
            return_value=FakeResponse(OPENALEX_PAYLOAD),
        ):
            # The same paper is now in the library, so it is not "new" again.
            LibraryItem.objects.create(
                user=self.user, project=self.project, paper=Paper.objects.first()
            )
            second = run_saved_search(saved)
        self.assertEqual(second["new_count"], 0)

    def test_unknown_provider_is_rejected(self):
        response = self.client.post(
            "/api/v1/discovery/search/",
            {"query": "test", "providers": ["not-a-provider"]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_provider_status_lists_configuration(self):
        response = self.client.get("/api/v1/discovery/providers/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("openalex", response.data["providers"])
        self.assertIn("core", response.data["providers"])