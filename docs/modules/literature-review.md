# Systematic Literature Review module

**Specification:** `docs/ADVANCED_PRD.md` §4
**Code:** `backend/research_platform/services/reviews.py`, `views/review_views.py`,
`frontend/src/platform/views/Reviews.tsx`
**Models:** reviews, protocol versions, searches, studies, decisions, assignments, extraction
schemas/records, quality assessments.

## Implemented

- Review types: systematic, scoping, mapping, narrative, rapid.
- Immutable protocol versions with change notes; PICO/PICOC/SPIDER/PECO templates delivered by the
  protocol API.
- Documented searches with exact query, providers, filters, timestamp, counts, provider status and
  errors.
- Two-stage screening; include/exclude/maybe/needs-discussion; blind independent reviewer
  decisions; append-only decision history with supersession; conflict detection; adjudication;
  reviewer assignments.
- Protocol-aware AI relevance suggestion with matched criteria, confidence, explanation and
  uncertainty. It never changes a decision.
- Configurable extraction schemas and default fields; per-reviewer versioned extraction with source
  links; design-specific quality frameworks.
- Narrative/thematic synthesis, evidence tables, method matrix, limitation summaries.
- PRISMA 2020 counts derived entirely from stored records; SVG/JSON/CSV exports.

## API

`GET/POST reviews/`, detail, `protocol/`, `searches/`, `studies/`, `screening/`, `conflicts/`,
`assignments/`, `extraction-schema/`, `extractions/`, `quality/`, `prisma/`, `synthesis/`,
`export/`, `adjudicate/`.

## Limitations

- Full-text screening is not embedded in the studio; the library reader is a separate surface.
- Deduplication across imported records relies on canonical paper identity; no fuzzy merge review
  UI yet.
- No XLSX export or PRISMA PNG/PDF.
- No automated protocol/extraction/quality agents; the baseline records human values and offers
  lexical relevance suggestions.
- Quantitative pooling is not implemented and is never labelled meta-analysis.