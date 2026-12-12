# Writing Studio module

**Specification:** `docs/ADVANCED_PRD.md` §6
**Code:** `backend/research_platform/services/manuscripts.py`, `views/publishing_views.py`,
`frontend/src/platform/views/Writing.tsx`
**Models:** `Manuscript`, `ManuscriptVersion`, `ManuscriptComment`, `ManuscriptClaim`,
`ManuscriptClaimEvidence`, `Citation`

## Implemented

- Multiple manuscripts per project; title, abstract, keywords, authors, status, template key, word
  limit and metadata.
- Autosave updates the current draft; checkpoints append immutable versions. A stale
  `base_version` returns `409 version_conflict` with the current version. Versions can be restored
  by creating a new checkpoint.
- Validation: required sections, abstract length, keywords, word limit, citation resolution,
  uncited references, DOI format, duplicate keys, figure/table numbering gaps, LaTeX cross-reference
  resolution and claim evidence coverage.
- Evidence-aware claims with link/verify endpoints; verification uses project passages and records
  the excerpt, page and relationship; statuses supported/partial/contradicted/unsupported/not
  reviewed.
- Citations with keys, styles, metadata and BibTeX; manuscript comments API.
- Exports: PDF (plain, dependency-free), DOCX, LaTeX, Markdown, HTML, BibTeX and submission ZIP
  (`main.tex`, `references.bib`, metadata, README).
- Existing `#write` editor remains available from the workspace.

## API

`GET/POST manuscripts/`, detail, `versions/`, `history/`, `validate/`, `export/`, `claims/`,
`claims/{id}/evidence/`, `claims/{id}/verify/`, `citations/`, `comments/`,
`peer-review/`.

## Limitations

- Template keys do not implement publisher-grade layout engines; verify current venue requirements.
- Server PDF is intentionally plain; high-fidelity PDF/LaTeX compilation remains in the Write
  editor/desktop tooling.
- No track-changes or CRDT collaboration; concurrency is explicit-conflict based.
- No figure/table asset manager UI in the workspace yet.
- Comments API exists but is not surfaced in the workspace UI.