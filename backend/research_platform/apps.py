from django.apps import AppConfig


class ResearchPlatformConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "research_platform"
    verbose_name = "Recommendica Research Platform"

    def ready(self):
        # Register private-file cleanup hooks.
        from . import signals  # noqa: F401