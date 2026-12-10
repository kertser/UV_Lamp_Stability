# Analysis methodology and limitations

## Data handling

The importer reads CSV (delimiter sniffing, UTF-8/Windows encodings, decimal comma) and the first worksheet of XLSX workbooks. Headers are mapped through a small alias set; original column names and the source SHA-256 are retained in the analysis result. Invalid timestamps and missing lamp IDs are skipped and counted. Duplicate lamp/timestamp rows are retained and explicitly reported, rather than silently discarded.

## Time and operating state

Records are grouped by their local `Lamp-Id`, sorted by timestamp, and use each lamp's measured electrical kW as the primary operating-state evidence. Positive current together with positive voltage is a fallback. Recorded age is supplementary only. Operating time is integrated over intervals of at most 20 minutes: intervals with both endpoints on count fully, intervals spanning a state transition count half, and longer gaps are excluded. This is a conservative convention, not a measurement of unobserved operation. Full-power time uses ±3% of operator-supplied rated kW when present; otherwise, the median positive measured kW is used as a clearly provisional reference.

The first-record physical age is unknown unless the operator supplies it. Do not copy the recorded age counter into this field without verifying lamp history. The reconstructed time origin is the first record, not necessarily lamp ignition.

## Optical and electrical screening

UVIS is corrected using the configurable default 4 mA offset, then normalized to the first informative full-power point. Only in-range positive corrected signals contribute to relative trend calculations; original readings remain available in the results. Values above 20 mA are considered outside the provisional range; values in 18–20 mA generate a warning. A flat trace is not automatically rejected, but near-upper-range flat signals are flagged as possibly saturated. Optional UVTS readings are reported as supplementary channel availability only; this version does not claim independent attribution of UVIS/UVTS divergences.

The analyzer also flags persistent local UVIS steps of at least 15% across adjacent six-sample windows. These are hypotheses, not confirmed calibration events; likely causes cannot be identified from UVIS alone. Charts break at the flagged timestamp, and a recent step makes the stabilization result indeterminate.

Electrical summaries include robust power variability and medians for current and voltage. Housing temperature, flow, UVT, and dose are not predictive features in this version. No unsupported optical power compensation is attempted.

## Stabilization assessment

**Why a rate criterion.** A burn-in curve that "looks flat" on a full-scale plot can still be losing several percent per 100 h, and a robust slope on 0.1 mA–quantized data often collapses to exactly zero. The engine (`lamp_qa/stability.py`) therefore judges stabilization on the *measured loss rate of the current regime and its uncertainty*, not on visual flatness or total change.

**Reference rates.** The lifetime-compatible rate is `k = -ln(0.8)/4000 h = 0.558 %/100 h`. The default stabilization limit is `L = 2 %/100 h` (≈1 % per 48 h, ≈3.6 k). This is a *burn-in* criterion: it states that the fast burn-in transient is over and the lamp has entered a slow regime. It is deliberately not the lifetime rate: with UVIS logged in 0.1 mA steps (≈1 % of signal) a 48–80 h window cannot resolve 0.56 %/100 h, so a lifetime-rate criterion would make every lamp "indeterminate". Whether the stable regime is slow enough for 4,000 h is reported separately as optical life (below).

**Why the regime, not the latest 48 h.** A fixed latest window on a staircase signal mostly measures where the last 0.1 mA step happened to fall (rates of ±5 %/100 h with ±10 %/100 h intervals on a lamp that is physically flat). Using a fixed early window misses late changes. The engine therefore locates the *current stable regime* and measures its rate over its full length.

**Procedure** (final segment after the last unexplained optical discontinuity, informative full-power readings only):

1. Hourly medians of corrected UVIS (≥3 readings per hour); p10–p90 bands retained for display.
2. Window rate: OLS of `ln(UVIS)` on time. The 95 % interval uses Student-t, is inflated for lag-1 autocorrelation of residuals, and includes a quantization floor `(resolution/signal)/span/√3` (one unresolved logging step cannot be excluded).
3. Regime detection: candidate change points every 2 h (≥12 h before, ≥ window after) are ranked by the residual sum of squares of a continuous two-slope log fit. A change point is accepted when the rates before and after differ by more than `0.5·L` beyond the combined 95 % half-widths (quantization floor always applied). Detection is repeated after each accepted change point; the regime is the data after the last one. The start is then extended backwards in 6 h blocks (≤24 h) while block medians stay within half a logging step of the regime line. If the regime is shorter than the window, or is less precise than the latest window, the latest window is used instead.
4. Trend models on the whole segment — constant, linear, transient-to-plateau `c0 + c1·e^(−t/τ)`, transient + persistent aging `+ c2·t` — selected by AICc with a 120-sample block bootstrap. They are used for projections of lamps that are not yet stable and only when consistent with the measured regime rate; they never override a measured stable regime.
5. Operator override: a manual start (UI chart selection, or `metadata.assessment_start_hours = {lamp_id: hours}`) replaces the automatic regime start; the window always ends at the latest data. Overrides are recorded in the result and reports.

