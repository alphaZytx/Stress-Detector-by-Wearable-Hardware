# Hardware implementation

## 1. Purpose of the hardware

The hardware was built as a small wearable sensing prototype for collecting three physiological signals:

1. Optical pulse information from a MAX30105 sensor.
2. Galvanic skin response, or GSR, from an analog skin-conductance sensor.
3. Object or skin temperature from an MLX90614 infrared temperature sensor.

An ESP8266 NodeMCU acts as the controller. It reads the sensors, keeps the acquisition timing, and sends timestamped raw packets to a host computer through USB serial. The host computer performs the heavier processing, creates the model features, runs the stress classifier, and displays the result in the dashboard.

The hardware is therefore responsible for reliable sensing and packet transport. It does not run the complete machine-learning pipeline on the wearable board. This division keeps the wearable circuit small and allows the signal-processing and model code to be updated on the computer without rebuilding the physical prototype.

## 2. Prototype image and physical construction

The main prototype photograph shows a custom green carrier board held in the hand. The visible assembly contains:

- A MAX30105 optical sensing module near the top of the board.
- An ESP8266 NodeMCU board mounted in the central area.
- A rechargeable battery mounted near the bottom.
- Header pins, soldered connections, and board tracks used to connect the modules.
- A compact, hand-built PCB arrangement rather than a finished commercial enclosure.

![Back of the assembled wearable prototype](<report_project/figures/hardware/wearable_prototype_back.png>)

The photograph documents the physical prototype and its component placement. It does not show every sensor clearly on the same side of the board. In particular, the GSR electrodes and the MLX90614 temperature module are documented separately and are connected to the carrier board through their signal and power wiring. Therefore, the safest description is that the project hardware consists of the photographed carrier-board assembly plus the connected external sensing modules.

The photograph also shows why the device should be described as an engineering prototype. The battery and modules are exposed, the circuit is not enclosed in a medical-grade housing, and the sensor placement depends on how the user holds or wears the device. The prototype demonstrates the complete sensing path, but it is not a certified medical instrument.

## 3. Hardware components and their functions

| Component | Function in the project | Output or interface |
|---|---|---|
| ESP8266 NodeMCU | Main microcontroller, sensor coordinator, timing source, and packet transmitter | USB serial to host computer |
| MAX30105 | Optical PPG sensor for infrared and red measurements; supports heart-rate processing and SpO2 monitoring | I2C |
| Analog GSR sensor | Measures changes related to skin conductance through two contact electrodes | Analog output to A0 |
| MLX90614 | Non-contact object or skin-temperature and ambient-temperature sensor | I2C |
| Carrier board | Holds the controller, sensor module, connectors, wiring points, and battery arrangement | Soldered board connections |
| Rechargeable battery | Supplies portable power to the assembled prototype | Battery and power wiring |
| USB connection | Supplies a host communication path and startup diagnostics | Serial at 115200 baud |

The project uses the MAX30105 in the hardware prototype. Some workbook charts use MAX30102 as a comparison channel name. That chart label should not be interpreted as proof that the physical prototype contains a different optical sensor; the report's hardware section identifies the prototype optical module as MAX30105.

## 4. Overall hardware architecture

The hardware-to-dashboard path is:

```text
MAX30105 optical sensor  ─┐
                          ├─ I2C / analog signals ─> ESP8266 NodeMCU
MLX90614 temperature    ──┘                              │
                                                         │ USB serial
Analog GSR electrodes ───────────────> ESP8266 A0 ───────┘
                                                         │
                                                         v
                                             Host computer acquisition service
                                                         │
                                             Validated one-second samples
                                                         │
                                             30-second feature window
                                                         │
                                             Stress probability and dashboard
```

The optical and temperature modules use the I2C bus. The GSR board is different because it produces an analog output that must be read through the ESP8266 analog input. The ESP8266 collects all three sources into one serial data stream so that the host can reconstruct the timing and combine the channels.

## 5. Process followed to build the hardware

### Step 1: Define the sensing requirement

The first hardware decision was to measure different physiological properties instead of depending on a single sensor. The selected signals provide complementary information:

- PPG provides an optical pulse waveform from which BPM can be estimated.
- GSR provides a skin-conductance signal that can change with arousal and contact conditions.
- Temperature provides an additional physiological and environmental context signal.

This combination also matches the model design. The final classifier uses heart-rate, GSR, and temperature features, while raw optical intensity, SpO2, contact, and quality information remain available for display and checking.

### Step 2: Select the controller

