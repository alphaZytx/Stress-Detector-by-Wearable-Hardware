# Wearable Stress Detection

Real-time baseline-versus-stress classification from an ESP8266 NodeMCU wearable using three model sensors plus an audited SpO2 channel:

- **MAX30105** — optical heart rate (`bpm`, `avg_bpm`)
- **MAX30105 red/IR** — quality-gated SpO2 (`spo2_pct`, display/storage only)
- **GSR sensor** — skin conductance (`gsr`)
- **MLX90614** — contactless temperature (`temp_c`)

The FastAPI service accepts samples at 1 Hz, builds a rolling 30-second window,
extracts 18 features every 5 seconds, and uses the calibrated Personalized
Extra Trees model by default. A complete 120-second resting calibration enables
the 95.74%-validated personalized path; without calibration, the same artifact
automatically uses its Soft Voting fallback. Session storage, hardware
integrations, the React dashboard, and the experimental GASI research pipeline
remain available.

```mermaid
flowchart LR
  HR[MAX30105<br/>heart rate] --> ESP[ESP8266 NodeMCU]
  GSR[GSR sensor<br/>skin conductance] --> ESP
  TEMP[MLX90614<br/>temperature] --> ESP
  ESP -->|USB serial<br/>raw PPG/GSR/TEMP| API[FastAPI service]
  API --> F[30 s window<br/>18 features]
  CAL[120 s resting calibration] --> M[Personalized Extra Trees]
  F --> M
  M --> UI[React dashboard]
```

## Machine-learning pipeline

The ML task is binary classification:

```text
baseline = 0
stress   = 1
```

One live prediction is produced every 5 seconds after a 30-second warm-up.
Training and evaluation keep all tokens and sequences from one person in the
same fold; a random row-level split would leak adjacent measurements between
train and test sets.

The following second pipeline is the experimental GASI research path, not the
current deployment default:

```mermaid
flowchart LR
  RAW[1 Hz HR + GSR + temperature] --> TOK[Non-overlapping 5 s tokens]
  TOK --> Q[Quality scores + modality masks]
  Q --> TCN[Causal TCN<br/>up to 300 s context]
  TCN --> GUARD[Uncertainty + disagreement guard]
  CAL[120 s resting calibration] --> MEM[Fast/slow personal memory]
  MEM --> GUARD
  GUARD --> OUT[Baseline / Stress / Uncertain]
  GUARD --> CAND[Quarantined baseline candidate]
  CAND -->|consistent| COMMIT[Commit]
  CAND -->|unsafe| ROLLBACK[Rollback]
```

### Sensor and feature contract

The NodeMCU emits raw timestamped records. The PC-side
[`Sensor_data_process.py`](src/stress_detection/service/Sensor_data_process.py)
converts them to the one-second sample consumed by the existing service:

```text
PPG,timestamp_ms,ir,red,sequence
GSR,timestamp_ms,adc_raw
TEMP,timestamp_ms,object_temp_c,ambient_temp_c
```

The processor performs the no-contact GSR calibration, resistance-to-conductance
conversion, BPM/SpO2 estimation, quality gates, and one-second aggregation on
the PC. Example processed service sample:

```text
timestamp_ms=0,bpm=76,avg_bpm=74,gsr=8.4231,temp_c=34.27,spo2=97.42
```

All temperatures stay in °C from firmware through inference and the dashboard.
The PC quality gates accept body/skin object temperature only in 22–42 °C and
ambient temperature in 10–45 °C. BPM values outside 40–200 and SpO₂ values
outside 70–100% become missing rather than being clipped. These are signal
quality limits, not medical diagnosis thresholds; in particular, exercise can
legitimately produce BPM above 130.

The Grove-style GSR board measures skin resistance through an analog output.
The host processor converts its calibrated resistance to conductance in µS and
preserves the raw ADC code for auditability. Invalid GSR values remain missing;
they are not silently converted to zero.

The dashboard diagnostic view and legacy classifiers use these 18 ordered
features:

| Sensor | Features |
|---|---|
| MAX30105 heart rate (7) | `hr_mean`, `hr_std`, `hr_min`, `hr_max`, `hr_range`, `hr_slope`, `hr_pnn_proxy` |
| GSR skin conductance (8) | `gsr_mean`, `gsr_std`, `gsr_min`, `gsr_max`, `gsr_range`, `gsr_slope`, `gsr_auc`, `gsr_peaks` |
| MLX90614 temperature (3) | `temp_mean`, `temp_std`, `temp_slope` |

`src/stress_detection/service/features/schema.py` is the canonical ordering for
the legacy classifiers and dashboard diagnostic view. GASI separately uses 16
unitless temporal dynamics, quality, and mask inputs generated from each
5-second token. SpO2, ambient temperature, IR, and finger-presence values may
be shown by the hardware monitor, but they are deliberately **not** classifier
inputs because WESAD and HHISS have no synchronized SpO2 labels. The PC
processor rejects weak/unstable optical estimates instead of clipping them; a MAX30105
breakout is not a certified medical oximeter, so this channel is for wellness
trends and sensor-quality monitoring until a labelled SpO2 dataset is collected.

