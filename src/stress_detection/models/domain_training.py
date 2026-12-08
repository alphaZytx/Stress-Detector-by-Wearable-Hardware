"""Subject-safe temporal training with domain-balanced GroupDRO."""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass

import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, roc_auc_score
from torch import nn
from torch.utils.data import DataLoader, Dataset

from stress_detection.features.multiscale import padded_sequence
from stress_detection.features.tokenization import (
    MODEL_INPUT_COLUMNS,
    TOKEN_FEATURE_COLUMNS,
    model_input_matrix,
)

from .gasi import personal_residual_features
from .temporal_encoder import GasiTemporalNet


@dataclass(frozen=True)
class RobustNormalizer:
    center: np.ndarray
    scale: np.ndarray


class TemporalSequenceDataset(Dataset):
    def __init__(
        self,
        tokens: pd.DataFrame,
        sequences: pd.DataFrame,
        normalizer: RobustNormalizer,
        context_tokens: int,
        group_map: dict[str, int],
    ):
        self.values = model_input_matrix(tokens)
        self.sequences = sequences.reset_index(drop=True)
        self.center = normalizer.center.astype(np.float32)
        self.scale = normalizer.scale.astype(np.float32)
        self.context_tokens = int(context_tokens)
        self.group_map = group_map

    def __len__(self) -> int:
        return len(self.sequences)

    def __getitem__(self, index: int):
        row = self.sequences.iloc[index]
        sequence, mask = padded_sequence(
            self.values, int(row.start_row), int(row.end_row), self.context_tokens
        )
        sequence = (sequence - self.center) / self.scale
        group_name = f"{row.dataset}|{row.task}"
        return (
            torch.from_numpy(sequence),
            torch.from_numpy(mask),
            torch.tensor(float(row.target), dtype=torch.float32),
            torch.tensor(self.group_map[group_name], dtype=torch.long),
        )


def set_reproducible_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True, warn_only=True)


def split_subjects(
    sequences: pd.DataFrame, *, validation_fraction: float = 0.2, seed: int = 42
) -> tuple[set[str], set[str]]:
    """Dataset-stratified subject split; no subject appears on both sides."""

    subject_table = sequences[["dataset", "subject_id"]].drop_duplicates()
    rng = np.random.default_rng(seed)
    validation: set[str] = set()
    for _, group in subject_table.groupby("dataset", sort=True):
        subjects = group["subject_id"].astype(str).to_numpy()
        rng.shuffle(subjects)
        count = max(1, int(round(len(subjects) * validation_fraction)))
        count = min(count, max(len(subjects) - 1, 1))
        validation.update(subjects[:count].tolist())
    all_subjects = set(subject_table["subject_id"].astype(str))
    training = all_subjects - validation
    if not training or not validation or training & validation:
        raise RuntimeError("Could not create a disjoint subject validation split")
    return training, validation


def fit_normalizer(tokens: pd.DataFrame, subjects: set[str]) -> RobustNormalizer:
    values = tokens.loc[tokens["subject_id"].isin(subjects), TOKEN_FEATURE_COLUMNS]
    if values.empty:
        raise ValueError("No tokens available for normalizer subjects")
    matrix = model_input_matrix(values)
    center = np.nanmedian(matrix, axis=0)
    q25 = np.nanquantile(matrix, 0.25, axis=0)
    q75 = np.nanquantile(matrix, 0.75, axis=0)
    scale = (q75 - q25) / 1.349
    std = np.nanstd(matrix, axis=0)
    scale = np.where(scale > 1e-6, scale, std)
    scale = np.where(scale > 1e-6, scale, 1.0)
    return RobustNormalizer(center.astype(np.float32), scale.astype(np.float32))


def _group_map(*frames: pd.DataFrame) -> dict[str, int]:
    names: set[str] = set()
    for frame in frames:
        names.update((frame["dataset"].astype(str) + "|" + frame["task"].astype(str)).tolist())
    return {name: index for index, name in enumerate(sorted(names))}


def _metrics(y_true: np.ndarray, probabilities: np.ndarray) -> dict[str, float]:
    predicted = (probabilities >= 0.5).astype(int)
    result = {
        "accuracy": float(accuracy_score(y_true, predicted)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, predicted)),
        "macro_f1": float(f1_score(y_true, predicted, average="macro")),
        "brier": float(np.mean((probabilities - y_true) ** 2)),
    }
    result["roc_auc"] = (
        float(roc_auc_score(y_true, probabilities)) if len(np.unique(y_true)) == 2 else float("nan")
    )
    return result


