# Publication Intelligence module

**Specification:** `docs/ADVANCED_PRD.md` §7
**Code:** `backend/research_platform/services/publication.py`, `views/publishing_views.py`,
`frontend/src/platform/views/Publication.tsx`
**Models:** `PublicationVenue`, `VenueChecklistItem`, `Submission`, `SubmissionEvent`,
`PeerReviewComment`, `ReviewResponse`, `PublicationRecord`

## Implemented

- Venue catalogue with scope, article types, subject classification, open access, fee/indexing
  fields, source and last-verified timestamp. Only platform staff can create/edit venue metadata.
- Venue recommendation with topic/scope overlap, matched topics, mismatches, missing info and an
  explicit "not acceptance probability" disclaimer.
- Submission readiness checklist (sections, abstract, keywords, citations, figures/tables,
  declarations, word limit) that separates blocking failures from warnings.
- Submission records with manuscript/version links and append-only status history across planning
  → published.
- Reviewer comment import (blank-line separated), categorisation, responses, addressed status and
  a response-to-reviewers letter.
- Publication portfolio scoped to the user; ORCID sync endpoint reports 503 when OAuth is not
  configured.
- Seeded venue command with deliberately unverified metadata.

## API

`GET/POST venues/` (staff writes), detail, `POST venues/recommend/`, `GET/POST submissions/`,
`POST submissions/{id}/status/`, `GET/POST manuscripts/{id}/peer-review/`,
`POST peer-review/comments/{id}/respond/`, portfolio CRUD, `POST publications/orcid/sync/`.

## Limitations

- No live venue metadata provider or snapshot history; verification is manual and reflected by
  `last_verified_at`.
- No publisher submission integration.
- ORCID OAuth flow is not implemented.
- No reviewer-comment PDF/DOCX import; comments are pasted/imported as text.