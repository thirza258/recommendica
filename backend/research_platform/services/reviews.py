"""Systematic review workflow services: search, screening, PRISMA and export."""

from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone

from django.db import transaction
from django.utils import timezone as dj_timezone

from ..models import (
    DataExtraction,
    DataExtractionSchema,
    QualityAssessment,
    ReviewAssignment,
    ReviewProtocolVersion,
    ReviewSearch,
    ReviewStudy,
    ScreeningDecision,
    SystematicReview,
)
from . import providers
from .evidence import tokenize

FRAMEWORKS = {
    "pico": {
        "label": "PICO",
        "fields": [
            {"key": "population", "label": "Population"},
            {"key": "intervention", "label": "Intervention"},
            {"key": "comparison", "label": "Comparison"},
            {"key": "outcomes", "label": "Outcomes"},
        ],
    },
    "picoc": {
        "label": "PICOC",
        "fields": [
            {"key": "population", "label": "Population"},
            {"key": "intervention", "label": "Intervention"},
            {"key": "comparison", "label": "Comparison"},
            {"key": "outcomes", "label": "Outcomes"},
            {"key": "context", "label": "Context"},
        ],
    },
    "spider": {
        "label": "SPIDER",
        "fields": [
            {"key": "sample", "label": "Sample"},
            {"key": "phenomenon", "label": "Phenomenon of interest"},
            {"key": "design", "label": "Design"},
            {"key": "evaluation", "label": "Evaluation"},
            {"key": "research_type", "label": "Research type"},
        ],
    },
    "peco": {
        "label": "PECO",
        "fields": [
            {"key": "population", "label": "Population"},
            {"key": "exposure", "label": "Exposure"},
            {"key": "comparison", "label": "Comparison"},
            {"key": "outcomes", "label": "Outcomes"},
        ],
    },
}

DEFAULT_EXTRACTION_FIELDS = [
    {"key": "study_id", "label": "Study ID", "type": "text"},
    {"key": "authors", "label": "Authors", "type": "text"},
    {"key": "publication_year", "label": "Publication year", "type": "number"},
    {"key": "venue", "label": "Venue", "type": "text"},
    {"key": "doi", "label": "DOI", "type": "text"},
    {"key": "research_objective", "label": "Research objective", "type": "long_text"},
    {"key": "research_questions", "label": "Research questions", "type": "long_text"},
    {"key": "methodology", "label": "Methodology", "type": "long_text"},
    {"key": "research_design", "label": "Research design", "type": "text"},
    {"key": "sample_size", "label": "Sample size", "type": "number"},
    {"key": "population", "label": "Population", "type": "text"},
    {"key": "dataset", "label": "Dataset", "type": "text"},
    {"key": "variables", "label": "Variables", "type": "long_text"},
    {"key": "experimental_setup", "label": "Experimental setup", "type": "long_text"},
    {"key": "findings", "label": "Findings", "type": "long_text"},
    {"key": "limitations", "label": "Limitations", "type": "long_text"},
    {"key": "future_work", "label": "Future work", "type": "long_text"},
    {"key": "reproducibility", "label": "Code/data availability", "type": "long_text"},
]

