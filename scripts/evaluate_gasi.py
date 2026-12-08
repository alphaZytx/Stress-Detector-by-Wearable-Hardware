#!/usr/bin/env python3
"""Evaluate the frozen GASI anchor on its subject-held-out validation split."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, roc_auc_score
from torch.utils.data import DataLoader

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from stress_detection.models.domain_training import (  # noqa: E402
    RobustNormalizer,
    TemporalSequenceDataset,
)
from stress_detection.models.gasi import load_gasi_artifact  # noqa: E402
from stress_detection.models.gasi import personal_residual_features  # noqa: E402
from stress_detection.models.personal_memory import GuardedPersonalMemory  # noqa: E402
from stress_detection.models.temporal_encoder import GasiTemporalNet  # noqa: E402


def metrics(target: np.ndarray, probability: np.ndarray) -> dict[str, float | int | None]:
    predicted = (probability >= 0.5).astype(int)
    result = {
        "samples": int(len(target)),
        "accuracy": float(accuracy_score(target, predicted)),
        "balanced_accuracy": (
            float(balanced_accuracy_score(target, predicted))
            if len(np.unique(target)) == 2
            else None
        ),
        "macro_f1": float(
            f1_score(target, predicted, labels=[0, 1], average="macro", zero_division=0)
        ),
        "brier": float(np.mean((probability - target) ** 2)),
    }
    result["roc_auc"] = (
        float(roc_auc_score(target, probability))
        if len(np.unique(target)) == 2
        else None
    )
    return result


def mc_predict(
    model: GasiTemporalNet,
    dataset: TemporalSequenceDataset,
    *,
    temperature: float,
    passes: int = 8,
    batch_size: int = 512,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Match the runtime's MC-dropout probability and uncertainty calculation."""

    loader = DataLoader(dataset, batch_size=batch_size, shuffle=False)
    targets: list[np.ndarray] = []
    means: list[np.ndarray] = []
    uncertainties: list[np.ndarray] = []
    model.train()
    with torch.no_grad():
        for sequence, mask, target, _ in loader:
            draws = []
            for _ in range(passes):
                draws.append(
                    torch.sigmoid(model(sequence, mask) / max(temperature, 1e-3))
                    .cpu()
                    .numpy()
                )
            distribution = np.vstack(draws)
            mean = distribution.mean(axis=0)
            variance = distribution.var(axis=0)
            entropy = -(
                mean * np.log(np.maximum(mean, 1e-8))
                + (1.0 - mean) * np.log(np.maximum(1.0 - mean, 1e-8))
            ) / np.log(2.0)
            targets.append(target.cpu().numpy())
            means.append(mean)
            uncertainties.append(np.clip(0.65 * entropy + 4.0 * variance, 0.0, 1.0))
    model.eval()
    return np.concatenate(targets), np.concatenate(means), np.concatenate(uncertainties)


def expected_calibration_error(
    target: np.ndarray, probability: np.ndarray, bins: int = 10
) -> float:
    confidence = np.maximum(probability, 1.0 - probability)
    correct = ((probability >= 0.5).astype(int) == target).astype(float)
    edges = np.linspace(0.5, 1.0, bins + 1)
    error = 0.0
    for lower, upper in zip(edges[:-1], edges[1:]):
        included = (confidence >= lower) & (
            confidence <= upper if upper == 1.0 else confidence < upper
        )
        if np.any(included):
            error += float(np.mean(included)) * abs(
                float(np.mean(correct[included])) - float(np.mean(confidence[included]))
            )
    return error


