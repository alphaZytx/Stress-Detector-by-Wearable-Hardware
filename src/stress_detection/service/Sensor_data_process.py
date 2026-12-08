"""PC-side processing for raw ESP8266 sensor packets.

The NodeMCU intentionally performs acquisition only.  It emits timestamped
``PPG``, ``GSR`` and ``TEMP`` records; this module turns those records into the
one-second :class:`~stress_detection.service.sources.base.SensorSample` used by
the rest of the service.  Keeping the algorithms here makes calibration and
feature preparation reproducible and lets them evolve without reflashing the
wearable.

The processor is deliberately stateful: PPG beat detection and optical SpO2
need a rolling history, while GSR calibration needs the first no-contact
samples.  ``process_line`` returns ``None`` for raw lines until one complete
one-second sample has been assembled.
"""

from __future__ import annotations

import math
import os
from collections import deque
from dataclasses import asdict, dataclass

import numpy as np
from scipy.signal import butter, find_peaks, sosfiltfilt

from .physiology import (
    BPM_HIGH,
    BPM_LOW,
    SPO2_HIGH,
    SPO2_LOW,
    valid_ambient_temp_c,
    valid_bpm,
    calibrated_body_temp_c,
    valid_object_temp_c,
    valid_spo2,
)

PPG_FINGER_IR_THRESHOLD = 50_000.0
PPG_CONTACT_WINDOW_S = 2.0
PPG_SAMPLE_RATE_HZ = 100
GSR_SAMPLE_RATE_HZ = 20
OUTPUT_PERIOD_MS = 1_000
SPO2_WINDOW_S = 4.0
SPO2_HOLD_S = 3.0
GSR_ADC_MAX = 1_023
# Seeed's Grove-GSR circuit uses a 10-bit ADC and documents 512 as the
# nominal no-contact calibration point.  A user may still capture a higher
# custom baseline; the processor keeps the larger of that baseline and 512 so
# accidentally starting with a finger attached cannot make every later sample
# invalid.
GSR_REFERENCE_RAW = 512.0
GSR_ADC_FULL_SCALE_VOLTS = 3.30
GSR_CALIBRATION_SAMPLES = 20
GSR_CALIBRATION_MARGIN = 8.0


@dataclass(frozen=True)
class RawPacket:
    """A normalized raw packet emitted by the acquisition firmware."""

    kind: str
    timestamp_ms: int
    values: tuple[float, ...]
    sequence: int | None = None


@dataclass
class ProcessedSensorSample:
    """Transport-neutral processed sample returned to the serial adapter."""

    timestamp_ms: int
    bpm: float | None
    avg_bpm: float | None
    temp_c: float | None
    gsr: float | None
    gsr_raw: float | None = None
    gsr_voltage: float | None = None
    gsr_valid: bool | None = None
    gsr_quality: float | None = None
    sequence: int | None = None
    spo2: float | None = None
    spo2_valid: bool | None = None
    spo2_quality: float | None = None
    ambient_temp_c: float | None = None
    # Calibrated display-only estimate. ``temp_c`` remains the skin/object
    # temperature used by the existing HR+GSR+temperature model.
    body_temp_c: float | None = None
    ir: float | None = None
    red: float | None = None
    finger_present: bool | None = None
    source_label: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _number(value: str | None) -> float | None:
    if value is None or value.strip().upper() in {"", "NA", "NAN", "NULL"}:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _integer(value: str | None) -> int | None:
    number = _number(value)
    if number is None or not number.is_integer():
        return None
    return int(number)


def _valid_bpm(value: float | None) -> float | None:
    return valid_bpm(value)


def _valid_spo2(value: float | None) -> float | None:
    return valid_spo2(value)


