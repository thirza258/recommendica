"""Writing Studio, citation management, publishing and peer review."""

from __future__ import annotations

from django.conf import settings
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from ..models import (
    Citation,
    Manuscript,
    ManuscriptClaim,
    ManuscriptClaimEvidence,
    ManuscriptComment,
    ManuscriptVersion,
    PeerReviewComment,
    ProjectMembership,
    PublicationRecord,
    PublicationVenue,
    ResearchDocument,
    ReviewResponse,
    Submission,
    SubmissionEvent,
    VenueChecklistItem,
)
from ..serializers import (
    CitationSerializer,
    ManuscriptClaimEvidenceSerializer,
    ManuscriptClaimSerializer,
    ManuscriptCommentSerializer,
    ManuscriptSerializer,
    ManuscriptVersionSerializer,
    PeerReviewCommentSerializer,
    PublicationRecordSerializer,
    PublicationVenueSerializer,
    ReviewResponseSerializer,
    SubmissionSerializer,
    VenueChecklistItemSerializer,
)
from ..services import manuscripts as manuscript_service
from ..services import publication as publication_service
from ..services.evidence import rank_passages, support_for_claim
from ..services.permissions import audit, get_project_for_role, record_activity
from .common import AuthenticatedView, accessible_project_ids, error, paginated, serializer_error


def _manuscript_for(request, manuscript_id, minimum=ProjectMembership.ROLE_VIEWER):
    manuscript = Manuscript.objects.filter(
        pk=manuscript_id, deleted_at__isnull=True
    ).select_related("project").first()
    if manuscript is None:
        return None
    get_project_for_role(request.user, manuscript.project_id, minimum)
    return manuscript


def _venue_for(venue_id):
    return PublicationVenue.objects.filter(pk=venue_id).first()


class ManuscriptListCreateView(AuthenticatedView):
    def get(self, request):
        queryset = Manuscript.objects.filter(
            project_id__in=accessible_project_ids(request.user), deleted_at__isnull=True
        ).select_related("project").prefetch_related("versions")
        if request.query_params.get("project_id"):
            project = get_project_for_role(
                request.user, request.query_params["project_id"], ProjectMembership.ROLE_VIEWER
            )
            queryset = queryset.filter(project=project)
        if request.query_params.get("status"):
            queryset = queryset.filter(status=request.query_params["status"])
        return paginated(request, queryset, ManuscriptSerializer)

    def post(self, request):
        project_id = request.data.get("project_id")
        if not project_id:
            return error("project_id is required.")
        project = get_project_for_role(
            request.user, project_id, ProjectMembership.ROLE_EDITOR
        )
        serializer = ManuscriptSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        manuscript = serializer.save(project=project, created_by=request.user)
        version = ManuscriptVersion.objects.create(
            manuscript=manuscript,
            version_number=1,
            editor_content={"type": "doc", "content": []},
            plain_text="",
            content_hash=manuscript_service.content_hash({}, "", ""),
            created_by=request.user,
            checkpoint_name="Initial version",
        )
        manuscript.current_version = version
        manuscript.save(update_fields=["current_version", "updated_at"])
        record_activity(project, request.user, "manuscript.created", "manuscript", manuscript.id)
        return Response(ManuscriptSerializer(manuscript).data, status=status.HTTP_201_CREATED)


