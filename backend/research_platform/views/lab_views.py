"""Data Lab, Statistics Lab, Experiment Lab and isolated notebook requests."""

from __future__ import annotations

import hashlib
import io
import os
from pathlib import Path

from django.conf import settings
from django.db.models import Max
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from ..models import (
    Dataset,
    DatasetVersion,
    Experiment,
    ExperimentRun,
    NotebookSession,
    ProjectMembership,
    StatAnalysis,
)
from ..serializers import (
    DatasetSerializer,
    DatasetVersionSerializer,
    ExperimentRunSerializer,
    ExperimentSerializer,
    NotebookSessionSerializer,
    StatAnalysisSerializer,
)
from ..services import statistics_lab
from ..services.permissions import get_project_for_role, record_activity
from .common import AuthenticatedView, accessible_project_ids, error, paginated, serializer_error


def _dataset_for(request, dataset_id, minimum=ProjectMembership.ROLE_VIEWER):
    dataset = Dataset.objects.filter(
        pk=dataset_id, deleted_at__isnull=True
    ).select_related("project").first()
    if dataset is None:
        return None
    get_project_for_role(request.user, dataset.project_id, minimum)
    return dataset


def _version_for(request, version_id, minimum=ProjectMembership.ROLE_VIEWER):
    version = DatasetVersion.objects.filter(pk=version_id).select_related(
        "dataset", "dataset__project"
    ).first()
    if version is None:
        return None
    get_project_for_role(request.user, version.dataset.project_id, minimum)
    return version


class DatasetListCreateView(AuthenticatedView):
    def get(self, request):
        queryset = Dataset.objects.filter(
            project_id__in=accessible_project_ids(request.user), deleted_at__isnull=True
        ).select_related("project").prefetch_related("versions")
        if request.query_params.get("project_id"):
            project = get_project_for_role(
                request.user, request.query_params["project_id"], ProjectMembership.ROLE_VIEWER
            )
            queryset = queryset.filter(project=project)
        return paginated(request, queryset, DatasetSerializer)

    def post(self, request):
        project_id = request.data.get("project_id")
        if not project_id:
            return error("project_id is required.")
        project = get_project_for_role(
            request.user, project_id, ProjectMembership.ROLE_EDITOR
        )
        serializer = DatasetSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        dataset = serializer.save(project=project, created_by=request.user)
        record_activity(project, request.user, "dataset.created", "dataset", dataset.id)
        return Response(DatasetSerializer(dataset).data, status=status.HTTP_201_CREATED)


