# Data Lab module

**Specification:** `docs/ADVANCED_PRD.md` §5 (Data Lab)
**Code:** `backend/research_platform/services/statistics_lab.py`, `views/lab_views.py`
**Models:** `Dataset`, `DatasetVersion`, `StatAnalysis`

## Implemented

- Dataset creation and immutable version uploads (CSV, JSON, Parquet; XLSX when `openpyxl` is
  installed).
- SHA-256 duplicate detection per dataset; private storage keys; row/column counts and schema
  profiling.
- Preview (bounded rows), column profile, missing-value counts and duplicate-row counts.
- Analyses: descriptive, frequency, correlation (Pearson/Spearman), t-test (Student/Welch/paired),
  ANOVA, chi-square, nonparametric (Mann-Whitney/Kruskal/Wilcoxon), normality, confidence interval,
  linear regression, logistic regression and power.
- Assumption checks (Shapiro-Wilk, Levene, expected cell counts, predictor correlation), warnings,
  effect sizes, interpretation limits and reproducibility metadata persisted in `StatAnalysis`.

## API

`GET/POST datasets/`, detail, `GET/POST datasets/{id}/versions/`, `preview/`, `profile/`,
`GET/POST analyses/`, `GET data-analysis/`.

## Limitations

- No interactive cleaning/transformation/filter UI; data preparation is done before upload or in
  code.
- No chart studio yet; results are tables/JSON.
- Logistic regression uses standardised predictors and maximum likelihood; separation and sparse
  cells are warned, not automatically corrected.
- XLSX depends on an optional package.