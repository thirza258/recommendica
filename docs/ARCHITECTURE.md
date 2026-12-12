# Architecture

## 1. Shape

Recommendica is a modular monolith with one Django project (`recommendica`) and two backend
applications:

- `airecommender` — the existing adaptive RAG pipeline, donations, legacy APIs. **Preserved
  unchanged.**
- `research_platform` — the new research operating system: identity, projects, scholarly library,
  discovery, evidence, graph, reviews, labs, manuscripts, publication, academy, collaboration and
  sync.

The frontend is one React/Vite application. The existing landing/search/courses/Write surfaces
remain; the new workspace is lazy-loaded from `frontend/src/platform/Workspace.tsx` at
`#workspace`.

## 2. Backend module map

```
backend/research_platform/
├── models/            UUID domain models
│   ├── accounts.py        profiles, preferences, tokens, organisations
│   ├── projects.py        projects, membership, questions, tasks, milestones, notes, activity
│   ├── scholarly.py       papers, identifiers, authors, versions, documents, pages, passages
│   ├── discovery.py       saved searches, alerts, search runs
│   ├── intelligence.py    conversations, runs, agents, evidence, graph, gaps
│   ├── reviews.py         protocols, searches, studies, decisions, extraction, quality
│   ├── labs.py            datasets, analyses, experiments, notebook sessions
│   ├── publishing.py      manuscripts, claims, citations, venues, submissions, peer review
│   ├── academy.py         courses, lessons, progress
│   └── collaboration.py   invitations, notifications, audit, sync
├── services/          domain logic, external integrations, jobs
│   ├── permissions.py     project role resolution and audit/activity helpers
│   ├── jobs.py            durable job rows, eager/Celery/thread dispatch
│   ├── providers.py       arXiv/OpenAlex/Crossref/Semantic Scholar/PubMed/CORE/DOAJ adapters
│   ├── ingestion.py       PDF/text extraction, structure, passage offsets, embeddings
│   ├── evidence.py        passage ranking, claim support, finding/limitation cues
│   ├── agents.py          schema-validated specialised research agents
│   ├── orchestrator.py    run execution, evidence persistence, SSE event model
│   ├── graph.py           derived graph construction and lazy expansion
│   ├── gaps.py            gap reports and corpus trends
│   ├── reviews.py         review search, screening, PRISMA, synthesis, exports
│   ├── statistics_lab.py  pandas/scipy analyses with assumption checks
│   ├── manuscripts.py     versioning, validation, PDF/DOCX/LaTeX/Markdown exports
│   ├── publication.py     venue matching, readiness, reviewer responses
│   ├── academy.py         catalogue sync and progress
│   ├── sync.py            idempotent push/pull with conflicts
│   ├── alerts.py          saved-search execution and notifications
│   ├── exports.py         asynchronous export jobs
│   └── accounts.py        verification, reset, export, deletion policy
├── views/             DRF views grouped by domain
├── serializers.py     API representation
├── urls.py            /api/v1/ routes
├── middleware.py      request correlation id
└── tasks.py           optional Celery task entry point
```

Domain boundaries are enforced by code ownership and service modules, not by separate deployments.
This avoids distributed transactions and premature operational cost while keeping each domain
independently testable.

## 3. Request flow

```
Browser / Desktop
  │  Token or session auth
  ▼
Django + DRF ──► permission helper (project role)
  │
  ├── metadata CRUD ──► PostgreSQL / SQLite
  ├── provider search ──► academic provider adapters (concurrent, per-provider errors)
  ├── upload ──► private storage + hash + Job row ──► Celery / thread / eager
  ├── research run ──► Job + ResearchRun ──► orchestrator ──► evidence claims
  └── SSE stream ──► rebuild events from persisted run state (cursor resume)
```

## 4. Background execution

Three modes, chosen by configuration:

1. **Eager** (`PLATFORM_EAGER_JOBS=True`) — development and tests. Deterministic, synchronous.
2. **Celery** (`CELERY_BROKER_URL` set) — production workers, durable queues, retries, time limits.
3. **Bounded daemon thread** — fallback for a single-process deployment without Redis.

Every long operation has a `Job` row before execution. Stages persist progress; failures persist an
error; cancellation is a durable status. Handlers are idempotent: retries replace derived
pages/passages rather than duplicating them.

## 5. Research run event model

The SSE stream is rebuilt from persisted state instead of an in-memory queue:

```
research_started → research_plan → agent_started → agent_completed ... →
evidence_extracted → answer_chunk* → research_completed | research_failed | research_cancelled
```

Each event includes `event_id`, `request_id`, `project_id` and `research_run_id`. A reconnect with
`?cursor=N` resumes deterministically. This makes runs auditable after the worker exits.

## 6. Discovery and metadata

- Each provider adapter normalises into an internal item and retains raw provider data.
- Failures are structured `ProviderResult` statuses; a failed provider never becomes an empty
  success.
- Deduplication keys: DOI, arXiv id, PMID, normalised title+year; merged results retain every
  source.
- Ranking is a recorded configuration (relevance, recency, citation signal, open access, source
  agreement); citation count is explicitly not a quality proxy.
- Authoritative paper metadata lives in `Paper`; provider payloads live in `PaperSourceRecord`. No
  second authoritative store.

## 7. Evidence and AI

Agents are deterministic extractors over stored passages in the baseline. Every finding,
limitation and gap carries an evidence reference (document, page, char offsets). Optional LLM
polish is disabled by default, requires the researcher's external-LLM consent, and never bypasses passage checking: LLM sentences are re-scored and
unsupported claims are stored as unsupported. This is the implementation of the evidence-first
principle.

## 8. Storage

- Private documents/datasets/exports live under `PLATFORM_MEDIA_ROOT` (volume `private_media` in
  Compose) or an S3-compatible bucket.
- `MEDIA_URL` deliberately points to a route Django does not serve.
- Downloads are authenticated views with permission checks and `FileResponse`.
- Uploads validate extension, size, PDF signature, hash and path traversal.

## 9. Frontend

- Existing design tokens in `index.css` are reused; the workspace adds `workspace.css`.
- No new runtime state library: local state + small context.
- The workspace is a lazy chunk; heavy views are inside it.
- The command palette (`Ctrl/⌘ K`) navigates tools and projects.
- Auth uses DRF token stored in `localStorage`; SSE uses fetch streaming so the token header can be
  sent.
- Errors, empty states and loading states are explicit.

## 10. External agent interface (MCP)

`mcp/server.mjs` is a dependency-free MCP stdio server. It calls the same HTTP API
with the caller's token and exposes:

- tools for projects, discovery, library, research runs/evidence, reviews and
  PRISMA, datasets/statistics, manuscripts, gaps, graph and notifications;
- documentation resources (`recommendica://docs/*`) so external agents can read
  the specification and implementation status;
- prompts for orientation, research and safe extension work.

`agentjs/` is a dependency-free MCP client/CLI and optional function-calling
agent loop. The repository `.mcp.json`, the Claude plugin in
`plugins/recommendica/` and `.claude/skills/recommendica-platform/` make the
same capability available to editor agents and skills. The MCP process has no
database/filesystem access beyond committed docs; authorization remains in the
HTTP API.

## 11. Deployment

Docker Compose keeps the existing backend/db/frontend services. The optional `workers` profile adds
Redis and a Celery worker. `private_media` is a named volume. The legacy ChromaDB/MinIO
configuration is untouched. See `docs/deployment/README.md`.