class DatasetDetailView(AuthenticatedView):
    def get(self, request, dataset_id):
        dataset = _dataset_for(request, dataset_id)
        if dataset is None:
            return error("Dataset not found.", status.HTTP_404_NOT_FOUND)
        return Response(DatasetSerializer(dataset).data)

    def patch(self, request, dataset_id):
        dataset = _dataset_for(request, dataset_id, ProjectMembership.ROLE_EDITOR)
        if dataset is None:
            return error("Dataset not found.", status.HTTP_404_NOT_FOUND)
        serializer = DatasetSerializer(dataset, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error(serializer)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, dataset_id):
        dataset = _dataset_for(request, dataset_id, ProjectMembership.ROLE_EDITOR)
        if dataset is None:
            return error("Dataset not found.", status.HTTP_404_NOT_FOUND)
        # Dataset deletion removes its immutable versions and private files;
        # experiments keep their own records with a null dataset reference.
        dataset.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class DatasetVersionUploadView(AuthenticatedView):
    parser_classes = [MultiPartParser, FormParser]
    throttle_scope = "platform-upload"

    def get(self, request, dataset_id):
        dataset = _dataset_for(request, dataset_id)
        if dataset is None:
            return error("Dataset not found.", status.HTTP_404_NOT_FOUND)
        return paginated(request, dataset.versions.all(), DatasetVersionSerializer)

    def post(self, request, dataset_id):
        dataset = _dataset_for(request, dataset_id, ProjectMembership.ROLE_EDITOR)
        if dataset is None:
            return error("Dataset not found.", status.HTTP_404_NOT_FOUND)
        upload = request.FILES.get("file")
        if not upload:
            return error("No dataset file was uploaded.")
        filename = os.path.basename(upload.name or "dataset.csv")
        extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if extension not in settings.PLATFORM_ALLOWED_DATASET_EXTENSIONS:
            return error(
                f"Unsupported dataset type '.{extension}'. Allowed: "
                + ", ".join(sorted(settings.PLATFORM_ALLOWED_DATASET_EXTENSIONS))
            )
        if upload.size > settings.PLATFORM_MAX_DATASET_BYTES:
            return error("Dataset exceeds the maximum upload size.")
        digest = hashlib.sha256()
        for chunk in upload.chunks():
            digest.update(chunk)
        file_hash = digest.hexdigest()
        upload.seek(0)
        if dataset.versions.filter(file_hash=file_hash).exists():
            existing = dataset.versions.filter(file_hash=file_hash).first()
            return Response(
                {
                    "duplicate": True,
                    "version": DatasetVersionSerializer(existing).data,
                    "message": "This exact dataset version already exists.",
                },
                status=status.HTTP_409_CONFLICT,
            )
        version_number = (dataset.versions.aggregate(max=Max("version"))["max"] or 0) + 1
        relative = Path("datasets") / str(dataset.id) / f"v{version_number}.{extension}"
        destination = Path(settings.MEDIA_ROOT) / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        with open(destination, "wb") as handle:
            for chunk in upload.chunks():
                handle.write(chunk)
        version = DatasetVersion.objects.create(
            dataset=dataset,
            version=version_number,
            storage_key=str(relative),
            file_hash=file_hash,
            format=extension,
            description=request.data.get("description", ""),
            created_by=request.user,
        )
        try:
            frame = statistics_lab.load_dataframe(version)
            profile = statistics_lab.profile_dataframe(frame)
            version.row_count = profile["rows"]
            version.column_count = profile["columns"]
            version.schema = profile
            version.save(update_fields=["row_count", "column_count", "schema"])
        except Exception as exc:
            destination.unlink(missing_ok=True)
            version.delete()
            return error(f"Dataset could not be parsed: {exc}", status.HTTP_400_BAD_REQUEST)
        dataset.current_version = version
        dataset.save(update_fields=["current_version", "updated_at"])
        record_activity(dataset.project, request.user, "dataset.version_added",
                        "dataset", dataset.id, {"version": version.version})
        return Response(
            DatasetVersionSerializer(version).data, status=status.HTTP_201_CREATED
        )


class DatasetPreviewView(AuthenticatedView):
    def get(self, request, dataset_id):
        dataset = _dataset_for(request, dataset_id)
        if dataset is None:
            return error("Dataset not found.", status.HTTP_404_NOT_FOUND)
        version = dataset.current_version
        if version is None:
            return error("This dataset has no uploaded version yet.")
        frame = statistics_lab.load_dataframe(version)
        return Response(
            {
                "dataset_id": str(dataset.id),
                "version_id": str(version.id),
                "version": version.version,
                "preview": statistics_lab.preview_dataframe(
                    frame, request.query_params.get("rows") or None
                ),
                "profile": statistics_lab.profile_dataframe(frame),
            }
        )


class DatasetProfileView(AuthenticatedView):
    def get(self, request, dataset_id):
        dataset = _dataset_for(request, dataset_id)
        if dataset is None:
            return error("Dataset not found.", status.HTTP_404_NOT_FOUND)
        version_id = request.query_params.get("version_id")
        version = (
            DatasetVersion.objects.filter(pk=version_id, dataset=dataset).first()
            if version_id else dataset.current_version
        )
        if version is None:
            return error("Dataset version not found.", status.HTTP_404_NOT_FOUND)
        frame = statistics_lab.load_dataframe(version)
        return Response(
            {
                "version_id": str(version.id),
                "version": version.version,
                "profile": statistics_lab.profile_dataframe(frame),
            }
        )


class StatAnalysisListCreateView(AuthenticatedView):
    def get(self, request):
        queryset = StatAnalysis.objects.filter(
            project_id__in=accessible_project_ids(request.user)
        ).select_related("dataset_version")
        if request.query_params.get("project_id"):
            project = get_project_for_role(
                request.user, request.query_params["project_id"], ProjectMembership.ROLE_VIEWER
            )
            queryset = queryset.filter(project=project)
        return paginated(request, queryset, StatAnalysisSerializer)

    def post(self, request):
        version = _version_for(
            request, request.data.get("dataset_version_id"), ProjectMembership.ROLE_REVIEWER
        )
        if version is None:
            return error("Dataset version not found.", status.HTTP_404_NOT_FOUND)
        analysis_type = request.data.get("analysis_type")
        try:
            result = statistics_lab.run_analysis(
                version,
                analysis_type,
                variables=request.data.get("variables") or {},
                config=request.data.get("configuration") or {},
            )
        except ValueError as exc:
            return error(str(exc))
        except Exception as exc:
            return error(f"Analysis failed: {type(exc).__name__}: {exc}")
        analysis = StatAnalysis.objects.create(
            project=version.dataset.project,
            dataset_version=version,
            created_by=request.user,
            analysis_type=analysis_type,
            variables=result.get("variables", {}),
            configuration=result.get("configuration", {}),
            assumptions=result.get("assumptions", {}),
            results=result.get("results", {}),
            interpretation_limits=result.get("interpretation_limits", ""),
            warnings=result.get("warnings", []),
        )
        record_activity(
            version.dataset.project, request.user, "analysis.completed", "analysis", analysis.id,
            {"analysis_type": analysis_type},
        )
        return Response(
            {
                **StatAnalysisSerializer(analysis).data,
                "result": result,
            },
            status=status.HTTP_201_CREATED,
        )


