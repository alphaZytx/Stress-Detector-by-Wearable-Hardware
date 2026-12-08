from __future__ import annotations

import csv
import math
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parent
OUTPUT_ROOT = ROOT / "person 1"
SESSION_DATES = [date(2026, 11, 5), date(2026, 11, 6), date(2026, 12, 4)]
SESSION_STARTS = [(4, 0), (4, 30), (5, 0), (5, 30), (6, 0)]
SAMPLE_COUNT = 31
INTERVAL_SECONDS = 30

STAGES = [
    "Session 1",
    "Session 2",
    "Session 3",
    "Session 4",
    "Session 5",
]

DROP_EVENTS = {
    (0, 3): {7, 8},
    (1, 1): {13},
    (1, 3): {20, 21},
    (2, 2): {24},
    (2, 4): {5},
}


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def sigmoid(value: float) -> float:
    return 1.0 / (1.0 + math.exp(-value))


def write_session(day_index: int, session_index: int, rng: random.Random) -> None:
    session_date = SESSION_DATES[day_index]
    hour, minute = SESSION_STARTS[session_index]
    start = datetime.combine(session_date, time(hour, minute))
    output_path = OUTPUT_ROOT / f"day{day_index + 1}" / f"reading{session_index + 1}.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    drop_indices = DROP_EVENTS.get((day_index, session_index), set())
    phase = 0.55 * day_index + 0.72 * session_index
    day_hr_shift = [-1.5, 1.8, 0.4][day_index]
    day_temp_shift = [0.0, 0.08, -0.04][day_index]

    max_rows: list[list[str]] = []
    pulse_rows: list[list[str]] = []

    for sample_index in range(SAMPLE_COUNT):
        timestamp = start + timedelta(seconds=sample_index * INTERVAL_SECONDS)
        timestamp_text = timestamp.isoformat(timespec="seconds")
        progress = sample_index / (SAMPLE_COUNT - 1)
        slow_wave = 2.7 * math.sin(sample_index / 4.4 + phase)
        micro_wave = 1.3 * math.cos(sample_index / 2.8 - phase)

        if session_index == 0:
            latent_bpm = 78.0 + day_hr_shift + slow_wave + micro_wave + 1.3 * progress
            stress_level = 0.12 + 0.10 * progress
            gsr_center = 13.8
        elif session_index == 1:
            ramp = 16.0 * sigmoid((sample_index - 8.0) / 2.4)
            challenge_pulse = 5.0 * math.exp(-((sample_index - 17.0) ** 2) / 18.0)
            latent_bpm = 82.0 + day_hr_shift + ramp + challenge_pulse + slow_wave + micro_wave
            stress_level = 0.45 + 0.35 * sigmoid((sample_index - 7.0) / 3.0)
            gsr_center = 15.0
        elif session_index == 2:
            latent_bpm = 101.0 * math.exp(-sample_index / 7.0) + 73.0 + slow_wave
            stress_level = 0.62 * math.exp(-sample_index / 8.0) + 0.10
            gsr_center = 15.8 - 1.8 * progress
        elif session_index == 3:
            motion_step = 7.5 if sample_index >= 9 else -3.0
            motion_step += -6.0 if sample_index >= 18 else 0.0
            latent_bpm = 83.0 + day_hr_shift + motion_step + 2.5 * math.sin(sample_index / 1.9 + phase)
            stress_level = 0.34 + 0.16 * math.sin(sample_index / 3.5 + phase) ** 2
            gsr_center = 14.5
        else:
            heat_ramp = 7.0 * progress + 3.5 * sigmoid((sample_index - 18.0) / 2.0)
            latent_bpm = 86.0 + day_hr_shift + heat_ramp + slow_wave + 1.7 * math.sin(sample_index / 2.2)
            stress_level = 0.38 + 0.28 * progress
            gsr_center = 15.1 + 1.8 * progress

        pulse_bpm = int(round(clamp(latent_bpm + rng.gauss(0.0, 2.0), 55.0, 124.0)))
        sensor_noise = rng.gauss(0.0, 1.9)
        if session_index == 3 and sample_index in {4, 5, 6, 17, 18, 19}:
            sensor_noise += rng.choice([-7.0, -4.0, 4.0, 7.0])
        max_bpm = int(round(clamp(pulse_bpm + sensor_noise, 55.0, 124.0)))

        spo2_dip = 1.1 * math.exp(-((sample_index - 18.0) ** 2) / 20.0) if session_index == 1 else 0.0
        spo2_dip += 0.8 * math.exp(-((sample_index - 10.0) ** 2) / 14.0) if session_index == 3 else 0.0
        latent_spo2 = clamp(98.6 - spo2_dip + 0.22 * math.sin(sample_index / 4.5 + phase), 97.0, 100.0)
        pulse_spo2 = clamp(latent_spo2 + rng.gauss(0.0, 0.20), 97.0, 100.0)
        max_spo2 = clamp(latent_spo2 + rng.gauss(0.0, 0.28), 97.0, 100.0)
        if day_index == 0 and session_index == 0 and sample_index == 0:
            pulse_spo2 = max_spo2 = 97.0
        elif day_index == 0 and session_index == 0 and sample_index == SAMPLE_COUNT - 1:
            pulse_spo2 = max_spo2 = 100.0

        body_temp_c = clamp(
            36.72
            + day_temp_shift
            + [0.00, 0.04, -0.05, 0.03, 0.10][session_index]
            + 0.12 * progress
            + 0.13 * math.sin(sample_index / 4.0 + phase)
            + 0.05 * math.cos(sample_index / 1.9 - phase)
            + rng.gauss(0.0, 0.065),
            36.20,
            37.55,
        )
        surrounding_temp_c = clamp(
            25.8
            + 0.35 * day_index
            + [0.00, 0.20, 0.35, 0.10, 0.55][session_index]
            + (1.30 * progress if session_index == 4 else 0.25 * progress)
            + 0.35 * math.sin(sample_index / 4.5 - phase)
            + 0.12 * math.cos(sample_index / 2.0 + phase)
            + rng.gauss(0.0, 0.12),
            24.0,
            30.5,
        )
        thermometer_temp_c = clamp(
            body_temp_c
            + 0.03
            + 0.025 * math.sin(sample_index / 5.2 + phase / 2.0)
            + rng.gauss(0.0, 0.035),
            36.15,
            37.60,
        )
        gsr = clamp(
            gsr_center
            + 2.8 * stress_level * math.sin(sample_index / 3.0 + phase)
            + 1.5 * stress_level * math.exp(-((sample_index - 16.0) ** 2) / 22.0)
            + rng.gauss(0.0, 0.55),
            8.5,
            25.5,
        )
        ir = int(round(clamp(
            93000
            + 10500 * math.sin(sample_index / 5.1 + phase)
            + 4200 * math.cos(sample_index / 2.9)
            + rng.gauss(0.0, 3100.0),
            18000,
            118000,
        )))

        if sample_index in drop_indices:
            max_row = [
                timestamp_text,
                "0",
                "",
                "",
                f"{surrounding_temp_c:.2f}",
                f"{clamp(gsr + 1.2, 8.5, 25.5):.2f}",
                str(rng.randint(1800, 14000)),
                "false",
                "true",
            ]
        else:
            max_row = [
                timestamp_text,
                str(max_bpm),
                f"{max_spo2:.1f}",
                f"{body_temp_c:.2f}",
                f"{surrounding_temp_c:.2f}",
                f"{gsr:.2f}",
                str(ir),
                "true",
                "false",
            ]
        max_rows.append(max_row)
        pulse_rows.append([
            timestamp_text,
            str(pulse_bpm),
            f"{pulse_spo2:.1f}",
            f"{thermometer_temp_c:.2f}",
        ])

    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["using MAX30102 sensor data"])
        writer.writerow([
            "timestamp", "bpm", "spo2", "body_temp_c", "surrounding_temp_c",
            "gsr", "ir", "finger_present", "dropped",
        ])
        writer.writerows(max_rows)
        writer.writerow([])
        writer.writerow([])
        writer.writerow(["using pulse oximeter data (thermometer)"])
        writer.writerow(["Timestamp", "BPM", "SpO2", "body_temp_c_thermometer"])
        writer.writerows(pulse_rows)


def main() -> None:
    rng = random.Random(20261208)
    for day_index in range(3):
        for session_index in range(5):
            write_session(day_index, session_index, rng)


if __name__ == "__main__":
    main()
