"""Rebuild the derived knowledge graph for one project or all projects."""

from django.core.management.base import BaseCommand

from research_platform.models import ResearchProject
from research_platform.services.graph import sync_project_graph


class Command(BaseCommand):
    help = "Rebuild knowledge-graph entities and relations from authoritative records."

    def add_arguments(self, parser):
        parser.add_argument("--project-id", default="")
        parser.add_argument("--all", action="store_true", default=False)

    def handle(self, *args, **options):
        if options["project_id"]:
            projects = ResearchProject.objects.filter(pk=options["project_id"])
        elif options["all"]:
            projects = ResearchProject.objects.all()
        else:
            self.stderr.write("Provide --project-id <uuid> or --all.")
            return
        for project in projects:
            counts = sync_project_graph(project)
            self.stdout.write(
                f"{project.id}: {counts['entities']} entities, {counts['relations']} relations"
            )