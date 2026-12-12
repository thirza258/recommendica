"""Sync the Research Academy catalogue from the frontend curriculum export."""

import json
from pathlib import Path

from django.core.management.base import BaseCommand

from research_platform.services.academy import sync_catalog


class Command(BaseCommand):
    help = "Load courses and lessons from research_platform/data/academy.json."

    def add_arguments(self, parser):
        parser.add_argument(
            "--path",
            default=str(Path(__file__).resolve().parents[2] / "data" / "academy.json"),
            help="Path to the exported curriculum JSON.",
        )

    def handle(self, *args, **options):
        path = Path(options["path"])
        if not path.exists():
            self.stderr.write(
                f"Curriculum export not found at {path}. Run "
                "`cd frontend && node --experimental-strip-types scripts/export-academy.mjs`."
            )
            return
        catalog = json.loads(path.read_text(encoding="utf-8"))
        result = sync_catalog(catalog)
        self.stdout.write(
            self.style.SUCCESS(
                "Academy synced: "
                f"{result['courses_created']} courses created, "
                f"{result['courses_updated']} updated, "
                f"{result['lessons_created']} lessons created."
            )
        )