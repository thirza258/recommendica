"""Academic discovery, recommendations, saved searches and alerts."""

from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import (
    Job,
    LibraryItem,
    Paper,
    ProjectMembership,
    SavedSearch,
    SearchAlert,
    SearchRun,
)
from ..serializers import (
    LibraryItemSerializer,
    PaperSerializer,
    SavedSearchSerializer,
    SearchAlertSerializer,
    SearchRunSerializer,
)
from ..services import providers
from ..services.jobs import create_job, dispatch
from ..services.permissions import get_project_for_role
from ..services.providers import ALL_PROVIDERS, ProviderError
from .common import AuthenticatedView, error, paginated, serializer_error


class ProviderStatusView(AuthenticatedView):
    def get(self, request):
        return Response({"providers": providers.available_providers()})


def _filters(request):
    raw = request.data.get("filters") or request.query_params.get("filters") or {}
    if not isinstance(raw, dict):
        raise ValueError("filters must be an object")
    allowed = {
        "year_from", "year_to", "publication_type", "open_access", "min_citations",
        "language", "author", "institution", "sort",
    }
    filters = {}
    for key, value in raw.items():
        if key not in allowed:
            continue
        if value in (None, "", []):
            continue
        if key in {"year_from", "year_to", "min_citations"}:
            try:
                filters[key] = int(value)
            except (TypeError, ValueError):
                raise ValueError(f"{key} must be an integer")
        elif key == "open_access":
            filters[key] = str(value).lower() in {"1", "true", "yes"}
        else:
            filters[key] = value
    return filters


class DiscoverySearchView(AuthenticatedView):
    throttle_scope = "provider-search"

    def post(self, request):
        query = (request.data.get("query") or "").strip()
        if not query:
            return error("A search query is required.")
        selected = request.data.get("providers") or None
        if selected is not None:
            if not isinstance(selected, list):
                return error("providers must be a list.")
            unknown = [name for name in selected if name not in ALL_PROVIDERS]
            if unknown:
                return error(f"Unknown provider(s): {', '.join(unknown)}")
        try:
            filters = _filters(request)
        except ValueError as exc:
            return error(str(exc))
        limit = min(max(int(request.data.get("limit", 20)), 1), 50)
        cursors = request.data.get("cursors") or {}
        weights = request.data.get("ranking_weights") or None
        result = providers.search_and_rank(
            query, providers=selected, filters=filters, limit=limit,
            cursors=cursors, weights=weights,
        )
        project = None
        if request.data.get("project_id"):
            project = get_project_for_role(
                request.user, request.data["project_id"], ProjectMembership.ROLE_VIEWER
            )
        search_run = SearchRun.objects.create(
            user=request.user,
            project=project,
            query=query,
            filters=filters,
            providers=selected or ALL_PROVIDERS,
            provider_status=result["provider_status"],
            results_count=len(result["items"]),
            duplicate_count=result.get("duplicate_count", 0),
            ranking_config=result.get("ranking_config", {}),
        )
        imported = []
        if request.data.get("import_to_library"):
            if project is None:
                return error("project_id is required to import results.")
            get_project_for_role(
                request.user, project.id, ProjectMembership.ROLE_EDITOR
            )
            papers = providers.upsert_papers(result["items"])
            seen = set()
            for paper in papers:
                if paper.id in seen:
                    continue
                seen.add(paper.id)
                LibraryItem.objects.get_or_create(
                    user=request.user, project=project, paper=paper
                )
                imported.append(str(paper.id))
        failed = [
            provider for provider, status in result["provider_status"].items()
            if not status.get("ok")
        ]
        return Response(
            {
                "query": query,
                "results": result["items"],
                "provider_status": result["provider_status"],
                "failed_providers": failed,
                "unsupported_filters": result.get("unsupported_filters", {}),
                "next_cursors": result.get("next_cursors", {}),
                "ranking_config": result.get("ranking_config", {}),
                "duplicate_count": result.get("duplicate_count", 0),
                "search_run_id": str(search_run.id),
                "imported_paper_ids": imported,
                "provenance_note": "Every result retains its provider identifier, source URL, "
                "retrieval timestamp and licence where provided.",
            }
        )


class PaperDetailView(AuthenticatedView):
    def get(self, request, paper_id):
        paper = Paper.objects.filter(pk=paper_id).prefetch_related(
            "authorships__author", "identifiers", "versions", "source_records"
        ).first()
        if paper is None:
            return error("Paper not found.", status.HTTP_404_NOT_FOUND)
        from ..serializers import PaperSourceRecordSerializer

        return Response(
            {
                **PaperSerializer(paper).data,
                "source_records": PaperSourceRecordSerializer(
                    paper.source_records.all(), many=True
                ).data,
            }
        )