class SensorDataProcessor:
    """Convert raw wearable packets into canonical one-second sensor samples.

    The first ``gsr_calibration_samples`` GSR readings establish the divider
    baseline.  A no-contact startup is preferred, but an attached-finger
    startup safely falls back to the documented reference baseline instead of
    making every subsequent GSR sample invalid.
    """

    def __init__(
        self,
        *,
        ppg_sample_rate_hz: int = PPG_SAMPLE_RATE_HZ,
        gsr_sample_rate_hz: int = GSR_SAMPLE_RATE_HZ,
        gsr_calibration_samples: int = GSR_CALIBRATION_SAMPLES,
        body_temp_offset_c: float | None = None,
    ) -> None:
        if ppg_sample_rate_hz <= 0 or gsr_sample_rate_hz <= 0:
            raise ValueError("sample rates must be positive")
        if gsr_calibration_samples <= 0:
            raise ValueError("gsr_calibration_samples must be positive")
        self.ppg_sample_rate_hz = int(ppg_sample_rate_hz)
        self.gsr_sample_rate_hz = int(gsr_sample_rate_hz)
        self.gsr_calibration_samples = int(gsr_calibration_samples)
        if body_temp_offset_c is None:
            body_temp_offset_c = float(os.getenv("STRESS_BODY_TEMP_OFFSET_C", "5.0"))
        if not math.isfinite(float(body_temp_offset_c)):
            raise ValueError("body_temp_offset_c must be finite")
        self.body_temp_offset_c = float(body_temp_offset_c)
        self.reset()

    def reset(self) -> None:
        """Reset stream state after a board reboot or serial reconnect."""
        self._ppg: deque[tuple[int, float, float, int | None]] = deque(
            maxlen=self.ppg_sample_rate_hz * 12
        )
        self._gsr_window: list[float] = []
        self._gsr_calibration: list[float] = []
        self._gsr_calibration_raw: float | None = None
        self._object_temp_c: float | None = None
        self._ambient_temp_c: float | None = None
        self._bpm_history: deque[float] = deque(maxlen=4)
        self._spo2: float | None = None
        self._spo2_quality = 0.0
        self._spo2_history: deque[float] = deque(maxlen=5)
        self._last_spo2_timestamp_ms: int | None = None
        self._latest_gsr_raw: float | None = None
        self._latest_gsr_timestamp_ms: int | None = None
        self._last_gsr_median: float | None = None
        self._latest_temp_timestamp_ms: int | None = None
        self._first_timestamp_ms: int | None = None
        self._next_output_timestamp_ms: int | None = None
        self._output_sequence = 0
        self._last_ppg_timestamp_ms: int | None = None

    @property
    def gsr_calibrated(self) -> bool:
        return self._gsr_calibration_raw is not None

    @property
    def gsr_calibration_raw(self) -> float | None:
        return self._gsr_calibration_raw

    def _set_clock(self, timestamp_ms: int) -> None:
        if self._first_timestamp_ms is not None:
            return
        self._first_timestamp_ms = timestamp_ms
        # Do not emit a partial first second.  The first output is produced
        # after one full second of PPG data has arrived.
        self._next_output_timestamp_ms = timestamp_ms + OUTPUT_PERIOD_MS

    def _parse_packet(self, line: str) -> RawPacket | None:
        parts = [part.strip() for part in line.strip().split(",")]
        if len(parts) < 2:
            return None
        kind = parts[0].upper()
        if kind == "PPG" and len(parts) >= 4:
            timestamp_ms = _integer(parts[1])
            ir = _number(parts[2])
            red = _number(parts[3])
            if timestamp_ms is None or ir is None or red is None:
                return None
            sequence = _integer(parts[4]) if len(parts) >= 5 else None
            return RawPacket(kind, timestamp_ms, (ir, red), sequence)
        if kind == "GSR" and len(parts) >= 3:
            timestamp_ms = _integer(parts[1])
            raw = _number(parts[2])
            if timestamp_ms is None or raw is None or not 0 <= raw <= GSR_ADC_MAX:
                return None
            return RawPacket(kind, timestamp_ms, (raw,))
        if kind == "TEMP" and len(parts) >= 4:
            timestamp_ms = _integer(parts[1])
            object_temp = _number(parts[2])
            ambient_temp = _number(parts[3])
            if timestamp_ms is None:
                return None
            return RawPacket(
                kind,
                timestamp_ms,
                (
                    float("nan") if object_temp is None else object_temp,
                    float("nan") if ambient_temp is None else ambient_temp,
                ),
            )
        return None

    def process_line(self, line: str) -> ProcessedSensorSample | None:
        """Consume one raw firmware line and return a completed 1 Hz sample."""
        packet = self._parse_packet(line)
        if packet is None:
            return None
        self._set_clock(packet.timestamp_ms)
        if packet.kind == "PPG":
            self._accept_ppg(packet)
            return self._maybe_emit(packet.timestamp_ms)
        if packet.kind == "GSR":
            self._accept_gsr(packet)
            return None
        self._accept_temperature(packet)
        return None

    def _accept_ppg(self, packet: RawPacket) -> None:
        ir, red = packet.values
        self._ppg.append((packet.timestamp_ms, ir, red, packet.sequence))
        self._last_ppg_timestamp_ms = packet.timestamp_ms

    def _accept_gsr(self, packet: RawPacket) -> None:
        raw = packet.values[0]
        self._latest_gsr_raw = raw
        self._latest_gsr_timestamp_ms = packet.timestamp_ms
        if self._gsr_calibration_raw is None:
            self._gsr_calibration.append(raw)
            if len(self._gsr_calibration) >= self.gsr_calibration_samples:
                observed_baseline = float(np.median(self._gsr_calibration))
                if (
                    observed_baseline < 10.0
                    or observed_baseline > GSR_ADC_MAX - 2
                ):
                    # An electrically invalid no-contact capture must not
                    # create a false conductance value. Keep it unavailable.
                    self._gsr_calibration_raw = None
                else:
                    # If startup happened with the electrodes already on the
                    # fingers, the observed value can be ~200--250 (as in the
                    # attached capture). Falling back to 512 restores the
                    # documented divider equation instead of rejecting every
                    # live sample as "at baseline".
                    self._gsr_calibration_raw = max(
                        GSR_REFERENCE_RAW, observed_baseline
                    )
                    # Calibration samples are not participant data and must
                    # not leak into the first model window.
                    self._gsr_window = []
            return
        self._gsr_window.append(raw)

    def _accept_temperature(self, packet: RawPacket) -> None:
        object_temp, ambient_temp = packet.values
        body_c = valid_object_temp_c(object_temp)
        ambient_c = valid_ambient_temp_c(ambient_temp)
        if body_c is not None:
            self._object_temp_c = (
                body_c
                if self._object_temp_c is None
                else 0.2 * body_c + 0.8 * self._object_temp_c
            )
        else:
            # Do not expose an impossible/stale object temperature as a body
            # reading. A fresh valid packet will repopulate it.
            self._object_temp_c = None
        if ambient_c is not None:
            self._ambient_temp_c = (
                ambient_c
                if self._ambient_temp_c is None
                else 0.2 * ambient_c + 0.8 * self._ambient_temp_c
            )
        else:
            self._ambient_temp_c = None
        self._latest_temp_timestamp_ms = packet.timestamp_ms

    def _maybe_emit(self, timestamp_ms: int) -> ProcessedSensorSample | None:
        next_output = self._next_output_timestamp_ms
        if next_output is None or timestamp_ms < next_output:
            return None
        # A large USB gap should not fabricate several identical samples.  The
        # next PPG packet starts the next one-second service interval.
        self._next_output_timestamp_ms = timestamp_ms + OUTPUT_PERIOD_MS
        return self._build_sample()

    def _gsr_value(self) -> tuple[float | None, float | None, bool, float]:
        samples = self._gsr_window
        self._gsr_window = []
        expected = max(1, self.gsr_sample_rate_hz)
        valid_count = sum(0 < value < GSR_ADC_MAX - 2 for value in samples)
        quality = min(1.0, valid_count / expected)
        if not samples:
            self._last_gsr_median = None
            return None, None, False, quality
        raw = float(np.median(samples))
        self._last_gsr_median = raw
        voltage = raw * GSR_ADC_FULL_SCALE_VOLTS / GSR_ADC_MAX
        if self._gsr_calibration_raw is None:
            return None, voltage, False, quality
        if valid_count < max(1, math.ceil(expected * 0.75)):
            return None, voltage, False, quality
        if raw >= self._gsr_calibration_raw - GSR_CALIBRATION_MARGIN:
            return None, voltage, False, quality
        resistance_ohms = (
            (1024.0 + 2.0 * raw) * 10_000.0
            / (self._gsr_calibration_raw - raw)
        )
        conductance = 1_000_000.0 / resistance_ohms
        if not math.isfinite(conductance) or not 0.0 <= conductance <= 1_000.0:
            return None, voltage, False, quality
        return (
            conductance,
            voltage,
            True,
            quality,
        )

    def _finger_present(self) -> bool:
        if not self._ppg:
            return False
        # A single short optical dropout should not make the dashboard declare
        # "no finger". Use a two-second contact window and require a clear
        # majority of usable IR samples instead of trusting only the last line.
        recent = list(self._ppg)[
            -max(1, int(round(self.ppg_sample_rate_hz * PPG_CONTACT_WINDOW_S))):
        ]
        if len(recent) < 3:
            return False
        ir = np.asarray([row[1] for row in recent], dtype=float)
        finite = np.isfinite(ir)
        if not finite.any():
            return False
        valid_ir = ir[finite]
        high_fraction = float(np.mean(valid_ir >= PPG_FINGER_IR_THRESHOLD))
        return high_fraction >= 0.60 and float(np.median(valid_ir)) >= PPG_FINGER_IR_THRESHOLD

    def _regularized_ppg(
        self, rows: list[tuple[int, float, float, int | None]]
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
        """Return PPG on its acquisition clock, interpolating packet gaps.

        Sequence numbers are emitted by the updated firmware.  When present,
        they preserve elapsed sensor time even if a serial packet is delayed
        or lost.  Four-column legacy packets fall back to packet order, which
        is still safer than using the timestamp created during serial output.
        """
        rate = float(self.ppg_sample_rate_hz)
        ir = np.asarray([row[1] for row in rows], dtype=float)
        red = np.asarray([row[2] for row in rows], dtype=float)
        sequences = [row[3] for row in rows]
        if all(sequence is not None for sequence in sequences):
            sequence_axis = np.asarray(sequences, dtype=float)
            if (
                len(sequence_axis) >= 2
                and np.isfinite(sequence_axis).all()
                and np.all(np.diff(sequence_axis) > 0)
            ):
                regular_axis = np.arange(
                    sequence_axis[0], sequence_axis[-1] + 1.0, dtype=float
                )
                ir = np.interp(regular_axis, sequence_axis, ir)
                red = np.interp(regular_axis, sequence_axis, red)
                return regular_axis, ir, red, rate
        axis = np.arange(len(rows), dtype=float)
        return axis, ir, red, rate

    @staticmethod
    def _bandpass_ppg(values: np.ndarray, sample_rate: float) -> np.ndarray:
        """Keep the cardiac band and suppress baseline drift/motion noise."""
        high = min(4.0, sample_rate * 0.45)
        if high <= 0.8 or len(values) < 20:
            return values - np.median(values)
        try:
            sos = butter(3, [0.5, high], btype="bandpass", fs=sample_rate, output="sos")
            return sosfiltfilt(sos, values)
        except ValueError:
            # Very short test/reconnect buffers cannot satisfy filtfilt's edge
            # padding requirement; the downstream prominence gate still works.
            return values - np.median(values)

    def _estimate_bpm(self) -> tuple[float | None, float | None]:
        if len(self._ppg) < self.ppg_sample_rate_hz * 2 or not self._finger_present():
            return None, None
        rows = list(self._ppg)
        axis, values, _, sample_rate = self._regularized_ppg(rows)
        if not np.isfinite(values).all():
            return None, None
        ac = self._bandpass_ppg(values, sample_rate)
        if not np.isfinite(ac).all() or float(np.std(ac)) <= 1e-9:
            return None, None
        # Ignore filter edges and require a meaningful pulse prominence. The
        # previous 0.35*std threshold accepted motion spikes as heart beats.
        edge = max(3, int(round(sample_rate * 0.35)))
        search = ac.copy()
        search[:edge] = -np.inf
        search[-edge:] = -np.inf
        prominence = max(float(np.std(ac)) * 0.65, 1.0)
        peaks, _ = find_peaks(
            search,
            distance=max(1, int(round(sample_rate * 60 / 180))),
            prominence=prominence,
        )
        if len(peaks) < 2:
            return None, None
        intervals = np.diff(axis[peaks]) / sample_rate
        intervals = intervals[(intervals >= 60.0 / 180.0) & (intervals <= 60.0 / 40.0)]
        if len(intervals) == 0:
            return None, None
        bpms = 60.0 / intervals
        # Reject isolated inter-peak errors using a median/MAD gate. This is
        # deliberately separate from the broad application plausibility gate.
        center = float(np.median(bpms))
        mad = float(np.median(np.abs(bpms - center)))
        tolerance = max(8.0, 3.0 * mad)
        bpms = bpms[np.abs(bpms - center) <= tolerance]
        if len(bpms) == 0:
            return None, None
        bpm = _valid_bpm(float(np.median(bpms)))
        if bpm is None:
            return None, None
        # Keep one noisy window from producing a visible jump. A genuine rate
        # change is admitted after several consistent windows.
        if len(self._bpm_history) >= 2:
            history_center = float(np.median(self._bpm_history))
            if abs(bpm - history_center) > max(20.0, 0.30 * history_center):
                bpm = history_center
        self._bpm_history.append(bpm)
        smoothed = float(np.median(self._bpm_history))
        return smoothed, smoothed

    def _estimate_spo2(self) -> tuple[float | None, bool, float]:
        if not self._ppg:
            return None, False, 0.0
        rows = list(self._ppg)
        timestamps = np.asarray([row[0] for row in rows], dtype=float)
        sample_rate = float(self.ppg_sample_rate_hz)
        window_len = max(60, int(round(sample_rate * SPO2_WINDOW_S)))
        recent = rows[-window_len:]
        timestamps = np.asarray([row[0] for row in recent], dtype=float)
        _, ir, red, sample_rate = self._regularized_ppg(recent)
        raw_ir = np.asarray([row[1] for row in recent], dtype=float)
        raw_red = np.asarray([row[2] for row in recent], dtype=float)
        raw_finite = np.isfinite(raw_ir) & np.isfinite(raw_red)
        raw_finger = raw_finite & (raw_ir >= PPG_FINGER_IR_THRESHOLD)
        contact_quality = float(np.mean(raw_finger)) if len(raw_finger) else 0.0
        finite = np.isfinite(ir) & np.isfinite(red)
        finger = finite & (ir >= PPG_FINGER_IR_THRESHOLD)
        minimum_samples = max(60, int(round(sample_rate * 2.0)))
        if len(ir) < minimum_samples or contact_quality < 0.70:
            return self._spo2_hold_or_missing(timestamps, contact_quality)

        # Repair only short optical dropouts before filtering. Long gaps are
        # rejected by the contact-quality gate above; interpolation prevents a
        # single low FIFO sample from destroying an otherwise good four-second
        # ratio estimate.
        valid = finger
        valid_indices = np.flatnonzero(valid)
        if len(valid_indices) < minimum_samples:
            return self._spo2_hold_or_missing(timestamps, contact_quality)
        positions = np.arange(len(ir), dtype=float)
        ir = np.interp(positions, valid_indices, ir[valid])
        red = np.interp(positions, valid_indices, red[valid])
        ir_dc = float(np.median(ir))
        red_dc = float(np.median(red))
        if ir_dc <= 0 or red_dc <= 0:
            return self._spo2_hold_or_missing(timestamps, contact_quality)

        # Use the cardiac band for AC energy. This removes slow LED/ambient
        # drift and makes the estimate less sensitive to USB-window alignment.
        ir_ac_signal = self._bandpass_ppg(ir, sample_rate)
        red_ac_signal = self._bandpass_ppg(red, sample_rate)
        ir_ac = float(np.sqrt(np.mean(np.square(ir_ac_signal))))
        red_ac = float(np.sqrt(np.mean(np.square(red_ac_signal))))
        ir_perfusion = ir_ac / ir_dc
        red_perfusion = red_ac / red_dc
        if ir_perfusion < 0.0005 or red_perfusion < 0.0002:
            return self._spo2_hold_or_missing(timestamps, contact_quality)
        ratio = red_perfusion / ir_perfusion
        estimate = 110.0 - 25.0 * ratio
        if not SPO2_LOW <= estimate <= SPO2_HIGH or not 0.20 <= ratio <= 1.60:
            return self._spo2_hold_or_missing(timestamps, contact_quality)

        signal_quality = min(
            1.0,
            max(0.0, (ir_perfusion - 0.0005) / 0.010)
            * max(0.0, min(1.0, (red_perfusion - 0.0002) / 0.006)),
        )
        sample_quality = min(1.0, len(valid_indices) / max(1.0, sample_rate * SPO2_WINDOW_S))
        quality = 0.45 * contact_quality + 0.40 * signal_quality + 0.15 * sample_quality
        if quality < 0.40:
            return self._spo2_hold_or_missing(timestamps, quality)

        self._spo2_history.append(float(estimate))
        self._spo2 = _valid_spo2(float(np.median(self._spo2_history)))
        self._spo2_quality = quality
        self._last_spo2_timestamp_ms = int(timestamps[-1])
        return self._spo2, self._spo2 is not None, quality

    def _spo2_hold_or_missing(
        self, timestamps: np.ndarray, quality: float
    ) -> tuple[float | None, bool, float]:
        """Bridge a brief noisy SpO2 window without hiding contact loss."""
        previous_quality = self._spo2_quality
        self._spo2_quality = max(0.0, float(quality))
        now = int(timestamps[-1]) if len(timestamps) else None
        if (
            self._spo2 is not None
            and self._last_spo2_timestamp_ms is not None
            and now is not None
            and now - self._last_spo2_timestamp_ms <= SPO2_HOLD_S * 1000
        ):
            # Lower quality communicates that this is a short last-known hold,
            # not a fresh measurement. A real finger removal is still hidden by
            # _build_sample because it requires current contact.
            held_quality = min(0.39, max(0.10, previous_quality * 0.75))
            self._spo2_quality = held_quality
            return self._spo2, True, held_quality
        return None, False, self._spo2_quality

    def _build_sample(self) -> ProcessedSensorSample:
        gsr, gsr_voltage, gsr_valid, gsr_quality = self._gsr_value()
        finger_present = self._finger_present()
        bpm, avg_bpm = self._estimate_bpm()
        spo2, spo2_valid, spo2_quality = self._estimate_spo2()
        body_temp = calibrated_body_temp_c(
            self._object_temp_c, self.body_temp_offset_c
        )
        sample = ProcessedSensorSample(
            timestamp_ms=self._output_sequence * OUTPUT_PERIOD_MS,
            bpm=bpm,
            avg_bpm=avg_bpm,
            temp_c=self._object_temp_c if finger_present else None,
            gsr=gsr,
            gsr_raw=self._last_gsr_median,
            gsr_voltage=gsr_voltage,
            gsr_valid=gsr_valid,
            gsr_quality=gsr_quality,
            sequence=self._output_sequence,
            spo2=spo2 if finger_present else None,
            spo2_valid=spo2_valid and finger_present,
            spo2_quality=spo2_quality if finger_present else 0.0,
            ambient_temp_c=self._ambient_temp_c,
            body_temp_c=body_temp if finger_present else None,
            ir=self._ppg[-1][1] if self._ppg else None,
            red=self._ppg[-1][2] if self._ppg else None,
            finger_present=finger_present,
        )
        self._output_sequence += 1
        return sample


__all__ = ["ProcessedSensorSample", "RawPacket", "SensorDataProcessor"]
