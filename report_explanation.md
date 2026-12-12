# Detailed report explanation

This document explains the main body of the Wearable Stress Detection Project report page by page. It covers printed report pages **1 to 19**, beginning with **1 Project overview and objectives** and ending with **16 Conclusion**. The PDF viewer shows these pages as pages 10 to 28 because the report contains an abstract, acknowledgement, lists, executive summary, and contents pages before the numbered technical report.

The report should be read as an engineering and research record. It describes a working sensing and software system, evaluates several machine-learning paths on public datasets, shows demonstration recordings, and clearly separates public-data results from physical-prototype evidence. The figures and tables are important because they show the data flow, hardware, evaluation protocol, sensor behaviour, and evidence limits.

## Page 1 - Project overview and objectives

### What this page introduces

This is the starting point of the technical report. It explains the problem, the intended use of the system, the contents of the project, and the main contribution. The page also begins Section 2, so it is both an introduction and the first step into the system architecture.

### Problem statement

Stress is not constant. It can change over time and can affect several physiological signals at once. The project therefore combines wearable sensors, signal processing, machine learning, and a live dashboard instead of depending on a single measurement.

The classification task is deliberately simple:

- `y = 0` represents baseline.
- `y = 1` represents stress.

The output is only an estimate of whether the current sensor pattern resembles a labelled baseline or stress pattern from the training protocol. It is not a diagnosis, a medical measurement, or a universal definition of a person's mental state.

### What the project contains

The report describes five connected layers:

1. Wearable sensing with PPG, GSR, and temperature sensors.
2. ESP8266 firmware that reads the sensors and sends timestamped packets.
3. Host-side processing that validates packets and creates one-second samples.
4. Feature extraction and model inference using rolling windows.
5. A FastAPI and React application that presents the state, probability, quality, and session information.

The important point is that the project is not only a trained classifier. It includes the physical data path, the runtime, the stored session information, the dashboard, evaluation scripts, charts, and supporting evidence.

### Design goals

The design aims to be real-time, understandable, reproducible, and usable with or without personal calibration. It also tries to preserve information about missing samples and sensor contact instead of silently converting bad acquisition into a normal physiological value.

### Contributions and research gap

The report contributes an end-to-end prototype, a shared 18-feature contract, a personalized calibration path, legacy model comparisons, an experimental temporal model, a dashboard workflow, and a collection of evaluation and chart artifacts.

The research gap is framed carefully. A high score can be misleading when windows from the same person appear in both training and testing, when sensor quality is hidden, or when a model learns dataset-specific signatures. The report therefore treats subject-safe evaluation, source-domain checks, calibration, and physical validation as part of the contribution.

### Main meaning of the page

The project is presented as a complete and inspectable engineering system, not only as a number reported by a machine-learning model. The rest of the report explains how each layer works and how much confidence can reasonably be placed in its results.

## Page 2 - System architecture and hardware components

### End-to-end data flow

The architecture follows this path:

1. The MAX30105 collects optical PPG information, including infrared and red readings.
2. The ESP8266 NodeMCU reads the sensors and sends packets over USB serial at 115200 baud.
3. The host computer parses the packets, uses acquisition time, applies quality checks, and regularizes the stream.
4. The host creates one-second canonical samples containing BPM, GSR, temperature, and optional quality fields.
5. A 30-second rolling window is updated every five seconds.
6. The feature extractor creates the fixed model input.
7. The calibrated model or fallback model produces a stress probability.
8. The service sends the result and sensor context to the React dashboard and session store.

This sequence explains why a final dashboard label is only the last step of a longer evidence chain. A problem in the serial stream, sensor contact, timestamping, or feature window can affect the result before the model is called.

### Separation of model and auxiliary channels

The main classifier uses heart rate, GSR, and temperature features. SpO2, raw optical intensity, contact information, source labels, and quality information remain visible for auditing and display, but they are not silently added to a model that was not trained on them. This separation helps prevent accidental changes to the model contract.

### Runtime timing

The report uses a one-second processed stream, a 30-second feature window, and a five-second prediction cadence. The windows overlap because a new prediction is produced before the previous 30-second history has completely disappeared. This gives a responsive display, but it also means that evaluation must keep all windows from a subject in the same split.

### Main system components table

The table on this page assigns roles to the main components:

- The firmware acquires and transmits sensor values.
- The acquisition layer parses packets and manages timing.
- The signal pipeline validates data and creates canonical samples.
- The feature pipeline produces the 18-column model input.
- The model layer returns labels and probabilities.
- The API connects the model to sessions and the dashboard.
- The database preserves recordings and diagnostic context.
- The dashboard presents the current state and history.

### Hardware introduction

