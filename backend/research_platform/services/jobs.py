"""Background job creation, dispatch and durable status tracking.

HTTP requests never execute long work inline.  A Job row is written first, then
dispatched through one of three paths:

* eager (development/tests) -- run synchronously so tests are deterministic;
* Celery -- when ``CELERY_BROKER_URL`` is configured;
* a bounded daemon thread -- a fallback for single-process deployments.

Production should use Celery; the thread path exists so the platform remains
usable without extra infrastructure and is documented as such.
"""

import logging
import threading
import traceback
from datetime import datetime, timezone

from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone as dj_timezone

from ..models import Job

logger = logging.getLogger(__name__)

_started_threads = set()
_threads_lock = threading.Lock()


def create_job(*, user, project_id, job_type, payload=None, idempotency_key=""):
    """Create (or return the existing idempotent) job row."""
    if idempotency_key:
        existing = Job.objects.filter(user=user, idempotency_key=idempotency_key).first()
        if existing:
            return existing, True
    job = Job.objects.create(
        user=user if getattr(user, "is_authenticated", False) else None,
        project_id=project_id,
        job_type=job_type,
        payload=payload or {},
        idempotency_key=idempotency_key or "",
    )
    return job, False


def dispatch(job):
    """Run *job* through the configured execution path."""
    if getattr(settings, "PLATFORM_EAGER_JOBS", False):
        execute_job(job.id)
        job.refresh_from_db()
        return job
    if getattr(settings, "CELERY_BROKER_URL", ""):
        try:
            from ..tasks import run_platform_job

            run_platform_job.delay(str(job.id))
            return job
        except Exception:
            logger.exception("Celery dispatch failed; falling back to a thread")
    _dispatch_thread(job.id)
    return job


def _dispatch_thread(job_id):
    key = str(job_id)
    with _threads_lock:
        if key in _started_threads:
            return
        _started_threads.add(key)

    def target():
        try:
            close_old_connections()
            execute_job(job_id)
        finally:
            close_old_connections()
            with _threads_lock:
                _started_threads.discard(key)

    thread = threading.Thread(target=target, name=f"platform-job-{key[:8]}", daemon=True)
    thread.start()


def handler_for(job_type):
    """Resolve the handler lazily to avoid import cycles."""
    from ..models import Job

    if job_type == Job.TYPE_INGEST_DOCUMENT:
        from .ingestion import run_ingestion_job

        return run_ingestion_job
    if job_type == Job.TYPE_RESEARCH_RUN:
        from .orchestrator import run_research_job

        return run_research_job
    if job_type == Job.TYPE_SEARCH_ALERT:
        from .alerts import run_alert_job

        return run_alert_job
    if job_type == Job.TYPE_EXPORT:
        from .exports import run_export_job

        return run_export_job
    if job_type == Job.TYPE_SYNC:
        from .sync import run_sync_job

        return run_sync_job
    raise ValueError(f"Unknown job type: {job_type}")


def execute_job(job_id):
    """Execute a job exactly once, recording a durable outcome."""
    from ..models import Job

    try:
        job = Job.objects.get(pk=job_id)
    except Job.DoesNotExist:
        logger.error("Job %s disappeared before execution", job_id)
        return

    if job.status in {Job.STATUS_SUCCEEDED, Job.STATUS_FAILED, Job.STATUS_CANCELLED}:
        return

    Job.objects.filter(pk=job.pk).update(
        status=Job.STATUS_RUNNING,
        started_at=dj_timezone.now(),
        progress=max(job.progress, 1),
        error="",
    )
    job.refresh_from_db()

    handler = handler_for(job.job_type)
    try:
        result = handler(job) or {}
        job.refresh_from_db()
        if job.status == Job.STATUS_CANCELLED or getattr(job, "cancel_requested", False):
            Job.objects.filter(pk=job.pk).update(
                status=Job.STATUS_CANCELLED,
                completed_at=dj_timezone.now(),
                result=result if isinstance(result, dict) else {},
            )
            return
        Job.objects.filter(pk=job.pk).update(
            status=Job.STATUS_SUCCEEDED,
            progress=100,
            completed_at=dj_timezone.now(),
            result=result if isinstance(result, dict) else {"value": result},
        )
    except Exception as exc:
        logger.exception("Job %s (%s) failed", job.pk, job.job_type)
        Job.objects.filter(pk=job.pk).update(
            status=Job.STATUS_FAILED,
            completed_at=dj_timezone.now(),
            error=f"{type(exc).__name__}: {exc}",
            result={"traceback": traceback.format_exc(limit=8)},
        )


def update_progress(job_id, progress):
    Job.objects.filter(pk=job_id).update(progress=max(0, min(99, int(progress))))


def is_cancelled(job_id):
    return Job.objects.filter(pk=job_id, status=Job.STATUS_CANCELLED).exists()


def request_cancel(job_id):
    updated = Job.objects.filter(
        pk=job_id, status__in=[Job.STATUS_QUEUED, Job.STATUS_RUNNING]
    ).update(status=Job.STATUS_CANCELLED, completed_at=dj_timezone.now())
    return bool(updated)


def utcnow():
    return datetime.now(timezone.utc)