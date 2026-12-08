# Hardware Serial Format

The ESP8266 NodeMCU now acts as a thin acquisition device.  At 115200 baud it
sends newline-delimited raw records; the PC-side
[`Sensor_data_process.py`](../src/stress_detection/service/Sensor_data_process.py)
module performs calibration, filtering, BPM/SpO2 estimation, and one-second
aggregation.

## Raw records emitted by the firmware

```text
PPG,timestamp_ms,ir,red,sequence
GSR,timestamp_ms,adc_raw
TEMP,timestamp_ms,object_temp_c,ambient_temp_c
```

| Record | Rate | Fields | Meaning |
|---|---:|---|---|
| `PPG` | approximately 100 Hz | sensor-clock ms, infrared count, red count, monotonic sequence | Raw MAX30105 FIFO counts after the sensor's hardware averaging. The timestamp advances by the 100 Hz acquisition period, not by USB print time. No beat/finger/SpO2 logic is performed on the board. |
| `GSR` | 20 Hz | uptime ms, 10-bit ADC code | Raw Grove GSR analog value in `[0, 1023]`. No voltage, resistance, conductance, median, or quality calculation is performed on the board. |
| `TEMP` | 4 Hz | uptime ms, object °C, ambient °C | Direct MLX90614 readings. `NA` means the sensor returned a nonnumeric value. |

Startup and diagnostic lines begin with `STATUS,` and are ignored by the data
processor. The firmware emits a calibration reminder such as:

```text
STATUS,GSR_CALIBRATION_REQUIRED,DISCONNECT_ELECTRODES,100_SAMPLES
STATUS,READY,PPG_100HZ,GSR_20HZ,TEMP_4HZ
```

## PC-side one-second output

`SensorDataProcessor` returns the service's canonical `SensorSample` after a
full second of PPG data is available. It performs:

- a 100-sample no-contact GSR median calibration and Grove resistance-to-µS conversion;
- GSR median, validity, and quality aggregation;
- optical finger detection, beat detection, BPM and rolling average BPM. BPM
  uses the configured PPG acquisition clock and the optional sequence field;
  it does not infer a heart rate from serial-output timestamp spacing;
- quality-gated red/IR ratio-of-ratios SpO2 estimation; and
- application-level plausibility gates and light smoothing for temperature.

The PC processor applies these data-quality ranges (all temperatures are °C):

| Signal | Accepted range | Outside the range |
|---|---:|---|
| Body/skin object temperature | 22–42 °C | emitted as `null` |
| Ambient temperature | 10–45 °C | emitted as `null` |
| BPM | 40–200 bpm | emitted as `null` |
| SpO₂ | 70–100% | emitted as `null` |

These are not medical diagnosis or emergency thresholds. In particular, 130
bpm is not a universal maximum: exercise and acute stress can legitimately
produce higher values. The 40–200 bpm gate is used to reject sensor/algorithm
artifacts while preserving the training data domain.

The service then emits the processed sample to the existing FeatureStreamer,
inference engine, WebSocket dashboard, and session database. The public sample
schema remains compatible with older recordings:

```json
{
  "timestamp_ms": 0,
  "bpm": 76.0,
  "avg_bpm": 74.0,
  "gsr": 8.4231,
  "temp_c": 34.27,
  "gsr_raw": 268,
  "gsr_voltage": 0.864,
  "gsr_valid": true,
  "gsr_quality": 1.0,
  "sequence": 0,
  "spo2": 97.42,
  "spo2_valid": true,
  "spo2_quality": 0.82,
  "ir": 64532,
  "red": 52310,
  "finger_present": true
}
```

`gsr` is missing when calibration or the quality gate fails; raw ADC values are
still retained for audit. SpO2 is a wellness/research trend only, not a
clinical measurement, and is not an input to the current stress model because
WESAD and HHISS have no synchronized SpO2 labels.

The Grove board measures resistance through an analog output; it does not
directly output µS. The host processor applies the module's resistance equation
and takes the reciprocal to obtain conductance. See the [Grove GSR reference](https://files.seeedstudio.com/wiki/Grove-GSR_Sensor/res/Grove-GSR_Sensor_WiKi.pdf)
for the hardware calibration procedure.

The serial source still accepts legacy labelled lines and the previous
five-/ten-/sixteen-column processed CSV format so existing recordings remain
usable during the migration.
