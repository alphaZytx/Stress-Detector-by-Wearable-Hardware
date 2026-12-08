#!/usr/bin/env python3
"""Build five-second GASI tokens, causal sequence indices, and audit metadata."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from stress_detection.features.multiscale import SequenceSpec, build_sequence_index  # noqa: E402
from stress_detection.features.tokenization import tokenize_sensor_frame  # noqa: E402


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sensors",
        type=Path,
        default=REPO_ROOT / "Datasets/processed/sensors_wesad_hhiss_1hz.parquet",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=REPO_ROOT / "Datasets/processed/research_v2",
    )
    parser.add_argument("--context-tokens", type=int, default=60)
    parser.add_argument("--min-tokens", type=int, default=6)
    args = parser.parse_args()

    sensors = pd.read_parquet(args.sensors)
    tokens = tokenize_sensor_frame(sensors).reset_index(drop=True)
    sequences = build_sequence_index(
        tokens,
        SequenceSpec(
            context_tokens=args.context_tokens,
            min_tokens=args.min_tokens,
            stride_tokens=1,
        ),
    )
    metadata = (
        tokens.groupby(["dataset", "subject_id", "task", "label"], observed=True)
        .size()
        .rename("tokens")
        .reset_index()
    )
    quality = (
        tokens.groupby(["dataset", "label"], observed=True)[
            ["q_hr", "q_gsr", "q_temp", "q_overall"]
        ]
        .agg(["mean", "median", "min"])
    )
    quality.columns = ["_".join(column) for column in quality.columns]
    quality = quality.reset_index()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    tokens.to_parquet(args.output_dir / "tokens_5s.parquet", index=False, compression="zstd")
    sequences.to_parquet(
        args.output_dir / "sequences_index.parquet", index=False, compression="zstd"
    )
    metadata.to_parquet(
        args.output_dir / "domain_metadata.parquet", index=False, compression="zstd"
    )
    quality.to_parquet(
        args.output_dir / "quality_summary.parquet", index=False, compression="zstd"
    )
    # CSV mirrors are intentionally included for manual inspection in the IDE.
    tokens.to_csv(args.output_dir / "tokens_5s.csv", index=False)
    sequences.to_csv(args.output_dir / "sequences_index.csv", index=False)
    metadata.to_csv(args.output_dir / "domain_metadata.csv", index=False)
    quality.to_csv(args.output_dir / "quality_summary.csv", index=False)

    manifest = {
        "schema_version": "gasi_research_v2",
        "source": str(args.sensors.relative_to(REPO_ROOT)),
        "source_sha256": _sha256(args.sensors),
        "sensor_rows": int(len(sensors)),
        "tokens": int(len(tokens)),
        "sequences": int(len(sequences)),
        "subjects": int(tokens["subject_id"].nunique()),
        "datasets": tokens["dataset"].value_counts().sort_index().to_dict(),
        "labels": tokens["label"].value_counts().sort_index().to_dict(),
        "context_tokens": args.context_tokens,
        "min_tokens": args.min_tokens,
    }
    (args.output_dir / "build_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
