# New Research Idea and Implementation Plan

## Guarded Adaptive Stress Inference (GASI)

**Document status:** research design and patent-discussion draft, reviewed against the repository on 3 December 2026.

> **Confidentiality warning:** If patent protection is a serious objective, keep this document and the implementation in a private repository until a patent professional has reviewed the invention and a filing strategy. Public disclosure before filing can destroy novelty in many jurisdictions. This document is technical planning, not legal advice and not a patentability opinion.

### Implementation checkpoint — 3 December 2026

The repository now implements the software and existing-data portion of this
proposal:

- deterministic 5-second tokenization, modality masks, and label-independent
  HR/GSR/temperature quality scoring;
- causal 30-to-300-second sequence construction;
- a compact causal TCN trained with dataset-by-task GroupDRO;
- temperature calibration and MC-dropout uncertainty;
- a frozen global anchor plus personal residual expert;
- two-timescale personal memory with candidate quarantine, commit, and rollback;
- `uncertain` selective output with quality/uncertainty/disagreement gates;
- per-user, artifact-versioned committed-state persistence in SQLite;
- preserved hardware sources, session/history features, legacy model fallback,
  and the existing React dashboard; and
- reproducible build, training, domain-audit, and holdout-evaluation scripts.

Current checked-in subject-disjoint validation evidence is intentionally modest: the frozen anchor
has macro-F1 about 0.707 and AUROC about 0.807. The guarded calibration proxy
has macro-F1 about 0.843 at about 59.3% coverage, so it cannot be described as
84.3% accuracy on all samples. The source-domain audit remains severe (WESAD
versus HHISS AUROC about 0.999), which makes actual-device data collection and
cross-domain validation mandatory.

For current deployment, the calibrated Personalized Extra Trees bundle remains
the primary model. A fresh nested LOSO run on the checked-in WESAD tables gave
95.74% accuracy, 0.954 macro-F1, and 0.994 ROC-AUC over 5,075
post-calibration windows from 15 held-out-subject folds. GASI is therefore kept
as the experimental publication/patent path until it reaches parity under an
equally strict protocol. This avoids replacing a stronger working model merely
because the new architecture is more novel.

The repository cannot complete human-participant recruitment, ethics approval,
physical-device validation, professional prior-art search, patent filing, or a
publication-ready nested statistical study. Those remain external phases and
must be completed before making patentability, clinical, or generalization
claims.

## 1. Executive recommendation

Do not try to obtain a stronger paper merely by adding more classifiers to the current SVM, Random Forest, XGBoost, MLP, voting, and stacking comparison. That experiment can identify a useful baseline, but it is no longer a strong research contribution by itself.

The recommended contribution is a **quality-aware, domain-robust, temporally aware stress detector with guarded personal adaptation**. Its working name is **GASI**. The key idea is to combine:

1. a frozen global model that remains an anchor when a new person or device is encountered;
2. explicit sensor-quality estimates for heart rate, GSR, and temperature;
3. short- and long-term personal baseline memories;
4. a personal residual model that learns deviations from the person's own baseline;
5. an uncertainty/disagreement gate that can return `uncertain` instead of forcing a wrong decision; and
6. a **pending-update, validation, acceptance, or rollback mechanism** that prevents stress episodes and sensor faults from corrupting the personal baseline.

The potentially differentiating technical nucleus is not “using AI for stress,” “using HR + GSR + temperature,” a generic temporal neural network, or ordinary personalization. Those areas already contain extensive research and patent prior art. The more specific candidate is:

> A wearable stress-inference system in which proposed updates to a two-timescale physiological baseline are quarantined, evaluated over later high-quality observations against a frozen domain-robust anchor, and either committed or rolled back according to sensor quality, model disagreement, uncertainty, and subsequent temporal consistency.

That wording is a research hypothesis and a possible invention disclosure—not a conclusion that the idea is legally novel. A professional prior-art search is still required.

## 2. What the project does now

The current repository is technically better than a simple random train/test demonstration:

