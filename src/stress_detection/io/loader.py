"""Selected-dataset loader for the three deployed sensor channels.

Each loader reads one condition file, applies minimal structural transforms
(renames, column selection, condition tag), and returns a typed DataFrame.
No cleaning is done here - see cleaner.py.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Literal

import pandas as pd

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).parents[3]

_SENSOR_KEEP = [
    "timestamp_ms",
    "bpm",
    "avg_bpm",
    "temp_c",
    "gsr",
    "label",
    "condition",
]

_SELECTED_SENSORS = _REPO_ROOT / "Datasets/processed/sensors_wesad_hhiss_1hz.parquet"


def load_sensors(condition: Literal["baseline", "stress"]) -> pd.DataFrame:
    """Load one multi-sensor recording and return a clean-schema DataFrame.

    Output columns: timestamp_ms, bpm, avg_bpm, temp_c, gsr, label, condition.
    """
    if not _SELECTED_SENSORS.exists():
        raise FileNotFoundError(
            f"Selected sensor table not found: {_SELECTED_SENSORS}. "
            "Run scripts/build_selected_datasets.py."
        )
    df = pd.read_parquet(_SELECTED_SENSORS)
    df = df[df["label"] == condition].copy()
    df["condition"] = condition
    df = df[_SENSOR_KEEP]
    logger.debug("load_sensors(%s): %d rows", condition, len(df))
    return df
