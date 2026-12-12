"""Systematic literature review studio endpoints."""

from django.db.models import Q
from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response

from ..models import (
    DataExtraction,
    DataExtractionSchema,
    Paper,
    ProjectMembership,
    QualityAssessment,
    ReviewAssignment,
    ReviewProtocolVersion,
    ReviewStudy,
    SystematicReview,
)
from ..serializers import (
    DataExtractionSchemaSerializer,
    DataExtractionSerializer,
    PaperSerializer,
    QualityAssessmentSerializer,
    ReviewAssignmentSerializer,
    ReviewProtocolVersionSerializer,
    ReviewSearchSerializer,
    ReviewStudySerializer,
    ScreeningDecisionSerializer,
    SystematicReviewSerializer,
)
from ..services import providers
from ..services import reviews as review_service
from ..services.permissions import (
    ROLE_RANK,
    audit,
    get_project_for_role,
    project_role,
    record_activity,
)
from .common import AuthenticatedView, accessible_project_ids, error, paginated, serializer_error


def _review_for(request, review_id, minimum=ProjectMembership.ROLE_VIEWER):
    review = SystematicReview.objects.filter(pk=review_id).select_related("project").first()
    if review is None:
        return None
    get_project_for_role(request.user, review.project_id, minimum)
    return review


def _study_for(request, study_id, minimum=ProjectMembership.ROLE_REVIEWER):
    study = ReviewStudy.objects.filter(pk=study_id).select_related(
        "review", "review__project", "paper"
    ).first()
    if study is None:
        return None
    get_project_for_role(request.user, study.review.project_id, minimum)
    return study


class ReviewListCreateView(AuthenticatedView):
    def get(self, request):
        queryset = SystematicReview.objects.filter(
            project_id__in=accessible_project_ids(request.user)
        ).select_related("project")
        if request.query_params.get("project_id"):
            project = get_project_for_role(
                request.user, request.query_params["project_id"], ProjectMembership.ROLE_VIEWER
            )
            queryset = queryset.filter(project=project)
        if request.query_params.get("status"):
            queryset = queryset.filter(status=request.query_params["status"])
        return paginated(request, queryset, SystematicReviewSerializer)

    def post(self, request):
        project_id = request.data.get("project_id")
        if not project_id:
            return error("project_id is required.")
        project = get_project_for_role(
            request.user, project_id, ProjectMembership.ROLE_EDITOR
        )
        serializer = SystematicReviewSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        review = serializer.save(project=project, created_by=request.user)
        ReviewProtocolVersion.objects.create(
            review=review, version=review.protocol_version,
            protocol=review.protocol, created_by=request.user,
            change_note="Initial protocol",
        )
        record_activity(project, request.user, "review.created", "review", review.id)
        return Response(
            SystematicReviewSerializer(review).data, status=status.HTTP_201_CREATED
        )


class ReviewDetailView(AuthenticatedView):
    def get(self, request, review_id):
        review = _review_for(request, review_id)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        return Response(
            {
                **SystematicReviewSerializer(review).data,
                "counts": review_service.prisma_counts(review),
            }
        )

    def patch(self, request, review_id):
        review = _review_for(request, review_id, ProjectMembership.ROLE_EDITOR)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        serializer = SystematicReviewSerializer(review, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error(serializer)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, review_id):
        review = _review_for(request, review_id, ProjectMembership.ROLE_EDITOR)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        review.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReviewProtocolView(AuthenticatedView):
    def get(self, request, review_id):
        review = _review_for(request, review_id)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "protocol": review.protocol,
                "version": review.protocol_version,
                "history": ReviewProtocolVersionSerializer(
                    review.protocol_versions.all(), many=True
                ).data,
                "templates": review_service.protocol_templates(),
            }
        )

    def put(self, request, review_id):
        review = _review_for(request, review_id, ProjectMembership.ROLE_EDITOR)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        protocol = request.data.get("protocol")
        if not isinstance(protocol, dict):
            return error("protocol must be an object.")
        review_service.version_protocol(
            review, protocol, user=request.user,
            change_note=request.data.get("change_note", ""),
        )
        audit(request.user, "review.protocol_updated", project=review.project,
              resource_type="review", resource_id=review.id,
              metadata={"version": review.protocol_version}, request=request)
        return Response(
            {"protocol": review.protocol, "version": review.protocol_version}
        )


