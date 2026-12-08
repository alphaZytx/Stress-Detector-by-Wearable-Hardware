# Known Limitations

Honest record of what does **not** work cleanly, gathered during Phase 4.3
end-to-end testing. A viva examiner asking "what if X" should get a documented
answer here rather than a surprise. Items are grouped: ✅ verified-good,
⚠️ limitation (documented, not fixed), 🔧 fixed during 4.3.

## Connection / reconnection

- ✅ **Backend restart mid-session.** Killing the backend during a live session
  escalates the connection pill `Connected → Reconnecting… → Disconnected` (after
  a 5 s grace), and on backend restart it returns to `Connected` automatically
  (WebSocket exponential backoff, 1→30 s). Verified: `tests/e2e_reconnect.mjs`.
- ⚠️ **Recording state is lost on page refresh (mid-session).** The recording
  store (`useRecording`) is in-memory (not persisted). The **backend** keeps the
  session active (`runtime._active_session`), but after a refresh the UI shows
  "Start recording" again and can't Stop the still-active session from the button.
  There is no `GET /session/active` endpoint to rehydrate. **Workaround:** the
  session is still recorded correctly server-side and appears in History; to end
  it, start+stop a new session (stop targets the active session) or restart the
  backend. **Future:** add `GET /session/active` and rehydrate the store on load.
- ⚠️ **Slow network (WS throttled to slow-3G).** Gauges update late and in bursts
  but the dashboard does not crash; rAF easing keeps the UI responsive. Not a
  show-stopper for the demo (local loopback), documented for completeness.

## Authentication

- ✅ **Invalid / expired token.** A bad or expired JWT in `localStorage` is
  rejected: `ProtectedRoute` (client-side expiry decode) redirects to `/login`,
  and the WS closes with code 4401 (terminal, no reconnect loop). REST returns
  401 for an invalid token. Verified: `tests/e2e_failure_modes.mjs` + API probe.
- ⚠️ **No production auth hardening.** JWT secret falls back to a dev value with
  a loud warning if `STRESS_JWT_SECRET` is unset; no refresh tokens, rate
  limiting, password-strength rules, or HTTPS enforcement. Acceptable for a viva
  demo on localhost; **not** production-ready. (Pre-existing, documented since 3.0.)

## Empty / edge states

- ✅ **Brand-new user.** `/history` shows a deliberate empty state ("No sessions
  yet" + CTA); `/settings` shows "Not calibrated". Verified: `e2e_failure_modes.mjs`.
- ✅ **Nonexistent session detail.** `/history/<bad-id>` renders a graceful
  "Failed to load session." message (export 404 → query error), no crash/blank.
- ✅ **Demo mode.** Toggling demo mode replays the canned session; recording is
  disabled and the pill shows "Demo mode" (see Phase 4.4).

## Bug sweep (4.3.c)

- ✅ **Double registration (same email).** Second `POST /auth/register` returns
  409, surfaced as a form error - one user created, not two. (API probe.)
- ✅ **Double "Start recording".** `useRecording` sets a `busy` flag for the
  duration of the start mutation, so a rapid second start is ignored - one
  session is created.
- ✅ **Nonexistent session export.** `GET /session/<bad>/export` → 404 (unit +
  API). `DELETE` of a missing/already-deleted session → 404.
- ⚠️ **Long labels / notes / display names.** Session-card title and notes use
  `truncate` (single-line ellipsis) and the card grid is fixed-width, so very
  long values clip rather than overflow the layout. Extremely long unbroken
  strings (no spaces) in notes rely on truncation; no hard `max-length` is
  enforced on the inputs. Cosmetic, not breaking.
- ⚠️ **Light mode.** A light theme exists via CSS-var tokens and the theme toggle.
  The neo-brutalist redesign was tuned primarily in its default palette; light
  mode renders correctly but has had less visual QA. No layout breakage observed.

## Data / model

- ⚠️ **95.74% is a calibrated WESAD result, not guaranteed wearable
  accuracy.** It comes from nested LOSO over 15 public-dataset subjects after a
  labelled 120-second resting calibration. Calibration windows were excluded
  from scoring. Hardware/device validation is still required.

- ⚠️ **GASI v1 is evaluated on one fixed 12-subject validation split, not a
  final nested publication protocol.** These subjects are disjoint from model
  fitting, but the split influences early stopping and temperature calibration;
  it is not an untouched test set. The frozen anchor achieved macro-F1 about
  0.707. More folds and confidence intervals are still required.
- ⚠️ **Selective scores require coverage.** The guarded calibration proxy
  achieved macro-F1 about 0.843 only on approximately 59.3% accepted samples;
  the remaining predictions were abstained. Never report that value without
  coverage or as full-dataset accuracy.
- ⚠️ **Dataset source remains strongly identifiable.** A subject-grouped audit
  predicts WESAD versus HHISS with AUROC about 0.999 from current GASI inputs.
  Unitless features reduce unit dependence but do not remove device and
  preprocessing signatures.
- ⚠️ **GASI remains experimental rather than the deployment default.**
  Its present combined WESAD+HHISS evidence is below the calibrated WESAD
  model, so replacing the primary model would reduce verified accuracy.
- ⚠️ **Cross-device transfer remains unverified.** Public-dataset sensor type,
  placement, units, motion, contact quality, and GSR polarity may differ from
  the physical wearable.
- ⚠️ **Guarded calibration is not external validation.** The offline proxy uses
  each held-out subject's first labelled baseline interval. Real project-device
  calibration, drift, motion, and contact failures still require a locked
  multi-subject hardware study.

## Ensemble / multi-model

- ⚠️ **No ensemble improvement is currently demonstrated for WESAD+HHISS.**
  Compare base models and ensembles with nested subject-held-out evaluation.
- ⚠️ **No post-hoc probability calibration.** Raw `predict_proba()` outputs are
  averaged, but tree and margin models are not calibrated the same way. Any
  calibrator must be fitted inside the training folds only.
- ⚠️ **Threshold never tuned.** Stays at the application's existing
  `P(stress) ≥ 0.5` for every model.
- ⚠️ **Hyperparameter approximation inside folds.** Within an outer LOSO fold,
  hyperparameters chosen on the training subjects are reused by that fold's OOF
  clones. Selection information moves inside the training portion; it never
  reaches the held-out subject. Documented rather than hidden.
- ⚠️ **xgboost is an extra native dependency** (needs `libomp` on macOS). It is
  imported lazily, so the service still starts on the SVM baseline without it -
  but an ensemble artifact cannot be unpickled without it installed, and the
  loader says so explicitly rather than failing obscurely.
