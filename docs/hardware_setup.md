# Wearable Hardware Setup

This project hardware is an **ESP8266 NodeMCU**, not an ESP32. The pin names
and ADC limits below therefore follow the NodeMCU board actually in use.

## Bill of materials

| Component | Role |
|---|---|
| ESP8266 NodeMCU | Sampling and USB serial transport |
| MAX30105 | Optical heart-rate sensing |
| MAX30105 red/IR | Raw optical samples; SpO2 is computed on the PC (display/storage only) |
| Grove-style GSR sensor | Raw analog skin-resistance samples; conductance is computed on the PC |
| MLX90614 | Temperature sensing |

## Suggested ESP8266 NodeMCU wiring

| Module pin | ESP8266 NodeMCU pin |
|---|---|
| MAX30105 SDA | GPIO 4 (D2) |
| MAX30105 SCL | GPIO 5 (D1) |
| MLX90614 SDA | GPIO 4 (D2) |
| MLX90614 SCL | GPIO 5 (D1) |
| GSR analog output | A0 |
| All grounds | Common GND |

MAX30105 (`0x57`) and MLX90614 (`0x5A`) normally have different addresses and can share the I²C bus. Use 3.3 V-compatible breakout boards. The bare ESP8266 ADC is limited to 0–1 V; many NodeMCU boards add an A0 divider, so verify the specific board before applying the GSR output.

## Firmware output

The firmware only acquires the sensors. It samples the GSR ADC at 20 Hz, drains
the MAX30105 FIFO at approximately 100 Hz, reads temperature at 4 Hz, and
emits raw timestamped records:

```text
PPG,timestamp_ms,ir,red,sequence
GSR,timestamp_ms,adc_raw
TEMP,timestamp_ms,object_temp_c,ambient_temp_c
```

[`Sensor_data_process.py`](../src/stress_detection/service/Sensor_data_process.py)
on the PC performs GSR calibration/conversion, BPM and SpO2 estimation,
quality gates, temperature smoothing, and one-second aggregation before the
existing feature and model pipeline receives the data.

Configure the application in `config/service.yaml`:

```yaml
input:
  source: serial
  serial:
    port: /dev/tty.usbserial-0001
    baudrate: 115200
```

Confirm the exact device port, start the service, and use the dashboard raw-sensor monitor to verify all three readings. See `hardware_first_run.md` for the checklist.
