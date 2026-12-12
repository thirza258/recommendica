"""Research run orchestration: planning, agents, evidence and streaming events."""

from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timezone

from django.conf import settings
from django.db import transaction
from django.utils import timezone as dj_timezone

from ..models import (
    DocumentPassage,
    EvidenceClaim,
    EvidenceReference,
    Paper,
    ResearchAgentExecution,
    ResearchMessage,
    ResearchRun,
)
from . import evidence as evidence_service
from .agents import AGENT_CLASSES, AgentOutputError, select_agents
from .evidence import claims_from_text, sentence_split, support_for_claim

logger = logging.getLogger(__name__)


def _now():
    return dj_timezone.now()


def _cancelled(run_id):
    return ResearchRun.objects.filter(pk=run_id, cancel_requested=True).exists()


def _deadline_seconds():
    return int(getattr(settings, "PLATFORM_RESEARCH_DEADLINE_SECONDS", 120))


def _paper_context(passages):
    paper_ids = {p.get("paper_id") for p in passages if p.get("paper_id")}
    papers = {}
    for paper in Paper.objects.filter(pk__in=paper_ids).prefetch_related("source_records"):
        papers[str(paper.id)] = {
            "title": paper.canonical_title,
            "doi": paper.doi,
            "metadata_status": paper.metadata_status,
            "source_record_count": paper.source_records.count(),
            "year": paper.publication_year,
        }
    return papers


def _record_agent(run, agent_type, status, input_data=None, output=None, error="", duration_ms=0):
    return ResearchAgentExecution.objects.create(
        run=run,
        agent_type=agent_type,
        input=input_data or {},
        output=output or {},
        status=status,
        error=error,
        execution_duration_ms=duration_ms,
    )


def _maybe_llm_answer(query, draft, passages, warnings):
    """Optional model-written polish over the extractive draft.

    The model receives only retrieved excerpts and is asked not to introduce
    facts.  Whatever it returns is still re-checked against passages before it
    becomes evidence; an unavailable model degrades to the extractive answer.
    """
    if not getattr(settings, "PLATFORM_RESEARCH_LLM_ENABLED", False):
        return ""
    if not getattr(settings, "OPENROUTER_API_KEY", ""):
        warnings.append("LLM polish requested but OPENROUTER_API_KEY is not configured.")
        return ""
    try:
        from airecommender.pipeline.llm_service import OpenRouterService

        excerpts = "\n\n".join(
            f"[{index + 1}] {p.get('paper_title') or p.get('document_title')} "
            f"(p. {p.get('page_number')}): {p.get('text', '')[:1200]}"
            for index, p in enumerate(passages[:16])
        )
        prompt = (
            "You are an academic evidence synthesizer. Using ONLY the numbered excerpts, "
            "improve the clarity of the draft answer. Do not add facts, numbers, citations "
            "or claims absent from the excerpts. Keep [n] markers that correspond to the "
            "excerpts.\n\n"
            f"Question: {query}\n\nExcerpts:\n{excerpts}\n\nDraft:\n{draft}"
        )
        service = OpenRouterService()
        answer = service.generate_response(
            prompt,
            system_instruction_string=(
                "Reply with plain academic prose only. Never invent evidence."
            ),
            response_mime_type_param="text/plain",
            timeout=60,
        )
        if answer and len(answer.strip()) >= 100:
            return answer.strip()
        warnings.append("LLM polish returned no usable text; using the extractive synthesis.")
    except Exception as exc:
        logger.warning("LLM polish failed: %s", exc)
        warnings.append(f"LLM polish unavailable: {type(exc).__name__}")
    return ""


