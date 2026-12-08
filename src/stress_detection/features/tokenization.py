"""Five-second non-overlapping tokenization shared by GASI training and serving."""

from __future__ import annotations

from collections import deque

import numpy as np
import pandas as pd

from stress_detection.quality import score_sensor_quality
from stress_detection.service.sources.base import SensorSample


TOKEN_FEATURE_COLUMNS: list[str] = [
    "hr_mean", "hr_std", "hr_min", "hr_max", "hr_slope", "hr_delta",
    "hr_valid_fraction",
    "gsr_mean", "gsr_std", "gsr_min", "gsr_max", "gsr_slope", "gsr_delta",
    "temp_mean", "temp_std", "temp_slope", "temp_delta",
    "q_hr", "q_gsr", "q_temp", "q_overall",
    "m_hr", "m_gsr", "m_temp",
]

TOKEN_META_COLUMNS: list[str] = [
    "dataset", "subject_id", "segment_id", "task", "token_index",
    "token_start_ms", "token_end_ms", "label", "condition",
]

# The frozen global anchor intentionally excludes absolute HR/GSR/temperature
# magnitudes. Public datasets and the project ADC use different units/scales;
# ratios and quality/mask fields are materially safer cross-device inputs.
MODEL_INPUT_COLUMNS: list[str] = [
    "hr_cv", "hr_slope_rel", "hr_delta_rel",
    "gsr_cv", "gsr_slope_rel", "gsr_delta_rel",
    "temp_cv", "temp_slope_rel", "temp_delta_rel",
    "q_hr", "q_gsr", "q_temp", "q_overall",
    "m_hr", "m_gsr", "m_temp",
]


def _finite(values: pd.Series | np.ndarray) -> np.ndarray:
    return pd.to_numeric(values, errors="coerce").to_numpy(dtype=float)


def _summary(values: np.ndarray) -> tuple[float, float, float, float, float, float]:
    finite = values[np.isfinite(values)]
    if finite.size == 0:
        return 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
    mean = float(np.mean(finite))
    std = float(np.std(finite, ddof=1)) if finite.size > 1 else 0.0
    minimum = float(np.min(finite))
    maximum = float(np.max(finite))
    delta = float(finite[-1] - finite[0]) if finite.size > 1 else 0.0
    if finite.size > 1:
        slope = float(np.polyfit(np.arange(finite.size, dtype=float), finite, 1)[0])
    else:
        slope = 0.0
    return mean, std, minimum, maximum, slope, delta


def token_from_frame(frame: pd.DataFrame) -> dict[str, float]:
    """Create one fixed-order GASI token from a short contiguous sensor frame."""

    bpm = _finite(frame["bpm"]) if "bpm" in frame else np.full(len(frame), np.nan)
    if "bpm_valid" in frame:
        valid_hr = frame["bpm_valid"].fillna(False).astype(bool).to_numpy()
        valid_hr = valid_hr & np.isfinite(bpm) & (bpm >= 40.0) & (bpm <= 200.0)
    else:
        valid_hr = np.isfinite(bpm) & (bpm >= 40.0) & (bpm <= 200.0)
    hr = _summary(np.where(valid_hr, bpm, np.nan))
    gsr_values = _finite(frame["gsr"]) if "gsr" in frame else np.full(len(frame), np.nan)
    temp_values = _finite(frame["temp_c"]) if "temp_c" in frame else np.full(len(frame), np.nan)
    gsr = _summary(gsr_values)
    temp = _summary(temp_values)
    quality = score_sensor_quality(frame)

    result = {
        "hr_mean": hr[0], "hr_std": hr[1], "hr_min": hr[2], "hr_max": hr[3],
        "hr_slope": hr[4], "hr_delta": hr[5],
        "hr_valid_fraction": float(np.mean(valid_hr)) if len(valid_hr) else 0.0,
        "gsr_mean": gsr[0], "gsr_std": gsr[1], "gsr_min": gsr[2],
        "gsr_max": gsr[3], "gsr_slope": gsr[4], "gsr_delta": gsr[5],
        "temp_mean": temp[0], "temp_std": temp[1], "temp_slope": temp[4],
        "temp_delta": temp[5],
        "q_hr": quality.hr, "q_gsr": quality.gsr, "q_temp": quality.temp,
        "q_overall": quality.overall,
        "m_hr": float(np.any(valid_hr)),
        "m_gsr": float(np.any(np.isfinite(gsr_values))),
        "m_temp": float(np.any(np.isfinite(temp_values))),
    }
    return {name: float(result[name]) for name in TOKEN_FEATURE_COLUMNS}


