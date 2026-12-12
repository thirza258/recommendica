"""Scholarly metadata, library items, documents and annotations."""

from django.conf import settings
from django.db import models
from django.utils.text import slugify

from .core import TimestampedModel, UUIDModel


class Paper(UUIDModel):
    """Canonical scholarly record.

    Provider-specific payloads live on :class:`PaperSourceRecord`; this table is
    the single authoritative metadata store so the platform never maintains
    two competing paper records.
    """

    METADATA_UNRESOLVED = "unresolved"
    METADATA_PARTIAL = "partial"
    METADATA_VERIFIED = "verified"
    METADATA_CHOICES = [
        (METADATA_UNRESOLVED, "Unresolved"),
        (METADATA_PARTIAL, "Partially resolved"),
        (METADATA_VERIFIED, "Verified against a provider"),
    ]

    canonical_title = models.CharField(max_length=500)
    normalized_title = models.CharField(max_length=500, blank=True, db_index=True)
    abstract = models.TextField(blank=True)
    publication_year = models.PositiveSmallIntegerField(null=True, blank=True)
    publication_type = models.CharField(max_length=60, blank=True)
    journal = models.CharField(max_length=300, blank=True)
    venue = models.CharField(max_length=300, blank=True)
    language = models.CharField(max_length=16, blank=True)
    doi = models.CharField(max_length=200, blank=True, db_index=True)
    arxiv_id = models.CharField(max_length=60, blank=True, db_index=True)
    open_access = models.BooleanField(null=True, blank=True)
    citation_count = models.PositiveIntegerField(null=True, blank=True)
    license = models.CharField(max_length=200, blank=True)
    metadata_status = models.CharField(
        max_length=16, choices=METADATA_CHOICES, default=METADATA_PARTIAL
    )
    keywords = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-publication_year", "canonical_title"]
        indexes = [
            models.Index(fields=["normalized_title"]),
            models.Index(fields=["doi"]),
            models.Index(fields=["arxiv_id"]),
            models.Index(fields=["publication_year"]),
        ]

    def save(self, *args, **kwargs):
        if not self.normalized_title:
            self.normalized_title = normalize_title(self.canonical_title)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.canonical_title


def normalize_title(title: str) -> str:
    """Case/punctuation-insensitive key used for deduplication."""
    import re
    import unicodedata

    value = unicodedata.normalize("NFKD", (title or "").lower())
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


class PaperIdentifier(UUIDModel):
    TYPE_DOI = "doi"
    TYPE_ARXIV = "arxiv"
    TYPE_PMID = "pmid"
    TYPE_OPENALEX = "openalex"
    TYPE_SEMANTIC_SCHOLAR = "semantic_scholar"
    TYPE_CROSSREF = "crossref"
    TYPE_CORE = "core"
    TYPE_DOAJ = "doaj"
    TYPE_ISBN = "isbn"
    TYPE_CHOICES = [
        (TYPE_DOI, "DOI"),
        (TYPE_ARXIV, "arXiv"),
        (TYPE_PMID, "PubMed"),
        (TYPE_OPENALEX, "OpenAlex"),
        (TYPE_SEMANTIC_SCHOLAR, "Semantic Scholar"),
        (TYPE_CROSSREF, "Crossref"),
        (TYPE_CORE, "CORE"),
        (TYPE_DOAJ, "DOAJ"),
        (TYPE_ISBN, "ISBN"),
    ]

    paper = models.ForeignKey(Paper, on_delete=models.CASCADE, related_name="identifiers")
    identifier_type = models.CharField(max_length=24, choices=TYPE_CHOICES)
    identifier_value = models.CharField(max_length=300)
    provider = models.CharField(max_length=60, blank=True)
    is_primary = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["identifier_type", "identifier_value"],
                name="unique_scholarly_identifier",
            )
        ]
        indexes = [models.Index(fields=["paper", "identifier_type"])]

    def __str__(self):
        return f"{self.identifier_type}:{self.identifier_value}"


