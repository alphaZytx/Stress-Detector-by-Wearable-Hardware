"""Causal sequence indexing and padding for temporal GASI models."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

@dataclass(frozen=True)
class SequenceSpec:
    context_tokens: int = 60
    min_tokens: int = 6
    stride_tokens: int = 1


def build_sequence_index(tokens: pd.DataFrame, spec: SequenceSpec = SequenceSpec()) -> pd.DataFrame:
    """Build causal end-point indices without crossing subject/segment boundaries."""

    if spec.min_tokens < 1 or spec.context_tokens < spec.min_tokens:
        raise ValueError("context_tokens must be >= min_tokens >= 1")
    expected = {"dataset", "subject_id", "segment_id", "task", "label"}
    missing = expected - set(tokens.columns)
    if missing:
        raise ValueError(f"Token table missing sequence metadata: {sorted(missing)}")

    rows: list[dict] = []
    group_columns = ["dataset", "subject_id", "segment_id", "task"]
    for keys, group in tokens.groupby(group_columns, sort=False, observed=True):
        positions = group.index.to_numpy(dtype=np.int64)
        if positions.size < spec.min_tokens:
            continue
        for local_end in range(spec.min_tokens - 1, positions.size, spec.stride_tokens):
            local_start = max(0, local_end - spec.context_tokens + 1)
            end_row = int(positions[local_end])
            start_row = int(positions[local_start])
            dataset, subject_id, segment_id, task = keys
            label = str(tokens.at[end_row, "label"])
            rows.append(
                {
                    "sequence_id": len(rows),
                    "dataset": str(dataset),
                    "subject_id": str(subject_id),
                    "segment_id": int(segment_id),
                    "task": str(task),
                    "start_row": start_row,
                    "end_row": end_row,
                    "length": int(local_end - local_start + 1),
                    "label": label,
                    "target": int(label == "stress"),
                }
            )
    return pd.DataFrame(rows)


def padded_sequence(
    token_values: np.ndarray,
    start_row: int,
    end_row: int,
    context_tokens: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Return a left-padded causal sequence and its 0/1 validity mask."""

    sequence = np.asarray(token_values[start_row : end_row + 1], dtype=np.float32)
    if len(sequence) > context_tokens:
        sequence = sequence[-context_tokens:]
    output = np.zeros((context_tokens, sequence.shape[1]), dtype=np.float32)
    mask = np.zeros(context_tokens, dtype=np.float32)
    output[-len(sequence) :] = sequence
    mask[-len(sequence) :] = 1.0
    return output, mask
