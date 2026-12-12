"""Project package.

Import the Celery app when Celery is installed so ``celery -A recommendica``
can discover tasks.  Celery is optional for local development.
"""

try:
    from .celery import app as celery_app
except ImportError:  # pragma: no cover - Celery is optional
    celery_app = None

__all__ = ("celery_app",)
