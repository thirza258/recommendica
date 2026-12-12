# Database design

All new records use UUID primary keys (`research_platform.models.core.UUIDModel`) and record
`created_at`/`updated_at`. The legacy `airecommender` tables keep their existing integer keys and
are untouched.

## 1. Identity and organisations

| Table | Key fields |
|---|---|
| `auth_user` | Django user; email is used as username |
| `ResearchProfile` | user (1:1), display name, institution, field, ORCID, interests, public visibility, email verified |
| `UserPreference` | user (1:1), language, theme, citation style, AI provider/model, notification settings |
| `EmailVerificationToken` / `PasswordResetToken` | hashed token, expiry, used timestamp |
| `Organization` | name, slug, configuration, creator |
| `OrganizationMembership` | organisation, user, role (admin/member), status |

Tokens store only SHA-256 digests. A reset revokes DRF tokens.

## 2. Projects and operations

| Table | Key fields |
|---|---|
| `ResearchProject` | owner, organisation, title, slug, domain, objectives, methodology, status, visibility, dates, archived_at |
| `ProjectMembership` | project, user, role (owner/editor/reviewer/viewer), status |
| `ResearchQuestion` | project, question, type, hypothesis, status |
| `ProjectMilestone` | project, title, due date, completed_at |
| `ResearchTask` | project, milestone, assignee, priority, status, due date, dependencies (self M2M) |
| `ProjectActivity` | project, actor, action, resource, metadata (append-only) |
| `ResearchNote` | project, author, title, content, linked paper, tags, soft delete |

Unique constraints: project slug per owner, project membership, collection name, dataset name.

## 3. Scholarly library

| Table | Key fields |
|---|---|
| `Paper` | canonical/normalized title, abstract, year, type, journal, venue, language, DOI, arXiv id, open access, citations, licence, metadata status, keywords |
| `PaperIdentifier` | paper, type, value, provider (unique type+value) |
| `Author` / `PaperAuthor` | canonical name, ORCID, affiliation; paper-author order |
| `PaperVersion` | paper, version type (preprint/accepted/published/corrected/supplement), URL, metadata |
| `PaperSourceRecord` | paper, provider, provider record id (unique), URL, retrieved_at, licence, raw metadata |
| `ResearchDocument` | paper/version/project, uploader, file, original name, SHA-256 hash, mime, size, page count, processing status/error, structure, soft delete |
| `DocumentPage` | document, page number, text, global char offset (unique per document/page) |
| `DocumentPassage` | document, page, page number, section, text, char start/end (unique), embedding model/dimensions/index version/vector |
| `Collection` | owner, project, name, description |
| `LibraryItem` | user, project, paper, document, collection, reading progress (unique user+project+paper) |
| `Annotation` | user, document, version, page, selected text, position data, type, colour, content, tags, linked question |

## 4. Discovery

`SavedSearch` (user, project, query, filters, providers, schedule, alert state), `SearchAlert`
(executed_at, new papers/status), `SearchRun` (user, project, query, filters, providers,
per-provider status, counts, duplicate count, ranking config).

## 5. Research intelligence

`ResearchConversation` and `ResearchMessage`; `ResearchRun` (project, user, query, plan, status,
model configuration, token usage, cost, cancellation, request id, result summary); 
`ResearchAgentExecution` (agent type, input/output, status, error, duration);
`EvidenceClaim` (run/project, claim, type, status, reviewer notes); `EvidenceReference` (claim,
paper/document/passage, page, excerpt, relationship, confidence);
`KnowledgeEntity`/`KnowledgeRelation` (project, type, canonical key, provenance);
`GraphView` (saved configuration); `GapReport` (candidate gaps, corpus, status).

## 6. Systematic reviews

`SystematicReview` (project, type, protocol, version, status, blind screening); 
`ReviewProtocolVersion`; `ReviewSearch`; `ReviewStudy` (paper, screening/full-text/final states,
reasons, AI suggestion, duplicate_of); `ScreeningDecision` (append-only, `is_current`,
`superseded_at`); `ReviewAssignment`; `DataExtractionSchema`; `DataExtraction` (per reviewer,
current/superseded, source links); `QualityAssessment` (framework-specific, unique per
study/reviewer/framework).

## 7. Data and experiments

`Dataset` (project, name, current version, soft delete); `DatasetVersion` (immutable file key,
hash, format, rows, columns, schema); `StatAnalysis` (dataset version, type, variables, config,
assumptions, results, limits, warnings); `Experiment` (project, dataset version, configuration);
`ExperimentRun` (parameters, metrics, environment, code version, seed, artifacts, status);
`NotebookSession` (requested/disabled/running status, limits, output).

Dataset files are outside the database; `storage_key` points into private storage.

## 8. Writing and publishing

`Manuscript` (project, title, abstract, keywords, authors, template, word limit, status, current
version, soft delete); `ManuscriptVersion` (version number, editor JSON, LaTeX, plain text,
content hash, checkpoint, creator — unique manuscript+version); `ManuscriptComment`;
`ManuscriptClaim` (claim text, location, status); `ManuscriptClaimEvidence` (paper/document/page/
excerpt/relationship/verification); `Citation` (key, style, metadata, BibTeX — unique per
manuscript); `PublicationVenue` (scope, types, open access, fees, indexing, source, last verified);
`VenueChecklistItem`; `Submission` and `SubmissionEvent`; `PeerReviewComment` and `ReviewResponse`;
`PublicationRecord`.

## 9. Academy, collaboration and infrastructure

`Course` (stable slug unique), `Lesson` (stable slug unique per course), `CourseProgress` (JSON
completed/bookmarked stable lesson ids, timestamps, certificate timestamp).
`ProjectInvitation` (hashed token, expiry, status), `Notification`, `AuditEvent` (actor, project/
organisation, action, resource, metadata, request id, IP), `SyncDevice`, `SyncChange` (idempotent
client change id, base/server version, status, conflict payload), `Job` (type, status, progress,
payload, result, error, idempotency key, timestamps).

## 10. Design rules

- UUIDs for new public identifiers; stable slugs for Academy IDs.
- Foreign keys with explicit deletion behaviour; `SET_NULL` for audit actors and optional
  provenance; `CASCADE` for owned content.
- Unique constraints on identifiers, memberships and version numbers.
- Indexes on project/status, document/page, DOI/arXiv/title, review status, job status.
- Soft delete: project archive, document/note/manuscript deletion. Dataset deletion is a hard
  delete so its private versions and files are removed rather than orphaned.
- Append-only: activity, audit, screening decisions (superseded, not edited), manuscript versions.
- Large binaries never stored in relational columns; extracted text/passages are database rows for
  passage-level citations, with page and character offsets.
- Secrets are environment variables, never JSON.
- JSONB/JSON is used only for flexible metadata, provider payloads, configurations and results.

## 11. Derived indexes

`DocumentPassage.embedding` and its metadata are derived and rebuildable. The legacy ChromaDB
collection remains the authority for the old RAG pipeline. New lexical retrieval works without
embeddings; enabling Ollama embeddings records model, dimensions and index version so incompatible
vectors are never mixed. A future pgvector migration can reuse `DocumentPassage`.