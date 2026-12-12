# API specification

Base path: `/api/v1/`. Authentication: `Authorization: Token <key>` (DRF token) or session cookie.
Errors use `{"error": "message", "code": "code"}`. List endpoints are paginated
(`count`, `next`, `previous`, `results`). Permission failures return `403`; resources the caller
cannot see return `404` by design. Export endpoints accept `?format=`; DRF's renderer format
override is disabled so `format` is always an application parameter.

## Authentication and identity

| Method | Path | Purpose |
|---|---|---|
| POST | `auth/register/` | Register; returns token or requires email verification |
| POST | `auth/verify-email/` | Consume verification token |
| POST | `auth/login/` | Login, returns token |
| POST | `auth/logout/` | Revoke current token |
| POST | `auth/password-reset/` | Request reset (generic response) |
| POST | `auth/password-reset/confirm/` | Set a new password; revokes tokens |
| GET/PATCH | `auth/me/` | Profile, preferences, identity |
| GET/POST/DELETE | `auth/token/` | Read, rotate, revoke API token |
| GET | `auth/data-export/` | Portable JSON export |
| POST | `auth/delete-account/` | Password + `DELETE` confirmation; transfer-first policy |
| GET | `users/{id}/profile/` | Public profile (only if public visibility) |

## Projects and operations

`GET/POST projects/`; `GET/PATCH/DELETE projects/{id}/`; `POST projects/{id}/archive/`,
`restore/`, `duplicate/`; `GET projects/{id}/dashboard/`, `activity/`, `members/`; 
`PATCH/DELETE projects/{id}/members/{user_id}/`; `GET/POST projects/{id}/invitations/`;
`POST invitations/{token}/accept/`.

Nested project resources: `questions/`, `tasks/`, `milestones/`, `notes/` each with list/create and
`{id}/` detail. Writers need editor role (task assignee may update their task); readers need viewer.

`GET dashboard/` returns global counts, recent documents/manuscripts/runs, tasks, jobs and alerts.

## Discovery

| Method | Path | Purpose |
|---|---|---|
| GET | `discovery/providers/` | Provider availability and configuration reasons |
| POST | `discovery/search/` | Multi-provider search; normalise/dedupe/rank; optional import |
| POST | `discovery/recommendations/` | Query or seed-paper recommendations |
| POST | `discovery/papers/import/` | Resolve DOI/arXiv/title and add to library |
| GET | `discovery/papers/{id}/` | Local canonical paper + source records |
| GET | `discovery/papers/{id}/citations/` | OpenAlex citation lookup with structured status |
| GET | `discovery/papers/{id}/references/` | Stored reference identifiers and local links |
| GET/POST | `discovery/saved-searches/` | Saved searches |
| GET/PATCH/DELETE | `discovery/saved-searches/{id}/` | Detail |
| POST | `discovery/saved-searches/{id}/run/` | Dispatch alert job |
| GET | `discovery/saved-searches/{id}/alerts/` | Alert history |
| GET | `discovery/history/` | Search run history |

Search body: `{query, providers[], filters{year_from,year_to,publication_type,open_access,
min_citations,language}, limit, cursors, ranking_weights, project_id, import_to_library}`.

## Library

`GET/POST library/`; `GET library/search/?q=`; `POST library/import/` (`format`: doi/bibtex/ris/
csl_json); `POST library/import/doi/`; `POST library/import/bibtex/`;
`POST library/import/file/`; `POST library/export/` (job);
`GET/POST library/documents/`; `GET/DELETE library/documents/{id}/`;
`GET library/documents/{id}/processing/`, `pages/`, `passages/`, `download/`;
`POST retry/`, `cancel/`; `GET/POST library/documents/{id}/annotations/`;
`PATCH/DELETE library/annotations/{id}/`; `GET/POST library/collections/` and detail.

Uploads are multipart (`file`, `project_id`). Duplicate SHA-256 returns `409` with the existing
document; `force=true` overrides. Downloads are authenticated and never expose storage URLs.

## Research intelligence

`GET/POST projects/{id}/research-runs/`; `GET research-runs/{id}/`;
`GET research-runs/{id}/stream/` (SSE, `?cursor=`); `POST research-runs/{id}/cancel/`;
`GET research-runs/{id}/evidence/`; `PATCH evidence/{claim_id}/review/`.
Conversations: `GET/POST projects/{id}/conversations/`; `GET/PATCH/DELETE conversations/{id}/`;
`GET/POST conversations/{id}/messages/`; `GET conversations/{id}/export/`;
`POST messages/{id}/feedback/`.

SSE event types: `research_started`, `research_plan`, `agent_started`, `agent_completed`,
`evidence_extracted`, `answer_chunk`, `research_completed`, `research_failed`,
`research_cancelled`. Every event carries `event_id`, `request_id`, `project_id`,
`research_run_id`.

## Knowledge graph, gaps and trends

