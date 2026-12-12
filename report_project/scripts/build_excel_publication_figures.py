from __future__ import annotations

import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D


ROOT = Path(__file__).resolve().parents[2]
WORKBOOK_DIR = ROOT / "Charts"
OUT = Path(__file__).resolve().parents[1] / "figures"
OUT.mkdir(parents=True, exist_ok=True)

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}


def column_number(cell_ref: str) -> int:
    number = 0
    for char in cell_ref:
        if not char.isalpha():
            break
        number = number * 26 + ord(char.upper()) - 64
    return number


def xlsx_rows(path: Path) -> dict[int, dict[int, str]]:
    with ZipFile(path) as workbook:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in workbook.namelist():
            root = ET.fromstring(workbook.read("xl/sharedStrings.xml"))
            shared_strings = [
                "".join(node.text or "" for node in item.findall(".//m:t", NS))
                for item in root.findall("m:si", NS)
            ]

        workbook_root = ET.fromstring(workbook.read("xl/workbook.xml"))
        relationships_root = ET.fromstring(
            workbook.read("xl/_rels/workbook.xml.rels")
        )
        relationships = {
            node.attrib["Id"]: node.attrib["Target"]
            for node in relationships_root
        }

        sheet_target = None
        for sheet in workbook_root.findall(".//m:sheets/m:sheet", NS):
            if sheet.attrib["name"].lower() == "chart data":
                sheet_target = relationships[
                    sheet.attrib["{" + NS["r"] + "}id"]
                ].lstrip("/")
                break
        if sheet_target is None:
            raise ValueError(f"Chart Data sheet not found in {path}")

        sheet_root = ET.fromstring(workbook.read(sheet_target))
        rows: dict[int, dict[int, str]] = {}
        for row in sheet_root.findall(".//m:sheetData/m:row", NS):
            row_values: dict[int, str] = {}
            for cell in row.findall("m:c", NS):
                value = cell.findtext("m:v", default="", namespaces=NS)
                cell_type = cell.attrib.get("t")
                if cell_type == "s" and value:
                    value = shared_strings[int(value)]
                elif cell_type == "inlineStr":
                    value = cell.findtext(".//m:t", default="", namespaces=NS)
                row_values[column_number(cell.attrib["r"])] = value
            rows[int(row.attrib["r"])] = row_values
        return rows


def number(value: str | None) -> float:
    if value in (None, ""):
        return math.nan
    try:
        return float(value)
    except ValueError:
        return math.nan


def elapsed_time(values: list[str | None]) -> np.ndarray:
    """Convert workbook category values to elapsed seconds for publication plots."""
    result = np.array([number(value) for value in values], dtype=float)
    if len(result) > 1 and not np.isfinite(result[0]) and np.isfinite(result[1:]).any():
        result[0] = 0.0
    return result


def summary_rows(path: Path) -> list[dict[str, float | str]]:
    rows = xlsx_rows(path)
    result = []
    for index in range(6, 21):
        row = rows[index]
        result.append(
            {
                "session": row.get(1, ""),
                "bpm_max": number(row.get(3)),
                "bpm_pulse": number(row.get(4)),
                "bpm_bias": number(row.get(5)),
                "spo2_max": number(row.get(10)),
                "spo2_pulse": number(row.get(11)),
                "body_max": number(row.get(12)),
                "body_therm": number(row.get(13)),
                "ambient": number(row.get(14)),
                "gsr": number(row.get(17)),
                "dropout": number(row.get(18)) * 100.0,
            }
        )
    return result


def session_series(path: Path, start_row: int = 6) -> dict[str, np.ndarray]:
    rows = xlsx_rows(path)
    indices = range(start_row, start_row + 31)
    return {
        "time": elapsed_time([rows[i].get(21) for i in indices]),
        "bpm_max": np.array([number(rows[i].get(22)) for i in indices]),
        "bpm_pulse": np.array([number(rows[i].get(23)) for i in indices]),
        "spo2_max": np.array([number(rows[i].get(27)) for i in indices]),
        "spo2_pulse": np.array([number(rows[i].get(28)) for i in indices]),
        "body_max": np.array([number(rows[i].get(32)) for i in indices]),
        "body_therm": np.array([number(rows[i].get(33)) for i in indices]),
        "ambient": np.array([number(rows[i].get(34)) for i in indices]),
        "gsr": np.array([number(rows[i].get(37)) for i in indices]),
    }


