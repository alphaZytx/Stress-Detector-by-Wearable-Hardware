"""Reproduce the calibrated primary model's nested subject-held-out metrics."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, roc_auc_score
from sklearn.model_selection import GridSearchCV, GroupKFold, LeaveOneGroupOut

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from stress_detection.features.calibration import (  # noqa: E402
    GSR_RELATIVE_FEATURES,
    HR_RELATIVE_FEATURES,
)
from stress_detection.service.features.schema import FEATURE_COLUMNS  # noqa: E402


PARAM_GRID = {
    "max_depth": [None, 16],
    "max_features": [0.5, 0.8, 1.0],
    "min_samples_leaf": [1, 2, 4],
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def calibrated_dataset(
    features_path: Path,
    sensors_path: Path,
    calibration_seconds: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    features = pd.read_parquet(features_path).copy()
    sensors = pd.read_parquet(sensors_path).copy()
    drop_indices: list[int] = []

    for subject_id, subject_indices in features.groupby("subject_id").groups.items():
        resting = sensors[
            sensors["subject_id"].eq(subject_id) & sensors["label"].eq("baseline")
        ].sort_values("timestamp_ms").head(calibration_seconds)
        if len(resting) < calibration_seconds:
            raise ValueError(f"{subject_id} has fewer than {calibration_seconds} calibration rows")
        valid_hr = resting.loc[resting["bpm_valid"].astype(bool), "bpm"].dropna()
        if len(valid_hr) < int(0.8 * calibration_seconds):
            raise ValueError(f"{subject_id} has insufficient valid calibration HR")

        rows = list(subject_indices)
        features.loc[rows, list(HR_RELATIVE_FEATURES)] /= float(valid_hr.mean())
        features.loc[rows, list(GSR_RELATIVE_FEATURES)] /= float(resting["gsr"].mean())
        features.loc[rows, "temp_mean"] -= float(resting["temp_c"].mean())
        calibration_end = int(resting["timestamp_ms"].iloc[-1])
        covered = features.loc[rows, "window_end_ms"].le(calibration_end)
        drop_indices.extend(features.loc[rows].index[covered].tolist())

    features = features.drop(index=drop_indices).reset_index(drop=True)
    return (
        features[FEATURE_COLUMNS].to_numpy(dtype=float),
        features["label"].map({"baseline": 0, "stress": 1}).to_numpy(dtype=int),
        features["subject_id"].astype(str).to_numpy(),
    )


def nested_loso(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    *,
    n_estimators: int,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    probabilities = np.zeros(len(y), dtype=float)
    folds: list[dict[str, object]] = []
    outer = LeaveOneGroupOut()

    for fold, (train, test) in enumerate(outer.split(X, y, groups), start=1):
        search = GridSearchCV(
            ExtraTreesClassifier(
                n_estimators=n_estimators,
                class_weight="balanced",
                n_jobs=-1,
                random_state=42,
            ),
            PARAM_GRID,
            cv=GroupKFold(n_splits=4),
            scoring="f1_macro",
            n_jobs=-1,
            refit=True,
        )
        search.fit(X[train], y[train], groups=groups[train])
        probabilities[test] = search.best_estimator_.predict_proba(X[test])[:, 1]
        prediction = probabilities[test] >= 0.5
        subject = str(groups[test][0])
        record = {
            "subject_id": subject,
            "accuracy": float(accuracy_score(y[test], prediction)),
            "macro_f1": float(f1_score(y[test], prediction, average="macro")),
            "best_params": search.best_params_,
        }
        folds.append(record)
        print(
            f"{fold:02d}/{len(np.unique(groups))} {subject}: "
            f"accuracy={record['accuracy']:.4f} macro_f1={record['macro_f1']:.4f}",
            flush=True,
        )

    prediction = probabilities >= 0.5
    metrics = {
        "accuracy": float(accuracy_score(y, prediction)),
        "macro_f1": float(f1_score(y, prediction, average="macro")),
        "stress_f1": float(f1_score(y, prediction, pos_label=1)),
        "roc_auc": float(roc_auc_score(y, probabilities)),
        "confusion_matrix": confusion_matrix(y, prediction, labels=[0, 1]).tolist(),
    }
    return metrics, folds


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--features",
        type=Path,
        default=REPO_ROOT / "Datasets/processed/wesad_features_30s.parquet",
    )
    parser.add_argument(
        "--sensors",
        type=Path,
        default=REPO_ROOT / "Datasets/processed/wesad_sensors_1hz.parquet",
    )
    parser.add_argument(
        "--artifact",
        type=Path,
        default=REPO_ROOT / "data/models/personalized_extra_trees_wesad_v3.joblib",
    )
    parser.add_argument("--calibration-seconds", type=int, default=120)
    parser.add_argument("--n-estimators", type=int, default=250)
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "reports/primary_model_accuracy.json",
    )
    parser.add_argument("--no-write", action="store_true")
    args = parser.parse_args()

    X, y, groups = calibrated_dataset(
        args.features, args.sensors, args.calibration_seconds
    )
    metrics, folds = nested_loso(X, y, groups, n_estimators=args.n_estimators)
    report = {
        "evaluated_at": date.today().isoformat(),
        "model": args.artifact.stem,
        "artifact": str(args.artifact.relative_to(REPO_ROOT)),
        "protocol": "nested_leave_one_subject_out",
        "inner_selection": "GroupKFold(4) on outer-training subjects only; scoring=f1_macro",
        "calibration_seconds": args.calibration_seconds,
        "calibration_windows_excluded": True,
        "threshold": 0.5,
        "subjects": int(len(np.unique(groups))),
        "windows": int(len(y)),
        "class_counts": {
            "baseline": int((y == 0).sum()),
            "stress": int((y == 1).sum()),
        },
        "metrics": metrics,
        "folds": folds,
        "inputs_sha256": {
            str(args.features.relative_to(REPO_ROOT)): sha256(args.features),
            str(args.sensors.relative_to(REPO_ROOT)): sha256(args.sensors),
            str(args.artifact.relative_to(REPO_ROOT)): sha256(args.artifact),
        },
        "scope_note": (
            "Public WESAD validation only; not physical-wearable, cross-dataset, "
            "clinical, or external validation."
        ),
    }
    print(json.dumps(report["metrics"], indent=2))
    if not args.no_write:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n")
        print(f"Saved {args.output}")


if __name__ == "__main__":
    main()
