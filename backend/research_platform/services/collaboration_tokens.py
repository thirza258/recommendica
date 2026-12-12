"""Token helpers for project invitations."""

import hashlib
import secrets


def hash_token(raw):
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def issue_project_invitation(invitation):
    """Rotate an invitation's token and return the raw value (emailed once)."""
    raw = secrets.token_urlsafe(32)
    invitation.token_hash = hash_token(raw)
    invitation.save(update_fields=["token_hash", "updated_at"])
    return raw