- it uses 1 Hz BPM, GSR, and temperature data;
- it produces a prediction from a 30-second window every 5 seconds;
- it has one canonical ordered set of 18 statistical features;
- it uses subject grouping rather than a random window split;
- it supports nested leave-one-subject-out evaluation; and
- it already has calibration and probability smoothing paths in the live service.

The current pipeline is documented in [README.md](README.md), the unified dataset in [Datasets/README.md](Datasets/README.md), the dataset conversion in [scripts/build_selected_datasets.py](scripts/build_selected_datasets.py), the model runner in [scripts/train_all_models.py](scripts/train_all_models.py), and the deployed inference logic in [src/stress_detection/service/inference/engine.py](src/stress_detection/service/inference/engine.py).

The selected training data currently contains:

| Item | Current value |
|---|---:|
| Subjects | 61 |
| WESAD subjects | 15 |
| HHISS subjects | 46 |
| Total 30-second windows | 14,946 |
| Baseline windows | 7,244 |
| Stress windows | 7,702 |
| Features | 18 |

SpO2 and IR are available to parts of the hardware/display path but are not members of the canonical model input. They should not be described as trained stress features unless a suitable labeled training dataset and a revised live schema are added.

### Current model family

| Model | Current role |
|---|---|
| RBF SVM | nonlinear scaled baseline |
| Random Forest | bagged tree baseline |
| XGBoost | boosted-tree baseline |
| MLP | small feed-forward neural baseline |
| Soft Voting | unweighted mean of four probabilities |
| Stacking | logistic regression over grouped out-of-fold probabilities |

These are valid comparison models. They should remain in the paper as baselines rather than being presented as the main novelty.

## 3. Main weaknesses found in the present plan

### 3.1 A window is treated as an isolated vector

The 18 features summarize one window, and a model predicts from that vector. Stress responses develop over time, yet the classifier does not directly model whether HR and GSR are rising together, whether temperature is drifting, or whether a change persists. EMA smoothing after classification reduces display flicker, but it is not the same as learning temporal physiology.

### 3.2 Dataset/device artifacts can be easier to learn than stress

The two source datasets do not produce HR in the same way. HHISS supplies derived HR, whereas the WESAD conversion reconstructs BPM from wrist BVP and bins it to 1 Hz. A repository-level diagnostic found a large feature-scale difference:

| Diagnostic feature | HHISS median | WESAD median | Concern |
|---|---:|---:|---|
| `hr_std` | about 1 BPM | about 26–27 BPM | preprocessing/device signature |
| `hr_range` | about 3 BPM | about 101–108 BPM | implausibly different variability |
| `hr_pnn_proxy` | 0 | about 0.72–0.86 | source-identifying feature |

This is more important than choosing between SVM and XGBoost. A high combined-dataset score could partly mean “recognize WESAD versus HHISS, then exploit their label ratios.” In particular, `hr_pnn_proxy` must not be described as conventional beat-to-beat HRV because it is computed from a 1 Hz BPM series rather than NN intervals.

### 3.3 Preliminary generalization check

A quick, untuned diagnostic was run with a scaled histogram gradient-boosting classifier. It is **not a final benchmark** and must be reproduced by a checked-in evaluation script before use in a paper.

| Evaluation | Accuracy | Macro-F1 | AUROC |
|---|---:|---:|---:|
| Subject-held-out, both datasets pooled | 0.682 | 0.681 | 0.771 |
| WESAD subject-held-out | 0.880 | 0.870 | 0.953 |
| HHISS subject-held-out | 0.571 | 0.552 | 0.594 |
| Train WESAD, test HHISS | 0.502 | 0.501 | 0.528 |
| Train HHISS, test WESAD | 0.642 | 0.641 | 0.631 |

The cross-dataset results are close to chance. This diagnostic does not prove that every current model will fail, but it supplies a strong reason to make cross-domain reliability the main research problem.

### 3.4 Personal calibration is useful but insufficiently protected

The existing project can apply a resting baseline. It does not yet make adaptation safe over continued use. An unguarded baseline can drift when:

- the user is already stressed during calibration;
- the PPG contact changes;
- GSR electrodes dry out or shift;
- ambient or skin temperature changes;
- activity changes the heart rate; or
- a confident but incorrect prediction is fed back into adaptation.

