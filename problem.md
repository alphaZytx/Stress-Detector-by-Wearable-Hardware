# Current Problems and Required Changes

This document records the problems found while reviewing:

- `correct_code.txt` (ESP sensor firmware)
- the current sensor-processing pipeline
- the cleaned WESAD + HHISS datasets
- the training and deployment configuration
- the recorded hardware output in `reports/sessions/`

The main conclusion is:

> The current priority should be fixing the hardware-to-training data contract. Model tuning should come after the live sensor values are processed in the same way as the training values.

No accuracy claim from the public datasets should be presented as physical-device accuracy until this contract is fixed and a labelled hardware study is completed.

## Status after the GSR correction

The Grove-style GSR module and ESP8266 NodeMCU path have now been corrected in
the working tree. The firmware:

- performs a five-second no-contact startup calibration;
- converts the Grove resistance output to conductance in µS instead of using
  the former arbitrary voltage multiplier;
- samples A0 at 20 Hz and emits one robust median aggregate per second;
- preserves `gsr_raw`, `gsr_voltage`, `gsr_valid`, `gsr_quality`, and `sequence`;
- emits `NA` for invalid GSR rather than silently sending zero or a clipped
  value.

The serial parser, feature streamer, session database/export, hardware monitor,
frontend types, and documentation now understand this packet. Windows with
less than 90% valid GSR samples are withheld from inference. The historical
issues below describe the pre-correction state and remain useful for interpreting
older recordings; a physical-device accuracy claim still requires new labelled
hardware data after this firmware is flashed.

## Status after the SpO2 correction

The MAX30105 red/infrared path now uses a one-second AC/DC ratio-of-ratios
estimate with contact, amplitude, ratio, range, and coverage checks. It emits
`spo2_pct`, `spo2_valid`, `spo2_quality`, `ir`, `red`, and `finger_present` in
the canonical packet. Invalid or unstable optical estimates become `NA`; they
are never clipped into a plausible-looking percentage. The service, session
database/export, hardware monitor, and React dashboard preserve these fields.

SpO2 remains an auxiliary live channel rather than a current stress-model
feature. WESAD and HHISS have no synchronized SpO2 labels, so adding it to the
existing artifact would create a train/serve mismatch. A new reference-oximeter
dataset and subject-held-out ablation are required before SpO2 can be promoted
into a versioned training schema. See `docs/spo2_pipeline.md` for that path.

## 1. Most important problem: hardware GSR does not match training GSR

The inspected hardware session produced GSR values approximately between `45.5` and `156.8`.

The cleaned WESAD + HHISS training sensor table contains GSR values approximately between `0` and `48.2`. In the inspected hardware session, about **99.9% of the GSR samples were outside the training-data range**.

This is the highest-risk problem because GSR is one of the three model inputs. The model is receiving a different sensor scale and possibly a different physical quantity than it saw during training.

The firmware currently converts the ADC value using:

```cpp
float gsrVoltage = sensorValue * (1.0 / 1023.0);
float gsr_MicroSiemens = gsrVoltage * 384.615;
```

This is not a universal GSR-to-microsiemens conversion. The correct conversion depends on the GSR circuit, resistor values, ADC resolution, ADC attenuation, reference voltage, board, and sensor calibration.

### Required changes

1. Preserve the raw ADC value as `gsr_raw`.
2. Confirm the board ADC resolution and attenuation.
3. Confirm the exact GSR module circuit and formula.
4. Calibrate the sensor with known resistors or a reference instrument.
5. Store a clearly defined calibrated value such as `gsr_uS`.
6. Use the same GSR unit and conversion during training and live inference.
7. Keep both raw and calibrated values in recordings for auditability.

Personalized calibration divides GSR features by a resting baseline, which can reduce a multiplicative scale difference. It does not automatically correct an additive offset, nonlinear sensor response, saturation, or incorrect ADC conversion. The raw Soft Voting fallback still expects the public-dataset feature distribution.

## 2. Board and wiring definitions are inconsistent

The firmware uses:

```cpp
Wire.begin(4, 5);
const int GSR = A0;
```

The project hardware documentation describes:

- I²C SDA: GPIO 21
- I²C SCL: GPIO 22
- GSR analog input: GPIO 34

These definitions may correspond to different boards. `Wire.begin(4, 5)` and `A0` are not equivalent to the documented ESP32 GPIO 21/22/34 wiring.

### Required changes

1. Confirm whether the board is ESP8266 NodeMCU or ESP32.
2. Confirm the real pin wiring.
3. Update the firmware, wiring document, and service instructions to use one board definition.
4. Confirm ADC resolution and voltage range for that exact board.
5. Verify that the GSR output never exceeds the board's safe ADC input range.

## 3. Live sampling does not match training aggregation

The WESAD preparation averages four EDA and temperature readings into one 1 Hz value. The hardware firmware instead reads GSR once during the main loop and prints a current value every 500 ms. The backend then keeps approximately one labelled line per second.

