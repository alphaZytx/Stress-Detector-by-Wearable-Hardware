# Report Tables

## Sensor mapping

| Hardware | Signal | Live fields | Feature count |
|---|---|---|---:|
| MAX30105 | Heart rate | `bpm`, `avg_bpm` | 7 |
| GSR sensor | Skin conductance | `gsr` | 8 |
| MLX90614 | Temperature | `temp_c` | 3 |
| **Total** | | | **18** |

Regenerate current metrics and comparison tables with
`scripts/train_all_models.py` after retraining.

## Primary calibrated model

| Evaluation | Subjects | Windows | Accuracy | Macro-F1 | Stress F1 | AUROC |
|---|---:|---:|---:|---:|---:|---:|
| Personalized Extra Trees, nested LOSO | 15 | 5,075 | **0.9574** | **0.9542** | **0.9420** | **0.9941** |

The held-out person contributes only a labelled 120-second resting calibration;
those calibration windows are excluded from scoring. These are WESAD results,
not external hardware results.

## GASI v1 implementation checkpoint

| Evaluation | Coverage | Macro-F1 | AUROC |
|---|---:|---:|---:|
| Frozen anchor, subject-disjoint validation | 100% | 0.707 | 0.807 |
| Guarded personal calibration proxy, accepted predictions only | 59.3% | 0.843 | 0.941 |

These values come from `reports/gasi/evaluation_summary.json`. The second row
is a selective result and must never be reported without coverage. The same
validation split influenced early stopping and calibration, so this table is
not an untouched final-test result or an external-hardware claim.
