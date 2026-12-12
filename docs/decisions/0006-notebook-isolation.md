# ADR 0006 — Notebook execution is refused without isolation

**Status:** Accepted

## Context

The advanced PRD asks for Jupyter integration. Executing arbitrary Python inside the Django process
would expose secrets, the database and other users' files.

## Decision

Expose a notebook session request API but refuse execution unless
`PLATFORM_NOTEBOOK_EXECUTION_ENABLED` is true **and** a deployment supplies an isolated runtime.
The default response is `503`, and the refused session is recorded as `disabled` with a clear
error. No user code is ever executed by the web process.

## Consequences

- The feature cannot be faked or accidentally enabled.
- A future isolated worker must implement CPU/memory/time/disk/network/filesystem limits, cleanup,
  authorization and audit before flipping the flag.
- The rest of the Experiment Lab remains usable for recorded analyses and metrics.