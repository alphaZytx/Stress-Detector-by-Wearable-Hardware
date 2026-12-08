# Clean Training Datasets

This directory contains the processed WESAD and HHISS Control data selected for
the project's three-sensor stress models. The model inputs are heart rate,
EDA/GSR, and skin temperature. Accelerometer, chest-sensor, questionnaire,
display-only, research-code, and checkpoint files are excluded.

The two datasets are now cleaned, unified, and ready for model training.

## What was produced

- 61 subjects: 15 WESAD and 46 HHISS
- 85,600 synchronized 1 Hz sensor rows
- 14,946 valid 30-second windows
- 7,244 baseline windows and 7,702 stress windows
- Exactly the project's canonical 18 model features
- Namespaced subject IDs for leakage-safe subject-grouped evaluation

## Training outputs

| File | Contents |
|---|---|
| `processed/wesad_sensors_1hz.parquet` | Clean WESAD baseline/stress sensor rows |
| `processed/hhiss_sensors_1hz.parquet` | Clean HHISS calm/stress sensor rows |
| `processed/sensors_wesad_hhiss_1hz.parquet` | Unified 1 Hz sensor table |
| `processed/wesad_features_30s.parquet` | WESAD 30-second feature windows |
| `processed/hhiss_features_30s.parquet` | HHISS 30-second feature windows |
| `processed/features_wesad_hhiss_v1.parquet` | Unified 18-feature training table |
| `processed/summary.json` | Counts, schema, and SHA-256 checksums |

### GASI research-v2 outputs

`processed/research_v2/` is the temporal, quality-aware representation used by
the current GASI model:

| File | Contents |
|---|---|
| `tokens_5s.parquet` / `.csv` | 16,982 non-overlapping 5-second tokens with signal quality and modality masks |
| `sequences_index.parquet` / `.csv` | 14,946 causal sequences covering 30 to 300 seconds without crossing subject/task boundaries |
| `domain_metadata.parquet` / `.csv` | Dataset, subject, task, and label counts retained for audit/evaluation |
| `quality_summary.parquet` / `.csv` | Quality distributions by source dataset and class |
| `build_manifest.json` | Schema version, source SHA-256, row counts, and context settings |

GASI's global anchor uses 16 unitless dynamic/quality/mask inputs. Absolute HR,
GSR, and temperature values are kept for the guarded personal residual branch,
not for the cross-device global anchor.

The same unified feature table is available at
`data/features/features_wesad_hhiss_v1.parquet`, which is the location used by
the model loader.

The final training table is
[`processed/features_wesad_hhiss_v1.parquet`](processed/features_wesad_hhiss_v1.parquet).

## CSV copies for visualization

The `csv/` directory contains full CSV copies of every processed Parquet table.
These files include all rows and columns and can be opened directly in Excel,
Google Sheets, VS Code, or other data viewers. They are provided for inspection
and visualization; model training should continue to use the Parquet files.

| CSV file | Rows | Contents |
|---|---:|---|
| `csv/wesad_sensors_1hz.csv` | 27,577 | Clean WESAD sensor rows |
| `csv/hhiss_sensors_1hz.csv` | 58,023 | Clean HHISS sensor rows |
| `csv/sensors_wesad_hhiss_1hz.csv` | 85,600 | Unified sensor rows |
| `csv/wesad_features_30s.csv` | 5,360 | WESAD feature windows |
| `csv/hhiss_features_30s.csv` | 9,586 | HHISS feature windows |
| `csv/features_wesad_hhiss_v1.csv` | 14,946 | Unified training windows |

## Removed from the project

- WESAD chest signals, accelerometer data, questionnaires, duplicate raw
  exports, and subject pickle files
- HHISS accelerometer data, raw PPG, `none` gaps, research scripts,
  checkpoints, and statistical-analysis files
- All other data not used by the heart-rate, GSR/EDA, and temperature model

## Cleaning contract

- WESAD keeps wrist BVP-derived BPM, wrist EDA, wrist temperature, and only raw
  labels 1 (baseline) and 2 (stress).
- HHISS keeps HR, EDA, and temperature; maps `calm` to baseline and `stress` to
  stress; and excludes `none` gaps.
- Signals are synchronized at 1 Hz.
- Windows are 30 seconds with a 5-second stride and never cross subject, task,
  label, or timestamp discontinuities.
- Feature tables contain the canonical 18 model features and namespaced subject
  IDs, enabling subject-grouped validation without cross-dataset ID collisions.

Train all supported models with:

```bash
.venv/bin/python scripts/train_all_models.py --version v1
```

Build and evaluate the current GASI research model with:

```bash
.venv/bin/python scripts/build_research_dataset_v2.py
.venv/bin/python scripts/train_gasi.py
.venv/bin/python scripts/audit_domain_shift.py
.venv/bin/python scripts/evaluate_gasi.py
```

The domain audit currently shows that WESAD versus HHISS remains highly
predictable even after unitless conversion. Therefore source-domain shift is a
documented open limitation, not a solved claim. Public-dataset scores must not
be presented as validation of the physical project hardware.

Rebuilding from raw downloads is supported by
`scripts/build_selected_datasets.py`. The raw files are not retained here after
successful validation.