### 3.5 Overlap inflates the apparent number of independent examples

A 30-second window produced every 5 seconds overlaps the previous window by about 83%. Subject grouping correctly prevents train/test leakage between the same person's windows, but adjacent test predictions remain highly correlated. The paper should report subject-level statistics and a non-overlapping-window sensitivity analysis, not treat 14,946 windows as 14,946 independent trials.

### 3.6 The current binary labels are task-derived

“Baseline” and “stress” are derived from experiment segments. They are not perfect measurements of each individual's psychological state. A participant may not respond strongly to a stressor, and different stressors can create different physiological responses. This label limitation should be modeled and reported rather than hidden behind a single pooled accuracy.

## 4. Proposed research question

> Can sensor-quality gating, cross-domain robust training, temporal context, and rollback-protected personal adaptation improve worst-domain and new-user stress detection using only the project's deployable HR + GSR + temperature sensors?

The primary claim should be about **generalization and reliability**, not simply peak accuracy on WESAD.

### Testable hypotheses

- **H1:** GASI improves subject-level macro-F1 and balanced accuracy over the best current baseline under nested LOSO.
- **H2:** GASI reduces the performance loss in WESAD-to-HHISS and HHISS-to-WESAD transfer.
- **H3:** quality gating and abstention reduce error on poor-contact or corrupted windows at a declared coverage level.
- **H4:** guarded personal adaptation outperforms fixed global inference and unguarded baseline updating without increasing false stress alarms.
- **H5:** rollback materially reduces baseline contamination under simulated and real sensor-fault/stress-during-calibration cases.

## 5. Proposed GASI architecture

```text
1 Hz HR + GSR + temperature
            |
            v
Sensor validation and per-modality quality scores
            |
            +--------------------------+
            |                          |
            v                          v
Non-overlapping 5 s tokens      Calibration/baseline manager
            |                   fast memory + slow memory
            v                          |
Causal multi-scale temporal encoder    |
  30 s / 120 s / 300 s context         |
            |                          |
            +------------+-------------+
                         v
      Frozen domain-robust global anchor
                  + personal residual expert
                         |
                         v
      uncertainty + global/personal disagreement gate
                         |
              +----------+-----------+
              |                      |
              v                      v
    baseline / stress             uncertain
              |
              v
 pending baseline update -> validation horizon -> commit or rollback
```

### 5.1 Sensor-quality layer

Create a quality vector `q = [q_hr, q_gsr, q_temp]`, with values from 0 to 1. Quality must be based on signal validity, not the predicted class.

Suggested inputs include:

| Modality | Quality indicators |
|---|---|
| HR | valid BPM fraction, physiological range, step changes, flatline rate, missingness, contact/IR when available live |
| GSR | rail saturation, flatline rate, missingness, excessive derivative, out-of-range values, electrode/contact stability |
| Temperature | physiological skin range, missingness, step change, drift, object-versus-ambient consistency when available |

The quality values serve three purposes:

1. mask or down-weight unreliable modalities in the model;
2. help determine whether a prediction can be trusted; and
3. block unsafe baseline updates.

Quality should not silently delete hard cases from evaluation. Report performance on all samples and separately by predeclared quality band.

### 5.2 Harmonized temporal representation

Instead of feeding heavily overlapping 30-second summaries as if they were independent, build one non-overlapping feature token every 5 seconds. Each token can contain robust statistics, deltas, validity indicators, and the three quality values. A small causal temporal model then receives the latest sequence.

Recommended first implementation:

- 5-second non-overlapping tokens;
- a small temporal convolutional network (TCN), not a large Transformer;
- dilated causal convolutions covering approximately 30, 120, and 300 seconds;
- modality masks and quality values as explicit inputs; and
- fewer than roughly 250,000 trainable parameters for practical CPU inference.

The temporal architecture is an engineering choice and is not itself claimed as novel. A TCN is preferred initially because the dataset is small, inference is easier to bound, and the ablation against fixed-window models is straightforward.

### 5.3 Frozen global anchor

