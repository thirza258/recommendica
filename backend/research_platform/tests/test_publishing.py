import io
import zipfile

from rest_framework import status
from rest_framework.test import APITestCase

from research_platform.models import (
    Citation,
    Manuscript,
    ManuscriptClaim,
    ManuscriptClaimEvidence,
    ManuscriptVersion,
    PeerReviewComment,
    PublicationVenue,
    Submission,
)

from .helpers import (
    PlatformTestCaseMixin,
    auth_client,
    make_indexed_document,
    make_paper,
    make_project,
    make_user,
)

MANUSCRIPT_TEXT = """# Introduction
Retrieval augmentation is widely used in scientific question answering.

# Methods
We compare hybrid and dense retrieval over a benchmark.

# Results
We find that hybrid retrieval improves accuracy in the benchmark.

# Discussion
The sample is limited to one domain.

# Conclusion
Hybrid retrieval is a promising configuration.

# References
[smith2020] Smith, J. Retrieval methods, 2020.
"""


class PublishingTests(PlatformTestCaseMixin, APITestCase):
    def setUp(self):
        self.user, token = make_user("writer@example.com")
        self.client = auth_client(token)
        self.project = make_project(self.user, title="Writing project")

    def _create_manuscript(self):
        response = self.client.post(
            "/api/v1/manuscripts/",
            {
                "project_id": str(self.project.id),
                "title": "Hybrid Retrieval for Science",
                "abstract": "This study evaluates hybrid retrieval for scientific question answering.",
                "keywords": ["retrieval", "question answering", "evaluation"],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return response.data["id"]

    def _save(self, manuscript_id, text, base_version, checkpoint=""):
        return self.client.post(
            f"/api/v1/manuscripts/{manuscript_id}/versions/",
            {
                "plain_text": text,
                "editor_content": {"type": "doc", "content": []},
                "base_version": base_version,
                "checkpoint_name": checkpoint,
            },
            format="json",
        )

    def test_autosave_and_checkpoint_versioning(self):
        manuscript_id = self._create_manuscript()
        autosave = self._save(manuscript_id, MANUSCRIPT_TEXT, base_version=1)
        self.assertEqual(autosave.status_code, status.HTTP_200_OK)
        self.assertFalse(autosave.data["created"])
        self.assertEqual(autosave.data["current_version"], 1)

        checkpoint = self._save(manuscript_id, MANUSCRIPT_TEXT + "\nRevised.", base_version=1, checkpoint="First revision")
        self.assertEqual(checkpoint.status_code, status.HTTP_201_CREATED)
        self.assertTrue(checkpoint.data["created"])
        self.assertEqual(checkpoint.data["current_version"], 2)
        self.assertEqual(ManuscriptVersion.objects.filter(manuscript_id=manuscript_id).count(), 2)

        history = self.client.get(f"/api/v1/manuscripts/{manuscript_id}/history/")
        self.assertEqual(history.data["current_version"], 2)
        self.assertEqual(len(history.data["versions"]), 2)
        self.assertEqual(history.data["versions"][0]["checkpoint_name"], "First revision")

    def test_stale_autosave_returns_conflict_with_server_version(self):
        manuscript_id = self._create_manuscript()
        self._save(manuscript_id, MANUSCRIPT_TEXT, base_version=1, checkpoint="v2")
        conflict = self._save(manuscript_id, "Stale text", base_version=1)
        self.assertEqual(conflict.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(conflict.data["code"], "version_conflict")
        self.assertEqual(conflict.data["current_version"], 2)
        manuscript = Manuscript.objects.get(pk=manuscript_id)
        self.assertNotEqual(manuscript.current_version.plain_text, "Stale text")

    def test_restore_version_creates_new_checkpoint(self):
        manuscript_id = self._create_manuscript()
        self._save(manuscript_id, MANUSCRIPT_TEXT, base_version=1, checkpoint="v2")
        version_one = ManuscriptVersion.objects.get(manuscript_id=manuscript_id, version_number=1)
        restore = self.client.post(
            f"/api/v1/manuscripts/{manuscript_id}/history/",
            {"version_id": str(version_one.id)},
            format="json",
        )
        self.assertEqual(restore.status_code, status.HTTP_201_CREATED)
        self.assertEqual(restore.data["version"]["version_number"], 3)
        self.assertIn("Restored from version 1", restore.data["version"]["checkpoint_name"])

    def test_validation_finds_sections_citations_and_unsupported_claims(self):
        manuscript_id = self._create_manuscript()
        self._save(manuscript_id, MANUSCRIPT_TEXT, base_version=1, checkpoint="draft")
        paper = make_paper("Retrieval methods", doi="10.1234/methods")
        self.client.post(
            f"/api/v1/manuscripts/{manuscript_id}/citations/",
            {
                "citation_key": "smith2020",
                "paper_id": str(paper.id),
                "metadata": {"doi": "not-a-doi"},
            },
            format="json",
        )
        claim_response = self.client.post(
            f"/api/v1/manuscripts/{manuscript_id}/claims/",
            {
                "claim_text": "Hybrid retrieval improves accuracy in the benchmark.",
                "location": {"paragraph": 1},
            },
            format="json",
        )
        self.assertEqual(claim_response.status_code, status.HTTP_201_CREATED)
        validation = self.client.post(f"/api/v1/manuscripts/{manuscript_id}/validate/")
        self.assertEqual(validation.status_code, status.HTTP_200_OK)
        self.assertEqual(validation.data["status"], "needs_attention")
        ids = {check["id"] for check in validation.data["checks"]}
        self.assertIn("citation_doi", ids)
        self.assertIn("section_introduction", ids)
        self.assertIn("evidence_coverage", ids)
        self.assertGreater(validation.data["counts"]["claims"], 0)

    def test_claim_verification_links_passage_and_status(self):
        manuscript_id = self._create_manuscript()
        self._save(manuscript_id, MANUSCRIPT_TEXT, base_version=1, checkpoint="draft")
        make_indexed_document(self.project, self.user)
        claim = self.client.post(
            f"/api/v1/manuscripts/{manuscript_id}/claims/",
            {
                "claim_text": "We find that retrieval augmentation improves accuracy in all experiments.",
            },
            format="json",
        )
        self.assertEqual(claim.status_code, status.HTTP_201_CREATED)
        verified = self.client.post(
            f"/api/v1/manuscripts/claims/{claim.data['id']}/verify/", {}, format="json"
        )
        self.assertEqual(verified.status_code, status.HTTP_200_OK)
        self.assertIn(verified.data["status"], {"supported", "partially_supported"})
        self.assertTrue(ManuscriptClaimEvidence.objects.filter(claim_id=claim.data["id"]).exists())
        claim_obj = ManuscriptClaim.objects.get(pk=claim.data["id"])
        self.assertNotEqual(claim_obj.status, ManuscriptClaim.STATUS_NOT_REVIEWED)

    def test_exports_produce_valid_formats(self):
        manuscript_id = self._create_manuscript()
        self._save(manuscript_id, MANUSCRIPT_TEXT, base_version=1, checkpoint="draft")
        pdf = self.client.get(f"/api/v1/manuscripts/{manuscript_id}/export/?format=pdf")
        self.assertEqual(pdf.status_code, status.HTTP_200_OK)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        docx = self.client.get(f"/api/v1/manuscripts/{manuscript_id}/export/?format=docx")
        self.assertEqual(docx.status_code, status.HTTP_200_OK)
        self.assertTrue(docx.content.startswith(b"PK"))
        with zipfile.ZipFile(io.BytesIO(docx.content)) as archive:
            self.assertIn("word/document.xml", archive.namelist())
        latex = self.client.get(f"/api/v1/manuscripts/{manuscript_id}/export/?format=latex")
        self.assertIn(b"documentclass", latex.content)
        markdown = self.client.get(f"/api/v1/manuscripts/{manuscript_id}/export/?format=markdown")
        self.assertIn(b"# Hybrid Retrieval", markdown.content)
        package = self.client.get(f"/api/v1/manuscripts/{manuscript_id}/export/?format=zip")
        self.assertEqual(package.status_code, status.HTTP_200_OK)
        with zipfile.ZipFile(io.BytesIO(package.content)) as archive:
            self.assertIn("main.tex", archive.namelist())
            self.assertIn("references.bib", archive.namelist())

    def test_venue_recommendation_and_readiness(self):
        manuscript_id = self._create_manuscript()
        self._save(manuscript_id, MANUSCRIPT_TEXT, base_version=1, checkpoint="draft")
        venue = PublicationVenue.objects.create(
            name="Journal of Retrieval Research",
            venue_type="journal",
            scope="Retrieval augmented generation and scientific question answering.",
            official_url="https://example.org/retrieval",
            article_types=["research article"],
            open_access=True,
            source="Test metadata",
        )
        response = self.client.post(
            "/api/v1/venues/recommend/",
            {"manuscript_id": manuscript_id},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["recommendations"]), 1)
        recommendation = response.data["recommendations"][0]
        self.assertGreater(recommendation["match_score"], 0)
        self.assertIn("probability of acceptance", recommendation["disclaimer"])
        self.assertIn("never been verified", " ".join(recommendation["missing_information"]))
        readiness = self.client.get(
            f"/api/v1/manuscripts/{manuscript_id}/readiness/?venue_id={venue.id}"
        )
        self.assertEqual(readiness.status_code, status.HTTP_200_OK)
        self.assertIn("checks", readiness.data)
        self.assertIn("venue", readiness.data)

    def test_submission_status_history_and_reviewer_responses(self):
        manuscript_id = self._create_manuscript()
        self._save(manuscript_id, MANUSCRIPT_TEXT, base_version=1, checkpoint="draft")
        submission = self.client.post(
            "/api/v1/submissions/",
            {"manuscript_id": manuscript_id, "target_name": "Journal of Retrieval Research"},
            format="json",
        )
        self.assertEqual(submission.status_code, status.HTTP_201_CREATED)
        updated = self.client.post(
            f"/api/v1/submissions/{submission.data['id']}/status/",
            {"status": "submitted", "note": "Submitted via portal."},
            format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        submission_obj = Submission.objects.get(pk=submission.data["id"])
        self.assertEqual(submission_obj.status, "submitted")
        self.assertEqual(submission_obj.events.count(), 2)

        imported = self.client.post(
            f"/api/v1/manuscripts/{manuscript_id}/peer-review/",
            {"comments": "Clarify the sampling method.\n\nThe statistical test is unclear.", "reviewer_label": "Reviewer 2"},
            format="json",
        )
        self.assertEqual(imported.status_code, status.HTTP_201_CREATED)
        self.assertEqual(PeerReviewComment.objects.count(), 2)
        comment = PeerReviewComment.objects.first()
        response = self.client.post(
            f"/api/v1/peer-review/comments/{comment.id}/respond/",
            {"response_text": "We have added a sampling paragraph.", "mark_addressed": True},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        comment.refresh_from_db()
        self.assertEqual(comment.status, PeerReviewComment.STATUS_ADDRESSED)
        letter = self.client.get(f"/api/v1/manuscripts/{manuscript_id}/peer-review/")
        self.assertIn("Response to Reviewers", letter.data["letter"])
        self.assertIn("We have added a sampling paragraph", letter.data["letter"])

    def test_publication_portfolio_is_user_scoped(self):
        response = self.client.post(
            "/api/v1/publications/portfolio/",
            {
                "title": "Published retrieval paper",
                "record_type": "journal_article",
                "status": "published",
                "doi": "10.1234/published",
                "publication_year": 2024,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        other, other_token = make_user("portfolio-other@example.com")
        other_client = auth_client(other_token)
        self.assertEqual(other_client.get("/api/v1/publications/portfolio/").data["count"], 0)
        self.assertEqual(
            other_client.delete(
                f"/api/v1/publications/portfolio/{response.data['id']}/"
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_manuscript_requires_editor_role(self):
        manuscript_id = self._create_manuscript()
        viewer, viewer_token = make_user("viewer-writer@example.com")
        from research_platform.models import ProjectMembership

        ProjectMembership.objects.create(
            project=self.project, user=viewer, role=ProjectMembership.ROLE_VIEWER,
            status=ProjectMembership.STATUS_ACTIVE,
        )
        viewer_client = auth_client(viewer_token)
        response = viewer_client.post(
            f"/api/v1/manuscripts/{manuscript_id}/versions/",
            {"plain_text": "Attempt", "base_version": 1},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            viewer_client.get(f"/api/v1/manuscripts/{manuscript_id}/").status_code,
            status.HTTP_200_OK,
        )