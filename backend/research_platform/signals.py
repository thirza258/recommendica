"""Deletion hooks for private files.

Deleting a project, account or dataset version cascades database rows; these
handlers also remove the corresponding private storage objects so deleted
research data does not linger on disk.
"""

import logging
from pathlib import Path

from django.conf import settings
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import DatasetVersion, ResearchDocument

logger = logging.getLogger(__name__)


@receiver(post_delete, sender=ResearchDocument)
def delete_document_file(sender, instance, **kwargs):
    try:
        if instance.file:
            instance.file.delete(save=False)
    except Exception:  # pragma: no cover - storage failures must not break deletes
        logger.exception("Could not delete private document file %s", instance.pk)


@receiver(post_delete, sender=DatasetVersion)
def delete_dataset_file(sender, instance, **kwargs):
    key = instance.storage_key
    if not key:
        return
    try:
        path = Path(key)
        if not path.is_absolute():
            path = Path(settings.MEDIA_ROOT) / key
        resolved = path.resolve()
        root = Path(settings.MEDIA_ROOT).resolve()
        if root not in resolved.parents:
            logger.warning("Refusing to delete dataset file outside media root: %s", key)
            return
        resolved.unlink(missing_ok=True)
    except Exception:  # pragma: no cover
        logger.exception("Could not delete private dataset file %s", key)