This means a live GSR value is effectively one instantaneous reading, while the training value is a one-second aggregate. The same mismatch affects temperature aggregation.

The current firmware also emits diagnostics every 500 ms:

```cpp
const unsigned long printInterval = 500;
```

### Required changes

Use one consistent 1 Hz aggregation pipeline:

1. Collect high-rate GSR samples for one second.
2. Compute a documented mean or median.
3. Collect temperature samples for one second.
4. Compute the same type of aggregate used by training.
5. Produce one model packet per second.
6. Reproduce exactly the same aggregation in any future hardware-training dataset.

Heart-rate processing should also be documented as a separate contract: WESAD derives per-second BPM from BVP peaks, while the firmware reports a rolling beat average. These are related, but not identical measurements.

## 4. Firmware output protocol and backend documentation disagree

The project documentation describes a CSV packet:

```text
timestamp,bpm,avg_bpm,gsr,temp_c
```

The firmware in `correct_code.txt` actually prints a labelled diagnostic line:

```text
BPM: ... | SPO2: ... | ObjTemp: ... | AmbTemp: ... | GSR: ... | IR: ...
```

The backend parser supports both formats, but the firmware-labelled format has no device timestamp and does not explicitly emit `avg_bpm`. The parser assigns `avg_bpm` equal to `bpm` for that format.

### Required canonical packet

Use one stable packet format, preferably newline-delimited JSON or strict CSV. For example:

```json
{
  "device_ts_ms": 123456,
  "sequence": 123,
  "bpm": 76,
  "avg_bpm": 74,
  "gsr_raw": 812,
  "gsr_uS": 4.2,
  "temp_c": 34.3,
  "spo2": 97,
  "finger_present": true
}
```

The backend should preserve the device timestamp and sequence number. It should detect missing packets instead of silently compressing time.

## 5. Timestamp and dropped-packet handling can distort windows

The serial adapter currently creates a fixed internal timestamp from the number of accepted packets. If a packet is lost, the missing second is not represented; the next packet simply receives the next sequential timestamp.

This can make a nominal 30-sample window span more than 30 real seconds while appearing to be a clean 30-second window.

### Required changes

- Preserve the firmware timestamp or add a reliable packet sequence.
- Detect gaps and record them.
- Reset or invalidate a feature window when a gap exceeds the allowed limit.
- Add a window quality field such as `missing_fraction`.
- Do not allow windows with excessive gaps to produce a confident stress prediction.

## 6. Invalid-value handling needs to be stricter

Some parser paths convert malformed or missing numeric values to `0`. A zero temperature or zero GSR can then enter the feature pipeline as if it were a real reading.

### Required changes

- Parse malformed values as `null`/`None`, not zero.
- Reject impossible temperature values.
- Reject negative or impossible GSR values.
- Keep `finger_present` as an explicit quality signal.
- Require a minimum valid fraction for every sensor, not only BPM.
- Return `uncertain` or suppress prediction when sensor quality is insufficient.

## 7. SpO₂ output is not validated and is not a model input

The current SpO₂ calculation uses instantaneous AC/DC values, smooths the result, and clamps it to `80–100`. That can generate plausible-looking values without proving physiological accuracy.

SpO₂ is deliberately not part of the current 18-feature stress model because the selected public datasets do not provide an equivalent SpO₂ channel.

### Required changes

Either:

1. Remove SpO₂ from the stress-decision interface and label it as an experimental display-only value; or
2. Implement a validated ratio-of-ratios algorithm using a rolling window, signal-quality checks, and a calibration/validation procedure.

Do not use the clamped SpO₂ value as evidence of stress-model quality.

## 8. The currently deployed model is not the combined 61-subject model

The cleaned combined dataset contains:

- 61 subjects
- 14,946 windows
- 7,244 baseline windows
- 7,702 stress windows

However, `config/service.yaml` currently serves:

```yaml
model_type: personalized_extra_trees
model_path: data/models/personalized_extra_trees_wesad_v3.joblib
```

That artifact was evaluated on WESAD only:

- 15 subjects
- 5,075 post-calibration windows
- nested leave-one-subject-out accuracy: 95.74%
- macro-F1: 0.954
- stress F1: 0.942
- ROC-AUC: 0.994

The 95.74% result is a valid WESAD personalized result, but it is not physical-device accuracy, combined WESAD + HHISS accuracy, clinical accuracy, or external validation.

The fallback Soft Voting artifact is also WESAD-only, with 5,360 windows. Therefore, the current service does not automatically use a 61-subject combined-data model.

## 9. WESAD and HHISS still have strong domain shift

The current domain audit reports that the dataset source can be predicted with approximately:

- 99.3% accuracy
- 99.9% ROC-AUC

This means WESAD and HHISS retain strong source/device signatures even after the current normalization work. A model can therefore learn dataset-specific patterns instead of general stress physiology.

### Required evaluation

Report results separately for:

1. WESAD subject-held-out evaluation
2. HHISS subject-held-out evaluation
3. Hardware subject-held-out evaluation
4. Leave-one-dataset-out evaluation
5. Cross-device evaluation

