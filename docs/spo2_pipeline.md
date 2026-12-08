# SpO2 pipeline and training policy

## What the firmware now measures

The firmware only drains the MAX30105 red and infrared FIFO and emits raw
`PPG,timestamp_ms,ir,red,sequence` records at approximately 100 Hz. The PC-side
`SensorDataProcessor` performs the signal processing. Each one-second output
uses a rolling four-second window, cardiac-band RMS AC amplitude divided by the
corresponding DC level, then computes the ratio-of-ratios estimate. A brief
quality dip can carry the last quality-gated estimate for up to three seconds;
the quality score is lowered during that hold. A packet is valid only when:

- a finger is present for most of the packet;
- enough samples have usable pulsatile amplitude;
- the infrared and red signals have positive perfusion;
- the ratio is stable; and
- the estimate lies in 70–100%.

Failed checks produce `spo2=NA`, `spo2_valid=false`, and a quality score after
the short hold expires. The PC processor never clips a bad estimate to 80, 90,
or 100. Raw `ir` and `red` counts are retained so optical problems can be
diagnosed.

## Temperature calibration

The MLX90614 `object_temp_c` value is retained as `temp_c` for the existing
skin-temperature model feature. The live sample also exposes `body_temp_c`, a
bounded 30--45 °C display estimate using a default +5 °C skin-to-thermometer
offset. Set `STRESS_BODY_TEMP_OFFSET_C` before starting the service after
comparing a stable reading with a reference thermometer. This estimate is not a
clinical core-temperature measurement and is not fed into the existing model.

## What the service does

The serial, TCP, CSV replay, WebSocket, SQLite session, JSON export, CSV export,
hardware monitor, and React dashboard paths all preserve:

```text
spo2, spo2_valid, spo2_quality, ir, red, finger_present
```

`valid_spo2()` rejects non-finite values and percentages outside 70–100. A
transport gap invalidates the affected packet rather than silently treating it
as continuous data. Legacy processed serial packets remain accepted while
recordings migrate to the raw protocol.

## Why SpO2 is not in the current stress model

The checked-in WESAD and HHISS training tables contain heart rate, GSR/EDA, and
temperature, but no synchronized MAX30105 SpO2 channel or pulse-oximeter ground
truth. Adding live SpO2 to the existing 18-feature model would therefore create
a train/serve mismatch and encourage the model to learn an unvalidated signal.
The current classifier remains the canonical HR + GSR + temperature model;
SpO2 is an auditable live health channel.

## Safe future SpO2 training path

To evaluate SpO2 as a model feature, collect a new dataset with the same
one-second packets and a reference pulse oximeter recorded at the same time.
Keep subject IDs grouped, discard packets with `spo2_valid=0` or low quality,
and add SpO2 features only in a new versioned schema (for example
`spo2_mean`, `spo2_std`, `spo2_slope`, and a valid fraction). Retrain and
evaluate that model with subject-held-out splits; do not append the new columns
to the existing artifact or report its accuracy as an improvement without a
paired ablation against the 18-feature baseline.

The MAX30105 breakout is not a certified medical oximeter. These readings are
for wellness trends, sensor-quality monitoring, and research—not diagnosis or
clinical decisions.
