"""Input source abstraction.

One interface with synthetic, CSV replay, serial, and TCP implementations.
The rest of the service consumes SensorSamples from this interface and does not
care which source is active.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from typing import AsyncIterator

from ..physiology import (
    valid_ambient_temp_c as _valid_ambient_temp_c,
    valid_bpm as _valid_bpm,
    valid_object_temp_c,
    valid_spo2 as _valid_spo2,
)


@dataclass
class SensorSample:
    """One 1-Hz sample from the three-sensor wearable."""

    timestamp_ms: int        # service-relative wall-clock ms since stream start
    bpm: float | None        # None if invalid (out of [40,200] or sensor reports 0)
    avg_bpm: float | None
    temp_c: float | None
    gsr: float | None
    # Raw/quality fields are preserved for hardware auditability. The model
    # consumes ``gsr`` (calibrated conductance when available), while these
    # fields make ADC saturation, calibration drift, and dropped samples
    # visible in recordings and the live dashboard.
    gsr_raw: float | None = None
    gsr_voltage: float | None = None
    gsr_valid: bool | None = None
    gsr_quality: float | None = None
    sequence: int | None = None
    # Auxiliary live-only readings. They are shown on the dashboard but are
    # deliberately excluded from the WESAD-trained feature vector. SpO2
    # quality/raw PPG metadata is retained so future training can be audited.
    spo2: float | None = None
    spo2_valid: bool | None = None
    spo2_quality: float | None = None
    ambient_temp_c: float | None = None
    # Calibrated display-only estimate; ``temp_c`` remains the skin/object
    # temperature consumed by the existing model feature pipeline.
    body_temp_c: float | None = None
    ir: float | None = None
    red: float | None = None
    finger_present: bool | None = None
    # source-specific metadata
    source_label: str | None = None   # only present from csv_replay

    def to_dict(self) -> dict:
        """JSON-serialisable view (used by the broadcaster and session manager)."""
        return asdict(self)


def valid_bpm(value: float | None) -> float | None:
    """Apply the Phase 1 BPM validity rule.

    Returns the value if it is inside [40, 200], otherwise None. A reported 0
    (PPG sensor init) falls outside the range and becomes None.
    """
    return _valid_bpm(value)


def valid_spo2(value: float | None) -> float | None:
    """Return a finite SpO2 percentage in the supported sensor range.

    The MAX30105 breakout is not a medical pulse oximeter. This gate is a
    transport/data-quality rule, not a clinical diagnosis: it rejects missing,
    saturated, and mathematically unstable ratio estimates without inventing
    values by clipping them to 80--100%.
    """
    return _valid_spo2(value)


def valid_body_temp_c(value: float | None) -> float | None:
    """Return a plausible contact-dependent wrist/skin temperature in °C."""
    return valid_object_temp_c(value)


def valid_ambient_temp_c(value: float | None) -> float | None:
    """Return an in-scope ambient temperature in °C."""
    return _valid_ambient_temp_c(value)


class SensorSource(ABC):
    """Async source of SensorSamples."""

    @abstractmethod
    async def stream(self) -> AsyncIterator[SensorSample]:
        """Yield SensorSamples at roughly the configured rate. Async generator."""
        ...

    @abstractmethod
    async def start(self) -> None:
        """Acquire resources (open files / ports / sockets)."""
        ...

    @abstractmethod
    async def stop(self) -> None:
        """Release resources. Safe to call multiple times."""
        ...