class PaperImportView(AuthenticatedView):
    """Resolve an identifier (DOI, arXiv id, title) and optionally import it."""

    def post(self, request):
        identifier = (request.data.get("identifier") or "").strip()
        if not identifier:
            return error("An identifier is required.")
        project = None
        if request.data.get("project_id"):
            project = get_project_for_role(
                request.user, request.data["project_id"], ProjectMembership.ROLE_EDITOR
            )
        provider = request.data.get("provider") or None
        try:
            item = providers.fetch_paper(identifier, provider=provider)
        except ProviderError as exc:
            return Response(
                {
                    "error": str(exc),
                    "code": "provider_error",
                    "provider_status": {
                        "provider": provider or "auto",
                        "ok": False,
                        "status_code": exc.status_code,
                        "rate_limited": exc.rate_limited,
                    },
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )
        papers = providers.upsert_papers([item])
        if not papers:
            return error("The provider returned no usable metadata.", status.HTTP_502_BAD_GATEWAY)
        paper = papers[0]
        library_item = None
        if project is not None:
            library_item, _ = LibraryItem.objects.get_or_create(
                user=request.user, project=project, paper=paper
            )
        return Response(
            {
                "paper": PaperSerializer(paper).data,
                "library_item": LibraryItemSerializer(library_item).data
                if library_item else None,
                "provenance": {
                    "provider": item.get("provider"),
                    "provider_id": item.get("provider_id"),
                    "retrieved_at": item.get("retrieved_at"),
                    "url": item.get("url"),
                    "licence": item.get("licence"),
                },
            },
            status=status.HTTP_201_CREATED,
        )


class PaperCitationsView(AuthenticatedView):
    def get(self, request, paper_id):
        paper = Paper.objects.filter(pk=paper_id).first()
        if paper is None:
            return error("Paper not found.", status.HTTP_404_NOT_FOUND)
        return Response(providers.citations_for(paper, limit=request.query_params.get("limit", 50)))


class PaperReferencesView(AuthenticatedView):
    def get(self, request, paper_id):
        paper = Paper.objects.filter(pk=paper_id).first()
        if paper is None:
            return error("Paper not found.", status.HTTP_404_NOT_FOUND)
        return Response(providers.references_for(paper))


class RecommendationsView(AuthenticatedView):
    throttle_scope = "provider-search"

    def post(self, request):
        query = (request.data.get("query") or "").strip()
        seed = None
        seed_id = request.data.get("seed_paper_id")
        if seed_id:
            seed = Paper.objects.filter(pk=seed_id).first()
            if seed is None:
                return error("Seed paper not found.", status.HTTP_404_NOT_FOUND)
            query = query or f"{seed.canonical_title} {seed.abstract[:400]}"
        if not query:
            return error("Provide a query or a seed paper.")
        selected = request.data.get("providers") or None
        try:
            filters = _filters(request)
        except ValueError as exc:
            return error(str(exc))
        result = providers.search_and_rank(
            query, providers=selected, filters=filters,
            limit=min(int(request.data.get("limit", 20)), 50),
            weights=request.data.get("ranking_weights") or None,
        )
        if seed is not None:
            from ..models.scholarly import normalize_title

            result["items"] = [
                item for item in result["items"]
                if not (
                    (seed.doi and item.get("doi", "").lower() == seed.doi.lower())
                    or (
                        normalize_title(item.get("title", ""))
                        == normalize_title(seed.canonical_title)
                        and item.get("publication_year") == seed.publication_year
                    )
                )
            ]
        return Response(
            {
                "query": query,
                "recommendations": result["items"],
                "ranking_config": result["ranking_config"],
                "provider_status": result["provider_status"],
                "note": "Ranking combines relevance, recency, citation influence and "
                "open-access availability. Citation counts are not a measure of quality.",
            }
        )


# ── Saved searches ───────────────────────────────────────────────────────────
class SavedSearchListCreateView(AuthenticatedView):
    def get(self, request):
        queryset = SavedSearch.objects.filter(user=request.user).select_related("project")
        return paginated(request, queryset, SavedSearchSerializer)

    def post(self, request):
        serializer = SavedSearchSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        project = serializer.validated_data.get("project")
        if project is not None:
            get_project_for_role(request.user, project.id, ProjectMembership.ROLE_VIEWER)
        saved = serializer.save(user=request.user)
        return Response(SavedSearchSerializer(saved).data, status=status.HTTP_201_CREATED)


class SavedSearchDetailView(AuthenticatedView):
    def _get(self, request, saved_id):
        return SavedSearch.objects.filter(pk=saved_id, user=request.user).first()

    def get(self, request, saved_id):
        saved = self._get(request, saved_id)
        if saved is None:
            return error("Saved search not found.", status.HTTP_404_NOT_FOUND)
        return Response(SavedSearchSerializer(saved).data)

    def patch(self, request, saved_id):
        saved = self._get(request, saved_id)
        if saved is None:
            return error("Saved search not found.", status.HTTP_404_NOT_FOUND)
        serializer = SavedSearchSerializer(saved, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error(serializer)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, saved_id):
        saved = self._get(request, saved_id)
        if saved is None:
            return error("Saved search not found.", status.HTTP_404_NOT_FOUND)
        saved.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class SavedSearchRunView(AuthenticatedView):
    def post(self, request, saved_id):
        saved = SavedSearch.objects.filter(pk=saved_id, user=request.user).first()
        if saved is None:
            return error("Saved search not found.", status.HTTP_404_NOT_FOUND)
        job, created = create_job(
            user=request.user,
            project_id=saved.project_id,
            job_type=Job.TYPE_SEARCH_ALERT,
            payload={"saved_search_id": str(saved.id)},
            idempotency_key=request.data.get("idempotency_key", ""),
        )
        dispatch(job)
        return Response(
            {"job_id": str(job.id), "status": job.status, "created": created},
            status=status.HTTP_202_ACCEPTED,
        )


class SavedSearchAlertsView(AuthenticatedView):
    def get(self, request, saved_id):
        saved = SavedSearch.objects.filter(pk=saved_id, user=request.user).first()
        if saved is None:
            return error("Saved search not found.", status.HTTP_404_NOT_FOUND)
        return paginated(
            request, saved.alerts.all(), SearchAlertSerializer
        )


class SearchHistoryView(AuthenticatedView):
    def get(self, request):
        queryset = SearchRun.objects.filter(user=request.user).select_related("project")
        return paginated(request, queryset, SearchRunSerializer)