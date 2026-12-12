# Wearable Stress Detection

An end-to-end wearable sensing and machine-learning system that collects physiological signals from an **ESP8266 NodeMCU**, processes them on a host computer, and presents live stress-related insights in a React dashboard.

![Live wearable dashboard](docs/report/figures/live_dashboard.png)

> This project is intended for engineering, research, and wellness experimentation. It is not a medical device and must not be used for diagnosis or emergency decisions.

## What this project does

The wearable acquires raw signals from three sensors:

- **MAX30105** — optical pulse and red/infrared measurements
- **Grove-style GSR sensor** — galvanic skin response through the ESP8266 analog input
- **MLX90614** — object/skin and ambient temperature

The ESP8266 remains a lightweight acquisition device. The host computer performs calibration, filtering, signal-quality checks, heart-rate and SpO₂ estimation, feature extraction, model inference, session recording, and dashboard delivery.

```text
ESP8266 + sensors
        │ USB serial · 115200 baud
        ▼
PC-side sensor processor
        │ one-second samples
        ▼
30-second feature windows · 5-second stride
        ▼
Stress model + smoothing
        │ WebSocket
        ▼
React live dashboard in Chrome
```

## Dashboard capabilities

The web application includes:

- Live stress probability and stress-state indicator
- BPM, SpO₂, GSR, body/skin temperature, and ambient temperature
- Raw sensor stream and signal-quality information
- Heart-rate trend and variability visualizations
- Resting calibration workflow
- Session start/stop controls
- Session history and detailed session views
- CSV/JSON session export
- Breathing guidance view
- Model and feature explanation pages
- Demo replay without hardware

## Repository structure

```text
.
├── config/                 Runtime, model, serial, and windowing configuration
├── data/models/            Bundled inference artifacts
├── data/demo/              Canned session used by the demo walkthrough
├── docs/                   Hardware, serial protocol, API, and development notes
├── frontend/               React + Vite dashboard
├── scripts/                Training, evaluation, service, and chart utilities
├── src/stress_detection/   Python processing, inference, service, and storage code
├── tests/                  Pipeline, model, service, and hardware-source tests
├── Charts/                 Existing workbook chart outputs
├── report_project/         Report figures, source, and presentation build assets
└── correct_code.txt
                           ESP8266 acquisition firmware
```

## Hardware

### Bill of materials

| Component | Purpose |
| --- | --- |
| ESP8266 NodeMCU | Sensor acquisition and USB serial transport |
| MAX30105 | Optical pulse and red/infrared data |
| Grove-style GSR sensor | Skin-conductance measurement |
| MLX90614 | Object/skin and ambient temperature |
| USB cable | Power and serial connection to the host computer |

The typical wiring uses I²C for the MAX30105 and MLX90614, GSR on the NodeMCU `A0` input, and a common ground. Read the detailed [hardware setup guide](docs/hardware_setup.md) before powering the circuit.

The firmware is intentionally thin. It sends raw newline-delimited records:

```text
PPG,timestamp_ms,ir,red,sequence
GSR,timestamp_ms,adc_raw
TEMP,timestamp_ms,object_temp_c,ambient_temp_c
```

Upload [`correct_code.txt`](correct_code.txt) through the Arduino IDE after installing the required MAX30105 and MLX90614 libraries. The full protocol is documented in [docs/hardware_serial_format.md](docs/hardware_serial_format.md).

## Requirements

- Python **3.11**
- Node.js and npm
- A supported USB serial driver for the ESP8266 board, if required by the USB-to-serial chip
- macOS, Linux, or Windows

The Python dependencies include FastAPI, Uvicorn, PySerial, scikit-learn, XGBoost, PyTorch, pandas, and the model-serving utilities listed in [`pyproject.toml`](pyproject.toml).

## Quick start

### 1. Create the Python environment

From the repository root:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

On Windows, activate the environment with:

```powershell
.venv\Scripts\Activate.ps1
```

### 2. Install the dashboard dependencies

```bash
cd frontend
npx -y pnpm@9 install
cd ..
```

### 3. Configure the serial port

Edit [`config/service.yaml`](config/service.yaml):