`GET/POST projects/{id}/graph/`; `GET graph/export/`, `graph/path/?source=&target=`,
`graph/entities/`; `GET/POST graph/views/`; `GET/PATCH/DELETE graph/views/{id}/`;
`GET projects/{id}/papers/{paper_id}/connections/`;
`GET/POST projects/{id}/gaps/`; `GET/PATCH gaps/{id}/`;
`GET projects/{id}/trends/`; `GET projects/{id}/foundational-papers/`.
Advanced aliases: `GET/POST knowledge-graph/?project_id=`, `GET knowledge-graph/entities/`,
`GET knowledge-graph/relationships/`.
`GET literature-reviews/{id}/`, `protocol/`, `searches/`, `screening/`, `reports/`.

## Systematic reviews

`GET/POST reviews/`; `GET/PATCH/DELETE reviews/{id}/`;
`GET/PUT reviews/{id}/protocol/`; `GET/POST reviews/{id}/searches/`;
`GET/POST reviews/{id}/studies/`; `GET/PATCH/DELETE reviews/studies/{id}/`;
`POST reviews/{id}/screening/`; `GET reviews/{id}/conflicts/`;
`GET/POST reviews/{id}/assignments/`; `GET/POST reviews/{id}/extraction-schema/`;
`GET/POST reviews/{id}/extractions/`; `GET/POST reviews/{id}/quality/`;
`GET reviews/{id}/prisma/` (`?format=svg`); `GET reviews/{id}/synthesis/`;
`GET reviews/{id}/export/` (`?format=csv|json`); `POST reviews/{id}/adjudicate/`.

## Data and experiments

`GET/POST datasets/`; `GET/PATCH/DELETE datasets/{id}/`; `GET/POST datasets/{id}/versions/`
(upload); `GET datasets/{id}/preview/`, `profile/`;
`GET/POST analyses/` (dataset version + analysis type + variables + configuration);
`GET/POST experiments/`; `GET/PATCH experiments/{id}/`; `GET/POST experiments/{id}/runs/`;
`GET experiments/{id}/compare/`; `GET/POST notebooks/` (503 unless an isolated runtime is
configured).

Analysis types: descriptive, frequency, correlation, ttest, anova, chi_square, nonparametric,
normality, confidence_interval, linear_regression, logistic_regression, power.

## Writing and publishing

Manuscripts: `GET/POST manuscripts/`; `GET/PATCH/DELETE manuscripts/{id}/`;
`GET/POST manuscripts/{id}/versions/` (autosave or checkpoint, `base_version`; stale = `409`
`version_conflict`); `GET/POST manuscripts/{id}/history/` (restore via POST);
`POST manuscripts/{id}/validate/`; `GET manuscripts/{id}/export/?format=pdf|docx|latex|markdown|
html|bibtex|zip`; `GET/POST manuscripts/{id}/claims/`; `GET manuscripts/{id}/evidence/`;
`PATCH/DELETE manuscripts/claims/{id}/`;
`POST manuscripts/claims/{id}/evidence/`, `verify/`; `GET/POST manuscripts/{id}/citations/`;
`PATCH/DELETE manuscripts/citations/{id}/`; `GET/POST manuscripts/{id}/comments/` (comments also
accept `POST`); `GET manuscripts/{id}/readiness/?venue_id=`; `GET/POST manuscripts/{id}/
peer-review/`; `POST peer-review/comments/{id}/respond/`.

Venues/submissions: `GET/POST venues/` (writes staff-only); `GET/PATCH venues/{id}/`;
`POST venues/recommend/`; `GET/POST submissions/`; `POST submissions/{id}/status/`;
`GET/POST publications/portfolio/`; `PATCH/DELETE publications/portfolio/{id}/`;
`POST publications/orcid/sync/` (503 unless OAuth is configured);
aliases `publications/venues/`, `publications/matching/`, `publications/submissions/`.

## Academy, collaboration and infrastructure

`GET academy/courses/`, `academy/courses/{slug}/`, `GET/POST academy/progress/`,
`POST academy/progress/merge/`; `GET/POST academy/enrollments/` (alias of progress).
`GET/POST organizations/`; `GET/PATCH organizations/{id}/`; `GET/POST organizations/{id}/members/`.
`GET notifications/`; `POST notifications/read/`; `POST notifications/{id}/read/`.
`GET audit/?project_id=` (owner) or `?organization_id=` (admin).
`POST sync/push/`; `GET sync/pull/`; `GET/POST sync/devices/`;
`POST sync/devices/{id}/revoke/`.
`GET jobs/{id}/`; `POST jobs/{id}/cancel/`; `GET jobs/{id}/download/` (exports).

Sync change envelope: `{client_change_id, entity_type, entity_id, operation, payload,
base_version, client_updated_at}`. Supported entities: note, annotation, manuscript,
reading_progress, course_progress. Replays are idempotent; stale `base_version` returns a
`conflict` status with the server snapshot.

## Platform health

`GET health/platform/` reports database, private storage, job backlog, provider configuration,
background-execution mode, embedding configuration and notebook policy. It does not call external
vendors; the legacy `health/` and `health/ready/` endpoints are unchanged.

## Legacy

The existing `api/v1/prompt/`, `prompt/stream/`, `assistant/`, `health/`, `health/ready/`,
`stats/`, `assets/`, `donate/*`, `research/` endpoints remain unchanged.