The page then begins the hardware section. The prototype uses an ESP8266 NodeMCU, a MAX30105 optical module, a GSR sensor, an MLX90614 temperature sensor, and a USB connection to the host computer. These components form an engineering prototype and are not presented as a certified medical device.

### Main meaning of the page

The system is a pipeline with defined interfaces. Each stage has a separate responsibility, which makes it easier to identify whether a problem comes from acquisition, processing, modelling, or presentation.

## Page 3 - Hardware, wiring, and serial packet contract

### Hardware photographs

The photographs show the ESP8266 board, MAX30105 optical module, GSR board, MLX90614 module, prototype rear and battery arrangement, and assembled sensor board. These images document what was built and how the modules were arranged. They do not prove measurement accuracy or clinical suitability.

### Wiring and electrical assumptions

The wiring table records the main connections:

- MAX30105 uses the I2C bus, with SDA on GPIO 4 or D2 and SCL on GPIO 5 or D1, with a 3.3 V supply.
- MLX90614 uses the same I2C bus and measures object or skin temperature and ambient temperature.
- The GSR sensor sends its analog output to A0 and requires a board-appropriate supply.
- USB serial connects the ESP8266 to the host computer at 115200 baud.

The report specifically warns that the correct NodeMCU A0 voltage range must be checked for the selected board. This is a practical hardware detail because an incorrect analog assumption can invalidate GSR values even when the software appears to run.

### Serial packet contract

The packet table defines the raw information expected by the host:

- PPG packets are approximately 100 Hz and include sensor-clock milliseconds, IR count, red count, and a monotonic sequence.
- GSR packets are approximately 20 Hz and include uptime milliseconds and a 10-bit ADC value.
- Temperature packets are approximately 4 Hz and include uptime milliseconds, object temperature, and ambient temperature.

The host interprets PPG as raw FIFO observations, converts GSR through calibration and quality checks, and keeps invalid temperature values as missing rather than inventing a number.

### Why acquisition timestamps matter

USB printing may be irregular. If the host used the time at which a line was printed instead of the acquisition timestamp, serial delays could appear as changes in the physiological waveform. The report therefore gives priority to the sensor or firmware acquisition clock when reconstructing timing.

### Main meaning of the page

This page turns the hardware into a documented interface. Someone reviewing the project can see which modules are used, where they connect, what packets are expected, and why timing and missing-value handling affect the validity of later results.

## Page 4 - First-run procedure and software runtime

### First-run procedure

The report recommends the following order for a first run:

1. Check the sensor connections and power.
2. Confirm the selected A0 range for the GSR board.
3. Calibrate the GSR channel with the electrodes disconnected.
4. Confirm that raw packets are being emitted.
5. Place the finger steadily on the optical sensor.
6. Wait until the 30-second processing buffer is full.
7. Accept a prediction only when the quality checks pass.

This procedure shows that a connected board is not enough. The project needs valid raw packets, adequate contact, calibration, and a complete processing window before it should display a prediction.

### Service components

The FastAPI service connects the sensor stream, rolling feature buffer, model loader, session database, and dashboard API. WebSocket routes broadcast live state, while REST routes expose health, sessions, calibration, and demonstration controls. The React dashboard uses the same data contract for signals, quality, state, and probability.

### Runtime source modes

The source-mode table describes four ways to supply data:

- **Serial:** the actual ESP8266 stream. Only one process should own the serial device.
- **CSV replay:** a deterministic replay of saved sensor data for debugging and interface checks.
- **Synthetic:** a seeded baseline, stress, and recovery stream for repeatable tests without hardware.
- **TCP:** a network transport when acquisition runs in a separate process.

These modes allow the software to be tested even when physical hardware is unavailable, but replay and synthetic data cannot prove that the physical sensors work correctly.

### Calibration and inference states

The user first remains still for 120 seconds of resting baseline collection. After this, the personalized transform becomes available. If calibration is not completed, the bundled soft-voting fallback is used.

For the default path, the runtime:

1. Checks sample validity and waits for 30 seconds of recent data.
2. Extracts the 18 heart-rate, GSR, and temperature features.
3. Applies the personal baseline when available.
4. Produces and smooths a stress probability.
5. Sends the state, sensor values, quality, and session context to the dashboard.

The optional GASI path uses short temporal tokens, quality checks, uncertainty handling, and possible abstention instead of forcing every window into baseline or stress.

### Session storage

The session layer stores heart rate, GSR, temperature, probability, state, and quality fields. A new recording resets the smoothing and feature state. This context helps distinguish model behaviour from sensor-contact or acquisition problems.

### Main meaning of the page

The software is designed to operate in live, replay, synthetic, and network modes. The page also makes the start-up conditions explicit so that a prediction is not treated as valid merely because the application is open.