The ESP8266 NodeMCU was selected as the central controller because it provides:

- Digital I2C lines for the MAX30105 and MLX90614.
- An analog input for the GSR signal.
- Sufficient processing for sensor acquisition and packet formatting.
- USB serial communication with the host computer.
- A compact board suitable for a small prototype.

The controller does not need to store the complete training dataset or run all model experiments. Its main task is to acquire the signals consistently and transmit them in a format the host can validate.

![ESP8266 NodeMCU board](<report_project/figures/hardware/esp8266_board.png>)

The board image shows the ESP8266 module, the Wi-Fi antenna area, pin headers, USB connector, and reset controls. In the prototype photograph, this controller is mounted on the central part of the custom carrier board.

### Step 3: Select and prepare the optical module

The MAX30105 is used for photoplethysmography. Its red and infrared optical channels are directed toward the finger. Changes in the returned light are used by the host processing pipeline to estimate pulse peaks and BPM. The same raw optical source can also support SpO2 as an auxiliary channel when the signal quality is adequate.

![MAX30105 optical module](<report_project/figures/hardware/max30105_module.png>)

The optical module is mounted near the top of the carrier board, as shown in the prototype image. The sensor opening must remain accessible to the finger. During operation, the finger must be placed steadily over the optical area so that contact and pulse quality checks can pass.

### Step 4: Add the GSR sensor and electrodes

The GSR module measures an analog response through two contact electrodes. The electrodes are placed against the user's fingers or skin, and the module produces an analog output related to skin conductance.

![GSR sensor and finger electrodes](<report_project/figures/hardware/gsr_sensor.png>)

The GSR signal is connected to the ESP8266 analog input A0. Because skin contact differs between people and can change with pressure, the project performs a short no-contact calibration before normal use. The host then converts the raw ADC signal into a usable conductance representation and applies validity checks.

The GSR channel requires special care during assembly and testing:

- The electrodes must be connected to the correct module terminals.
- The sensor output must remain within the ESP8266 analog input range.
- The selected NodeMCU board's A0 range must be confirmed before use.
- The sensor must be calibrated with the electrodes disconnected as required by the project procedure.
- Saturated, near-zero, or mostly missing values must remain invalid rather than being replaced with artificial readings.

### Step 5: Add the MLX90614 temperature module

The MLX90614 is an infrared temperature sensor. It measures an object or skin-facing temperature and also reports ambient temperature. Its non-contact arrangement is useful because the sensor can face the skin without requiring a separate wired probe.

![MLX90614 temperature module](<report_project/figures/hardware/mlx90614_module.png>)

The MLX90614 uses the same I2C bus as the MAX30105. The host keeps object or skin temperature and ambient temperature as separate fields. Invalid temperature values are recorded as missing rather than leaving an old value in the current sample.

### Step 6: Prepare the carrier-board layout

The components were arranged on a compact green carrier board. The visible layout places the optical module near the upper sensing area, the ESP8266 near the centre, and the battery near the lower section. Header positions and solder points provide connection points for the sensor and power wiring.

The carrier-board arrangement performs several practical functions:

- It keeps the controller and main optical sensor physically together.
- It reduces loose jumper wiring compared with a breadboard-only prototype.
- It provides a repeatable location for the battery and module connections.
- It makes the prototype easier to hold and photograph.
- It provides an intermediate step toward a more compact wearable enclosure.

The board should be treated as a prototype carrier, not as proof that the final mechanical design has been solved. The report still identifies sensor placement, contact, motion, temperature, and USB behaviour as sources of possible variation.

### Step 7: Mount and solder the modules

The modules are placed on the carrier board and secured through headers or soldered connection points. The photograph shows the ESP8266 and optical module mounted on the board, along with the battery wiring and other board connections.

A practical assembly sequence is:

1. Place the ESP8266 so that the USB connector remains accessible.
2. Place the MAX30105 so that the optical opening can reach the finger.
3. Provide header or connector positions for the MLX90614 and GSR sensor.
4. Solder the module pins and inspect for bridges or loose joints.
5. Route the battery wires away from sensor openings and moving contact areas.
6. Check continuity and power polarity before connecting the battery.

The exact battery charger, protection circuit, and enclosure details are not fully documented in the available report. They should therefore be verified on the physical prototype before making a safety or production claim.

### Step 8: Connect power and common reference

The sensors and ESP8266 need compatible supply and logic levels. The report documents 3.3 V operation for the MAX30105 and MLX90614 connections. The sensor modules and controller also need a common electrical reference for their signals to be interpreted correctly.

