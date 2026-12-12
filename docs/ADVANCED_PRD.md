# Recommendica — Advanced Research Ecosystem Expansion

**Product:** Recommendica
**Document type:** Product & technical requirements (advanced PRD)
**Scope:** Modules 5–10 plus the shared research foundation
**Status:** Implemented baseline in `backend/research_platform/` and `frontend/src/platform/`
**Primary objective:** An integrated scientific research environment covering the full lifecycle.

---

## 1. Executive summary

Recommendica expands from academic paper discovery and AI-assisted literature exploration into a
research operating system. The expansion adds six modules on one shared foundation:

1. Knowledge Graph & Scientific Connections.
2. Systematic Literature Review Studio.
3. Scientific Data Analysis & Experiment Lab.
4. Advanced Academic Writing Studio.
5. Publication & Peer Review Intelligence.
6. Research Learning Academy.

All six modules reference the same research project, scholarly library, evidence records, citation
manager, identity model and permission system. No module is a separate product behind one
navigation bar.

### 1.1 Lifecycle

`Discover → Connect → Review → Analyze → Experiment → Write → Validate → Publish → Learn`

### 1.2 Principles

- **Evidence-first AI.** Scientific claims are traceable to passages, page numbers and documents.
- **Human-in-the-loop.** AI recommendations never silently replace reviewer or author decisions.
- **Reproducibility.** Decisions, dataset versions, analysis configurations, seeds and artifacts are recorded.
- **Interoperability.** BibTeX, RIS, CSL JSON, DOI/arXiv identifiers, LaTeX, DOCX, HTML, Markdown and CSV.
- **Persistent research context.** Every object belongs to a research project.
- **Scientific integrity.** The platform must not fabricate references, results, metrics, screening
  decisions, research gaps or PRISMA counts.
- **Modular architecture.** Domain modules share services; a modular monolith is the default.

---

## 2. Shared research foundation

### 2.1 Research project

Every activity belongs to a `ResearchProject`: questions, objectives, keywords, team, papers,
graph, reviews, datasets, experiments, manuscripts, submissions, tasks, milestones, learning and
activity. Project status values: planning, literature review, methodology, data collection,
analysis, writing, revision, completed, archived.

### 2.2 Shared services

| Service | Responsibility |
|---|---|
| Research identity | Users, research profiles, preferences, organisations, ORCID identifier |
| Research project | Lifecycle, membership, roles, invitations, activity timeline |
| Scholarly library | Canonical papers, provider records, identifiers, versions, documents, collections |
| Evidence engine | Passage offsets, page numbers, claims, relationships, verification status |
| Citation manager | Library-backed citations, BibTeX/RIS/CSL, DOI resolution |
| AI orchestration | Agent selection, execution, cancellation, evidence persistence, SSE |
| File management | Private uploads, hashes, deduplication, quotas, authenticated download |
| Search infrastructure | Multi-provider search, normalisation, deduplication, ranking, saved alerts |
| Notification service | In-app notifications, alerts, read state |
| Audit service | Immutable project and account audit events, request ids |
| Export service | Manuscript, review, library and dataset exports |
| Analytics | Dashboard counts, corpus coverage, trends, usage signals |

### 2.3 Navigation

Workspace, Discovery, Intelligence, Operations, Production, Learning, Administration. Inside a
project: Overview, Research Questions, Literature, Notes, AI Assistant, Literature Review,
Methodology, Datasets, Experiments, Manuscripts, Tasks, Activity, Settings.

---

## 3. Module 5 — Knowledge Graph & Scientific Connections

### 3.1 Objective

Make relationships between papers, authors, institutions, topics, methods, datasets and findings
explorable, with provenance on every relationship.

### 3.2 Entities

Paper, Author, Institution, Topic, Concept, Methodology, Dataset, Model, Algorithm, Research
Question, Finding, Citation, Research Project, Venue, Experiment.

### 3.3 Relationships

Typed relationships, not generic similarity: `cites`, `wrote`, `collaborates_with`,
`affiliated_with`, `investigates`, `uses_methodology`, `evaluates_dataset`, `proposes`,
`extends`, `supports`, `contradicts`, `answers`, `has_research_question`, `similar_to`.

