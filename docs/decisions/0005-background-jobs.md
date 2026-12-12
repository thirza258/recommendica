# ADR 0005 — Durable jobs with three execution modes

**Status:** Accepted

## Context

Ingestion, research runs, exports and alerts outlive an HTTP request. Local development and tests
must remain simple, while production needs retries and durability.

## Decision

Create a `Job` row before execution. Dispatch through:

1. eager execution when `PLATFORM_EAGER_JOBS=True` (development/tests);
2. Celery when `CELERY_BROKER_URL` is set;
3. a bounded daemon thread otherwise.

Handlers are idempotent; ingestion replaces derived pages/passages on retry.

## Consequences

- Tests are deterministic and fast.
- The thread fallback is not durable across process restarts; production should configure Celery.
- Job status/progress/cancellation are visible through the API regardless of the execution mode.