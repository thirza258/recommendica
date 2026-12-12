"""Seed a small publication-venue catalogue.

Fields are deliberately conservative: any value that could not be verified is
left null, the source is recorded, and ``last_verified_at`` stays null so the
UI warns the researcher to confirm requirements on the official site.
"""

from django.core.management.base import BaseCommand

from research_platform.models import PublicationVenue

VENUES = [
    {
        "name": "Nature",
        "venue_type": "journal",
        "publisher": "Springer Nature",
        "official_url": "https://www.nature.com/nature",
        "scope": "Multidisciplinary natural science research.",
        "article_types": ["research article", "review", "comment"],
        "open_access": None,
        "indexing": [],
    },
    {
        "name": "PLOS ONE",
        "venue_type": "journal",
        "publisher": "Public Library of Science",
        "official_url": "https://journals.plos.org/plosone/",
        "scope": "Multidisciplinary research evaluated on methodological rigour.",
        "article_types": ["research article", "registered report"],
        "open_access": True,
        "indexing": [],
    },
    {
        "name": "arXiv",
        "venue_type": "preprint_server",
        "publisher": "Cornell University",
        "official_url": "https://arxiv.org",
        "scope": "Preprint archive for physics, mathematics, computer science and related fields.",
        "article_types": ["preprint"],
        "open_access": True,
        "indexing": [],
    },
    {
        "name": "The Lancet",
        "venue_type": "journal",
        "publisher": "Elsevier",
        "official_url": "https://www.thelancet.com",
        "scope": "Clinical medicine and global health research.",
        "article_types": ["research article", "review", "correspondence"],
        "open_access": None,
        "indexing": [],
    },
    {
        "name": "NeurIPS",
        "venue_type": "conference",
        "publisher": "Neural Information Processing Systems Foundation",
        "official_url": "https://neurips.cc",
        "scope": "Machine learning, computational neuroscience and artificial intelligence.",
        "article_types": ["conference paper", "workshop paper"],
        "open_access": True,
        "indexing": [],
    },
    {
        "name": "ACM CHI",
        "venue_type": "conference",
        "publisher": "ACM",
        "official_url": "https://chi.acm.org",
        "scope": "Human-computer interaction research and practice.",
        "article_types": ["conference paper", "case study"],
        "open_access": None,
        "indexing": [],
    },
    {
        "name": "IEEE Transactions on Software Engineering",
        "venue_type": "journal",
        "publisher": "IEEE",
        "official_url": "https://www.computer.org/csdl/journal/ts",
        "scope": "Software engineering theory, methods and empirical studies.",
        "article_types": ["research article"],
        "open_access": None,
        "indexing": [],
    },
    {
        "name": "Journal of Documentation",
        "venue_type": "journal",
        "publisher": "Emerald Publishing",
        "official_url": "https://www.emerald.com/insight/publication/issn/0022-0418",
        "scope": "Information science, documentation and scholarly communication.",
        "article_types": ["research article", "review"],
        "open_access": None,
        "indexing": [],
    },
]


class Command(BaseCommand):
    help = "Create or update the conservative seed venue catalogue."

    def handle(self, *args, **options):
        created = updated = 0
        for entry in VENUES:
            venue, was_created = PublicationVenue.objects.update_or_create(
                name=entry["name"],
                venue_type=entry["venue_type"],
                defaults={
                    "publisher": entry["publisher"],
                    "official_url": entry["official_url"],
                    "scope": entry["scope"],
                    "article_types": entry["article_types"],
                    "open_access": entry["open_access"],
                    "indexing": entry["indexing"],
                    "source": "Seed metadata; confirm on the official venue site.",
                    "last_verified_at": None,
                },
            )
            created += int(was_created)
            updated += int(not was_created)
        self.stdout.write(
            self.style.SUCCESS(
                f"Venues: {created} created, {updated} updated. "
                "No verification timestamp is set; treat all fields as unverified."
            )
        )