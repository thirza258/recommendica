# ADR 0001 — Modular monolith with UUID domain records

**Status:** Accepted

## Context

The existing repository is one Django project (`recommendica`) with one application
(`airecommender`) and one React frontend. The PRD proposes many Django applications.

## Decision

Keep one deployable backend and add one new Django application, `research_platform`, organised into
domain modules (`models/`, `services/`, `views/`). New public records use UUID primary keys. The
legacy `airecommender` app remains untouched.

## Consequences

- One database transaction boundary; no distributed consistency problems.
- Domain code stays independently testable and can be extracted later if warranted.
- A developer must respect module ownership by convention rather than by import boundary.
- Migrations are centralised in `research_platform/migrations`.

## Alternatives considered

- Ten Django apps: more import boilerplate and cross-app migration ordering for no current
  operational benefit.
- Microservices: premature; the workload does not yet justify the operational cost.