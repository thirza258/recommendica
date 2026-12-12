"""Research project workspace, collaborators, tasks, notes and dashboard."""

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from ..models import (
    Job,
    LibraryItem,
    Manuscript,
    ProjectMembership,
    ProjectMilestone,
    ResearchDocument,
    ResearchNote,
    ResearchProject,
    ResearchQuestion,
    ResearchRun,
    ResearchTask,
    SavedSearch,
    SystematicReview,
)
from ..serializers import (
    ProjectActivitySerializer,
    ProjectMembershipSerializer,
    ProjectMilestoneSerializer,
    ResearchNoteSerializer,
    ResearchProjectSerializer,
    ResearchQuestionSerializer,
    ResearchTaskSerializer,
)
from ..services.permissions import (
    ROLE_RANK,
    audit,
    can_view,
    get_project_for_role,
    get_visible_project,
    has_role,
    project_role,
    record_activity,
)
from .common import AuthenticatedView, accessible_project_ids, error, paginated, serializer_error


class ProjectListCreateView(AuthenticatedView):
    def get(self, request):
        queryset = ResearchProject.objects.filter(
            pk__in=accessible_project_ids(request.user)
        ).select_related("owner").distinct()
        if request.query_params.get("archived") in {"0", "false"}:
            queryset = queryset.filter(archived_at__isnull=True)
        if request.query_params.get("archived") in {"1", "true"}:
            queryset = queryset.filter(archived_at__isnull=False)
        status_filter = request.query_params.get("status")
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        if request.query_params.get("q"):
            term = request.query_params["q"]
            queryset = queryset.filter(
                Q(title__icontains=term)
                | Q(description__icontains=term)
                | Q(research_domain__icontains=term)
            )
        return paginated(request, queryset, ResearchProjectSerializer)

    def post(self, request):
        serializer = ResearchProjectSerializer(
            data=request.data, context={"request": request}
        )
        if not serializer.is_valid():
            return serializer_error(serializer)
        organization = serializer.validated_data.get("organization")
        if organization and not organization.memberships.filter(
            user=request.user, status="active"
        ).exists():
            return error("You are not a member of that organisation.", status.HTTP_403_FORBIDDEN)
        project = serializer.save(owner=request.user)
        record_activity(project, request.user, "project.created", "project", project.id)
        audit(request.user, "project.created", project=project, resource_type="project",
              resource_id=project.id, request=request)
        return Response(
            ResearchProjectSerializer(project, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class ProjectDetailView(AuthenticatedView):
    def get(self, request, project_id):
        project = get_visible_project(request.user, project_id)
        return Response(ResearchProjectSerializer(project, context={"request": request}).data)

    def patch(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_EDITOR)
        serializer = ResearchProjectSerializer(
            project, data=request.data, partial=True, context={"request": request}
        )
        if not serializer.is_valid():
            return serializer_error(serializer)
        if "organization" in request.data:
            requested = serializer.validated_data.get("organization")
            role = project_role(request.user, project)
            if role != ProjectMembership.ROLE_OWNER:
                return error(
                    "Only the project owner can change the organisation.",
                    status.HTTP_403_FORBIDDEN,
                )
            if requested is not None and not requested.memberships.filter(
                user=request.user, status="active"
            ).exists():
                return error(
                    "You are not a member of that organisation.",
                    status.HTTP_403_FORBIDDEN,
                )
        serializer.save()
        record_activity(project, request.user, "project.updated", "project", project.id)
        return Response(serializer.data)

    def delete(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_OWNER)
        if project.owner_id != request.user.id and not request.user.is_staff:
            return error("Only the project owner can delete a project.", status.HTTP_403_FORBIDDEN)
        title = project.title
        audit(request.user, "project.deleted", project=project, resource_type="project",
              resource_id=project.id, metadata={"title": title}, request=request)
        project.delete()
        return Response({"message": f"Project “{title}” deleted."}, status=status.HTTP_204_NO_CONTENT)


class ProjectArchiveView(AuthenticatedView):
    def post(self, request, project_id, action):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_EDITOR)
        if action == "archive":
            project.archived_at = timezone.now()
            project.status = ResearchProject.STATUS_ARCHIVED
            project.save(update_fields=["archived_at", "status", "updated_at"])
            record_activity(project, request.user, "project.archived", "project", project.id)
        elif action == "restore":
            project.archived_at = None
            project.status = ResearchProject.STATUS_PLANNING
            project.save(update_fields=["archived_at", "status", "updated_at"])
            record_activity(project, request.user, "project.restored", "project", project.id)
        else:
            return error("Action must be archive or restore.")
        return Response(ResearchProjectSerializer(project, context={"request": request}).data)


class ProjectDuplicateView(AuthenticatedView):
    def post(self, request, project_id):
        source = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_EDITOR)
        with transaction.atomic():
            copy = ResearchProject.objects.create(
                owner=request.user,
                title=f"Copy of {source.title}"[:240],
                description=source.description,
                research_domain=source.research_domain,
                objectives=source.objectives,
                keywords=list(source.keywords or []),
                methodology=source.methodology,
                status=ResearchProject.STATUS_PLANNING,
                visibility=ResearchProject.VISIBILITY_PRIVATE,
                start_date=source.start_date,
                target_date=source.target_date,
                configuration=dict(source.configuration or {}),
            )
            for question in source.research_questions.all():
                ResearchQuestion.objects.create(
                    project=copy,
                    question=question.question,
                    question_type=question.question_type,
                    hypothesis=question.hypothesis,
                    created_by=request.user,
                )
            for milestone in source.milestones.all():
                ProjectMilestone.objects.create(
                    project=copy,
                    title=milestone.title,
                    description=milestone.description,
                    due_date=milestone.due_date,
                )
            for task in source.tasks.all():
                ResearchTask.objects.create(
                    project=copy,
                    title=task.title,
                    description=task.description,
                    priority=task.priority,
                    due_date=task.due_date,
                    created_by=request.user,
                )
            for note in source.notes.filter(deleted_at__isnull=True):
                ResearchNote.objects.create(
                    project=copy, author=request.user, title=note.title,
                    content=note.content, tags=list(note.tags or []),
                )
            record_activity(copy, request.user, "project.duplicated", "project", copy.id,
                            {"source_project_id": str(source.id)})
        return Response(
            ResearchProjectSerializer(copy, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class ProjectMembersView(AuthenticatedView):
    def get(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        queryset = project.memberships.select_related("user").order_by("created_at")
        return paginated(request, queryset, ProjectMembershipSerializer)

    def post(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_OWNER)
        email = (request.data.get("email") or "").strip().lower()
        role = request.data.get("role") or ProjectMembership.ROLE_VIEWER
        if role not in {
            ProjectMembership.ROLE_EDITOR,
            ProjectMembership.ROLE_REVIEWER,
            ProjectMembership.ROLE_VIEWER,
        }:
            return error(
                "Invalid project role. Ownership transfer is not supported by this endpoint."
            )
        from django.contrib.auth import get_user_model

        user = get_user_model().objects.filter(email__iexact=email, is_active=True).first()
        if user is None:
            return error("No active account exists for that email. Send an invitation instead.",
                         status.HTTP_404_NOT_FOUND)
        if user.id == project.owner_id:
            return error("The project owner is already a member.")
        membership, created = ProjectMembership.objects.get_or_create(
            project=project, user=user,
            defaults={"role": role, "invited_by": request.user, "status": "active"},
        )
        if not created and membership.role != role:
            membership.role = role
            membership.save(update_fields=["role", "updated_at"])
        record_activity(project, request.user, "member.added", "user", user.id, {"role": role})
        return Response(
            ProjectMembershipSerializer(membership).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class ProjectMemberDetailView(AuthenticatedView):
    def patch(self, request, project_id, user_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_OWNER)
        membership = project.memberships.filter(user_id=user_id).first()
        if membership is None:
            return error("Member not found.", status.HTTP_404_NOT_FOUND)
        if membership.user_id == project.owner_id:
            return error("The owner's role cannot be changed here.")
        role = request.data.get("role")
        if role not in {
            ProjectMembership.ROLE_EDITOR,
            ProjectMembership.ROLE_REVIEWER,
            ProjectMembership.ROLE_VIEWER,
        }:
            return error(
                "Invalid project role. Ownership transfer is not supported by this endpoint."
            )
        membership.role = role
        membership.save(update_fields=["role", "updated_at"])
        record_activity(project, request.user, "member.role_changed", "user", user_id,
                        {"role": role})
        return Response(ProjectMembershipSerializer(membership).data)

    def delete(self, request, project_id, user_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_OWNER)
        if str(project.owner_id) == str(user_id):
            return error("The project owner cannot be removed.")
        deleted, _ = project.memberships.filter(user_id=user_id).delete()
        if not deleted:
            return error("Member not found.", status.HTTP_404_NOT_FOUND)
        record_activity(project, request.user, "member.removed", "user", user_id)
        return Response({"message": "Member removed."})


class ProjectActivityView(AuthenticatedView):
    def get(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        queryset = project.activities.select_related("actor")
        action = request.query_params.get("action")
        if action:
            queryset = queryset.filter(action=action)
        return paginated(request, queryset, ProjectActivitySerializer)


# ── Generic project resources ───────────────────────────────────────────────
class ProjectResourceListCreateView(AuthenticatedView):
    model = None
    serializer_class = None
    minimum_write = ProjectMembership.ROLE_EDITOR
    activity_label = "resource"

    def get_queryset(self, project):
        return self.model.objects.filter(project=project)

    def create_defaults(self, request, project):
        return {}

    def get(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        return paginated(
            request, self.get_queryset(project), self.serializer_class,
            context={"request": request},
        )

    def post(self, request, project_id):
        project = get_project_for_role(request.user, project_id, self.minimum_write)
        serializer = self.serializer_class(data=request.data, context={"request": request})
        if not serializer.is_valid():
            return serializer_error(serializer)
        obj = serializer.save(project=project, **self.create_defaults(request, project))
        record_activity(project, request.user, f"{self.activity_label}.created",
                        self.activity_label, getattr(obj, "id", ""))
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ProjectResourceDetailView(AuthenticatedView):
    model = None
    serializer_class = None
    minimum_write = ProjectMembership.ROLE_EDITOR
    activity_label = "resource"

    def get_object(self, project, pk):
        return self.model.objects.filter(project=project, pk=pk).first()

    def can_modify(self, request, project, obj):
        return has_role(request.user, project, self.minimum_write)

    def get(self, request, project_id, pk):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        obj = self.get_object(project, pk)
        if obj is None:
            return error("Not found.", status.HTTP_404_NOT_FOUND)
        return Response(self.serializer_class(obj, context={"request": request}).data)

    def patch(self, request, project_id, pk):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        obj = self.get_object(project, pk)
        if obj is None:
            return error("Not found.", status.HTTP_404_NOT_FOUND)
        if not self.can_modify(request, project, obj):
            return error("You do not have permission to edit this resource.",
                         status.HTTP_403_FORBIDDEN)
        serializer = self.serializer_class(
            obj, data=request.data, partial=True, context={"request": request}
        )
        if not serializer.is_valid():
            return serializer_error(serializer)
        serializer.save()
        record_activity(project, request.user, f"{self.activity_label}.updated",
                        self.activity_label, obj.id)
        return Response(serializer.data)

    def delete(self, request, project_id, pk):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        obj = self.get_object(project, pk)
        if obj is None:
            return error("Not found.", status.HTTP_404_NOT_FOUND)
        if not self.can_modify(request, project, obj):
            return error("You do not have permission to delete this resource.",
                         status.HTTP_403_FORBIDDEN)
        obj.delete()
        record_activity(project, request.user, f"{self.activity_label}.deleted",
                        self.activity_label, pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class QuestionListCreateView(ProjectResourceListCreateView):
    model = ResearchQuestion
    serializer_class = ResearchQuestionSerializer
    activity_label = "question"

    def create_defaults(self, request, project):
        return {"created_by": request.user}


class QuestionDetailView(ProjectResourceDetailView):
    model = ResearchQuestion
    serializer_class = ResearchQuestionSerializer
    activity_label = "question"


class TaskListCreateView(ProjectResourceListCreateView):
    model = ResearchTask
    serializer_class = ResearchTaskSerializer
    activity_label = "task"

    def create_defaults(self, request, project):
        return {"created_by": request.user}


class TaskDetailView(ProjectResourceDetailView):
    model = ResearchTask
    serializer_class = ResearchTaskSerializer
    activity_label = "task"

    def can_modify(self, request, project, obj):
        return (
            has_role(request.user, project, ProjectMembership.ROLE_EDITOR)
            or obj.assignee_id == request.user.id
        )


class MilestoneListCreateView(ProjectResourceListCreateView):
    model = ProjectMilestone
    serializer_class = ProjectMilestoneSerializer
    activity_label = "milestone"


class MilestoneDetailView(ProjectResourceDetailView):
    model = ProjectMilestone
    serializer_class = ProjectMilestoneSerializer
    activity_label = "milestone"


class NoteListCreateView(ProjectResourceListCreateView):
    model = ResearchNote
    serializer_class = ResearchNoteSerializer
    activity_label = "note"

    def get_queryset(self, project):
        return project.notes.filter(deleted_at__isnull=True)

    def create_defaults(self, request, project):
        return {"author": request.user}


class NoteDetailView(ProjectResourceDetailView):
    model = ResearchNote
    serializer_class = ResearchNoteSerializer
    activity_label = "note"

    def get_object(self, project, pk):
        return ResearchNote.objects.filter(
            project=project, pk=pk, deleted_at__isnull=True
        ).first()

    def delete(self, request, project_id, pk):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        obj = self.get_object(project, pk)
        if obj is None:
            return error("Not found.", status.HTTP_404_NOT_FOUND)
        if not self.can_modify(request, project, obj):
            return error("You do not have permission to delete this note.",
                         status.HTTP_403_FORBIDDEN)
        obj.deleted_at = timezone.now()
        obj.save(update_fields=["deleted_at", "updated_at"])
        record_activity(project, request.user, "note.deleted", "note", pk)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def can_modify(self, request, project, obj):
        return obj.author_id == request.user.id or has_role(
            request.user, project, ProjectMembership.ROLE_EDITOR
        )


# ── Dashboards ──────────────────────────────────────────────────────────────
def _project_overview(project):
    task_counts = {
        row["status"]: row["count"]
        for row in project.tasks.values("status").annotate(count=Count("id"))
    }
    documents = project.documents.filter(deleted_at__isnull=True)
    return {
        "project": {
            "id": str(project.id),
            "title": project.title,
            "status": project.status,
            "research_domain": project.research_domain,
            "target_date": project.target_date,
        },
        "counts": {
            "questions": project.research_questions.count(),
            "library_items": project.library_items.count(),
            "documents": documents.count(),
            "documents_processing": documents.exclude(
                processing_status__in=["completed", "failed", "cancelled"]
            ).count(),
            "notes": project.notes.filter(deleted_at__isnull=True).count(),
            "manuscripts": project.manuscripts.filter(deleted_at__isnull=True).count(),
            "reviews": project.reviews.count(),
            "datasets": project.datasets.filter(deleted_at__isnull=True).count(),
            "experiments": project.experiments.count(),
            "research_runs": project.research_runs.count(),
            "tasks": project.tasks.count(),
        },
        "tasks": task_counts,
        "upcoming_milestones": [
            {
                "id": str(milestone.id),
                "title": milestone.title,
                "due_date": milestone.due_date,
                "completed": milestone.completed_at is not None,
            }
            for milestone in project.milestones.filter(completed_at__isnull=True).order_by(
                "due_date"
            )[:5]
        ],
        "recent_activity": ProjectActivitySerializer(
            project.activities.select_related("actor")[:10], many=True
        ).data,
        "storage_bytes": documents.aggregate(total=Sum("file_size"))["total"] or 0,
        "recent_documents": [
            {
                "id": str(document.id),
                "filename": document.original_filename,
                "status": document.processing_status,
                "created_at": document.created_at.isoformat(),
            }
            for document in documents.order_by("-created_at")[:5]
        ],
    }


class ProjectDashboardView(AuthenticatedView):
    def get(self, request, project_id):
        project = get_project_for_role(request.user, project_id, ProjectMembership.ROLE_VIEWER)
        return Response(_project_overview(project))


class GlobalDashboardView(AuthenticatedView):
    def get(self, request):
        projects = ResearchProject.objects.filter(
            pk__in=accessible_project_ids(request.user), archived_at__isnull=True
        )
        user_projects = projects.filter(owner=request.user)
        recent_documents = ResearchDocument.objects.filter(
            project__in=projects, deleted_at__isnull=True
        ).select_related("project")[:10]
        recent_manuscripts = Manuscript.objects.filter(
            project__in=projects, deleted_at__isnull=True
        )[:10]
        recent_runs = ResearchRun.objects.filter(project__in=projects)[:10]
        upcoming_tasks = ResearchTask.objects.filter(
            project__in=projects, status__in=["todo", "in_progress", "review"]
        ).order_by("due_date")[:10]
        jobs = Job.objects.filter(user=request.user).exclude(
            status__in=["succeeded", "failed", "cancelled"]
        )[:10]
        return Response(
            {
                "projects": {
                    "active": projects.count(),
                    "owned": user_projects.count(),
                    "archived": ResearchProject.objects.filter(
                        owner=request.user, archived_at__isnull=False
                    ).count(),
                },
                "recent_documents": [
                    {
                        "id": str(document.id),
                        "title": document.original_filename,
                        "project_id": str(document.project_id),
                        "status": document.processing_status,
                    }
                    for document in recent_documents
                ],
                "recent_manuscripts": [
                    {
                        "id": str(manuscript.id),
                        "title": manuscript.title,
                        "project_id": str(manuscript.project_id),
                        "status": manuscript.status,
                        "updated_at": manuscript.updated_at.isoformat(),
                    }
                    for manuscript in recent_manuscripts
                ],
                "recent_research_runs": [
                    {
                        "id": str(run.id),
                        "query": run.query,
                        "status": run.status,
                        "project_id": str(run.project_id),
                    }
                    for run in recent_runs
                ],
                "upcoming_tasks": [
                    {
                        "id": str(task.id),
                        "title": task.title,
                        "status": task.status,
                        "due_date": task.due_date,
                        "project_id": str(task.project_id),
                    }
                    for task in upcoming_tasks
                ],
                "active_jobs": [
                    {
                        "id": str(job.id),
                        "type": job.job_type,
                        "status": job.status,
                        "progress": job.progress,
                    }
                    for job in jobs
                ],
                "saved_searches": SavedSearch.objects.filter(user=request.user).count(),
                "unread_notifications": request.user.platform_notifications.filter(
                    read_at__isnull=True
                ).count(),
            }
        )