# Report Narrative — Wearable Sensor Design

The revised wearable uses MAX30105 heart rate and red/infrared optical sensing, a Grove-style analog GSR board, and MLX90614 temperature on an ESP8266 NodeMCU. The firmware performs acquisition only: it streams raw PPG, GSR ADC, and temperature records over USB. The PC-side sensor processor performs GSR calibration, BPM/SpO2 estimation, quality gates, and one-second aggregation before the FastAPI service forms 30-second windows every 5 seconds and extracts 18 features: seven heart-rate statistics, eight GSR statistics, and three temperature statistics. SpO2 is retained as an audited auxiliary channel rather than added to the stress model without synchronized labels.

Offline training and live inference share the same extractor and canonical feature order. Public WESAD training data is restricted to wrist BVP, EDA, and temperature so its input channels align with the deployed hardware. Raw ADC, calibrated GSR, packet quality, and sequence metadata are retained for hardware audit and cross-device validation.

The React dashboard exposes the model sensor gauges, SpO2 quality/value, heart-rate trend and variability proxy, model input vector, raw packet stream, stress probability, session history, calibration, and breathing guidance. Calibration stores resting means for the same three model signals.

The v4 base-model and ensemble artifacts were rebuilt against the 18-feature contract. Older artifacts are intentionally incompatible and rejected by schema guards.
