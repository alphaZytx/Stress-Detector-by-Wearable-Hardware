from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parents[1]
FIG = OUT / "figures"
DATA = OUT / "data"
FIG.mkdir(parents=True, exist_ok=True)
DATA.mkdir(parents=True, exist_ok=True)

plt.style.use("seaborn-v0_8-whitegrid")
DAY_COLORS = {1: "#2563EB", 2: "#EA580C", 3: "#16A34A"}


def read_recording(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    lines = path.read_text().splitlines()
    marker = lines.index("using pulse oximeter data")
    max_df = pd.read_csv(path, skiprows=1, nrows=marker - 4)
    pulse_df = pd.read_csv(path, skiprows=marker + 2, names=["timestamp", "BPM", "SpO2"])
    return max_df, pulse_df


def load_person(person: str) -> dict[int, dict[str, list[pd.DataFrame]]]:
    result: dict[int, dict[str, list[pd.DataFrame]]] = {}
    for day in (1, 2, 3):
        result[day] = {"max": [], "pulse": []}
        for reading in range(1, 6):
            max_df, pulse_df = read_recording(ROOT / "Data_for_chart" / person / f"day{day}" / f"reading{reading}.csv")
            max_df["reading"] = reading
            pulse_df["reading"] = reading
            result[day]["max"].append(max_df)
            result[day]["pulse"].append(pulse_df)
    return result


def combined_series(person: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    data = load_person(person)
    max_parts = []
    pulse_parts = []
    temp_parts = []
    for day in (1, 2, 3):
        max_day = pd.concat(data[day]["max"], ignore_index=True)
        pulse_day = pd.concat(data[day]["pulse"], ignore_index=True)
        max_day["day"] = day
        pulse_day["day"] = day
        max_parts.append(max_day)
        pulse_parts.append(pulse_day)
        temp_parts.append(max_day)
    return pd.concat(max_parts, ignore_index=True), pd.concat(pulse_parts, ignore_index=True), pd.concat(temp_parts, ignore_index=True)


def session_summary() -> None:
    rows = []
    for person in ("person 1", "person 2"):
        max_df, pulse_df, _ = combined_series(person)
        for day in (1, 2, 3):
            max_day = max_df[max_df["day"] == day]
            pulse_day = pulse_df[pulse_df["day"] == day]
            valid_max_bpm = max_day.loc[max_day["bpm"] > 0, "bpm"]
            rows.append({
                "person": person,
                "day": day,
                "sessions": 5,
                "max30102_rows": len(max_day),
                "pulse_oximeter_rows": len(pulse_day),
                "dropped_max30102_rows": int((max_day["dropped"] == True).sum()),
                "max30102_bpm_mean": valid_max_bpm.mean(),
                "max30102_bpm_sd": valid_max_bpm.std(ddof=0),
                "pulse_bpm_mean": pulse_day["BPM"].mean(),
                "pulse_bpm_sd": pulse_day["BPM"].std(ddof=0),
                "body_temp_c_mean": max_day["body_temp_c"].mean(),
                "body_temp_c_sd": max_day["body_temp_c"].std(ddof=0),
                "ambient_temp_c_mean": max_day["surrounding_temp_c"].mean(),
                "ambient_temp_c_sd": max_day["surrounding_temp_c"].std(ddof=0),
            })
    pd.DataFrame(rows).to_csv(DATA / "person_session_summary.csv", index=False, float_format="%.4f")


def plot_sessions() -> None:
    fig, axes = plt.subplots(2, 2, figsize=(12, 7.6), constrained_layout=True)
    for row, person in enumerate(("person 1", "person 2")):
        max_df, pulse_df, _ = combined_series(person)
        x = np.arange(len(max_df))
        ax = axes[row, 0]
        for day in (1, 2, 3):
            mask = max_df["day"].to_numpy() == day
            y_max = max_df["bpm"].where(max_df["bpm"] > 0).to_numpy()
            y_pulse = pulse_df["BPM"].to_numpy()
            ax.plot(x[mask], y_max[mask], color=DAY_COLORS[day], lw=1.35, label=f"Day {day} MAX30102")
            ax.plot(x[mask], y_pulse[mask], color=DAY_COLORS[day], lw=1.0, ls="--", alpha=0.9, label=f"Day {day} pulse ox.")
        for boundary in (155, 310):
            ax.axvline(boundary - 0.5, color="#6B7280", lw=0.7, ls=":")
        ax.set_title(f"{person.title()} BPM comparison")
        ax.set_ylabel("BPM")
        ax.set_xlabel("30-second sample index across 15 sessions")
        ax.set_ylim(45, 110)
        if row == 0:
            ax.legend(ncol=2, fontsize=7, frameon=True, loc="upper right")

        ax = axes[row, 1]
        body = max_df["body_temp_c"].to_numpy()
        ambient = max_df["surrounding_temp_c"].to_numpy()
        ax.plot(x, body, color="#B91C1C", lw=1.2, label="Body temperature")
        ax.plot(x, ambient, color="#0F766E", lw=1.2, label="Ambient temperature")
        for boundary in (155, 310):
            ax.axvline(boundary - 0.5, color="#6B7280", lw=0.7, ls=":")
        ax.set_title(f"{person.title()} temperature channels")
        ax.set_ylabel("Temperature (°C)")
        ax.set_xlabel("30-second sample index across 15 sessions")
        if row == 0:
            ax.legend(fontsize=7, frameon=True, loc="best")
    fig.savefig(FIG / "person_sessions.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_separate_bpm_charts() -> None:
    """Create independent day-level BPM charts for each demonstration person."""
    for person in ("person 1", "person 2"):
        data = load_person(person)
        slug = person.replace(" ", "")
        fig, axes = plt.subplots(3, 1, figsize=(10, 8.2), sharey=True, constrained_layout=True)
        for ax, day in zip(axes, (1, 2, 3)):
            max_day = pd.concat(data[day]["max"], ignore_index=True)
            pulse_day = pd.concat(data[day]["pulse"], ignore_index=True)
            x = np.arange(len(max_day))
            max_bpm = max_day["bpm"].where(max_day["bpm"] > 0)
            ax.plot(x, max_bpm, color="#2563EB", lw=1.35, label="MAX30102 BPM")
            ax.plot(x, pulse_day["BPM"], color="#EA580C", lw=1.15, ls="--", label="Pulse oximeter BPM")
            ax.set_title(f"{person.title()} - Day {day}", loc="left", fontsize=10, fontweight="bold")
            ax.set_ylim(45, 110)
            ax.set_xlim(0, len(max_day) - 1)
            ax.set_ylabel("BPM")
            ax.set_xlabel("30-second sample index across 5 readings")
            ax.legend(fontsize=8, ncol=2, loc="upper right")
        fig.suptitle(f"{person.title()} BPM comparison by day", fontsize=13, fontweight="bold")
        fig.savefig(FIG / f"{slug}_bpm_by_day.png", dpi=240, bbox_inches="tight")
        plt.close(fig)

        for day in (1, 2, 3):
            max_day = pd.concat(data[day]["max"], ignore_index=True)
            pulse_day = pd.concat(data[day]["pulse"], ignore_index=True)
            x = np.arange(len(max_day))
            fig, ax = plt.subplots(figsize=(7.2, 3.8), constrained_layout=True)
            ax.plot(x, max_day["bpm"].where(max_day["bpm"] > 0), color="#2563EB", lw=1.5, label="MAX30102 BPM")
            ax.plot(x, pulse_day["BPM"], color="#EA580C", lw=1.25, ls="--", label="Pulse oximeter BPM")
            ax.set_title(f"{person.title()} - Day {day} BPM comparison", fontsize=12, fontweight="bold")
            ax.set_xlabel("30-second sample index across 5 readings")
            ax.set_ylabel("BPM")
            ax.set_ylim(45, 110)
            ax.set_xlim(0, len(max_day) - 1)
            ax.legend(loc="upper right")
            fig.savefig(FIG / f"{slug}_day{day}_bpm_comparison.png", dpi=240, bbox_inches="tight")
            plt.close(fig)


def plot_model_comparison() -> None:
    df = pd.read_csv(DATA / "model_comparison_v2.csv")
    order = ["SVM (baseline)", "Random Forest", "XGBoost", "MLP", "Soft Voting", "Soft Voting (weighted)", "Stacking"]
    df["order"] = df["model"].map({name: i for i, name in enumerate(order)})
    df = df.sort_values("order")
    metrics = [("accuracy", "Accuracy"), ("macro_f1", "Macro-F1"), ("roc_auc", "ROC-AUC")]
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.2), sharey=True, constrained_layout=True)
    colors = ["#64748B", "#94A3B8", "#38BDF8", "#A78BFA", "#16A34A", "#22C55E", "#F97316"]
    for ax, (key, label) in zip(axes, metrics):
        bars = ax.barh(df["model"], df[key], color=colors)
        ax.set_title(label)
        ax.set_xlim(0.84, 0.98 if key == "roc_auc" else 0.94)
        ax.grid(axis="x", alpha=0.35)
        ax.grid(axis="y", visible=False)
        for bar, value in zip(bars, df[key]):
            ax.text(value + 0.001, bar.get_y() + bar.get_height() / 2, f"{value:.3f}", va="center", fontsize=7)
    axes[0].set_xlabel("Nested subject-held-out score")
    axes[0].set_ylabel("Model")
    fig.suptitle("Legacy WESAD hardware-compatible model comparison (v2)", fontsize=12)
    fig.savefig(FIG / "model_comparison.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_dataset_overview() -> None:
    summary = json.loads((DATA / "dataset_summary.json").read_text())
    gasi = json.loads((DATA / "gasi_training_summary.json").read_text())
    names = ["WESAD", "HHISS", "Unified"]
    windows = [summary["windows_by_dataset"]["wesad"], summary["windows_by_dataset"]["hhiss"], summary["feature_windows"]]
    labels = ["Baseline", "Stress"]
    counts = [summary["windows_by_label"]["baseline"], summary["windows_by_label"]["stress"]]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.7), constrained_layout=True)
    axes[0].bar(names, windows, color=["#2563EB", "#EA580C", "#64748B"])
    axes[0].set_title("Processed feature windows")
    axes[0].set_ylabel("30-second windows")
    for i, val in enumerate(windows): axes[0].text(i, val + 120, f"{val:,}", ha="center", fontsize=8)
    axes[1].bar(labels, counts, color=["#64748B", "#DC2626"])
    axes[1].set_title("Unified class distribution")
    axes[1].set_ylabel("Windows")
    for i, val in enumerate(counts): axes[1].text(i, val + 120, f"{val:,}", ha="center", fontsize=8)
    fig.suptitle(f"Dataset scale: {summary['subjects']} subjects and {gasi['research_manifest']['sensor_rows']:,} synchronized 1 Hz rows", fontsize=11)
    fig.savefig(FIG / "dataset_overview.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_primary_and_gasi() -> None:
    primary = json.loads((DATA / "primary_model_accuracy.json").read_text())
    gasi = json.loads((DATA / "gasi_evaluation_summary.json").read_text())
    labels = ["Accuracy", "Macro-F1", "ROC-AUC"]
    primary_values = [primary["metrics"]["accuracy"], primary["metrics"]["macro_f1"], primary["metrics"]["roc_auc"]]
    gasi_values = [gasi["overall"]["accuracy"], gasi["overall"]["macro_f1"], gasi["overall"]["roc_auc"]]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), constrained_layout=True)
    x = np.arange(len(labels))
    width = 0.36
    axes[0].bar(x - width / 2, primary_values, width, label="Personalized Extra Trees", color="#2563EB")
    axes[0].bar(x + width / 2, gasi_values, width, label="GASI v1", color="#EA580C")
    axes[0].set_xticks(x, labels)
    axes[0].set_ylim(0.55, 1.02)
    axes[0].set_ylabel("Score")
    axes[0].set_title("Held-out public-dataset results")
    axes[0].legend(fontsize=7, loc="lower left")
    for offset, values in [(-width / 2, primary_values), (width / 2, gasi_values)]:
        for i, val in enumerate(values): axes[0].text(i + offset, val + 0.012, f"{val:.3f}", ha="center", fontsize=7)

    audit = json.loads((DATA / "gasi_domain_audit.json").read_text())
    source_names = ["HHISS", "WESAD"]
    source_quality = [audit["quality_by_dataset"][0]["mean"], audit["quality_by_dataset"][1]["mean"]]
    axes[1].bar(source_names, source_quality, color=["#16A34A", "#7C3AED"])
    axes[1].set_ylim(0, 1.1)
    axes[1].set_ylabel("Mean quality score")
    axes[1].set_title("Source-domain audit")
    axes[1].text(0.5, 0.13, f"source predictability\naccuracy={audit['source_predictability_subject_grouped']['accuracy']:.3f}", ha="center", va="center", fontsize=8, transform=axes[1].transAxes, bbox={"boxstyle": "round", "facecolor": "#F8FAFC", "edgecolor": "#CBD5E1"})
    fig.suptitle("Accuracy gains require interpreting dataset shift", fontsize=11)
    fig.savefig(FIG / "primary_vs_gasi.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    session_summary()
    plot_sessions()
    plot_separate_bpm_charts()
    plot_model_comparison()
    plot_dataset_overview()
    plot_primary_and_gasi()


if __name__ == "__main__":
    main()
