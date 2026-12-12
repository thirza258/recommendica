"""In-app notifications shared by every module."""

from __future__ import annotations

from ..models import Notification


def notify(user, *, kind, title, body="", project=None, payload=None):
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return Notification.objects.create(
        user=user,
        project=project,
        kind=kind,
        title=title[:300],
        body=body,
        payload=payload or {},
    )


def mark_read(user, notification_id):
    from django.utils import timezone

    return Notification.objects.filter(
        user=user, pk=notification_id
    ).update(read_at=timezone.now())


def unread_count(user):
    return Notification.objects.filter(user=user, read_at__isnull=True).count()