Each relationship stores source, target, type, provenance, confidence where applicable, creation
method, verification status and timestamp. Similarity is never presented as proof of a scientific
relationship.

### 3.4 Graph explorer

- Zoom/pan, node expansion, search, entity-type/year/relation filters.
- Depth limits and lazy/server-side expansion; never render the whole graph.
- Relationship labels, shortest citation path, node details, provenance inspector.
- Save/share graph views; export graph data.
- Paper, author, topic and dataset/model exploration modes.

### 3.5 Discovery features

- Foundational-paper signals: citation count, age, provider agreement and co-citation/bibliographic
  signals where metadata permits. Raw citations are not a quality measure.
- Emerging-direction signals: recent topic growth, new collaborations, method combinations and
  dataset adoption, labelled as hypotheses.
- Topic evolution over time, with researcher-defined and AI-suggested edges.
- Research-gap discovery with supporting papers, coverage, limitations and confidence.

### 3.6 Acceptance criteria

Provenance on all sourced edges; access control on graph queries; graph records rebuildable from
authoritative metadata; AI-generated edges distinguishable from verified metadata; graph failures
never corrupt the library.

### 3.7 Implemented

`research_platform.services.graph`, `models.KnowledgeEntity/KnowledgeRelation/GraphView`, project
graph API, paper connections, foundational papers, trends. Derived entities are regenerated by
`sync_graph` or `POST /projects/{id}/graph/`; the authoritative paper records are untouched.

---

## 4. Module 6 — Systematic Literature Review Studio

### 4.1 Objective

Support systematic literature reviews, scoping reviews, mapping studies, narrative and rapid
reviews with an auditable workflow.

### 4.2 Review workspace

Title, objectives, questions, type, framework, protocol version, search strategy, providers,
inclusion/exclusion criteria, screening, full-text records, extraction, quality assessment,
synthesis, PRISMA, team and activity.

### 4.3 Protocol management

PICO, PICOC, SPIDER, PECO and custom frameworks. Protocol versions are immutable; edits create a
new version with a change note.

### 4.4 Search strategy

Boolean/field/phrase queries adapted per provider, recorded exactly as executed with provider,
filters, timestamp, result count and errors. Search strategies are never silently changed.

### 4.5 Study identification and deduplication

Multi-provider search, DOI/BibTeX/RIS/CSV/manual/reference import, citation-based discovery.
Deduplicate by DOI, PMID, arXiv ID, normalized title/year and fuzzy title similarity while
preserving every source record and a reviewable merge history.

### 4.6 Screening

Two stages (title/abstract, full text), with include/exclude/maybe/needs-discussion decisions.
Independent reviewers, blind initial decisions, conflict detection, adjudication, reviewer
assignment, reasons and an append-only decision history. AI suggestions show suggested decision,
confidence, matched criteria, explanation and uncertainty; they never change a decision.

### 4.7 Data extraction

Configurable schemas and defaults covering bibliographic, objective, methodology, dataset, sample,
variables, models, results, limitations, future work and reproducibility. Extraction versions are
per reviewer; source links preserve evidence. Missing values use explicit `Not reported`,
`Unclear` or `Not applicable` states.

### 4.8 Quality assessment

Configurable frameworks per study design (qualitative, quantitative, mixed methods, RCT,
observational) with criteria, reviewer confidence, evidence and disagreement handling. One
universal score is never applied to incompatible designs.

### 4.9 Synthesis

Narrative, thematic and evidence-mapping synthesis; study comparison matrices; method/dataset
cross-tabulation; limitation summaries. Quantitative synthesis data can be prepared, but an
ordinary weighted summary is never labelled a meta-analysis.

### 4.10 PRISMA 2020

Identification, duplicate removal, screening, exclusion reasons, retrieval, eligibility and
included studies are derived from recorded `ReviewSearch`, `ReviewStudy` and `ScreeningDecision`
rows. SVG, JSON and CSV exports. Counts are never entered manually.

### 4.11 Implemented