## Page 5 - Dashboard evidence and signal processing

### Dashboard screenshots

Figure 3 contains four dashboard states:

- A calibration welcome screen.
- A calibration capture screen.
- A baseline state.
- A stress alert with a breathing prompt.

These images show the intended interaction flow. They demonstrate that the dashboard can communicate state, probability, calibration, and alerts, but they are not evidence of a multi-participant hardware validation study.

### One-second canonical sample

The host maintains short signal buffers, GSR calibration state, recent valid temperatures, and an output clock. A raw line becomes part of a model row only after a complete second has passed the basic checks.

The canonical sample contains a timestamp, BPM, GSR, and temperature. It may also contain SpO2, quality, contact, sequence, and source fields. Keeping these fields together lets the dashboard display both accepted values and the reasons a reading may have been rejected.

### PPG and BPM

The processor checks optical contact, regularizes the PPG stream, detects plausible peaks, and converts peak spacing into BPM. A short history reduces isolated jumps. BPM values outside the accepted range of 40 to 200 are marked missing instead of being clipped into an apparently valid number.

### SpO2

SpO2 is estimated from recent red and infrared data. Short dropouts may be filled, but low-contact or long-invalid windows fail quality checks. SpO2 remains an auxiliary display and audit channel. It is not a stress-model feature and is not presented as a medical measurement.

### GSR and temperature

GSR is calibrated from a short no-contact sample and converted to conductance. Near-zero, saturated, or mostly missing readings remain unavailable. Temperature includes object or skin temperature and ambient temperature. A separate display estimate may apply a configured offset, but invalid readings clear the state instead of leaving stale values on screen.

### Main meaning of the page

This page explains how raw sensor values become safe, visible, one-second records. The key principle is that poor contact and missingness should be represented as acquisition problems, not silently transformed into physiological or stress values.

## Page 6 - Quality control and training data

### Contact loss and missingness

Validity flags, contact checks, expected sample counts, and plausibility limits control whether data moves forward. Missing values are not converted to zero. If contact is lost, feature and prediction state are cleared because a detached sensor is an acquisition failure, not evidence of low stress.

### Public datasets

The research pipeline combines WESAD and HHISS:

- WESAD contributes 15 subjects.
- HHISS contributes 46 subjects.
- The unified cleaned table contains 61 subjects.
- Both sources provide heart-rate, EDA or GSR, and temperature information, although their hardware and protocols differ.

Dataset prefixes keep subject identities separate. The adapters map baseline and stress labels into a common vocabulary, remove unlabeled gaps, and keep windows inside subject, task, and label segments.

### Dataset roles and sizes

The table on this page separates the data layers instead of treating every row as equivalent:

- Hardware-compatible WESAD: 27,577 rows and 5,360 windows for the legacy model comparison.
- Cleaned HHISS: 58,023 rows and 9,586 windows for cross-source scale and domain analysis.
- Unified cleaned table: 85,600 rows and 14,946 windows at a common 1 Hz representation.
- GASI representation: 16,982 five-second tokens and 14,946 sequences for the temporal model.
- Personalized WESAD evaluation: 5,075 scored windows after calibration.
- Project recordings: two people and 930 source rows per person for demonstration and chart validation.

### Cleaning and harmonization

The cleaned table stores signals, labels, subject and task identifiers, source, and quality fields. Windows with too little valid heart rate or GSR are rejected. Valid windows retain time and condition metadata. SpO2 is not used as a model feature because it is not consistently available in the public labels.

The training package keeps versioned tables and hashes important inputs and artifacts. This makes reruns less dependent on the location of a project directory.

### Figure 4 and demonstration recordings

Figure 4 shows the scale and class composition of the processed public-data tables. It distinguishes the unified cross-source research table from the hardware-compatible WESAD subset used for the legacy comparison.

The two-person recordings contain three days, five readings per day, and 31 samples per reading. They have no stress labels and are excluded from public-data accuracy results. They are used to verify synchronization, units, missing rows, and chart behaviour.

### Main meaning of the page

This page prevents an important misunderstanding: the public datasets produce the model scores, while the project recordings demonstrate data handling and sensor-chart behaviour. They serve different purposes and should not be mixed.

## Page 7 - Feature engineering and personalized calibration

### The 18-feature contract

Every five seconds after warm-up, a 30-second window is summarized into a fixed 18-column vector. The feature order is shared by the runtime, model wrappers, evaluation scripts, and artifact loaders.

The feature groups are:

- **Heart rate, 7 features:** mean, standard deviation, minimum, maximum, range, slope, and a short-term difference proxy.
- **GSR, 8 features:** mean, standard deviation, minimum, maximum, range, slope, area under the curve, and peak count.
- **Temperature, 3 features:** mean, standard deviation, and slope.

