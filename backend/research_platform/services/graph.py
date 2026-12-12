"""Knowledge graph construction and lazy traversal.

Entities and relations are derived from stored metadata and passages with
provenance attached.  The graph endpoint never returns the whole graph: it
expands one neighbourhood at a time.
"""

from __future__ import annotations

import re
from collections import deque

from django.db import transaction

from ..models import (
    DocumentPassage,
    KnowledgeEntity,
    KnowledgeRelation,
    LibraryItem,
    Paper,
    ResearchDocument,
)
from .evidence import tokenize

METHOD_TERMS = {
    "experiment": r"\bexperiment(?:al)?\b",
    "survey": r"\bsurvey\b",
    "interview": r"\binterview\b",
    "randomized controlled trial": r"randomi[sz]ed controlled trial|\brct\b",
    "case study": r"\bcase study\b",
    "meta-analysis": r"meta[- ]analysis",
    "simulation": r"\bsimulation\b",
    "regression": r"\bregression\b",
    "longitudinal study": r"\blongitudinal\b",
    "cross-sectional study": r"cross[- ]sectional",
}
DATASET_TERMS = re.compile(
    r"\b(dataset|corpus|benchmark|survey sample|cohort|panel data)\b", re.I
)


def _canonical(value):
    return re.sub(r"\s+", " ", (value or "").strip().lower())[:300]


def _entity(project, entity_type, name, metadata=None, provenance=None):
    key = _canonical(name)
    if not key:
        return None
    entity, created = KnowledgeEntity.objects.get_or_create(
        project=project,
        entity_type=entity_type,
        canonical_key=key,
        defaults={
            "name": name.strip()[:300],
            "metadata": metadata or {},
            "provenance": provenance or {},
        },
    )
    if not created and metadata:
        merged = {**entity.metadata, **metadata}
        if merged != entity.metadata:
            entity.metadata = merged
            entity.save(update_fields=["metadata", "updated_at"])
    return entity


def _relation(project, source, target, relation_type, provenance=None, confidence=None):
    if not source or not target or source.pk == target.pk:
        return None
    relation, created = KnowledgeRelation.objects.get_or_create(
        source=source,
        target=target,
        relation_type=relation_type,
        defaults={
            "project": project,
            "provenance": provenance or {},
            "confidence": confidence,
        },
    )
    return relation


def _project_papers(project):
    from_documents = ResearchDocument.objects.filter(
        project=project, paper__isnull=False, deleted_at__isnull=True
    ).values_list("paper_id", flat=True)
    from_library = LibraryItem.objects.filter(project=project).values_list("paper_id", flat=True)
    return Paper.objects.filter(pk__in=set(list(from_documents) + list(from_library)))