class ManuscriptDetailView(AuthenticatedView):
    def get(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        return Response(ManuscriptSerializer(manuscript).data)

    def patch(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id, ProjectMembership.ROLE_EDITOR)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        serializer = ManuscriptSerializer(manuscript, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error(serializer)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id, ProjectMembership.ROLE_EDITOR)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        manuscript.deleted_at = timezone.now()
        manuscript.save(update_fields=["deleted_at", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class ManuscriptVersionsView(AuthenticatedView):
    def get(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        return paginated(request, manuscript.versions.all(), ManuscriptVersionSerializer)

    def post(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id, ProjectMembership.ROLE_EDITOR)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        try:
            version, created = manuscript_service.save_version(
                manuscript,
                request.user,
                editor_content=request.data.get("editor_content"),
                latex_content=request.data.get("latex_content"),
                plain_text=request.data.get("plain_text"),
                base_version=request.data.get("base_version"),
                checkpoint_name=request.data.get("checkpoint_name", ""),
                title=request.data.get("title"),
                abstract=request.data.get("abstract"),
                keywords=request.data.get("keywords"),
                authors=request.data.get("authors"),
            )
        except manuscript_service.ManuscriptVersionConflict as exc:
            return Response(
                {
                    "error": "The manuscript changed since this edit started. Resolve the "
                    "conflict instead of overwriting newer work.",
                    "code": "version_conflict",
                    "current_version": exc.current_version,
                    "current_version_id": exc.current_version_id,
                    "server_version": ManuscriptVersionSerializer(
                        manuscript.versions.first()
                    ).data if manuscript.versions.exists() else None,
                },
                status=status.HTTP_409_CONFLICT,
            )
        if created:
            record_activity(manuscript.project, request.user, "manuscript.version_saved",
                            "manuscript", manuscript.id,
                            {"version": version.version_number})
        return Response(
            {
                "version": ManuscriptVersionSerializer(version).data,
                "created": created,
                "current_version": version.version_number,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class ManuscriptHistoryView(AuthenticatedView):
    def get(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "manuscript_id": str(manuscript.id),
                "current_version": manuscript.current_version.version_number
                if manuscript.current_version else 0,
                "versions": [
                    {
                        "id": str(version.id),
                        "version_number": version.version_number,
                        "checkpoint_name": version.checkpoint_name,
                        "created_by": version.created_by.get_username()
                        if version.created_by else None,
                        "created_at": version.created_at.isoformat(),
                        "word_count": len((version.plain_text or "").split()),
                    }
                    for version in manuscript.versions.all()
                ],
            }
        )

    def post(self, request, manuscript_id):
        """Restore a version by creating a new checkpoint from it."""
        manuscript = _manuscript_for(request, manuscript_id, ProjectMembership.ROLE_EDITOR)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        version = manuscript.versions.filter(pk=request.data.get("version_id")).first()
        if version is None:
            return error("Version not found.", status.HTTP_404_NOT_FOUND)
        restored, created = manuscript_service.save_version(
            manuscript,
            request.user,
            editor_content=version.editor_content,
            latex_content=version.latex_content,
            plain_text=version.plain_text,
            base_version=manuscript.current_version.version_number
            if manuscript.current_version else 0,
            checkpoint_name=f"Restored from version {version.version_number}",
        )
        record_activity(manuscript.project, request.user, "manuscript.version_restored",
                        "manuscript", manuscript.id,
                        {"from_version": version.version_number})
        return Response(
            {
                "version": ManuscriptVersionSerializer(restored).data,
                "created": created,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class ManuscriptEvidenceView(AuthenticatedView):
    """GET /manuscripts/{id}/evidence/ — all claims and their attached evidence."""

    def get(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        claims = manuscript.claims.prefetch_related("evidence_links").all()
        counts = {}
        for claim in claims:
            counts[claim.status] = counts.get(claim.status, 0) + 1
        return Response(
            {
                "manuscript_id": str(manuscript.id),
                "claims": ManuscriptClaimSerializer(claims, many=True).data,
                "counts": counts,
                "note": "Evidence labels are editorial checks, not scientific judgments.",
            }
        )


class ManuscriptValidateView(AuthenticatedView):
    def post(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        return Response(manuscript_service.validate_manuscript(manuscript))


class ManuscriptExportView(AuthenticatedView):
    def get(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        fmt = request.query_params.get("format", "pdf")
        try:
            data, content_type, extension = manuscript_service.export_manuscript(
                manuscript, fmt
            )
        except ValueError as exc:
            return error(str(exc))
        response = HttpResponse(data, content_type=content_type)
        filename = f"{manuscript.title[:80].replace(' ', '_')}.{extension}"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class ManuscriptClaimsView(AuthenticatedView):
    def get(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        return paginated(
            request, manuscript.claims.prefetch_related("evidence_links"),
            ManuscriptClaimSerializer,
        )

    def post(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id, ProjectMembership.ROLE_EDITOR)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        serializer = ManuscriptClaimSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        claim = serializer.save(manuscript=manuscript, version=manuscript.current_version)
        return Response(
            ManuscriptClaimSerializer(claim).data, status=status.HTTP_201_CREATED
        )


class ManuscriptClaimDetailView(AuthenticatedView):
    def _get(self, request, claim_id, minimum=ProjectMembership.ROLE_VIEWER):
        claim = ManuscriptClaim.objects.filter(pk=claim_id).select_related(
            "manuscript__project"
        ).first()
        if claim is None:
            return None
        get_project_for_role(request.user, claim.manuscript.project_id, minimum)
        return claim

    def patch(self, request, claim_id):
        claim = self._get(request, claim_id, ProjectMembership.ROLE_EDITOR)
        if claim is None:
            return error("Claim not found.", status.HTTP_404_NOT_FOUND)
        serializer = ManuscriptClaimSerializer(claim, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error(serializer)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, claim_id):
        claim = self._get(request, claim_id, ProjectMembership.ROLE_EDITOR)
        if claim is None:
            return error("Claim not found.", status.HTTP_404_NOT_FOUND)
        claim.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ManuscriptClaimEvidenceView(AuthenticatedView):
    def post(self, request, claim_id):
        claim = ManuscriptClaim.objects.filter(pk=claim_id).select_related(
            "manuscript__project"
        ).first()
        if claim is None:
            return error("Claim not found.", status.HTTP_404_NOT_FOUND)
        get_project_for_role(
            request.user, claim.manuscript.project_id, ProjectMembership.ROLE_EDITOR
        )
        paper_id = request.data.get("paper_id")
        document_id = request.data.get("document_id")
        if not paper_id and not document_id:
            return error("paper_id or document_id is required.")
        document = None
        if document_id:
            document = ResearchDocument.objects.filter(
                pk=document_id, project=claim.manuscript.project, deleted_at__isnull=True
            ).first()
            if document is None:
                return error("Document not found in this project.", status.HTTP_404_NOT_FOUND)
        link = ManuscriptClaimEvidence.objects.create(
            claim=claim,
            paper_id=paper_id or None,
            document=document,
            page_number=request.data.get("page_number"),
            excerpt=(request.data.get("excerpt") or "")[:5000],
            relationship_type=request.data.get("relationship_type", "supports"),
            verification_status=request.data.get("verification_status", "unverified"),
            notes=request.data.get("notes", ""),
        )
        # Recompute the claim status from its strongest attached relationship.
        relationships = list(claim.evidence_links.values_list("relationship_type", flat=True))
        if "contradicts" in relationships:
            claim.status = ManuscriptClaim.STATUS_CONTRADICTED
        elif "supports" in relationships:
            claim.status = ManuscriptClaim.STATUS_SUPPORTED
        elif "partially_supports" in relationships:
            claim.status = ManuscriptClaim.STATUS_PARTIALLY_SUPPORTED
        else:
            claim.status = ManuscriptClaim.STATUS_NOT_REVIEWED
        claim.save(update_fields=["status", "updated_at"])
        return Response(
            ManuscriptClaimEvidenceSerializer(link).data, status=status.HTTP_201_CREATED
        )


class ManuscriptClaimVerifyView(AuthenticatedView):
    def post(self, request, claim_id):
        claim = ManuscriptClaim.objects.filter(pk=claim_id).select_related(
            "manuscript__project"
        ).first()
        if claim is None:
            return error("Claim not found.", status.HTTP_404_NOT_FOUND)
        get_project_for_role(
            request.user, claim.manuscript.project_id, ProjectMembership.ROLE_EDITOR
        )
        passages = rank_passages(
            claim.manuscript.project, claim.claim_text, limit=30
        )
        support = support_for_claim(claim.claim_text, passages)
        if support is None:
            claim.status = ManuscriptClaim.STATUS_UNSUPPORTED
            claim.reviewer_notes = (
                "No passage in the project library had sufficient lexical overlap. "
                "This is an editorial check, not a scientific judgement."
            )
            claim.save(update_fields=["status", "reviewer_notes", "updated_at"])
            return Response(
                {
                    "status": claim.status,
                    "supported": False,
                    "note": claim.reviewer_notes,
                }
            )
        passage = support["passage"]
        ManuscriptClaimEvidence.objects.create(
            claim=claim,
            paper_id=passage.get("paper_id"),
            document_id=passage.get("document_id"),
            page_number=passage.get("page_number"),
            excerpt=support["excerpt"],
            relationship_type=support["relationship"],
            verification_status=support["status"],
            notes="Automatically matched passage; human verification still required.",
        )
        claim.status = {
            "supported": ManuscriptClaim.STATUS_SUPPORTED,
            "partially_supported": ManuscriptClaim.STATUS_PARTIALLY_SUPPORTED,
            "contradicted": ManuscriptClaim.STATUS_CONTRADICTED,
            "pending": ManuscriptClaim.STATUS_NOT_REVIEWED,
        }.get(support["status"], ManuscriptClaim.STATUS_NOT_REVIEWED)
        claim.save(update_fields=["status", "updated_at"])
        return Response(
            {
                "status": claim.status,
                "relationship": support["relationship"],
                "confidence": support["confidence"],
                "page_number": passage.get("page_number"),
                "paper_title": passage.get("paper_title"),
                "excerpt": support["excerpt"][:1200],
            }
        )


class ManuscriptCitationsView(AuthenticatedView):
    def get(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        return paginated(request, manuscript.citations.all(), CitationSerializer)

    def post(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id, ProjectMembership.ROLE_EDITOR)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        serializer = CitationSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        citation = serializer.save(manuscript=manuscript)
        return Response(CitationSerializer(citation).data, status=status.HTTP_201_CREATED)


class ManuscriptCitationDetailView(AuthenticatedView):
    def _get(self, request, citation_id, minimum=ProjectMembership.ROLE_VIEWER):
        citation = Citation.objects.filter(pk=citation_id).select_related(
            "manuscript__project"
        ).first()
        if citation is None:
            return None
        get_project_for_role(request.user, citation.manuscript.project_id, minimum)
        return citation

    def patch(self, request, citation_id):
        citation = self._get(request, citation_id, ProjectMembership.ROLE_EDITOR)
        if citation is None:
            return error("Citation not found.", status.HTTP_404_NOT_FOUND)
        serializer = CitationSerializer(citation, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error(serializer)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, citation_id):
        citation = self._get(request, citation_id, ProjectMembership.ROLE_EDITOR)
        if citation is None:
            return error("Citation not found.", status.HTTP_404_NOT_FOUND)
        citation.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ManuscriptCommentsView(AuthenticatedView):
    def get(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        return paginated(request, manuscript.comments.select_related("author"),
                         ManuscriptCommentSerializer)

    def post(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id, ProjectMembership.ROLE_VIEWER)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        serializer = ManuscriptCommentSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        comment = serializer.save(
            manuscript=manuscript, version=manuscript.current_version, author=request.user
        )
        return Response(
            ManuscriptCommentSerializer(comment).data, status=status.HTTP_201_CREATED
        )


# ── Venues and submissions ──────────────────────────────────────────────────
class VenueListCreateView(AuthenticatedView):
    def get(self, request):
        queryset = PublicationVenue.objects.all()
        if request.query_params.get("q"):
            term = request.query_params["q"]
            queryset = queryset.filter(
                Q(name__icontains=term) | Q(scope__icontains=term)
                | Q(publisher__icontains=term)
            )
        if request.query_params.get("venue_type"):
            queryset = queryset.filter(venue_type=request.query_params["venue_type"])
        if request.query_params.get("open_access") in {"0", "1"}:
            queryset = queryset.filter(
                open_access=request.query_params["open_access"] == "1"
            )
        if request.query_params.get("article_type"):
            queryset = queryset.filter(
                article_types__contains=[request.query_params["article_type"]]
            )
        return paginated(request, queryset, PublicationVenueSerializer)

    def post(self, request):
        if not request.user.is_staff:
            return error(
                "Venue metadata is curated by platform administrators so provenance "
                "and verification timestamps stay trustworthy.",
                status.HTTP_403_FORBIDDEN,
            )
        serializer = PublicationVenueSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        venue = serializer.save()
        return Response(PublicationVenueSerializer(venue).data, status=status.HTTP_201_CREATED)


class VenueDetailView(AuthenticatedView):
    def get(self, request, venue_id):
        venue = _venue_for(venue_id)
        if venue is None:
            return error("Venue not found.", status.HTTP_404_NOT_FOUND)
        return Response(PublicationVenueSerializer(venue).data)

    def patch(self, request, venue_id):
        if not request.user.is_staff:
            return error("Only platform administrators can edit venue metadata.",
                         status.HTTP_403_FORBIDDEN)
        venue = _venue_for(venue_id)
        if venue is None:
            return error("Venue not found.", status.HTTP_404_NOT_FOUND)
        serializer = PublicationVenueSerializer(venue, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error(serializer)
        venue = serializer.save()
        if request.data.get("verified"):
            venue.last_verified_at = timezone.now()
            venue.save(update_fields=["last_verified_at", "updated_at"])
        return Response(PublicationVenueSerializer(venue).data)


class VenueRecommendView(AuthenticatedView):
    def post(self, request):
        manuscript = _manuscript_for(request, request.data.get("manuscript_id"))
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "manuscript_id": str(manuscript.id),
                "recommendations": publication_service.recommend_venues(
                    manuscript,
                    limit=min(int(request.data.get("limit", 10)), 30),
                    open_access=request.data.get("open_access"),
                    article_type=request.data.get("article_type"),
                ),
                "note": "Venue match scores estimate topical relevance only. They do not "
                "predict acceptance or certify venue legitimacy.",
            }
        )


class SubmissionReadinessView(AuthenticatedView):
    def get(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        venue = None
        if request.query_params.get("venue_id"):
            venue = _venue_for(request.query_params["venue_id"])
            if venue is None:
                return error("Venue not found.", status.HTTP_404_NOT_FOUND)
        return Response(publication_service.submission_readiness(manuscript, venue))


class SubmissionListCreateView(AuthenticatedView):
    def get(self, request):
        queryset = Submission.objects.filter(
            manuscript__project_id__in=accessible_project_ids(request.user)
        ).select_related("manuscript", "venue", "manuscript__project")
        if request.query_params.get("manuscript_id"):
            manuscript = _manuscript_for(request, request.query_params["manuscript_id"])
            if manuscript is None:
                return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
            queryset = queryset.filter(manuscript=manuscript)
        return paginated(request, queryset, SubmissionSerializer)

    def post(self, request):
        manuscript = _manuscript_for(
            request, request.data.get("manuscript_id"), ProjectMembership.ROLE_EDITOR
        )
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        serializer = SubmissionSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        venue = None
        if request.data.get("venue_id"):
            venue = _venue_for(request.data["venue_id"])
        submission = serializer.save(
            manuscript=manuscript,
            venue=venue,
            version=manuscript.current_version,
            created_by=request.user,
        )
        SubmissionEvent.objects.create(
            submission=submission,
            from_status="",
            to_status=submission.status,
            note="Submission record created.",
            actor=request.user,
        )
        return Response(SubmissionSerializer(submission).data, status=status.HTTP_201_CREATED)


class SubmissionStatusView(AuthenticatedView):
    def post(self, request, submission_id):
        submission = Submission.objects.filter(pk=submission_id).select_related(
            "manuscript__project"
        ).first()
        if submission is None:
            return error("Submission not found.", status.HTTP_404_NOT_FOUND)
        get_project_for_role(
            request.user, submission.manuscript.project_id, ProjectMembership.ROLE_EDITOR
        )
        try:
            publication_service.record_submission_status(
                submission,
                request.data.get("status"),
                actor=request.user,
                note=request.data.get("note", ""),
            )
        except ValueError as exc:
            return error(str(exc))
        return Response(SubmissionSerializer(submission).data)


class PeerReviewView(AuthenticatedView):
    def get(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "comments": PeerReviewCommentSerializer(
                    manuscript.peer_review_comments.prefetch_related("responses"),
                    many=True,
                ).data,
                "letter": publication_service.response_letter(manuscript),
            }
        )

    def post(self, request, manuscript_id):
        manuscript = _manuscript_for(request, manuscript_id, ProjectMembership.ROLE_EDITOR)
        if manuscript is None:
            return error("Manuscript not found.", status.HTTP_404_NOT_FOUND)
        comments = request.data.get("comments")
        if isinstance(comments, str):
            comments = [
                block.strip()
                for block in comments.split("\n\n")
                if block.strip()
            ]
        created = publication_service.import_reviewer_comments(
            manuscript,
            comments or [],
            reviewer_label=request.data.get("reviewer_label", "Reviewer 1"),
        )
        return Response(
            {
                "created": PeerReviewCommentSerializer(created, many=True).data,
                "count": len(created),
            },
            status=status.HTTP_201_CREATED,
        )


class ReviewerResponseView(AuthenticatedView):
    def post(self, request, comment_id):
        comment = PeerReviewComment.objects.filter(pk=comment_id).select_related(
            "manuscript__project"
        ).first()
        if comment is None:
            return error("Reviewer comment not found.", status.HTTP_404_NOT_FOUND)
        get_project_for_role(
            request.user, comment.manuscript.project_id, ProjectMembership.ROLE_EDITOR
        )
        response = ReviewResponse.objects.create(
            comment=comment,
            response_text=request.data.get("response_text", ""),
            revision_version=comment.manuscript.current_version,
            status=request.data.get("status", "draft"),
            created_by=request.user,
        )
        if request.data.get("mark_addressed"):
            comment.status = PeerReviewComment.STATUS_ADDRESSED
            comment.save(update_fields=["status", "updated_at"])
        return Response(
            ReviewResponseSerializer(response).data, status=status.HTTP_201_CREATED
        )


class PublicationPortfolioView(AuthenticatedView):
    def get(self, request):
        queryset = PublicationRecord.objects.filter(user=request.user)
        return paginated(request, queryset, PublicationRecordSerializer)

    def post(self, request):
        serializer = PublicationRecordSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        record = serializer.save(user=request.user)
        return Response(
            PublicationRecordSerializer(record).data, status=status.HTTP_201_CREATED
        )


class PublicationRecordDetailView(AuthenticatedView):
    def _get(self, request, record_id):
        return PublicationRecord.objects.filter(pk=record_id, user=request.user).first()

    def patch(self, request, record_id):
        record = self._get(request, record_id)
        if record is None:
            return error("Publication record not found.", status.HTTP_404_NOT_FOUND)
        serializer = PublicationRecordSerializer(record, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error(serializer)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, record_id):
        record = self._get(request, record_id)
        if record is None:
            return error("Publication record not found.", status.HTTP_404_NOT_FOUND)
        record.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrcidSyncView(AuthenticatedView):
    def post(self, request):
        if not getattr(settings, "ORCID_CLIENT_ID", ""):
            return error(
                "ORCID synchronization is not configured on this deployment. "
                "Set ORCID_CLIENT_ID/ORCID_CLIENT_SECRET and complete the OAuth flow.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "orcid_not_configured",
            )
        return error(
            "ORCID synchronization requires the authorisation callback; use the "
            "/api/v1/auth/orcid/authorize/ flow.",
            status.HTTP_501_NOT_IMPLEMENTED,
        )