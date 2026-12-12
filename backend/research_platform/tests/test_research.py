import json

from rest_framework import status
from rest_framework.test import APITestCase

from research_platform.models import (
    EvidenceClaim,
    ResearchConversation,
    ResearchMessage,
    ResearchRun,
)
from research_platform.services.orchestrator import build_events, execute_research_run

from .helpers import (
    PlatformTestCaseMixin,
    auth_client,
    make_indexed_document,
    make_project,
    make_user,
)


class ResearchIntelligenceTests(PlatformTestCaseMixin, APITestCase):
    def setUp(self):
        self.user, token = make_user("researcher@example.com")
        self.client = auth_client(token)
        self.project = make_project(self.user)
        self.document = make_indexed_document(self.project, self.user)

    def _create_run(self, query="How does retrieval augmentation affect accuracy?"):
        return self.client.post(
            f"/api/v1/projects/{self.project.id}/research-runs/",
            {"query": query},
            format="json",
        )

    def test_research_run_produces_evidence_and_answer(self):
        response = self._create_run()
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        run_id = response.data["run"]["id"]
        run = ResearchRun.objects.get(pk=run_id)
        self.assertEqual(run.status, ResearchRun.STATUS_COMPLETED)
        self.assertIn("objectives", run.plan)
        self.assertIn("steps", run.plan)
        self.assertGreater(run.agent_executions.count(), 0)
        claims = EvidenceClaim.objects.filter(run=run)
        self.assertGreater(claims.count(), 0)
        self.assertTrue(all(claim.references.exists() for claim in claims))
        self.assertIn("Evidence synthesis", run.result_summary["answer"])
        self.assertTrue(run.result_summary["coverage"]["project_documents_only"])

        detail = self.client.get(f"/api/v1/research-runs/{run_id}/")
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data["status"], "completed")
        evidence = self.client.get(f"/api/v1/research-runs/{run_id}/evidence/")
        self.assertEqual(evidence.status_code, status.HTTP_200_OK)
        self.assertGreater(evidence.data["claims"].__len__(), 0)
        first = evidence.data["claims"][0]
        self.assertEqual(first["references"][0]["relationship_type"], "supports")
        self.assertIn("Human review", evidence.data["note"])

    def test_stream_emits_expected_events(self):
        response = self._create_run()
        run_id = response.data["run"]["id"]
        stream = self.client.get(f"/api/v1/research-runs/{run_id}/stream/")
        self.assertEqual(stream.status_code, status.HTTP_200_OK)
        self.assertEqual(stream["Content-Type"], "text/event-stream")
        body = b"".join(stream.streaming_content).decode("utf-8")
        events = [
            line[len("event: "):] for line in body.splitlines() if line.startswith("event: ")
        ]
        self.assertIn("research_started", events)
        self.assertIn("research_plan", events)
        self.assertIn("agent_started", events)
        self.assertIn("agent_completed", events)
        self.assertIn("answer_chunk", events)
        self.assertIn("research_completed", events)
        payload_lines = [line for line in body.splitlines() if line.startswith("data: ")]
        payload = json.loads(payload_lines[0][len("data: "):])
        self.assertEqual(payload["project_id"], str(self.project.id))
        self.assertTrue(payload["request_id"])

    def test_no_evidence_does_not_fabricate(self):
        empty_project = make_project(self.user, title="Empty project")
        response = self.client.post(
            f"/api/v1/projects/{empty_project.id}/research-runs/",
            {"query": "What is the effect of an unknown intervention?"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        run = ResearchRun.objects.get(pk=response.data["run"]["id"])
        self.assertEqual(run.status, ResearchRun.STATUS_COMPLETED)
        self.assertEqual(run.evidence_claims.count(), 0)
        self.assertFalse(run.result_summary["sufficient_evidence"])
        self.assertIn("No project evidence matched", " ".join(run.result_summary["warnings"]))

    def test_cancel_marks_queued_run_cancelled(self):
        run = ResearchRun.objects.create(
            project=self.project,
            user=self.user,
            query="A queued question",
            status=ResearchRun.STATUS_QUEUED,
        )
        response = self.client.post(f"/api/v1/research-runs/{run.id}/cancel/")
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        run.refresh_from_db()
        self.assertEqual(run.status, ResearchRun.STATUS_CANCELLED)
        self.assertTrue(run.cancel_requested)

    def test_orchestrator_respects_preexisting_cancellation(self):
        run = ResearchRun.objects.create(
            project=self.project,
            user=self.user,
            query="Cancelled before start",
            status=ResearchRun.STATUS_QUEUED,
            cancel_requested=True,
        )
        result = execute_research_run(run)
        self.assertTrue(result["cancelled"])
        run.refresh_from_db()
        self.assertEqual(run.status, ResearchRun.STATUS_CANCELLED)

    def test_conversation_persists_user_and_assistant_messages(self):
        response = self._create_run("How does retrieval augmentation affect accuracy?")
        conversation_id = response.data["conversation_id"]
        messages = ResearchMessage.objects.filter(conversation_id=conversation_id)
        self.assertEqual(messages.count(), 2)
        self.assertEqual(messages[0].role, ResearchMessage.ROLE_USER)
        self.assertEqual(messages[1].role, ResearchMessage.ROLE_ASSISTANT)
        conversation = self.client.get(f"/api/v1/conversations/{conversation_id}/")
        self.assertEqual(conversation.status_code, status.HTTP_200_OK)
        self.assertEqual(conversation.data["message_count"], 2)
        export = self.client.get(f"/api/v1/conversations/{conversation_id}/export/")
        self.assertIn("Assistant", export.data["markdown"])

    def test_research_run_requires_project_membership(self):
        outsider, other_token = make_user("outside-research@example.com")
        other_client = auth_client(other_token)
        response = other_client.post(
            f"/api/v1/projects/{self.project.id}/research-runs/",
            {"query": "Question"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_build_events_is_stable_under_cursor(self):
        run = ResearchRun.objects.create(
            project=self.project,
            user=self.user,
            query="A question",
            status=ResearchRun.STATUS_COMPLETED,
            plan={"objectives": ["x"]},
            result_summary={"answer": "An answer with evidence."},
        )
        events, cursor = build_events(run, 0)
        resume, next_cursor = build_events(run, cursor)
        self.assertEqual(resume, [])
        self.assertEqual(next_cursor, cursor)
        self.assertEqual(events[-1]["type"], "research_completed")

    def test_evidence_claim_review_updates_status(self):
        self._create_run()
        claim = EvidenceClaim.objects.first()
        response = self.client.patch(
            f"/api/v1/evidence/{claim.id}/review/",
            {"status": "partially_supported", "reviewer_notes": "Checked page 1."},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        claim.refresh_from_db()
        self.assertEqual(claim.status, "partially_supported")
        self.assertEqual(claim.reviewed_by_id, self.user.id)