def _relative(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", type=Path, default=REPO_ROOT / "data/models/gasi_v1.pt")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=REPO_ROOT / "Datasets/processed/research_v2",
    )
    parser.add_argument(
        "--report", type=Path, default=REPO_ROOT / "reports/gasi/evaluation_summary.json"
    )
    parser.add_argument(
        "--predictions",
        type=Path,
        default=REPO_ROOT / "reports/gasi/validation_predictions.csv",
    )
    args = parser.parse_args()
    for name in ("artifact", "data_dir", "report", "predictions"):
        value = getattr(args, name)
        setattr(args, name, value if value.is_absolute() else REPO_ROOT / value)

    artifact = load_gasi_artifact(args.artifact)
    tokens = pd.read_parquet(args.data_dir / "tokens_5s.parquet").reset_index(drop=True)
    sequences = pd.read_parquet(args.data_dir / "sequences_index.parquet")
    validation_subjects = set(artifact["metadata"]["validation_subject_ids"])
    validation = sequences[sequences["subject_id"].isin(validation_subjects)].reset_index(drop=True)
    if validation.empty:
        raise ValueError("Artifact validation subjects are absent from the research dataset")

    normalizer = RobustNormalizer(
        np.asarray(artifact["normalizer_center"], dtype=np.float32),
        np.asarray(artifact["normalizer_scale"], dtype=np.float32),
    )
    group_names = sorted(
        (sequences["dataset"].astype(str) + "|" + sequences["task"].astype(str)).unique()
    )
    dataset = TemporalSequenceDataset(
        tokens,
        validation,
        normalizer,
        int(artifact["context_tokens"]),
        {name: index for index, name in enumerate(group_names)},
    )
    model_config = dict(artifact["model_config"])
    model_config["dilations"] = tuple(model_config["dilations"])
    model = GasiTemporalNet(**model_config)
    model.load_state_dict(artifact["model_state"])
    torch.manual_seed(int(artifact["metadata"].get("seed", 42)))
    target, probability, uncertainty = mc_predict(
        model,
        dataset,
        temperature=float(artifact.get("temperature", 1.0)),
    )

    predictions = validation.copy()
    predictions["target"] = target.astype(int)
    predictions["p_stress"] = probability
    predictions["uncertainty"] = uncertainty
    predictions["predicted_label"] = np.where(probability >= 0.5, "stress", "baseline")
    predictions["correct"] = predictions["target"].eq(
        (probability >= 0.5).astype(int)
    )
    predictions["q_overall"] = tokens.loc[
        predictions["end_row"].to_numpy(dtype=int), "q_overall"
    ].to_numpy()

    thresholds = artifact["thresholds"]
    personal_probability = np.full(len(predictions), np.nan, dtype=float)
    guarded_probability = probability.copy()
    decisions = np.full(len(predictions), "uncertain", dtype=object)
    adaptation_states = np.full(len(predictions), "not_evaluated", dtype=object)
    memories: dict[str, GuardedPersonalMemory] = {}
    calibration_tokens = 24
    for subject_id, indices in predictions.groupby("subject_id", sort=False).groups.items():
        subject_tokens = tokens[
            tokens["subject_id"].eq(subject_id) & tokens["label"].eq("baseline")
        ].sort_values("token_start_ms").head(calibration_tokens)
        if subject_tokens.empty:
            continue
        baseline = subject_tokens[["hr_mean", "gsr_mean", "temp_mean"]].median().to_numpy(float)
        memory = GuardedPersonalMemory(
            np.asarray(artifact["memory_default_scale"], dtype=float),
            quality_min=float(thresholds["quality_min"]),
            uncertainty_max=float(thresholds["uncertainty_max"]),
            disagreement_max=float(thresholds["disagreement_max"]),
            baseline_probability_max=float(thresholds["baseline_probability_max"]),
            candidate_horizon=int(thresholds["candidate_horizon"]),
        )
        memory.seed(*baseline)
        memories[str(subject_id)] = memory
        ordered_indices = sorted(indices, key=lambda i: int(predictions.at[i, "end_row"]))
        for index in ordered_indices:
            token = tokens.iloc[int(predictions.at[index, "end_row"])].to_dict()
            residual = personal_residual_features(
                token, memory.blended_center(), memory.blended_scale()
            )
            logit = float(
                np.dot(np.asarray(artifact["personal_coef"], dtype=float), residual)
                + float(artifact["personal_intercept"])
            )
            p_personal = float(1.0 / (1.0 + np.exp(-np.clip(logit, -30.0, 30.0))))
            result = memory.evaluate(
                np.asarray([token["hr_mean"], token["gsr_mean"], token["temp_mean"]]),
                global_probability=float(probability[index]),
                personal_probability=p_personal,
                uncertainty=float(uncertainty[index]),
                quality=float(predictions.at[index, "q_overall"]),
            )
            personal_probability[index] = p_personal
            guarded_probability[index] = result.probability
            decisions[index] = result.decision
            adaptation_states[index] = result.adaptation_state
    predictions["personal_p_stress"] = personal_probability
    predictions["guarded_p_stress"] = guarded_probability
    predictions["decision"] = decisions
    predictions["adaptation_state"] = adaptation_states

    group_results: dict[str, dict[str, dict[str, float]]] = {}
    for column in ("dataset", "task", "subject_id"):
        group_results[column] = {}
        for name, group in predictions.groupby(column, observed=True):
            group_results[column][str(name)] = metrics(
                group["target"].to_numpy(dtype=int),
                group["p_stress"].to_numpy(dtype=float),
            )

    order = np.argsort(uncertainty)
    risk_coverage: list[dict] = []
    for requested_coverage in (1.0, 0.9, 0.8, 0.7, 0.5):
        kept = order[: max(1, int(round(len(order) * requested_coverage)))]
        result = metrics(target[kept], probability[kept])
        result.update(
            {
                "coverage": float(len(kept) / len(order)),
                "selective_risk": float(1.0 - result["accuracy"]),
                "max_uncertainty": float(np.max(uncertainty[kept])),
            }
        )
        risk_coverage.append(result)

    accepted = predictions["decision"].ne("uncertain").to_numpy()
    guarded_metrics = (
        metrics(target[accepted], guarded_probability[accepted])
        if np.any(accepted)
        else None
    )
    memory_events = {
        "commits": int(sum(memory.commits for memory in memories.values())),
        "rollbacks": int(sum(memory.rollbacks for memory in memories.values())),
    }
    report = {
        "artifact": _relative(args.artifact),
        "artifact_sha256": _sha256(args.artifact),
        "evaluation_scope": "Frozen global anchor on artifact-defined subject holdout; no test-time personal fitting.",
        "validation_subjects": sorted(validation_subjects),
        "overall": metrics(target, probability),
        "expected_calibration_error_10_bin": expected_calibration_error(target, probability),
        "groups": group_results,
        "uncertainty_risk_coverage": risk_coverage,
        "guarded_personalization_proxy": {
            "scope": "Uses each held-out subject's first 120 seconds of labelled baseline as a protocol calibration proxy; not an external-hardware result.",
            "coverage": float(np.mean(accepted)),
            "abstained": int(np.sum(~accepted)),
            "accepted_metrics": guarded_metrics,
            "memory_events": memory_events,
        },
        "prediction_table": _relative(args.predictions),
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.predictions.parent.mkdir(parents=True, exist_ok=True)
    predictions.to_csv(args.predictions, index=False)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "groups"}, indent=2))


if __name__ == "__main__":
    main()
