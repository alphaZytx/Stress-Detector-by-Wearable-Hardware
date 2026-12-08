"""Build clean WESAD + HHISS training tables for the three-sensor models."""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import find_peaks

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from stress_detection.features.pipeline import build_feature_table
from stress_detection.service.features.schema import FEATURE_COLUMNS
from stress_detection.service.physiology import (
    BPM_HIGH,
    BPM_LOW,
    OBJECT_TEMP_C_HIGH,
    OBJECT_TEMP_C_LOW,
)

WESAD_SUBJECTS = [
    "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9",
    "S10", "S11", "S13", "S14", "S15", "S16", "S17",
]

SENSOR_COLUMNS = [
    "dataset", "subject_id", "segment_id", "task", "timestamp_ms",
    "bpm", "avg_bpm", "gsr", "temp_c", "label", "condition", "bpm_valid",
]
FEATURE_COLUMNS_WITH_META = [
    "window_start_ms", "window_end_ms", "condition", "label", *FEATURE_COLUMNS,
    "subject_id",
]


def _bvp_to_bpm(bvp: np.ndarray, n_seconds: int) -> np.ndarray:
    peaks, _ = find_peaks(np.asarray(bvp, dtype=float), distance=19)
    out = np.full(n_seconds, np.nan)
    if len(peaks) < 2:
        return out
    rr = np.diff(peaks / 64.0)
    valid = (rr >= 0.3) & (rr <= 2.0)
    bpm = 60.0 / rr
    bins = np.floor(peaks[1:] / 64.0).astype(int)
    for second in np.unique(bins[valid]):
        if 0 <= second < n_seconds:
            out[second] = np.median(bpm[(bins == second) & valid])
    return out


def _mode_per_second(labels: np.ndarray, n_seconds: int) -> np.ndarray:
    chunks = np.asarray(labels, dtype=np.int16)[: n_seconds * 700].reshape(n_seconds, 700)
    codes = np.unique(chunks)
    counts = np.stack([(chunks == code).sum(axis=1) for code in codes], axis=1)
    return codes[np.argmax(counts, axis=1)]


