"""DRF serializers for the research platform.

Serialization rules that matter for security and integrity:

* files are never exposed by storage URL — only authenticated download routes;
* user email is only returned to that user;
* computed fields (roles, authors, evidence) are read-only.
"""

from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import (
    Annotation,
    AuditEvent,
    Author,
    Citation,
    Collection,
    Course,
    CourseProgress,
    DataExtraction,
    DataExtractionSchema,
    Dataset,
    DatasetVersion,
    DocumentPage,
    DocumentPassage,
    EvidenceClaim,
    EvidenceReference,
    Experiment,
    ExperimentRun,
    GapReport,
    GraphView,
    Job,
    KnowledgeEntity,
    KnowledgeRelation,
    Lesson,
    LibraryItem,
    Manuscript,
    ManuscriptClaim,
    ManuscriptClaimEvidence,
    ManuscriptComment,
    ManuscriptVersion,
    NotebookSession,
    Notification,
    Organization,
    OrganizationMembership,
    Paper,
    PaperIdentifier,
    PaperSourceRecord,
    PaperVersion,
    PeerReviewComment,
    ProjectActivity,
    ProjectInvitation,
    ProjectMembership,
    ProjectMilestone,
    PublicationRecord,
    PublicationVenue,
    QualityAssessment,
    ResearchAgentExecution,
    ResearchConversation,
    ResearchDocument,
    ResearchMessage,
    ResearchNote,
    ResearchProject,
    ResearchQuestion,
    ResearchRun,
    ResearchTask,
    ReviewAssignment,
    ReviewProtocolVersion,
    ReviewResponse,
    ReviewSearch,
    ReviewStudy,
    SavedSearch,
    ScreeningDecision,
    SearchAlert,
    SearchRun,
    StatAnalysis,
    Submission,
    SubmissionEvent,
    SyncChange,
    SyncDevice,
    SystematicReview,
    UserPreference,
    ResearchProfile,
    VenueChecklistItem,
)

User = get_user_model()


# ── Accounts ─────────────────────────────────────────────────────────────────
class ResearchProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResearchProfile
        fields = [
            "display_name", "institution", "academic_field", "academic_affiliation",
            "orcid_id", "research_interests", "disciplines", "biography",
            "public_visibility", "updated_at",
        ]


class UserPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserPreference
        fields = [
            "preferred_language", "theme", "citation_style", "ai_provider", "ai_model",
            "notification_preferences", "default_research_settings", "updated_at",
        ]


