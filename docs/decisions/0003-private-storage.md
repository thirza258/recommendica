# ADR 0003 — Private files with authenticated downloads

**Status:** Accepted

## Context

Research documents, datasets and exports are private. Public object-storage URLs leak by design
(forwarded links, caches, indexing).

## Decision

Store files under a private media root (or private bucket), set `MEDIA_URL` to a path Django does
not serve, and stream downloads through authenticated DRF views that perform project-object
authorization. Export downloads verify job ownership and constrain the resolved path under the
media root.

## Consequences

- Every download costs an application request; nginx `X-Accel-Redirect` or signed URLs can be added
  later without changing the API.
- A guessed storage key is not sufficient to read a file.
- Object-storage migration must retain the same authorization checks.