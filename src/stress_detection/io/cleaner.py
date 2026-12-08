"""Cleaning functions for wearable DataFrames.

These operate on DataFrames produced by loader.py.
No imputation is performed - invalid values are flagged or dropped,
but row alignment is preserved wherever possible.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from stress_detection.service.physiology import (
    BPM_HIGH,
    BPM_LOW,
    OBJECT_TEMP_C_HIGH,
    OBJECT_TEMP_C_LOW,
    SPO2_HIGH,
    SPO2_LOW,
)

logger = logging.getLogger(__name__)


def clean_sensors(df: pd.DataFrame) -> pd.DataFrame:
    """Clean a sensors DataFrame loaded by load_sensors().

    Steps:
    1. Drop rows where ``temp_c`` is outside the project's body/skin range
       (22--42 °C), including temperature-sensor warmup values.
    2. Add bpm_valid bool column: False where bpm is outside [40, 200].
       Set bpm to NaN for those rows - row is kept for other channel alignment.
    3. If an optional SpO2 column exists, add/use spo2_valid and set values
       outside 70–100% to NaN. This preserves future optical data without
       changing the current 18-feature stress schema.
    """
    df = df.copy()

    before = len(df)
    temp_mask = pd.to_numeric(df["temp_c"], errors="coerce").between(
        OBJECT_TEMP_C_LOW, OBJECT_TEMP_C_HIGH
    )
    df = df[temp_mask].reset_index(drop=True)
    dropped_temperature = before - len(df)
    logger.debug(
        "clean_sensors: dropped %d rows with temp_c outside [%.0f, %.0f] °C",
        dropped_temperature, OBJECT_TEMP_C_LOW, OBJECT_TEMP_C_HIGH,
    )

    invalid_mask = (df["bpm"] < BPM_LOW) | (df["bpm"] > BPM_HIGH)
    df["bpm_valid"] = ~invalid_mask
    df.loc[invalid_mask, "bpm"] = np.nan
    logger.debug(
        "clean_sensors: flagged %d invalid bpm rows (outside [%d, %d])",
        invalid_mask.sum(), BPM_LOW, BPM_HIGH,
    )

    if "spo2" in df.columns:
        spo2 = pd.to_numeric(df["spo2"], errors="coerce")
        valid_spo2 = spo2.between(SPO2_LOW, SPO2_HIGH) & spo2.notna()
        if "spo2_valid" in df.columns:
            valid_spo2 &= df["spo2_valid"].fillna(False).astype(bool)
        df["spo2_valid"] = valid_spo2.astype(bool)
        df.loc[~valid_spo2, "spo2"] = np.nan
        logger.debug(
            "clean_sensors: flagged %d invalid spo2 rows (outside [%.0f,%.0f] or quality gate)",
            (~valid_spo2).sum(), SPO2_LOW, SPO2_HIGH,
        )

    return df
