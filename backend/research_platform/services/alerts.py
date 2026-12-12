"""Saved-search alerts: execute, diff and notify."""

from __future__ import annotations

from datetime import datetime, timezone

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone as dj_timezone

from ..models import Notification, SavedSearch, SearchAlert
from . import providers
from .notifications import notify


def _interval_seconds(schedule):
    return settings.PLATFORM_ALERT_SCHEDULES.get(
        (schedule or "daily").lower(), settings.PLATFORM_ALERT_SCHEDULES["daily"]
    )


def due_saved_searches(now=None):
    now = now or dj_timezone.now()
    due = []
    for saved in SavedSearch.objects.filter(
        alerts_enabled=True, paused_at__isnull=True
    ).select_related("user", "project"):
        if saved.last_run_at is None:
            due.append(saved)
            continue
        elapsed = (now - saved.last_run_at).total_seconds()
        if elapsed >= _interval_seconds(saved.schedule):
            due.append(saved)
    return due


def run_saved_search(saved, limit=None):
    """Execute one saved search and record only genuinely new results."""
    limit = int(limit or getattr(settings, "PLATFORM_ALERT_MAX_RESULTS", 50))
    result = providers.search_and_rank(
        saved.query,
        providers=saved.providers or None,
        filters=saved.filters or {},
        limit=min(limit, 50),
    )
    papers = providers.upsert_papers(result["items"])
    current = {}
    for paper in papers:
        current[str(paper.id)] = {
            "paper_id": str(paper.id),
            "title": paper.canonical_title,
            "doi": paper.doi,
            "year": paper.publication_year,
        }
    previous_ids = set()
    for previous_alert in SearchAlert.objects.filter(saved_search=saved):
        previous_ids.update(
            item.get("paper_id") for item in (previous_alert.new_papers or [])
        )
    # Also treat any paper already in the user's library as known.
    from ..models import LibraryItem

    known_ids = set(
        str(paper_id)
        for paper_id in LibraryItem.objects.filter(user=saved.user).values_list(
            "paper_id", flat=True
        )
    )
    new_items = [
        item for paper_id, item in current.items()
        if paper_id not in previous_ids and paper_id not in known_ids
    ]
    alert = SearchAlert.objects.create(
        saved_search=saved,
        new_count=len(new_items),
        new_papers=new_items,
        provider_status=result["provider_status"],
    )
    saved.last_run_at = dj_timezone.now()
    saved.last_result_count = len(result["items"])
    saved.save(update_fields=["last_run_at", "last_result_count", "updated_at"])
    if new_items:
        title = f"{len(new_items)} new paper(s) for “{saved.title}”"
        notify(
            saved.user,
            kind="saved_search_alert",
            title=title,
            body="New results matched your saved search.",
            project=saved.project,
            payload={"saved_search_id": str(saved.id), "alert_id": str(alert.id)},
        )
        preferences = getattr(saved.user, "preferences", None)
        email_enabled = (
            (preferences.notification_preferences or {}).get("email", True)
            if preferences else True
        )
        if email_enabled and saved.user.email:
            send_mail(
                subject=title,
                message=(
                    "New results matched your saved search. Open Recommendica to review them:\n\n"
                    f"{settings.PLATFORM_FRONTEND_URL}/#workspace/discovery\n"
                ),
                from_email=settings.PLATFORM_EMAIL_FROM,
                recipient_list=[saved.user.email],
                fail_silently=True,
            )
    return {
        "saved_search_id": str(saved.id),
        "alert_id": str(alert.id),
        "results": len(result["items"]),
        "new_count": len(new_items),
        "new_papers": new_items,
        "provider_status": result["provider_status"],
    }


def run_alert_job(job):
    saved_id = (job.payload or {}).get("saved_search_id")
    try:
        saved = SavedSearch.objects.get(pk=saved_id)
    except SavedSearch.DoesNotExist:
        return {"error": "Saved search not found", "saved_search_id": saved_id}
    return run_saved_search(saved)


def run_due_alerts():
    """Create alert jobs for every due saved search (called by the scheduler)."""
    from ..models import Job
    from .jobs import create_job, dispatch

    results = []
    for saved in due_saved_searches():
        job, _ = create_job(
            user=saved.user,
            project_id=saved.project_id,
            job_type=Job.TYPE_SEARCH_ALERT,
            payload={"saved_search_id": str(saved.id)},
            idempotency_key=f"alert:{saved.id}:{datetime.now(timezone.utc):%Y%m%d%H}",
        )
        dispatch(job)
        results.append(str(job.id))
    return results