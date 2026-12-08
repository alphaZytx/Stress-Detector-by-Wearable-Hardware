from pathlib import Path

import pandas as pd

from stress_detection.models import dataset as dataset_module
from stress_detection.service.features.schema import FEATURE_COLUMNS


def test_load_selected_dataset_uses_canonical_schema(tmp_path: Path, monkeypatch) -> None:
    rows = []
    for subject_id, label in (("WESAD_S2", "baseline"), ("HHISS_001", "stress")):
        row = {
            "window_start_ms": 0,
            "window_end_ms": 29000,
            "condition": label,
            "label": label,
            "subject_id": subject_id,
        }
        row.update({name: 1.0 for name in FEATURE_COLUMNS})
        rows.append(row)

    path = tmp_path / "features_wesad_hhiss_v1.parquet"
    pd.DataFrame(rows).to_parquet(path, index=False)
    monkeypatch.setattr(dataset_module, "selected_feature_data_path", lambda: path)

    loaded = dataset_module.load_selected_dataset()

    assert loaded.n_subjects == 2
    assert loaded.n_windows == 2
    assert loaded.feature_names == FEATURE_COLUMNS
    assert loaded.summary()["class_counts"] == {"baseline": 1, "stress": 1}
