"""Research gap discovery and corpus trend analytics.

Both services are explicit about their corpus: counts describe the project's
library, not the scientific literature as a whole, and gaps are hypotheses.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date, datetime, timezone

from ..models import (
    DocumentPassage,
    GapReport,
    KnowledgeEntity,
    LibraryItem,
    Paper,
    ResearchDocument,
)
from . import evidence as evidence_service
from .agents import ResearchGapAgent
from .graph import METHOD_TERMS, _project_papers


def _project_passages(project, limit=4000):
    queryset = DocumentPassage.objects.filter(
        document__project=project, document__deleted_at__isnull=True
    ).select_related("document", "document__paper")
    return list(queryset[:limit])


def _gap_corpus_passages(project, limit=4000):
    """All project passages in the shape the gap agent expects.

    Gap discovery must inspect limitation and future-work statements even when
    they do not share vocabulary with the query; ranking only by the query
    would systematically hide those passages.
    """
    rows = DocumentPassage.objects.filter(
        document__project=project, document__deleted_at__isnull=True
    ).select_related("document", "document__paper")[:limit]
    passages = []
    for passage in rows:
        passages.append(
            {
                "passage_id": str(passage.id),
                "text": passage.text,
                "page_number": passage.page_number,
                "section": passage.section,
                "char_start": passage.char_start,
                "char_end": passage.char_end,
                "document_id": str(passage.document_id),
                "document_title": passage.document.original_filename,
                "paper_id": str(passage.document.paper_id)
                if passage.document.paper_id else None,
                "paper_title": passage.document.paper.canonical_title
                if passage.document.paper else "",
                "paper_year": passage.document.paper.publication_year
                if passage.document.paper else None,
                "score": 1.0,
            }
        )
    return passages


def generate_gap_report(project, domain, query="", user=None):
    """Run the gap agent over project passages and persist a reviewable report."""
    passages = _gap_corpus_passages(project)
    context = {
        "query": query or domain,
        "passages": passages,
        "project_domain": domain,
        "agent_outputs": {},
    }
    output = ResearchGapAgent().execute(context)
    papers = _project_papers(project)
    years = [paper.publication_year for paper in papers if paper.publication_year]
    corpus = {
        "papers": papers.count(),
        "passages_considered": len(passages),
        "year_range": [min(years), max(years)] if years else [],
        "providers": sorted(
            {
                provider
                for paper in papers.prefetch_related("source_records")
                for provider in paper.source_records.values_list("provider", flat=True)
            }
        ),
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "coverage_warning": (
            "This report describes only the project's current library. A candidate gap "
            "is not evidence that no study exists; a documented multi-database search "
            "is required before treating it as a gap."
        ),
    }
    report = GapReport.objects.create(
        project=project,
        created_by=user if getattr(user, "is_authenticated", False) else None,
        domain=domain,
        query=query,
        candidate_gaps=output.get("gaps", []),
        corpus=corpus,
        status=GapReport.STATUS_DRAFT,
    )
    return report


def project_trends(project, query=""):
    """Publication, topic, method, dataset and collaboration trends."""
    papers = list(_project_papers(project).prefetch_related("authorships__author", "source_records"))
    current_year = date.today().year
    by_year = Counter()
    citations_by_year = defaultdict(list)
    topics = Counter()
    venues = Counter()
    authors = Counter()
    coauthor_pairs = Counter()
    for paper in papers:
        if paper.publication_year:
            by_year[paper.publication_year] += 1
            citations_by_year[paper.publication_year].append(paper.citation_count or 0)
        for keyword in paper.keywords or []:
            topics[str(keyword).lower()] += 1
        if paper.venue:
            venues[paper.venue] += 1
        names = [authorship.author.canonical_name for authorship in paper.authorships.all()]
        for name in names:
            authors[name] += 1
        for index, left in enumerate(names):
            for right in names[index + 1 :]:
                coauthor_pairs[tuple(sorted([left, right]))] += 1

    passages = _project_passages(project, limit=3000)
    methods = Counter()
    datasets = Counter()
    for passage in passages:
        for term, pattern in METHOD_TERMS.items():
            if re.search(pattern, passage.text, re.I):
                methods[term] += 1
        for match in re.finditer(r"([A-Z][A-Za-z0-9\- ]{2,40})\s+(?:dataset|corpus|benchmark)", passage.text):
            datasets[match.group(1).strip()] += 1

    recent_topics = Counter()
    older_topics = Counter()
    for paper in papers:
        if not paper.publication_year:
            continue
        target = recent_topics if paper.publication_year >= current_year - 2 else older_topics
        for keyword in paper.keywords or []:
            target[str(keyword).lower()] += 1
    emerging = []
    for topic, recent_count in recent_topics.items():
        older_count = older_topics.get(topic, 0)
        if recent_count >= 1 and recent_count > older_count:
            emerging.append(
                {
                    "topic": topic,
                    "recent_count": recent_count,
                    "earlier_count": older_count,
                    "signal": "emerging_topic_hypothesis",
                }
            )

    years = sorted(by_year)
    return {
        "corpus": {
            "project_id": str(project.id),
            "papers": len(papers),
            "passages": len(passages),
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "coverage_warning": "Trends describe this project's library, not the whole literature.",
        },
        "publication_volume_by_year": [
            {"year": year, "papers": by_year[year]} for year in years
        ],
        "citation_trend_by_year": [
            {
                "year": year,
                "average_citations": round(
                    sum(citations_by_year[year]) / max(1, len(citations_by_year[year])), 3
                ),
                "papers": len(citations_by_year[year]),
            }
            for year in years
        ],
        "topic_frequency": [
            {"topic": topic, "count": count} for topic, count in topics.most_common(20)
        ],
        "methodology_popularity": [
            {"method": method, "passage_mentions": count}
            for method, count in methods.most_common(15)
        ],
        "dataset_mentions": [
            {"candidate_dataset": name, "mentions": count}
            for name, count in datasets.most_common(15)
        ],
        "venue_frequency": [
            {"venue": venue, "count": count} for venue, count in venues.most_common(15)
        ],
        "author_collaboration": {
            "authors": [
                {"author": name, "papers": count} for name, count in authors.most_common(30)
            ],
            "coauthor_edges": [
                {"source": pair[0], "target": pair[1], "papers": count}
                for pair, count in coauthor_pairs.most_common(50)
            ],
        },
        "emerging_directions": emerging[:15],
        "time_range": [years[0], years[-1]] if years else [],
    }


def paper_connections(project, paper_id, limit=30):
    """Connections for one paper from graph relations, with evidence counts."""
    entities = KnowledgeEntity.objects.filter(
        project=project,
        entity_type=KnowledgeEntity.TYPE_PAPER,
        metadata__paper_id=str(paper_id),
    )
    entity = entities.first()
    if not entity:
        return {"paper_id": str(paper_id), "connections": [], "note": "Paper is not in the graph yet."}
    relations = entity.outgoing_relations.select_related("target")[:limit]
    incoming = entity.incoming_relations.select_related("source")[:limit]
    return {
        "paper_id": str(paper_id),
        "entity_id": str(entity.id),
        "connections": [
            {
                "direction": "outgoing",
                "relation": relation.relation_type,
                "entity": {
                    "id": str(relation.target_id),
                    "type": relation.target.entity_type,
                    "name": relation.target.name,
                },
                "provenance": relation.provenance,
            }
            for relation in relations
        ]
        + [
            {
                "direction": "incoming",
                "relation": relation.relation_type,
                "entity": {
                    "id": str(relation.source_id),
                    "type": relation.source.entity_type,
                    "name": relation.source.name,
                },
                "provenance": relation.provenance,
            }
            for relation in incoming
        ],
        "note": "Connections are derived from stored metadata and passages and retain provenance.",
    }