def execute_research_run(run, request_id=""):
    """Run the full research pipeline for one persisted ResearchRun."""
    started = time.monotonic()
    deadline = _deadline_seconds()
    warnings = []
    run.status = ResearchRun.STATUS_RUNNING
    run.started_at = _now()
    run.request_id = request_id or run.request_id
    run.error = ""
    run.save(update_fields=["status", "started_at", "request_id", "error", "updated_at"])

    if _cancelled(run.id):
        run.status = ResearchRun.STATUS_CANCELLED
        run.completed_at = _now()
        run.save(update_fields=["status", "completed_at", "updated_at"])
        return {"cancelled": True}

    try:
        passages = evidence_service.rank_passages(
            run.project,
            run.query,
            limit=int(getattr(settings, "PLATFORM_RESEARCH_MAX_PASSAGES", 40)),
        )
        papers = _paper_context(passages)
        plan_agent = "research_planner"
        context = {
            "query": run.query,
            "plan": {},
            "passages": passages,
            "papers": papers,
            "project_domain": run.project.research_domain,
            "agent_outputs": {},
            "draft_claims": [],
            "draft_text": "",
        }

        # Planner always runs first; its output shapes the rest.
        planner = AGENT_CLASSES[plan_agent]()
        agent_started = time.monotonic()
        try:
            plan_output = planner.execute(context)
            run.plan = plan_output
            run.save(update_fields=["plan", "updated_at"])
            _record_agent(
                run, plan_agent, ResearchAgentExecution.STATUS_COMPLETED,
                input_data={"query": run.query}, output=plan_output,
                duration_ms=int((time.monotonic() - agent_started) * 1000),
            )
            context["plan"] = plan_output
        except Exception as exc:
            logger.exception("Planner failed for run %s", run.id)
            _record_agent(
                run, plan_agent, ResearchAgentExecution.STATUS_FAILED,
                input_data={"query": run.query}, error=f"{type(exc).__name__}: {exc}",
                duration_ms=int((time.monotonic() - agent_started) * 1000),
            )
            run.status = ResearchRun.STATUS_FAILED
            run.error = "The research planner failed; no answer was produced."
            run.completed_at = _now()
            run.save(update_fields=["status", "error", "completed_at", "updated_at"])
            return {"error": run.error}

        if not passages:
            warnings.append(
                "No project evidence matched this query. The run completed without claims "
                "instead of generating unsupported content."
            )

        agent_sequence = [name for name in select_agents(run.query) if name != plan_agent]
        failed_agents = []
        for agent_name in agent_sequence:
            if _cancelled(run.id):
                run.refresh_from_db()
                run.status = ResearchRun.STATUS_CANCELLED
                run.completed_at = _now()
                run.save(update_fields=["status", "completed_at", "updated_at"])
                return {"cancelled": True}
            if time.monotonic() - started > deadline:
                warnings.append(
                    f"Research deadline of {deadline}s reached before {agent_name} completed."
                )
                failed_agents.append({"agent": agent_name, "error": "deadline reached"})
                break
            if not passages and agent_name not in {"research_synthesis"}:
                continue
            started_at = time.monotonic()
            agent = AGENT_CLASSES[agent_name]()
            try:
                # The reviewer examines candidate claims from extracted findings.
                if agent_name == "critical_reviewer":
                    context["draft_claims"] = [
                        item["text"]
                        for item in context["agent_outputs"]
                        .get("literature_review", {})
                        .get("findings", [])[:20]
                    ]
                    context["draft_text"] = "\n".join(context["draft_claims"])
                output = agent.execute(context)
                context["agent_outputs"][agent_name] = output
                _record_agent(
                    run, agent_name, ResearchAgentExecution.STATUS_COMPLETED,
                    input_data={"query": run.query, "passage_count": len(passages)},
                    output=output,
                    duration_ms=int((time.monotonic() - started_at) * 1000),
                )
            except AgentOutputError as exc:
                logger.warning("Agent %s output invalid: %s", agent_name, exc)
                failed_agents.append({"agent": agent_name, "error": str(exc)})
                _record_agent(
                    run, agent_name, ResearchAgentExecution.STATUS_FAILED,
                    input_data={"query": run.query}, error=str(exc),
                    duration_ms=int((time.monotonic() - started_at) * 1000),
                )
            except Exception as exc:
                logger.exception("Agent %s failed", agent_name)
                failed_agents.append({"agent": agent_name, "error": f"{type(exc).__name__}: {exc}"})
                _record_agent(
                    run, agent_name, ResearchAgentExecution.STATUS_FAILED,
                    input_data={"query": run.query}, error=f"{type(exc).__name__}: {exc}",
                    duration_ms=int((time.monotonic() - started_at) * 1000),
                )

        if _cancelled(run.id):
            run.refresh_from_db()
            run.status = ResearchRun.STATUS_CANCELLED
            run.completed_at = _now()
            run.save(update_fields=["status", "completed_at", "updated_at"])
            return {"cancelled": True}

        synthesis = context["agent_outputs"].get("research_synthesis")
        if not synthesis:
            run.status = ResearchRun.STATUS_FAILED
            run.error = "The synthesis agent did not produce a valid result."
            run.completed_at = _now()
            run.save(update_fields=["status", "error", "completed_at", "updated_at"])
            return {"error": run.error, "failed_agents": failed_agents}

        answer = synthesis.get("answer_markdown", "")
        consent = False
        try:
            preferences = run.user.preferences
            consent = bool(
                (preferences.default_research_settings or {}).get(
                    "external_llm_consent", False
                )
            )
        except Exception:
            consent = False
        llm_answer = ""
        if getattr(settings, "PLATFORM_RESEARCH_LLM_ENABLED", False) and not consent:
            warnings.append(
                "Optional LLM polish was skipped because this researcher has not opted in "
                "to sending excerpts to an external model provider."
            )
        if consent:
            llm_answer = _maybe_llm_answer(run.query, answer, passages, warnings)
        if llm_answer:
            answer = llm_answer
            synthesis["answer_markdown"] = answer
            synthesis["llm_polished"] = True

        claim_ids = _persist_evidence(run, synthesis, passages, llm_answer=bool(llm_answer))
        if failed_agents:
            warnings.append(
                f"{len(failed_agents)} agent(s) failed; their outputs are absent, not silently replaced."
            )

        summary = {
            "answer": answer,
            "plan": run.plan,
            "agent_outputs": synthesis,
            "failed_agents": failed_agents,
            "warnings": warnings,
            "evidence_claim_ids": claim_ids,
            "passage_count": len(passages),
            "paper_count": len(papers),
            "coverage": {
                "project_documents_only": True,
                "papers": len(papers),
                "passages": len(passages),
            },
            "sufficient_evidence": bool(claim_ids),
            "llm_polished": bool(llm_answer),
            "duration_ms": int((time.monotonic() - started) * 1000),
        }
        run.result_summary = summary
        run.status = ResearchRun.STATUS_COMPLETED
        run.completed_at = _now()
        run.token_usage = {}
        run.save(
            update_fields=[
                "result_summary", "status", "completed_at", "token_usage", "updated_at"
            ]
        )
        if run.conversation_id:
            ResearchMessage.objects.create(
                conversation=run.conversation,
                role=ResearchMessage.ROLE_ASSISTANT,
                content=answer,
                metadata={
                    "run_id": str(run.id),
                    "evidence_claim_ids": claim_ids,
                    "warnings": warnings,
                },
            )
        return summary
    except Exception as exc:
        logger.exception("Research run %s failed", run.id)
        run.status = ResearchRun.STATUS_FAILED
        run.error = f"{type(exc).__name__}: {exc}"
        run.completed_at = _now()
        run.save(update_fields=["status", "error", "completed_at", "updated_at"])
        raise