```yaml
input:
  source: serial
  serial:
    port: /dev/cu.usbserial-XXXX
    baudrate: 115200
```

Find the connected device port with:

```bash
# macOS
ls /dev/cu.*

# Linux
ls /dev/ttyUSB* /dev/ttyACM*
```

On Windows, use the assigned `COM` port, for example `COM5`.

### 4. Start the project

From the repository root:

```bash
./scripts/run_local_demo.sh
```

This starts the FastAPI service and the React dashboard together. Open:

- Dashboard: <http://localhost:5173>
- Backend health check: <http://127.0.0.1:8010/health>

The script prints the dashboard URL and stops both services when you press `Ctrl+C`.

### 5. Connect and record

1. Connect the programmed ESP8266 to USB.
2. Confirm the serial port in `config/service.yaml`.
3. Start the project.
4. Create an account or sign in from the dashboard.
5. Open **Calibration** and complete the resting calibration procedure.
6. Open **Live**, start a session, and place your finger steadily on the MAX30105.
7. Attach the GSR electrodes after the initial no-contact calibration period.

The first stress estimate appears after the streaming pipeline has filled its 30-second feature window.

For the complete checklist, see [docs/hardware_first_run.md](docs/hardware_first_run.md).

## Running without hardware

The dashboard can replay a canned session for demonstrations. Open **Settings** and enable demo mode, or use the public explanation page:

```text
http://localhost:5173/explain
```

The backend also supports configurable `synthetic`, `csv_replay`, `serial`, and `tcp` input sources. Change `input.source` in [`config/service.yaml`](config/service.yaml) when testing a different source.

## Model and signal pipeline

The current serving configuration uses the personalized Extra Trees model with the bundled ensemble as a fallback:

```yaml
inference:
  model_type: personalized_extra_trees
  model_path: data/models/personalized_extra_trees_wesad_v3.joblib
  fallback_model_path: data/models/ensemble_soft_wesad_hardware_v2.joblib
```

The deployed stress feature contract is based on:

- Heart-rate statistics
- GSR statistics and quality
- Temperature statistics

SpO₂ is displayed and stored as an auxiliary wellness/research signal. It is not currently used as a stress-model feature because the training datasets do not contain synchronized SpO₂ labels.

The streaming defaults are:

- 1 Hz processed sensor samples
- 30-second feature window
- 5-second prediction stride
- Exponential smoothing over recent predictions

Model selection and runtime values are configuration-driven. See [docs/development.md](docs/development.md), [docs/spo2_pipeline.md](docs/spo2_pipeline.md), and [docs/known_limitations.md](docs/known_limitations.md).

## Useful commands

Run the backend alone:

```bash
.venv/bin/python scripts/run_service.py
```

Run the standalone serial monitor:

```bash
./scripts/run_hardware_monitor.sh
```

Build the frontend for production:

```bash
cd frontend
npm run build
```

Run the test suite:

```bash
.venv/bin/python -m pytest
```

## Troubleshooting

### No serial data

- Confirm the ESP8266 is connected and powered.
- Check the port name in `config/service.yaml`.
- Close Arduino Serial Monitor or any other program using the port.
- Confirm the baud rate is `115200`.
- Check that the firmware prints `STATUS,READY` and the expected `PPG`, `GSR`, and `TEMP` records.

### No stress prediction

- Wait for the 30-second feature window to fill.
- Keep at least 90% of GSR samples valid in the window.
- Keep the finger still over the MAX30105.
- Complete resting calibration before using the personalized model.
- Check the backend terminal for serial or model-loading errors.

### Dashboard cannot reach the backend

The frontend defaults to `http://127.0.0.1:8010`. If the backend uses another address, set `VITE_API_BASE` and `VITE_WS_BASE` before starting Vite.

## Limitations and responsible use

- This is a prototype and research system, not a certified medical device.
- Stress predictions are model estimates based on training protocols and may not generalize to every person or situation.
- SpO₂ and temperature readings are quality-gated wellness signals, not clinical measurements.
- Sensor placement, motion, skin contact, ambient conditions, and USB/serial reliability affect results.
- The host computer currently performs the computationally intensive processing; the NodeMCU does not run the machine-learning model.

## License

This project is released under the [MIT License](LICENSE).
