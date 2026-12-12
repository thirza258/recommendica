"""Run every saved search whose alert schedule is due."""

from django.core.management.base import BaseCommand

from research_platform.services.alerts import run_due_alerts


class Command(BaseCommand):
    help = "Execute due saved-search alerts and create notifications."

    def handle(self, *args, **options):
        job_ids = run_due_alerts()
        self.stdout.write(
            self.style.SUCCESS(f"Dispatched {len(job_ids)} alert job(s).")
        )