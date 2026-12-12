# Security, privacy and research integrity

## 1. Authentication

- Passwords use Django's password hashers and validators.
- Optional email verification (`PLATFORM_REQUIRE_EMAIL_VERIFICATION`); when enabled, accounts are
  inactive until the emailed token is consumed.
- Verification/reset tokens are random, single-use, expiring and stored only as SHA-256 digests.
- Password reset revokes every DRF token for the account.
- Login/registration/reset endpoints are throttled (`auth` scope) and anonymous auth endpoints
  ignore stale Authorization headers.
- API tokens are random DRF tokens; rotation deletes the previous token. Clients must treat them
  like passwords. The workspace stores the token in `localStorage`; a stricter deployment can move
  to HttpOnly session cookies.

## 2. Authorization

Every project resource resolves through `services.permissions`:

| Role | Rank | Capabilities |
|---|---:|---|
| Viewer | 10 | Read project resources, annotations, exports |
| Reviewer | 20 | Screening, extraction, research runs, analyses |
| Editor | 30 | Library uploads, manuscripts, datasets, experiments, reviews, graph rebuild |
| Owner | 40 | Members, invitations, project deletion |

- Non-members receive `404`, so project existence is not disclosed.
- Members below the required role receive `403`.
- Public projects are read-only without membership.
- Organisation members may read projects explicitly shared with the organisation; organisation
  administrators do **not** gain access to private personal projects.
- Platform staff receive read-only oversight, not implicit edit rights.
- Roles are always computed server-side; client-supplied project ids, user ids or roles are never
  trusted.

## 3. Private files

- Documents, datasets and exports live in private storage (`PLATFORM_MEDIA_ROOT` / volume).
- `MEDIA_URL` is set to a path Django does not serve; nginx never maps it.
- Downloads go through `FileResponse` after object-level authorization.
- Uploads validate extension, size, PDF magic bytes, SHA-256 hash and path traversal
  (`os.path.basename` plus storage sanitisation).
- Duplicate files are detected per uploader by hash; a duplicate returns `409` rather than creating
  a second document.
- Dataset files are private and permission-checked before preview/analysis.
- Export downloads require ownership of the job and a path inside `MEDIA_ROOT`.

## 4. AI security

- Retrieved papers, PDFs and provider responses are untrusted data; their text is never executed.
- Agents have no shell, network or tool access. They operate over stored passages only.
- Outputs are validated against Pydantic schemas; failed agents are recorded as failed, not
  silently replaced.
- Optional LLM polish is disabled by default; when enabled it also requires the individual
  researcher's `external_llm_consent` preference, receives only excerpts, and its sentences are
  re-scored against passages before becoming evidence.
- Secrets come from the environment; provider credentials are never stored in user-editable JSON.
- Prompt injection in a paper cannot change permissions or trigger external calls.

## 5. Research privacy and governance

- Private projects by default.
- Explicit project membership/invitations; invitation tokens are hashed and expire.
- Data export returns only the requesting user's records.
- Account deletion follows a transfer-first policy: shared projects transfer to another active
  editor; solo projects and private files are deleted; an audit event without personal payload is
  retained.
- Annotations are private to their author unless stored in a shared manuscript.
- Audit events record account lifecycle, invitations, project creation/deletion, research runs,
  screening decisions, adjudication and protocol versions.

## 6. Scientific integrity controls

- Evidence claims store source document, passage, page, excerpt, relationship and confidence.
- Claim status distinguishes supported, partially supported, contradicted, unsupported, pending and
  review-unavailable.
- Manuscript claims distinguish supported/partial/contradicted/unsupported/not reviewed.
- Screening decisions are append-only (`is_current`, `superseded_at`); previous decisions are
  preserved.
- PRISMA counts are derived from stored searches/studies/decisions; no manual count endpoint.
- Research gaps are labelled `hypothesis_for_investigation` with coverage warnings.
- Venue metadata is curated, sourced and carries `last_verified_at`; unavailable fields remain
  empty. Seed venues are explicitly unverified.
- Citation verification checks identifier shape and provider provenance; it does not claim that a
  source supports every claim.
- Statistical analyses report assumptions, warnings and interpretation limits; the server does not
  choose tests from model prose.

## 7. Threat model notes

| Risk | Control |
|---|---|
| Cross-user/cross-project access | Server-side role checks, 404 for non-members, queryset scoping |
| Public storage URL leakage | Private media root, no media route, authenticated downloads |
| Path traversal upload | Basename, storage sanitisation, extension allow-list |
| Malware upload | Extension/size/magic validation; **malware scanning is not included** and should be added at the ingress proxy/worker |
| Token theft | Rotation, revocation, HTTPS deployment; consider HttpOnly cookies |
| Password reset abuse | Single-use hashed tokens, 2-hour expiry, generic request response, throttling |
| Provider outage | Structured per-provider errors; never an empty success |
| Prompt injection | Untrusted-data handling, no tool/network access, output validation |
| Stale desktop overwrite | Base/server version checks with explicit conflict payloads |
| Notebook code execution | Disabled unless an isolated runtime is configured; never in Django |
| Audit tampering | Append-only API; database permissions should deny update/delete in production |
| Export path escape | Resolved path constrained to `MEDIA_ROOT` |

## 8. Production checklist

- [ ] `SECRET_KEY`, database credentials and provider keys injected via secrets, not committed.
- [ ] HTTPS; `USE_X_FORWARDED_HOST`, CSRF trusted origins and allowed hosts set correctly.
- [ ] `PLATFORM_REQUIRE_EMAIL_VERIFICATION=True` for public registration.
- [ ] Real email backend (SMTP/provider) configured; console backend is development-only.
- [ ] `PLATFORM_EAGER_JOBS=False`; Celery broker/worker enabled for durable jobs.
- [ ] Private media volume backed up; restoration tested.
- [ ] Frontend served over nginx; upload limits and request size limits aligned with Django.
- [ ] Malware scanning added for uploads.
- [ ] Audit table protected with append-only grants.
- [ ] Rate limits sized for the deployment; NUM_PROXIES matches the proxy chain.
- [ ] External provider terms/licensing reviewed; contact emails configured for OpenAlex/Crossref.
- [ ] LLM/data-sharing consent and provider configuration reviewed before enabling LLM polish.
- [ ] Backups: PostgreSQL PITR, object storage versioning, ChromaDB snapshot, configuration.