Before powering the completed assembly, the following checks are important:

- Battery polarity is correct.
- The supply voltage is appropriate for each module.
- The I2C power and ground lines are not shorted.
- The GSR analog output is not driven beyond the A0 input range.
- The battery wires cannot touch exposed signal pads.
- The USB connection and battery supply do not create an unintended power conflict.

These are standard hardware checks inferred from the documented wiring. The project report records the signal connections and first-run procedure, but it does not provide a complete electrical safety certification.

## 6. Electrical connections used by the project

### MAX30105 and MLX90614 I2C bus

The wiring table documents the following arrangement:

| Device | Connection | Purpose |
|---|---|---|
| MAX30105 | SDA to GPIO 4 or D2, SCL to GPIO 5 or D1, 3.3 V supply | Optical PPG, IR and red counts, heart-rate support, and auxiliary SpO2 |
| MLX90614 | Same I2C SDA and SCL lines, 3.3 V supply | Object or skin temperature and ambient temperature |

Both I2C devices share the data and clock lines but have different device addresses. In a finished build, the bus should be checked for correct pull-ups, stable power, and successful device detection. The exact pull-up arrangement is not specified in the report, so it should not be invented in the documentation.

### GSR analog connection

The GSR module's analog output is connected to A0. The ESP8266 reads the ADC value and sends the raw value to the host. The host performs calibration, conversion, validity checking, and quality assessment.

The report identifies the raw GSR range as a 10-bit ADC value from 0 to 1023. This raw range is not itself a physiological unit. It must be interpreted using the sensor calibration and the module's electrical arrangement.

### USB serial connection

The ESP8266 sends the acquired packets to the host computer through USB serial at 115200 baud. The serial link is used for:

- Transporting PPG packets.
- Transporting GSR packets.
- Transporting temperature packets.
- Startup diagnostics.
- Checking that the physical board is emitting data.

The host should use packet timestamps rather than the time at which a USB line is printed. This preserves acquisition timing when serial output is delayed or irregular.

## 7. Firmware process used with the hardware

The firmware is the bridge between the physical circuit and the host software. Its process is:

1. Initialize the ESP8266 and sensor interfaces.
2. Start the I2C devices and analog GSR input.
3. Read optical samples from the MAX30105.
4. Read the analog GSR signal from A0.
5. Read object and ambient temperature from the MLX90614.
6. Attach acquisition timestamps and sequence information.
7. Format the readings as clear packet lines.
8. Send the lines over USB serial.

The documented packet formats are:

```text
PPG,timestamp_ms,ir,red,sequence
GSR,timestamp_ms,adc_raw
TEMP,timestamp_ms,object_temp_c,ambient_temp_c
```

The approximate acquisition rates are:

- PPG: about 100 Hz.
- GSR: about 20 Hz.
- Temperature: about 4 Hz.

The rates are higher than the final one-second model sample rate because the host needs enough raw information to regularize, validate, and summarize the signals.

## 8. Host-side conversion of hardware data

The hardware does not directly output the final stress label. The host computer converts the raw stream in several stages.

### Packet parsing

The host separates PPG, GSR, and temperature lines, checks their fields, and preserves their timestamps. Malformed lines or missing fields do not become valid model rows.

### Clock regularization

The host uses the acquisition clock to align data from sensors with different rates. It then creates one canonical sample per second containing:

- Timestamp.
- BPM.
- GSR conductance.
- Temperature.
- Optional SpO2.
- Contact and quality flags.
- Sequence and source fields.

### Signal quality checks

The host checks optical contact, plausible BPM, GSR calibration, expected sample counts, temperature validity, and missingness. For BPM, the project accepts values from 40 to 200. Invalid values become missing rather than being clipped.

### Model window

After 30 seconds of valid recent data, the host extracts the 18 features. A new prediction is produced every five seconds. This means that the physical hardware provides a continuous stream, while the model consumes controlled windows.

## 9. Calibration and first hardware run

### GSR calibration

The first-run procedure asks for a short GSR calibration with the electrodes disconnected. This provides a reference for interpreting the raw analog signal. The host then converts valid readings into conductance and rejects readings that are near zero, saturated, or mostly missing.

### Resting calibration

The default personalized model requires approximately 120 seconds of resting data. During this period, the user remains still and the system collects valid heart-rate, GSR, and temperature values. The resulting means and variation become the person's reference baseline.

Later windows are represented relative to this rest condition. The calibration windows themselves are not included in the reported accuracy calculation.