These features are simple statistics from the same stream used by the live service. Means and ranges describe level, variability features describe stability, slopes describe change, and GSR area and peaks describe accumulated or event-like activity.

### Windowing

The default window is 30 seconds with a five-second stride at 1 Hz. Because the stride is shorter than the window, neighbouring windows overlap. This improves responsiveness but makes random row-level splitting unsafe: nearly identical windows from one subject could appear in both training and testing.

### Resting calibration

The personalized representation uses a 120-second resting reference. Valid calibration windows define the person's heart-rate, GSR, and temperature baseline. Later windows are expressed relative to that baseline, which can reduce differences caused by people or sensor placement.

Calibration windows are excluded from scoring so that the resting period cannot artificially improve the evaluation.

### Why relative features help and where they stop helping

Absolute heart rate, GSR, and temperature vary across people and setups. A relative feature asks how far the current window is from that person's own resting level. This may make the model more useful across people, but it does not eliminate differences between WESAD and HHISS or between laboratory and physical-prototype data.

### Common model contract

The page begins the model section by defining a common interface. Legacy models fit an 18-column matrix, predict a label, and return the stress probability in probability column 1. The comparison uses a fixed decision threshold of 0.5.

### Main meaning of the page

The model does not receive arbitrary raw signals. It receives a fixed, versioned, and interpretable feature vector. Personal calibration changes the reference frame while preserving the same basic model input structure.

## Page 8 - Model families and training lifecycle

### Model family table

The model table describes several alternatives and the role of each one:

- **SVM:** a scaled RBF classifier used as a historical baseline and fallback option.
- **Random Forest:** a bagged tree model that is robust to monotone feature rescaling.
- **XGBoost:** a boosted-tree model that can represent feature interactions.
- **MLP:** a scaled dense neural network with hidden layers and early stopping.
- **Extra Trees:** the default personalized path using randomized trees on relative features.
- **Soft voting:** the mean of four base-model probabilities and the low-complexity fallback when calibration is absent.
- **Stacking:** a logistic meta-model trained on out-of-fold base-model probabilities.
- **GASI:** a causal temporal convolution path with quality and mask features, guarded memory, uncertainty, and possible abstention.

### Legacy model search and ensembles

Legacy hyperparameters are selected with subject-grouped validation inside the training subjects. Soft voting averages probabilities from the base models. Stacking uses out-of-fold predictions so the meta-model does not learn from in-sample base predictions. Both choices are intended to reduce optimistic leakage.

### Personalized Extra Trees

Personalized Extra Trees is enabled after resting calibration and uses relative features. If calibration is unavailable, the runtime falls back to soft voting. The evaluation uses the same behaviour and excludes calibration windows.

### GASI experimental path

GASI uses five-second temporal tokens, quality masks, uncertainty checks, and guarded personal adaptation. It can abstain when signal quality or model agreement is poor. It is retained as research evidence because it offers temporal context, but its current checkpoint is not the deployment default.

### Training lifecycle

The model-building sequence is:

1. Standardize and clean source data.
2. Synchronize streams and build segment-safe windows.
3. Extract the 18 features or GASI tokens.
4. Create subject-disjoint splits and fit transforms only on allowed training data.
5. Tune, save, and evaluate the model on held-out subjects.
6. Load the saved artifact through the same feature contract used at runtime.

### Primary nested evaluation

The primary Personalized Extra Trees evaluation uses nested leave-one-subject-out across 15 WESAD subjects. Inner grouped validation selects settings, while the held-out subject contributes only the same 120-second resting calibration available at runtime. Calibration windows are not scored, and the threshold is fixed before testing.

### Main meaning of the page

The report keeps the model families comparable through a shared interface, but it does not pretend that all models have the same evidence. Personalized Extra Trees, soft voting, and GASI use different representations and roles.

## Page 9 - Evaluation protocol and legacy model comparison

### Legacy nested comparison

The legacy comparison keeps four base models, voting, and stacking inside the same subject-safe outer evaluation. Each held-out subject is predicted once. The pooled score combines the held-out windows, while fold spread shows participant variability.

### GASI split and scope

GASI v1 uses 49 training subjects and 12 validation subjects. The validation data influence checkpoint selection and temperature scaling. Therefore, its result is described as an implementation checkpoint, not as an untouched final test.

### Metrics

The report uses several complementary measures:

- **Accuracy:** the proportion of correctly classified windows.
- **Macro-F1:** the average F1 across classes, so baseline and stress receive equal class weight.
- **Stress F1:** the precision-recall balance for the stress class.
- **ROC-AUC:** how well scores rank positive and negative cases across thresholds.
- **Brier score:** how well probabilities are calibrated, with lower values being better.