Train a global model across source domains while preserving `dataset_source`, `subject_id`, and `task/stressor` metadata. Use domain-balanced mini-batches and a robust objective such as GroupDRO over dataset-by-task groups. The optimizer should emphasize the worst-performing group instead of allowing the larger or easier group to dominate.

The anchor remains frozen during deployment. It provides a stable reference when personal adaptation starts to drift.

### 5.4 Two-timescale personal memory

Maintain two separate baseline states:

- **Fast memory:** initialized from the explicit resting calibration and responsive to the current wearing session.
- **Slow memory:** a robust history of accepted baseline states across clean periods or sessions.

Each memory stores robust location and scale statistics for usable features, quality distributions, timestamps, and an effective sample count. Use median/quantile or Huber-style updates rather than an ordinary mean so one abnormal interval cannot dominate the state.

The personal residual expert predicts stress from deviations relative to these memories. It should be a small regularized head—not a complete neural network retrained on one user.

### 5.5 Guarded update with quarantine and rollback

This is the proposed central mechanism.

An observation cannot immediately change the committed personal baseline. It first creates a **candidate state**. The candidate remains quarantined for a validation horizon. It is committed only if later observations remain high quality, likely baseline, temporally consistent, and compatible with the frozen anchor. Otherwise it is discarded and the previous state remains active.

Conceptual pseudocode:

```python
prediction_global = anchor(sequence, quality)
prediction_personal = personal_expert(sequence, fast_memory, slow_memory)
uncertainty = estimate_uncertainty(sequence)
disagreement = abs(prediction_global - prediction_personal)

if quality_is_low or uncertainty > U_MAX or disagreement > D_MAX:
    output = "uncertain"
    freeze_all_memories()
else:
    output = calibrated_decision(prediction_global, prediction_personal)

if eligible_baseline(output, quality, uncertainty, disagreement):
    candidate = propose_robust_update(committed_memory, sequence)
    quarantine(candidate, horizon=H)

if candidate_passes_future_consistency_checks():
    commit(candidate)
else:
    rollback_candidate()
```

The thresholds and validation horizon must be learned only from training folds or calibration data. They cannot be chosen after examining held-out test subjects.

### 5.6 Selective prediction

The output becomes:

- `baseline`;
- `stress`; or
- `uncertain`.

Use nested-fold calibration, then evaluate uncertainty with Brier score, expected calibration error, and risk-coverage curves. Conformal or ensemble-based uncertainty can be evaluated, but it should be treated as a known component rather than claimed as the invention.

For the UI, `uncertain` should be explained as “sensor contact or confidence insufficient—adjust the wearable and continue recording,” not as a medical state.

## 6. Why this is better than the current plan

| Current plan | Proposed GASI plan | Expected benefit |
|---|---|---|
| One independent 18-feature vector | causal multi-scale sequence | learns response onset, persistence, and recovery |
| Equal soft voting | learned, calibrated global/personal combination | avoids assuming every model and domain is equally reliable |
| Combined table without domain metadata at training interface | dataset, task, subject, and quality metadata retained | enables robust training and honest domain analysis |
| Fixed features regardless of signal quality | modality-specific quality and masks | reduces confident predictions from bad contact/data |
| One calibration offset | fast and slow robust personal memories | handles user and session differences |
| Baseline update would be immediate or manual | quarantine, validation, commit/rollback | protects against stress/fault contamination |
| Always returns baseline or stress | explicit uncertain state | makes reliability measurable and safer |
| Main comparison is classifiers | main evaluation is new-user, new-dataset, new-stressor robustness | stronger scientific question |
| Peak pooled score can hide weak groups | worst-domain and per-subject metrics | reveals actual deployment risk |

This design may or may not produce the highest score on an easy within-WESAD split. It is better aligned with a defensible paper because it tackles the failure that matters when the device is used by a new person with different hardware.

## 7. Data work required before model development

### 7.1 Build a version 2 research table

Do not overwrite the existing v1 tables. Add a reproducible builder that produces:

```text
Datasets/processed/research_v2/
  tokens_5s.parquet
  sequences_index.parquet
  domain_metadata.parquet
  quality_summary.parquet
  build_manifest.json
```

Every token should retain:

- `dataset_source`;
- namespaced `subject_id`;
- task/stressor/segment identifier;
- time within segment;
- label and label source;
- raw availability masks;
- HR, GSR, and temperature quality values; and
- feature-extraction version.

The current final training table drops `dataset_source` and `segment_source`. That is acceptable for the old model interface but unsuitable for the proposed research objective.

### 7.2 Fix HR harmonization before using variability features

Perform and document the following comparison:

1. plot feature distributions by dataset and label;
2. inspect subject-level HR trajectories;
3. test alternative WESAD peak detection and BPM aggregation;
4. disable `hr_pnn_proxy` until beat-to-beat validation exists;
5. cap or quality-flag implausible HR changes rather than silently learning them; and
6. run an ablation with only features that are comparable across both datasets.

If raw beat intervals cannot be recovered consistently from both sources, call the features **BPM dynamics**, not HRV.

### 7.3 Keep source datasets separate

One physical combined file is convenient, but the model must not forget where a row came from. Never create a final dataset that erases dataset, participant, task, and segment provenance. Domain labels are essential for GroupDRO, leave-one-dataset-out evaluation, and artifact detection.

### 7.4 Collect project-hardware data

WESAD and HHISS alone cannot validate the deployed hardware. A publication-quality external evaluation should collect consented data from multiple people using the actual MAX30105 + GSR + MLX90614 device and the exact firmware/service pipeline.

Before collection:

- obtain the required institutional ethics approval or exemption;
- predefine inclusion/exclusion rules and the stress protocol;
- record contact quality, activity, posture, time, and ambient conditions;
- use validated self-report instruments or repeated momentary ratings where appropriate;
- conduct a power analysis to choose the participant count; and
- keep every participant entirely inside one evaluation fold.

Do not market the system as a medical diagnosis unless the regulatory and clinical evidence supports that claim.

## 8. Training design

### 8.1 Baselines that must remain

Evaluate at least:

1. logistic regression;
2. current RBF SVM;
3. current Random Forest;
4. current XGBoost;
5. current MLP;
6. current soft voting;
7. current stacking;
8. TCN without domain robustness or personalization;
9. GASI global anchor only; and
10. full GASI.

This makes it possible to distinguish gains from temporal modeling, robust training, quality, and adaptation.

### 8.2 Suggested objective

Use a multi-part training objective:

```text
L = L_classification
  + lambda_domain * L_worst_group
  + lambda_calibration * L_brier
  + lambda_consistency * L_temporal_consistency
```

Where:

- `L_classification` is weighted binary cross-entropy;
- `L_worst_group` is a GroupDRO-style worst-domain term;
- `L_brier` encourages calibrated probabilities; and
- `L_temporal_consistency` penalizes implausible isolated flips while preserving real transitions.

Do not optimize all terms at once initially. Implement them in stages and require an ablation for each retained term.

### 8.3 Leakage rules

- Split subjects before fitting scalers, imputers, feature selectors, calibration, thresholds, or domain weights.
- Generate stacking/meta-model inputs only out of fold.
- Keep all windows and sessions from a person in one outer fold.
- Keep adjacent overlapping windows in the same fold.
- Tune the abstention threshold inside training data only.
- For leave-one-dataset-out tests, no sample or normalization statistic from the target dataset may enter training unless the experiment is explicitly labeled unsupervised adaptation.
- Report the exact information available to adaptation at each time step.

## 9. Evaluation plan for the paper

### 9.1 Required protocols

| Protocol | Purpose |
|---|---|
| Nested LOSO on combined data | new-person performance with tuning isolated |
| LOSO within WESAD | comparison with historical WESAD work |
| LOSO within HHISS | heterogeneous task/subject performance |
| Train WESAD, test HHISS | device/dataset transfer |
| Train HHISS, test WESAD | reverse transfer |
| Leave-one-HHISS-stressor-out | unseen stressor robustness |
| Actual-hardware subject-held-out test | deployment evidence |
| Non-overlapping 30-second sensitivity run | overlap dependence |
| Corruption and contact-loss tests | quality-gate behavior |

### 9.2 Primary and secondary outcomes

Use **subject-level macro-F1** as the proposed primary metric. Also report:

- balanced accuracy;
- stress sensitivity and specificity;
- AUROC and AUPRC;
- per-subject and worst-domain scores;
- Brier score and expected calibration error;
- false alarms per hour on baseline recordings;
- risk versus coverage for selective prediction;
- adaptation failures and rollback frequency;
- inference latency, RAM, artifact size, and energy proxy; and
- 95% participant-level bootstrap confidence intervals.

Accuracy alone is not sufficient because it depends on class balance and can conceal a weak stress class.

### 9.3 Statistical analysis

- Make the participant, not the window, the resampling unit.
- Compare models with paired per-subject tests or paired participant bootstrap intervals.
- Correct multiple planned comparisons, for example with Holm's method.
- Publish all fold-level results, not only pooled predictions.
- Predeclare the primary metric, primary baselines, and main hypotheses.
- Report negative ablations and failed transfer experiments.

### 9.4 Essential ablations

| Ablation | Question answered |
|---|---|
| remove temporal encoder | is temporal context useful? |
| remove quality vector/masking | does quality awareness help? |
| ordinary ERM instead of robust loss | does domain robustness help? |
| global anchor only | does personalization help? |
| one memory instead of fast + slow | are two timescales useful? |
| immediate update instead of quarantine | does guarded validation help? |
| no rollback | does rollback prevent contamination? |
| forced binary output | what does abstention contribute? |
| remove dataset-sensitive HR features | are gains based on artifacts? |

### 9.5 Honest success criteria

Choose numerical thresholds only after a baseline study and then preregister them. At minimum, success should require:

- statistically supported improvement over the strongest current baseline on subject-level macro-F1;
- improvement in the weaker HHISS and cross-dataset evaluations, not only WESAD;
- lower worst-domain error;
- useful risk reduction at a stated coverage level; and
- no unacceptable latency increase on the project machine/device.

No design can guarantee “very good accuracy” before these experiments. A credible paper with moderate but repeatable cross-domain improvement is stronger than a very high score produced by leakage or one favorable dataset.

## 10. Implementation map for this repository

Implemented additions:

```text
src/stress_detection/
  quality/
    metrics.py              # q_hr, q_gsr, q_temp and masks
  features/
    tokenization.py         # non-overlapping 5 s tokens
    multiscale.py           # causal 30/120/300 s contexts
  models/
    gasi.py                 # combined inference module
    temporal_encoder.py     # compact TCN
    domain_training.py      # domain-balanced batches and GroupDRO
    personal_memory.py      # fast/slow committed and candidate states

scripts/
  build_research_dataset_v2.py
  audit_domain_shift.py
  train_gasi.py
  evaluate_gasi.py

config/
  gasi.yaml
```

The uncertainty/abstention path is implemented in `models/gasi.py`, while the
domain and adaptation protocols are explicit executable scripts plus pytest
coverage rather than separate `eval/` modules.

### 10.1 Interface changes

Do not replace the canonical 18-feature service immediately. Introduce a versioned model contract:

```text
model_contract: gasi_v2
input_rate_hz: 1
token_seconds: 5
context_seconds: 300
modalities: [hr, gsr, temperature]
outputs: [p_stress, label, uncertainty, quality, adaptation_state]
```

The calibrated v1 Personalized Extra Trees classifier remains the deployment
default until GASI passes parity, latency, migration, and rollback tests.

### 10.2 Persistent adaptation state

Store per-user state separately from the global model artifact:

- schema/model version;
- committed fast and slow memories;
- candidate memory and validation age;
- quality summary;
- last safe update time; and
- rollback/audit counters.

Encrypt or otherwise protect this physiological state, define retention rules, and never mix it into another user's state.

### 10.3 Test requirements

Add tests for:

- identical offline/live tokenization;
- causal behavior with no future samples;
- missing or invalid modality masks;
- low-quality windows freezing adaptation;
- disagreement producing `uncertain`;
- candidate commit after a clean horizon;
- rollback after a stress/fault sequence;
- model/state version incompatibility;
- session reset behavior;
- deterministic fold construction; and
- no held-out subject/domain entering preprocessing.