def _persist_evidence(run, synthesis, passages, llm_answer=False):
    """Create EvidenceClaim + EvidenceReference rows.

    For an LLM-written answer, the answer itself is re-checked against
    passages; unsupported sentences are stored with an unsupported status
    rather than promoted.
    """
    candidates = []
    for key in ("established_findings", "interpretations"):
        for item in synthesis.get(key, []):
            candidates.append({"text": item.get("finding", ""), "evidence": item.get("evidence") or []})
    for item in synthesis.get("disagreements", []):
        candidates.append({"text": item.get("statement", ""), "evidence": item.get("evidence") or []})
    if llm_answer:
        for sentence in claims_from_text(synthesis.get("answer_markdown", ""), max_claims=20):
            candidates.append({"text": sentence, "evidence": []})

    created_ids = []
    seen = set()
    for candidate in candidates:
        text = (candidate.get("text") or "").strip()
        if not text or len(text) < 20:
            continue
        key = re.sub(r"\s+", " ", text.lower())[:220]
        if key in seen:
            continue
        seen.add(key)
        support = support_for_claim(text, passages)
        if support is None and candidate.get("evidence"):
            # The synthesis already attached a passage; verify it directly.
            ref = candidate["evidence"][0]
            passage = next(
                (p for p in passages if p.get("passage_id") == ref.get("passage_id")), None
            )
            if passage:
                support = support_for_claim(text, [passage])
        if support is None:
            status = EvidenceClaim.STATUS_UNSUPPORTED
            relationship = EvidenceReference.REL_INSUFFICIENT
            passage = None
            confidence = None
            excerpt = ""
        else:
            status = support["status"]
            relationship = support["relationship"]
            passage = support["passage"]
            confidence = support["confidence"]
            excerpt = support["excerpt"]

        with transaction.atomic():
            claim = EvidenceClaim.objects.create(
                run=run,
                project=run.project,
                claim_text=text[:4000],
                status=status,
                reviewer_notes=(
                    "Automatically checked against project passages; human review has not "
                    "established scientific correctness."
                ),
            )
            EvidenceReference.objects.create(
                claim=claim,
                paper_id=passage.get("paper_id") if passage else None,
                document_id=passage.get("document_id") if passage else None,
                page_number=passage.get("page_number") if passage else None,
                excerpt=excerpt,
                relationship_type=relationship,
                confidence=confidence,
            )
        created_ids.append(str(claim.id))
    return created_ids


