# API and Wire Contracts

## Normalized sample

```json
{
  "timestamp_ms": 125000,
  "bpm": 76,
  "avg_bpm": 74,
  "gsr": 8.4231,
  "gsr_raw": 268,
  "gsr_voltage": 0.864,
  "gsr_valid": true,
  "gsr_quality": 1.0,
  "sequence": 125,
  "spo2": 97.42,
  "spo2_valid": true,
  "spo2_quality": 0.82,
  "ir": 64532,
  "red": 52310,
  "finger_present": true,
  "temp_c": 34.27,
  "source_label": null
}
```

`spo2` is a quality-gated MAX30105 ratio-of-ratios estimate. It is retained for
display, session export, and future sensor-specific training, but is not part
of the current stress feature vector because the training datasets have no
synchronized SpO2 labels. Invalid optical estimates are represented as
`spo2: null`, never as a clipped percentage.

## WebSocket messages

```json
{ "type": "sample", "data": {} }
{ "type": "features", "data": {}, "timestamp_ms": 125000 }
{ "type": "prediction", "data": {} }
```

The feature payload has 18 ordered values:

1. `hr_mean`
2. `hr_std`
3. `hr_min`
4. `hr_max`
5. `hr_range`
6. `hr_slope`
7. `hr_pnn_proxy`
8. `gsr_mean`
9. `gsr_std`
10. `gsr_min`
11. `gsr_max`
12. `gsr_range`
13. `gsr_slope`
14. `gsr_auc`
15. `gsr_peaks`
16. `temp_mean`
17. `temp_std`
18. `temp_slope`

The canonical list is `service/features/schema.py`. For GASI this feature
vector is a dashboard diagnostic view; the temporal model separately consumes
hidden 5-second dynamics, quality values, and modality masks.

Prediction payloads keep the original raw/smoothed probability fields and add
the following optional GASI fields without breaking legacy clients:

```json
{
  "decision": "baseline | stress | uncertain",
  "abstained": false,
  "uncertainty": 0.18,
  "quality": {"hr": 0.95, "gsr": 0.90, "temp": 1.0, "overall": 0.90},
  "global_probability": 0.22,
  "personal_probability": 0.17,
  "disagreement": 0.05,
  "adaptation_state": "candidate_validating"
}
```

An `uncertain` decision is not a third physiological class. It means the guard
rejected the binary result because quality, model uncertainty, or
global/personal disagreement was unsafe.

REST routes provide authentication, session start/stop/list/export/delete, calibration read/write/clear, service status, and the public canned demo. Protected routes require the bearer token returned by login or registration.