def sync_project_graph(project):
    """Rebuild the derived graph for a project.

    Derived entities/relations are replaced; the authoritative paper records
    and passages are untouched.  This makes the graph safe to regenerate at
    any time.
    """
    with transaction.atomic():
        KnowledgeRelation.objects.filter(project=project).delete()
        KnowledgeEntity.objects.filter(project=project).delete()

        project_entity = _entity(
            project,
            KnowledgeEntity.TYPE_PROJECT,
            project.title,
            metadata={"project_id": str(project.id), "domain": project.research_domain},
            provenance={"type": "project_record", "project_id": str(project.id)},
        )
        for question in project.research_questions.all():
            q_entity = _entity(
                project,
                KnowledgeEntity.TYPE_RESEARCH_QUESTION,
                question.question[:300],
                metadata={"question_id": str(question.id), "status": question.status},
                provenance={"type": "research_question", "question_id": str(question.id)},
            )
            _relation(
                project, project_entity, q_entity, "has_research_question",
                {"source": "research_question", "question_id": str(question.id)},
            )

        papers = list(_project_papers(project).prefetch_related("authorships__author", "source_records"))
        paper_entities = {}
        doi_index = {}
        for paper in papers:
            p_entity = _entity(
                project,
                KnowledgeEntity.TYPE_PAPER,
                paper.canonical_title,
                metadata={
                    "paper_id": str(paper.id),
                    "year": paper.publication_year,
                    "doi": paper.doi,
                    "citation_count": paper.citation_count,
                    "open_access": paper.open_access,
                    "metadata_status": paper.metadata_status,
                },
                provenance={"type": "paper_metadata", "paper_id": str(paper.id)},
            )
            paper_entities[str(paper.id)] = p_entity
            if paper.doi:
                doi_index[paper.doi.lower()] = paper.id
            for authorship in paper.authorships.all():
                author = authorship.author
                a_entity = _entity(
                    project,
                    KnowledgeEntity.TYPE_AUTHOR,
                    author.canonical_name,
                    metadata={"orcid_id": author.orcid_id},
                    provenance={"type": "paper_metadata", "paper_id": str(paper.id)},
                )
                _relation(
                    project, a_entity, p_entity, "wrote",
                    {"source": "paper_metadata", "paper_id": str(paper.id)},
                )
                if author.affiliation:
                    inst = _entity(
                        project,
                        KnowledgeEntity.TYPE_INSTITUTION,
                        author.affiliation,
                        provenance={"type": "paper_metadata", "paper_id": str(paper.id)},
                    )
                    _relation(
                        project, a_entity, inst, "affiliated_with",
                        {"source": "paper_metadata", "paper_id": str(paper.id)},
                    )
            for keyword in (paper.keywords or [])[:12]:
                topic = _entity(
                    project,
                    KnowledgeEntity.TYPE_TOPIC,
                    str(keyword),
                    provenance={"type": "paper_keyword", "paper_id": str(paper.id)},
                )
                _relation(
                    project, p_entity, topic, "investigates",
                    {"source": "paper_keyword", "paper_id": str(paper.id)},
                )
            # Citation edges whose target is present in the project corpus.
            for source_record in paper.source_records.all():
                for ref in (source_record.raw_metadata or {}).get("references", [])[:200]:
                    target_id = doi_index.get(str(ref).lower())
                    if target_id and str(target_id) != str(paper.id):
                        _relation(
                            project,
                            p_entity,
                            paper_entities.get(str(target_id)),
                            "cites",
                            {"source": source_record.provider, "retrieved_at": source_record.retrieved_at.isoformat()},
                        )
            # Methodology and dataset entities from the paper's passages.
            passages = DocumentPassage.objects.filter(document__paper=paper)[:200]
            for term, pattern in METHOD_TERMS.items():
                if any(re.search(pattern, passage.text, re.I) for passage in passages):
                    m_entity = _entity(
                        project,
                        KnowledgeEntity.TYPE_METHODOLOGY,
                        term,
                        provenance={"type": "passage_detection", "paper_id": str(paper.id)},
                    )
                    _relation(
                        project, p_entity, m_entity, "uses_methodology",
                        {"source": "passage_detection", "paper_id": str(paper.id)},
                    )
            for passage in passages:
                if DATASET_TERMS.search(passage.text):
                    sentence = passage.text[:200]
                    d_entity = _entity(
                        project,
                        KnowledgeEntity.TYPE_DATASET,
                        sentence,
                        provenance={
                            "type": "passage_detection",
                            "paper_id": str(paper.id),
                            "document_id": str(passage.document_id),
                            "page": passage.page_number,
                        },
                    )
                    _relation(
                        project, p_entity, d_entity, "evaluates_dataset",
                        {"source": "passage_detection", "paper_id": str(paper.id)},
                    )
                    break
    return {
        "entities": KnowledgeEntity.objects.filter(project=project).count(),
        "relations": KnowledgeRelation.objects.filter(project=project).count(),
    }


def _node(entity):
    return {
        "id": str(entity.id),
        "type": entity.entity_type,
        "name": entity.name,
        "metadata": entity.metadata,
        "provenance": entity.provenance,
    }


def _edge(relation):
    return {
        "id": str(relation.id),
        "source": str(relation.source_id),
        "target": str(relation.target_id),
        "type": relation.relation_type,
        "provenance": relation.provenance,
        "confidence": relation.confidence,
    }


