"""Loading the cleaned WESAD + HHISS training set.

One loader is shared by training and evaluation so there is exactly one
definition of the selected model-training dataset. Feature extraction happens
in ``scripts/build_selected_datasets.py``; this module reads its final parquet.

Column order is taken from ``service.features.schema.FEATURE_COLUMNS``, the
canonical 18-column contract shared by the offline pipeline and the live
streamer, rather than from whatever order the parquet happens to have. The set
of columns is verified against it, so a parquet that drifted (renamed, dropped
or added a feature) fails loudly here instead of training a model whose columns
silently disagree with the service's.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from stress_detection.config import get_config
from stress_detection.service.features.schema import FEATURE_COLUMNS, META_COLUMNS

from .common import LABEL_MAP

logger = logging.getLogger(__name__)

SELECTED_FEATURES = "features_wesad_hhiss_v1.parquet"


@dataclass
class Dataset:
    X: np.ndarray
    y: np.ndarray
    groups: np.ndarray
    feature_names: list[str]
    description: str

    @property
    def n_subjects(self) -> int:
        return int(len(np.unique(self.groups)))

    @property
    def n_windows(self) -> int:
        return int(len(self.y))

    def summary(self) -> dict:
        return {
            "description": self.description,
            "n_subjects": self.n_subjects,
            "n_windows": self.n_windows,
            "n_features": len(self.feature_names),
            "feature_names": list(self.feature_names),
            "class_counts": {
                "baseline": int((self.y == 0).sum()),
                "stress": int((self.y == 1).sum()),
            },
            "windows_per_subject": {
                str(s): int((self.groups == s).sum())
                for s in sorted(np.unique(self.groups))
            },
        }


def selected_feature_data_path() -> Path:
    return get_config().paths.data_features / SELECTED_FEATURES


def missing_selected_feature_data() -> list[Path]:
    path = selected_feature_data_path()
    return [] if path.exists() else [path]


def _validate_and_build_dataset(
    frame: pd.DataFrame,
    *,
    description: str,
) -> Dataset:
    """Validate one feature table against the live 18-feature contract."""
    frame = frame[frame["label"].isin(LABEL_MAP)].copy()
    frame["y"] = frame["label"].map(LABEL_MAP)

    available = set(frame.columns) - META_COLUMNS - {"y"}
    expected = set(FEATURE_COLUMNS)
    if available != expected:
        raise ValueError(
            "Feature parquet does not match the canonical 18-column schema. "
            f"Missing: {sorted(expected - available)}; "
            f"unexpected: {sorted(available - expected)}."
        )

    dataset = Dataset(
        X=frame[FEATURE_COLUMNS].to_numpy(dtype=float),
        y=frame["y"].to_numpy(dtype=int),
        groups=frame["subject_id"].to_numpy().astype(str),
        feature_names=list(FEATURE_COLUMNS),
        description=description,
    )
    logger.info(
        "Loaded %d windows, %d subjects, %d features (baseline=%d, stress=%d)",
        dataset.n_windows,
        dataset.n_subjects,
        len(dataset.feature_names),
        (dataset.y == 0).sum(),
        (dataset.y == 1).sum(),
    )
    return dataset


def load_selected_dataset() -> Dataset:
    """Load the cleaned WESAD + HHISS three-sensor training table."""
    path = selected_feature_data_path()
    if not path.exists():
        raise FileNotFoundError(
            f"Missing feature data: {path}. Build it with "
            "python3 scripts/build_selected_datasets.py."
        )
    frame = pd.read_parquet(path)
    subject_count = frame["subject_id"].nunique()
    return _validate_and_build_dataset(
        frame,
        description=(
            f"Cleaned WESAD + HHISS dataset ({subject_count} subjects); "
            "30 s windows at 5 s stride; heart rate, EDA/GSR and skin "
            f"temperature; {SELECTED_FEATURES}"
        ),
    )