DEFAULT_QUALITY_FRAMEWORKS = {
    "qualitative": {
        "label": "Qualitative study appraisal",
        "criteria": [
            "Is the research question clearly stated?",
            "Is the sampling strategy appropriate and described?",
            "Is data collection transparent?",
            "Is the analysis traceable to the data?",
            "Are researcher positionality and ethics addressed?",
        ],
    },
    "quantitative": {
        "label": "Quantitative study appraisal",
        "criteria": [
            "Is the design appropriate for the question?",
            "Is the sample representative and adequately sized?",
            "Are measures reliable and valid?",
            "Are statistical assumptions reported?",
            "Are limitations acknowledged?",
        ],
    },
    "mixed_methods": {
        "label": "Mixed-methods appraisal",
        "criteria": [
            "Are qualitative and quantitative components justified?",
            "Is integration of findings explicit?",
            "Are sampling and analysis transparent?",
            "Are divergences discussed?",
            "Are limitations acknowledged?",
        ],
    },
    "rct": {
        "label": "Randomised controlled trial (risk of bias)",
        "criteria": [
            "Was allocation sequence random and concealed?",
            "Were participants and assessors blinded where feasible?",
            "Was outcome data complete?",
            "Were all outcomes reported?",
            "Were analyses pre-specified?",
        ],
    },
    "observational": {
        "label": "Observational study appraisal",
        "criteria": [
            "Was the cohort or sample defined clearly?",
            "Were confounders measured and addressed?",
            "Was follow-up adequate?",
            "Were outcomes assessed consistently?",
            "Are causal claims proportionate to the design?",
        ],
    },
}


def protocol_templates():
    return {
        "frameworks": FRAMEWORKS,
        "extraction_fields": DEFAULT_EXTRACTION_FIELDS,
        "quality_frameworks": DEFAULT_QUALITY_FRAMEWORKS,
    }


def version_protocol(review, protocol, user=None, change_note=""):
    review.protocol = protocol
    review.protocol_version = (review.protocol_version or 1) + 1
    review.save(update_fields=["protocol", "protocol_version", "updated_at"])
    ReviewProtocolVersion.objects.create(
        review=review,
        version=review.protocol_version,
        protocol=protocol,
        created_by=user if getattr(user, "is_authenticated", False) else None,
        change_note=change_note,
    )
    return review


def execute_review_search(review, *, query, providers_list=None, filters=None, limit=25):
    """Execute a documented search and add the unique papers to the review."""
    filters = filters or {}
    result = providers.search_and_rank(
        query, providers=providers_list, filters=filters, limit=limit
    )
    papers = providers.upsert_papers(result["items"])
    # upsert_papers preserves input order and may repeat a paper when two
    # providers' records collapsed under one canonical record.
    seen = set()
    unique_papers = []
    for paper in papers:
        if paper.id not in seen:
            seen.add(paper.id)
            unique_papers.append(paper)

    search = ReviewSearch.objects.create(
        review=review,
        provider=",".join(providers_list) if providers_list else "all",
        search_query=query,
        filters=filters,
        results_count=len(result["items"]),
        provider_status=result["provider_status"],
    )
    created = 0
    for paper in unique_papers:
        study, was_created = ReviewStudy.objects.get_or_create(
            review=review, paper=paper, defaults={"source_search": search}
        )
        if was_created:
            created += 1
            study.ai_suggestion = suggest_relevance(study, review)
            study.save(update_fields=["ai_suggestion", "updated_at"])
    review.status = SystematicReview.STATUS_SCREENING
    review.save(update_fields=["status", "updated_at"])
    return {
        "search_id": str(search.id),
        "results": len(result["items"]),
        "unique_records": len(unique_papers),
        "new_studies": created,
        "duplicate_records": result.get("duplicate_count", 0),
        "provider_status": result["provider_status"],
        "unsupported_filters": result.get("unsupported_filters", {}),
        "ranking_config": result["ranking_config"],
    }


