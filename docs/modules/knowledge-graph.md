# Knowledge Graph module

**Specification:** `docs/ADVANCED_PRD.md` §3
**Code:** `backend/research_platform/services/graph.py`, `services/gaps.py`,
`views/graph_views.py`, `frontend/src/platform/views/Knowledge.tsx`
**Models:** `KnowledgeEntity`, `KnowledgeRelation`, `GraphView`, `GapReport`

## Implemented

- Derived entities for papers, authors, institutions, topics, methodologies, datasets, research
  questions and projects.
- Typed relations: `wrote`, `affiliated_with`, `investigates`, `uses_methodology`,
  `evaluates_dataset`, `cites`, `has_research_question`.
- Provenance/confidence on relations; rebuild is safe because derived rows are replaced, not
  authoritative records.
- Bounded expansion (`entity_id`, relation type, entity type, year range, limit); citation BFS
  path API; graph export; saved/shareable `GraphView`s.
- Foundational-paper signals, corpus trends, emerging-direction hypotheses, gap reports built from
  reported limitations with supporting studies/passages and coverage warnings.

## API

`GET/POST /projects/{id}/graph/`, `GET graph/export/`, `graph/path/`, `graph/entities/`,
`GET/POST graph/views/`, `GET projects/{id}/papers/{paper_id}/connections/`,
`GET/POST projects/{id}/gaps/`, `GET/PATCH gaps/{id}/`, `GET projects/{id}/trends/`,
`GET projects/{id}/foundational-papers/`.

## Limitations

- The frontend renders a lazy static SVG layout; drag/zoom and multi-select are not implemented.
- Similarity edges are not generated; citation edges require provider reference DOIs.
- Relationship extraction is metadata/pattern based, not an LLM relationship classifier.
- Trend analytics describe the project library only; field normalisation is not applied.