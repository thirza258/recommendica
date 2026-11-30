"""The document engine: the canonical model and its converters (no Qt)."""

from .model import Diagnostic, Document, assign_ids, statistics

__all__ = ["Diagnostic", "Document", "assign_ids", "statistics"]
