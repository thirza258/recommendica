"""Knowledge graph exploration, saved views, gap radar and trends."""

from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response

from ..models import GapReport, GraphView, ProjectMembership
from ..serializers import (
    GapReportSerializer,
    GraphViewSerializer,
    KnowledgeEntitySerializer,
    KnowledgeRelationSerializer,
)
from ..services import gaps as gap_service
from ..services import graph as graph_service
from ..services.permissions import get_project_for_role, record_activity
from .common import AuthenticatedView, error, paginated, serializer_error


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class ProjectGraphView(AuthenticatedView):
    def get(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        data = graph_service.expand_graph(
            project,
            entity_id=request.query_params.get("entity_id"),
            relation_type=request.query_params.get("relation_type", ""),
            entity_type=request.query_params.get("entity_type", ""),
            year_from=_int(request.query_params.get("year_from")),
            year_to=_int(request.query_params.get("year_to")),
            limit=_int(request.query_params.get("limit")) or 60,
        )
        data["project_id"] = str(project.id)
        data["note"] = "The graph is expanded lazily. Every relation retains provenance and "
        "derived relations can be regenerated from authoritative records."
        return Response(data)

    def post(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_EDITOR)
        counts = graph_service.sync_project_graph(project)
        record_activity(project, request.user, "graph.rebuilt", "graph", project.id, counts)
        return Response(
            {"project_id": str(project.id), **counts, "message": "Graph rebuilt from library metadata."}
        )


class ProjectGraphExportView(AuthenticatedView):
    def get(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        return Response(graph_service.export_graph(project))


class ProjectGraphPathView(AuthenticatedView):
    def get(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        source = request.query_params.get("source")
        target = request.query_params.get("target")
        if not source or not target:
            return error("source and target entity ids are required.")
        return Response(
            graph_service.citation_path(
                project, source, target, _int(request.query_params.get("max_depth")) or 4
            )
        )


class ProjectGraphEntitiesView(AuthenticatedView):
    def get(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        queryset = project.knowledge_entities.all()
        if request.query_params.get("entity_type"):
            queryset = queryset.filter(entity_type=request.query_params["entity_type"])
        if request.query_params.get("q"):
            queryset = queryset.filter(name__icontains=request.query_params["q"])
        queryset = queryset.order_by("entity_type", "name")
        return paginated(request, queryset, KnowledgeEntitySerializer)


class GraphViewListCreateView(AuthenticatedView):
    def get(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        queryset = project.graph_views.filter(
            Q(created_by=request.user) | Q(is_shared=True)
        )
        return paginated(request, queryset, GraphViewSerializer)

    def post(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        serializer = GraphViewSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        view = serializer.save(project=project, created_by=request.user)
        return Response(GraphViewSerializer(view).data, status=status.HTTP_201_CREATED)


class GraphViewDetailView(AuthenticatedView):
    def _get(self, request, view_id):
        view = GraphView.objects.filter(pk=view_id).select_related("project").first()
        if view is None:
            return None
        get_project_for_role(request.user, view.project_id, ProjectMembership.ROLE_VIEWER)
        if view.created_by_id != request.user.id and not view.is_shared:
            return None
        return view

    def patch(self, request, view_id):
        view = self._get(request, view_id)
        if view is None:
            return error("Saved graph view not found.", status.HTTP_404_NOT_FOUND)
        if view.created_by_id != request.user.id:
            return error("Only the creator can edit this saved view.", status.HTTP_403_FORBIDDEN)
        serializer = GraphViewSerializer(view, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error(serializer)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, view_id):
        view = self._get(request, view_id)
        if view is None:
            return error("Saved graph view not found.", status.HTTP_404_NOT_FOUND)
        if view.created_by_id != request.user.id:
            return error("Only the creator can delete this saved view.", status.HTTP_403_FORBIDDEN)
        view.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PaperConnectionsView(AuthenticatedView):
    def get(self, request, project_id, paper_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        return Response(gap_service.paper_connections(project, paper_id))


class GapReportListCreateView(AuthenticatedView):
    throttle_scope = "platform-research"

    def get(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        return paginated(request, project.gap_reports.all(), GapReportSerializer)

    def post(self, request, project_id):
        project = get_project_for_role(
            request.user, project_id, ProjectMembership.ROLE_REVIEWER
        )
        domain = (request.data.get("domain") or project.research_domain or "").strip()
        if not domain:
            return error("A research domain is required.")
        report = gap_service.generate_gap_report(
            project, domain, query=(request.data.get("query") or "").strip(),
            user=request.user,
        )
        record_activity(project, request.user, "gap_report.created", "gap_report", report.id)
        return Response(GapReportSerializer(report).data, status=status.HTTP_201_CREATED)


class GapReportDetailView(AuthenticatedView):
    def get(self, request, report_id):
        report = GapReport.objects.filter(pk=report_id).select_related("project").first()
        if report is None:
            return error("Gap report not found.", status.HTTP_404_NOT_FOUND)
        get_project_for_role(request.user, report.project_id, ProjectMembership.ROLE_VIEWER)
        return Response(GapReportSerializer(report).data)

    def patch(self, request, report_id):
        report = GapReport.objects.filter(pk=report_id).select_related("project").first()
        if report is None:
            return error("Gap report not found.", status.HTTP_404_NOT_FOUND)
        get_project_for_role(
            request.user, report.project_id, ProjectMembership.ROLE_REVIEWER
        )
        status_value = request.data.get("status")
        if status_value not in dict(GapReport.STATUS_CHOICES):
            return error("Invalid report status.")
        report.status = status_value
        report.reviewer_notes = request.data.get("reviewer_notes", report.reviewer_notes)
        report.save(update_fields=["status", "reviewer_notes", "updated_at"])
        return Response(GapReportSerializer(report).data)


class ProjectTrendsView(AuthenticatedView):
    def get(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        return Response(gap_service.project_trends(project, request.query_params.get("q", "")))


class FoundationalPapersView(AuthenticatedView):
    """Foundational-paper signals, explicitly not a quality ranking."""

    def get(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        from ..services.graph import _project_papers
        from datetime import date

        current_year = date.today().year
        papers = list(_project_papers(project).prefetch_related("authorships", "source_records"))
        ranked = []
        max_citations = max([paper.citation_count or 0 for paper in papers] or [1])
        for paper in papers:
            citations = paper.citation_count or 0
            age = max(0, current_year - (paper.publication_year or current_year))
            citation_signal = citations / max_citations if max_citations else 0
            age_signal = 1 / (1 + age / 8)
            source_signal = min(1.0, paper.source_records.count() / 3)
            score = 0.5 * citation_signal + 0.3 * age_signal + 0.2 * source_signal
            ranked.append(
                {
                    "paper_id": str(paper.id),
                    "title": paper.canonical_title,
                    "year": paper.publication_year,
                    "citation_count": paper.citation_count,
                    "signals": {
                        "citation": round(citation_signal, 4),
                        "age": round(age_signal, 4),
                        "provider_agreement": round(source_signal, 4),
                    },
                    "score": round(score, 4),
                }
            )
        ranked.sort(key=lambda item: -item["score"])
        return Response(
            {
                "project_id": str(project.id),
                "papers": ranked[:20],
                "note": "Foundational-paper signals are bibliometric heuristics over this "
                "project's library. Citation counts are not a measure of research quality, "
                "and field normalisation is not applied.",
                "corpus_size": len(papers),
            }
        )

class KnowledgeGraphRootView(AuthenticatedView):
    """GET/POST /knowledge-graph/ — project selected by ?project_id= or body."""

    def _project(self, request):
        project_id = request.query_params.get("project_id") or request.data.get("project_id")
        if not project_id:
            raise ValueError("project_id is required.")
        return get_project_for_role(
            request.user, project_id, ProjectMembership.ROLE_VIEWER
        )

    def get(self, request):
        try:
            project = self._project(request)
        except ValueError as exc:
            return error(str(exc))
        project = get_project_for_role(
            request.user, project.id, ProjectMembership.ROLE_VIEWER
        )
        return Response(
            {
                "project_id": str(project.id),
                **graph_service.expand_graph(
                    project,
                    entity_id=request.query_params.get("entity_id"),
                    relation_type=request.query_params.get("relation_type", ""),
                    entity_type=request.query_params.get("entity_type", ""),
                    limit=_int(request.query_params.get("limit")) or 60,
                ),
            }
        )

    def post(self, request):
        try:
            project_id = request.data.get("project_id") or request.query_params.get("project_id")
        except Exception:
            project_id = None
        if not project_id:
            return error("project_id is required.")
        project = get_project_for_role(
            request.user, project_id, ProjectMembership.ROLE_EDITOR
        )
        return Response(
            {"project_id": str(project.id), **graph_service.sync_project_graph(project)}
        )


class KnowledgeGraphEntitiesView(AuthenticatedView):
    def get(self, request):
        project_id = request.query_params.get("project_id")
        if not project_id:
            return error("project_id is required.")
        project = get_project_for_role(
            request.user, project_id, ProjectMembership.ROLE_VIEWER
        )
        queryset = project.knowledge_entities.all()
        if request.query_params.get("entity_type"):
            queryset = queryset.filter(entity_type=request.query_params["entity_type"])
        return paginated(request, queryset, KnowledgeEntitySerializer)


class KnowledgeGraphRelationshipsView(AuthenticatedView):
    def get(self, request):
        project_id = request.query_params.get("project_id")
        if not project_id:
            return error("project_id is required.")
        project = get_project_for_role(
            request.user, project_id, ProjectMembership.ROLE_VIEWER
        )
        queryset = project.knowledge_relations.select_related("source", "target")
        if request.query_params.get("relation_type"):
            queryset = queryset.filter(relation_type=request.query_params["relation_type"])
        return paginated(request, queryset, KnowledgeRelationSerializer)