def expand_graph(project, *, entity_id=None, relation_type="", year_from=None, year_to=None,
                 entity_type="", limit=60):
    """Return a bounded neighbourhood, not the whole graph."""
    limit = max(1, min(int(limit), 200))
    entities = KnowledgeEntity.objects.filter(project=project)
    if entity_type:
        entities = entities.filter(entity_type=entity_type)
    if year_from or year_to:
        # Year filters apply to paper entities (the metadata carries the year).
        papers = entities.filter(entity_type=KnowledgeEntity.TYPE_PAPER)
        filtered_ids = []
        for paper in papers:
            year = (paper.metadata or {}).get("year")
            if year_from and (year or 0) < int(year_from):
                continue
            if year_to and (year or 9999) > int(year_to):
                continue
            filtered_ids.append(paper.id)
        entities = entities.filter(pk__in=filtered_ids)

    if entity_id:
        try:
            centre = KnowledgeEntity.objects.get(pk=entity_id, project=project)
        except (KnowledgeEntity.DoesNotExist, ValueError):
            return {"nodes": [], "edges": [], "truncated": False, "centre": None}
        relations = KnowledgeRelation.objects.filter(project=project).filter(
            models_q_source_or_target(centre.id)
        )
        if relation_type:
            relations = relations.filter(relation_type=relation_type)
        relations = relations.select_related("source", "target")[:limit]
        node_ids = {centre.id}
        edges = []
        for relation in relations:
            edges.append(_edge(relation))
            node_ids.add(relation.source_id)
            node_ids.add(relation.target_id)
        nodes = [_node(entity) for entity in KnowledgeEntity.objects.filter(pk__in=node_ids)]
        return {
            "nodes": nodes,
            "edges": edges,
            "centre": str(centre.id),
            "truncated": len(edges) >= limit,
        }

    relations_qs = KnowledgeRelation.objects.filter(project=project)
    if relation_type:
        relations_qs = relations_qs.filter(relation_type=relation_type)
    relations = list(relations_qs.select_related("source", "target")[:limit])
    node_ids = set()
    for relation in relations:
        node_ids.add(relation.source_id)
        node_ids.add(relation.target_id)
    if not node_ids:
        node_ids = set(entities.values_list("id", flat=True)[:limit])
    nodes = [_node(entity) for entity in KnowledgeEntity.objects.filter(pk__in=node_ids)[:limit]]
    return {
        "nodes": nodes,
        "edges": [_edge(relation) for relation in relations],
        "centre": None,
        "truncated": len(relations) >= limit,
    }


def models_q_source_or_target(entity_id):
    from django.db.models import Q

    return Q(source_id=entity_id) | Q(target_id=entity_id)


def citation_path(project, source_id, target_id, max_depth=4):
    """Shortest citation path between two paper entities (BFS)."""
    if str(source_id) == str(target_id):
        return {"path": [str(source_id)], "edges": []}
    queue = deque([(str(source_id), [str(source_id)], [])])
    visited = {str(source_id)}
    while queue:
        current, path, edges = queue.popleft()
        if len(path) > max_depth:
            continue
        relations = KnowledgeRelation.objects.filter(
            project=project, relation_type="cites", source_id=current
        ).select_related("target")
        for relation in relations:
            next_id = str(relation.target_id)
            if next_id in visited:
                continue
            new_edges = edges + [_edge(relation)]
            if next_id == str(target_id):
                return {"path": path + [next_id], "edges": new_edges}
            visited.add(next_id)
            queue.append((next_id, path + [next_id], new_edges))
    return {"path": [], "edges": [], "found": False}


def export_graph(project):
    entities = [_node(entity) for entity in KnowledgeEntity.objects.filter(project=project)]
    relations = [
        _edge(relation)
        for relation in KnowledgeRelation.objects.filter(project=project).select_related(
            "source", "target"
        )
    ]
    return {
        "project_id": str(project.id),
        "entities": entities,
        "relations": relations,
        "provenance_note": "Every relation retains its source; derived relations are regenerable.",
    }