def model_input_matrix(tokens: pd.DataFrame | np.ndarray) -> np.ndarray:
    """Convert full tokens to unitless dynamics consumed by the global anchor."""

    if isinstance(tokens, pd.DataFrame):
        matrix = tokens[TOKEN_FEATURE_COLUMNS].to_numpy(dtype=np.float32)
    else:
        matrix = np.asarray(tokens, dtype=np.float32)
        if matrix.shape[-1] != len(TOKEN_FEATURE_COLUMNS):
            raise ValueError("Full token matrix has the wrong feature count")
    index = {name: i for i, name in enumerate(TOKEN_FEATURE_COLUMNS)}

    def ratio(numerator: str, denominator: str) -> np.ndarray:
        denom = np.maximum(np.abs(matrix[..., index[denominator]]), 1e-3)
        return matrix[..., index[numerator]] / denom

    transformed = [
        ratio("hr_std", "hr_mean"),
        ratio("hr_slope", "hr_mean"),
        ratio("hr_delta", "hr_mean"),
        ratio("gsr_std", "gsr_mean"),
        ratio("gsr_slope", "gsr_mean"),
        ratio("gsr_delta", "gsr_mean"),
        ratio("temp_std", "temp_mean"),
        ratio("temp_slope", "temp_mean"),
        ratio("temp_delta", "temp_mean"),
    ]
    transformed.extend(
        matrix[..., index[name]]
        for name in ("q_hr", "q_gsr", "q_temp", "q_overall", "m_hr", "m_gsr", "m_temp")
    )
    return np.stack(transformed, axis=-1).astype(np.float32)


def tokenize_sensor_frame(
    sensors: pd.DataFrame,
    *,
    token_seconds: int = 5,
    sampling_hz: int = 1,
) -> pd.DataFrame:
    """Tokenize every subject/segment independently without crossing a boundary."""

    rows_per_token = token_seconds * sampling_hz
    required = {"dataset", "subject_id", "segment_id", "task", "timestamp_ms", "label"}
    missing = required - set(sensors.columns)
    if missing:
        raise ValueError(f"Sensor table missing token metadata: {sorted(missing)}")

    rows: list[dict] = []
    group_columns = ["dataset", "subject_id", "segment_id", "task"]
    ordered = sensors.sort_values(group_columns + ["timestamp_ms"]).reset_index(drop=True)
    for keys, segment in ordered.groupby(group_columns, sort=False, observed=True):
        segment = segment.reset_index(drop=True)
        usable = (len(segment) // rows_per_token) * rows_per_token
        for start in range(0, usable, rows_per_token):
            chunk = segment.iloc[start : start + rows_per_token]
            timestamps = chunk["timestamp_ms"].to_numpy(dtype=np.int64)
            if len(timestamps) > 1:
                expected_gap = int(round(1000 / sampling_hz))
                if np.any(np.diff(timestamps) > expected_gap * 1.5):
                    continue
            labels = chunk["label"].dropna().astype(str)
            if labels.empty:
                continue
            label = str(labels.mode().iloc[0])
            condition = (
                str(chunk["condition"].dropna().astype(str).mode().iloc[0])
                if "condition" in chunk and not chunk["condition"].dropna().empty
                else label
            )
            dataset, subject_id, segment_id, task = keys
            row = {
                "dataset": str(dataset),
                "subject_id": str(subject_id),
                "segment_id": int(segment_id),
                "task": str(task),
                "token_index": int(start // rows_per_token),
                "token_start_ms": int(timestamps[0]),
                "token_end_ms": int(timestamps[-1]),
                "label": label,
                "condition": condition,
            }
            row.update(token_from_frame(chunk))
            rows.append(row)

    return pd.DataFrame(rows, columns=TOKEN_META_COLUMNS + TOKEN_FEATURE_COLUMNS)


class TokenStreamer:
    """Live non-overlapping token builder with gap detection."""

    def __init__(self, token_seconds: int = 5, sampling_hz: int = 1):
        self._rows = token_seconds * sampling_hz
        self._expected_gap_ms = int(round(1000 / sampling_hz))
        self._buffer: deque[dict] = deque(maxlen=self._rows)
        self._last_timestamp_ms: int | None = None

    def reset(self) -> None:
        self._buffer.clear()
        self._last_timestamp_ms = None

    def push(self, sample: SensorSample) -> dict[str, float] | None:
        if (
            self._last_timestamp_ms is not None
            and sample.timestamp_ms - self._last_timestamp_ms > self._expected_gap_ms * 1.5
        ):
            self.reset()
        self._last_timestamp_ms = int(sample.timestamp_ms)
        self._buffer.append(
            {
                "timestamp_ms": sample.timestamp_ms,
                "bpm": sample.bpm,
                "bpm_valid": sample.bpm is not None,
                "gsr": sample.gsr,
                "temp_c": sample.temp_c,
            }
        )
        if len(self._buffer) < self._rows:
            return None
        frame = pd.DataFrame(list(self._buffer))
        self._buffer.clear()
        return token_from_frame(frame)
