"""GASI artifact, temporal inference, uncertainty, and guarded adaptation."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch

from stress_detection.features.multiscale import padded_sequence
from stress_detection.features.tokenization import (
    MODEL_INPUT_COLUMNS,
    TOKEN_FEATURE_COLUMNS,
    TokenStreamer,
    model_input_matrix,
)
from stress_detection.service.sources.base import SensorSample

from .personal_memory import GuardedPersonalMemory
from .temporal_encoder import GasiTemporalNet


GASI_ARTIFACT_VERSION = 1


@dataclass(frozen=True)
class GasiOutput:
    global_probability: float
    personal_probability: float | None
    probability: float
    uncertainty: float
    decision: str
    abstained: bool
    disagreement: float
    quality: dict[str, float]
    adaptation_state: str


def personal_residual_features(
    token: dict[str, float], center: np.ndarray, scale: np.ndarray
) -> np.ndarray:
    current = np.asarray(
        [token["hr_mean"], token["gsr_mean"], token["temp_mean"]], dtype=float
    )
    slopes = np.asarray(
        [token["hr_slope"], token["gsr_slope"], token["temp_slope"]], dtype=float
    )
    safe_scale = np.maximum(np.asarray(scale, dtype=float), 1e-6)
    return np.clip(
        np.concatenate(((current - center) / safe_scale, slopes / safe_scale)),
        -8.0,
        8.0,
    )


def save_gasi_artifact(path: Path, payload: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    required = {
        "model_config", "model_state", "normalizer_center", "normalizer_scale",
        "context_tokens", "min_tokens", "personal_coef", "personal_intercept",
        "memory_default_scale", "thresholds", "metadata",
    }
    missing = required - set(payload)
    if missing:
        raise ValueError(f"GASI artifact missing fields: {sorted(missing)}")
    artifact = dict(payload)
    artifact["artifact_version"] = GASI_ARTIFACT_VERSION
    artifact["token_columns"] = list(TOKEN_FEATURE_COLUMNS)
    artifact["model_input_columns"] = list(MODEL_INPUT_COLUMNS)
    torch.save(artifact, path)


def load_gasi_artifact(path: Path) -> dict:
    artifact = torch.load(Path(path), map_location="cpu", weights_only=False)
    if artifact.get("artifact_version") != GASI_ARTIFACT_VERSION:
        raise ValueError("Unsupported GASI artifact version")
    if list(artifact.get("token_columns", [])) != TOKEN_FEATURE_COLUMNS:
        raise ValueError("GASI token schema mismatch")
    if list(artifact.get("model_input_columns", [])) != MODEL_INPUT_COLUMNS:
        raise ValueError("GASI model-input schema mismatch")
    return artifact


class GasiRuntimeModel:
    """Stateful live wrapper around a frozen temporal anchor and personal guard."""

    def __init__(self, artifact_path: Path, *, mc_passes: int = 8):
        self.artifact_path = Path(artifact_path)
        artifact = load_gasi_artifact(self.artifact_path)
        self.artifact_version = int(artifact["artifact_version"])
        self.metadata = dict(artifact["metadata"])
        self.context_tokens = int(artifact["context_tokens"])
        self.min_tokens = int(artifact["min_tokens"])
        self.center = np.asarray(artifact["normalizer_center"], dtype=np.float32)
        self.scale = np.asarray(artifact["normalizer_scale"], dtype=np.float32)
        self.scale = np.maximum(self.scale, 1e-6)
        self.temperature = max(float(artifact.get("temperature", 1.0)), 1e-3)
        self.personal_coef = np.asarray(artifact["personal_coef"], dtype=float)
        self.personal_intercept = float(artifact["personal_intercept"])
        self.mc_passes = max(int(mc_passes), 1)

        config = dict(artifact["model_config"])
        config["dilations"] = tuple(config["dilations"])
        self.model = GasiTemporalNet(**config)
        self.model.load_state_dict(artifact["model_state"])
        self.model.eval()

        thresholds = artifact["thresholds"]
        self.memory = GuardedPersonalMemory(
            np.asarray(artifact["memory_default_scale"], dtype=float),
            quality_min=float(thresholds["quality_min"]),
            uncertainty_max=float(thresholds["uncertainty_max"]),
            disagreement_max=float(thresholds["disagreement_max"]),
            baseline_probability_max=float(thresholds["baseline_probability_max"]),
            candidate_horizon=int(thresholds["candidate_horizon"]),
        )
        self.streamer = TokenStreamer(token_seconds=5, sampling_hz=1)
        self.tokens: deque[dict[str, float]] = deque(maxlen=self.context_tokens)

    def reset_stream(self) -> None:
        self.streamer.reset()
        self.tokens.clear()
        self.memory.reset_candidate()

    def start_session(
        self,
        *,
        calibration: tuple[float, float, float] | None = None,
        persisted_state: dict | None = None,
    ) -> None:
        self.reset_stream()
        if persisted_state:
            self.memory.load_state(persisted_state)
        if calibration is not None and not self.memory.initialized:
            self.memory.seed(*calibration)

    def export_personal_state(self) -> dict:
        return self.memory.export_state()

    def observe_sample(self, sample: SensorSample) -> None:
        token = self.streamer.push(sample)
        if token is not None:
            self.tokens.append(token)

    @property
    def ready(self) -> bool:
        return len(self.tokens) >= self.min_tokens

    def _global_probability(self, sequence: np.ndarray, mask: np.ndarray) -> tuple[float, float]:
        model_sequence = model_input_matrix(sequence)
        normalized = (model_sequence - self.center) / self.scale
        tensor = torch.from_numpy(normalized[None].astype(np.float32))
        mask_tensor = torch.from_numpy(mask[None].astype(np.float32))
        probabilities: list[float] = []
        self.model.train()  # MC dropout; no batch-normalization layers are used.
        with torch.no_grad():
            for _ in range(self.mc_passes):
                logit = self.model(tensor, mask_tensor) / self.temperature
                probabilities.append(float(torch.sigmoid(logit)[0]))
        self.model.eval()
        mean = float(np.mean(probabilities))
        variance = float(np.var(probabilities))
        entropy = -(
            mean * np.log(max(mean, 1e-8))
            + (1.0 - mean) * np.log(max(1.0 - mean, 1e-8))
        ) / np.log(2.0)
        uncertainty = float(np.clip(0.65 * entropy + 4.0 * variance, 0.0, 1.0))
        return mean, uncertainty

    def _personal_probability(self, token: dict[str, float]) -> float | None:
        center = self.memory.blended_center()
        if center is None:
            return None
        features = personal_residual_features(token, center, self.memory.blended_scale())
        logit = float(np.dot(self.personal_coef, features) + self.personal_intercept)
        return float(1.0 / (1.0 + np.exp(-np.clip(logit, -30.0, 30.0))))

    def predict(self) -> GasiOutput:
        if not self.ready:
            raise RuntimeError(
                f"GASI needs {self.min_tokens} tokens; only {len(self.tokens)} available"
            )
        matrix = np.asarray(
            [[token[name] for name in TOKEN_FEATURE_COLUMNS] for token in self.tokens],
            dtype=np.float32,
        )
        sequence, mask = padded_sequence(matrix, 0, len(matrix) - 1, self.context_tokens)
        p_global, uncertainty = self._global_probability(sequence, mask)
        latest = self.tokens[-1]
        p_personal = self._personal_probability(latest)
        values = np.asarray(
            [latest["hr_mean"], latest["gsr_mean"], latest["temp_mean"]], dtype=float
        )
        quality = {
            "hr": float(latest["q_hr"]),
            "gsr": float(latest["q_gsr"]),
            "temp": float(latest["q_temp"]),
            "overall": float(latest["q_overall"]),
        }
        guarded = self.memory.evaluate(
            values,
            global_probability=p_global,
            personal_probability=p_personal,
            uncertainty=uncertainty,
            quality=quality["overall"],
        )
        return GasiOutput(
            global_probability=p_global,
            personal_probability=p_personal,
            probability=guarded.probability,
            uncertainty=uncertainty,
            decision=guarded.decision,
            abstained=guarded.abstained,
            disagreement=guarded.disagreement,
            quality=quality,
            adaptation_state=guarded.adaptation_state,
        )