## 11. Phased execution plan

### Phase 0 — Establish trustworthy baselines

1. Check in a script that reproduces the domain diagnostic.
2. Run all current models under identical nested protocols.
3. Produce feature-by-dataset plots and dataset-predictability tests.
4. Audit HR reconstruction and remove invalid HRV terminology.

**Exit condition:** one signed result manifest contains dataset hashes, code revision, folds, parameters, and all baseline metrics.

### Phase 1 — Data and quality layer

1. Build v2 5-second tokens with domain metadata.
2. Implement modality-specific quality scores.
3. Add corruption fixtures and quality tests.
4. Validate offline/live parity on recorded hardware streams.

**Exit condition:** all quality behavior is deterministic, documented, and independent of class labels.

### Phase 2 — Global temporal anchor

1. Implement a small TCN.
2. Compare ERM, domain-balanced ERM, and GroupDRO.
3. Calibrate probabilities inside nested folds.
4. Select the smallest model within the confidence interval of the best validation result.

**Exit condition:** the anchor improves at least one preregistered cross-domain result without degrading the main within-domain result beyond the allowed margin.

### Phase 3 — Guarded personalization

1. Add fast/slow memories and residual expert.
2. Add candidate quarantine, validation, commit, and rollback.
3. Simulate stress-during-calibration, contact loss, drift, and abrupt artifacts.
4. Run every adaptation ablation.

**Exit condition:** guarded adaptation improves new-user results and has fewer contamination failures than immediate updating.

### Phase 4 — Actual-hardware study

1. Finalize ethics and data-management approval.
2. Freeze the protocol and model before the held-out test.
3. Collect multiple-subject device data.
4. Evaluate once on the locked external set.

**Exit condition:** complete participant-level results, confidence intervals, failures, and device-performance measurements are available.

### Phase 5 — Patent decision and publication

1. Prepare an invention disclosure focused on the guarded state-transition mechanism and technical effect.
2. Conduct professional patent and non-patent prior-art searches.
3. Decide inventorship and ownership with the institution.
4. File before any paper, preprint, public demonstration, thesis upload, or public repository disclosure if counsel recommends filing.
5. Submit the paper with code, folds, manifests, and appropriate de-identified data documentation after the filing decision.

## 12. Patent-aware assessment

### 12.1 Crowded areas

