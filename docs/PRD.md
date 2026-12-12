# Recommendica — Full Research & Academic Intelligence Platform

This document records the product direction for the full platform. The detailed module
specification lives in `docs/ADVANCED_PRD.md`; the implemented baseline is described in
`docs/IMPLEMENTATION_STATUS.md`.

## 1. Vision

Recommendica is a unified research operating system supporting:

`Discover → Explore → Understand → Organize → Analyze → Synthesize → Write → Validate → Publish → Learn`

The platform serves students, independent researchers, academic professionals, laboratories and
institutions through one persistent research workspace.

## 2. Product principles

1. Evidence-first AI; every factual claim traceable to a source passage.
2. Research continuity; every search, note, document, analysis and manuscript belongs to a project.
3. Transparency; verified metadata, source-supported claims, model interpretations and unknown
   information are visibly distinct.
4. Reproducibility; decisions, data versions, methods and configurations are preserved.
5. Human oversight; researchers retain control over scientific decisions.
6. Interoperability; standard scholarly, citation, data and document formats.
7. Privacy; private projects by default, explicit sharing, export and deletion.
8. Modularity; independently testable domain modules sharing one foundation.
9. Progressive scalability; modular monolith first, services only when justified.
10. Accessibility; useful without expensive institutional infrastructure.

## 3. Platform scope

Applications: Web workspace, Desktop (local-first documents), API, Research Engine, Research
Academy. A mobile client may use the same APIs later.

### Primary users

Undergraduate, master's and doctoral students; independent researchers; academic researchers.

### Secondary users

Research laboratories, supervisors, institutions, research organisations and educators.

### Scope boundaries

The platform does **not** guarantee scientific correctness, prove a research gap, guarantee journal
acceptance, replace peer review, independently verify experiments, replace ethics approval, or
certify plagiarism-free work.

## 4. Navigation and workspace

Global: Workspace (dashboard, projects, library, notes, tasks, activity), Discovery (search,
related papers, citations, graph, trends, gap radar, saved searches), Research intelligence
(assistant, paper analysis, comparison, synthesis, methodology, contradictions), Research
operations (SLR, evidence extraction, quality, data lab, experiments, statistics), Production
(writing studio, citation manager, figures, manuscript validation, publication studio, portfolio),
Learning (academy, courses, exercises, progress), Administration (account, providers, AI settings,
storage, team, usage).

Projects are the central unit. Each project has Overview, Research Questions, Literature, Notes,
Assistant, Literature Review, Methodology, Datasets, Experiments, Manuscripts, Tasks, Activity and
Settings.

## 5. Functional modules

### Module 1 — Authentication and research identity

Email registration, verification, login/logout, password reset, sessions, optional OAuth, account
deletion, data export, research profile, ORCID association, preferences, RBAC evaluated
server-side, private storage.

### Module 2 — Persistent project workspace

Project CRUD, archive/restore/delete/duplicate/share/invite, metadata, statuses, workspace tabs,
timeline, kanban/list/calendar tasks, milestones, comments and progress.

### Module 3 — Multi-source discovery

Provider abstraction (arXiv, OpenAlex, Crossref, Semantic Scholar, PubMed, CORE, DOAJ), unified
metadata model, advanced filters, multi-source search, normalisation, deduplication, ranking with
configurable factors, provenance, pagination/cursors, saved searches and alerts.

### Module 4 — Library and PDF intelligence

DOI/arXiv/BibTeX/RIS/EndNote XML/CSL JSON/CSV/PDF imports; background ingestion with hash
deduplication; metadata resolution; text, structure, sections, tables/references where feasible;
page and character offsets; embeddings with metadata; processing states and retries; PDF reader,
search, highlights, annotations, comments, bookmarks, reading progress, split-pane AI; notes;
document versions (preprint, accepted, published, corrected, supplementary); exports.

### Module 5 — AI research intelligence

Preserve the adaptive pipeline. Specialised agents for planning, literature review, paper analysis,
methodology, statistics, citation verification, research gaps, critical review, academic writing
and synthesis. Central orchestrator with timeouts, concurrency, cancellation, cost tracking,
schema validation, execution history, provider failure handling and project permissions. Structured
evidence model. Persistent conversations. SSE events.

### Module 6 — Knowledge graph and gap radar

Entities and typed relationships with provenance; interactive lazy graph; citation paths; trends;
gap workflow and reports labelled as hypotheses; corpus/coverage disclosure.

### Module 7 — Systematic review studio

Review types, protocol builder and versioning, PICO/PICOC/SPIDER templates, search records,
two-stage screening, blind independent reviewers, conflicts/adjudication, extraction schemas,
quality frameworks, synthesis, PRISMA 2020 derived counts and exports.

### Module 8 — Data and experiment lab

Dataset upload/versioning/profiling/cleaning/preview; Statistics Lab with assumption checks;
Experiment Lab with parameters, metrics, seeds, environments, artifacts and comparison;
reproducibility records; isolated notebook execution only when a runtime is configured.

### Module 9 — Writing and publishing

Manuscript management, templates, citation manager, evidence-aware claims, AI writing assistance,
validation, collaboration with version conflict protection, LaTeX, exports; venue discovery,
submission readiness, submission history, reviewer response workspace and portfolio.

### Module 10 — Research Academy

Stable ten-course/sixty-lesson catalog, learning tracks, practical lessons linked to real tools,
server-side progress, bookmarks, certificates (non-accredited), optional anonymous-progress merge.

### Modules 11–13 — Collaboration, organisations and Desktop

Teams, roles, invitations, shared libraries/notes/reviews/manuscripts, notifications, organisation
workspaces and audit; desktop authentication, project sync, offline library/editing, annotations,
local search, background sync and visible conflict resolution using the same identifiers.

## 6. Architecture

Modular monolith with domain modules, Django/DRF, PostgreSQL, Redis/Celery, ChromaDB (legacy
retrieval), MinIO/S3, React/TypeScript/Vite, PyQt6 desktop. See `docs/ARCHITECTURE.md`.

## 7. Roadmap phases

0. Repository audit and engineering foundation.
1. Platform foundation: identity, projects, RBAC, private storage, notes, activity, course progress, export.
2. Discovery and library.
3. AI research intelligence.
4. Knowledge graph and gap radar.
5. Systematic literature review.
6. Data and experiment lab.
7. Writing and publishing.
8. Academy and ecosystem integration.

Each phase must leave the platform functional and preserve existing behaviour.

## 8. Definition of Done

Requirements documented; migrations; backend logic; documented APIs; functional frontend;
permission checks; error/loading states; unit/integration/regression tests; security checks;
logging; documentation; deployment configuration; no silent removal; production-like testing.
A visually complete page without working backend behaviour is not complete.

## 9. Backward compatibility

Preserve adaptive research, legacy fast/deep contracts, SSE, Stop Search, answer evaluation, arXiv
fallback, ChromaDB maintenance, health/readiness, donations, Academy content and links, Write
editor, desktop storage and exports. Additive endpoints and versioned migrations only.

See `docs/MIGRATION_PLAN.md`.