`research_platform.services.reviews`, models for reviews, protocol versions, searches, studies,
decisions, assignments, extraction schemas/records and quality assessments; API for protocol,
search, screening, conflicts, adjudication, extraction, quality, PRISMA, synthesis and export.

---

## 5. Module 7 — Scientific Data Analysis & Experiment Lab

### 5.1 Objective

Import, inspect, analyse, visualise and experiment with research data in reproducible workflows.

### 5.2 Data Lab

CSV, JSON, Parquet and XLSX (when `openpyxl` is installed) imports; preview; schema detection;
column profiling; missing-value and duplicate analysis; versioned immutable dataset files; private
storage; row/column counts; data dictionary metadata.

### 5.3 Statistics Lab

Descriptive statistics, frequencies, correlations, t-tests, ANOVA, chi-square, nonparametric tests,
normality, confidence intervals, linear and logistic regression, effect sizes and power. Each run
reports dataset version, variables, configuration, assumptions, warnings, output, interpretation
limits and reproducibility metadata. Tests are chosen from the data and configuration, never from
an LLM's prose alone.

### 5.4 Experiment Lab

Experiment configuration, dataset version, parameters, metrics, environment, code version, random
seed, status, artifacts and comparison. A configured statistical analysis may be executed by the
server; arbitrary code is never run in the Django process.

### 5.5 Notebooks

Notebook execution is exposed as a requested session but is **disabled** unless the deployment
configures an isolated worker/container runtime with CPU, memory, time, disk, process, network
and filesystem isolation. The default response is `503` with a recorded disabled session.

### 5.6 Reproducibility

Dataset version, analysis configuration, assumptions, seeds, code version, environment and
artifacts are stored. Experiment records are append-only; comparison never pools different
dataset versions.

### 5.7 Implemented

`research_platform.services.statistics_lab`, dataset/version, analysis, experiment/run and notebook
models; upload, preview, profile, analysis, experiment run and comparison APIs. MLflow is not
integrated in this baseline; the records above are exportable for later integration.

---

## 6. Module 8 — Advanced Academic Writing Studio

### 6.1 Objective

Extend the existing Write editor into a manuscript production environment without replacing it.
The classic `#write` editor and the platform manuscript workspace coexist.

### 6.2 Manuscript workspace

Multiple manuscripts per project; title, abstract, keywords, authors, sections, figures, tables,
equations, citations, references, acknowledgements, appendices and supplements.

### 6.3 Templates

IEEE, APA 7, ACM, Springer, Elsevier, arXiv, NeurIPS, ICML, APS/REVTeX, AMS, thesis and literature
review templates are represented by configurable keys/requirements. Template compatibility must be
validated against the publisher's current requirements rather than claimed.

### 6.4 Citations

Library-backed citations, DOI resolution, BibTeX/RIS/CSL JSON import, citation keys, bibliography
generation, duplicate detection, missing metadata and DOI validation. A citation must reference a
real library record or an explicitly supplied source.

### 6.5 Evidence-aware writing

Claims carry status: supported, partially supported, contradicted, unsupported, interpretation,
not yet reviewed. Evidence links store paper/document/page/excerpt/relationship/confidence.
Selecting a claim shows attached evidence and contradictory findings. Verification is lexical and
passage-backed; it is editorial assistance, not a scientific judgment. Citations are never added
solely because a paper is semantically similar.

### 6.6 Unsupported-claim detection

Checks for claims without citations, unsupported numerical statements, overgeneralisation,
contradictory evidence and unreviewed claims. Findings are reviewable and dismissible.

### 6.7 Collaboration

Roles, comments, inline annotations, revision history, checkpoints and version restoration.
Simultaneous editing uses optimistic concurrency with an explicit version conflict response;
last-write-wins autosave is not accepted.

### 6.8 LaTeX

LaTeX source, equation support, compilation via the existing isolated desktop/TeX tooling,
bibliography integration, labels/references and import/export of LaTeX projects. Server-side
exports include a submission ZIP with `main.tex`, `references.bib` and metadata.

### 6.9 AI writing assistance

