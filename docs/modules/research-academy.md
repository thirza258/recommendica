# Research Academy module

**Specification:** `docs/ADVANCED_PRD.md` §8
**Code:** `backend/research_platform/services/academy.py`, `views/academy_views.py`,
`frontend/scripts/export-academy.mjs`, `backend/research_platform/management/commands/sync_academy.py`,
`frontend/src/platform/views/Academy.tsx`
**Models:** `Course`, `Lesson`, `CourseProgress`

## Implemented

- Catalog exported from the existing curriculum source of truth (`frontend/src/data/courses.ts`):
  10 courses, 60 lessons, stable course/lesson IDs.
- Idempotent `sync_academy`; existing IDs are updated, never renamed or removed.
- Public catalog with per-user progress when authenticated.
- Server-side progress: completed lessons, bookmarks, last access, completion timestamp,
  certificate timestamp. Unknown lesson IDs are ignored.
- Explicit anonymous-progress merge endpoint; invalid course/lesson IDs are reported as skipped.
- Practical links from courses to the real workspace tools (review studio, Statistics Lab, Writing
  Studio, graph, publication, library, discovery).
- Certificates state that they record platform completion, not accredited qualifications.

## API

`GET academy/courses/`, `GET academy/courses/{slug}/`, `GET/POST academy/progress/`,
`POST academy/progress/merge/`.

## Limitations

- Quizzes, assignments, rubrics, instructor authoring, video hosting, assessment grading and
  sandbox environments are not implemented in this baseline.
- Practical exercises open real tools; there is no isolated sample-data sandbox.
- Learning recommendations and skill analytics are not implemented.