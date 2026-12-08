#!/usr/bin/env python3
"""Audit residual WESAD/HHISS separation in the GASI research tokens."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp, wasserstein_distance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import RobustScaler

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from stress_detection.features.tokenization import (  # noqa: E402
    MODEL_INPUT_COLUMNS,
    model_input_matrix,
)


def _relative(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tokens",
        type=Path,
        default=REPO_ROOT / "Datasets/processed/research_v2/tokens_5s.parquet",
    )
    parser.add_argument(
        "--report", type=Path, default=REPO_ROOT / "reports/gasi/domain_audit.json"
    )
    parser.add_argument(
        "--feature-table",
        type=Path,
        default=REPO_ROOT / "reports/gasi/domain_feature_shift.csv",
    )
    args = parser.parse_args()
    for name in ("tokens", "report", "feature_table"):
        value = getattr(args, name)
        setattr(args, name, value if value.is_absolute() else REPO_ROOT / value)

    tokens = pd.read_parquet(args.tokens).reset_index(drop=True)
    domains = sorted(tokens["dataset"].astype(str).unique())
    if len(domains) != 2:
        raise ValueError(f"Domain audit requires exactly two datasets; found {domains}")

    matrix = model_input_matrix(tokens)
    transformed = pd.DataFrame(matrix, columns=MODEL_INPUT_COLUMNS)
    left_mask = tokens["dataset"].astype(str).eq(domains[0]).to_numpy()
    feature_rows: list[dict] = []
    for feature in MODEL_INPUT_COLUMNS:
        left = transformed.loc[left_mask, feature].to_numpy(dtype=float)
        right = transformed.loc[~left_mask, feature].to_numpy(dtype=float)
        pooled_iqr = float(
            np.quantile(transformed[feature], 0.75)
            - np.quantile(transformed[feature], 0.25)
        )
        pooled_scale = max(pooled_iqr, float(np.std(transformed[feature])), 1e-6)
        feature_rows.append(
            {
                "feature": feature,
                f"{domains[0]}_median": float(np.median(left)),
                f"{domains[1]}_median": float(np.median(right)),
                "median_gap_in_pooled_scale": float(
                    abs(np.median(left) - np.median(right)) / pooled_scale
                ),
                "wasserstein_distance": float(wasserstein_distance(left, right)),
                "ks_statistic": float(ks_2samp(left, right).statistic),
            }
        )
    feature_table = pd.DataFrame(feature_rows).sort_values(
        "ks_statistic", ascending=False
    )

    target = tokens["dataset"].astype(str).eq(domains[1]).astype(int).to_numpy()
    groups = tokens["subject_id"].astype(str).to_numpy()
    folds = min(5, tokens["subject_id"].nunique())
    splitter = GroupKFold(n_splits=folds)
    probabilities = np.zeros(len(tokens), dtype=float)
    for train_index, test_index in splitter.split(matrix, target, groups):
        estimator = make_pipeline(
            RobustScaler(),
            LogisticRegression(class_weight="balanced", max_iter=2000, random_state=42),
        )
        estimator.fit(matrix[train_index], target[train_index])
        probabilities[test_index] = estimator.predict_proba(matrix[test_index])[:, 1]
    predicted = (probabilities >= 0.5).astype(int)

    label_distribution = (
        tokens.groupby("dataset", observed=True)["label"]
        .value_counts(normalize=True)
        .rename("fraction")
        .reset_index()
    )
    quality = (
        tokens.groupby("dataset", observed=True)["q_overall"]
        .agg(["count", "mean", "median", "min"])
        .reset_index()
        .to_dict(orient="records")
    )
    report = {
        "tokens": _relative(args.tokens),
        "domains": domains,
        "rows": int(len(tokens)),
        "subjects": int(tokens["subject_id"].nunique()),
        "source_predictability_subject_grouped": {
            "accuracy": float(accuracy_score(target, predicted)),
            "balanced_accuracy": float(balanced_accuracy_score(target, predicted)),
            "roc_auc": float(roc_auc_score(target, probabilities)),
            "interpretation": "0.5 is chance; higher values mean residual dataset signatures remain.",
        },
        "label_distribution": label_distribution.to_dict(orient="records"),
        "quality_by_dataset": quality,
        "largest_feature_shifts": feature_table.head(8).to_dict(orient="records"),
        "feature_table": _relative(args.feature_table),
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.feature_table.parent.mkdir(parents=True, exist_ok=True)
    feature_table.to_csv(args.feature_table, index=False)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