Subject-level and probability results are retained because accuracy alone can hide class imbalance, uncertain predictions, and participant variation.

### Reproducibility statement

The numerical results are defined by dataset versions, subject splits, windowing, feature order, calibration period, threshold, and model-selection protocol. The project includes the figures and evidence records needed to rebuild the report.

### Figure 5 and Table 8

Figure 5 and Table 8 show the pooled legacy comparison over 15 held-out WESAD subjects and 5,360 windows:

| Model | Accuracy | Macro-F1 | Stress F1 | ROC-AUC | Brier |
|---|---:|---:|---:|---:|---:|
| SVM | 0.884 | 0.876 | 0.842 | 0.956 | 0.087 |
| Random Forest | 0.886 | 0.874 | 0.835 | 0.945 | 0.087 |
| XGBoost | 0.895 | 0.885 | 0.852 | 0.955 | 0.088 |
| MLP | 0.901 | 0.892 | 0.861 | 0.958 | 0.085 |
| Soft voting | 0.912 | 0.903 | 0.875 | 0.964 | 0.068 |
| Weighted soft voting | 0.911 | 0.903 | 0.875 | 0.965 | 0.068 |
| Stacking | 0.906 | 0.897 | 0.868 | 0.939 | 0.075 |

Soft voting is strongest on pooled accuracy and macro-F1. Its lower Brier score also indicates better probability behaviour in this comparison. Weighted voting is almost identical, while stacking is competitive but does not improve the main pooled measures.

### Main meaning of the page

The evaluation is designed around people rather than random rows. The results suggest that simple probability fusion is a strong fallback, but the report avoids presenting this table as proof of performance on every person or in daily life.

## Page 10 - Class-specific behaviour and inference latency

### Table 9: class-specific precision and recall

This table shows that overall accuracy does not tell the whole story. It separates performance on baseline and stress:

| Model | Baseline precision | Baseline recall | Stress precision | Stress recall |
|---|---:|---:|---:|---:|
| SVM | 0.923 | 0.895 | 0.821 | 0.865 |
| Random Forest | 0.897 | 0.928 | 0.863 | 0.809 |
| XGBoost | 0.914 | 0.923 | 0.860 | 0.844 |
| MLP | 0.923 | 0.922 | 0.860 | 0.862 |
| Soft voting | 0.928 | 0.935 | 0.882 | 0.869 |
| Stacking | 0.925 | 0.928 | 0.870 | 0.865 |

Stress is harder to classify than baseline for most models. Soft voting gives the best balance in this table, with stress precision 0.882, stress recall 0.869, and baseline recall 0.935.

### Subject-level variability

Soft voting has pooled accuracy of 0.912, but the report notes substantial subject-to-subject spread. The spread is larger than the difference between several model families. This means that adding independent participants may improve confidence more than making a small change to the classifier.

### Figure 6: inference latency

The latency chart shows that all listed models complete a single-window prediction well within the five-second prediction interval. The slowest reported 95th-percentile latency is 14.30 milliseconds. Therefore, model choice is driven mainly by evidence quality, calibration, and domain shift rather than computational speed.

### Main meaning of the page

The page moves the discussion from one overall score to the questions that matter in use: does the model detect stress as well as baseline, does it behave similarly for different people, and can it respond quickly enough? The answer to speed is yes, while participant variability remains an important limitation.

## Page 11 - Personalized result and GASI training behaviour

### Figure 7 and Table 10

The primary personalized path is calibrated Personalized Extra Trees. It is evaluated with nested subject-held-out WESAD data after each person's resting calibration. The table reports:

| Evaluation | Samples | Accuracy | Macro-F1 | Stress F1 | ROC-AUC |
|---|---:|---:|---:|---:|---:|
| Personalized Extra Trees, WESAD nested LOSO | 5,075 | 0.957 | 0.954 | 0.942 | 0.994 |
| GASI v1, 12-subject held-out split | 2,959 | 0.708 | 0.707 | N/A | 0.807 |
| GASI guarded accepted-only proxy | 1,755 | 0.846 | 0.843 | N/A | 0.941 |

The personalized confusion matrix contains 3,106 true baseline windows, 53 false positives, 163 false negatives, and 1,753 true stress windows. These numbers describe the stated WESAD protocol and should not be read as daily-life accuracy for the physical prototype.

### Figure 8: GASI training history

The GASI history shows validation performance during training. The best checkpoint is selected using validation macro-F1, followed by temperature scaling on held-out logits. Its current score is below the calibrated Extra Trees result, so GASI remains an experimental implementation rather than the default deployment path.

### Why the two results are not interchangeable

