# Developer Guide

How to extend and maintain the project. Use Python 3.11+, type hints on public
functions, `logging` rather than `print` in library code, and run tests from the
repository root. PyTorch is used only by the compact GASI temporal model and is
lazy-loaded by the service so legacy XGBoost/joblib processes do not load two
OpenMP runtimes on macOS.

## Add a new sensor to the pipeline

The sample schema and the feature set are the two contracts to update together.

## Run without hardware

For development, change `config/service.yaml` to `input.source: synthetic`. The source emits a
seeded, randomised baseline → stress → recovery cycle using the same sample
schema as the ESP8266 NodeMCU. Start the backend and frontend normally; predictions are
made by the configured model artifact, not by the generator. The current
default is Personalized Extra Trees after a complete calibration:

```bash
python3 scripts/run_service.py
cd frontend && pnpm dev
```

Tune `input.synthetic.speed` to change wall-clock speed, phase durations with
`baseline_s`, `stress_s`, and `recovery_s`, or `seed` to produce another
reproducible stream. Set `input.source: csv_replay` to use recorded data instead.

1. **Sample schema.** Add the field to `SensorSample`
   (`src/stress_detection/service/sources/base.py`) and populate it in each source
   that can emit it (`csv_replay.py`, `serial_source.py`, `tcp_source.py`).
2. **Buffer columns.** If a feature needs the new field, add it to
   `_BUFFER_COLUMNS` in `service/features/streamer.py` so it reaches
   `build_feature_table()`.
3. **Feature extraction.** Add the extractor in
   `src/stress_detection/features/extractors.py` and wire it into
   `features/pipeline.py:build_feature_table()`.
4. **Canonical order.** Append the new feature name to `FEATURE_COLUMNS`
   (`service/features/schema.py`). **This order is the model's input contract** -
   the `InferenceEngine` validates `n_features_in_` against it.
5. **Retrain** (the legacy model's `n_features_in_` changes), then update tests
   that assert the feature count (currently 18). If the new sensor is intended
   for GASI, also update tokenization, masks, the artifact schema, and its tests.

## Retrain the models with new data

1. Restore the raw WESAD and HHISS downloads if the processed tables need to be
   regenerated, then run:
   ```bash
   python3 scripts/build_selected_datasets.py
   ```
2. Build GASI tokens and train the experimental temporal model:
   ```bash
   python3 scripts/build_research_dataset_v2.py
   python3 scripts/train_gasi.py
   python3 scripts/audit_domain_shift.py
   python3 scripts/evaluate_gasi.py
   ```
   Use `scripts/train_all_models.py --version v1` separately when regenerating
   the six legacy paper baselines.
3. Review the subject-grouped evaluation and domain audit under `reports/gasi/`.
4. Point the service at the selected new artifact using `inference.model_path` in
   `config/service.yaml`.
5. If the demo asset's behaviour matters, regenerate it
   (`python3 scripts/build_demo_session.py`) and confirm
   `tests/test_service/test_demo.py` still passes.

## Add a new React route

1. Create the page under `frontend/src/routes/`.
2. Register it in the router (look for the protected-route block alongside `/live`,
   `/history`, etc.) behind `ProtectedRoute` + `AppShell`.
3. Server state via TanStack Query hooks (`src/hooks/useSessions.ts` pattern); REST
   calls via `src/api/*` (typed against `src/api/types.ts`); WS/live state via the
   Zustand `liveStore`.
4. Add a Vitest component test in `frontend/tests/` and, if it's a user flow, an
   e2e `.mjs` script.

## Test taxonomy

| Where | Kind | Run | Covers |
|-------|------|-----|--------|
| `tests/test_*.py` | pytest (unit) | `python3 -m pytest` | Phase 1 ML: loader, cleaner, windowing, extractors, pipeline, WESAD, SVM, reports |
| `tests/test_service/` | pytest (unit/integration) | `python3 -m pytest` | service: sources, streamer, inference, sessions, auth, ws routes, demo asset guard |
| `frontend/tests/*.test.tsx`, `*.test.ts` | Vitest (component/unit) | `cd frontend && pnpm test` | components (Live, ConnectionPill, StressAlert) + lib (calibration, breathing, liveStore) |
| `frontend/tests/e2e_*.mjs` | Playwright (e2e) | `node tests/e2e_<x>.mjs` (needs backend + vite up) | full flows: fullstack, history, calibration, breathing, settings, reconnect, demo, failure-modes |

Current counts: **backend 290** pytest, **frontend 50** Vitest. The e2e `.mjs`
scripts are run manually against a live stack (raise `csv_replay.speed` to 10 for
speed); `e2e_demo_alert.mjs` is **headed-only** (headless throttles the 1 Hz replay).