def suggest_relevance(study, review):
    """Protocol-aware relevance suggestion.  It is advice, never a decision."""
    protocol = review.protocol or {}
    criteria = protocol.get("inclusion_criteria") or []
    if isinstance(criteria, str):
        criteria = [criteria]
    text = f"{study.paper.canonical_title}\n{study.paper.abstract}"
    tokens = set(tokenize(text))
    matched = []
    for criterion in criteria:
        terms = set(tokenize(str(criterion)))
        if not terms:
            continue
        overlap = len(terms & tokens) / len(terms)
        if overlap >= 0.25:
            matched.append({"criterion": criterion, "overlap": round(overlap, 3)})
    excluded = []
    for criterion in protocol.get("exclusion_criteria") or []:
        terms = set(tokenize(str(criterion)))
        if terms and len(terms & tokens) / len(terms) >= 0.35:
            excluded.append(criterion)
    score = min(1.0, sum(item["overlap"] for item in matched) / max(1, len(criteria) or 1))
    if excluded:
        suggested = "exclude"
        explanation = "Text matches exclusion criteria; human review required."
    elif score >= 0.45:
        suggested = "include"
        explanation = "Abstract overlaps with documented inclusion criteria."
    elif score >= 0.2:
        suggested = "maybe"
        explanation = "Partial overlap with inclusion criteria; inspect the full text."
    else:
        suggested = "needs_discussion"
        explanation = "Insufficient overlap with the documented protocol."
    return {
        "suggested_decision": suggested,
        "confidence": round(score, 3),
        "matched_inclusion_criteria": matched,
        "matched_exclusion_criteria": excluded,
        "explanation": explanation,
        "uncertainty": "This is a lexical protocol match, not a scientific judgement. "
        "A human reviewer must decide.",
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def record_decision(study, reviewer, *, stage, decision, reason="", comments="", is_blind=True):
    """Append a screening decision, superseding this reviewer's previous one."""
    if stage not in {"title_abstract", "full_text"}:
        raise ValueError(f"Invalid screening stage: {stage}")
    valid = {choice for choice, _ in ReviewStudy.SCREENING_CHOICES}
    if decision not in valid:
        raise ValueError(f"Invalid decision: {decision}")
    with transaction.atomic():
        ScreeningDecision.objects.filter(
            study=study, reviewer=reviewer, stage=stage, is_current=True
        ).update(is_current=False, superseded_at=dj_timezone.now())
        record = ScreeningDecision.objects.create(
            study=study,
            reviewer=reviewer,
            stage=stage,
            decision=decision,
            reason=reason,
            comments=comments,
            is_blind=is_blind,
        )
        resolve_study(study)
    return record


def resolve_study(study):
    """Derive the study's state from its current reviewer decisions."""
    title_decisions = list(study.decisions.filter(stage="title_abstract", is_current=True))
    full_decisions = list(study.decisions.filter(stage="full_text", is_current=True))
    updates = {}
    if full_decisions:
        values = {decision.decision for decision in full_decisions}
        if len(values) > 1:
            updates.update(
                screening_status=ReviewStudy.SCREENING_DISCUSSION,
                final_decision=ReviewStudy.SCREENING_DISCUSSION,
                full_text_status=ReviewStudy.FULLTEXT_PENDING,
            )
        else:
            value = next(iter(values))
            updates["final_decision"] = value
            updates["full_text_status"] = (
                ReviewStudy.FULLTEXT_ELIGIBLE
                if value == ReviewStudy.SCREENING_INCLUDE
                else ReviewStudy.FULLTEXT_EXCLUDED
                if value == ReviewStudy.SCREENING_EXCLUDE
                else ReviewStudy.FULLTEXT_PENDING
            )
            if value in (ReviewStudy.SCREENING_INCLUDE, ReviewStudy.SCREENING_EXCLUDE):
                updates["screening_status"] = value
    elif title_decisions:
        values = {decision.decision for decision in title_decisions}
        if len(values) > 1:
            updates.update(
                screening_status=ReviewStudy.SCREENING_DISCUSSION,
                final_decision=ReviewStudy.SCREENING_DISCUSSION,
            )
        else:
            value = next(iter(values))
            updates["screening_status"] = value
            if value == ReviewStudy.SCREENING_EXCLUDE:
                updates["final_decision"] = ReviewStudy.SCREENING_EXCLUDE
                updates["full_text_status"] = ReviewStudy.FULLTEXT_EXCLUDED
            elif value == ReviewStudy.SCREENING_INCLUDE:
                updates["final_decision"] = ReviewStudy.SCREENING_PENDING
                updates["full_text_status"] = ReviewStudy.FULLTEXT_PENDING
            else:
                updates["final_decision"] = value
    for field, value in updates.items():
        setattr(study, field, value)
    if updates:
        study.save(update_fields=[*updates.keys(), "updated_at"])
    return study


def review_conflicts(review):
    """Studies whose current reviewer decisions disagree."""
    conflicts = []
    for study in review.studies.prefetch_related("decisions__reviewer"):
        for stage in ("title_abstract", "full_text"):
            current = [
                decision
                for decision in study.decisions.all()
                if decision.stage == stage and decision.is_current
            ]
            values = {decision.decision for decision in current}
            if len(values) > 1:
                conflicts.append(
                    {
                        "study_id": str(study.id),
                        "stage": stage,
                        "paper": study.paper.canonical_title,
                        "decisions": [
                            {
                                "reviewer": decision.reviewer.get_username(),
                                "decision": decision.decision,
                                "reason": decision.reason,
                                "at": decision.created_at.isoformat(),
                            }
                            for decision in current
                        ],
                    }
                )
    return {"conflicts": conflicts, "count": len(conflicts)}


def record_extraction(study, reviewer, *, schema_version, extracted_data, source_links=None, notes=""):
    with transaction.atomic():
        DataExtraction.objects.filter(
            study=study, reviewer=reviewer, is_current=True
        ).update(is_current=False, superseded_at=dj_timezone.now())
        return DataExtraction.objects.create(
            study=study,
            reviewer=reviewer,
            schema_version=schema_version,
            extracted_data=extracted_data,
            source_links=source_links or {},
            notes=notes,
            verification_status=DataExtraction.STATUS_PENDING,
        )


def prisma_counts(review):
    """PRISMA 2020 counts derived from recorded workflow events only."""
    searches = review.searches.all()
    identified = sum(search.results_count for search in searches)
    studies = review.studies.select_related("paper").prefetch_related("decisions")
    unique_records = studies.exclude(duplicate_of__isnull=False).count()
    marked_duplicates = studies.exclude(duplicate_of__isnull=True).count()
    duplicates_removed = max(0, identified - unique_records) + marked_duplicates

    def current(stage):
        return ScreeningDecision.objects.filter(
            study__review=review, stage=stage, is_current=True
        ).select_related("study")

    title_decisions = list(current("title_abstract"))
    full_decisions = list(current("full_text"))
    screened_ids = {decision.study_id for decision in title_decisions}
    title_excluded_ids = {
        decision.study_id
        for decision in title_decisions
        if decision.decision == ReviewStudy.SCREENING_EXCLUDE
    }
    sought_ids = {
        decision.study_id
        for decision in title_decisions
        if decision.decision == ReviewStudy.SCREENING_INCLUDE
    }
    retrieved_ids = {
        study.id for study in studies if study.full_text_retrieved is True
    }
    assessed_ids = {decision.study_id for decision in full_decisions}
    full_excluded_ids = {
        decision.study_id
        for decision in full_decisions
        if decision.decision == ReviewStudy.SCREENING_EXCLUDE
    }
    included_ids = {
        decision.study_id
        for decision in full_decisions
        if decision.decision == ReviewStudy.SCREENING_INCLUDE
    }
    # Studies with a final include but no full-text decision (e.g. rapid review
    # protocols) are counted from their recorded final state.
    included_ids |= {
        study.id
        for study in studies
        if study.final_decision == ReviewStudy.SCREENING_INCLUDE
        and study.id not in assessed_ids
    }

    exclusion_reasons = Counter()
    for decision in title_decisions + full_decisions:
        if decision.decision == ReviewStudy.SCREENING_EXCLUDE:
            exclusion_reasons[decision.reason or "Reason not recorded"] += 1

    return {
        "identification": {
            "records_identified": identified,
            "searches": searches.count(),
            "sources": sorted(
                {
                    provider
                    for search in searches
                    for provider in (search.provider or "unknown").split(",")
                }
            ),
        },
        "screening": {
            "duplicates_removed": duplicates_removed,
            "records_screened": len(screened_ids),
            "records_excluded": len(title_excluded_ids),
            "reports_sought_for_retrieval": len(sought_ids),
            "reports_retrieved": len(retrieved_ids),
            "reports_assessed_for_eligibility": len(assessed_ids),
            "reports_excluded": len(full_excluded_ids),
            "studies_included": len(included_ids),
        },
        "exclusion_reasons": [
            {"reason": reason, "count": count}
            for reason, count in exclusion_reasons.most_common()
        ],
        "derivation_note": "Every count is derived from recorded review events stored as "
        "ReviewSearch, ReviewStudy and current ScreeningDecision records. Counts are "
        "never entered by hand.",
    }


def synthesis_data(review):
    included = review.studies.filter(
        final_decision=ReviewStudy.SCREENING_INCLUDE
    ).select_related("paper")
    extractions = DataExtraction.objects.filter(
        study__in=included, is_current=True
    ).select_related("study__paper")
    themes = Counter()
    method_matrix = defaultdict(Counter)
    evidence_table = []
    for extraction in extractions:
        data = extraction.extracted_data or {}
        for key in ("methodology", "research_design", "dataset"):
            value = data.get(key)
            if value:
                method_matrix[key][str(value)[:120]] += 1
        for word in tokenize(str(data.get("findings", "")))[:30]:
            themes[word] += 1
        evidence_table.append(
            {
                "study_id": str(extraction.study_id),
                "paper": extraction.study.paper.canonical_title,
                "reviewer": extraction.reviewer.get_username(),
                "verification_status": extraction.verification_status,
                "data": data,
                "source_links": extraction.source_links,
            }
        )
    quality = QualityAssessment.objects.filter(study__in=included).select_related("study")
    return {
        "included_studies": included.count(),
        "synthesis": {
            "themes": [
                {"theme": theme, "mentions": count} for theme, count in themes.most_common(20)
            ],
            "methodology_matrix": {
                key: [
                    {"value": value, "count": count}
                    for value, count in counter.most_common()
                ]
                for key, counter in method_matrix.items()
            },
            "evidence_table": evidence_table,
            "quality_assessments": [
                {
                    "study_id": str(item.study_id),
                    "framework": item.assessment_framework,
                    "results": item.results,
                    "overall": item.overall_judgement,
                    "reviewer_notes": item.reviewer_notes,
                }
                for item in quality
            ],
            "note": "This is a structured narrative synthesis. It is not a meta-analysis.",
        },
    }


def export_review_csv(review):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "study_id", "title", "doi", "year", "venue", "screening_status",
            "final_decision", "full_text_status", "inclusion_reason", "exclusion_reason",
            "extraction_json",
        ]
    )
    for study in review.studies.select_related("paper").prefetch_related("extractions"):
        extraction = next(
            (item for item in study.extractions.all() if item.is_current), None
        )
        writer.writerow(
            [
                study.id,
                study.paper.canonical_title,
                study.paper.doi,
                study.paper.publication_year or "",
                study.paper.venue,
                study.screening_status,
                study.final_decision,
                study.full_text_status,
                study.inclusion_reason,
                study.exclusion_reason,
                json.dumps(extraction.extracted_data if extraction else {}, ensure_ascii=False),
            ]
        )
    return buffer.getvalue()