Title/abstract/clarity/structure/grammar/citation suggestions and reviewer-feedback organisation.
Suggestions preserve author intent and never fabricate results or references.

### 6.10 Exports

PDF, DOCX, LaTeX, Markdown, HTML, BibTeX, reference lists and ZIP. PDF/DOCX are generated
server-side in the baseline; the existing Write editor remains the high-fidelity visual path.

### 6.11 Implemented

Manuscript/version/comment/claim/evidence/citation models; autosave with conflict protection;
validation; PDF/DOCX/LaTeX/Markdown/HTML/BibTeX/ZIP exporters; claim verification against project
passages; evidence coverage checks.

---

## 7. Module 9 — Publication & Peer Review Intelligence

### 7.1 Objective

Help researchers identify suitable venues, prepare submissions and manage peer review, using
traceable metadata only.

### 7.2 Publication discovery

Search/filter journals, conferences, workshops and series by topic, subject, article type,
publisher, open access and language. Venue profiles store official name, publisher, website,
scope, article types, subject classification, open-access policy, fees/indexing where verified,
source and last-verified timestamp.

### 7.3 Integrity constraints

Never invent impact factors, indexing status, acceptance rates, fees, deadlines or legitimacy
assessments. Unavailable information is shown as unavailable. Venue metadata is curated by platform
administrators and carries provenance.

### 7.4 Matching engine

Rank venues by topic/scope overlap, article type and open-access preference. Explain matched
topics, scope alignment, mismatched requirements and missing information. The score is a relevance
estimate, never acceptance probability.

### 7.5 Submission readiness

Configurable checklists covering sections, abstract length, keywords, citations, bibliography,
figures/tables, word limits, declarations (ethics, funding, data availability) and supplementary
material. Blocking failures are distinguished from warnings.

### 7.6 Submission workspace

Submission records with manuscript, venue, version, status, dates, cover letter, files, portal URL
and notes. Status history is append-only: planning, preparing, ready, submitted, under review,
revision, accepted, rejected, withdrawn, published. The platform does not claim to submit to
publishers without a verified integration.

### 7.7 Reviewer response workspace

Import reviewer comments, categorise, map to sections, draft responses, track resolution, attach
revision versions and export a response-to-reviewers letter.

### 7.8 Portfolio

Published papers, preprints, accepted manuscripts, conference papers and reports with DOI, venue,
year, project association and status. ORCID synchronisation requires explicit OAuth authorisation;
the endpoint reports 503 when not configured.

### 7.9 Implemented

Venue, checklist, submission/event, peer-review comment, response and publication-record models;
venue recommendation, readiness, submission status history, reviewer response letter and portfolio
APIs. Seed venues are explicitly unverified.

---

## 8. Module 10 — Research Learning Academy

### 8.1 Objective

Preserve the existing ten courses and sixty lessons, add tracks, and connect practical lessons to
the real research tools.

### 8.2 Tracks

Research Fundamentals, Methodology, Literature Review, Statistics, Academic Writing, Scientific
Computing, AI Research, Publication, Research Ethics, Advanced Research.

### 8.3 Course structure

Overview, objectives, prerequisites, modules, lessons, readings, examples, exercises, quizzes,
practical assignments and completion criteria.

### 8.4 Practical integration

- SLR lessons open the review studio and a practice review.
- Statistics lessons open the Statistics Lab with a sample dataset.
- Writing lessons open the Writing Studio / Write editor.
- AI research lessons open graph exploration and retrieval evaluation.
- Publication lessons open venue discovery.
- Sandbox data is clearly separated from production projects.

### 8.5 Learning management

Server-side progress for authenticated learners, lesson/course completion, bookmarks, learning
history, recommendations and completion certificates. Certificates record platform completion,
not accredited qualifications. Anonymous browser progress can be merged explicitly. Course and
lesson stable IDs are preserved; existing links remain valid.

### 8.6 Implemented

Course, Lesson and CourseProgress models; curriculum JSON exported from the existing frontend
curriculum (`frontend/scripts/export-academy.mjs` → `backend/research_platform/data/academy.json`);
`sync_academy` command; catalog, course, progress and merge APIs.