def apply_publication_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 8.5,
            "axes.titlesize": 9.5,
            "axes.labelsize": 8.5,
            "xtick.labelsize": 7,
            "ytick.labelsize": 7,
            "legend.fontsize": 7,
            "figure.dpi": 160,
            "savefig.dpi": 320,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.color": "#D9E0E8",
            "grid.linewidth": 0.55,
            "grid.alpha": 0.9,
        }
    )


def save_figure(fig: plt.Figure, stem: str) -> None:
    fig.savefig(OUT / f"{stem}.png", bbox_inches="tight", facecolor="white")
    fig.savefig(OUT / f"{stem}.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def format_session_axis(axis: plt.Axes) -> None:
    """Format the 15-session summary axis as three readable collection days."""
    axis.set_xlim(-0.5, 14.5)
    axis.set_xticks([2, 7, 12], ["Day 1", "Day 2", "Day 3"])
    axis.set_xticks(np.arange(15), minor=True)
    axis.tick_params(axis="x", which="major", length=0, pad=4)
    axis.tick_params(axis="x", which="minor", length=2, color="#7B8794")
    axis.axvspan(-0.5, 4.5, color="#F7FAFC", zorder=0)
    axis.axvspan(9.5, 14.5, color="#F7FAFC", zorder=0)
    axis.axvline(4.5, color="#8A96A3", lw=0.8, ls=":", zorder=1)
    axis.axvline(9.5, color="#8A96A3", lw=0.8, ls=":", zorder=1)


def plot_physiology(workbooks: dict[str, list[dict[str, float | str]]]) -> None:
    fig, axes = plt.subplots(
        3,
        2,
        figsize=(10.8, 8.0),
        sharex=True,
        sharey="row",
        constrained_layout=True,
    )
    participant_names = {"person 1": "Participant 1", "person 2": "Participant 2"}
    metrics = (
        ("bpm_max", "bpm_pulse", "BPM", "BPM", "MAX30102", "Reference"),
        ("spo2_max", "spo2_pulse", "SpO$_2$", "SpO$_2$ (%)", "MAX30102", "Reference"),
        (
            "body_max",
            "body_therm",
            "Body temperature",
            "Temperature ($^\circ$C)",
            "MAX30102 body",
            "Thermometer",
        ),
    )
    for column_index, (participant, records) in enumerate(workbooks.items()):
        x = np.arange(len(records))
        for row_index, (key_a, key_b, title, ylabel, label_a, label_b) in enumerate(metrics):
            axis = axes[row_index, column_index]
            axis.plot(
                x,
                [item[key_a] for item in records],
                color="#1F77B4" if row_index < 2 else "#B2182B",
                lw=1.35,
                marker="o",
                ms=2.4,
                label=label_a,
                zorder=3,
            )
            axis.plot(
                x,
                [item[key_b] for item in records],
                color="#D95F02" if row_index < 2 else "#2166AC",
                lw=1.2,
                ls="--",
                marker="o",
                ms=2.1,
                label=label_b,
                zorder=3,
            )
            axis.set_title(f"{participant_names[participant]}: {title}")
            axis.set_ylabel(ylabel)
            format_session_axis(axis)
            axis.legend(loc="best", frameon=True, framealpha=0.92, ncol=2)
            if row_index == 2:
                axis.set_xlabel("Collection day (five readings per day)")
    fig.suptitle(
        "Excel-workbook summary charts: physiological channels",
        fontsize=12,
        fontweight="bold",
    )
    save_figure(fig, "excel_workbook_physiology")


def plot_quality(workbooks: dict[str, list[dict[str, float | str]]]) -> None:
    fig, axes = plt.subplots(
        3,
        2,
        figsize=(10.8, 7.6),
        sharex=True,
        sharey="row",
        constrained_layout=True,
    )
    participant_names = {"person 1": "Participant 1", "person 2": "Participant 2"}
    metrics = (
        ("gsr", "GSR variation", "GSR (a.u.)", "#6A3D9A"),
        ("dropout", "Dropout rate", "Dropped samples (%)", "#E66101"),
        ("bpm_bias", "BPM sensor bias", "MAX30102 - reference (BPM)", "#1B9E77"),
    )
    for column_index, (participant, records) in enumerate(workbooks.items()):
        x = np.arange(len(records))
        for row_index, (key, title, ylabel, color) in enumerate(metrics):
            axis = axes[row_index, column_index]
            axis.plot(x, [item[key] for item in records], color=color, marker="o", ms=2.8, lw=1.25)
            if key == "bpm_bias":
                axis.axhline(0, color="#6B7280", lw=0.7, alpha=0.7)
            axis.set_title(f"{participant_names[participant]}: {title}")
            axis.set_ylabel(ylabel)
            format_session_axis(axis)
            if row_index == 2:
                axis.set_xlabel("Collection day (five readings per day)")
    fig.suptitle(
        "Excel-workbook summary charts: quality and agreement",
        fontsize=12,
        fontweight="bold",
    )
    save_figure(fig, "excel_workbook_quality")


def session_start_row(session_index: int) -> int:
    """Return the Chart Data row used by the workbook for one session chart."""
    return 6 + session_index * 36


def plot_separate_session_family_charts(workbooks: dict[str, Path]) -> None:
    """Export each repeated workbook chart family as separate session subplots."""
    participant_names = {"person 1": "Participant 1", "person 2": "Participant 2"}
    families = (
        (
            "bpm",
            "BPM session charts",
            "bpm_max",
            "bpm_pulse",
            "BPM",
            "MAX30102",
            "Pulse oximeter",
        ),
        (
            "spo2",
            "SpO$_2$ session charts",
            "spo2_max",
            "spo2_pulse",
            "SpO$_2$ (%)",
            "MAX30102",
            "Pulse oximeter",
        ),
        (
            "temperature",
            "Temperature session charts",
            "body_max",
            "body_therm",
            "Temperature ($^\circ$C)",
            "MAX30102 body",
            "Thermometer",
        ),
        (
            "gsr",
            "GSR session charts",
            "gsr",
            None,
            "GSR (a.u.)",
            "GSR",
            None,
        ),
    )

    for stem, title, key_a, key_b, ylabel, label_a, label_b in families:
        fig, axes = plt.subplots(
            6,
            5,
            figsize=(12.0, 6.8),
            sharex=True,
            sharey=True,
            constrained_layout=False,
        )
        axes = np.asarray(axes)
        for participant_index, (participant, path) in enumerate(workbooks.items()):
            for session_index in range(15):
                day_index = session_index // 5
                reading_index = session_index % 5
                axis = axes[participant_index * 3 + day_index, reading_index]
                series = session_series(path, session_start_row(session_index))
                axis.plot(
                    series["time"],
                    series[key_a],
                    color="#1F77B4",
                    lw=0.9,
                    label=label_a,
                )
                if key_b is not None:
                    axis.plot(
                        series["time"],
                        series[key_b],
                        color="#D95F02",
                        lw=0.8,
                        ls="--",
                        label=label_b,
                    )
                if stem == "temperature":
                    axis.plot(
                        series["time"],
                        series["ambient"],
                        color="#238B8D",
                        lw=0.8,
                        ls=":",
                        label="Ambient",
                    )
                axis.set_title(
                    f"{participant_names[participant]}  D{day_index + 1}-R{reading_index + 1}",
                    fontsize=7.2,
                    pad=2,
                )
                axis.set_xlim(0, 900)
                axis.set_xticks([0, 450, 900])
                axis.tick_params(axis="both", labelsize=5.5, pad=1)
                if reading_index == 0:
                    axis.set_ylabel(ylabel, fontsize=6.5)
                if participant_index == 1 and day_index == 2:
                    axis.set_xlabel("s", fontsize=6.5)

        handles = [Line2D([0], [0], color="#1F77B4", lw=1.2, label=label_a)]
        if label_b is not None:
            handles.append(Line2D([0], [0], color="#D95F02", lw=1.2, ls="--", label=label_b))
        if stem == "temperature":
            handles.append(Line2D([0], [0], color="#238B8D", lw=1.2, ls=":", label="Ambient"))
        fig.suptitle(
            f"{title}: each workbook session shown separately",
            fontsize=12,
            fontweight="bold",
        )
        fig.legend(
            handles=handles,
            loc="upper center",
            bbox_to_anchor=(0.5, 0.96),
            ncol=len(handles),
            frameon=True,
            framealpha=0.92,
            fontsize=7,
        )
        fig.text(0.01, 0.74, "Participant 1", rotation=90, va="center", ha="center", fontsize=8)
        fig.text(0.01, 0.27, "Participant 2", rotation=90, va="center", ha="center", fontsize=8)
        fig.text(0.5, 0.015, "Elapsed time within the workbook session (s)", ha="center", fontsize=8)
        fig.tight_layout(rect=(0.035, 0.045, 1, 0.90), h_pad=0.8, w_pad=0.8)
        save_figure(fig, f"excel_workbook_sessions_{stem}")


def plot_representative_sessions(workbooks: dict[str, Path]) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(10.5, 6.5), constrained_layout=True)
    colors = {"person 1": "#1F77B4", "person 2": "#D95F02"}
    for row_index, (participant, path) in enumerate(workbooks.items()):
        series = session_series(path)
        color = colors[participant]
        axes[row_index, 0].plot(series["time"], series["bpm_max"], color=color, lw=1.3, label="MAX30102")
        axes[row_index, 0].plot(series["time"], series["bpm_pulse"], color="#404040", ls="--", lw=1.15, label="Reference")
        axes[row_index, 0].set_title(f"{participant.title()}, Day 1 Reading 1: BPM")
        axes[row_index, 0].set_ylabel("BPM")
        axes[row_index, 0].legend(loc="best", frameon=True, framealpha=0.92)

        axes[row_index, 1].plot(series["time"], series["body_max"], color="#B2182B", lw=1.25, label="MAX30102 body")
        axes[row_index, 1].plot(series["time"], series["body_therm"], color="#2166AC", ls="--", lw=1.15, label="Thermometer")
        axes[row_index, 1].plot(series["time"], series["ambient"], color="#238B8D", lw=1.15, label="Ambient")
        axes[row_index, 1].set_title(f"{participant.title()}, Day 1 Reading 1: temperature")
        axes[row_index, 1].set_ylabel("Temperature ($^\circ$C)")
        axes[row_index, 1].legend(loc="best", frameon=True, framealpha=0.92)
        for axis in axes[row_index]:
            axis.set_xlabel("Elapsed time (s)")
    fig.suptitle("Representative session charts reproduced from workbook time-series ranges", fontsize=12, fontweight="bold")
    save_figure(fig, "excel_workbook_representative_sessions")