Personalized Extra Trees and GASI use different representations, splits, and evaluation scopes. The GASI result cannot simply be compared as if it were another row from the legacy table. It is useful because it tests temporal context, quality masks, uncertainty, and guarded adaptation, even though it does not currently replace the primary path.

### Main meaning of the page

This is the strongest model-evidence page. It reports a high calibrated WESAD result, but it also gives the weaker GASI result and explicitly limits the claim. The report values transparent evidence boundaries over presenting only the best number.

## Page 12 - Domain shift, model hierarchy, and demonstration recordings

### Figure 9: source-domain audit

The source classifier can identify whether a record comes from WESAD or HHISS with 0.993 accuracy and 0.999 ROC-AUC on subject-grouped data. This means the unified data retain strong source signatures. A stress model could therefore learn differences related to hardware, task, collection setting, or dataset processing instead of a portable physiological relationship.

GASI accuracy is 0.658 on HHISS and 0.793 on WESAD. Selective results improve when uncertain cases are rejected, but coverage must be reported with the score. These results remain public-data evidence, not physical-hardware validation.

### Model hierarchy

The report gives each model a distinct role:

- Soft voting is a strong low-complexity fallback when personal calibration is not available.
- Personalized Extra Trees is the best validated deployment path under the calibrated WESAD protocol.
- GASI is a research direction for temporal context, uncertainty, abstention, and guarded adaptation.

These are not interchangeable leaderboard rows because their inputs, training data, and evaluation protocols differ.

### Demonstration recording design

The project recordings contain two participants, three days per participant, five readings per day, and 31 samples per reading. Person 1 has 10 dropped MAX30102 samples, and Person 2 has 8. The reference series keeps those gaps as missing rather than treating them as zero BPM.

Temperature was sampled less often than the 30-second chart timeline. Missing positions were filled using the average of the nearest measured endpoints. The report labels these as estimates, not as additional thermometer observations.

### Three-day summary table

The daily summaries show close agreement between MAX30102 BPM and pulse-oximeter BPM. Examples include Person 1 Day 1 at about 79.55 versus 79.48 BPM and Person 2 Day 3 at about 80.91 versus 81.16 BPM. The temperature means differ between people, which supports using person-specific references rather than one absolute threshold.

### Main meaning of the page

This page is the main warning against overgeneralization. The public datasets contain detectable source differences, while the physical recordings are small, unlabeled demonstrations. The project has evidence of data handling and sensor comparison, but not yet evidence of universal stress detection on the prototype.

## Page 13 - Physiological summary charts

### Figure 10 contents

The page reproduces summary charts from the authoritative participant Excel workbooks. There is one column for each participant and several chart rows:

- MAX30102 BPM compared with the reference pulse oximeter.
- MAX30102 SpO2 compared with the reference channel.
- MAX30102 body temperature compared with the thermometer.

The horizontal axis groups 15 workbook sessions into three collection days, with five readings per day. Dotted or separated regions distinguish the days.

### What can be inspected

The reader can inspect whether the two BPM sources follow a similar pattern, whether SpO2 remains within a narrow range, and how body-temperature readings differ across participants and days. The charts preserve the original pairing between the wearable channel and its reference channel.

### What the charts do not prove

They do not show stress labels, classifier predictions, or clinical accuracy. They mainly demonstrate that the workbooks were read correctly, that the sessions were grouped correctly, and that the sensor values can be plotted with the intended units and labels.

### Main meaning of the page

The page turns summary statistics into visual evidence. It allows a reviewer to see broad agreement and person-specific differences without confusing the recording validation with the machine-learning evaluation.

## Page 14 - Quality, agreement, and BPM session charts

### Figure 11: quality and agreement

The first chart group shows three types of quality information for each participant:

- GSR session variation.
- Dropped-sample rate.
- MAX30102 BPM minus reference BPM bias.

The plots retain the day structure and all five readings within each day. Missingness is shown as an acquisition property, not converted into a physiological value. The BPM-bias panels help identify whether the optical sensor tends to be above or below the reference instrument.

### Figure 12: separate BPM sessions

The second chart group gives one panel for each workbook session. The labels identify the participant, day, and reading, such as D1-R1 through D3-R5. Each panel keeps the MAX30102 and pulse-oximeter traces as separate series and uses the elapsed session time in seconds.

This layout is useful because a daily mean could hide a short dropout, a transient disagreement, or a problem in a single reading. Session-level plots make those details visible.

### Main meaning of the page

The page demonstrates that the project checks both summary behaviour and individual sessions. A sensor can agree on average while still showing local errors, so the report keeps the original time-series views available.

## Page 15 - SpO2 and temperature session charts

### Figure 13: SpO2 sessions