def export_review_json(review):
    return {
        "review": {
            "id": str(review.id),
            "title": review.title,
            "type": review.review_type,
            "status": review.status,
            "protocol_version": review.protocol_version,
            "protocol": review.protocol,
        },
        "searches": [
            {
                "provider": search.provider,
                "query": search.search_query,
                "filters": search.filters,
                "executed_at": search.executed_at.isoformat(),
                "results_count": search.results_count,
                "provider_status": search.provider_status,
            }
            for search in review.searches.all()
        ],
        "studies": [
            {
                "id": str(study.id),
                "paper": {
                    "title": study.paper.canonical_title,
                    "doi": study.paper.doi,
                    "year": study.paper.publication_year,
                },
                "screening_status": study.screening_status,
                "final_decision": study.final_decision,
                "full_text_status": study.full_text_status,
                "inclusion_reason": study.inclusion_reason,
                "exclusion_reason": study.exclusion_reason,
                "decisions": [
                    {
                        "reviewer": decision.reviewer.get_username(),
                        "stage": decision.stage,
                        "decision": decision.decision,
                        "reason": decision.reason,
                        "is_current": decision.is_current,
                        "at": decision.created_at.isoformat(),
                    }
                    for decision in study.decisions.select_related("reviewer")
                ],
            }
            for study in review.studies.select_related("paper")
        ],
        "prisma": prisma_counts(review),
        "synthesis": synthesis_data(review),
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "integrity_note": "Counts are derived from recorded review events, not entered manually.",
    }

