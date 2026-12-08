"""Application-level plausibility gates for wearable vital signs.

These limits are data-quality gates, not diagnostic or emergency thresholds.
Values outside a gate become ``None`` so they cannot silently enter feature
extraction as if they were trustworthy measurements.  The temperature limits
are intentionally narrower than the MLX90614's electrical measurement range:
the model is trained on wrist/skin temperatures, not arbitrary IR object
temperatures.
"""

from __future__ import annotations

import math

# Keep BPM aligned with the training cleaner and the PPG beat detector.  The
# upper bound is deliberately above a resting heart-rate range so exercise or
# acute stress is not silently discarded.  It is not a clinical alert limit.
BPM_LOW = 40.0
BPM_HIGH = 200.0

# FDA pulse-oximeter performance guidance uses 70--100% as the validated
# saturation range.  Healthy resting values are commonly 95--100%, but lower
# values must remain representable for quality review rather than being
# clipped into a healthy-looking number.
SPO2_LOW = 70.0
SPO2_HIGH = 100.0

# MLX90614 object temperature is used as a contact-dependent wrist/skin proxy.
# 22--42 °C is an application range for this project, not the sensor's full
# hardware range (-70--380 °C).  The selected WESAD/HHISS training rows fall
# comfortably inside this interval.  Keep this range for ``temp_c`` because
# that is the feature the existing model was trained on.
OBJECT_TEMP_C_LOW = 22.0
OBJECT_TEMP_C_HIGH = 42.0

# A non-contact MLX90614 object reading is not a core-temperature measurement:
# exposed skin commonly reads several degrees below an oral/axillary
# thermometer.  The live UI therefore gets a separate calibrated estimate,
# while ``temp_c`` remains the raw skin-compatible model feature.  The default
# offset is an initial calibration for this wearable; it can be overridden by
# ``STRESS_BODY_TEMP_OFFSET_C`` and should be checked against a thermometer.
BODY_TEMP_OFFSET_C = 5.0
BODY_TEMP_C_LOW = 30.0
BODY_TEMP_C_HIGH = 45.0

# Ambient temperature gate requested for the wearable deployment.  The MLX90614
# can measure a wider range, but values outside this band are out of scope for
# this project's indoor/body-worn use and should be shown as unavailable.
AMBIENT_TEMP_C_LOW = 10.0
AMBIENT_TEMP_C_HIGH = 45.0


def _finite_in_range(value: float | None, low: float, high: float) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number < low or number > high:
        return None
    return number


def valid_bpm(value: float | None) -> float | None:
    return _finite_in_range(value, BPM_LOW, BPM_HIGH)


def valid_spo2(value: float | None) -> float | None:
    return _finite_in_range(value, SPO2_LOW, SPO2_HIGH)


def valid_object_temp_c(value: float | None) -> float | None:
    return _finite_in_range(value, OBJECT_TEMP_C_LOW, OBJECT_TEMP_C_HIGH)


def calibrated_body_temp_c(
    object_temp_c: float | None,
    offset_c: float = BODY_TEMP_OFFSET_C,
) -> float | None:
    """Return a calibrated body-temperature *estimate* from skin IR data.

    This is deliberately not used as a clinical measurement or as a training
    feature.  Values outside 30--45 °C are rejected rather than clipped, so a
    lost finger or a cold target cannot be displayed as a false vital sign.
    """
    skin = valid_object_temp_c(object_temp_c)
    if skin is None:
        return None
    try:
        corrected = float(skin) + float(offset_c)
    except (TypeError, ValueError):
        return None
    return _finite_in_range(corrected, BODY_TEMP_C_LOW, BODY_TEMP_C_HIGH)


def valid_ambient_temp_c(value: float | None) -> float | None:
    return _finite_in_range(value, AMBIENT_TEMP_C_LOW, AMBIENT_TEMP_C_HIGH)


__all__ = [
    "AMBIENT_TEMP_C_HIGH",
    "AMBIENT_TEMP_C_LOW",
    "BPM_HIGH",
    "BPM_LOW",
    "BODY_TEMP_C_HIGH",
    "BODY_TEMP_C_LOW",
    "BODY_TEMP_OFFSET_C",
    "OBJECT_TEMP_C_HIGH",
    "OBJECT_TEMP_C_LOW",
    "SPO2_HIGH",
    "SPO2_LOW",
    "calibrated_body_temp_c",
    "valid_ambient_temp_c",
    "valid_bpm",
    "valid_object_temp_c",
    "valid_spo2",
]