def plot_training_history() -> None:
    path = ROOT / "reports" / "gasi" / "training_summary.json"
    if not path.exists():
        return
    data = json.loads(path.read_text())
    history = data.get("history", [])
    if not history:
        return
    epochs = [item["epoch"] for item in history]
    fig, axes = plt.subplots(1, 2, figsize=(9.8, 3.6), constrained_layout=True)
    axes[0].plot(epochs, [item["loss"] for item in history], color="#1F77B4", lw=1.5)
    axes[0].set_title("Training loss")
    axes[0].set_xlabel("Epoch")
    axes[0].set_ylabel("Loss")
    axes[1].plot(epochs, [item["macro_f1"] for item in history], color="#D95F02", lw=1.5, label="Macro-F1")
    axes[1].plot(epochs, [item["roc_auc"] for item in history], color="#238B8D", lw=1.5, label="ROC-AUC")
    axes[1].set_title("Validation metrics")
    axes[1].set_xlabel("Epoch")
    axes[1].set_ylabel("Score")
    axes[1].legend(frameon=True)
    fig.suptitle("GASI training history", fontsize=12, fontweight="bold")
    save_figure(fig, "gasi_training_history")


def plot_confusion_matrix() -> None:
    path = ROOT / "reports" / "primary_model_accuracy.json"
    if not path.exists():
        return
    matrix = np.array(json.loads(path.read_text())["metrics"]["confusion_matrix"])
    fig, axis = plt.subplots(figsize=(4.6, 3.8), constrained_layout=True)
    image = axis.imshow(matrix, cmap="Blues")
    for row in range(matrix.shape[0]):
        for col in range(matrix.shape[1]):
            axis.text(col, row, f"{matrix[row, col]:,}", ha="center", va="center", fontweight="bold")
    axis.set_xticks([0, 1], ["Baseline", "Stress"])
    axis.set_yticks([0, 1], ["Baseline", "Stress"])
    axis.set_xlabel("Predicted label")
    axis.set_ylabel("True label")
    axis.set_title("Personalized Extra Trees confusion matrix")
    fig.colorbar(image, ax=axis, shrink=0.8, label="Windows")
    save_figure(fig, "primary_confusion_matrix")