class ExperimentListCreateView(AuthenticatedView):
    def get(self, request):
        queryset = Experiment.objects.filter(
            project_id__in=accessible_project_ids(request.user)
        ).select_related("project").prefetch_related("runs")
        if request.query_params.get("project_id"):
            project = get_project_for_role(
                request.user, request.query_params["project_id"], ProjectMembership.ROLE_VIEWER
            )
            queryset = queryset.filter(project=project)
        return paginated(request, queryset, ExperimentSerializer)

    def post(self, request):
        project_id = request.data.get("project_id")
        if not project_id:
            return error("project_id is required.")
        project = get_project_for_role(
            request.user, project_id, ProjectMembership.ROLE_EDITOR
        )
        dataset_version = None
        if request.data.get("dataset_version_id"):
            dataset_version = _version_for(
                request, request.data["dataset_version_id"], ProjectMembership.ROLE_VIEWER
            )
            if dataset_version is None or dataset_version.dataset.project_id != project.id:
                return error("Dataset version does not belong to this project.")
        serializer = ExperimentSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error(serializer)
        experiment = serializer.save(
            project=project, dataset_version=dataset_version, created_by=request.user
        )
        record_activity(project, request.user, "experiment.created", "experiment", experiment.id)
        return Response(
            ExperimentSerializer(experiment).data, status=status.HTTP_201_CREATED
        )


