# Experiment Lab module

**Specification:** `docs/ADVANCED_PRD.md` §5 (Experiment Lab, notebooks, reproducibility)
**Code:** `backend/research_platform/views/lab_views.py`, `services/statistics_lab.py`
**Models:** `Experiment`, `ExperimentRun`, `NotebookSession`

## Implemented

- Experiments linked to an immutable dataset version and project.
- Runs record parameters, metrics, environment, code version, random seed, artifacts, status and
  timestamps.
- A run may execute a configured statistical analysis (the only server-side execution path) and
  merge its output into metrics.
- Comparison endpoint returns runs, metric/parameter keys and per-run records; different dataset
  versions are displayed, not pooled.
- Notebook sessions: request API exists; execution is refused (`503`) unless an isolated runtime is
  explicitly enabled. Refused sessions are recorded as `disabled`.

## API

`GET/POST experiments/`, detail, `GET/POST experiments/{id}/runs/`, `compare/`,
`GET/POST notebooks/`.

## Limitations

- No MLflow integration or model registry.
- No notebook execution runtime; no package policy, quotas or cancellation implementation.
- No artifact upload endpoint yet; artifact metadata can be recorded on a run.
- Experiment execution is limited to the configured analysis, not arbitrary training code.