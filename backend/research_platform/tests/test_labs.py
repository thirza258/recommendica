import io
import zipfile

from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.test import APITestCase

from research_platform.models import (
    Dataset,
    DatasetVersion,
    Experiment,
    ExperimentRun,
    NotebookSession,
    StatAnalysis,
)

from .helpers import PlatformTestCaseMixin, auth_client, make_project, make_user

CSV_DATA = """group,score,age
control,10,22
control,12,25
control,9,28
control,11,24
control,10,30
treatment,15,23
treatment,16,26
treatment,14,27
treatment,17,29
treatment,15,31
"""


class DataLabTests(PlatformTestCaseMixin, APITestCase):
    def setUp(self):
        self.user, token = make_user("data@example.com")
        self.client = auth_client(token)
        self.project = make_project(self.user, title="Data lab project")

    def _create_dataset(self, name="Experiment data"):
        response = self.client.post(
            "/api/v1/datasets/",
            {"project_id": str(self.project.id), "name": name},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return response.data["id"]

    def _upload_version(self, dataset_id, content=CSV_DATA, filename="data.csv"):
        upload = SimpleUploadedFile(filename, content.encode("utf-8"), content_type="text/csv")
        return self.client.post(
            f"/api/v1/datasets/{dataset_id}/versions/",
            {"file": upload},
            format="multipart",
        )

    def test_dataset_upload_profiles_and_versions(self):
        dataset_id = self._create_dataset()
        response = self._upload_version(dataset_id)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        version = DatasetVersion.objects.get(pk=response.data["id"])
        self.assertEqual(version.row_count, 10)
        self.assertEqual(version.column_count, 3)
        self.assertIn("columns_profile", version.schema)
        dataset = Dataset.objects.get(pk=dataset_id)
        self.assertEqual(dataset.current_version_id, version.id)

        preview = self.client.get(f"/api/v1/datasets/{dataset_id}/preview/")
        self.assertEqual(preview.status_code, status.HTTP_200_OK)
        self.assertEqual(len(preview.data["preview"]["rows"]), 10)
        self.assertEqual(preview.data["profile"]["rows"], 10)

        duplicate = self._upload_version(dataset_id)
        self.assertEqual(duplicate.status_code, status.HTTP_409_CONFLICT)

        second = self._upload_version(dataset_id, CSV_DATA + "control,13,33\n")
        self.assertEqual(second.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.data["version"], 2)

    def test_ttest_reports_assumptions_effect_size_and_limits(self):
        dataset_id = self._create_dataset()
        upload = self._upload_version(dataset_id)
        version_id = upload.data["id"]
        response = self.client.post(
            "/api/v1/analyses/",
            {
                "dataset_version_id": version_id,
                "analysis_type": "ttest",
                "variables": {"value_column": "score", "group_column": "group"},
                "configuration": {"groups": ["control", "treatment"]},
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        result = response.data["result"]
        self.assertIn("t_statistic", result["results"])
        self.assertGreater(result["results"]["p_value"], 0)
        self.assertIn("cohens_d", result["results"])
        self.assertIn("normality", result["assumptions"])
        self.assertIn("variance", result["assumptions"])
        self.assertIn("does not establish causal", result["interpretation_limits"])
        self.assertEqual(StatAnalysis.objects.count(), 1)

    def test_invalid_analysis_is_rejected(self):
        dataset_id = self._create_dataset()
        upload = self._upload_version(dataset_id)
        response = self.client.post(
            "/api/v1/analyses/",
            {
                "dataset_version_id": upload.data["id"],
                "analysis_type": "invented_test",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_correlation_and_regression(self):
        dataset_id = self._create_dataset()
        upload = self._upload_version(dataset_id)
        version_id = upload.data["id"]
        correlation = self.client.post(
            "/api/v1/analyses/",
            {
                "dataset_version_id": version_id,
                "analysis_type": "correlation",
                "variables": {"columns": ["score", "age"]},
            },
            format="json",
        )
        self.assertEqual(correlation.status_code, status.HTTP_201_CREATED)
        self.assertIn("matrix", correlation.data["result"]["results"])
        regression = self.client.post(
            "/api/v1/analyses/",
            {
                "dataset_version_id": version_id,
                "analysis_type": "linear_regression",
                "variables": {"target": "score", "predictors": ["age"]},
            },
            format="json",
        )
        self.assertEqual(regression.status_code, status.HTTP_201_CREATED, regression.data)
        self.assertIn("r_squared", regression.data["result"]["results"])
        self.assertEqual(len(regression.data["result"]["results"]["coefficients"]), 2)

    def test_experiment_runs_and_comparison(self):
        dataset_id = self._create_dataset()
        upload = self._upload_version(dataset_id)
        response = self.client.post(
            "/api/v1/experiments/",
            {
                "project_id": str(self.project.id),
                "name": "Retrieval configuration comparison",
                "dataset_version_id": upload.data["id"],
                "configuration": {
                    "analysis_type": "ttest",
                    "variables": {"value_column": "score", "group_column": "group"},
                    "configuration": {"groups": ["control", "treatment"]},
                },
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        experiment_id = response.data["id"]
        run = self.client.post(
            f"/api/v1/experiments/{experiment_id}/runs/",
            {"parameters": {"retriever": "hybrid"}, "random_seed": 42, "execute": True},
            format="json",
        )
        self.assertEqual(run.status_code, status.HTTP_201_CREATED, run.data)
        self.assertIn("p_value", run.data["metrics"])
        self.assertEqual(run.data["random_seed"], 42)
        compare = self.client.get(f"/api/v1/experiments/{experiment_id}/compare/")
        self.assertEqual(compare.status_code, status.HTTP_200_OK)
        self.assertEqual(len(compare.data["comparison"]), 1)

    def test_notebook_execution_is_refused_without_isolated_runtime(self):
        response = self.client.post(
            "/api/v1/notebooks/",
            {"project_id": str(self.project.id), "notebook_key": "analysis.ipynb"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        session = NotebookSession.objects.get()
        self.assertEqual(session.status, NotebookSession.STATUS_DISABLED)
        self.assertIn("isolated", response.data["error"])