class Author(UUIDModel):
    canonical_name = models.CharField(max_length=300, db_index=True)
    orcid_id = models.CharField(max_length=32, blank=True, db_index=True)
    external_identifiers = models.JSONField(default=dict, blank=True)
    affiliation = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["canonical_name"]

    def __str__(self):
        return self.canonical_name


class PaperAuthor(TimestampedModel):
    paper = models.ForeignKey(Paper, on_delete=models.CASCADE, related_name="authorships")
    author = models.ForeignKey(Author, on_delete=models.CASCADE, related_name="authorships")
    author_order = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["author_order"]
        constraints = [
            models.UniqueConstraint(fields=["paper", "author"], name="unique_paper_author")
        ]


class PaperVersion(UUIDModel):
    VERSION_PREPRINT = "preprint"
    VERSION_ACCEPTED = "accepted"
    VERSION_PUBLISHED = "published"
    VERSION_CORRECTED = "corrected"
    VERSION_SUPPLEMENT = "supplementary"
    VERSION_CHOICES = [
        (VERSION_PREPRINT, "Preprint"),
        (VERSION_ACCEPTED, "Accepted manuscript"),
        (VERSION_PUBLISHED, "Published version"),
        (VERSION_CORRECTED, "Corrected version"),
        (VERSION_SUPPLEMENT, "Supplementary material"),
    ]

    paper = models.ForeignKey(Paper, on_delete=models.CASCADE, related_name="versions")
    version_type = models.CharField(max_length=24, choices=VERSION_CHOICES, default=VERSION_PREPRINT)
    publication_status = models.CharField(max_length=40, blank=True)
    published_at = models.DateField(null=True, blank=True)
    source_url = models.URLField(max_length=1000, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-published_at", "-created_at"]


class PaperSourceRecord(UUIDModel):
    """Raw provider record preserving provenance for every paper."""

    paper = models.ForeignKey(Paper, on_delete=models.CASCADE, related_name="source_records")
    provider = models.CharField(max_length=60)
    provider_record_id = models.CharField(max_length=300)
    source_url = models.URLField(max_length=1000, blank=True)
    retrieved_at = models.DateTimeField()
    licence = models.CharField(max_length=200, blank=True)
    raw_metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "provider_record_id"], name="unique_provider_record"
            )
        ]
        indexes = [models.Index(fields=["paper", "provider"])]


class Collection(UUIDModel):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="collections"
    )
    project = models.ForeignKey(
        "research_platform.ResearchProject", null=True, blank=True,
        on_delete=models.CASCADE, related_name="collections",
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    slug = models.SlugField(max_length=140, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "project", "name"], name="unique_collection_name"
            )
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:120] or "collection"
        super().save(*args, **kwargs)


class ResearchDocument(UUIDModel):
    """An uploaded file attached to a paper version and a project."""

    STATUS_UPLOADED = "uploaded"
    STATUS_QUEUED = "queued"
    STATUS_EXTRACTING = "extracting"
    STATUS_METADATA_REVIEW = "metadata_review"
    STATUS_EMBEDDING = "embedding"
    STATUS_INDEXED = "indexed"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_UPLOADED, "Uploaded"),
        (STATUS_QUEUED, "Queued"),
        (STATUS_EXTRACTING, "Extracting"),
        (STATUS_METADATA_REVIEW, "Metadata review"),
        (STATUS_EMBEDDING, "Embedding"),
        (STATUS_INDEXED, "Indexed"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    paper = models.ForeignKey(
        Paper, null=True, blank=True, on_delete=models.SET_NULL, related_name="documents"
    )
    version = models.ForeignKey(
        PaperVersion, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="documents",
    )
    project = models.ForeignKey(
        "research_platform.ResearchProject", null=True, blank=True,
        on_delete=models.CASCADE, related_name="documents",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
        related_name="uploaded_documents",
    )
    file = models.FileField(upload_to="private/documents/%Y/%m/", max_length=500)
    original_filename = models.CharField(max_length=300, blank=True)
    storage_key = models.CharField(max_length=500, blank=True)
    file_hash = models.CharField(max_length=64, db_index=True)
    mime_type = models.CharField(max_length=120, blank=True)
    file_size = models.PositiveBigIntegerField(default=0)
    page_count = models.PositiveIntegerField(null=True, blank=True)
    processing_status = models.CharField(
        max_length=24, choices=STATUS_CHOICES, default=STATUS_UPLOADED, db_index=True
    )
    processing_error = models.TextField(blank=True)
    structure = models.JSONField(default=dict, blank=True)
    metadata_status = models.CharField(max_length=24, default="unresolved")
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["project", "processing_status"])]

    def __str__(self):
        return self.original_filename or str(self.id)