class ExperimentDetailView(AuthenticatedView):
    def _get(self, request, experiment_id, minimum=ProjectMembership.ROLE_VIEWER):
        experiment = Experiment.objects.filter(pk=experiment_id).select_related(
            "project", "dataset_version"
        ).first()
        if experiment is None:
            return None
        get_project_for_role(request.user, experiment.project_id, minimum)
        return experiment

    def get(self, request, experiment_id):
        experiment = self._get(request, experiment_id)
        if experiment is None:
            return error("Experiment not found.", status.HTTP_404_NOT_FOUND)
        return Response(ExperimentSerializer(experiment).data)

    def patch(self, request, experiment_id):
        experiment = self._get(request, experiment_id, ProjectMembership.ROLE_EDITOR)
        if experiment is None:
            return error("Experiment not found.", status.HTTP_404_NOT_FOUND)
        serializer = ExperimentSerializer(experiment, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error(serializer)
        serializer.save()
        return Response(serializer.data)


class ExperimentRunsView(AuthenticatedView):
    def get(self, request, experiment_id):
        experiment = Experiment.objects.filter(pk=experiment_id).select_related("project").first()
        if experiment is None:
            return error("Experiment not found.", status.HTTP_404_NOT_FOUND)
        get_project_for_role(request.user, experiment.project_id, ProjectMembership.ROLE_VIEWER)
        return paginated(request, experiment.runs.all(), ExperimentRunSerializer)

    def post(self, request, experiment_id):
        experiment = Experiment.objects.filter(pk=experiment_id).select_related(
            "project", "dataset_version"
        ).first()
        if experiment is None:
            return error("Experiment not found.", status.HTTP_404_NOT_FOUND)
        get_project_for_role(
            request.user, experiment.project_id, ProjectMembership.ROLE_REVIEWER
        )
        run = ExperimentRun.objects.create(
            experiment=experiment,
            parameters=request.data.get("parameters") or {},
            metrics=request.data.get("metrics") or {},
            environment=request.data.get("environment") or {},
            code_version=request.data.get("code_version", ""),
            random_seed=request.data.get("random_seed"),
            status=ExperimentRun.STATUS_COMPLETED,
            started_at=__import__("django.utils.timezone", fromlist=["now"]).now(),
            completed_at=__import__("django.utils.timezone", fromlist=["now"]).now(),
            result_artifacts=request.data.get("result_artifacts") or [],
        )
        # A configured statistical analysis is the only execution the server
        # performs; arbitrary code is never run in this process.
        analysis_type = (experiment.configuration or {}).get("analysis_type")
        if request.data.get("execute") and analysis_type and experiment.dataset_version:
            try:
                result = statistics_lab.run_analysis(
                    experiment.dataset_version,
                    analysis_type,
                    variables=(experiment.configuration or {}).get("variables") or {},
                    config=(experiment.configuration or {}).get("configuration") or {},
                )
                run.metrics = {**run.metrics, **result.get("results", {})}
                run.parameters = {
                    **run.parameters,
                    "analysis_type": analysis_type,
                    "assumptions": result.get("assumptions", {}),
                }
                run.save(update_fields=["metrics", "parameters"])
            except Exception as exc:
                run.status = ExperimentRun.STATUS_FAILED
                run.error = f"{type(exc).__name__}: {exc}"
                run.save(update_fields=["status", "error"])
        experiment.status = (
            Experiment.STATUS_COMPLETED if run.status == ExperimentRun.STATUS_COMPLETED
            else Experiment.STATUS_FAILED
        )
        experiment.save(update_fields=["status", "updated_at"])
        return Response(ExperimentRunSerializer(run).data, status=status.HTTP_201_CREATED)


class ExperimentCompareView(AuthenticatedView):
    def get(self, request, experiment_id):
        experiment = Experiment.objects.filter(pk=experiment_id).select_related("project").first()
        if experiment is None:
            return error("Experiment not found.", status.HTTP_404_NOT_FOUND)
        get_project_for_role(request.user, experiment.project_id, ProjectMembership.ROLE_VIEWER)
        ids = request.query_params.get("run_ids", "").split(",")
        runs = experiment.runs.filter(pk__in=[value for value in ids if value]) if ids and ids[0] else experiment.runs.all()
        runs = list(runs[:20])
        metric_keys = sorted({key for run in runs for key in (run.metrics or {})})
        parameter_keys = sorted({key for run in runs for key in (run.parameters or {})})
        return Response(
            {
                "experiment_id": str(experiment.id),
                "runs": ExperimentRunSerializer(runs, many=True).data,
                "metric_keys": metric_keys,
                "parameter_keys": parameter_keys,
                "comparison": [
                    {
                        "run_id": str(run.id),
                        "parameters": run.parameters,
                        "metrics": run.metrics,
                        "random_seed": run.random_seed,
                        "status": run.status,
                    }
                    for run in runs
                ],
                "note": "Only runs recorded against the same experiment are compared. "
                "Differences in dataset version are shown rather than pooled.",
            }
        )


class NotebookListCreateView(AuthenticatedView):
    def get(self, request):
        queryset = NotebookSession.objects.filter(
            project_id__in=accessible_project_ids(request.user)
        )
        return paginated(request, queryset, NotebookSessionSerializer)

    def post(self, request):
        project_id = request.data.get("project_id")
        if not project_id:
            return error("project_id is required.")
        project = get_project_for_role(
            request.user, project_id, ProjectMembership.ROLE_EDITOR
        )
        if not getattr(settings, "PLATFORM_NOTEBOOK_EXECUTION_ENABLED", False):
            session = NotebookSession.objects.create(
                project=project,
                created_by=request.user,
                notebook_key=(request.data.get("notebook_key") or "")[:500],
                status=NotebookSession.STATUS_DISABLED,
                resource_limits=request.data.get("resource_limits") or {},
                error="Notebook execution is disabled: no isolated runtime is configured.",
            )
            return Response(
                {
                    "session": NotebookSessionSerializer(session).data,
                    "error": "Notebook execution requires an isolated worker/container runtime. "
                    "This deployment refuses to execute user code inside the Django process.",
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        session = NotebookSession.objects.create(
            project=project,
            created_by=request.user,
            notebook_key=(request.data.get("notebook_key") or "")[:500],
            status=NotebookSession.STATUS_REQUESTED,
            resource_limits=request.data.get("resource_limits") or {
                "cpu_seconds": 120,
                "memory_mb": 1024,
                "network": "disabled",
            },
        )
        return Response(
            {
                "session": NotebookSessionSerializer(session).data,
                "message": "Session queued for the isolated execution runtime.",
            },
            status=status.HTTP_202_ACCEPTED,
        )