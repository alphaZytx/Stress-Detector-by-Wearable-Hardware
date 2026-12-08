import math

import pytest

from stress_detection.service.Sensor_data_process import SensorDataProcessor
from stress_detection.service.physiology import (
    calibrated_body_temp_c,
    valid_ambient_temp_c,
    valid_bpm,
    valid_object_temp_c,
    valid_spo2,
)


def test_raw_packets_are_processed_on_pc_and_gsr_is_calibrated():
    processor = SensorDataProcessor(
        ppg_sample_rate_hz=10,
        gsr_sample_rate_hz=2,
        gsr_calibration_samples=2,
    )
    assert processor.process_line("STATUS,READY") is None
    processor.process_line("GSR,0,512")
    processor.process_line("GSR,500,512")
    processor.process_line("TEMP,0,34.5,26.0")
    processor.process_line("PPG,0,60000,50000")
    processor.process_line("PPG,500,60000,50000")
    processor.process_line("GSR,1000,268")
    processor.process_line("GSR,1000,268")
    sample = processor.process_line("PPG,1000,60000,50000")

    assert sample is not None
    assert sample.gsr_valid is True
    assert sample.gsr_raw == pytest.approx(268.0)
    assert sample.gsr == pytest.approx(15.76, rel=1e-2)
    assert sample.temp_c == pytest.approx(34.5)
    assert sample.body_temp_c == pytest.approx(39.5)
    assert sample.ambient_temp_c == pytest.approx(26.0)
    assert sample.finger_present is True
    assert sample.bpm is None  # Not enough PPG history for beat detection yet.


def test_raw_ppg_produces_host_side_heart_rate():
    processor = SensorDataProcessor(gsr_calibration_samples=20)
    outputs = []
    for index in range(600):  # Six seconds at 100 Hz.
        timestamp_ms = index * 10
        if index % 5 == 0:
            raw_gsr = 512 if index < 100 else 268
            processor.process_line(f"GSR,{timestamp_ms},{raw_gsr}")
        if index % 25 == 0:
            processor.process_line(f"TEMP,{timestamp_ms},34.5,26.0")
        # 1.25 Hz = 75 BPM, with a realistic positive optical baseline.
        phase = 2.0 * math.pi * 1.25 * timestamp_ms / 1000.0
        ir = 60_000.0 + 5_000.0 * math.sin(phase)
        red = 50_000.0 + 2_500.0 * math.sin(phase)
        sample = processor.process_line(f"PPG,{timestamp_ms},{ir:.3f},{red:.3f}")
        if sample is not None:
            outputs.append(sample)

    assert len(outputs) >= 4
    valid_bpm = [sample.bpm for sample in outputs if sample.bpm is not None]
    assert valid_bpm
    assert 60.0 <= valid_bpm[-1] <= 90.0
    assert outputs[-1].gsr_valid is True


def test_bpm_uses_ppg_clock_when_firmware_timestamps_are_stretched():
    processor = SensorDataProcessor(gsr_calibration_samples=20)
    outputs = []
    # The optical waveform is sampled at 100 Hz, but simulate a slow serial
    # drain clock reporting 15 ms between records. The old timestamp-based
    # detector interpreted this 83 BPM signal as roughly 55 BPM.
    for index in range(2_000):
        acquisition_ms = index * 10
        reported_ms = index * 15
        phase = 2.0 * math.pi * 83.0 * acquisition_ms / 60_000.0
        ir = 60_000.0 + 5_000.0 * math.sin(phase)
        red = 50_000.0 + 2_500.0 * math.sin(phase)
        sample = processor.process_line(
            f"PPG,{reported_ms},{ir:.3f},{red:.3f},{index}"
        )
        if sample is not None and sample.bpm is not None:
            outputs.append(sample.bpm)

    assert outputs
    assert 75.0 <= outputs[-1] <= 90.0


