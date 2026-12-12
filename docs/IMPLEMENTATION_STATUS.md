# Implementation status

**Baseline date:** 2026-12-11
**Backend suites:** `research_platform` — 94 tests passing; `airecommender` legacy — 419 tests passing.
**Frontend:** strict TypeScript check and production build passing.
**Desktop sync client:** 3 unit tests passing (`python -m unittest tests.test_platform_sync`).
**MCP/AgentJS:** 8 tests passing (`cd agentjs && npm test`).
**Legacy:** `airecommender` — 419 tests passing; the pipeline code is untouched.

## 1. Status summary

| Module | Status | What works | Important gaps |
|---|---|---|---|
| Foundation: identity, profiles, orgs | Functional | Registration, optional verification, login/logout, reset, token rotate/revoke, profile/preferences, public profile, data export, transfer-first deletion, organisations/memberships | No OAuth login; no email change flow; SMTP is deployment-configured |
| Projects, RBAC, tasks, notes, activity | Functional | CRUD, archive/restore/duplicate, membership/invitations, roles, questions/milestones/tasks/notes, activity timeline, dashboard | Calendar view is not rendered (task data supports it); comments on tasks are not modelled |
| Discovery | Functional | 7 provider adapters, multi-source search, dedupe, provenance, configurable ranking, filters, saved searches, alerts, DOI/arXiv import, OpenAlex citations, local references | No pagination UI beyond cursors; provider-specific advanced boolean syntax limited; citation lookup is OpenAlex-only |
| Library / PDF intelligence | Functional baseline | Upload PDF/text, hash dedupe, pypdf extraction, sections/references heuristics, pages, passages with offsets, lexical search, annotations, collections, DOI/BibTeX/RIS/CSL/CSV import, authenticated download, retries | No OCR/scanned-PDF text; no EndNote XML parser; no figure/table extraction; optional Ollama embeddings only (no pgvector); no malware scan |
| AI research intelligence | Functional baseline | Planner + 9 specialised agents, schema validation, passage evidence, claim/reference persistence, SSE with cursor resume, cancel, conversations, review, optional LLM polish | Deterministic extraction rather than LLM-first generation; token/cost telemetry empty; no tool-using agent loop; no multi-paper cross-project runs |
| Knowledge graph / gaps | Functional baseline | Derived entities/relations with provenance, lazy expansion, saved views, export, citation path API, foundational signals, trends, gap reports with supporting passages/coverage | SVG explorer has no drag/zoom library; semantic-similarity edges not built; citation edges depend on provider reference DOIs |
| Systematic review | Functional baseline | Protocol versioning, documented searches, blind screening with append-only decisions, conflicts, adjudication, assignments, extraction schemas/versions, quality frameworks, narrative synthesis, PRISMA counts/SVG, CSV/JSON export | No full-text screening viewer inside the studio (library reader is separate); no fuzzy dedupe review UI; no XLSX export; no PRISMA PNG/PDF; no automated protocol agent |
| Data / experiment lab | Functional baseline | CSV/JSON/Parquet upload, profiling/preview, versioning, descriptive/correlation/t-test/ANOVA/chi-square/nonparametric/normality/CI/linear/logistic/power analyses, assumption checks, experiments, runs, comparison, seeds | No data-cleaning/transform UI; no charting studio; XLSX needs openpyxl; no MLflow/model registry; notebook execution disabled |
| Writing studio | Functional baseline | Multiple manuscripts, autosave with conflict, checkpoints/restore, validation, claims/evidence/verify, citations, comments API, PDF/DOCX/LaTeX/Markdown/HTML/BibTeX/ZIP export | Template keys are not full publisher layout engines; server PDF is plain; no track-changes/CRDT collaboration; LaTeX compilation uses existing Write/desktop tooling |
| Publication intelligence | Functional baseline | Venue catalogue (staff-curated), recommendations with explanations, readiness checks, submissions with status history, peer-review comments/responses/letter, portfolio | ORCID OAuth not implemented (endpoint returns 503); no verified venue snapshot history; no publisher submission integration |
| Academy | Functional baseline | 10 courses/60 lessons synced from the existing curriculum, stable IDs, server progress, bookmarks, completion certificates, anonymous merge, practical tool links | No quizzes/assignments/rubrics/instructor authoring; certificates are not accredited |
| Collaboration / institutions | Partial | Organisations, members, project invitations, notifications, audit, project roles | No institutional collections, usage analytics, admin console, or organisational offboarding workflow |
| Desktop | Partial | Backend sync API plus `desktop/recommendica_desktop/platform_sync.py` (token login, project listing, push/pull, conflict cache, 3 unit tests) | PyQt windows are not yet wired to authentication/sync; existing local documents remain unchanged |
| Background infrastructure | Functional | Durable Job rows, eager/Celery/thread dispatch, progress/error/cancel, idempotency keys, retry-safe ingestion | Thread fallback is not durable; no Celery beat schedule (alerts use a management command); no dead-letter UI |
| Deployment / observability | Partial | Compose, private volume, optional workers profile, request ids, structured logging, legacy health/readiness, platform health endpoint | No Prometheus/OpenTelemetry/Grafana instrumentation in the new modules; OpenAPI schema generation emits warnings for custom-response views; no automated backup/restore |
| Testing | Functional | 94 platform tests; strict frontend build | No browser E2E suite; no permanent retrieval/answer benchmark dataset yet |

## 2. Explicit non-goals / refused behaviour

- No notebook execution inside Django; the endpoint records a disabled session and returns 503.
- No automatic manuscript submission; submission records are preparation only.
- No fabricated venue metrics, citations, statistics, gaps, or PRISMA counts.
- No claim that AI verification establishes scientific correctness.
- No organisation administrator access to private personal projects.
- No public object-storage URL for private research files.

## 3. Verification commands

```sh
cd backend
SQLITE_PATH=db.test.sqlite3 python manage.py test research_platform
SQLITE_PATH=db.test.sqlite3 python manage.py test airecommender
SQLITE_PATH=db.local.sqlite3 python manage.py check
cd ../frontend && npx tsc -b && npm run build
```

## 4. Migration state

- `research_platform/migrations/0001_initial.py` creates all platform tables.
- `rest_framework.authtoken` migrations run on `migrate`.
- No legacy table is altered.
- The deployment-owned `backend/db.sqlite3` may be read-only; use `SQLITE_PATH` locally.

## 5. Suggested next increments

1. Wire the desktop client to `/sync/push/` and `/sync/pull/`, with a visible conflict-resolution UI.
2. Add malware scanning and signed/expiring object-storage URLs.
3. Add a browser E2E suite (Playwright) for the six critical workflows in the advanced PRD.
4. Build the permanent retrieval/answer evaluation dataset and report metrics in CI.
5. Add fuzzy review deduplication, full-text screening inside the review studio, and XLSX/PRISMA
   PNG/PDF exports.
6. Add MLflow/model-registry integration and the isolated notebook runtime.
7. Add document-processing workers with OCR and better table/figure extraction.
8. Add OAuth (ORCID) and institutional workspace administration.
9. Add Celery beat for alerts and a dead-letter queue view.
10. Add OpenTelemetry/Prometheus instrumentation and verified backup/restore automation.
- External interfaces: MCP server and AgentJS are implemented; see docs/MCP.md.
