from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from stress_detection.features.multiscale import SequenceSpec, build_sequence_index
from stress_detection.features.tokenization import (
    MODEL_INPUT_COLUMNS,
    TOKEN_FEATURE_COLUMNS,
    model_input_matrix,
    tokenize_sensor_frame,
)
from stress_detection.models.personal_memory import GuardedPersonalMemory
from stress_detection.quality import score_sensor_quality


def _sensor_frame(n: int = 10, *, label: str = "baseline") -> pd.DataFrame:
    return pd.DataFrame(
        {
            "dataset": "test",
            "subject_id": "TEST_1",
            "segment_id": 1,
            "task": "rest",
            "timestamp_ms": np.arange(n) * 1000,
            "bpm": 70.0 + np.sin(np.arange(n)),
            "avg_bpm": 70.0,
            "gsr": 2.0 + np.arange(n) * 0.01,
            "temp_c": 33.0 + np.arange(n) * 0.001,
            "label": label,
            "condition": label,
            "bpm_valid": True,
        }
    )


def test_quality_is_label_independent_and_detects_missing_hr():
    good = _sensor_frame(5)
    stress_copy = good.assign(label="stress", condition="stress")
    assert score_sensor_quality(good) == score_sensor_quality(stress_copy)
    assert score_sensor_quality(good).overall > 0.9

    bad = good.copy()
    bad["bpm"] = np.nan
    bad["bpm_valid"] = False
    quality = score_sensor_quality(bad)
    assert quality.hr == 0.0
    assert quality.overall == 0.0


def test_non_overlapping_tokens_and_sequence_boundaries():
    first = _sensor_frame(15)
    second = _sensor_frame(10, label="stress")
    second["segment_id"] = 2
    second["task"] = "math"
    second["timestamp_ms"] += 100_000
    tokens = tokenize_sensor_frame(pd.concat([first, second], ignore_index=True))
    assert len(tokens) == 5
    assert list(tokens.columns[-len(TOKEN_FEATURE_COLUMNS):]) == TOKEN_FEATURE_COLUMNS

    sequences = build_sequence_index(
        tokens.reset_index(drop=True), SequenceSpec(context_tokens=3, min_tokens=2)
    )
    assert len(sequences) == 3
    assert (sequences["start_row"] <= sequences["end_row"]).all()
    assert not ((sequences["start_row"] < 3) & (sequences["end_row"] >= 3)).any()


def test_global_model_inputs_are_unitless_and_fixed_order():
    tokens = tokenize_sensor_frame(_sensor_frame(10))
    matrix = model_input_matrix(tokens)
    assert matrix.shape == (2, len(MODEL_INPUT_COLUMNS))
    assert np.isfinite(matrix).all()

    # Multiplying GSR by a device-unit factor preserves its relative dynamics.
    scaled = tokens.copy()
    for column in ("gsr_mean", "gsr_std", "gsr_min", "gsr_max", "gsr_slope", "gsr_delta"):
        scaled[column] *= 1000.0
    np.testing.assert_allclose(model_input_matrix(tokens), model_input_matrix(scaled), atol=1e-6)


def test_guarded_memory_commits_then_rolls_back_unsafe_candidate():
    memory = GuardedPersonalMemory(
        np.array([5.0, 0.2, 0.5]), candidate_horizon=3
    )
    values = np.array([70.0, 2.0, 33.0])
    states = []
    for _ in range(3):
        result = memory.evaluate(
            values,
            global_probability=0.1,
            personal_probability=None,
            uncertainty=0.1,
            quality=1.0,
        )
        states.append(result.adaptation_state)
    assert states[-1] == "candidate_committed"
    assert memory.initialized
    assert memory.commits == 1

    memory.evaluate(
        values + 0.1,
        global_probability=0.1,
        personal_probability=0.1,
        uncertainty=0.1,
        quality=1.0,
    )
    result = memory.evaluate(
        values,
        global_probability=0.9,
        personal_probability=0.1,
        uncertainty=0.1,
        quality=1.0,
    )
    assert result.decision == "uncertain"
    assert result.abstained
    assert memory.candidate is None
    assert memory.rollbacks >= 1


def test_trained_gasi_artifact_runs_causally():
    artifact = Path(__file__).parents[1] / "data/models/gasi_v1.pt"
    if not artifact.exists():
        pytest.skip("Run scripts/train_gasi.py to create the integration artifact")
    code = """
import sys
from pathlib import Path
from stress_detection.models.gasi import GasiRuntimeModel
from stress_detection.service.sources.base import SensorSample
runtime = GasiRuntimeModel(Path(sys.argv[1]), mc_passes=2)
for i in range(30):
    runtime.observe_sample(SensorSample(timestamp_ms=i * 1000, bpm=70.0, avg_bpm=70.0, gsr=2.0 + i * 0.01, temp_c=33.0 + i * 0.001))
assert runtime.ready
output = runtime.predict()
assert 0.0 <= output.probability <= 1.0
assert 0.0 <= output.uncertainty <= 1.0
assert output.decision in {"baseline", "stress", "uncertain"}
print("gasi-runtime-ok")
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(artifact)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "gasi-runtime-ok" in result.stdout


def test_gasi_engine_keeps_dashboard_prediction_contract():
    artifact = Path(__file__).parents[1] / "data/models/gasi_v1.pt"
    if not artifact.exists():
        pytest.skip("Run scripts/train_gasi.py to create the integration artifact")
    code = """
import sys
from pathlib import Path
from stress_detection.service.inference.engine import InferenceEngine
from stress_detection.service.sources.base import SensorSample
engine = InferenceEngine(Path(sys.argv[1]), model_type="gasi")
for i in range(30):
    engine.observe_sample(SensorSample(timestamp_ms=i * 1000, bpm=70.0, avg_bpm=70.0, gsr=2.0 + i * 0.01, temp_c=33.0 + i * 0.001))
prediction = engine.predict({}, timestamp_ms=29_000)
assert prediction.model_type == "gasi"
assert prediction.decision in {"baseline", "stress", "uncertain"}
assert prediction.quality is not None
assert engine.adaptation_key == "gasi_artifact_v1"
print("gasi-engine-ok")
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(artifact)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "gasi-engine-ok" in result.stdout