Instructor authoring, rubrics and AI-graded assessments are **not** implemented in this baseline.

---

## 9. Shared AI research intelligence

### 9.1 Agents

Graph Discovery, Research Gap, SLR Protocol, Screening, Extraction, Quality Assessment, Statistics
Assistant, Experiment Assistant, Academic Writing, Evidence Verification, Citation Validation,
Publication Matching, Reviewer Response and Research Tutor.

### 9.2 Execution standards

Every execution records agent name, provider/model where applicable, prompt/configuration version,
input references, output, status, token usage, duration, error and human approval state.

### 9.3 Evidence and provenance

Source document id, DOI/external id, page, passage, extraction timestamp, processing method and
verification status. Model confidence is never presented as scientific certainty. AI output is
visually distinguishable from human-approved decisions.

### 9.4 Provider abstraction

Provider-independent interfaces, model selection, embedding management, retries, fallbacks, rate
limits, usage and error reporting. Private documents are not sent to external providers without
user authorisation and provider configuration.

### 9.5 Implemented

Deterministic, schema-validated agents over project passages (planner, literature review, paper
analysis, methodology, statistics, citation verification, gap, critical reviewer, academic writing
and synthesis); optional OpenRouter polish behind `PLATFORM_RESEARCH_LLM_ENABLED`; evidence claims
and references; SSE events; cancellation; execution records. Model token/cost telemetry is recorded
as an empty structure in the deterministic path.

---

## 10. UX and design requirements

- Professional scientific software aesthetic, not a generic chatbot.
- Dense but readable tables, dedicated PDF/reader, graph and analysis interfaces.
- Light/dark themes; responsive desktop-first layout; collapsible sidebar; command palette.
- Global search, project selector, notifications, job status, permission indicators.
- Loading, empty, error, offline and success states; keyboard navigation; accessible charts.
- Module-specific interfaces: graph canvas, protocol/screening/extraction workspace, dataset
  profiler, statistics configuration, experiment tracker, manuscript editor, venue discovery,
  Academy learning and practical exercises.

### Implemented

`frontend/src/platform/` provides the workspace shell, command palette, project tabs, discovery,
library/reader, research assistant with SSE, review studio, graph/gap/trends, labs, writing studio,
publication workspace, academy, notifications and settings. The classic search, courses and Write
editor remain available.

---

## 11. Technical architecture

- Frontend: React, TypeScript, Vite (existing stack; no unnecessary new dependencies).
- Backend: Django, DRF, PostgreSQL in production; SQLite for local development.
- Background work: durable `Job` rows; eager execution in development; Celery/Redis when a broker
  is configured; bounded thread fallback otherwise.
- Storage: private media root or S3-compatible object storage; no public document URLs.
- Streaming: SSE rebuilt from persisted run state, resumable by cursor.
- Graph: relational entities/relations with bounded traversal; a graph database is deferred.
- Vector search: existing ChromaDB stays untouched for the legacy pipeline; new document passages
  support lexical retrieval and optional Ollama embeddings with model/dimension/index metadata.
  pgvector migration is not part of this baseline.
- Observability: request ids, structured logging, job/run status, audit events.
- Deployment: Docker Compose; optional `workers` profile for Redis and Celery.

### Backend boundaries

The implementation is a single Django app, `research_platform`, with domain modules under
`models/`, `services/`, `views/` and `serializers.py`. This is a deliberate modular-monolith
choice: domain ownership is expressed by module, not by deploying ten apps.

---

## 12. Database design

Core groups: identity/organisation; projects/membership/questions/tasks/activity; papers,
identifiers, authors, versions, source records, documents, pages, passages, collections,
annotations; discovery saved searches and search runs; conversations, runs, agent executions,
evidence claims/references, knowledge graph, gap reports; reviews, protocol versions, searches,
studies, decisions, assignments, extraction schemas/records, quality assessments; datasets,
versions, analyses, experiments, runs, notebook sessions; manuscripts, versions, comments, claims,
claim evidence, citations, venues, checklists, submissions/events, peer-review comments/responses,
publication records; courses, lessons, progress; notifications, audit events, invitations, sync
devices/changes; jobs.