class ReviewSearchView(AuthenticatedView):
    throttle_scope = "provider-search"

    def get(self, request, review_id):
        review = _review_for(request, review_id)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        return paginated(request, review.searches.all(), ReviewSearchSerializer)

    def post(self, request, review_id):
        review = _review_for(request, review_id, ProjectMembership.ROLE_REVIEWER)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        query = (request.data.get("query") or "").strip()
        if not query:
            return error("A search query is required.")
        result = review_service.execute_review_search(
            review,
            query=query,
            providers_list=request.data.get("providers"),
            filters=request.data.get("filters") or {},
            limit=min(int(request.data.get("limit", 25)), 50),
        )
        record_activity(review.project, request.user, "review.search_executed", "review", review.id,
                        {"query": query, "results": result["results"]})
        return Response(result, status=status.HTTP_201_CREATED)


class ReviewStudiesView(AuthenticatedView):
    def get(self, request, review_id):
        review = _review_for(request, review_id)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        queryset = review.studies.select_related("paper").prefetch_related(
            "decisions__reviewer", "extractions", "quality_assessments"
        )
        if request.query_params.get("screening_status"):
            queryset = queryset.filter(
                screening_status=request.query_params["screening_status"]
            )
        if request.query_params.get("final_decision"):
            queryset = queryset.filter(final_decision=request.query_params["final_decision"])
        if request.query_params.get("q"):
            queryset = queryset.filter(paper__canonical_title__icontains=request.query_params["q"])
        return paginated(request, queryset, ReviewStudySerializer)

    def post(self, request, review_id):
        review = _review_for(request, review_id, ProjectMembership.ROLE_REVIEWER)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        paper = None
        if request.data.get("paper_id"):
            paper = Paper.objects.filter(pk=request.data["paper_id"]).first()
        elif request.data.get("identifier"):
            try:
                item = providers.fetch_paper(request.data["identifier"])
                papers = providers.upsert_papers([item])
                paper = papers[0] if papers else None
            except providers.ProviderError as exc:
                return Response(
                    {"error": str(exc), "code": "provider_error"},
                    status=status.HTTP_502_BAD_GATEWAY,
                )
        if paper is None:
            return error("paper_id or a resolvable identifier is required.")
        study, created = ReviewStudy.objects.get_or_create(review=review, paper=paper)
        if created or not study.ai_suggestion:
            study.ai_suggestion = review_service.suggest_relevance(study, review)
            study.save(update_fields=["ai_suggestion", "updated_at"])
        return Response(
            ReviewStudySerializer(study).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class ReviewStudyDetailView(AuthenticatedView):
    def get(self, request, study_id):
        study = _study_for(request, study_id, ProjectMembership.ROLE_REVIEWER)
        if study is None:
            return error("Study not found.", status.HTTP_404_NOT_FOUND)
        role = project_role(request.user, study.review.project)
        decisions = study.decisions.select_related("reviewer")
        if ROLE_RANK.get(role, 0) < ROLE_RANK[ProjectMembership.ROLE_EDITOR]:
            # Blind screening: a reviewer sees only their own initial decisions.
            decisions = decisions.filter(reviewer=request.user)
        return Response(
            {
                **ReviewStudySerializer(study).data,
                "decisions": ScreeningDecisionSerializer(decisions, many=True).data,
                "extractions": DataExtractionSerializer(
                    study.extractions.select_related("reviewer"), many=True
                ).data,
                "quality_assessments": QualityAssessmentSerializer(
                    study.quality_assessments.all(), many=True
                ).data,
            }
        )

    def patch(self, request, study_id):
        study = _study_for(request, study_id)
        if study is None:
            return error("Study not found.", status.HTTP_404_NOT_FOUND)
        if "full_text_retrieved" in request.data:
            study.full_text_retrieved = bool(request.data["full_text_retrieved"])
            study.save(update_fields=["full_text_retrieved", "updated_at"])
        if request.data.get("inclusion_reason") is not None:
            study.inclusion_reason = request.data["inclusion_reason"]
        if request.data.get("exclusion_reason") is not None:
            study.exclusion_reason = request.data["exclusion_reason"]
        study.save()
        return Response(ReviewStudySerializer(study).data)

    def delete(self, request, study_id):
        study = _study_for(request, study_id, ProjectMembership.ROLE_EDITOR)
        if study is None:
            return error("Study not found.", status.HTTP_404_NOT_FOUND)
        study.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReviewScreeningView(AuthenticatedView):
    def post(self, request, review_id):
        review = _review_for(request, review_id, ProjectMembership.ROLE_REVIEWER)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        study_id = request.data.get("study_id")
        study = review.studies.filter(pk=study_id).first()
        if study is None:
            return error("Study not found.", status.HTTP_404_NOT_FOUND)
        stage = request.data.get("stage", "title_abstract")
        if stage not in {"title_abstract", "full_text"}:
            return error("stage must be title_abstract or full_text.")
        try:
            decision = review_service.record_decision(
                study,
                request.user,
                stage=stage,
                decision=request.data.get("decision"),
                reason=request.data.get("reason", ""),
                comments=request.data.get("comments", ""),
                is_blind=bool(review.blind_screening),
            )
        except ValueError as exc:
            return error(str(exc))
        audit(request.user, "review.screening_decision", project=review.project,
              resource_type="review_study", resource_id=study.id,
              metadata={"stage": stage, "decision": decision.decision}, request=request)
        return Response(
            {
                "decision": ScreeningDecisionSerializer(decision).data,
                "study": ReviewStudySerializer(study).data,
                "ai_suggestion": study.ai_suggestion,
                "note": "AI suggestions never replace the reviewer's decision.",
            },
            status=status.HTTP_201_CREATED,
        )


class ReviewConflictsView(AuthenticatedView):
    def get(self, request, review_id):
        review = _review_for(request, review_id, ProjectMembership.ROLE_EDITOR)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        return Response(review_service.review_conflicts(review))


class ReviewAssignmentsView(AuthenticatedView):
    def get(self, request, review_id):
        review = _review_for(request, review_id)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        return paginated(request, review.assignments.select_related("reviewer"),
                         ReviewAssignmentSerializer)

    def post(self, request, review_id):
        review = _review_for(request, review_id, ProjectMembership.ROLE_EDITOR)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        from django.contrib.auth import get_user_model

        email = (request.data.get("email") or "").strip().lower()
        user = get_user_model().objects.filter(email__iexact=email, is_active=True).first()
        if user is None:
            return error("No active account exists for that email.", status.HTTP_404_NOT_FOUND)
        if not review.project.memberships.filter(user=user, status="active").exists() and (
            review.project.owner_id != user.id
        ):
            return error("The reviewer must be a project member.", status.HTTP_400_BAD_REQUEST)
        assignment, created = ReviewAssignment.objects.get_or_create(
            review=review,
            reviewer=user,
            study_id=request.data.get("study_id") or None,
            stage=request.data.get("stage", "title_abstract"),
            defaults={"assigned_by": request.user},
        )
        return Response(
            ReviewAssignmentSerializer(assignment).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class ReviewExtractionSchemaView(AuthenticatedView):
    def get(self, request, review_id):
        review = _review_for(request, review_id)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        schema = review.extraction_schemas.first()
        return Response(
            {
                "schema": DataExtractionSchemaSerializer(schema).data if schema else None,
                "default_fields": review_service.DEFAULT_EXTRACTION_FIELDS,
                "history": DataExtractionSchemaSerializer(
                    review.extraction_schemas.all(), many=True
                ).data,
            }
        )

    def post(self, request, review_id):
        review = _review_for(request, review_id, ProjectMembership.ROLE_EDITOR)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        fields = request.data.get("fields") or review_service.DEFAULT_EXTRACTION_FIELDS
        version = (review.extraction_schemas.first().version + 1) if review.extraction_schemas.exists() else 1
        schema = DataExtractionSchema.objects.create(
            review=review, version=version, fields=fields, created_by=request.user
        )
        return Response(
            DataExtractionSchemaSerializer(schema).data, status=status.HTTP_201_CREATED
        )


class ReviewExtractionView(AuthenticatedView):
    def get(self, request, review_id):
        review = _review_for(request, review_id)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        queryset = DataExtraction.objects.filter(
            study__review=review, is_current=True
        ).select_related("study__paper", "reviewer")
        return paginated(request, queryset, DataExtractionSerializer)

    def post(self, request, review_id):
        review = _review_for(request, review_id, ProjectMembership.ROLE_REVIEWER)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        study = review.studies.filter(pk=request.data.get("study_id")).first()
        if study is None:
            return error("Study not found.", status.HTTP_404_NOT_FOUND)
        data = request.data.get("extracted_data")
        if not isinstance(data, dict):
            return error("extracted_data must be an object.")
        schema = review.extraction_schemas.first()
        extraction = review_service.record_extraction(
            study,
            request.user,
            schema_version=schema.version if schema else 1,
            extracted_data=data,
            source_links=request.data.get("source_links") or {},
            notes=request.data.get("notes", ""),
        )
        return Response(
            DataExtractionSerializer(extraction).data, status=status.HTTP_201_CREATED
        )


class ReviewQualityView(AuthenticatedView):
    def get(self, request, review_id):
        review = _review_for(request, review_id)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        queryset = QualityAssessment.objects.filter(
            study__review=review
        ).select_related("study__paper", "reviewer")
        return paginated(request, queryset, QualityAssessmentSerializer)

    def post(self, request, review_id):
        review = _review_for(request, review_id, ProjectMembership.ROLE_REVIEWER)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        study = review.studies.filter(pk=request.data.get("study_id")).first()
        if study is None:
            return error("Study not found.", status.HTTP_404_NOT_FOUND)
        framework = request.data.get("assessment_framework")
        if not framework:
            return error("assessment_framework is required.")
        assessment, _ = QualityAssessment.objects.update_or_create(
            study=study,
            reviewer=request.user,
            assessment_framework=framework,
            defaults={
                "results": request.data.get("results") or {},
                "overall_judgement": request.data.get("overall_judgement", ""),
                "reviewer_notes": request.data.get("reviewer_notes", ""),
            },
        )
        return Response(
            QualityAssessmentSerializer(assessment).data, status=status.HTTP_201_CREATED
        )


class ReviewPrismaView(AuthenticatedView):
    def get(self, request, review_id):
        review = _review_for(request, review_id)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        counts = review_service.prisma_counts(review)
        if request.query_params.get("format") == "svg":
            from django.http import HttpResponse as DjangoHttpResponse

            return DjangoHttpResponse(
                review_service.prisma_svg(counts), content_type="image/svg+xml"
            )
        return Response(counts)


class ReviewSynthesisView(AuthenticatedView):
    def get(self, request, review_id):
        review = _review_for(request, review_id)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        return Response(review_service.synthesis_data(review))


class ReviewExportView(AuthenticatedView):
    def get(self, request, review_id):
        review = _review_for(request, review_id, ProjectMembership.ROLE_EDITOR)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        fmt = (request.query_params.get("format") or "json").lower()
        if fmt == "csv":
            content = review_service.export_review_csv(review)
            response = HttpResponse(content, content_type="text/csv")
            response["Content-Disposition"] = f'attachment; filename="review-{review.id}.csv"'
            return response
        import json

        response = HttpResponse(
            json.dumps(review_service.export_review_json(review), indent=2, ensure_ascii=False),
            content_type="application/json",
        )
        response["Content-Disposition"] = f'attachment; filename="review-{review.id}.json"'
        return response


class ReviewAdjudicateView(AuthenticatedView):
    def post(self, request, review_id):
        review = _review_for(request, review_id, ProjectMembership.ROLE_EDITOR)
        if review is None:
            return error("Review not found.", status.HTTP_404_NOT_FOUND)
        study = review.studies.filter(pk=request.data.get("study_id")).first()
        if study is None:
            return error("Study not found.", status.HTTP_404_NOT_FOUND)
        stage = request.data.get("stage", "title_abstract")
        try:
            decision = review_service.record_decision(
                study, request.user, stage=stage,
                decision=request.data.get("decision"),
                reason=request.data.get("reason", ""),
                comments="Adjudication decision",
                is_blind=False,
            )
        except ValueError as exc:
            return error(str(exc))
        audit(request.user, "review.adjudication", project=review.project,
              resource_type="review_study", resource_id=study.id,
              metadata={"stage": stage, "decision": decision.decision}, request=request)
        return Response(
            {"decision": ScreeningDecisionSerializer(decision).data,
             "study": ReviewStudySerializer(study).data}
        )