def prisma_svg(counts):
    """PRISMA 2020-style flow diagram generated from derived counts."""
    from xml.sax.saxutils import escape as xml_escape
    identification = counts["identification"]
    screening = counts["screening"]
    reasons = counts.get("exclusion_reasons", [])
    reason_lines = "".join(
        f"<text x='640' y='{560 + index * 18}' font-size='11' fill='#444'>"
        f"{xml_escape(str(item['reason'])[:60])} ({item['count']})</text>"
        for index, item in enumerate(reasons[:8])
    )
    boxes = [
        ("Records identified", identification["records_identified"], 20, 20),
        ("Duplicates removed", screening["duplicates_removed"], 20, 130),
        ("Records screened", screening["records_screened"], 20, 240),
        ("Reports sought", screening["reports_sought_for_retrieval"], 20, 350),
        ("Reports assessed", screening["reports_assessed_for_eligibility"], 20, 460),
        ("Studies included", screening["studies_included"], 20, 570),
        ("Records excluded (title/abstract)", screening["records_excluded"], 380, 240),
        ("Reports excluded (full text)", screening["reports_excluded"], 380, 460),
    ]
    box_markup = []
    for label, value, x, y in boxes:
        box_markup.append(
            f"<rect x='{x}' y='{y}' width='300' height='64' rx='8' fill='#f6f8fa' "
            f"stroke='#57606a'/><text x='{x + 16}' y='{y + 26}' font-size='13' "
            f"fill='#1f2328'>{label}</text><text x='{x + 16}' y='{y + 50}' "
            f"font-size='20' font-weight='700' fill='#1f2328'>{value}</text>"
        )
    return (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<svg xmlns='http://www.w3.org/2000/svg' width='900' height='680' "
        "viewBox='0 0 900 680'><rect width='900' height='680' fill='white'/>"
        "<text x='20' y='15' font-size='10' fill='#57606a'>PRISMA flow generated from "
        "recorded review events; counts are not editable.</text>"
        + "".join(box_markup)
        + "<path d='M170 84 L170 130' stroke='#57606a' stroke-width='1.5'/>"
        + "<path d='M170 194 L170 240' stroke='#57606a' stroke-width='1.5'/>"
        + "<path d='M170 304 L170 350' stroke='#57606a' stroke-width='1.5'/>"
        + "<path d='M170 414 L170 460' stroke='#57606a' stroke-width='1.5'/>"
        + "<path d='M170 524 L170 570' stroke='#57606a' stroke-width='1.5'/>"
        + "<path d='M320 272 L380 272' stroke='#57606a' stroke-width='1.5'/>"
        + "<path d='M320 492 L380 492' stroke='#57606a' stroke-width='1.5'/>"
        + "<text x='380' y='540' font-size='11' fill='#57606a'>Exclusion reasons:</text>"
        + reason_lines
        + "</svg>"
    )