def plot_domain_audit() -> None:
    path = ROOT / "reports" / "gasi" / "domain_audit.json"
    if not path.exists():
        return
    data = json.loads(path.read_text())
    quality = {item["dataset"]: item["mean"] for item in data["quality_by_dataset"]}
    shifts = data["largest_feature_shifts"][:5]
    fig, axes = plt.subplots(1, 2, figsize=(9.8, 3.8), constrained_layout=True)
    axes[0].bar(list(quality), list(quality.values()), color=["#238B8D", "#D95F02"])
    axes[0].set_ylim(0, 1.08)
    axes[0].set_ylabel("Mean quality")
    axes[0].set_title("Quality by data source")
    axes[1].barh([item["feature"] for item in shifts][::-1], [item["ks_statistic"] for item in shifts][::-1], color="#6A3D9A")
    axes[1].set_xlim(0, 1.05)
    axes[1].set_xlabel("KS statistic")
    axes[1].set_title("Largest feature shifts")
    fig.suptitle("WESAD-HHISS domain-shift audit", fontsize=12, fontweight="bold")
    save_figure(fig, "domain_shift_audit")


def plot_model_latency() -> None:
    names = ["SVM", "RF", "XGBoost", "MLP", "Soft vote", "Stacking"]
    medians = np.array([0.16, 13.51, 0.11, 0.14, 14.04, 14.09])
    p95 = np.array([0.22, 13.90, 0.17, 0.20, 14.30, 14.30])
    fig, axis = plt.subplots(figsize=(7.8, 3.7), constrained_layout=True)
    x = np.arange(len(names))
    axis.bar(x - 0.18, medians, width=0.36, color="#1F77B4", label="Median")
    axis.bar(x + 0.18, p95, width=0.36, color="#D95F02", label="p95")
    axis.set_xticks(x, names, rotation=25, ha="right")
    axis.set_ylabel("Latency (ms)")
    axis.set_title("Single-window inference latency")
    axis.legend(frameon=True)
    save_figure(fig, "model_latency")


def main() -> None:
    apply_publication_style()
    paths = {
        "person 1": WORKBOOK_DIR / "person_1_bpm_comparison.xlsx",
        "person 2": WORKBOOK_DIR / "person_2_bpm_comparison.xlsx",
    }
    if not all(path.exists() for path in paths.values()):
        raise FileNotFoundError("Expected participant Excel workbooks were not found")
    summaries = {participant: summary_rows(path) for participant, path in paths.items()}
    plot_physiology(summaries)
    plot_quality(summaries)
    plot_separate_session_family_charts(paths)
    plot_training_history()
    plot_confusion_matrix()
    plot_domain_audit()
    plot_model_latency()


if __name__ == "__main__":
    main()
