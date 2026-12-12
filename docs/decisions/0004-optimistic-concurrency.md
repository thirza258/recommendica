# ADR 0004 — Optimistic concurrency for manuscripts and sync

**Status:** Accepted

## Context

Autosave with last-write-wins silently destroys work when two clients edit the same manuscript or
when the desktop syncs stale state.

## Decision

Manuscript saves accept a `base_version`. A mismatch returns HTTP `409` with `version_conflict`
and the server's current version. The desktop sync protocol uses change envelopes with
`base_version` and `server_version`; stale changes are stored as `conflict` with a server snapshot
and are never applied. Autosave updates the current draft; explicit checkpoints append immutable
versions.

## Consequences

- No silent overwrite.
- Clients must implement conflict resolution or at least surface the conflict to the user.
- Real-time collaborative editing (CRDT/OT) is not implemented; it can be layered on later using
  the same version boundary.