def run_research_job(job):
    run_id = (job.payload or {}).get("research_run_id")
    try:
        run = ResearchRun.objects.select_related("project").get(pk=run_id)
    except ResearchRun.DoesNotExist:
        return {"error": "Research run not found", "research_run_id": run_id}
    return execute_research_run(run, request_id="")


def create_research_run(project, user, query, *, conversation=None, request_id=""):
    return ResearchRun.objects.create(
        project=project,
        user=user,
        conversation=conversation,
        query=query,
        status=ResearchRun.STATUS_QUEUED,
        model_configuration={
            "answer": "retrieval-extractive",
            "llm_polish": bool(getattr(settings, "PLATFORM_RESEARCH_LLM_ENABLED", False)),
            "embedding_provider": getattr(settings, "PLATFORM_EMBEDDING_PROVIDER", "none"),
        },
        request_id=request_id,
    )


# ── Streaming event model ────────────────────────────────────────────────────
def build_events(run, cursor=0):
    """Return (events, next_cursor) for the run's deterministic event sequence.

    The sequence is rebuilt from persisted state, so a client can reconnect and
    resume from its cursor without a separate append-only event table.
    """
    events = []
    index = 0

    def add(event_type, payload):
        nonlocal index
        events.append(
            {
                "event_id": index,
                "type": event_type,
                "request_id": run.request_id,
                "project_id": str(run.project_id),
                "research_run_id": str(run.id),
                **payload,
            }
        )
        index += 1

    add("research_started", {"query": run.query, "status": run.status})
    if run.plan:
        add("research_plan", {"plan": run.plan})
    for execution in run.agent_executions.order_by("created_at"):
        add(
            "agent_started",
            {"agent": execution.agent_type, "agent_execution_id": str(execution.id)},
        )
        if execution.status == ResearchAgentExecution.STATUS_COMPLETED:
            add(
                "agent_completed",
                {
                    "agent": execution.agent_type,
                    "duration_ms": execution.execution_duration_ms,
                    "output_summary": _summarize_agent_output(execution.output),
                },
            )
        elif execution.status == ResearchAgentExecution.STATUS_FAILED:
            add(
                "agent_completed",
                {
                    "agent": execution.agent_type,
                    "status": "failed",
                    "error": execution.error,
                },
            )
    claims = list(run.evidence_claims.all())
    if claims:
        add(
            "evidence_extracted",
            {
                "count": len(claims),
                "claims": [
                    {
                        "id": str(claim.id),
                        "text": claim.claim_text,
                        "status": claim.status,
                        "references": [
                            {
                                "paper_id": str(ref.paper_id) if ref.paper_id else None,
                                "document_id": str(ref.document_id) if ref.document_id else None,
                                "page_number": ref.page_number,
                                "excerpt": ref.excerpt,
                                "relationship": ref.relationship_type,
                            }
                            for ref in claim.references.all()
                        ],
                    }
                    for claim in claims[:60]
                ],
            },
        )
    if run.status in {ResearchRun.STATUS_COMPLETED, ResearchRun.STATUS_FAILED, ResearchRun.STATUS_CANCELLED}:
        answer = (run.result_summary or {}).get("answer", "")
        for chunk_index in range(0, len(answer), 1800):
            add(
                "answer_chunk",
                {"chunk_index": chunk_index // 1800, "content": answer[chunk_index : chunk_index + 1800]},
            )
        if run.status == ResearchRun.STATUS_COMPLETED:
            add(
                "research_completed",
                {
                    "summary": {
                        key: (run.result_summary or {}).get(key)
                        for key in (
                            "warnings",
                            "coverage",
                            "failed_agents",
                            "evidence_claim_ids",
                            "sufficient_evidence",
                            "duration_ms",
                            "llm_polished",
                        )
                    },
                    "answer": answer,
                },
            )
        elif run.status == ResearchRun.STATUS_CANCELLED:
            add("research_cancelled", {"message": "Research run cancelled."})
        else:
            add("research_failed", {"error": run.error or "Research run failed."})
    return events[cursor:], len(events)


def _summarize_agent_output(output):
    if not isinstance(output, dict):
        return {}
    summary = {}
    for key in (
        "papers", "themes", "findings", "limitations", "gaps", "checks",
        "designs", "reported_statistics", "issues", "suggestions",
    ):
        value = output.get(key)
        if isinstance(value, list):
            summary[key] = len(value)
    if output.get("coverage"):
        summary["coverage"] = output["coverage"]
    return summary