### Training datasets

| Dataset mode | Subjects | Windows | Purpose |
|---|---:|---:|---|
| Cleaned WESAD + HHISS | 61 | 14,946 | Recommended retraining set for all four base models and both ensembles |
| GASI research v2 | 61 | 16,982 tokens / 14,946 sequences | Quality-aware causal temporal training and subject-held-out evaluation |
| WESAD hardware-compatible | 15 | 5,360 | Trains and compares the raw-feature SVM, Random Forest, XGBoost, MLP, soft-voting, and stacking models |
| Personalized WESAD | 15 | 5,075 | Trains Extra Trees after removing each subject's 120-second calibration period and applying the live relative-baseline transform |
| Combined WESAD + project recording | 16 | 5,462 | Legacy/experimental combined-data path used by the individual model scripts |

The WESAD adapter uses wrist BVP to derive heart rate, EDA as the GSR signal,
and wrist temperature. Only the WESAD `baseline` and `stress` labels are used.
The HHISS adapter uses its 1 Hz heart-rate stream, downsamples EDA and skin
temperature to 1 Hz, maps `calm` to `baseline`, maps `stress` to `stress`, and
drops `none` gaps. Subject IDs are prefixed by dataset, and 30-second windows
are built within individual task segments so a window cannot cross a task or
recording gap. The cleaned sensor and feature tables are under
`Datasets/processed/`; the training copy is
`data/features/features_wesad_hhiss_v1.parquet`.
The personalized representation divides HR and GSR magnitude features by the
user's resting means and expresses `temp_mean` as a resting-temperature delta.
The exact transform is shared by training and serving in
`src/stress_detection/features/calibration.py`.

### Models

The deployed high-accuracy model is Personalized Extra Trees. GASI and the
other classifiers remain available as research/comparison models:

| Model | Role and implementation |
|---|---|
| **Personalized Extra Trees (default)** | 120 s resting baseline + relative 18-feature windows → `ExtraTreesClassifier`; Soft Voting fallback when calibration is incomplete |
| GASI (experimental) | Unitless 5-second dynamics + quality/masks → causal TCN → frozen global anchor + guarded personal residual memory |
| SVM | `StandardScaler -> RBF SVC(probability=True)` |
| Random Forest | `RandomForestClassifier` |
| XGBoost | `XGBClassifier(binary:logistic, tree_method=hist)` |
| MLP | `StandardScaler -> MLPClassifier(64, 32, 16)` |
| Soft Voting | Mean of the four base-model stress probabilities |
| Stacking | Grouped out-of-fold base probabilities passed to Logistic Regression |

The GASI artifact is retained for continued paper experiments, but it is not
the default because its current combined-dataset validation is materially below
the calibrated model.

### Training and evaluation protocol

The primary personalized model was revalidated from the checked-in cleaned
WESAD files on 3 December 2026. Nested leave-one-subject-out evaluation produced
**95.74% accuracy**, **0.954 macro-F1**, **0.942 stress F1**, and **0.994
ROC-AUC** over 5,075 post-calibration windows from 15 subjects. Each outer fold
kept one complete subject unseen; Extra Trees hyperparameters were selected
only from the remaining subjects using grouped inner cross-validation. The
held-out subject contributed only the same labelled 120-second resting
calibration required at runtime, and calibration windows were excluded from
scoring. See `reports/primary_model_accuracy.json`; reproduce it with
`.venv/bin/python scripts/evaluate_primary_model.py`.

This is a public-dataset result, not measured physical-wearable or clinical
accuracy. Actual-device performance still requires a locked multi-subject
hardware study.

The legacy baselines retain their subject-grouped/nested evaluation workflow.
GASI v1 currently uses a deterministic dataset-stratified subject split: 49
training subjects and 12 subject-disjoint validation subjects. Its robust
normalizer is fitted on training subjects only, GroupDRO balances
dataset-by-task groups, and temperature scaling is fitted on held-out logits.
The validation subjects are used for early stopping and calibration, so they
are not an untouched final test set. This is an implementation checkpoint, not
the final nested protocol required for a publication claim.

The runtime-style MC-dropout evaluation gives the frozen anchor macro-F1 about
`0.707` and AUROC about `0.807`. At approximately `59.3%` accepted coverage,
the guarded calibration proxy gives macro-F1 about `0.843`; rejected cases are
returned as `uncertain`. This selective number must always be reported with its
coverage and is not an external-hardware result. See
`reports/gasi/evaluation_summary.json`.

For legacy model comparison, hyperparameter selection and reported evaluation
remain separate:

1. A subject-grouped `GroupKFold` search selects parameters and fits the
   deployable artifact on all available training subjects.
2. A nested leave-one-subject-out (LOSO) evaluation then repeats tuning inside
   every outer fold. The held-out subject is not used for parameter selection,
   stacking meta-features, voting weights, or threshold selection.
