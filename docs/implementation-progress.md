# Implementation progress

The authoritative status is `docs/IMPLEMENTATION_STATUS.md`. This file exists because the advanced
PRD names `docs/implementation-progress.md` explicitly.

## Current milestone

- Shared foundation: **complete baseline**.
- Modules 5–10: **functional vertical slices** backed by real persistence, permissions and tests.
- Deployment: Docker Compose, private media volume, optional Redis/Celery worker profile.

## Completed in this baseline

- Identity, profiles, preferences, organisations, token auth, verification/reset, export and
  transfer-first account deletion.
- Projects, membership roles, invitations, questions, milestones, tasks, notes, activity and
  dashboard.
- Multi-provider discovery (arXiv, OpenAlex, Crossref, Semantic Scholar, PubMed, CORE, DOAJ),
  deduplication, provenance, ranking, saved searches and alerts.
- Private library uploads, pypdf/text extraction, passages with page/character offsets, lexical
  search, annotations, collections, DOI/BibTeX/RIS/CSL/CSV imports and authenticated downloads.
- Research runs with planner + nine deterministic agents, evidence claims/references, SSE with
  cursor resume, cancellation and conversations.
- Knowledge graph, saved views, citation paths, foundational-paper signals, trends and gap reports.
- Systematic review protocol versioning, documented searches, blind screening, append-only
  decisions, conflicts/adjudication, extraction/quality and derived PRISMA.
- Dataset versioning/profiling, Statistics Lab with assumptions, experiments/runs/comparison and a
  disabled-by-default notebook endpoint.
- Manuscript autosave/checkpoint/restore, conflict handling, validation, evidence claims, citations,
  peer review and PDF/DOCX/LaTeX/Markdown/HTML/BibTeX/ZIP exports.
- Venue recommendation, readiness checklists, submission history, reviewer responses, portfolio.
- Academy catalogue sync (10 courses/60 lessons), server progress, certificates, anonymous merge.
- Notifications, audit, sync push/pull/conflicts, jobs and export downloads.
- 94 platform tests, 419 legacy tests and a passing strict frontend build.

## Next

See `docs/IMPLEMENTATION_ROADMAP.md`. The largest remaining user-visible gaps are desktop sync UI,
full-text screening inside the review studio, MLflow/isolated notebooks, institutional
administration and production observability.