# Implementation roadmap

Status markers reflect the current baseline, not the final product.

| Phase | Scope | Status | Exit criteria |
|---|---|---|---|
| 0 | Repository audit, feature inventory, architecture decisions, regression baseline | Done | Existing pipeline, Write, desktop, courses and deployment understood and preserved |
| 1 | Identity, profiles, organisations, projects, membership/RBAC, private storage, notes, activity, course progress, data export | Done | Users create projects, manage research resources and access only their data |
| 2 | Provider abstraction, multi-source search, canonical metadata, dedupe, PDF ingestion, reader, annotations, collections, imports, saved searches/alerts | Done (baseline) | Discover, import, organise and inspect papers from multiple sources |
| 3 | Planner, specialised agents, evidence model, multi-paper analysis/synthesis, persistent conversations, run monitoring | Done (deterministic baseline) | Multi-step investigations with traceable evidence |
| 4 | Graph entities/relations, citation graph, concept/method extraction, interactive explorer, trends, gap reports | Done (baseline) | Explore relationships and inspect evidence behind proposed gaps |
| 5 | Review protocols, searches, screening, collaboration/adjudication, extraction, quality, PRISMA, exports | Done (baseline) | A complete review can be conducted and documented |
| 6 | Dataset management, profiling, Statistics Lab, experiment tracking, reproducibility, MLflow, isolated notebooks | Partial | Reproducible analyses/experiments; MLflow and isolated notebooks remain |
| 7 | Collaborative manuscripts, versions, evidence-aware writing, citations, templates, validation, publishing, peer review, portfolio | Done (baseline) | Prepare, validate and export manuscripts; collaboration/CRDT and template engines remain |
| 8 | Expanded Academy, practical exercises, desktop sync, teams, institutional workspaces, public profiles, observability | Partial | Full ecosystem with shared data; desktop UI, institutional admin and observability remain |

## Near-term order

1. Desktop sync UI + conflict resolution.
2. Upload malware scanning and object-storage signed URLs.
3. End-to-end browser tests for the six critical advanced-PRD scenarios.
4. Permanent retrieval/answer evaluation harness with manually reviewed examples.
5. Review-studio full-text screening + PRISMA PNG/PDF + XLSX.
6. MLflow + isolated notebook runtime.
7. OCR/table extraction and document-processing workers.
8. ORCID OAuth and institutional administration.
9. Celery beat alerts and dead-letter monitoring.
10. OpenTelemetry/Prometheus/Grafana and backup verification.

## Constraints that stay in force

- Preserve legacy APIs and ChromaDB.
- No destructive migrations or volume operations.
- New capabilities share project, library, evidence and permission foundations.
- Every feature ships with tests, permissions, error/loading states and documentation.