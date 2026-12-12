# Testing strategy

## 1. Commands

```sh
# Backend platform suite (94 tests at the time of writing)
cd backend
SQLITE_PATH=db.test.sqlite3 python manage.py test research_platform -v 2

# Legacy pipeline regression suite (must keep passing)
SQLITE_PATH=db.test.sqlite3 python manage.py test airecommender -v 1

# Django checks and migrations
SQLITE_PATH=db.local.sqlite3 python manage.py check
SQLITE_PATH=db.local.sqlite3 python manage.py makemigrations --check --dry-run

# Frontend type-check and production build
cd frontend
npx tsc -b
npm run build
```

Tests use a temporary `MEDIA_ROOT`, eager jobs, no embedding provider and the locmem email backend
(`research_platform/tests/helpers.py`). This makes ingestion and research runs deterministic and
fast.

## 2. Platform coverage

| Area | Tests |
|---|---|
| Authentication | register/login/logout, duplicate email, weak passwords, verification, reset, token rotation, export, deletion transfer policy, public profile |
| Projects | create/list isolation, role enforcement, member management, archive/restore/duplicate, timeline, dashboard, invitation acceptance |
| Library | upload → ingestion → pages/passages/paper, hash duplicate, type rejection, search, annotations, cross-user denial, BibTeX/DOI import, collections |
| Discovery | multi-provider search, dedupe/provenance, failure isolation, import, arXiv parser, reproducible ranking, saved-search alert diff, provider status |
| Research intelligence | run produces schema-valid plan/agents/evidence, SSE event sequence, no-evidence behaviour, cancellation, conversation persistence, cursor resume, evidence review |
| Reviews | protocol versioning, attributed decisions, conflict detection, supersession history, AI suggestion separation, PRISMA derivation/SVG, extraction versioning, quality, synthesis/export, membership |
| Labs | dataset upload/profile/version, duplicate version, t-test assumptions/effect size/limits, invalid analysis, correlation/regression, experiment runs/comparison, notebook refusal |
| Publishing | autosave/checkpoint/conflict/restore, validation checks, claim verification, PDF/DOCX/LaTeX/Markdown/ZIP exports, venue recommendation/readiness, submission history, reviewer responses, portfolio scoping, editor-role enforcement |
| Academy | stable catalogue sync, server progress, certificate, anonymous merge, command loading 10 courses/60 lessons |
| Graph/gaps | graph construction/expansion/provenance, API scoping, trends coverage, foundational signals, gap reports with ≥2 studies and hypothesis labels, saved views/export |
| Sync | idempotent push, pull, stale conflict, manuscript checkpoint sync, course progress, unknown entity rejection, device revocation |
| Security | cross-project denial, unauthenticated access, private document route, traversal filename, viewer upload denial, owner-only audit, role escalation attempt, export authorization |

## 3. Regression requirements

The legacy `airecommender` suite (419 tests) covers adaptive/fast/deep modes, SSE, cancellation, answer
review, arXiv fallback, Chroma recycling, health, donations and SEO. It must remain green after any
platform change. The platform does not modify the pipeline modules.

## 4. MCP and AgentJS verification

```sh
cd agentjs && npm test
```

Eight tests start a fake Recommendica API and exercise MCP initialize, tools,
resources, prompts, missing-token errors, unknown-tool errors and the AgentJS
CLI. A stdio smoke test can be run without a token:

```sh
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
  | node mcp/server.mjs
```

## 5. Frontend verification

- `tsc -b` must pass (strict mode, unused checks).
- `npm run build` must produce the workspace chunk.
- Manual workflows: auth, project creation, discovery import, upload/ingest, library reader,
  research run SSE/evidence, review screening/PRISMA, dataset analysis, manuscript save/conflict/
  validate/export, venue recommendation, Academy progress, notifications, settings.

## 6. Research engine evaluation (planned permanent dataset)

Measure:

- Retrieval: Recall@K, Precision@K, MRR, nDCG, duplicate rate.
- Relevance: accepted-paper precision, false rejection/acceptance rate.
- Answer quality: citation correctness, passage support, unsupported-claim rate, completeness,
  contradiction handling.
- Agents: task completion, schema validity, duration, cost, failure rate.
- Gap analysis: evidence traceability, coverage disclosure, reviewer agreement, unsupported-gap
  rate.

Include manually reviewed examples; LLM-as-judge is not the sole evaluator. Record the corpus,
configuration and date for every evaluation run.

## 7. Security tests

The suite covers unauthorized access, cross-project access, file download authorization, upload
validation, audit access and role escalation. Before production, add: malware-scan integration,
prompt-injection corpus, rate-limit/abuse tests, storage authorization under S3, backup restore
exercises and dependency vulnerability scanning.

## 8. Test data

Factories create users, tokens, projects, papers and indexed text documents. The sample document
contains abstract, methods, results, a finding sentence, a limitation and a reference, which
exercises agents, evidence linking, graph/gap extraction and manuscript claim verification.