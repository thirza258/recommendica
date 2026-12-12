"""Identity, research profiles, preferences and organisations."""

from django.conf import settings
from django.db import models

from .core import TimestampedModel, UUIDModel


class ResearchProfile(TimestampedModel):
    """Public-facing research identity attached to a Django user.

    ORCID is an identifier, not proof of ownership of every record that cites
    it.  Imported publications are linked separately and never auto-verified.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="research_profile"
    )
    display_name = models.CharField(max_length=160, blank=True)
    institution = models.CharField(max_length=200, blank=True)
    academic_field = models.CharField(max_length=160, blank=True)
    academic_affiliation = models.CharField(max_length=200, blank=True)
    orcid_id = models.CharField(max_length=32, blank=True, db_index=True)
    research_interests = models.JSONField(default=list, blank=True)
    disciplines = models.JSONField(default=list, blank=True)
    biography = models.TextField(blank=True)
    public_visibility = models.BooleanField(default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.display_name or self.user.get_username()


class UserPreference(TimestampedModel):
    THEME_SYSTEM = "system"
    THEME_LIGHT = "light"
    THEME_DARK = "dark"
    THEME_CHOICES = [(THEME_SYSTEM, "System"), (THEME_LIGHT, "Light"), (THEME_DARK, "Dark")]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="preferences"
    )
    preferred_language = models.CharField(max_length=16, default="en")
    theme = models.CharField(max_length=8, choices=THEME_CHOICES, default=THEME_SYSTEM)
    citation_style = models.CharField(max_length=40, default="apa")
    ai_provider = models.CharField(max_length=40, blank=True)
    ai_model = models.CharField(max_length=120, blank=True)
    notification_preferences = models.JSONField(default=dict, blank=True)
    default_research_settings = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return f"Preferences for {self.user}"


class VerificationToken(TimestampedModel):
    """Base for single-use, hashed, expiring tokens.

    Only the SHA-256 digest is stored; the raw token is emailed once and can
    never be recovered from the database.
    """

    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True

    @property
    def is_used(self):
        return self.used_at is not None


class EmailVerificationToken(VerificationToken):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="email_verification_tokens"
    )


class PasswordResetToken(VerificationToken):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="password_reset_tokens"
    )


class ApiToken(TimestampedModel):
    """Persistent API token for desktop and long-lived clients.

    DRF's authtoken provides the API itself; this record adds a human label,
    revocation and last-use information.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="platform_api_tokens"
    )
    name = models.CharField(max_length=120, default="API token")
    token_hash = models.CharField(max_length=64, unique=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class Organization(UUIDModel):
    ROLE_ADMIN = "admin"
    ROLE_MEMBER = "member"
    ROLE_CHOICES = [(ROLE_ADMIN, "Administrator"), (ROLE_MEMBER, "Member")]

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=120, unique=True)
    configuration = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
        related_name="created_organizations",
    )

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class OrganizationMembership(TimestampedModel):
    STATUS_ACTIVE = "active"
    STATUS_INVITED = "invited"
    STATUS_SUSPENDED = "suspended"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_INVITED, "Invited"),
        (STATUS_SUSPENDED, "Suspended"),
    ]

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="memberships"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="organization_memberships"
    )
    role = models.CharField(max_length=16, choices=Organization.ROLE_CHOICES, default=Organization.ROLE_MEMBER)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    joined_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["organization", "user"], name="unique_org_membership")
        ]

    def __str__(self):
        return f"{self.user} in {self.organization} ({self.role})"