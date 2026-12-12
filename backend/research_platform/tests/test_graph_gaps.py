from rest_framework import status
from rest_framework.test import APITestCase

from research_platform.models import (
    GapReport,
    KnowledgeEntity,
    KnowledgeRelation,
    LibraryItem,
    Paper,
)
from research_platform.services.graph import expand_graph, sync_project_graph

from .helpers import (
    PlatformTestCaseMixin,
    auth_client,
    make_indexed_document,
    make_paper,
    make_project,
    make_user,
)

LIMITATION = "A limitation of this study is the lack of longitudinal evidence."

TEXT_A = f"""Retrieval Augmented Generation Evaluation

Abstract
We evaluate retrieval augmented generation and language model accuracy in
scientific question answering over a benchmark.

1 Introduction
Retrieval augmented generation is widely studied.

2 Methods
We used an experiment with a retrieval corpus and a language model.

3 Results
We find that retrieval augmentation improves accuracy in the benchmark.

4 Discussion
{LIMITATION}

5 Conclusion
Retrieval augmentation is promising.
"""

TEXT_B = f"""Hybrid Retrieval Systems

Abstract
We compare hybrid retrieval with dense retrieval for language model question
answering in scientific search.

1 Introduction
Hybrid retrieval systems combine sparse and dense search.

2 Methods
We ran an experiment on a retrieval corpus using a language model.

3 Results
We find that hybrid retrieval improves accuracy in the benchmark.

4 Discussion
{LIMITATION}

5 Conclusion
Hybrid retrieval is useful.
"""


class KnowledgeGraphTests(PlatformTestCaseMixin, APITestCase):
    def setUp(self):
        self.user, token = make_user("graph@example.com")
        self.client = auth_client(token)
        self.project = make_project(self.user, title="Graph project", research_domain="retrieval")
        self.paper_a = make_paper(
            "Retrieval Augmented Generation Evaluation", doi="10.1/graph-a",
            publication_year=2022, keywords=["retrieval", "language model"],
            citation_count=20,
        )
        self.paper_b = make_paper(
            "Hybrid Retrieval Systems", doi="10.1/graph-b",
            publication_year=2024, keywords=["retrieval", "hybrid search"],
            citation_count=5,
        )
        for paper, text, filename in (
            (self.paper_a, TEXT_A, "a.txt"),
            (self.paper_b, TEXT_B, "b.txt"),
        ):
            LibraryItem.objects.create(user=self.user, project=self.project, paper=paper)
            document = make_indexed_document(self.project, self.user, text, filename)
            document.paper = paper
            document.save(update_fields=["paper"])

    def test_graph_construction_and_lazy_expansion(self):
        counts = sync_project_graph(self.project)
        self.assertGreaterEqual(counts["entities"], 6)
        self.assertGreaterEqual(counts["relations"], 4)
        paper_entity = KnowledgeEntity.objects.get(
            project=self.project,
            entity_type=KnowledgeEntity.TYPE_PAPER,
            metadata__paper_id=str(self.paper_a.id),
        )
        expansion = expand_graph(self.project, entity_id=paper_entity.id)
        self.assertEqual(expansion["centre"], str(paper_entity.id))
        self.assertGreater(len(expansion["edges"]), 0)
        relation_types = {edge["type"] for edge in expansion["edges"]}
        self.assertIn("investigates", relation_types)
        for edge in expansion["edges"]:
            self.assertIn("provenance", edge)
            self.assertTrue(edge["provenance"])

    def test_graph_api_respects_project_scope(self):
        sync_project_graph(self.project)
        response = self.client.get(f"/api/v1/projects/{self.project.id}/graph/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("nodes", response.data)
        outsider, outsider_token = make_user("graph-outsider@example.com")
        outsider_client = auth_client(outsider_token)
        self.assertEqual(
            outsider_client.get(f"/api/v1/projects/{self.project.id}/graph/").status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_trends_report_corpus_and_coverage(self):
        response = self.client.get(f"/api/v1/projects/{self.project.id}/trends/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["corpus"]["papers"], 2)
        self.assertIn("coverage_warning", response.data["corpus"])
        years = [item["year"] for item in response.data["publication_volume_by_year"]]
        self.assertEqual(years, [2022, 2024])
        topics = {item["topic"] for item in response.data["topic_frequency"]}
        self.assertIn("retrieval", topics)

    def test_foundational_papers_are_labelled_signals(self):
        response = self.client.get(
            f"/api/v1/projects/{self.project.id}/foundational-papers/"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["papers"]), 2)
        self.assertIn("not a measure of research quality", response.data["note"])
        self.assertIn("signals", response.data["papers"][0])

    def test_gap_report_uses_supporting_studies_and_hypothesis_label(self):
        response = self.client.post(
            f"/api/v1/projects/{self.project.id}/gaps/",
            {"domain": "retrieval", "query": "retrieval limitations"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        report = GapReport.objects.get(pk=response.data["id"])
        self.assertGreaterEqual(len(report.candidate_gaps), 1)
        gap = report.candidate_gaps[0]
        self.assertEqual(gap["label"], "hypothesis_for_investigation")
        self.assertGreaterEqual(len(gap["supporting_studies"]), 2)
        self.assertTrue(gap["supporting_passages"])
        self.assertIn("not evidence that no study exists", report.corpus["coverage_warning"])
        self.assertEqual(report.status, GapReport.STATUS_DRAFT)

        updated = self.client.patch(
            f"/api/v1/gaps/{report.id}/",
            {"status": "reviewed", "reviewer_notes": "Checked against library."},
            format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data["status"], "reviewed")

    def test_saved_graph_view_and_export(self):
        sync_project_graph(self.project)
        save = self.client.post(
            f"/api/v1/projects/{self.project.id}/graph/views/",
            {"name": "Retrieval neighbourhood", "configuration": {"depth": 2}},
            format="json",
        )
        self.assertEqual(save.status_code, status.HTTP_201_CREATED)
        listed = self.client.get(f"/api/v1/projects/{self.project.id}/graph/views/")
        self.assertEqual(listed.data["count"], 1)
        export = self.client.get(f"/api/v1/projects/{self.project.id}/graph/export/")
        self.assertEqual(export.status_code, status.HTTP_200_OK)
        self.assertIn("entities", export.data)
        self.assertIn("relations", export.data)
        self.assertIn("regenerable", export.data["provenance_note"])