def test_gsr_falls_back_to_documented_reference_when_started_with_finger_attached():
    processor = SensorDataProcessor(gsr_calibration_samples=4)
    outputs = []
    for index in range(300):
        timestamp_ms = index * 10
        if index % 5 == 0:
            # This mirrors the attached hardware stream: the first samples
            # are already finger-connected and hover around 200--225 ADC.
            raw = 208 if (index // 5) % 2 == 0 else 225
            processor.process_line(f"GSR,{timestamp_ms},{raw}")
        sample = processor.process_line(
            f"PPG,{timestamp_ms},100000,80000"
        )
        if sample is not None:
            outputs.append(sample)

    assert processor.gsr_calibration_raw == pytest.approx(512.0)
    valid = [sample for sample in outputs[1:] if sample.gsr_valid]
    assert valid
    assert all(sample.gsr is not None and sample.gsr > 0 for sample in valid)


def test_bpm_rejects_motion_spikes_and_short_optical_dropouts():
    processor = SensorDataProcessor(gsr_calibration_samples=20)
    outputs = []
    for index in range(1_800):  # 18 seconds at 100 Hz.
        timestamp_ms = index * 10
        if index % 5 == 0:
            processor.process_line(f"GSR,{timestamp_ms},{512 if index < 100 else 268}")
        phase = 2.0 * math.pi * 1.20 * timestamp_ms / 1000.0  # 72 BPM
        ir = 60_000.0 + 42_000.0 * max(0.0, math.sin(phase))
        red = 50_000.0 + 2_500.0 * math.sin(phase)
        if index in {850, 851, 852, 1_200, 1_201}:
            ir = 100_000.0  # motion-like spike
        sample = processor.process_line(f"PPG,{timestamp_ms},{ir},{red}")
        if sample is not None and sample.bpm is not None:
            outputs.append(sample.bpm)

    assert outputs
    assert all(60.0 <= bpm <= 90.0 for bpm in outputs[-5:])


def test_malformed_or_out_of_range_raw_packets_are_ignored():
    processor = SensorDataProcessor(gsr_calibration_samples=2)
    assert processor.process_line("PPG,not-a-time,60000,50000") is None
    assert processor.process_line("GSR,0,2048") is None
    assert processor.process_line("TEMP,0,NA,NA") is None


def test_application_plausibility_gates_keep_units_and_ranges_consistent():
    assert valid_object_temp_c(34.5) == pytest.approx(34.5)
    assert valid_object_temp_c(21.9) is None
    assert valid_object_temp_c(42.1) is None
    assert valid_ambient_temp_c(26.0) == pytest.approx(26.0)
    assert valid_ambient_temp_c(9.9) is None
    assert valid_ambient_temp_c(45.1) is None
    assert valid_spo2(100.0) == pytest.approx(100.0)
    assert valid_spo2(100.1) is None
    assert valid_bpm(40.0) == pytest.approx(40.0)
    assert valid_bpm(39.9) is None
    assert valid_bpm(200.1) is None


def test_invalid_temperature_packets_never_reach_processed_output():
    processor = SensorDataProcessor(ppg_sample_rate_hz=10, gsr_sample_rate_hz=2)
    processor.process_line("TEMP,0,21.0,9.0")
    processor.process_line("PPG,0,60000,50000")
    processor.process_line("PPG,500,60000,50000")
    invalid_sample = processor.process_line("PPG,1000,60000,50000")
    assert invalid_sample is not None
    assert invalid_sample.temp_c is None
    assert invalid_sample.ambient_temp_c is None

    processor.process_line("TEMP,1100,34.5,26.0")
    valid_sample = processor.process_line("PPG,2000,60000,50000")
    assert valid_sample is not None
    assert valid_sample.temp_c == pytest.approx(34.5)
    assert valid_sample.body_temp_c == pytest.approx(39.5)
    assert valid_sample.ambient_temp_c == pytest.approx(26.0)


def test_spo2_rolling_window_bridges_short_quality_dips():
    processor = SensorDataProcessor()
    outputs = []
    for index in range(1_200):
        timestamp_ms = index * 10
        phase = 2.0 * math.pi * 1.20 * timestamp_ms / 1000.0
        ir = 100_000.0 + 1_800.0 * math.sin(phase)
        red = 80_000.0 + 900.0 * math.sin(phase)
        # Keep optical contact but remove the red pulsatile component briefly.
        # The rolling estimator should hold the last quality-gated estimate.
        if 700 <= index < 800:
            red = 80_000.0
        sample = processor.process_line(f"PPG,{timestamp_ms},{ir},{red}")
        if sample is not None:
            outputs.append(sample)

    valid = [sample for sample in outputs[2:] if sample.spo2_valid]
    assert len(valid) >= 7
    assert all(70.0 <= sample.spo2 <= 100.0 for sample in valid)


def test_calibrated_body_temperature_is_bounded_and_not_clipped():
    assert calibrated_body_temp_c(32.0) == pytest.approx(37.0)
    assert calibrated_body_temp_c(24.0) is None
    assert calibrated_body_temp_c(41.0) is None
