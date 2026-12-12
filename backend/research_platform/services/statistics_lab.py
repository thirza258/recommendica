"""Data profiling and validated statistics.

Every analysis reports its dataset version, variables, assumptions, warnings
and interpretation limits.  The platform never picks a test from a model's
prose alone: the test runs on the actual data and its assumptions are checked
before the result is presented.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
from django.conf import settings
from scipy import stats
from scipy.optimize import minimize

SUPPORTED_ANALYSES = [
    "descriptive",
    "frequency",
    "correlation",
    "ttest",
    "anova",
    "chi_square",
    "nonparametric",
    "normality",
    "confidence_interval",
    "linear_regression",
    "logistic_regression",
    "power",
]


def _max_rows():
    return int(getattr(settings, "PLATFORM_STAT_MAX_ROWS", 200000))


def dataset_path(dataset_version):
    key = dataset_version.storage_key
    path = Path(key)
    if not path.is_absolute():
        path = Path(settings.MEDIA_ROOT) / key
    return path


def load_dataframe(dataset_version):
    path = dataset_path(dataset_version)
    if not path.exists():
        raise ValueError("Dataset file is missing from storage.")
    fmt = (dataset_version.format or path.suffix.lstrip(".")).lower()
    if fmt == "csv":
        frame = pd.read_csv(path)
    elif fmt in {"json", "jsonl"}:
        frame = pd.read_json(path, lines=fmt == "jsonl")
    elif fmt == "parquet":
        frame = pd.read_parquet(path)
    elif fmt in {"xlsx", "xls"}:
        try:
            frame = pd.read_excel(path)
        except ImportError as exc:
            raise ValueError("XLSX support requires openpyxl on the server.") from exc
    else:
        raise ValueError(f"Unsupported dataset format: {fmt}")
    if len(frame) > _max_rows():
        raise ValueError(
            f"Dataset has {len(frame)} rows; the analysis limit is {_max_rows()}."
        )
    frame = frame.dropna(how="all")
    if frame.empty:
        raise ValueError("Dataset contains no rows.")
    return frame


def _safe(value):
    if value is None:
        return None
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        if math.isnan(value) or math.isinf(value):
            return None
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, np.ndarray):
        return [_safe(item) for item in value.tolist()]
    if isinstance(value, dict):
        return {str(k): _safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe(item) for item in value]
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value


def profile_dataframe(frame):
    columns = []
    for name in frame.columns:
        series = frame[name]
        missing = int(series.isna().sum())
        entry = {
            "name": str(name),
            "dtype": str(series.dtype),
            "non_null": int(series.notna().sum()),
            "missing": missing,
            "missing_pct": round(missing / max(1, len(frame)) * 100, 2),
            "unique": int(series.nunique(dropna=True)),
        }
        if pd.api.types.is_numeric_dtype(series):
            numeric = series.dropna()
            if not numeric.empty:
                entry.update(
                    {
                        "mean": _safe(numeric.mean()),
                        "std": _safe(numeric.std()),
                        "min": _safe(numeric.min()),
                        "max": _safe(numeric.max()),
                        "median": _safe(numeric.median()),
                    }
                )
        else:
            entry["top_values"] = [
                {"value": str(value), "count": int(count)}
                for value, count in series.value_counts(dropna=True).head(5).items()
            ]
        columns.append(entry)
    duplicates = int(frame.duplicated().sum())
    return {
        "rows": int(len(frame)),
        "columns": int(len(frame.columns)),
        "duplicate_rows": duplicates,
        "columns_profile": columns,
        "missing_cells": int(frame.isna().sum().sum()),
    }


def preview_dataframe(frame, rows=None):
    rows = int(rows or getattr(settings, "PLATFORM_MAX_PREVIEW_ROWS", 200))
    sample = frame.head(rows).replace({np.nan: None})
    return {
        "columns": [str(column) for column in sample.columns],
        "rows": [_safe(record) for record in sample.to_dict(orient="records")],
        "truncated": len(frame) > len(sample),
        "total_rows": int(len(frame)),
    }


def _numeric(frame, columns):
    data = frame[columns].apply(pd.to_numeric, errors="coerce")
    return data.dropna()


def _require(_frame, variables, keys):
    missing = [key for key in keys if not variables.get(key)]
    if missing:
        raise ValueError(f"Missing required variable(s): {', '.join(missing)}")


def _column(frame, name):
    if name not in frame.columns:
        raise ValueError(f"Column not found: {name}")
    return frame[name]


def _normality(series):
    values = series.dropna().to_numpy(dtype=float)
    if len(values) < 3:
        return {"available": False, "reason": "Fewer than 3 observations."}
    if len(values) > 5000:
        sample = np.random.default_rng(0).choice(values, 5000, replace=False)
    else:
        sample = values
    statistic, p_value = stats.shapiro(sample)
    return {
        "available": True,
        "test": "Shapiro-Wilk",
        "statistic": _safe(statistic),
        "p_value": _safe(p_value),
        "normal_at_0_05": bool(p_value >= 0.05),
        "n": len(values),
        "note": "Shapiro-Wilk is sensitive at very large sample sizes; inspect plots as well.",
    }


def _describe_numeric(series):
    values = series.dropna()
    if values.empty:
        return {"n": 0}
    return {
        "n": int(len(values)),
        "mean": _safe(values.mean()),
        "std": _safe(values.std()),
        "median": _safe(values.median()),
        "min": _safe(values.min()),
        "q1": _safe(values.quantile(0.25)),
        "q3": _safe(values.quantile(0.75)),
        "max": _safe(values.max()),
        "skewness": _safe(values.skew()),
        "kurtosis": _safe(values.kurtosis()),
    }


def _result(dataset_version, analysis_type, variables, config, results, assumptions=None,
            warnings=None, limits=""):
    return _safe(
        {
            "analysis_type": analysis_type,
            "dataset": {
                "id": str(dataset_version.dataset_id),
                "version_id": str(dataset_version.id),
                "version": dataset_version.version,
                "format": dataset_version.format,
            },
            "variables": variables,
            "configuration": config,
            "assumptions": assumptions or {},
            "results": results,
            "warnings": warnings or [],
            "interpretation_limits": limits
            or "Statistical output describes associations in this dataset; it does not establish "
            "causal effects or scientific correctness.",
            "reproducibility": {
                "dataset_version_id": str(dataset_version.id),
                "format": dataset_version.format,
                "analysis_type": analysis_type,
            },
        }
    )


def run_analysis(dataset_version, analysis_type, variables=None, config=None):
    variables = variables or {}
    config = config or {}
    frame = load_dataframe(dataset_version)
    if analysis_type not in SUPPORTED_ANALYSES:
        raise ValueError(
            f"Unsupported analysis type '{analysis_type}'. Supported: {', '.join(SUPPORTED_ANALYSES)}"
        )

    if analysis_type == "descriptive":
        columns = variables.get("columns") or list(
            frame.select_dtypes(include=[np.number]).columns
        )
        if not columns:
            raise ValueError("No numeric columns are available for descriptive statistics.")
        results = {str(column): _describe_numeric(_column(frame, column)) for column in columns}
        return _result(dataset_version, analysis_type, variables, config, results)

    if analysis_type == "frequency":
        column = variables.get("column")
        _require(frame, variables, ["column"])
        counts = _column(frame, column).value_counts(dropna=False)
        results = {
            "values": [
                {"value": str(value), "count": int(count), "percent": round(count / len(frame) * 100, 2)}
                for value, count in counts.items()
            ]
        }
        return _result(dataset_version, analysis_type, variables, config, results)

    if analysis_type == "correlation":
        columns = variables.get("columns") or list(frame.select_dtypes(include=[np.number]).columns)
        if len(columns) < 2:
            raise ValueError("At least two numeric columns are required for correlation.")
        method = config.get("method", "pearson")
        data = _numeric(frame, columns)
        if len(data) < 3:
            raise ValueError("At least three complete observations are required.")
        matrix = data.corr(method=method)
        p_values = {}
        for left in columns:
            p_values[left] = {}
            for right in columns:
                if left == right:
                    p_values[left][right] = 0.0
                    continue
                if method == "spearman":
                    _, p_value = stats.spearmanr(data[left], data[right])
                else:
                    _, p_value = stats.pearsonr(data[left], data[right])
                p_values[left][right] = _safe(p_value)
        return _result(
            dataset_version,
            analysis_type,
            variables,
            config,
            {
                "method": method,
                "matrix": {str(key): {str(k): _safe(v) for k, v in row.items()} for key, row in matrix.to_dict().items()},
                "p_values": p_values,
                "n": int(len(data)),
            },
        )

    if analysis_type == "ttest":
        return _ttest(dataset_version, frame, variables, config)

    if analysis_type == "anova":
        return _anova(dataset_version, frame, variables, config)

    if analysis_type == "chi_square":
        return _chi_square(dataset_version, frame, variables, config)

    if analysis_type == "nonparametric":
        return _nonparametric(dataset_version, frame, variables, config)

    if analysis_type == "normality":
        _require(frame, variables, ["column"])
        series = pd.to_numeric(_column(frame, variables["column"]), errors="coerce").dropna()
        return _result(
            dataset_version, analysis_type, variables, config, _normality(series)
        )

    if analysis_type == "confidence_interval":
        _require(frame, variables, ["column"])
        series = pd.to_numeric(_column(frame, variables["column"]), errors="coerce").dropna()
        if len(series) < 2:
            raise ValueError("At least two observations are required.")
        confidence = float(config.get("confidence", 0.95))
        mean = series.mean()
        standard_error = series.std(ddof=1) / math.sqrt(len(series))
        critical = stats.t.ppf(1 - (1 - confidence) / 2, len(series) - 1)
        return _result(
            dataset_version,
            analysis_type,
            variables,
            config,
            {
                "n": int(len(series)),
                "mean": _safe(mean),
                "std": _safe(series.std(ddof=1)),
                "standard_error": _safe(standard_error),
                "confidence_level": confidence,
                "lower": _safe(mean - critical * standard_error),
                "upper": _safe(mean + critical * standard_error),
                "method": "Student t interval",
            },
            assumptions={"normality": _normality(series)},
            warnings=[]
            if len(series) >= 30
            else ["Small sample: the t interval assumes an approximately normal population."],
        )

    if analysis_type == "linear_regression":
        return _linear_regression(dataset_version, frame, variables, config)

    if analysis_type == "logistic_regression":
        return _logistic_regression(dataset_version, frame, variables, config)

    if analysis_type == "power":
        return _power(dataset_version, variables, config)

    raise ValueError("Unhandled analysis type")


def _ttest(dataset_version, frame, variables, config):
    group_column = variables.get("group_column")
    value_column = variables.get("value_column")
    columns = variables.get("columns")
    paired = bool(config.get("paired", False))
    warnings = []
    assumptions = {}
    if group_column:
        _require(frame, variables, ["group_column", "value_column"])
        value = pd.to_numeric(_column(frame, value_column), errors="coerce")
        group = _column(frame, group_column).astype(str)
        data = pd.DataFrame({"value": value, "group": group}).dropna()
        groups = [str(item) for item in (config.get("groups") or data["group"].unique()[:2])]
        samples = [data.loc[data["group"] == item, "value"] for item in groups]
        if len(samples) != 2:
            raise ValueError("Exactly two groups are required for a t-test.")
        if any(len(sample) < 2 for sample in samples):
            raise ValueError("Each group needs at least two observations.")
        normality = [_normality(sample) for sample in samples]
        levene_stat, levene_p = stats.levene(*samples)
        equal_var = levene_p >= 0.05
        statistic, p_value = stats.ttest_ind(
            samples[0], samples[1], equal_var=equal_var
        )
        dof = len(samples[0]) + len(samples[1]) - 2
        if not equal_var:
            variance_term = (
                samples[0].var(ddof=1) / len(samples[0])
                + samples[1].var(ddof=1) / len(samples[1])
            )
            denominator = (
                (samples[0].var(ddof=1) / len(samples[0])) ** 2 / (len(samples[0]) - 1)
                + (samples[1].var(ddof=1) / len(samples[1])) ** 2 / (len(samples[1]) - 1)
            )
            dof = variance_term**2 / denominator if denominator else dof
        pooled_std = math.sqrt(
            ((len(samples[0]) - 1) * samples[0].var(ddof=1)
             + (len(samples[1]) - 1) * samples[1].var(ddof=1)) / dof
        )
        effect = (samples[0].mean() - samples[1].mean()) / pooled_std if pooled_std else None
        standard_error = math.sqrt(
            samples[0].var(ddof=1) / len(samples[0]) + samples[1].var(ddof=1) / len(samples[1])
        )
        critical = stats.t.ppf(0.975, dof)
        difference = samples[0].mean() - samples[1].mean()
        results = {
            "test": "Welch t-test" if not equal_var else "Student t-test",
            "groups": groups,
            "n": [int(len(sample)) for sample in samples],
            "means": [_safe(sample.mean()) for sample in samples],
            "standard_deviations": [_safe(sample.std(ddof=1)) for sample in samples],
            "difference": _safe(difference),
            "t_statistic": _safe(statistic),
            "degrees_of_freedom": dof,
            "p_value": _safe(p_value),
            "cohens_d": _safe(effect),
            "difference_95_ci": [
                _safe(difference - critical * standard_error),
                _safe(difference + critical * standard_error),
            ],
        }
        assumptions = {
            "normality": normality,
            "variance": {
                "test": "Levene",
                "statistic": _safe(levene_stat),
                "p_value": _safe(levene_p),
                "equal_variance_at_0_05": bool(equal_var),
            },
        }
        if not all(item.get("normal_at_0_05", False) for item in normality if item.get("available")):
            warnings.append(
                "Normality was rejected for at least one group; consider a Mann-Whitney U test "
                "and inspect distributions."
            )
        if not equal_var:
            warnings.append("Unequal variances detected; Welch correction applied.")
        return _result(dataset_version, "ttest", variables, config, results, assumptions, warnings)

    if not columns or len(columns) != 2:
        raise ValueError("Provide two numeric columns or a value and group column.")
    left = pd.to_numeric(_column(frame, columns[0]), errors="coerce")
    right = pd.to_numeric(_column(frame, columns[1]), errors="coerce")
    data = pd.DataFrame({"left": left, "right": right}).dropna()
    if len(data) < 3:
        raise ValueError("At least three paired observations are required.")
    if paired:
        statistic, p_value = stats.ttest_rel(data["left"], data["right"])
        difference = (data["left"] - data["right"])
        effect = difference.mean() / difference.std(ddof=1) if difference.std(ddof=1) else None
        test = "Paired t-test"
    else:
        statistic, p_value = stats.ttest_ind(data["left"], data["right"], equal_var=False)
        pooled = math.sqrt((data["left"].var(ddof=1) + data["right"].var(ddof=1)) / 2)
        effect = (data["left"].mean() - data["right"].mean()) / pooled if pooled else None
        test = "Welch t-test (two columns)"
    return _result(
        dataset_version,
        "ttest",
        variables,
        config,
        {
            "test": test,
            "n": int(len(data)),
            "means": [_safe(data["left"].mean()), _safe(data["right"].mean())],
            "t_statistic": _safe(statistic),
            "p_value": _safe(p_value),
            "cohens_d": _safe(effect),
        },
        assumptions={"normality": [_normality(data["left"]), _normality(data["right"])]},
    )


def _anova(dataset_version, frame, variables, config):
    _require(frame, variables, ["value_column", "group_column"])
    value = pd.to_numeric(_column(frame, variables["value_column"]), errors="coerce")
    group = _column(frame, variables["group_column"]).astype(str)
    data = pd.DataFrame({"value": value, "group": group}).dropna()
    groups = [sample["value"] for _, sample in data.groupby("group") if len(sample) >= 2]
    if len(groups) < 2:
        raise ValueError("At least two groups with two observations each are required.")
    statistic, p_value = stats.f_oneway(*groups)
    grand_mean = data["value"].mean()
    ss_between = sum(len(sample) * (sample.mean() - grand_mean) ** 2 for sample in groups)
    ss_total = ((data["value"] - grand_mean) ** 2).sum()
    eta_squared = ss_between / ss_total if ss_total else None
    levene_stat, levene_p = stats.levene(*groups)
    warnings = []
    if levene_p < 0.05:
        warnings.append("Variances differ across groups; consider Welch ANOVA or a nonparametric test.")
    return _result(
        dataset_version,
        "anova",
        variables,
        config,
        {
            "test": "One-way ANOVA",
            "groups": [str(name) for name, _ in data.groupby("group")],
            "n": [int(len(sample)) for sample in groups],
            "f_statistic": _safe(statistic),
            "p_value": _safe(p_value),
            "eta_squared": _safe(eta_squared),
        },
        assumptions={
            "variance": {
                "test": "Levene",
                "statistic": _safe(levene_stat),
                "p_value": _safe(levene_p),
            },
            "normality": [_normality(sample) for sample in groups],
        },
        warnings=warnings,
        limits="ANOVA reports an omnibus difference; it does not identify which groups differ. "
        "Post-hoc tests are not applied automatically.",
    )


def _chi_square(dataset_version, frame, variables, config):
    _require(frame, variables, ["row_column", "column_column"])
    table = pd.crosstab(
        _column(frame, variables["row_column"]),
        _column(frame, variables["column_column"]),
    )
    if table.shape[0] < 2 or table.shape[1] < 2:
        raise ValueError("Each variable needs at least two categories.")
    statistic, p_value, dof, expected = stats.chi2_contingency(table)
    n = table.values.sum()
    cramers_v = math.sqrt(statistic / (n * (min(table.shape) - 1))) if n else None
    warnings = []
    if (expected < 5).any():
        warnings.append(
            "Some expected cell counts are below 5; the chi-square approximation may be unreliable."
        )
    return _result(
        dataset_version,
        "chi_square",
        variables,
        config,
        {
            "test": "Pearson chi-square",
            "contingency_table": {
                str(row): {str(col): int(value) for col, value in table.loc[row].items()}
                for row in table.index
            },
            "chi2_statistic": _safe(statistic),
            "degrees_of_freedom": int(dof),
            "p_value": _safe(p_value),
            "cramers_v": _safe(cramers_v),
            "n": int(n),
            "expected_below_5": int((expected < 5).sum()),
        },
        warnings=warnings,
    )


def _nonparametric(dataset_version, frame, variables, config):
    test = config.get("test", "mann_whitney")
    if test == "wilcoxon":
        columns = variables.get("columns") or []
        if len(columns) != 2:
            raise ValueError("Wilcoxon requires two paired columns.")
        left = pd.to_numeric(_column(frame, columns[0]), errors="coerce")
        right = pd.to_numeric(_column(frame, columns[1]), errors="coerce")
        data = pd.DataFrame({"left": left, "right": right}).dropna()
        statistic, p_value = stats.wilcoxon(data["left"], data["right"])
        n = len(data)
    else:
        _require(frame, variables, ["value_column", "group_column"])
        value = pd.to_numeric(_column(frame, variables["value_column"]), errors="coerce")
        group = _column(frame, variables["group_column"]).astype(str)
        data = pd.DataFrame({"value": value, "group": group}).dropna()
        groups = [sample["value"] for _, sample in data.groupby("group") if len(sample) >= 2]
        if test == "kruskal":
            statistic, p_value = stats.kruskal(*groups)
        else:
            if len(groups) != 2:
                raise ValueError("Mann-Whitney requires exactly two groups.")
            statistic, p_value = stats.mannwhitneyu(groups[0], groups[1], alternative="two-sided")
        n = len(data)
    return _result(
        dataset_version,
        "nonparametric",
        variables,
        config,
        {
            "test": test,
            "statistic": _safe(statistic),
            "p_value": _safe(p_value),
            "n": int(n),
        },
        assumptions={"distribution_free": True},
        limits="Nonparametric tests compare ranks; they do not estimate an effect size unless "
        "one is computed separately.",
    )


def _linear_regression(dataset_version, frame, variables, config):
    target = variables.get("target")
    predictors = variables.get("predictors") or []
    if not target or not predictors:
        raise ValueError("Provide a target and at least one predictor.")
    data = frame[[target, *predictors]].apply(pd.to_numeric, errors="coerce").dropna()
    if len(data) < len(predictors) + 3:
        raise ValueError("Not enough complete observations for this regression.")
    y = data[target].to_numpy(dtype=float)
    X = data[predictors].to_numpy(dtype=float)
    design = np.column_stack([np.ones(len(X)), X])
    beta, *_ = np.linalg.lstsq(design, y, rcond=None)
    predictions = design @ beta
    residuals = y - predictions
    ss_res = float(np.sum(residuals**2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r_squared = 1 - ss_res / ss_tot if ss_tot else None
    n, p = design.shape
    adj_r_squared = (
        1 - (1 - r_squared) * (n - 1) / (n - p) if r_squared is not None and n > p else None
    )
    sigma2 = ss_res / max(1, n - p)
    try:
        covariance = sigma2 * np.linalg.inv(design.T @ design)
        standard_errors = np.sqrt(np.diag(covariance))
    except np.linalg.LinAlgError:
        standard_errors = np.full(p, np.nan)
    t_values = beta / standard_errors
    p_values = 2 * (1 - stats.t.cdf(np.abs(t_values), df=max(1, n - p)))
    correlations = data[predictors].corr()
    warnings = []
    high_correlations = []
    for left in predictors:
        for right in predictors:
            if left < right and abs(correlations.loc[left, right]) >= 0.8:
                high_correlations.append([left, right, _safe(correlations.loc[left, right])])
    if high_correlations:
        warnings.append("Strong predictor correlation detected; coefficients may be unstable.")
    if n < 30:
        warnings.append("Small sample; asymptotic standard errors may be unreliable.")
    return _result(
        dataset_version,
        "linear_regression",
        variables,
        config,
        {
            "n": int(n),
            "r_squared": _safe(r_squared),
            "adjusted_r_squared": _safe(adj_r_squared),
            "residual_std_error": _safe(math.sqrt(sigma2)),
            "coefficients": [
                {
                    "term": "intercept" if index == 0 else predictors[index - 1],
                    "estimate": _safe(beta[index]),
                    "std_error": _safe(standard_errors[index]),
                    "t": _safe(t_values[index]),
                    "p_value": _safe(p_values[index]),
                }
                for index in range(p)
            ],
            "predictor_correlations": {
                str(left): {str(right): _safe(correlations.loc[left, right]) for right in predictors}
                for left in predictors
            },
        },
        assumptions={
            "residual_normality": _normality(pd.Series(residuals)),
            "observations": int(n),
        },
        warnings=warnings,
        limits="Regression describes conditional associations in this dataset. It does not "
        "establish causality; unmeasured confounding and model misspecification are not excluded.",
    )


def _logistic_regression(dataset_version, frame, variables, config):
    target = variables.get("target")
    predictors = variables.get("predictors") or []
    if not target or not predictors:
        raise ValueError("Provide a binary target and at least one predictor.")
    data = frame[[target, *predictors]].apply(pd.to_numeric, errors="coerce").dropna()
    values = data[target].unique()
    if len(values) != 2:
        raise ValueError("Logistic regression requires a binary target.")
    y = (data[target] == sorted(values)[1]).to_numpy(dtype=float)
    raw_x = data[predictors].to_numpy(dtype=float)
    means = raw_x.mean(axis=0)
    stds = raw_x.std(axis=0)
    stds[stds == 0] = 1
    standardized = (raw_x - means) / stds
    design = np.column_stack([np.ones(len(standardized)), standardized])

    def negative_log_likelihood(beta):
        eta = design @ beta
        return float(np.sum(np.logaddexp(0, eta) - y * eta))

    result = minimize(negative_log_likelihood, np.zeros(design.shape[1]), method="BFGS")
    beta = result.x
    eta = design @ beta
    probabilities = 1 / (1 + np.exp(-eta))
    weights = probabilities * (1 - probabilities)
    hessian = design.T @ (weights[:, None] * design)
    try:
        covariance = np.linalg.inv(hessian)
        standard_errors = np.sqrt(np.diag(covariance))
    except np.linalg.LinAlgError:
        standard_errors = np.full(design.shape[1], np.nan)
    z_values = beta / standard_errors
    p_values = 2 * (1 - stats.norm.cdf(np.abs(z_values)))
    null_probability = y.mean()
    null_log_likelihood = float(
        np.sum(y * np.log(null_probability) + (1 - y) * np.log(1 - null_probability))
    )
    pseudo_r2 = 1 - negative_log_likelihood(beta) / null_log_likelihood if null_log_likelihood else None
    positives = y.sum()
    negatives = len(y) - positives
    if positives and negatives:
        ranks = stats.rankdata(probabilities)
        auc = (ranks[y == 1].sum() - positives * (positives + 1) / 2) / (positives * negatives)
    else:
        auc = None
    accuracy = float(np.mean((probabilities >= 0.5) == y))
    return _result(
        dataset_version,
        "logistic_regression",
        variables,
        config,
        {
            "n": int(len(y)),
            "events": int(positives),
            "pseudo_r_squared": _safe(pseudo_r2),
            "auc": _safe(auc),
            "accuracy_at_0_5": _safe(accuracy),
            "converged": bool(result.success),
            "coefficients": [
                {
                    "term": "intercept" if index == 0 else f"{predictors[index - 1]} (standardized)",
                    "estimate": _safe(beta[index]),
                    "std_error": _safe(standard_errors[index]),
                    "z": _safe(z_values[index]),
                    "p_value": _safe(p_values[index]),
                    "odds_ratio": _safe(math.exp(beta[index])) if abs(beta[index]) < 700 else None,
                }
                for index in range(design.shape[1])
            ],
        },
        assumptions={
            "events_per_predictor": round(min(positives, negatives) / len(predictors), 2),
            "note": "Predictors are standardized before estimation; odds ratios are per one "
            "standard deviation for continuous predictors.",
        },
        warnings=[
            "Maximum-likelihood logistic regression assumes independent observations and "
            "no perfect separation; inspect convergence and cell counts."
        ],
        limits="Associations are conditional on the included predictors; causal interpretation "
        "requires a design that supports it.",
    )


def _power(dataset_version, variables, config):
    effect = float(config.get("effect_size", 0.5))
    alpha = float(config.get("alpha", 0.05))
    power = float(config.get("power", 0.8))
    two_sided = bool(config.get("two_sided", True))
    test = config.get("test", "two_sample")
    if effect <= 0:
        raise ValueError("Effect size must be positive.")
    z_alpha = stats.norm.ppf(1 - alpha / (2 if two_sided else 1))
    z_beta = stats.norm.ppf(power)
    if test == "one_sample":
        n = ((z_alpha + z_beta) / effect) ** 2
        result = {"required_n": int(math.ceil(n))}
    else:
        n_per_group = 2 * ((z_alpha + z_beta) / effect) ** 2
        result = {
            "required_n_per_group": int(math.ceil(n_per_group)),
            "required_total_n": int(math.ceil(n_per_group) * 2),
        }
    result.update(
        {
            "test": test,
            "effect_size": effect,
            "alpha": alpha,
            "power": power,
            "method": "Normal approximation; verify with simulation for small samples.",
        }
    )
    return _result(
        dataset_version,
        "power",
        variables,
        config,
        result,
        limits="Power calculations are design-time approximations, not results from your data.",
    )