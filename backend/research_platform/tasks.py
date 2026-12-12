"""Celery tasks for durable background execution (optional dependency)."""

from __future__ import annotations

try:
    from celery import shared_task
except ImportError:  # pragma: no cover - Celery is optional in development
    shared_task = None


if shared_task is not None:

    @shared_task(name="research_platform.run_platform_job")
    def run_platform_job(job_id):
        from .services.jobs import execute_job

        execute_job(job_id)
        return {"job_id": str(job_id)}

else:  # pragma: no cover
    run_platform_job = None