def predict_dataset(
    model: GasiTemporalNet,
    dataset: TemporalSequenceDataset,
    *,
    batch_size: int = 512,
    temperature: float = 1.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    loader = DataLoader(dataset, batch_size=batch_size, shuffle=False)
    probabilities: list[np.ndarray] = []
    targets: list[np.ndarray] = []
    logits_all: list[np.ndarray] = []
    model.eval()
    with torch.no_grad():
        for sequence, mask, target, _ in loader:
            logits = model(sequence, mask)
            probs = torch.sigmoid(logits / max(temperature, 1e-3))
            logits_all.append(logits.cpu().numpy())
            probabilities.append(probs.cpu().numpy())
            targets.append(target.cpu().numpy())
    return (
        np.concatenate(targets),
        np.concatenate(probabilities),
        np.concatenate(logits_all),
    )


def fit_temperature(logits: np.ndarray, targets: np.ndarray) -> float:
    candidates = np.geomspace(0.4, 4.0, 80)
    losses: list[float] = []
    for temperature in candidates:
        probs = 1.0 / (1.0 + np.exp(-np.clip(logits / temperature, -30.0, 30.0)))
        loss = -np.mean(
            targets * np.log(np.maximum(probs, 1e-8))
            + (1.0 - targets) * np.log(np.maximum(1.0 - probs, 1e-8))
        )
        losses.append(float(loss))
    return float(candidates[int(np.argmin(losses))])


def train_temporal_model(
    tokens: pd.DataFrame,
    training_sequences: pd.DataFrame,
    validation_sequences: pd.DataFrame,
    normalizer: RobustNormalizer,
    *,
    context_tokens: int = 60,
    channels: int = 32,
    epochs: int = 25,
    batch_size: int = 256,
    learning_rate: float = 1e-3,
    weight_decay: float = 1e-4,
    groupdro_eta: float = 0.05,
    patience: int = 5,
    seed: int = 42,
) -> tuple[GasiTemporalNet, dict]:
    set_reproducible_seed(seed)
    groups = _group_map(training_sequences, validation_sequences)
    training_data = TemporalSequenceDataset(
        tokens, training_sequences, normalizer, context_tokens, groups
    )
    validation_data = TemporalSequenceDataset(
        tokens, validation_sequences, normalizer, context_tokens, groups
    )
    generator = torch.Generator().manual_seed(seed)
    loader = DataLoader(
        training_data, batch_size=batch_size, shuffle=True, generator=generator
    )
    model = GasiTemporalNet(len(MODEL_INPUT_COLUMNS), channels=channels)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=learning_rate, weight_decay=weight_decay
    )
    criterion = nn.BCEWithLogitsLoss(reduction="none")
    group_weights = torch.ones(len(groups), dtype=torch.float32) / len(groups)

    best_state = copy.deepcopy(model.state_dict())
    best_f1 = -1.0
    best_epoch = 0
    no_improvement = 0
    history: list[dict] = []
    for epoch in range(1, epochs + 1):
        model.train()
        losses_epoch: list[float] = []
        for sequence, mask, target, group_ids in loader:
            optimizer.zero_grad()
            logits = model(sequence, mask)
            sample_losses = criterion(logits, target)
            present = torch.unique(group_ids)
            group_losses: dict[int, torch.Tensor] = {}
            for group_id in present:
                group_loss = sample_losses[group_ids == group_id].mean()
                index = int(group_id)
                group_losses[index] = group_loss
            # Update adversarial group weights outside the autograd graph. A
            # detached snapshot is then used for this optimizer step.
            with torch.no_grad():
                for index, group_loss in group_losses.items():
                    group_weights[index] *= torch.exp(groupdro_eta * group_loss.detach())
                group_weights /= group_weights.sum()
            batch_weights = group_weights.detach().clone()
            robust_loss = sum(
                batch_weights[index] * group_loss
                for index, group_loss in group_losses.items()
            )
            present_weight = sum(batch_weights[index] for index in group_losses)
            robust_loss = robust_loss / present_weight.clamp_min(1e-8)
            robust_loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            optimizer.step()
            losses_epoch.append(float(robust_loss.detach()))

        y_val, p_val, _ = predict_dataset(model, validation_data, batch_size=batch_size)
        metrics = _metrics(y_val, p_val)
        history.append(
            {"epoch": epoch, "loss": float(np.mean(losses_epoch)), **metrics}
        )
        if metrics["macro_f1"] > best_f1 + 1e-4:
            best_f1 = metrics["macro_f1"]
            best_epoch = epoch
            best_state = copy.deepcopy(model.state_dict())
            no_improvement = 0
        else:
            no_improvement += 1
            if no_improvement >= patience:
                break

    model.load_state_dict(best_state)
    y_val, p_val, logits = predict_dataset(model, validation_data, batch_size=batch_size)
    temperature = fit_temperature(logits, y_val)
    calibrated = 1.0 / (1.0 + np.exp(-np.clip(logits / temperature, -30.0, 30.0)))
    summary = {
        "best_epoch": best_epoch,
        "temperature": temperature,
        "validation_metrics": _metrics(y_val, calibrated),
        "history": history,
        "groups": groups,
    }
    return model, summary


def fit_personal_head(tokens: pd.DataFrame) -> tuple[np.ndarray, float, np.ndarray]:
    """Fit the small residual expert using baseline statistics from each subject."""

    rows: list[np.ndarray] = []
    targets: list[int] = []
    subject_scales: list[np.ndarray] = []
    for _, subject in tokens.groupby("subject_id", sort=False):
        baseline = subject[subject["label"] == "baseline"]
        if len(baseline) < 3:
            continue
        center = baseline[["hr_mean", "gsr_mean", "temp_mean"]].median().to_numpy(dtype=float)
        matrix = baseline[["hr_mean", "gsr_mean", "temp_mean"]].to_numpy(dtype=float)
        scale = 1.4826 * np.median(np.abs(matrix - center), axis=0)
        fallback = np.asarray([5.0, max(abs(center[1]) * 0.1, 1e-3), 0.5])
        scale = np.maximum(scale, fallback)
        subject_scales.append(scale)
        for _, token in subject.iterrows():
            rows.append(personal_residual_features(token.to_dict(), center, scale))
            targets.append(int(token["label"] == "stress"))
    if not rows or len(set(targets)) < 2:
        raise ValueError("Insufficient baseline/stress tokens for personal residual head")
    estimator = LogisticRegression(
        class_weight="balanced", C=0.5, max_iter=2000, random_state=42
    )
    estimator.fit(np.vstack(rows), np.asarray(targets))
    default_scale = np.median(np.vstack(subject_scales), axis=0)
    return estimator.coef_[0].astype(float), float(estimator.intercept_[0]), default_scale
