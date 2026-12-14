"""Research runs, conversations, evidence and SSE progress."""

from __future__ import annotations

import json
import time

from django.conf import settings
from django.db import close_old_connections
from django.http import StreamingHttpResponse
from rest_framework import status
from rest_framework.response import Response

from ..models import (
    EvidenceClaim,
    Job,
    ProjectMembership,
    ResearchConversation,
    ResearchMessage,
    ResearchRun,
)
from ..serializers import (
    EvidenceClaimSerializer,
    ResearchConversationSerializer,
    ResearchMessageSerializer,
    ResearchRunSerializer,
)
from ..services.jobs import create_job, dispatch, request_cancel
from ..services.orchestrator import build_events, create_research_run
from ..services.permissions import audit, get_project_for_role, record_activity
from .common import AuthenticatedView, error, paginated, serializer_error


class ConversationListCreateView(AuthenticatedView):
    def get(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        queryset = project.conversations.filter(user=request.user)
        return paginated(request, queryset, ResearchConversationSerializer)

    def post(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_REVIEWER)
        serializer = ResearchConversationSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        conversation = serializer.save(project=project, user=request.user)
        return Response(
            ResearchConversationSerializer(conversation).data,
            status=status.HTTP_201_CREATED,
        )


def _own_conversation(request, conversation_id, minimum=ProjectMembership.ROLE_VIEWER):
    """The conversation, if the caller started it (or is staff) and still has
    the project role; None otherwise. Conversations are private to their
    author: a project role alone does not open another member's."""
    conversation = ResearchConversation.objects.filter(
        pk=conversation_id
    ).select_related("project").first()
    if conversation is None:
        return None
    get_project_for_role(request.user, conversation.project_id, minimum)
    if conversation.user_id != request.user.id and not request.user.is_staff:
        return None
    return conversation


class ConversationDetailView(AuthenticatedView):
    def _get(self, request, conversation_id, minimum=ProjectMembership.ROLE_VIEWER):
        return _own_conversation(request, conversation_id, minimum)

    def get(self, request, conversation_id):
        conversation = self._get(request, conversation_id)
        if conversation is None:
            return error("Conversation not found.", status.HTTP_404_NOT_FOUND)
        return Response(
            {
                **ResearchConversationSerializer(conversation).data,
                "messages": ResearchMessageSerializer(
                    conversation.messages.all(), many=True
                ).data,
            }
        )

    def patch(self, request, conversation_id):
        conversation = self._get(request, conversation_id, ProjectMembership.ROLE_REVIEWER)
        if conversation is None:
            return error("Conversation not found.", status.HTTP_404_NOT_FOUND)
        serializer = ResearchConversationSerializer(
            conversation, data=request.data, partial=True
        )
        if not serializer.is_valid():
            return serializer_error(serializer)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, conversation_id):
        conversation = self._get(request, conversation_id, ProjectMembership.ROLE_REVIEWER)
        if conversation is None:
            return error("Conversation not found.", status.HTTP_404_NOT_FOUND)
        conversation.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ConversationMessagesView(AuthenticatedView):
    def get(self, request, conversation_id):
        conversation = _own_conversation(request, conversation_id)
        if conversation is None:
            return error("Conversation not found.", status.HTTP_404_NOT_FOUND)
        return paginated(request, conversation.messages.all(), ResearchMessageSerializer)

    def post(self, request, conversation_id):
        conversation = _own_conversation(
            request, conversation_id, ProjectMembership.ROLE_REVIEWER
        )
        if conversation is None:
            return error("Conversation not found.", status.HTTP_404_NOT_FOUND)
        content = (request.data.get("content") or "").strip()
        if not content:
            return error("Message content is required.")
        message = ResearchMessage.objects.create(
            conversation=conversation,
            role=ResearchMessage.ROLE_USER,
            content=content,
            metadata={"request_id": getattr(request, "request_id", "")},
        )
        return Response(ResearchMessageSerializer(message).data, status=status.HTTP_201_CREATED)


class ConversationFeedbackView(AuthenticatedView):
    def post(self, request, message_id):
        message = ResearchMessage.objects.filter(pk=message_id).select_related(
            "conversation"
        ).first()
        if message is None or message.conversation.user_id != request.user.id:
            return error("Message not found.", status.HTTP_404_NOT_FOUND)
        rating = request.data.get("rating")
        if rating not in {"up", "down", None}:
            return error("rating must be up, down or null.")
        message.metadata = {
            **(message.metadata or {}),
            "feedback": {"rating": rating, "note": request.data.get("note", "")[:1000]},
        }
        message.save(update_fields=["metadata"])
        return Response(ResearchMessageSerializer(message).data)