3. All models use a fixed `P(stress) >= 0.5` decision threshold.

The GASI build, training, domain audit, and evaluation entry points are:

```bash
.venv/bin/python scripts/build_research_dataset_v2.py
.venv/bin/python scripts/train_gasi.py
.venv/bin/python scripts/audit_domain_shift.py
.venv/bin/python scripts/evaluate_gasi.py
```

Hyperparameters and guard thresholds are recorded in `config/gasi.yaml`.
Legacy comparisons can still be regenerated with
`scripts/train_all_models.py --version v1`.

### Runtime inference

With the default configuration, the service:

1. collects raw PPG/GSR/temperature records and lets the PC processor produce
   validated 1 Hz HR, GSR, and temperature samples;
2. builds an 18-feature window every 5 seconds after the 30-second warm-up;
3. applies the user's completed 120-second resting baseline transform;
4. uses Personalized Extra Trees when calibration is complete, otherwise the
   bundled Soft Voting fallback; and
5. smooths the probability, stores the session, and streams the unchanged
   prediction contract to the existing dashboard.

When `inference.model_type` is explicitly changed to `gasi`, the service instead:

1. converts valid 1 Hz samples into non-overlapping 5-second GASI tokens;
2. waits for six tokens, then evaluates causal context after the 30-second warm-up;
3. computes per-modality quality plus MC-dropout uncertainty;
4. combines a frozen global anchor with the personal residual expert when a
   calibration or saved memory is available;
5. returns `uncertain` and freezes adaptation when quality, uncertainty, or
   global/personal disagreement violates the configured guard;
6. quarantines baseline updates for three clean observations before commit and
   rolls unsafe candidates back; and
7. persists committed per-user adaptation state in SQLite.

The dashboard still receives the canonical 18-feature diagnostic view every 5
seconds. A new recording resets temporal and smoothing state; committed memory
is scoped by user and artifact version.

## Hardware wiring

| Component | ESP8266 NodeMCU connection | Purpose |
|---|---|---|
| MAX30105 | I²C SDA GPIO 4 (D2), SCL GPIO 5 (D1), 3.3 V | Heart rate |
| MLX90614 | Same I²C bus, SDA GPIO 4 (D2), SCL GPIO 5 (D1), 3.3 V | Temperature |
| GSR sensor | Analog output to A0, module-appropriate supply | Skin conductance |

MAX30105 normally uses address `0x57`; MLX90614 normally uses `0x5A`, so they can share one I²C bus. Confirm module voltage, pull-ups, and the NodeMCU A0 voltage divider before powering the device.

Detailed setup and packet rules are in [docs/hardware_setup.md](docs/hardware_setup.md) and [docs/hardware_serial_format.md](docs/hardware_serial_format.md).

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
python scripts/run_service.py
```

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

The checked-in input is `synthetic` so the project starts without hardware. For
the NodeMCU stream, set `input.source: serial` and verify the port
`/dev/cu.usbserial-A5069RR4`. Close Arduino/PlatformIO serial monitors before
starting the service because only one process can own the port.

## Rebuild data and models

The experimental GASI retraining path uses the cleaned 1 Hz WESAD + HHISS table:

```bash
.venv/bin/python scripts/build_selected_datasets.py
.venv/bin/python scripts/build_research_dataset_v2.py
.venv/bin/python scripts/train_gasi.py
.venv/bin/python scripts/audit_domain_shift.py
.venv/bin/python scripts/evaluate_gasi.py
```

The build step is only needed when regenerating the processed tables from raw
downloads. The current cleaned feature table is already ready for training.
Raw source files were removed from the project after the processed outputs were
validated; restore them from Trash or download them again before rebuilding.

`train_all_models.py` is retained for the six comparison baselines. The service
selects `data/models/personalized_extra_trees_wesad_v3.joblib`; GASI remains
available at `data/models/gasi_v1.pt` for research evaluation.

## Inputs and APIs

The service supports `synthetic`, `csv_replay`, `serial`, and newline-delimited JSON `tcp` sources. All normalize to:

```json
{
  "timestamp_ms": 125000,
  "bpm": 76,
  "avg_bpm": 74,
  "gsr": 108.4,
  "temp_c": 34.27,
  "source_label": null
}
```

See [docs/api.md](docs/api.md) for REST and WebSocket details.

## Verification

```bash
.venv/bin/pytest
cd frontend && npm test && npm run build
```

This is a research prototype, not a medical device. Its output is not a diagnosis.

# Hardware-only live monitor

To view your NodeMCU's live output separately from the main dashboard, first
close any other serial monitor (Arduino IDE / PlatformIO) that has the port
open, then run:

```bash
./scripts/run_hardware_monitor.sh
```

Open http://127.0.0.1:8765. The page reads
`/dev/cu.usbserial-A5069RR4` at 115200 baud, displays every raw serial line,
and updates cards for BPM, SpO2, object/ambient temperature, GSR, IR, and
finger detection.