Figure 13 gives separate panels for every SpO2 session from both participants. The MAX30102 and pulse-oximeter series remain separate, and the elapsed-time axis is retained. The purpose is to compare the two channels and expose dropouts or disagreement within a reading.

SpO2 remains an auxiliary channel in the stress system. These charts do not turn the MAX30105 into a certified medical oximeter and do not establish clinical measurement accuracy.

### Figure 14: temperature sessions

Figure 14 gives separate panels for each session and preserves three series where available:

- MAX30102 body temperature.
- Thermometer body temperature.
- Ambient temperature.

The separate ambient series helps explain why a body or object-temperature trace may change between sessions. The page also makes it possible to see the effects of sparse temperature sampling and the report's gap-filling rule.

### Main meaning of the page

The page is about traceability. Each individual session remains visible, including its source channels and time scale. The charts support review of sensor behaviour and data preparation, not a claim that SpO2 or temperature alone detects stress.

## Page 16 - GSR sessions and dashboard behaviour

### Figure 15: GSR session charts

Figure 15 shows GSR traces for all sessions of both participants. Each panel retains the original day and reading label and the 0 to 900 second session axis. This makes it possible to inspect slow changes, session differences, and unusual readings rather than looking only at one average value.

### What the workbook charts verify

The report uses the charts to verify:

- File structure and workbook ranges.
- Timestamps and elapsed-time ordering.
- Units and labels.
- Missing rows and dropout behaviour.
- Agreement between paired channels where a reference exists.
- Visual continuity of the recorded session.

They do not verify stress classification and do not provide a clinical reference.

### Dashboard prediction presentation

Section 13 explains that the dashboard shows baseline or stress together with probability and signal context. The context includes heart rate, GSR, temperature, connection state, calibration state, and alerts. The breathing prompt is a user-interface aid and does not change the model output.

### Smoothing and state persistence

The default display smooths six five-second predictions, covering approximately 30 seconds. This reduces sudden one-window changes but introduces display delay. Raw probabilities remain in the session record so that the smoothed display can be compared with the underlying model output.

### Session detail

Stored sessions preserve model context and sensor values rather than storing only the final label. This allows a reviewer to check GSR validity, finger contact, heart rate, the loaded artifact, and probability changes when a live result seems incorrect.

### Main meaning of the page

The page connects the chart evidence to the user-facing application. It explains both what the recorded data can demonstrate and how the dashboard turns processed data into a human-readable state.

## Page 17 - Session failures and verification layers

### Figure 16: session detail view

The session-detail view is included as evidence of the review interface. It is intended to help trace a live result back to sensor values, quality information, model context, and probability history.

### Operational failure modes

The runtime distinguishes several common failures:

- A serial port is connected but no bytes are emitted.
- Another process owns the port.
- Packets arrive but fail parsing.
- PPG is present but there is no reliable finger contact.
- GSR calibration is invalid.
- The stream has not filled the required model window.
- A valid result is delayed by display smoothing.

The report emphasizes that a connected USB device is not proof of acquisition. A proper live check should observe raw packets, processed one-second samples, valid features, a model probability, and a dashboard update.

### Four verification layers

The project separates validation into four layers:

1. **Software checks:** source structure, schemas, artifacts, unit tests, and integrations.
2. **Model evaluation:** subject-held-out metrics, probabilities, and confusion matrices.
3. **Application checks:** dashboard states, calibration, reconnect behaviour, alerts, and sessions.
4. **Evidence checks:** hardware data flow, rendered charts, screenshots, and PDF pages.

No layer proves the others. A model test does not prove serial acquisition, and a browser screenshot does not prove that physical sensors supplied the data.

### Automated tests

The implementation record contains 309 passed automated tests and 29 dependency deprecation warnings. The passed tests support software validation. They are not presented as proof that the physical prototype has been validated in a larger human study.

### Main meaning of the page

This page describes how to diagnose failure instead of hiding it. It also sets a boundary around the test evidence: software correctness, model performance, UI behaviour, and physical-sensor validity are related but separate claims.

## Page 18 - Evidence management, limitations, safety, and next steps

### Artifact inventory

Table 12 identifies the evidence records used by the report:

- The primary evaluation record stores calibrated Extra Trees metrics, the confusion matrix, calibration exclusion, subject count, and input hashes.
- The GASI training record stores subject splits, training history, best epoch, temperature, thresholds, and model hash.
- The GASI evaluation record stores held-out metrics, source and task groups, risk-coverage information, and guarded output summaries.
- The domain audit record stores source predictability, per-source quality, class proportions, and feature shifts.
- The legacy comparison table stores pooled and fold-level metrics for base models and fusion strategies.
- The workbook chart ranges store paired sensor summaries, time-series blocks, missingness, and quality measures used in Figures 10 to 15.