class DocumentPage(UUIDModel):
    document = models.ForeignKey(
        ResearchDocument, on_delete=models.CASCADE, related_name="pages"
    )
    page_number = models.PositiveIntegerField()
    text = models.TextField(blank=True)
    char_offset = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["page_number"]
        constraints = [
            models.UniqueConstraint(fields=["document", "page_number"], name="unique_document_page")
        ]


class DocumentPassage(UUIDModel):
    """A citable passage with page and character offsets.

    Passage-level provenance is what lets every generated claim point at the
    exact supporting excerpt instead of a whole document.
    """

    document = models.ForeignKey(
        ResearchDocument, on_delete=models.CASCADE, related_name="passages"
    )
    page = models.ForeignKey(
        DocumentPage, null=True, blank=True, on_delete=models.SET_NULL, related_name="passages"
    )
    page_number = models.PositiveIntegerField(null=True, blank=True)
    section = models.CharField(max_length=200, blank=True)
    text = models.TextField()
    char_start = models.PositiveIntegerField()
    char_end = models.PositiveIntegerField()
    embedding_model = models.CharField(max_length=120, blank=True)
    embedding_dimensions = models.PositiveIntegerField(null=True, blank=True)
    index_version = models.CharField(max_length=40, blank=True)
    embedding = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ["char_start"]
        constraints = [
            models.UniqueConstraint(
                fields=["document", "char_start", "char_end"], name="unique_document_passage"
            )
        ]
        indexes = [models.Index(fields=["document", "page_number"])]


class LibraryItem(UUIDModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="library_items"
    )
    project = models.ForeignKey(
        "research_platform.ResearchProject", null=True, blank=True,
        on_delete=models.CASCADE, related_name="library_items",
    )
    paper = models.ForeignKey(Paper, on_delete=models.CASCADE, related_name="library_items")
    document = models.ForeignKey(
        ResearchDocument, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="library_items",
    )
    collection = models.ForeignKey(
        Collection, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="items",
    )
    added_at = models.DateTimeField(auto_now_add=True)
    reading_progress = models.FloatField(default=0.0)
    last_opened_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-added_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "project", "paper"], name="unique_library_paper"
            )
        ]
        indexes = [models.Index(fields=["user", "project"])]


class Annotation(UUIDModel):
    TYPE_HIGHLIGHT = "highlight"
    TYPE_NOTE = "note"
    TYPE_COMMENT = "comment"
    TYPE_BOOKMARK = "bookmark"
    TYPE_CHOICES = [
        (TYPE_HIGHLIGHT, "Highlight"),
        (TYPE_NOTE, "Note"),
        (TYPE_COMMENT, "Comment"),
        (TYPE_BOOKMARK, "Bookmark"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="annotations"
    )
    document = models.ForeignKey(
        ResearchDocument, on_delete=models.CASCADE, related_name="annotations"
    )
    version = models.ForeignKey(
        PaperVersion, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="annotations",
    )
    page_number = models.PositiveIntegerField(null=True, blank=True)
    selected_text = models.TextField(blank=True)
    position_data = models.JSONField(default=dict, blank=True)
    annotation_type = models.CharField(max_length=16, choices=TYPE_CHOICES, default=TYPE_HIGHLIGHT)
    color = models.CharField(max_length=20, blank=True)
    content = models.TextField(blank=True)
    category = models.CharField(max_length=80, blank=True)
    tags = models.JSONField(default=list, blank=True)
    linked_question = models.ForeignKey(
        "research_platform.ResearchQuestion", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="annotations",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["document", "user"])]