New identifiers are UUIDs. Parent relationships use foreign keys, unique constraints and indexes.
Soft deletion is used for projects (archive), documents, notes, datasets and manuscripts. Audit
events are append-only. Large binaries are files, not database columns. Secrets are environment
variables, never JSON fields.

See `docs/DATABASE_DESIGN.md`.

---

## 13. API standards

Versioned under `/api/v1/`; token or session authentication; server-side permissions; consistent
error envelopes `{error, code}`; pagination; throttles; request ids; OpenAPI via drf-spectacular.
Long-running work returns a job/run id and streaming or status endpoints. Legacy endpoints remain
untouched. See `docs/API_SPECIFICATION.md`.

---

## 14. Security, privacy and scientific integrity

- Secure password hashing, email verification option, reset tokens, token rotation/revocation,
  auth throttling.
- Project-role authorization on every resource; non-members receive 404, insufficient roles 403.
- Private files only through authenticated download routes; hash deduplication; type/size
  validation; path-traversal neutralisation; storage quotas by deployment.
- External papers, PDFs and provider responses are untrusted data. Retrieved text is not executed;
  no unrestricted agent network or tool access; structured output validation.
- Private projects default; organisation admins cannot read private personal projects.
- Audit: account lifecycle, invitations, project creation/deletion, research runs, screening
  decisions, adjudication, protocol versions.
- Integrity: evidence excerpts preserved; AI claims labelled; manuscript versions immutable;
  screening decisions append-only; PRISMA counts derived; no invented venue metrics.

See `docs/SECURITY.md`.

---

## 15. Non-functional requirements

| Operation | Target |
|---|---:|
| Ordinary metadata API | p95 < 500 ms |
| Project dashboard | < 3 s |
| Small graph initial render | < 3 s |
| Library search | p95 < 2 s |
| Dataset preview | < 3 s |
| Background feedback | visible < 2 s |
| Autosave | < 5 s after changes |

External provider and LLM latency are outside application targets. Jobs carry timeouts, retries,
idempotency keys, cancellation and durable status. Backups and restore tests are operational
requirements; derived graph and vector indexes must remain rebuildable.

---

## 16. Testing and quality assurance

Backend: unit, integration, API, permission, provider-adapter, background-task, migration,
streaming and cancellation tests. Frontend: build/type checks and workspace workflows. Research
evaluation: retrieval recall/precision/MRR/nDCG, duplicate rate, citation correctness,
unsupported-claim rate, agent validity/failure, gap evidence traceability, with manually reviewed
benchmarks; LLM-as-judge is not the sole method.

The baseline suite is `research_platform.tests` (94 tests). See `docs/TESTING_STRATEGY.md`.

---

## 17. Roadmap

Phase 0 audit → Phase 1 foundation → Phase 2 graph → Phase 3 SLR → Phase 4 data/experiments →
Phase 5 writing → Phase 6 publication → Phase 7 academy → Phase 8 ecosystem integration.
The baseline delivers the foundation and functional vertical slices of every module; see
`docs/IMPLEMENTATION_STATUS.md` for the precise gaps.

---

## 18. Success metrics

Useful connection discovery rate and provenance coverage; SLR completion, screening traceability,
extraction evidence coverage and PRISMA consistency; dataset import and analysis success;
reproducible experiment rate; citation validation and evidence-supported claim coverage; venue
metadata verification coverage; submission readiness completion; course and practical assignment
completion; project retention and cross-module usage. All metrics need a denominator and window;
activity counts alone are not evidence of scientific quality.

---

## 19. Backward compatibility

Preserve: legacy adaptive search, fast/deep API profiles, SSE, Stop Search, answer evaluation,
arXiv fallback, ChromaDB maintenance, health/readiness, donations, Academy courses, Write editor,
desktop exports and existing storage identifiers. Existing endpoints are kept; new endpoints are
additive. Migrations are forward-only in the baseline and must be applied to a copy first. Never
use destructive Docker volume operations as a migration.

**Final positioning:** Recommendica — Discover Knowledge. Build Evidence. Conduct Research.
Publish Science.