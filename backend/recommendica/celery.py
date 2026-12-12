"""Celery application for the research platform's background jobs.

The web process only enqueues job ids; workers execute them.  When no broker
is configured the platform falls back to a bounded thread or eager execution,
so a local run works without Redis.
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "recommendica.settings")

app = Celery("recommendica")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