def _assign_segments(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.sort_values("timestamp_ms").reset_index(drop=True)
    boundary = (
        frame["condition"].ne(frame["condition"].shift())
        | frame["task"].ne(frame["task"].shift())
        | frame["timestamp_ms"].diff().ne(1000)
    )
    frame["segment_id"] = boundary.cumsum().astype(int)
    frame["avg_bpm"] = frame.groupby("segment_id", sort=False)["bpm"].transform(
        lambda values: values.rolling(10, min_periods=1).mean()
    )
    return frame


def clean_wesad(wesad_root: Path) -> pd.DataFrame:
    cleaned: list[pd.DataFrame] = []
    for subject in WESAD_SUBJECTS:
        path = wesad_root / subject / f"{subject}.pkl"
        if not path.exists():
            raise FileNotFoundError(f"Missing WESAD subject pickle: {path}")
        print(f"WESAD {subject}: loading {path.name}", flush=True)
        with path.open("rb") as handle:
            payload = pickle.load(handle, encoding="latin1")

        wrist = payload["signal"]["wrist"]
        bvp = np.asarray(wrist["BVP"]).reshape(-1)
        eda = np.asarray(wrist["EDA"]).reshape(-1)
        temp = np.asarray(wrist["TEMP"]).reshape(-1)
        labels = np.asarray(payload["label"]).reshape(-1)
        n_seconds = min(len(bvp) // 64, len(eda) // 4, len(temp) // 4, len(labels) // 700)

        bpm = _bvp_to_bpm(bvp, n_seconds)
        gsr = eda[: n_seconds * 4].reshape(n_seconds, 4).mean(axis=1)
        temp_c = temp[: n_seconds * 4].reshape(n_seconds, 4).mean(axis=1)
        label_codes = _mode_per_second(labels, n_seconds)
        keep = np.isin(label_codes, [1, 2])
        condition = np.where(label_codes[keep] == 1, "baseline", "stress")

        frame = pd.DataFrame({
            "dataset": "wesad",
            "subject_id": f"WESAD_{subject}",
            "task": condition,
            "timestamp_ms": np.arange(n_seconds, dtype=np.int64)[keep] * 1000,
            "bpm": bpm[keep],
            "gsr": gsr[keep],
            "temp_c": temp_c[keep],
            "label": condition,
            "condition": condition,
        })
        frame["bpm_valid"] = frame["bpm"].between(BPM_LOW, BPM_HIGH) & frame["bpm"].notna()
        frame = frame[
            np.isfinite(frame["gsr"])
            & np.isfinite(frame["temp_c"])
            & frame["temp_c"].between(OBJECT_TEMP_C_LOW, OBJECT_TEMP_C_HIGH)
        ].copy()
        cleaned.append(_assign_segments(frame)[SENSOR_COLUMNS])
        del payload, wrist, bvp, eda, temp, labels, frame
        gc.collect()

    return pd.concat(cleaned, ignore_index=True)


def _read_hhiss_signal(path: Path, value_column: str) -> pd.DataFrame:
    frame = pd.read_csv(path, usecols=["time", value_column, "label", "state"])
    frame[value_column] = pd.to_numeric(frame[value_column], errors="coerce")
    frame["time"] = pd.to_numeric(frame["time"], errors="coerce")
    frame = frame[frame["state"].isin(["calm", "stress"])]
    return (
        frame.groupby(["time", "label", "state"], as_index=False, observed=True)[value_column]
        .mean()
    )


def clean_hhiss(hhiss_root: Path) -> pd.DataFrame:
    subject_dirs = sorted(path for path in hhiss_root.iterdir() if path.is_dir())
    if not subject_dirs:
        raise FileNotFoundError(f"No HHISS subject folders found under {hhiss_root}")

    cleaned: list[pd.DataFrame] = []
    for subject_dir in subject_dirs:
        print(f"HHISS {subject_dir.name}: cleaning", flush=True)
        hr = _read_hhiss_signal(subject_dir / "hr.csv", "hr")
        eda = _read_hhiss_signal(subject_dir / "eda.csv", "eda")
        temp = _read_hhiss_signal(subject_dir / "temp.csv", "temp")
        frame = hr.merge(eda, on=["time", "label", "state"], how="inner")
        frame = frame.merge(temp, on=["time", "label", "state"], how="inner")
        frame = frame.rename(columns={"hr": "bpm", "eda": "gsr", "temp": "temp_c", "label": "task"})
        frame = frame[
            np.isfinite(frame["bpm"])
            & np.isfinite(frame["gsr"])
            & np.isfinite(frame["temp_c"])
            & frame["gsr"].ge(0)
            & frame["temp_c"].between(OBJECT_TEMP_C_LOW, OBJECT_TEMP_C_HIGH)
        ].copy()
        frame["bpm_valid"] = frame["bpm"].between(BPM_LOW, BPM_HIGH)
        frame.loc[~frame["bpm_valid"], "bpm"] = np.nan
        frame["condition"] = frame["state"].map({"calm": "baseline", "stress": "stress"})
        frame["label"] = frame["condition"]
        frame["dataset"] = "hhiss"
        subject_number = subject_dir.name.split("_")[1]
        frame["subject_id"] = f"HHISS_{subject_number}"
        frame["timestamp_ms"] = (frame["time"] * 1000).round().astype(np.int64)
        frame = _assign_segments(frame)
        cleaned.append(frame[SENSOR_COLUMNS])

    return pd.concat(cleaned, ignore_index=True)


def build_features(sensors: pd.DataFrame) -> pd.DataFrame:
    tables: list[pd.DataFrame] = []
    groups = sensors.groupby(["dataset", "subject_id", "segment_id"], sort=False)
    for (dataset, subject_id, segment_id), segment in groups:
        if len(segment) < 30:
            continue
        features = build_feature_table(segment.reset_index(drop=True), subject_id=subject_id)
        if not features.empty:
            features.insert(0, "dataset_source", dataset)
            features.insert(1, "segment_source", int(segment_id))
            tables.append(features)
    if not tables:
        raise RuntimeError("No 30-second training windows were produced")
    return pd.concat(tables, ignore_index=True)


def _validate(sensors: pd.DataFrame, features_with_source: pd.DataFrame) -> None:
    if set(sensors["dataset"].unique()) != {"wesad", "hhiss"}:
        raise ValueError("Both WESAD and HHISS must be present in the cleaned sensor table")
    if set(sensors["label"].unique()) != {"baseline", "stress"}:
        raise ValueError("Cleaned labels must be exactly baseline and stress")
    if sensors["subject_id"].nunique() != 61:
        raise ValueError(f"Expected 61 subjects, found {sensors['subject_id'].nunique()}")
    if sensors.duplicated(["dataset", "subject_id", "timestamp_ms"]).any():
        raise ValueError("Duplicate subject timestamps remain after cleaning")

    feature_values = features_with_source[FEATURE_COLUMNS].to_numpy(dtype=float)
    if not np.isfinite(feature_values).all():
        raise ValueError("Feature table contains NaN or infinite values")
    if set(features_with_source["label"].unique()) != {"baseline", "stress"}:
        raise ValueError("Feature labels must be exactly baseline and stress")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wesad-root", type=Path, default=REPO_ROOT / "Datasets" / "WESAD")
    parser.add_argument(
        "--hhiss-root",
        type=Path,
        default=REPO_ROOT / "Datasets" / "hhiss_control" / "data" / "HHISS_control_dataset",
    )
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "Datasets" / "processed")
    parser.add_argument("--feature-dir", type=Path, default=REPO_ROOT / "data" / "features")
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    args.feature_dir.mkdir(parents=True, exist_ok=True)

    wesad = clean_wesad(args.wesad_root)
    hhiss = clean_hhiss(args.hhiss_root)
    sensors = pd.concat([wesad, hhiss], ignore_index=True)
    features_with_source = build_features(sensors)
    _validate(sensors, features_with_source)

    wesad_sensor_path = args.output_dir / "wesad_sensors_1hz.parquet"
    hhiss_sensor_path = args.output_dir / "hhiss_sensors_1hz.parquet"
    combined_sensor_path = args.output_dir / "sensors_wesad_hhiss_1hz.parquet"
    wesad_feature_path = args.output_dir / "wesad_features_30s.parquet"
    hhiss_feature_path = args.output_dir / "hhiss_features_30s.parquet"
    combined_feature_path = args.output_dir / "features_wesad_hhiss_v1.parquet"
    training_feature_path = args.feature_dir / "features_wesad_hhiss_v1.parquet"

    wesad.to_parquet(wesad_sensor_path, index=False, compression="zstd")
    hhiss.to_parquet(hhiss_sensor_path, index=False, compression="zstd")
    sensors.to_parquet(combined_sensor_path, index=False, compression="zstd")

    clean_features = features_with_source.drop(columns=["dataset_source", "segment_source"])
    clean_features = clean_features[FEATURE_COLUMNS_WITH_META]
    features_with_source.loc[features_with_source["dataset_source"] == "wesad", FEATURE_COLUMNS_WITH_META].to_parquet(
        wesad_feature_path, index=False, compression="zstd"
    )
    features_with_source.loc[features_with_source["dataset_source"] == "hhiss", FEATURE_COLUMNS_WITH_META].to_parquet(
        hhiss_feature_path, index=False, compression="zstd"
    )
    clean_features.to_parquet(combined_feature_path, index=False, compression="zstd")
    clean_features.to_parquet(training_feature_path, index=False, compression="zstd")

    summary = {
        "sensor_rows": int(len(sensors)),
        "feature_windows": int(len(clean_features)),
        "subjects": int(sensors["subject_id"].nunique()),
        "sensor_rows_by_dataset": {k: int(v) for k, v in sensors.groupby("dataset").size().items()},
        "windows_by_dataset": {
            k: int(v) for k, v in features_with_source.groupby("dataset_source").size().items()
        },
        "windows_by_label": {k: int(v) for k, v in clean_features.groupby("label").size().items()},
        "feature_columns": FEATURE_COLUMNS,
        "sha256": {
            combined_sensor_path.name: _sha256(combined_sensor_path),
            combined_feature_path.name: _sha256(combined_feature_path),
        },
    }
    (args.output_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