**Decision variables** (regime rate `r` with 95 % interval):

- `point_ok`: `|r| ≤ L`; `resolvable`: half-width ≤ 2L.
- `recent_ok`: the latest window does not contradict the regime (its interval is not entirely beyond ±L, and its point estimate is within ±L unless it is unresolvable).
- `transient_ok`: no identifiable burn-in transient (well-determined τ) remaining above the residual-transient limit.
- Compliance must have lasted window + confirmation (default 48 + 24 = 72 h).

| Verdict | Condition |
|---|---|
| `STABILIZED` / `STABLE FROM START` | `point_ok`, `resolvable`, `recent_ok`, `transient_ok`, and confirmed duration. "From start" = regime starts within 12 h of the record. |
| `STABILIZING` | Loss exceeds the limit but is significantly decelerating or a consistent model projects compliance (projected time and additional hours reported), or compliant but not yet confirmed. |
| `NOT STABILIZED` | Loss (or increase) clearly beyond the limit without deceleration, or persistent aging above the limit. |
| `INDETERMINATE` | Unreliable sensor, too-short segment, or interval half-width > 2L. |

The point estimate (not the full interval) is compared with `L`; the resolvability requirement (half-width ≤ 2L) prevents an uninformative interval from passing. This avoids the opposite failure mode in which 0.1 mA quantization alone makes compliance impossible to demonstrate even for physically flat lamps.

## Optical life and MTBF

Two distinct quantities are reported.

**Optical life L80 (internal MTBF surrogate).** For a stabilized lamp, `L80 = -ln(0.8)/k_regime`, with a 95 % range from the regime-rate interval; retention at 500/1,000/2,000/4,000 h is tabulated (expected and 95 % worst case). Service-life verdict: `YES` if the 95 % lower L80 bound ≥ 4,000 h, `NO` if the upper bound < 4,000 h, otherwise `UNDETERMINED`. When no loss is resolved the result is a lower bound only ("≥ … h"), never infinite. For lamps that are not stabilized the same figure is shown as *informative only* (pessimistic). Confidence is always LOW: it extrapolates a short-window rate far beyond the record and cannot separate lamp aging from sensor or sleeve drift.

**Statistical MTBF (catastrophic failure).** With zero failures in `T` test hours, the exponential-model lower bound is `MTBF ≥ T / -ln(1 − CL)` (60 % and 90 % confidence) per lamp and for the file's total lamp-hours. Burn-in tests are far too short to demonstrate a meaningful MTBF; fleet/field failure data are required.

## Lifetime projection

The reference service target is 80% retention after 4,000 service hours, equivalent to `-ln(0.8)/4000 = 5.5785888e-5 h⁻¹` under constant exponential degradation. By default, the application reports `NOT ESTIMABLE`. A conditional, low-confidence exponential trend is calculated only for `STABILIZED` lamps with operator-confirmed initial age, verified calibration, at least ten in-range points, and at least 48 h of post-burn-in observation. The point estimate is not validated against future lamp performance and does not include calibrated prediction intervals. A flat signal is not converted into infinite lifetime. This remains a deliberately conservative screen.

The current detectability guard requires the fitted post-burn-in change to exceed one estimated recorded UVIS increment over the observed interval. This is only a minimum quantization check: it does not estimate autocorrelation, sensor accuracy, offset drift, or systematic calibration uncertainty, so it is not a full uncertainty analysis.

The analyzer does not distinguish lamp aging from sensor gain drift, mirror/waveguide degradation, or other optical-path changes using UVIS alone. Calibration epochs are not automatically stitched. No historical priors or production machine-learning model are used.

## QA result dimensions

`HOLD / EXTEND TEST` is used for suspected sensor faults, `STABILIZING` and `NOT STABILIZED`. `INSUFFICIENT DATA` marks an indeterminate stabilization assessment. Otherwise, the result is `CONDITIONAL PASS`; this does not assert absolute UV output compliance or long-term lifetime qualification. There is no single aggregate lamp-quality score.

## Verification boundaries

The tests cover parser behavior, representative counter resets, electrical time integration, out-of-range optical signals, conservative lifetime withholding, stabilization verdicts on synthetic burn-in curves (transient + ongoing aging must not pass, a true plateau must pass, a converging transient yields a projection, coarse quantization makes a tight limit indeterminate, a flat long record is stable from start, manual windows are applied and validated, reliability bounds are finite), 4.xlsx passes and 1–3.csv do not, report package validity, and ingestion of all supplied files. Synthetic checks verify software behavior, not physical validity. The supplied short tests do not provide ground truth for long-term lifetime, sensor drift, or calibration accuracy.