class ConversationExportView(AuthenticatedView):
    def get(self, request, conversation_id):
        conversation = ResearchConversation.objects.filter(
            pk=conversation_id
        ).select_related("project").first()
        if conversation is None or conversation.user_id != request.user.id:
            return error("Conversation not found.", status.HTTP_404_NOT_FOUND)
        get_project_for_role(
            request.user, conversation.project_id, ProjectMembership.ROLE_VIEWER
        )
        lines = [
            f"# {conversation.title}",
            "",
            f"Project: {conversation.project.title}",
            f"Exported: {conversation.updated_at.isoformat()}",
            "",
        ]
        for message in conversation.messages.all():
            lines.extend(
                [
                    f"## {message.role.title()}",
                    message.content,
                    "",
                ]
            )
        return Response({"markdown": "\n".join(lines), "format": "markdown"})


class ResearchRunListCreateView(AuthenticatedView):
    throttle_scope = "platform-research"

    def get(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        queryset = project.research_runs.select_related("user")
        return paginated(request, queryset, ResearchRunSerializer)

    def post(self, request, project_id):
        project = get_project_for_role(
            request.user, project_id, ProjectMembership.ROLE_REVIEWER
        )
        query = (request.data.get("query") or "").strip()
        if not query:
            return error("A research question is required.")
        if len(query) > 4000:
            return error("Question is too long (maximum 4000 characters).")
        conversation = None
        if request.data.get("conversation_id"):
            conversation = ResearchConversation.objects.filter(
                pk=request.data["conversation_id"], project=project, user=request.user
            ).first()
            if conversation is None:
                return error("Conversation not found.", status.HTTP_404_NOT_FOUND)
        run = create_research_run(
            project,
            request.user,
            query,
            conversation=conversation,
            request_id=getattr(request, "request_id", ""),
        )
        if conversation is None:
            conversation = ResearchConversation.objects.create(
                project=project,
                user=request.user,
                title=query[:120],
                source_selection=request.data.get("source_selection") or [],
            )
            run.conversation = conversation
            run.save(update_fields=["conversation", "updated_at"])
        ResearchMessage.objects.create(
            conversation=conversation,
            role=ResearchMessage.ROLE_USER,
            content=query,
            metadata={"run_id": str(run.id)},
        )
        job, _ = create_job(
            user=request.user,
            project_id=project.id,
            job_type=Job.TYPE_RESEARCH_RUN,
            payload={"research_run_id": str(run.id)},
            idempotency_key=request.data.get("idempotency_key", ""),
        )
        dispatch(job)
        record_activity(project, request.user, "research_run.created", "research_run", run.id,
                        {"query": query[:200]})
        audit(request.user, "research_run.created", project=project,
              resource_type="research_run", resource_id=run.id, request=request)
        run.refresh_from_db()
        return Response(
            {
                "run": ResearchRunSerializer(run).data,
                "conversation_id": str(conversation.id),
                "job_id": str(job.id),
                "stream_url": f"/api/v1/research-runs/{run.id}/stream/",
                "status_url": f"/api/v1/research-runs/{run.id}/",
                "cancel_url": f"/api/v1/research-runs/{run.id}/cancel/",
            },
            status=status.HTTP_202_ACCEPTED,
        )


class ResearchRunDetailView(AuthenticatedView):
    def get(self, request, run_id):
        run = ResearchRun.objects.filter(pk=run_id).select_related("project", "user").first()
        if run is None:
            return error("Research run not found.", status.HTTP_404_NOT_FOUND)
        get_project_for_role(request.user, run.project_id, ProjectMembership.ROLE_VIEWER)
        return Response(ResearchRunSerializer(run).data)


class ResearchRunCancelView(AuthenticatedView):
    def post(self, request, run_id):
        run = ResearchRun.objects.filter(pk=run_id).select_related("project").first()
        if run is None:
            return error("Research run not found.", status.HTTP_404_NOT_FOUND)
        get_project_for_role(
            request.user, run.project_id, ProjectMembership.ROLE_REVIEWER
        )
        run.cancel_requested = True
        if run.status in {ResearchRun.STATUS_QUEUED, ResearchRun.STATUS_PLANNING, ResearchRun.STATUS_RUNNING}:
            run.status = ResearchRun.STATUS_CANCELLED
            run.completed_at = __import__("django.utils.timezone", fromlist=["now"]).now()
        run.save(update_fields=["cancel_requested", "status", "completed_at", "updated_at"])
        for job in Job.objects.filter(
            job_type=Job.TYPE_RESEARCH_RUN,
            payload__research_run_id=str(run.id),
            status__in=[Job.STATUS_QUEUED, Job.STATUS_RUNNING],
        ):
            request_cancel(job.id)
        return Response(
            {"status": run.status, "cancel_requested": True},
            status=status.HTTP_202_ACCEPTED,
        )


class ResearchRunEvidenceView(AuthenticatedView):
    def get(self, request, run_id):
        run = ResearchRun.objects.filter(pk=run_id).select_related("project").first()
        if run is None:
            return error("Research run not found.", status.HTTP_404_NOT_FOUND)
        get_project_for_role(request.user, run.project_id, ProjectMembership.ROLE_VIEWER)
        claims = run.evidence_claims.prefetch_related("references").all()
        return Response(
            {
                "run_id": str(run.id),
                "claims": EvidenceClaimSerializer(claims, many=True).data,
                "note": "Claims are automatically checked against project passages. Human review "
                "has not established scientific correctness.",
            }
        )


class EvidenceClaimReviewView(AuthenticatedView):
    def patch(self, request, claim_id):
        claim = EvidenceClaim.objects.filter(pk=claim_id).select_related("project").first()
        if claim is None:
            return error("Claim not found.", status.HTTP_404_NOT_FOUND)
        get_project_for_role(
            request.user, claim.project_id, ProjectMembership.ROLE_REVIEWER
        )
        status_value = request.data.get("status")
        valid = {choice for choice, _ in EvidenceClaim.STATUS_CHOICES}
        if status_value not in valid:
            return error("Invalid evidence status.")
        claim.status = status_value
        claim.reviewer_notes = request.data.get("reviewer_notes", claim.reviewer_notes)
        claim.reviewed_by = request.user
        claim.reviewed_at = __import__("django.utils.timezone", fromlist=["now"]).now()
        claim.save(
            update_fields=["status", "reviewer_notes", "reviewed_by", "reviewed_at", "updated_at"]
        )
        return Response(EvidenceClaimSerializer(claim).data)


class ResearchRunStreamView(AuthenticatedView):
    """SSE stream rebuilt from persisted run state.

    A client may reconnect with ``?cursor=N`` and resumes where it stopped.
    The stream keeps a run's progress observable without holding a worker
    connection for the lifetime of the job.
    """

    def get(self, request, run_id):
        run = ResearchRun.objects.filter(pk=run_id).select_related("project").first()
        if run is None:
            return error("Research run not found.", status.HTTP_404_NOT_FOUND)
        get_project_for_role(request.user, run.project_id, ProjectMembership.ROLE_VIEWER)
        try:
            cursor = max(0, int(request.query_params.get("cursor", 0)))
        except ValueError:
            cursor = 0

        def event_stream():
            nonlocal cursor
            started = time.monotonic()
            window = float(
                getattr(settings, "PLATFORM_RESEARCH_STREAM_WINDOW_SECONDS", 300)
            )
            last_heartbeat = 0
            while time.monotonic() - started < window:
                close_old_connections()
                try:
                    current = ResearchRun.objects.get(pk=run_id)
                except ResearchRun.DoesNotExist:
                    yield "event: research_failed\ndata: {\"error\": \"Run disappeared\"}\n\n"
                    return
                events, next_cursor = build_events(current, cursor)
                for event in events:
                    yield (
                        f"event: {event['type']}\n"
                        f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                    )
                cursor = next_cursor
                if current.status in {
                    ResearchRun.STATUS_COMPLETED,
                    ResearchRun.STATUS_FAILED,
                    ResearchRun.STATUS_CANCELLED,
                }:
                    return
                now = time.monotonic()
                if now - last_heartbeat > 10:
                    yield ": keep-alive\n\n"
                    last_heartbeat = now
                time.sleep(0.75)
            yield ": stream window closed; reconnect with the last cursor\n\n"

        response = StreamingHttpResponse(event_stream(), content_type="text/event-stream")
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response