Do not rely only on one mixed-dataset accuracy value.

## 10. Current service configuration can run synthetic data

The checked-in service configuration currently contains:

```yaml
input:
  source: synthetic
```

Therefore, starting the service with this configuration does not necessarily use the physical sensor. To use the device, the source must be changed to `serial` and the correct port must be configured.

The configuration comment says the dashboard consumes the physical stream by default, but the actual value is `synthetic`. This should be made unambiguous.

## 11. Hardware output cannot currently prove accuracy

The inspected hardware session contains approximately:

- 770 sensor rows
- 154 prediction rows
- one manual label (`hi`)
- no continuous ground-truth baseline/stress labels

This recording is useful for checking sensor behavior, but it cannot calculate model accuracy.

### Required recording fields

Every future session should save:

- raw ADC readings
- calibrated sensor values
- device timestamp
- packet sequence number
- sensor quality flags
- finger/contact state
- the 18-feature vector used for inference
- model name and artifact version
- calibration baseline values
- per-model probabilities
- raw ensemble probability
- smoothed probability
- user/event ground-truth labels

The session export currently stores samples and predictions, but the exact feature vector used for each prediction should also be retained for reproducible debugging.

## 12. Labeling problem for real hardware

Public datasets provide task labels, but a live hardware recording does not automatically contain a ground-truth stress label. The model's own prediction is not a label.

For a hardware validation study, collect explicit event markers:

1. Resting baseline period
2. Clearly timestamped stress task
3. Recovery period
4. Optional self-report or task marker
5. Multiple subjects and multiple sessions

The train/test split must remain subject-disjoint. Adjacent windows from the same person must not be randomly split between training and test sets.

## 13. What is already correct

The following parts of the project are structurally strong:

- 30-second rolling windows
- 5-second prediction stride
- 1 Hz sensor contract
- exactly 18 canonical model features
- shared offline/live feature ordering
- subject-grouped evaluation design
- namespaced subject IDs
- calibration windows excluded from personalized WESAD scoring
- SpO₂, IR, ambient temperature, and finger-presence kept outside the legacy model feature vector
- Soft Voting exposes separate base-model probabilities

These parts should be preserved while fixing the hardware data contract.

## 14. Recommended implementation order

### Priority 0: hardware and protocol

1. Confirm board and pin mapping.
2. Calibrate the GSR circuit.
3. Add raw ADC, calibrated GSR, timestamp, sequence, and quality fields.
4. Aggregate GSR and temperature to 1 Hz.
5. Emit one canonical packet per second.
6. Add backend gap detection and strict invalid-value handling.

### Priority 1: hardware dataset

Collect labelled hardware sessions from multiple subjects containing baseline, stress, and recovery. Keep the hardware dataset separate from WESAD and HHISS during evaluation.

### Priority 2: retraining

After sensor alignment:

- retrain SVM, Random Forest, XGBoost, and MLP;
- compare Soft Voting and Stacking;
- tune thresholds only inside training folds;
- include quality features or an abstention/`uncertain` state;
- preserve calibration as a separate, leakage-safe path.

### Priority 3: publication-quality evaluation

Report:

- accuracy
- balanced accuracy
- macro-F1
- stress-F1
- ROC-AUC
- AUPRC
- Brier score
- expected calibration error
- confusion matrix
- per-subject mean and standard deviation
- coverage and performance of any `uncertain`/abstention policy

## 15. Target end-to-end contract

The final pipeline should be:

```text
Sensors
  → calibrated raw packet
  → timestamp/sequence validation
  → one-second aggregation
  → quality and contact checks
  → 30-second window
  → exactly the same 18-feature extractor used in training
  → personalized model or clearly documented fallback
  → probability calibration and smoothing
  → baseline / stress / uncertain
```

The key acceptance test is not merely that the model runs. It is that a hardware window and a training window with equivalent physiological behavior produce comparable feature distributions.

## Source files and evidence

- Firmware: [`correct_code.txt`](correct_code.txt)
- Service configuration: [`config/service.yaml`](config/service.yaml)
- Serial parser: [`src/stress_detection/service/sources/serial_source.py`](src/stress_detection/service/sources/serial_source.py)
- Live feature streamer: [`src/stress_detection/service/features/streamer.py`](src/stress_detection/service/features/streamer.py)
- Canonical feature schema: [`src/stress_detection/service/features/schema.py`](src/stress_detection/service/features/schema.py)
- Dataset preparation: [`scripts/build_selected_datasets.py`](scripts/build_selected_datasets.py)
- Primary evaluation report: [`reports/primary_model_accuracy.json`](reports/primary_model_accuracy.json)
- Domain audit: [`reports/gasi/domain_audit.json`](reports/gasi/domain_audit.json)
- Example hardware session: [`reports/sessions/c5f9d444-e735-4c7c-a060-8c29d398cd9d.csv`](reports/sessions/c5f9d444-e735-4c7c-a060-8c29d398cd9d.csv)