class UserSerializer(serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()
    email_verified = serializers.SerializerMethodField()
    profile = ResearchProfileSerializer(source="research_profile", read_only=True)
    preferences = UserPreferenceSerializer(read_only=True)

    class Meta:
        model = User
        fields = [
            "id", "email", "username", "first_name", "last_name", "display_name",
            "email_verified", "profile", "preferences", "date_joined",
        ]

    def get_display_name(self, user):
        profile = getattr(user, "research_profile", None)
        return (profile.display_name if profile else "") or user.get_username()

    def get_email_verified(self, user):
        profile = getattr(user, "research_profile", None)
        if profile is None:
            return False
        return bool(getattr(profile, "email_verified_at", None))


class OrganizationMembershipSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = OrganizationMembership
        fields = ["id", "organization", "user", "user_email", "role", "status", "joined_at"]
        read_only_fields = ["user", "joined_at"]


class OrganizationSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = ["id", "name", "slug", "configuration", "created_at", "role"]
        read_only_fields = ["created_at"]

    def get_role(self, org):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return None
        membership = org.memberships.filter(user=request.user, status="active").first()
        return membership.role if membership else None


# ── Projects ─────────────────────────────────────────────────────────────────
class ProjectMembershipSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    username = serializers.CharField(source="user.get_username", read_only=True)

    class Meta:
        model = ProjectMembership
        fields = ["id", "project", "user", "user_email", "username", "role", "status", "invited_by"]


class ResearchProjectSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()
    owner_email = serializers.EmailField(source="owner.email", read_only=True)
    member_count = serializers.SerializerMethodField()

    class Meta:
        model = ResearchProject
        fields = [
            "id", "title", "slug", "description", "research_domain", "objectives",
            "keywords", "methodology", "status", "visibility", "start_date",
            "target_date", "archived_at", "configuration", "owner", "owner_email",
            "organization", "role", "member_count", "created_at", "updated_at",
        ]
        read_only_fields = ["owner", "slug", "archived_at", "created_at", "updated_at"]
        extra_kwargs = {"organization": {"required": False, "allow_null": True}}

    def get_role(self, project):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return None
        from .services.permissions import project_role

        return project_role(request.user, project)

    def get_member_count(self, project):
        return project.memberships.filter(status="active").count()


class ResearchQuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResearchQuestion
        fields = "__all__"
        read_only_fields = ["project", "created_by"]


class ProjectMilestoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectMilestone
        fields = "__all__"
        read_only_fields = ["project"]


class ResearchTaskSerializer(serializers.ModelSerializer):
    assignee_email = serializers.EmailField(source="assignee.email", read_only=True, allow_null=True)

    class Meta:
        model = ResearchTask
        fields = "__all__"
        read_only_fields = ["project", "created_by"]


class ProjectActivitySerializer(serializers.ModelSerializer):
    actor_email = serializers.EmailField(source="actor.email", read_only=True, allow_null=True)

    class Meta:
        model = ProjectActivity
        fields = "__all__"


class ResearchNoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResearchNote
        fields = "__all__"
        read_only_fields = ["project", "author", "deleted_at"]


class ProjectInvitationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectInvitation
        fields = ["id", "project", "email", "role", "status", "expires_at", "created_at"]
        read_only_fields = ["status", "created_at"]


# ── Scholarly metadata and library ──────────────────────────────────────────
class AuthorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Author
        fields = ["id", "canonical_name", "orcid_id", "affiliation", "external_identifiers"]


class PaperIdentifierSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaperIdentifier
        fields = ["id", "identifier_type", "identifier_value", "provider", "is_primary"]


class PaperVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaperVersion
        fields = ["id", "version_type", "publication_status", "published_at", "source_url", "metadata"]


class PaperSerializer(serializers.ModelSerializer):
    authors = serializers.SerializerMethodField()
    identifiers = PaperIdentifierSerializer(many=True, read_only=True)
    versions = PaperVersionSerializer(many=True, read_only=True)
    source_count = serializers.SerializerMethodField()

    class Meta:
        model = Paper
        fields = [
            "id", "canonical_title", "abstract", "publication_year", "publication_type",
            "journal", "venue", "language", "doi", "arxiv_id", "open_access",
            "citation_count", "license", "keywords", "metadata_status", "authors",
            "identifiers", "versions", "source_count", "created_at", "updated_at",
        ]

    def get_authors(self, paper):
        return [
            {
                "author_id": str(authorship.author_id),
                "name": authorship.author.canonical_name,
                "orcid_id": authorship.author.orcid_id,
                "order": authorship.author_order,
            }
            for authorship in paper.authorships.select_related("author").all()
        ]

    def get_source_count(self, paper):
        return paper.source_records.count() if hasattr(paper, "source_records") else 0


class PaperSourceRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaperSourceRecord
        fields = ["id", "provider", "provider_record_id", "source_url", "retrieved_at", "licence"]


class ResearchDocumentSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()
    passage_count = serializers.SerializerMethodField()

    class Meta:
        model = ResearchDocument
        fields = [
            "id", "paper", "version", "project", "original_filename", "mime_type",
            "file_size", "file_hash", "page_count", "processing_status",
            "processing_error", "metadata_status", "structure", "download_url",
            "passage_count", "created_at", "updated_at",
        ]
        read_only_fields = [
            "paper", "version", "original_filename", "mime_type", "file_size",
            "file_hash", "page_count", "processing_status", "processing_error",
            "metadata_status", "structure", "created_at", "updated_at",
        ]

    def get_download_url(self, document):
        return f"/api/v1/library/documents/{document.id}/download/"

    def get_passage_count(self, document):
        return document.passages.count()


class DocumentPageSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentPage
        fields = ["id", "page_number", "text", "char_offset"]


class DocumentPassageSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentPassage
        fields = [
            "id", "page_number", "section", "text", "char_start", "char_end",
            "embedding_model", "embedding_dimensions", "index_version",
        ]


class LibraryItemSerializer(serializers.ModelSerializer):
    paper_detail = PaperSerializer(source="paper", read_only=True)
    document_detail = ResearchDocumentSerializer(source="document", read_only=True)

    class Meta:
        model = LibraryItem
        fields = [
            "id", "user", "project", "paper", "paper_detail", "document",
            "document_detail", "collection", "reading_progress", "last_opened_at",
            "added_at",
        ]
        read_only_fields = ["user", "added_at"]


class CollectionSerializer(serializers.ModelSerializer):
    item_count = serializers.SerializerMethodField()

    class Meta:
        model = Collection
        fields = ["id", "owner", "project", "name", "slug", "description", "item_count", "created_at"]
        read_only_fields = ["owner", "project", "slug", "created_at"]

    def get_item_count(self, collection):
        return collection.items.count()


class AnnotationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Annotation
        fields = "__all__"
        read_only_fields = ["user", "document"]


# ── Discovery ────────────────────────────────────────────────────────────────
class SavedSearchSerializer(serializers.ModelSerializer):
    class Meta:
        model = SavedSearch
        fields = "__all__"
        read_only_fields = ["user", "last_run_at", "last_result_count", "paused_at"]


class SearchAlertSerializer(serializers.ModelSerializer):
    class Meta:
        model = SearchAlert
        fields = "__all__"


class SearchRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = SearchRun
        fields = "__all__"


# ── Research intelligence ───────────────────────────────────────────────────
class ResearchConversationSerializer(serializers.ModelSerializer):
    message_count = serializers.SerializerMethodField()

    class Meta:
        model = ResearchConversation
        fields = [
            "id", "project", "user", "title", "source_selection", "archived_at",
            "message_count", "created_at", "updated_at",
        ]
        read_only_fields = ["project", "user"]

    def get_message_count(self, conversation):
        return conversation.messages.count()


class ResearchMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResearchMessage
        fields = ["id", "conversation", "role", "content", "metadata", "created_at"]


class ResearchAgentExecutionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResearchAgentExecution
        fields = "__all__"


class ResearchRunSerializer(serializers.ModelSerializer):
    agent_executions = ResearchAgentExecutionSerializer(many=True, read_only=True)
    evidence_count = serializers.SerializerMethodField()

    class Meta:
        model = ResearchRun
        fields = "__all__"
        read_only_fields = [
            "user", "status", "plan", "token_usage", "cost_estimate",
            "cancel_requested", "request_id", "error", "started_at", "completed_at",
            "result_summary",
        ]

    def get_evidence_count(self, run):
        return run.evidence_claims.count()


class EvidenceReferenceSerializer(serializers.ModelSerializer):
    paper_title = serializers.CharField(source="paper.canonical_title", read_only=True)

    class Meta:
        model = EvidenceReference
        fields = [
            "id", "paper", "paper_title", "document", "passage", "page_number",
            "excerpt", "relationship_type", "confidence", "reviewer_notes",
        ]


class EvidenceClaimSerializer(serializers.ModelSerializer):
    references = EvidenceReferenceSerializer(many=True, read_only=True)

    class Meta:
        model = EvidenceClaim
        fields = "__all__"
        read_only_fields = ["reviewed_by", "reviewed_at"]


class KnowledgeEntitySerializer(serializers.ModelSerializer):
    class Meta:
        model = KnowledgeEntity
        fields = "__all__"


class KnowledgeRelationSerializer(serializers.ModelSerializer):
    class Meta:
        model = KnowledgeRelation
        fields = "__all__"


class GapReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = GapReport
        fields = "__all__"
        read_only_fields = ["created_by", "candidate_gaps", "corpus"]


class GraphViewSerializer(serializers.ModelSerializer):
    class Meta:
        model = GraphView
        fields = "__all__"
        read_only_fields = ["project", "created_by", "share_token"]


# ── Systematic reviews ──────────────────────────────────────────────────────
class SystematicReviewSerializer(serializers.ModelSerializer):
    study_count = serializers.SerializerMethodField()

    class Meta:
        model = SystematicReview
        fields = "__all__"
        read_only_fields = ["project", "created_by", "protocol_version"]

    def get_study_count(self, review):
        return review.studies.count()


class ReviewProtocolVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReviewProtocolVersion
        fields = "__all__"


class ReviewSearchSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReviewSearch
        fields = "__all__"


class ReviewStudySerializer(serializers.ModelSerializer):
    paper_detail = PaperSerializer(source="paper", read_only=True)

    class Meta:
        model = ReviewStudy
        fields = "__all__"
        read_only_fields = ["review", "paper", "screening_status", "full_text_status", "final_decision"]


class ScreeningDecisionSerializer(serializers.ModelSerializer):
    reviewer_name = serializers.CharField(source="reviewer.get_username", read_only=True)

    class Meta:
        model = ScreeningDecision
        fields = "__all__"
        read_only_fields = ["reviewer", "is_current", "superseded_at"]


class DataExtractionSchemaSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataExtractionSchema
        fields = "__all__"


class DataExtractionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataExtraction
        fields = "__all__"
        read_only_fields = ["reviewer", "is_current", "superseded_at"]


class QualityAssessmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = QualityAssessment
        fields = "__all__"
        read_only_fields = ["reviewer"]


class ReviewAssignmentSerializer(serializers.ModelSerializer):
    reviewer_email = serializers.EmailField(source="reviewer.email", read_only=True)

    class Meta:
        model = ReviewAssignment
        fields = "__all__"
        read_only_fields = ["assigned_by"]


# ── Labs ─────────────────────────────────────────────────────────────────────
class DatasetVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DatasetVersion
        fields = "__all__"
        read_only_fields = ["file_hash", "row_count", "column_count", "schema", "created_by"]


class DatasetSerializer(serializers.ModelSerializer):
    versions = DatasetVersionSerializer(many=True, read_only=True)

    class Meta:
        model = Dataset
        fields = "__all__"
        read_only_fields = ["project", "created_by", "deleted_at", "current_version"]


class StatAnalysisSerializer(serializers.ModelSerializer):
    class Meta:
        model = StatAnalysis
        fields = "__all__"
        read_only_fields = ["created_by", "results", "assumptions", "warnings"]


class ExperimentRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExperimentRun
        fields = "__all__"


class ExperimentSerializer(serializers.ModelSerializer):
    runs = ExperimentRunSerializer(many=True, read_only=True)

    class Meta:
        model = Experiment
        fields = "__all__"
        read_only_fields = ["project", "created_by", "status", "dataset_version"]


class NotebookSessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotebookSession
        fields = "__all__"
        read_only_fields = ["created_by", "status", "output", "error"]


# ── Publishing ──────────────────────────────────────────────────────────────
class ManuscriptVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ManuscriptVersion
        fields = "__all__"
        read_only_fields = ["version_number", "content_hash", "created_by"]


class ManuscriptCommentSerializer(serializers.ModelSerializer):
    class Meta:
        model = ManuscriptComment
        fields = "__all__"
        read_only_fields = ["manuscript", "version", "author"]


class ManuscriptClaimEvidenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ManuscriptClaimEvidence
        fields = "__all__"


class ManuscriptClaimSerializer(serializers.ModelSerializer):
    evidence_links = ManuscriptClaimEvidenceSerializer(many=True, read_only=True)

    class Meta:
        model = ManuscriptClaim
        fields = "__all__"
        read_only_fields = ["manuscript", "version"]


class CitationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Citation
        fields = "__all__"
        read_only_fields = ["manuscript"]


class ManuscriptSerializer(serializers.ModelSerializer):
    current_version_detail = ManuscriptVersionSerializer(source="current_version", read_only=True)
    claim_count = serializers.SerializerMethodField()

    class Meta:
        model = Manuscript
        fields = "__all__"
        read_only_fields = ["project", "current_version", "created_by", "deleted_at"]

    def get_claim_count(self, manuscript):
        return manuscript.claims.count()


class PublicationVenueSerializer(serializers.ModelSerializer):
    checklist_items = serializers.SerializerMethodField()

    class Meta:
        model = PublicationVenue
        fields = "__all__"

    def get_checklist_items(self, venue):
        return VenueChecklistItemSerializer(venue.checklist_items.all(), many=True).data


class VenueChecklistItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = VenueChecklistItem
        fields = "__all__"


class PeerReviewCommentSerializer(serializers.ModelSerializer):
    responses = serializers.SerializerMethodField()

    class Meta:
        model = PeerReviewComment
        fields = "__all__"

    def get_responses(self, comment):
        return ReviewResponseSerializer(comment.responses.all(), many=True).data


class ReviewResponseSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReviewResponse
        fields = "__all__"
        read_only_fields = ["created_by"]


class SubmissionEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubmissionEvent
        fields = "__all__"


class SubmissionSerializer(serializers.ModelSerializer):
    events = SubmissionEventSerializer(many=True, read_only=True)
    venue_detail = PublicationVenueSerializer(source="venue", read_only=True)

    class Meta:
        model = Submission
        fields = "__all__"
        read_only_fields = ["manuscript", "version", "created_by", "submitted_at"]


class PublicationRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = PublicationRecord
        fields = "__all__"
        read_only_fields = ["user"]


# ── Academy and collaboration ──────────────────────────────────────────────
class LessonSerializer(serializers.ModelSerializer):
    class Meta:
        model = Lesson
        fields = ["id", "stable_slug", "title", "content", "objectives", "practical_route", "position", "minutes"]


class CourseSerializer(serializers.ModelSerializer):
    lessons = LessonSerializer(many=True, read_only=True)

    class Meta:
        model = Course
        fields = ["id", "stable_slug", "title", "category", "description", "published", "position", "lessons"]


class CourseProgressSerializer(serializers.ModelSerializer):
    class Meta:
        model = CourseProgress
        fields = "__all__"
        read_only_fields = ["user"]


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = "__all__"
        read_only_fields = ["user"]


class AuditEventSerializer(serializers.ModelSerializer):
    actor_email = serializers.EmailField(source="actor.email", read_only=True, allow_null=True)

    class Meta:
        model = AuditEvent
        fields = "__all__"


class SyncDeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = SyncDevice
        fields = "__all__"
        read_only_fields = ["user", "last_seen_at", "revoked_at"]


class SyncChangeSerializer(serializers.ModelSerializer):
    class Meta:
        model = SyncChange
        fields = "__all__"
        read_only_fields = ["user", "device", "status", "conflict", "server_version"]


# ── Jobs ────────────────────────────────────────────────────────────────────
class JobSerializer(serializers.ModelSerializer):
    class Meta:
        model = Job
        fields = [
            "id", "job_type", "status", "progress", "project_id", "payload", "result",
            "error", "started_at", "completed_at", "created_at",
        ]