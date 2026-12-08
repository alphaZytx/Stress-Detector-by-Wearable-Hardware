"""Label-independent quality scores for the three deployed sensor channels.

The scores deliberately use only validity, continuity, and physical plausibility.
They never inspect the stress label or a classifier output, so they can be used
as model inputs and as an adaptation safety gate without leaking the target.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class QualityVector:
    hr: float
    gsr: float
    temp: float
    overall: float
    flags: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, float | list[str]]:
        result = asdict(self)
        result["flags"] = list(self.flags)
        return result


def _values(frame: pd.DataFrame, column: str) -> np.ndarray:
    if column not in frame:
        return np.full(len(frame), np.nan, dtype=float)
    return pd.to_numeric(frame[column], errors="coerce").to_numpy(dtype=float)


def _clip(value: float) -> float:
    return float(np.clip(value, 0.0, 1.0))


def score_sensor_quality(frame: pd.DataFrame) -> QualityVector:
    """Return HR/GSR/temperature and conservative overall quality in ``[0, 1]``.

    The rules work for both normalized research signals and live ADC-valued GSR.
    Flat temperature is not penalized because a five-second skin-temperature
    interval can legitimately be almost constant.
    """

    if frame.empty:
        return QualityVector(0.0, 0.0, 0.0, 0.0, ("empty_window",))

    flags: list[str] = []

    bpm = _values(frame, "bpm")
    bpm_valid = np.isfinite(bpm) & (bpm >= 40.0) & (bpm <= 200.0)
    if "bpm_valid" in frame:
        declared_valid = frame["bpm_valid"].fillna(False).astype(bool).to_numpy()
        bpm_valid = bpm_valid & declared_valid
    hr_valid_fraction = float(np.mean(bpm_valid))
    valid_hr = bpm[bpm_valid]
    hr_jump_fraction = 0.0
    if valid_hr.size > 1:
        hr_jump_fraction = float(np.mean(np.abs(np.diff(valid_hr)) > 25.0))
    hr = _clip(hr_valid_fraction * (1.0 - 0.65 * hr_jump_fraction))
    if hr_valid_fraction < 0.7:
        flags.append("hr_missing_or_out_of_range")
    if hr_jump_fraction > 0.25:
        flags.append("hr_abrupt_changes")

    gsr = _values(frame, "gsr")
    gsr_finite = np.isfinite(gsr)
    gsr_valid_fraction = float(np.mean(gsr_finite))
    valid_gsr = gsr[gsr_finite]
    gsr_negative_fraction = (
        float(np.mean(valid_gsr < 0.0)) if valid_gsr.size else 1.0
    )
    gsr_flat_fraction = 0.0
    gsr_spike_fraction = 0.0
    if valid_gsr.size > 1:
        diffs = np.abs(np.diff(valid_gsr))
        scale = float(np.median(np.abs(valid_gsr - np.median(valid_gsr))))
        scale = max(scale, float(np.std(valid_gsr)) * 0.25, 1e-9)
        gsr_flat_fraction = float(np.mean(diffs <= max(scale * 0.01, 1e-12)))
        gsr_spike_fraction = float(np.mean(diffs > 20.0 * scale))
    flat_penalty = max(0.0, gsr_flat_fraction - 0.8) / 0.2
    gsr_score = gsr_valid_fraction
    gsr_score *= 1.0 - min(1.0, gsr_negative_fraction)
    gsr_score *= 1.0 - 0.6 * min(1.0, flat_penalty)
    gsr_score *= 1.0 - 0.6 * min(1.0, gsr_spike_fraction)
    gsr_quality = _clip(gsr_score)
    if gsr_valid_fraction < 0.9:
        flags.append("gsr_missing")
    if gsr_negative_fraction > 0.0:
        flags.append("gsr_negative")
    if flat_penalty > 0.5:
        flags.append("gsr_flatline")
    if gsr_spike_fraction > 0.25:
        flags.append("gsr_abrupt_changes")

    temp = _values(frame, "temp_c")
    temp_valid = np.isfinite(temp) & (temp >= 20.0) & (temp <= 45.0)
    temp_valid_fraction = float(np.mean(temp_valid))
    valid_temp = temp[temp_valid]
    temp_jump_fraction = 0.0
    if valid_temp.size > 1:
        temp_jump_fraction = float(np.mean(np.abs(np.diff(valid_temp)) > 1.5))
    temp_quality = _clip(temp_valid_fraction * (1.0 - 0.8 * temp_jump_fraction))
    if temp_valid_fraction < 0.9:
        flags.append("temperature_missing_or_out_of_range")
    if temp_jump_fraction > 0.0:
        flags.append("temperature_abrupt_changes")

    # A weak modality must remain visible. The geometric mean is less brittle
    # than min(), but still drops materially when any one channel is poor.
    overall = float(max(hr * gsr_quality * temp_quality, 0.0) ** (1.0 / 3.0))
    return QualityVector(hr, gsr_quality, temp_quality, _clip(overall), tuple(flags))
