# First Hardware Run

1. Check that MAX30105 and MLX90614 are detected on the shared I²C bus, normally at `0x57` and `0x5A`.
2. Confirm the board is an ESP8266 NodeMCU and verify the A0 input range for that exact board.
3. Power-cycle the device with both GSR electrodes disconnected. Leave them disconnected while the host collects the first 100 GSR samples for calibration.
4. Open a serial monitor at 115200 baud and verify raw records in this format:

   ```text
   PPG,timestamp_ms,ir,red,sequence
   GSR,timestamp_ms,adc_raw
   TEMP,timestamp_ms,object_temp_c,ambient_temp_c
   ```

5. Set `input.source: serial` and the correct port in `config/service.yaml`.
6. Start the backend and frontend. The PC processor will produce one processed sample per second after a full raw second is available.
7. Place a finger steadily over MAX30105 and wait for BPM and finger presence to become valid.
8. Keep the finger still for several seconds and confirm the PC-derived SpO2 value remains in 70–100% with a stable quality score. `NA` means the optical signal failed quality checks; it is not converted to zero.
9. Attach the GSR electrodes after calibration and confirm the processed GSR conductance becomes valid.
10. Aim/place MLX90614 consistently and verify body/skin object temperature is
    shown in 22–42 °C and ambient temperature in 10–45 °C. Values outside
    those application ranges are intentionally reported as unavailable.
11. The first stress prediction should appear after the 30-second buffer fills with at least 90% valid GSR samples. SpO2 is displayed and stored, but is not a classifier feature because the training datasets have no synchronized SpO2 labels.

Malformed or incomplete packets are skipped. If predictions never start, check that at least 70% of BPM readings in each window are valid.
