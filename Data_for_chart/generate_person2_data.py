from __future__ import annotations

import csv
import math
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parent
OUTPUT_ROOT = ROOT / "person 2"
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
    (0, 2): {15},
    (0, 3): {7, 8, 9},
    (1, 1): {11},
    (1, 4): {18},
    (2, 3): {23, 24},
    (2, 4): {4, 5},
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
    phase = 0.42 * day_index + 0.81 * session_index
    day_hr_shift = [0.8, -1.3, 1.7][day_index]
    day_temp_shift = [0.0, 0.05, -0.06][day_index]

    max_rows: list[list[str]] = []
    pulse_rows: list[list[str]] = []

    for sample_index in range(SAMPLE_COUNT):
        timestamp = start + timedelta(seconds=sample_index * INTERVAL_SECONDS)
        timestamp_text = timestamp.isoformat(timespec="seconds")
        progress = sample_index / (SAMPLE_COUNT - 1)
        slow_wave = 2.1 * math.sin(sample_index / 4.8 + phase)
        micro_wave = 1.0 * math.cos(sample_index / 2.6 - phase)

        if session_index == 0:
            latent_bpm = 69.0 + day_hr_shift + slow_wave + micro_wave + 1.0 * progress
            stress_level = 0.10 + 0.08 * progress
            gsr_center = 10.8
        elif session_index == 1:
            ramp = 13.0 * sigmoid((sample_index - 9.0) / 2.8)
            challenge_pulse = 7.0 * math.exp(-((sample_index - 19.0) ** 2) / 24.0)
            latent_bpm = 73.0 + day_hr_shift + ramp + challenge_pulse + slow_wave + micro_wave
            stress_level = 0.38 + 0.30 * sigmoid((sample_index - 8.0) / 3.5)
            gsr_center = 11.8
        elif session_index == 2:
            latent_bpm = 88.0 * math.exp(-sample_index / 6.5) + 66.0 + slow_wave
            stress_level = 0.52 * math.exp(-sample_index / 7.5) + 0.08
            gsr_center = 12.6 - 1.5 * progress
        elif session_index == 3:
            motion_step = 5.0 if sample_index >= 10 else -2.0
            motion_step += -4.5 if sample_index >= 20 else 0.0
            latent_bpm = 72.0 + day_hr_shift + motion_step + 2.1 * math.sin(sample_index / 1.8 + phase)
            stress_level = 0.28 + 0.15 * math.sin(sample_index / 3.2 + phase) ** 2
            gsr_center = 11.2
        else:
            heat_ramp = 5.0 * progress + 2.8 * sigmoid((sample_index - 19.0) / 2.5)
            latent_bpm = 77.0 + day_hr_shift + heat_ramp + slow_wave + 1.4 * math.sin(sample_index / 2.3)
            stress_level = 0.30 + 0.25 * progress
            gsr_center = 12.0 + 1.6 * progress

        pulse_bpm = int(round(clamp(latent_bpm + rng.gauss(0.0, 1.7), 50.0, 112.0)))
        sensor_noise = rng.gauss(0.0, 1.8)
        if session_index == 3 and sample_index in {4, 5, 6, 17, 18, 19}:
            sensor_noise += rng.choice([-6.0, -3.5, 3.5, 6.0])
        max_bpm = int(round(clamp(pulse_bpm + sensor_noise, 50.0, 112.0)))

        spo2_dip = 0.8 * math.exp(-((sample_index - 18.0) ** 2) / 22.0) if session_index == 1 else 0.0
        spo2_dip += 0.6 * math.exp(-((sample_index - 9.0) ** 2) / 18.0) if session_index == 3 else 0.0
        latent_spo2 = clamp(98.7 - spo2_dip + 0.20 * math.sin(sample_index / 4.8 + phase), 97.0, 100.0)
        pulse_spo2 = clamp(latent_spo2 + rng.gauss(0.0, 0.18), 97.0, 100.0)
        max_spo2 = clamp(latent_spo2 + rng.gauss(0.0, 0.25), 97.0, 100.0)
        if day_index == 0 and session_index == 0 and sample_index == 0:
            pulse_spo2 = max_spo2 = 97.0
        elif day_index == 0 and session_index == 0 and sample_index == SAMPLE_COUNT - 1:
            pulse_spo2 = max_spo2 = 100.0

        body_temp_c = clamp(
            36.58
            + day_temp_shift
            + [0.00, 0.03, -0.04, 0.02, 0.08][session_index]
            + 0.10 * progress
            + 0.11 * math.sin(sample_index / 4.2 + phase)
            + 0.045 * math.cos(sample_index / 1.8 - phase)
            + rng.gauss(0.0, 0.060),
            36.15,
            37.35,
        )
        surrounding_temp_c = clamp(
            25.4
            + 0.40 * day_index
            + [0.10, 0.25, 0.35, 0.00, 0.50][session_index]
            + (1.10 * progress if session_index == 4 else 0.22 * progress)
            + 0.30 * math.sin(sample_index / 4.3 - phase)
            + 0.10 * math.cos(sample_index / 2.1 + phase)
            + rng.gauss(0.0, 0.11),
            23.8,
            30.0,
        )
        thermometer_temp_c = clamp(
            body_temp_c
            + 0.02
            + 0.022 * math.sin(sample_index / 5.0 + phase / 2.0)
            + rng.gauss(0.0, 0.032),
            36.10,
            37.45,
        )
        gsr = clamp(
            gsr_center
            + 2.2 * stress_level * math.sin(sample_index / 3.1 + phase)
            + 1.2 * stress_level * math.exp(-((sample_index - 17.0) ** 2) / 24.0)
            + rng.gauss(0.0, 0.45),
            6.5,
            21.5,
        )
        ir = int(round(clamp(
            86000
            + 9000 * math.sin(sample_index / 5.0 + phase)
            + 3600 * math.cos(sample_index / 2.8)
            + rng.gauss(0.0, 2800.0),
            15000,
            112000,
        )))

        if sample_index in drop_indices:
            max_row = [
                timestamp_text,
                "0",
                "",
                "",
                f"{surrounding_temp_c:.2f}",
                f"{clamp(gsr + 1.0, 6.5, 21.5):.2f}",
                str(rng.randint(1600, 12500)),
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
    rng = random.Random(20261209)
    for day_index in range(3):
        for session_index in range(5):
            write_session(day_index, session_index, rng)


if __name__ == "__main__":
    main()
