"""Serial input source - transports ESP8266 NodeMCU lines over USB.

The current thin firmware emits high-rate raw records:

    PPG,timestamp_ms,ir,red,sequence
    GSR,timestamp_ms,adc_raw
    TEMP,timestamp_ms,object_temp_c,ambient_temp_c

``SensorDataProcessor`` performs calibration, BPM/SpO2 estimation, and one-Hz
aggregation on the PC.  Older five-/ten-/sixteen-column processed recordings
remain accepted for backwards compatibility. See docs/hardware_serial_format.md.

Robustness (per the 4.2 brief):
  * Malformed / partial / header lines are logged and skipped - never crash.
  * If the USB port disappears mid-stream (device unplugged), the reader closes
    the handle and retries opening it with a bounded backoff, then resumes.

Stream timing: like CsvReplaySource, timestamp_ms is a fixed 1000 ms per sample
(sample_index * 1000), NOT the firmware's own timestamp. This keeps the
FeatureStreamer's count-based 30 s window / 5 s stride identical to the Phase 1
training pipeline regardless of serial jitter or a dropped sample.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from pathlib import Path
from typing import AsyncIterator

from ..config import SerialConfig
from ..Sensor_data_process import SensorDataProcessor
from ..physiology import calibrated_body_temp_c
from .base import (
    SensorSample,
    SensorSource,
    valid_ambient_temp_c,
    valid_body_temp_c,
    valid_bpm,
    valid_spo2,
)

logger = logging.getLogger(__name__)

# Canonical live-wire field order (the recorded-CSV header minus `label`).
_FIELDS = ["timestamp_ms", "bpm", "avg_bpm", "gsr_us", "temp_c"]
_MIN_FIELDS = len(_FIELDS)

_SAMPLE_PERIOD_MS = 1000  # 1 Hz data - fixed stream clock (see module docstring)
_RECONNECT_BACKOFF_S = 2.0
_MAX_RECONNECT_ATTEMPTS = 5

_LABELED_LINE = re.compile(
    r"BPM:\s*(?P<bpm>[\d.]+)\s*\|\s*"
    r"SPO2:\s*(?P<spo2>NA|[\d.]+)\s*\|\s*"
    r"ObjTemp:\s*(?P<object_temp>NA|[-\d.]+)\s*\|\s*"
    r"AmbTemp:\s*(?P<ambient_temp>NA|[-\d.]+)\s*\|\s*"
    r"GSR:\s*(?P<gsr>[-\d.]+)\s*\|\s*"
    r"IR:\s*(?P<ir>[-\d.]+)(?P<no_finger>\s*\|\s*No finger)?",
    re.IGNORECASE,
)


class SerialSource(SensorSource):
    def __init__(self, cfg: SerialConfig):
        self._port = cfg.port
        self._baudrate = cfg.baudrate
        # Keep a plain-text copy of the incoming hardware stream alongside the
        # project so it can be inspected independently of the SQLite session
        # database. One line is flushed immediately after it is received.
        self._record_path = Path(__file__).resolve().parents[4] / "data.txt"
        self._serial = None
        self._running = False
        self._sample_idx = 0
        self._last_sequence: int | None = None
        self._last_labeled_emit_s: float | None = None
        self._last_malformed_warning_s: float | None = None
        self._processor = SensorDataProcessor()

    def _open(self):
        """Open the serial port. Returns the handle or None (logged on failure)."""
        try:
            import serial  # pyserial - lazy import so its absence doesn't break import
            handle = serial.Serial(self._port, self._baudrate, timeout=1)
            # Opening a NodeMCU serial device can expose a stale/mid-packet USB
            # buffer (and some boards reset on DTR). Give it one second to
            # settle, then discard that startup data so parsing begins on a
            # complete firmware line.
            time.sleep(1.0)
            handle.reset_input_buffer()
            # A reconnect normally follows a NodeMCU reboot.  Start a fresh
            # calibration/PPG history instead of mixing two hardware streams.
            self._processor.reset()
            logger.info("SerialSource opened %s @ %d", self._port, self._baudrate)
            return handle
        except Exception as exc:  # noqa: BLE001 - log and stay down, never crash
            logger.warning("SerialSource could not open %s: %s", self._port, exc)
            return None

    async def start(self) -> None:
        self._serial = await asyncio.to_thread(self._open)
        self._running = self._serial is not None

    async def stop(self) -> None:
        self._running = False
        if self._serial is not None:
            try:
                self._serial.close()
            except Exception as exc:  # noqa: BLE001
                logger.warning("SerialSource close failed: %s", exc)
            self._serial = None

    @staticmethod
    def _to_float(value: str, default: float | None = None) -> float | None:
        if value is None or str(value).strip().upper() in {"", "NA", "NAN", "NULL"}:
            return default
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _to_bool(value: str | None, default: bool | None = None) -> bool | None:
        if value is None or value.strip().upper() in {"", "NA", "NAN", "NULL"}:
            return default
        if value.strip().lower() in {"1", "true", "yes", "valid"}:
            return True
        if value.strip().lower() in {"0", "false", "no", "invalid"}:
            return False
        return default

    @staticmethod
    def _to_int(value: str | None, default: int | None = None) -> int | None:
        if value is None or value.strip().upper() in {"", "NA", "NAN", "NULL"}:
            return default
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return default

    def _parse_line(self, line: str) -> SensorSample | None:
        """Parse one CSV line into a SensorSample, or None to skip it."""
        line = line.strip()
        if not line:
            return None

        # Firmware lifecycle messages are expected and are not sensor packets.
        if line.startswith(("MLX90614 ", "MAX30105 ", "I2C ", "GSR_CALIBRATION")):
            logger.debug("SerialSource firmware status: %s", line)
            return None
        if line.upper().startswith("STATUS,"):
            logger.debug("SerialSource firmware status: %s", line)
            return None

        # Raw thin-firmware packets are deliberately handled by the PC-side
        # processor, not by the transport parser. It returns a SensorSample
        # only when a complete one-second aggregate is available.
        if line.upper().startswith(("PPG,", "GSR,", "TEMP,")):
            processed = self._processor.process_line(line)
            if processed is None:
                return None
            sample = SensorSample(**processed.to_dict())
            # Keep the service clock continuous and independent of USB jitter;
            # raw firmware timestamps remain available to the processor for
            # ordering and window boundaries.
            sample.timestamp_ms = self._sample_idx * _SAMPLE_PERIOD_MS
            sample.sequence = self._sample_idx
            self._sample_idx += 1
            return sample

        # Current NodeMCU firmware diagnostic format.
        labeled = _LABELED_LINE.search(line)
        if labeled:
            groups = labeled.groupdict()
            finger_present = not bool(groups["no_finger"])
            raw_bpm = self._to_float(groups["bpm"])
            raw_spo2 = self._to_float(groups["spo2"])
            bpm = valid_bpm(raw_bpm) if finger_present else None
            spo2 = valid_spo2(raw_spo2) if finger_present else None
            object_temp = (
                None if groups["object_temp"].upper() == "NA"
                else self._to_float(groups["object_temp"])
            )
            ambient_temp = (
                None if groups["ambient_temp"].upper() == "NA"
                else self._to_float(groups["ambient_temp"])
            )
            object_temp = valid_body_temp_c(object_temp)
            ambient_temp = valid_ambient_temp_c(ambient_temp)
            ts_ms = self._sample_idx * _SAMPLE_PERIOD_MS
            self._sample_idx += 1
            return SensorSample(
                timestamp_ms=ts_ms,
                bpm=bpm,
                avg_bpm=bpm,
                # Object temperature is a contact-dependent skin reading, so
                # never send it without a finger. Ambient temperature is a
                # separate room reading and remains useful without contact.
                temp_c=object_temp if finger_present else None,
                gsr=self._to_float(groups["gsr"]),
                gsr_valid=True,
                gsr_quality=1.0,
                # Display the validated live value. SpO2 is not a model feature
                # until a dataset with synchronized oximetry labels exists.
                spo2=spo2,
                spo2_valid=spo2 is not None,
                spo2_quality=1.0 if spo2 is not None else 0.0,
                ambient_temp_c=ambient_temp,
                body_temp_c=(
                    calibrated_body_temp_c(object_temp) if finger_present else None
                ),
                ir=self._to_float(groups["ir"]),
                finger_present=finger_present,
                source_label=None,
            )

        # Tolerate an optional leading tag (e.g. "DATA," or "CSV,") some firmwares
        # prefix; strip it if the first token isn't numeric.
        parts = line.split(",")
        # Skip a header row if present (checked before any tag-stripping so the
        # "timestamp" header column isn't mistaken for a leading tag).
        if parts and parts[0].strip().lower() in {"timestamp", "timestamp_ms"}:
            return None
        # Tolerate an optional leading tag (e.g. "DATA," or "CSV,") some firmwares
        # prefix; strip it if the first token isn't numeric.
        if parts and not _looks_numeric(parts[0]):
            parts = parts[1:]
        if len(parts) < _MIN_FIELDS:
            now = time.monotonic()
            if (
                self._last_malformed_warning_s is None
                or now - self._last_malformed_warning_s >= 5.0
            ):
                logger.warning("SerialSource: short/malformed line skipped: %r", line)
                self._last_malformed_warning_s = now
            return None

        f = self._to_float
        bpm = valid_bpm(parts[1])
        avg_bpm = valid_bpm(parts[2])
        gsr = f(parts[3])
        temp_c = valid_body_temp_c(f(parts[4]))

        # Firmware v2 appends GSR metadata, then quality-gated SpO2/PPG
        # metadata. Older five- and ten-column recordings remain valid.
        gsr_raw = f(parts[5]) if len(parts) > 5 else None
        gsr_voltage = f(parts[6]) if len(parts) > 6 else None
        gsr_valid = self._to_bool(parts[7]) if len(parts) > 7 else gsr is not None
        gsr_quality = f(parts[8]) if len(parts) > 8 else None
        sequence = self._to_int(parts[9]) if len(parts) > 9 else None
        raw_spo2 = f(parts[10]) if len(parts) > 10 else None
        spo2_valid = self._to_bool(parts[11]) if len(parts) > 11 else raw_spo2 is not None
        spo2_quality = f(parts[12]) if len(parts) > 12 else None
        ir = f(parts[13]) if len(parts) > 13 else None
        red = f(parts[14]) if len(parts) > 14 else None
        finger_present = self._to_bool(parts[15]) if len(parts) > 15 else None
        spo2 = valid_spo2(raw_spo2) if spo2_valid is not False else None
        if spo2 is None:
            spo2_valid = False if len(parts) > 11 else None

        if sequence is not None:
            if self._last_sequence is not None and sequence > self._last_sequence + 1:
                skipped = sequence - self._last_sequence - 1
                logger.warning(
                    "SerialSource: GSR packet gap detected (%d packet(s) before sequence %d)",
                    skipped, sequence,
                )
                # Do not silently treat a compressed stream as continuous. The
                # current packet remains recorded, but it cannot contribute
                # optical/GSR validity to a model window that crossed a gap.
                gsr = None
                gsr_valid = False
                gsr_quality = 0.0
                spo2 = None
                spo2_valid = False
                spo2_quality = 0.0
            self._last_sequence = sequence

        ts_ms = self._sample_idx * _SAMPLE_PERIOD_MS
        self._sample_idx += 1
        return SensorSample(
            timestamp_ms=ts_ms,
            bpm=bpm, avg_bpm=avg_bpm, temp_c=temp_c, gsr=gsr,
            gsr_raw=gsr_raw, gsr_voltage=gsr_voltage,
            gsr_valid=gsr_valid, gsr_quality=gsr_quality, sequence=sequence,
            spo2=spo2, spo2_valid=spo2_valid, spo2_quality=spo2_quality,
            ir=ir, red=red, finger_present=finger_present,
            body_temp_c=calibrated_body_temp_c(temp_c) if finger_present else None,
            source_label=None,
        )

    async def _readline(self) -> bytes | None:
        """Read one line off the port. Returns None on a read error (triggers
        a reconnect attempt by the caller)."""
        try:
            return await asyncio.to_thread(self._serial.readline)
        except Exception as exc:  # noqa: BLE001 - e.g. SerialException on unplug
            logger.warning("SerialSource read failed (port lost?): %s", exc)
            return None

    async def _reconnect(self) -> bool:
        """Try to reopen the port with bounded backoff. Returns True on success."""
        if self._serial is not None:
            try:
                self._serial.close()
            except Exception:  # noqa: BLE001
                pass
            self._serial = None
        for attempt in range(1, _MAX_RECONNECT_ATTEMPTS + 1):
            if not self._running:
                return False
            logger.info("SerialSource reconnect attempt %d/%d to %s",
                        attempt, _MAX_RECONNECT_ATTEMPTS, self._port)
            self._serial = await asyncio.to_thread(self._open)
            if self._serial is not None:
                return True
            await asyncio.sleep(_RECONNECT_BACKOFF_S)
        return False

    async def stream(self) -> AsyncIterator[SensorSample]:
        if self._serial is None:
            await self.start()
        if self._serial is None:
            logger.warning("SerialSource: no open port, stream is empty")
            return
        while self._running:
            raw = await self._readline()
            if raw is None:
                # Read error - the device may have been unplugged. Try to recover.
                if not await self._reconnect():
                    logger.warning("SerialSource: reconnect exhausted, ending stream")
                    return
                continue
            if not raw:
                continue  # idle timeout, no data this tick
            line = raw.decode("utf-8", errors="replace")
            try:
                with self._record_path.open("a", encoding="utf-8") as record:
                    record.write(line.rstrip("\r\n") + "\n")
            except OSError as exc:
                logger.warning("SerialSource could not append to %s: %s", self._record_path, exc)
            # The current sketch prints diagnostics every 500 ms, while the
            # training pipeline is 1 Hz. Keep the newest labelled reading at
            # most once per second instead of compressing a 30-second window.
            if _LABELED_LINE.search(line):
                now = time.monotonic()
                if (
                    self._last_labeled_emit_s is not None
                    and now - self._last_labeled_emit_s < 1.0
                ):
                    continue
                self._last_labeled_emit_s = now
            sample = self._parse_line(line)
            if sample is not None:
                yield sample


def _looks_numeric(token: str) -> bool:
    try:
        float(token.strip())
        return True
    except (TypeError, ValueError):
        return False