### Reproducible report generation

The report uses bundled figure assets. Numerical plots come from evaluation records and workbook ranges, so the report does not depend on a live dashboard or an external chart-rendering application at the time it is compiled.

### Minimum physical validation chain

For a physical run, the minimum evidence chain is:

1. Raw PPG, GSR, and temperature lines.
2. A processed one-second sample.
3. An accepted 30-second feature window.
4. A model probability.
5. A corresponding dashboard update.

A connected port or a displayed field alone is not enough.

### Current limitations

The report identifies several limitations:

- The 0.9574 primary accuracy comes from public WESAD data, not from the physical prototype.
- The primary evaluation contains 15 subjects, and WESAD and HHISS retain hardware, task, and signal differences.
- GASI validation subjects influence checkpoint selection, so its result is not an untouched final test.
- The two-person recordings have no synchronized stress labels and are not training data.
- The MAX30105 is not a certified medical oximeter, and motion, placement, contact, temperature, and USB behaviour can affect live signals.
- Protocol stress labels are not a universal or clinical definition of stress.

### Safety and privacy

The dashboard should present a wellness-oriented estimate, not a diagnosis. It should not support high-stakes decisions without human review. Session data and adaptation data require suitable access controls, and future human studies require consent and the applicable approval process.

### Recommended next study

The report recommends designing the next study before running another model sweep:

1. Recruit multiple independent participants and record signals from the actual prototype.
2. Define synchronized labels for rest, stressor, recovery, and sensor detachment.
3. Freeze splits and metrics before testing, while recording placement, contact, quality, temperature, and packet loss.
4. Compare all model paths on the same participants and report coverage, calibration, confusion matrices, and subject spread.
5. Retain raw and processed provenance for every chart and score.

### Engineering priorities

Short-term priorities are reliable hardware logging, clearer contact-failure reporting, a larger labelled physical dataset, and formal cross-source evaluation. The report recommends keeping architecture changes secondary until the evidence can distinguish real improvement from participant or dataset effects.

### Main meaning of the page

This page turns the report's limitations into a practical plan. It explains what evidence already exists, what is still missing, how the system should be used safely, and which experiment would most improve confidence.

## Page 19 - Conclusion and beginning of Appendix A

### Conclusion

The conclusion describes the project as a complete wearable stress-detection system connecting:

- ESP8266 acquisition.
- PPG, GSR, and temperature sensing.
- Host-side processing.
- The shared 18-feature contract.
- Personalized calibration.
- Several model families.
- FastAPI runtime services.
- Session storage.
- A React dashboard.

### Main numerical findings

The strongest public-data result is the calibrated Personalized Extra Trees path:

- 95.74% accuracy.
- 0.954 macro-F1.
- 0.942 stress F1.
- 0.994 ROC-AUC.
- 5,075 post-calibration WESAD windows.

The legacy soft-voting comparison reaches 0.912 accuracy and 0.903 macro-F1. GASI reaches 0.708 accuracy on its current held-out checkpoint and remains experimental. These values have different datasets, representations, and protocols, so they must not be read as one direct leaderboard.

### Final interpretation

The conclusion states that reliable results depend on preserving provenance, using acquisition time, keeping missingness visible, preventing subject leakage, separating auxiliary channels, and pairing numerical metrics with charts and live-system evidence.

The project is ready for a larger synchronized hardware study, but it is not ready for clinical or universal stress-detection claims. This is the central conclusion: the software and public-data evaluation are substantial, while physical-world validation remains the next major step.

### Appendix A begins on this page

After the conclusion, Appendix A begins with the exact packet lines:

- `PPG,timestamp_ms,ir,red,sequence`
- `GSR,timestamp_ms,adc_raw`
- `TEMP,timestamp_ms,object_temp_c,ambient_temp_c`

It also begins the canonical feature reference. The 18 columns are ordered as seven heart-rate features, eight GSR features, and three temperature features. The appendix is a technical reference for anyone implementing or checking the same data contract. The next PDF page continues with the evidence interpretation guide and selected references, which are outside the requested page range ending at the Conclusion.

## Overall interpretation of the report

The report has four connected arguments:

1. A complete sensing and software pipeline has been built and documented.
2. The model evaluation is strongest when it uses subject-held-out protocols and personalized calibration.
3. The physical recordings and charts demonstrate data handling, sensor comparison, and dashboard behaviour, but not stress-classification accuracy.
4. Public-data performance should be treated as promising engineering evidence rather than clinical or universal validation.

The most important distinction is between **software evidence**, **public-dataset model evidence**, and **physical-hardware evidence**. The report is strongest on the first two. Its recommended next study is intended to strengthen the third.