### Optical placement

The finger must be placed steadily over the MAX30105 optical opening. The software checks whether the optical signal is plausible and whether contact is adequate. A loose finger, movement, or poor placement can create a failure even when the module is electrically connected.

### Recommended first-run sequence

1. Inspect the board and confirm that no wire is loose or shorted.
2. Connect the USB cable without immediately relying on a prediction.
3. Confirm that the ESP8266 is detected by the host.
4. Confirm that PPG, GSR, and temperature packets are visible.
5. Check that packet timestamps advance normally.
6. Calibrate the GSR channel with the electrodes disconnected.
7. Place the finger steadily on the optical sensor.
8. Wait for the 30-second buffer to fill.
9. Complete the 120-second resting calibration.
10. Confirm that the dashboard shows signal quality and calibration state.
11. Start recording only after the processed samples and model window are valid.

## 10. Hardware verification performed by the project

The project verifies the hardware through a layered process rather than one single test.

### Physical inspection

The component photographs and prototype image document the controller, sensors, battery arrangement, board placement, and exposed connections.

### Packet verification

The host checks that the ESP8266 emits the expected PPG, GSR, and temperature packet types. It also checks fields, timestamps, and approximate data rates.

### Processed-sample verification

The host converts raw packets into one-second records and keeps quality, contact, sequence, and source information visible. This allows the project to identify whether a problem occurred before or after aggregation.

### Sensor and chart verification

The demonstration recordings are used to compare BPM, SpO2, temperature, and GSR charts. These recordings show that the files can be parsed, aligned, and plotted. They do not contain synchronized stress labels, so they are not used to train the model or claim stress-classification accuracy.

### Dashboard verification

The dashboard shows calibration, baseline, stress alert, probability, sensor context, quality, and session history. A session can be inspected when a live result appears incorrect.

### Failure-mode verification

The runtime distinguishes a connected port with no bytes, a port owned by another process, malformed packets, poor optical contact, invalid GSR calibration, an incomplete model window, and display delay caused by smoothing. This is important because a USB connection alone does not prove that valid sensor data are reaching the model.

## 11. What is visible and what is inferred from the prototype image

### Clearly visible

The prototype image clearly shows:

- A green carrier board.
- An ESP8266 board mounted on the carrier.
- An optical sensor module mounted near the upper part of the board.
- A rechargeable battery at the lower part of the board.
- Soldered points, header rows, and board-level wiring.

### Documented by the project but not clearly visible in the same view

The report and separate component images document:

- The external GSR electrode assembly.
- The GSR analog connection to A0.
- The MLX90614 temperature module.
- The shared I2C connection between the optical and temperature sensors.
- The USB serial connection to the host.

The documentation should not claim that the GSR electrodes and MLX90614 are visibly mounted on the photographed side when the image does not show them clearly. It is more accurate to say that they are part of the complete hardware system and are connected through the documented interface.

### Details that should be verified before production

The available image and report do not fully specify:

- Battery capacity and charging circuit.
- Protection circuitry.
- Exact PCB schematic and trace dimensions.
- Enclosure material and wearable strap design.
- Waterproofing or insulation.
- Long-term battery behaviour.
- Certified electrical or medical safety testing.

These details should be measured or documented separately rather than assumed from the photograph.

## 12. Final hardware implementation summary

The hardware implementation process can be summarized as follows:

1. Select complementary physiological signals for pulse, skin conductance, and temperature.
2. Select the ESP8266 as a compact controller and serial packet transmitter.
3. Mount the ESP8266 and MAX30105 on a custom green carrier board.
4. Provide connections for the MLX90614 I2C temperature sensor and analog GSR module.
5. Mount and wire the battery for portable operation.
6. Connect the MAX30105 and MLX90614 to the shared I2C bus.
7. Connect the GSR output to the ESP8266 A0 analog input.
8. Program the ESP8266 to read the sensors and emit timestamped packets.
9. Send the packet stream to the host at 115200 baud.
10. Parse and quality-check the data on the host.
11. Calibrate GSR and collect a 120-second resting reference.
12. Produce one-second samples, 30-second feature windows, and predictions every five seconds.
13. Verify the hardware through packet checks, processed samples, charts, dashboard states, and recorded failure modes.

The result is a functional research prototype that connects physical sensing to a live stress-detection application. Its strongest implementation achievement is the complete hardware-to-dashboard path. Its main remaining hardware requirement is a larger, synchronized, labelled study using the actual prototype under controlled placement, contact, packet-loss, and motion conditions.
