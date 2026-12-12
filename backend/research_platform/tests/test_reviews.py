from rest_framework import status
from rest_framework.test import APITestCase

from research_platform.models import (
    DataExtraction,
    ProjectMembership,
    QualityAssessment,
    ReviewSearch,
    ReviewStudy,
    ScreeningDecision,
    SystematicReview,
)
from research_platform.services import reviews as review_service

from .helpers import PlatformTestCaseMixin, auth_client, make_paper, make_project, make_user


class SystematicReviewTests(PlatformTestCaseMixin, APITestCase):
    def setUp(self):
        self.owner, token = make_user("review-owner@example.com")
        self.reviewer1, token1 = make_user("reviewer1@example.com")
        self.reviewer2, token2 = make_user("reviewer2@example.com")
        self.client = auth_client(token)
        self.reviewer1_client = auth_client(token1)
        self.reviewer2_client = auth_client(token2)
        self.project = make_project(self.owner, title="SLR project")
        for user in (self.reviewer1, self.reviewer2):
            ProjectMembership.objects.create(
                project=self.project, user=user,
                role=ProjectMembership.ROLE_REVIEWER,
                status=ProjectMembership.STATUS_ACTIVE,
            )
        self.review = SystematicReview.objects.create(
            project=self.project,
            title="Retrieval systems review",
            created_by=self.owner,
            protocol={
                "inclusion_criteria": ["retrieval augmented generation", "language model"],
                "exclusion_criteria": ["not peer reviewed"],
            },
        )
        self.paper1 = make_paper("Retrieval augmented generation for QA", doi="10.1/rag")
        self.paper2 = make_paper("Dense retrieval for language models", doi="10.1/dense")
        self.study1 = ReviewStudy.objects.create(review=self.review, paper=self.paper1)
        self.study2 = ReviewStudy.objects.create(review=self.review, paper=self.paper2)

    def test_protocol_versioning_preserves_history(self):
        response = self.client.put(
            f"/api/v1/reviews/{self.review.id}/protocol/",
            {
                "protocol": {
                    "inclusion_criteria": ["retrieval", "evaluation"],
                    "exclusion_criteria": [],
                },
                "change_note": "Narrowed inclusion criteria",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.review.refresh_from_db()
        self.assertEqual(self.review.protocol_version, 2)
        self.assertEqual(self.review.protocol_versions.count(), 1)
        history = self.client.get(f"/api/v1/reviews/{self.review.id}/protocol/")
        self.assertEqual(history.data["version"], 2)
        self.assertEqual(len(history.data["history"]), 1)
        self.assertIn("pico", history.data["templates"]["frameworks"])

    def test_screening_decisions_are_attributed_and_disagreements_detected(self):
        first = self.reviewer1_client.post(
            f"/api/v1/reviews/{self.review.id}/screening/",
            {
                "study_id": str(self.study1.id),
                "stage": "title_abstract",
                "decision": "include",
                "reason": "Relevant protocol match.",
            },
            format="json",
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.data)
        self.assertEqual(first.data["decision"]["reviewer"], self.reviewer1.id)
        second = self.reviewer2_client.post(
            f"/api/v1/reviews/{self.review.id}/screening/",
            {
                "study_id": str(self.study1.id),
                "stage": "title_abstract",
                "decision": "exclude",
                "reason": "Out of scope.",
            },
            format="json",
        )
        self.assertEqual(second.status_code, status.HTTP_201_CREATED)
        self.study1.refresh_from_db()
        self.assertEqual(self.study1.final_decision, ReviewStudy.SCREENING_DISCUSSION)
        conflicts = self.client.get(f"/api/v1/reviews/{self.review.id}/conflicts/")
        self.assertEqual(conflicts.data["count"], 1)
        self.assertEqual(len(conflicts.data["conflicts"][0]["decisions"]), 2)

    def test_changed_decision_supersedes_previous_record(self):
        first = self.reviewer1_client.post(
            f"/api/v1/reviews/{self.review.id}/screening/",
            {"study_id": str(self.study1.id), "decision": "maybe"},
            format="json",
        )
        second = self.reviewer1_client.post(
            f"/api/v1/reviews/{self.review.id}/screening/",
            {"study_id": str(self.study1.id), "decision": "include"},
            format="json",
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_201_CREATED)
        decisions = ScreeningDecision.objects.filter(study=self.study1)
        self.assertEqual(decisions.count(), 2)
        self.assertEqual(decisions.filter(is_current=True).count(), 1)
        self.assertEqual(decisions.filter(is_current=True).first().decision, "include")
        self.study1.refresh_from_db()
        self.assertEqual(self.study1.screening_status, ReviewStudy.SCREENING_INCLUDE)

    def test_ai_suggestion_never_changes_the_decision(self):
        response = self.client.post(
            f"/api/v1/reviews/{self.review.id}/studies/",
            {"paper_id": str(self.paper1.id)},
            format="json",
        )
        self.assertIn(response.status_code, {200, 201})
        self.study1.refresh_from_db()
        self.assertIn("suggested_decision", self.study1.ai_suggestion)
        self.assertIn("confidence", self.study1.ai_suggestion)
        self.assertEqual(self.study1.final_decision, ReviewStudy.SCREENING_PENDING)
        self.assertIn("human reviewer", self.study1.ai_suggestion["uncertainty"])

    def test_prisma_counts_are_derived_from_recorded_events(self):
        ReviewSearch.objects.create(
            review=self.review, provider="openalex", search_query="retrieval",
            results_count=10,
        )
        ReviewSearch.objects.create(
            review=self.review, provider="crossref", search_query="retrieval",
            results_count=5,
        )
        # Two unique studies from 15 identified records.
        self.reviewer1_client.post(
            f"/api/v1/reviews/{self.review.id}/screening/",
            {"study_id": str(self.study1.id), "decision": "include"},
            format="json",
        )
        self.reviewer1_client.post(
            f"/api/v1/reviews/{self.review.id}/screening/",
            {"study_id": str(self.study2.id), "decision": "exclude", "reason": "No empirical evaluation"},
            format="json",
        )
        self.reviewer1_client.post(
            f"/api/v1/reviews/{self.review.id}/screening/",
            {
                "study_id": str(self.study1.id),
                "stage": "full_text",
                "decision": "include",
            },
            format="json",
        )
        counts = review_service.prisma_counts(self.review)
        self.assertEqual(counts["identification"]["records_identified"], 15)
        self.assertEqual(counts["screening"]["duplicates_removed"], 13)
        self.assertEqual(counts["screening"]["records_screened"], 2)
        self.assertEqual(counts["screening"]["records_excluded"], 1)
        self.assertEqual(counts["screening"]["reports_sought_for_retrieval"], 1)
        self.assertEqual(counts["screening"]["studies_included"], 1)
        self.assertEqual(counts["exclusion_reasons"][0]["count"], 1)
        self.assertIn("recorded review events", counts["derivation_note"])

        svg = self.client.get(f"/api/v1/reviews/{self.review.id}/prisma/?format=svg")
        self.assertEqual(svg.status_code, status.HTTP_200_OK)
        self.assertIn(b"<svg", svg.content)
        self.assertIn(b"Studies included", svg.content)

    def test_data_extraction_preserves_previous_version(self):
        ReviewStudy.objects.filter(pk=self.study1.id).update(
            final_decision=ReviewStudy.SCREENING_INCLUDE
        )
        schema_response = self.client.post(
            f"/api/v1/reviews/{self.review.id}/extraction-schema/",
            {"fields": [{"key": "findings", "label": "Findings", "type": "long_text"}]},
            format="json",
        )
        self.assertEqual(schema_response.status_code, status.HTTP_201_CREATED)
        first = self.reviewer1_client.post(
            f"/api/v1/reviews/{self.review.id}/extractions/",
            {"study_id": str(self.study1.id), "extracted_data": {"findings": "Improved accuracy"}},
            format="json",
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        second = self.reviewer1_client.post(
            f"/api/v1/reviews/{self.review.id}/extractions/",
            {"study_id": str(self.study1.id), "extracted_data": {"findings": "Corrected value"}},
            format="json",
        )
        self.assertEqual(second.status_code, status.HTTP_201_CREATED)
        extractions = DataExtraction.objects.filter(study=self.study1)
        self.assertEqual(extractions.count(), 2)
        self.assertEqual(extractions.filter(is_current=True).count(), 1)
        self.assertEqual(
            extractions.filter(is_current=True).first().extracted_data["findings"],
            "Corrected value",
        )

    def test_quality_assessment_uses_design_framework(self):
        response = self.reviewer1_client.post(
            f"/api/v1/reviews/{self.review.id}/quality/",
            {
                "study_id": str(self.study1.id),
                "assessment_framework": "quantitative",
                "results": {"sample": "yes", "assumptions": "no"},
                "overall_judgement": "moderate",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(QualityAssessment.objects.count(), 1)

    def test_synthesis_and_exports(self):
        ReviewStudy.objects.filter(pk=self.study1.id).update(
            final_decision=ReviewStudy.SCREENING_INCLUDE
        )
        self.reviewer1_client.post(
            f"/api/v1/reviews/{self.review.id}/extractions/",
            {
                "study_id": str(self.study1.id),
                "extracted_data": {"methodology": "experiment", "findings": "Accuracy improved"},
            },
            format="json",
        )
        synthesis = self.client.get(f"/api/v1/reviews/{self.review.id}/synthesis/")
        self.assertEqual(synthesis.status_code, status.HTTP_200_OK)
        self.assertEqual(synthesis.data["included_studies"], 1)
        self.assertIn("not a meta-analysis", synthesis.data["synthesis"]["note"])
        csv_response = self.client.get(f"/api/v1/reviews/{self.review.id}/export/?format=csv")
        self.assertEqual(csv_response.status_code, status.HTTP_200_OK)
        self.assertIn("text/csv", csv_response["Content-Type"])
        json_response = self.client.get(f"/api/v1/reviews/{self.review.id}/export/")
        self.assertEqual(json_response.status_code, status.HTTP_200_OK)
        self.assertIn("prisma", json_response.json())

    def test_reviewer_membership_is_required(self):
        outsider, outside_token = make_user("outside-review@example.com")
        outside_client = auth_client(outside_token)
        response = outside_client.get(f"/api/v1/reviews/{self.review.id}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)