#!/usr/bin/env python3
"""Train the domain-robust GASI temporal anchor and personal residual head."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from stress_detection.models.domain_training import (  # noqa: E402
    fit_normalizer,
    fit_personal_head,
    split_subjects,
    train_temporal_model,
)
from stress_detection.models.gasi import save_gasi_artifact  # noqa: E402


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=REPO_ROOT / "config/gasi.yaml"
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
    )
    parser.add_argument(
        "--output", type=Path, default=None
    )
    parser.add_argument(
        "--report", type=Path, default=None
    )
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--channels", type=int, default=None)
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args()
    config_path = args.config if args.config.is_absolute() else REPO_ROOT / args.config
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))

    def configured_path(cli_value: Path | None, section: str, key: str) -> Path:
        value = cli_value if cli_value is not None else Path(config[section][key])
        return value if value.is_absolute() else REPO_ROOT / value

    args.data_dir = configured_path(args.data_dir, "data", "directory")
    args.output = configured_path(args.output, "model", "output")
    args.report = configured_path(args.report, "reporting", "training_report")
    args.epochs = args.epochs if args.epochs is not None else int(config["training"]["epochs"])
    args.channels = args.channels if args.channels is not None else int(config["model"]["channels"])
    args.batch_size = (
        args.batch_size
        if args.batch_size is not None
        else int(config["training"]["batch_size"])
    )
    args.seed = args.seed if args.seed is not None else int(config["training"]["seed"])
    context_tokens = int(config["model"]["context_tokens"])
    min_tokens = int(config["model"]["min_tokens"])

    token_path = args.data_dir / "tokens_5s.parquet"
    sequence_path = args.data_dir / "sequences_index.parquet"
    if not token_path.exists() or not sequence_path.exists():
        raise FileNotFoundError(
            "Research v2 data is missing. Run scripts/build_research_dataset_v2.py first."
        )
    tokens = pd.read_parquet(token_path).reset_index(drop=True)
    sequences = pd.read_parquet(sequence_path)
    training_subjects, validation_subjects = split_subjects(sequences, seed=args.seed)
    train_sequences = sequences[sequences["subject_id"].isin(training_subjects)].copy()
    validation_sequences = sequences[
        sequences["subject_id"].isin(validation_subjects)
    ].copy()
    normalizer = fit_normalizer(tokens, training_subjects)
    model, training = train_temporal_model(
        tokens,
        train_sequences,
        validation_sequences,
        normalizer,
        context_tokens=context_tokens,
        channels=args.channels,
        epochs=args.epochs,
        batch_size=args.batch_size,
        seed=args.seed,
    )
    personal_coef, personal_intercept, default_scale = fit_personal_head(
        tokens[tokens["subject_id"].isin(training_subjects)]
    )
    thresholds = dict(config["guard"])
    metadata = {
        "model_type": "gasi",
        "training_subjects": len(training_subjects),
        "validation_subjects": len(validation_subjects),
        "training_subject_ids": sorted(training_subjects),
        "validation_subject_ids": sorted(validation_subjects),
        "training_sequences": int(len(train_sequences)),
        "validation_sequences": int(len(validation_sequences)),
        "validation_metrics": training["validation_metrics"],
        "seed": args.seed,
        "note": "Fixed research model; external hardware validation is still required.",
    }
    save_gasi_artifact(
        args.output,
        {
            "model_config": model.config_dict(),
            "model_state": model.state_dict(),
            "normalizer_center": normalizer.center,
            "normalizer_scale": normalizer.scale,
            "context_tokens": context_tokens,
            "min_tokens": min_tokens,
            "temperature": training["temperature"],
            "personal_coef": personal_coef,
            "personal_intercept": personal_intercept,
            "memory_default_scale": default_scale,
            "thresholds": thresholds,
            "metadata": metadata,
        },
    )
    report = {
        "artifact": str(args.output.relative_to(REPO_ROOT)),
        "artifact_sha256": _sha256(args.output),
        "research_manifest": json.loads(
            (args.data_dir / "build_manifest.json").read_text(encoding="utf-8")
        ),
        "metadata": metadata,
        "thresholds": thresholds,
        "best_epoch": training["best_epoch"],
        "temperature": training["temperature"],
        "history": training["history"],
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