A preliminary search found existing patents covering wearable stress inference from combinations of PPG/heart rate, GSR/EDA, temperature, personal baselines, calibration, and interventions. Examples include [WO2020257351A1](https://patents.google.com/patent/WO2020257351A1/en), [US20250064367A1](https://patents.google.com/patent/US20250064367A1/en), [US9801553B2](https://patents.google.com/patent/US9801553B2/en), and [US20220361789A1](https://patents.google.com/patent/US20220361789A1/en).

Therefore, the following are unlikely to be adequate novelty statements by themselves:

- HR + GSR + temperature for stress detection;
- machine learning for wearable stress detection;
- a user resting baseline;
- temperature compensation of GSR;
- multimodal attention, a Transformer, or graph fusion;
- probability uncertainty; or
- updating a model for one person.

### 12.2 Candidate invention disclosure

The disclosure to discuss with patent counsel should be narrowly technical:

**Problem:** online personal adaptation can corrupt a wearable's physiological baseline when stress, sensor faults, or domain shift are mistaken for a new normal.

**Proposed mechanism:**

1. a frozen domain-robust anchor and a personal residual expert produce parallel estimates;
2. modality quality, predictive uncertainty, and anchor/expert disagreement jointly control adaptation eligibility;
3. fast and slow baseline states are separately maintained;
4. an eligible update enters a candidate state rather than the committed state;
5. future causal observations validate the candidate over a defined horizon;
6. the candidate is committed only when consistency conditions hold; otherwise the system rolls back; and
7. the system returns an uncertain state and freezes adaptation during unsafe periods.

**Proposed technical effect:** reduced corruption of stored physiological reference state, fewer unstable classification transitions, and more reliable operation under contact faults, person shift, and device/domain shift.

The exact state machine, quality calculations, validation rule, rollback condition, and measured technical effect should be documented with diagrams and experiments. Do not attempt to broaden the description by hiding known prior art.

### 12.3 Patent actions before publication

The [WIPO patent FAQ](https://www.wipo.int/en/web/patents/faq_patents) explains that public disclosure before filing can become prior art, while rules and limited grace periods differ by jurisdiction. The [Indian Patent Office patent basics](https://ipindia.gov.in/pages/patents/learn/basics-of-patents) describes novelty, inventive step, and industrial applicability as core requirements. The official [USPTO Patent Public Search](https://www.uspto.gov/patents/search/patent-public-search) is one search tool, but a search of patent titles alone is not sufficient.

Before disclosure:

- keep dated design notes and experiment records;
- identify every person who contributed to the claimed mechanism;
- check university/employer ownership obligations;
- search patent claims and non-patent literature, including synonyms;
- have a qualified patent professional assess novelty, inventive step/non-obviousness, enablement, claim scope, and filing countries; and
- file first if that is the advised strategy.

No sentence in this document should be used to claim that a patent will be granted.

## 13. Paper positioning

### Possible title

**Reliable Cross-Domain Wearable Stress Detection through Quality Gating and Rollback-Protected Personal Adaptation**

### Proposed contributions

1. evidence that heterogeneous HR preprocessing can create misleading source-specific signals in combined wearable stress datasets;
2. a quality-aware domain-robust causal model restricted to sensors available in the project device;
3. a guarded two-timescale personalization state machine with candidate validation and rollback;
4. an evaluation spanning subject, dataset, stressor, signal-quality, and actual-device shifts; and
5. reproducible fold manifests, ablations, calibration results, and deployment measurements.

The paper should not claim that temporal modeling, uncertainty, personalization, or domain invariance was invented here. HHISS already investigates heterogeneous/invariant stress sensing, and recent work already studies multimodal temporal and uncertainty-aware models. The contribution must be the precise guarded-adaptation mechanism plus strong evidence under the project's constrained hardware setting.

## 14. Relevant research used to shape this plan

- Schmidt et al., [Introducing WESAD, a Multimodal Dataset for Wearable Stress and Affect Detection](https://doi.org/10.1145/3242969.3242985). Its strong within-dataset result is useful context, but it is not directly comparable unless preprocessing and validation protocols match.
- Kalimeri et al., [Human Heterogeneity Invariant Stress Sensing](https://arxiv.org/abs/2506.02256), also available through [DOI 10.1145/3749465](https://doi.org/10.1145/3749465). HHISS already targets person heterogeneity and cross-domain generalization, so a generic invariance claim would not be new.
- Gjoreski et al., [Machine Learning and End-to-End Deep Learning for the Detection of Chronic Stress Using a Wearable: A Reproducibility Study](https://doi.org/10.1145/3432220). This work highlights reproducibility, cross-study behavior, and the importance of temporal characteristics.
- [Machine learning-based automatic stress detection: Performance and generalization across datasets](https://doi.org/10.1016/j.smhl.2026.100693). This 2026 cross-dataset study reports substantial deterioration outside the training dataset and motivates explicit transfer evaluation.
- [Challenges in wearable stress monitoring](https://www.nature.com/articles/s41746-024-01129-1). This review discusses heterogeneity, confounding, signal noise, and label limitations.
- [Stressor type affects cross-dataset generalizability](https://doi.org/10.1145/3678957.3685738). This supports leave-one-stressor-out evaluation instead of treating all stress tasks as equivalent.

## 15. Final decision

Keep the current four classifiers, soft voting, and stacking as rigorous baselines. Build the paper and possible invention around **cross-domain reliability and guarded personal adaptation**, with the following priority order:

1. fix and measure the source/preprocessing mismatch;
2. establish reproducible current baselines;
3. add quality-aware temporal domain-robust inference;
4. implement candidate baseline updates with commit/rollback;
5. validate on genuinely unseen datasets, stressors, people, and the actual hardware; and
6. make the patent filing decision before public disclosure.

This path is more technically defensible than adding another classifier, directly addresses the weakest current evidence, and creates a concrete mechanism that can be experimentally ablated and discussed with patent counsel.
