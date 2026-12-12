"""Platform health and readiness signals beyond the legacy liveness probe."""

from __future__ import annotations

import os
import tempfile
from datetime import timedelta

from django.conf import settings
from django.db import connection
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Job
from ..services import providers


class PlatformHealthView(APIView):
    """GET /api/v1/health/platform/

    Liveness stays at the legacy `/health/`. This endpoint reports whether the
    platform's own dependencies are usable: database, private storage, job
    backlog and provider configuration. It never calls external providers or
    LLMs, so a slow vendor cannot make the platform look down.
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        checks = {}

        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            checks["database"] = {"ok": True}
        except Exception as exc:  # pragma: no cover - infrastructure failure
            checks["database"] = {"ok": False, "error": str(exc)}

        try:
            root = settings.MEDIA_ROOT
            os.makedirs(root, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=root, prefix=".health-", delete=True):
                pass
            checks["private_storage"] = {"ok": True, "root": str(root)}
        except Exception as exc:
            checks["private_storage"] = {"ok": False, "error": str(exc)}

        try:
            now = timezone.now()
            checks["jobs"] = {
                "ok": True,
                "queued": Job.objects.filter(status=Job.STATUS_QUEUED).count(),
                "running": Job.objects.filter(status=Job.STATUS_RUNNING).count(),
                "failed_last_24h": Job.objects.filter(
                    status=Job.STATUS_FAILED, completed_at__gte=now - timedelta(hours=24)
                ).count(),
            }
        except Exception as exc:  # pragma: no cover
            checks["jobs"] = {"ok": False, "error": str(exc)}

        checks["research_providers"] = {
            "ok": any(
                item["available"] for item in providers.available_providers().values()
            ),
            "providers": providers.available_providers(),
        }
        checks["background_execution"] = {
            "mode": "celery"
            if getattr(settings, "CELERY_BROKER_URL", "")
            else "eager"
            if getattr(settings, "PLATFORM_EAGER_JOBS", False)
            else "thread",
            "celery_configured": bool(getattr(settings, "CELERY_BROKER_URL", "")),
        }
        checks["embeddings"] = {
            "provider": getattr(settings, "PLATFORM_EMBEDDING_PROVIDER", "none"),
            "model": getattr(settings, "PLATFORM_EMBEDDING_MODEL", ""),
        }
        checks["notebook_execution_enabled"] = bool(
            getattr(settings, "PLATFORM_NOTEBOOK_EXECUTION_ENABLED", False)
        )

        required_ok = checks["database"]["ok"] and checks["private_storage"]["ok"]
        return Response(
            {
                "status": "ok" if required_ok else "degraded",
                "checks": checks,
                "note": "External providers and AI services are reported by configuration, not "
                "probed, so vendor latency does not affect readiness.",
            },
            status=200 if required_ok else 503,
        )