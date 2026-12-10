# SOFTWARE DEVELOPMENT SPECIFICATION
## UV Lamp QA, Burn-in Analysis & Lifetime Prediction System
### Atlantium Technologies — Physics & Quality Assurance

## 1. Project objective

Develop a complete, professional web application for automated quality assessment of Medium Pressure (MP) UV lamps based on experimental reactor operating-history data.

The application shall:

- Import experimental CSV files.
- Automatically identify relevant data channels.
- Detect technical personnel errors and unreliable measurements.
- Reconstruct actual lamp operating time.
- Analyze electrical and optical behavior.
- Characterize the initial burn-in process.
- Determine whether the lamp has reached stabilization.
- Predict post-burn-in optical degradation and expected optical lifetime.
- Compare lamps sampled from the same manufacturing batch.
- Generate professional engineering reports with graphs, tables, conclusions and recommendations.
- Maintain a historical database for future statistical and machine-learning analysis.

The application must be scientifically defensible, explainable, reproducible and convenient for routine laboratory QA.

Design the system for imperfect real-world experimental data rather than ideal laboratory conditions.

The application must not require technical personnel to select mathematical models, understand statistical methods or manually process experimental data.

Prioritize physical correctness, robust analysis, usability and transparency over unnecessary algorithmic complexity.

## 2. Physical background and QA objectives

Typically, two MP UV lamps are sampled from each manufacturing batch.

The lamps are operated at 100% rated electrical power for approximately 100 hours or longer.

The lamp lifecycle shall be divided into two distinct periods.

### Phase A — Initial burn-in

Nominal duration: 100 actual operating hours.

During this period, various physical processes may occur inside the lamp, including initial material conditioning, electrode stabilization, changes in plasma behavior and redistribution of lamp components.

These processes may cause significant changes in measured optical intensity.

Typical behavior may include:

- Rapid initial optical degradation followed by stabilization.
- Slow initial optical degradation.
- Initial optical increase followed by a decrease.
- Nonmonotonic optical behavior.
- Practically constant optical output from the beginning of operation.
- Continued optical degradation beyond the nominal 100-hour burn-in period.

Do not assume that all lamps must exhibit an initial optical decrease.

Some high-quality lamps may show very little measurable burn-in degradation.

Do not penalize such lamps merely because their burn-in curve is flat.

However, investigate whether apparent stability is caused by sensor saturation, insufficient resolution or other measurement limitations.

The lamps are manufactured using processes that include substantial manual assembly. Significant lamp-to-lamp variability may therefore occur, including within the same manufacturing batch.

Do not impose a universal burn-in curve on all lamps.

### Phase B — Normal service life

After the nominal 100-hour burn-in period and confirmation of sufficient stabilization, the optical sensors are normally recalibrated and the service-life reference is established.

The engineering objective is to retain at least 80% of the stabilized UV output after 4,000 additional operating hours at 100% rated electrical power.

Default configuration:

- Nominal burn-in duration: 100 operating hours.
- Nominal service lifetime: 4,000 additional operating hours.
- Minimum optical retention: 80%.
- Maximum post-burn-in optical degradation: 20%.
- Nominal total physical lamp age at the lifetime target: 4,100 hours.

Keep these values configurable.

If actual stabilization occurs later than 100 hours, report failure to meet the nominal burn-in requirement separately.

Do not silently move the contractual reference or target to a later age to obtain a more favorable result.

Allow alternative engineering scenarios based on the actual stabilization age, but clearly distinguish them from the nominal QA requirement.

The application shall distinguish:

- Burn-in performance.
- Stabilization performance.
- Post-burn-in optical degradation.
- Optical lifetime, L80.
- Actual lamp failure reliability, MTBF/MTTF.

A short burn-in test cannot statistically demonstrate a 4,000-hour MTBF.

Do not describe optical lifetime projections as verified MTBF.

## 3. Real-world operator errors

The application must explicitly account for errors and inconsistencies introduced by technical personnel.

Expected situations include:

- Lamp operating-hour counters are not reset when new lamps are installed.
- Data recording starts before or after lamp ignition.
- Data recording begins after some burn-in has already occurred.
- Lamp age counters are reset during an existing test.
- Two lamps begin operating at different times.
- Sensors are not calibrated before the test.
- Sensors are calibrated incorrectly.
- Sensor calibration changes during the test.
- A sensor operates close to saturation.
- Optional sensors are disconnected or unavailable.
- Incorrect channels are recorded.
- Lamp metadata or rated power is missing.
- A CSV file is accidentally saved as an Excel workbook.
- Logging stops and resumes during the test.
- A lamp is shut down and restarted.
- A lamp or sensor is replaced without an explicit recorded event.

The application shall detect suspicious situations, propose reasonable interpretations and request operator confirmation only where necessary.

Do not silently convert uncertain assumptions into established facts.

Provide an automatic analysis mode and an expert review mode.

All corrections and user overrides shall be recorded in an audit trail.

## 4. Reference datasets

The following real experimental files are provided:

- `1.csv`
- `2.csv`
- `3.csv`
- `4.xlsx`

Inspect all four files before implementation.

CSV is the primary production format.

The Excel file is not a separate measurement-system format. It represents a CSV-type dataset that was subsequently saved as an Excel workbook.

Support XLSX as an additional convenience.

Use these datasets for development, regression testing and end-to-end verification.

Important observed characteristics:

- Approximately five-minute sampling intervals.
- Multiple lamp records associated with identical timestamps.
- Nonzero initial lamp-age counters.
- Counter resets and shutdown events.
- Different electrical operating powers.
- Missing or noninformative UVTS channels.
- Optical signals of 0 mA, approximately 3.9–4 mA and 27.4 mA.
- Optical readings commonly quantized to 0.1 mA.
- Optical degradation despite stable electrical power.
- Nonmonotonic burn-in behavior.
- Extended stabilization periods.
- Constant temperature readings of 151°C in some reactor channels.

Do not hardcode analysis algorithms to the behavior of these four datasets.

Do not assign predetermined PASS or FAIL results without scientifically justified analysis.

## 5. Technology stack

Use the following architecture:

- Backend: Python 3.11+ and FastAPI.
- Frontend: React, TypeScript and Vite.
- Numerical processing: NumPy, Pandas and SciPy.
- Statistical analysis: Statsmodels.
- Change-point detection: Ruptures or equivalent.
- Interactive visualization: Plotly.
- Database: SQLite.
- Large processed datasets: Parquet, where appropriate.
- Report generation: python-docx and reliable PDF export.
- Testing: Pytest and Playwright.
- Deployment: Docker Compose and native local deployment.

Use CPU-based computation. GPU acceleration is not required.

No paid APIs, external LLMs, cloud services or Internet connectivity shall be required for routine operation.

Keep the scientific analysis engine independent of the frontend, database and API.

Provide a CLI for automated batch processing and report generation.

## 6. Data ingestion and relevant parameters

Recognize the existing measurement schema:

```
Date
UVT [%]
Power [%]
Flow [m3/h]
Dose [mj/cm2]
Temperature [C]
Lamp-Id
Lamp-Status [%]
Lamp-Age [Hr]
Lamp-UVIS [mA]
Lamp-UVTSA [mA]
Lamp-UVTA [%]
Lamp-UVTSB [mA]
Lamp-UVTB [%]
Lamp-Current [A]
Lamp-Voltage [Volt]
Lamp-kW [kW]
Lamp-Temperature [C]
```

Support column aliases and configurable mappings.

### Primary parameters

- Date.
- Lamp-Id.
- Lamp-UVIS.
- Lamp-kW.
- Lamp-Current.
- Lamp-Voltage.

### Supplementary parameters

- Lamp-Age.
- Power setpoint.
- Lamp-UVTSA.
- Lamp-UVTSB.
- UVT.
- Lamp-UVTA and Lamp-UVTB, where their meaning is known.

### Environmental and diagnostic parameters

- Flow.
- Water or reactor temperature.
- Lamp-Temperature, interpreted as reactor housing temperature.

### Parameters excluded from the main prediction model

- Dose.
- Lamp-Status, unless its calculation and physical meaning are documented.
- Redundant derived variables.
- Noninformative or invalid channels.

Do not automatically use all available columns as predictive features.

Retain all original data for traceability.

Implement:

- Automatic delimiter and encoding detection.
- Decimal separator detection.
- Day-first date parsing.
- Native Excel datetime handling.
- Duplicate timestamp detection per lamp.
- Contradictory record detection.
- Missing-value handling.
- Numeric and unit validation.
- Chronological sorting.
- Irregular sampling detection.
- Automatic column mapping.
- Manual mapping when automatic detection fails.

Preserve the original uploaded files without modification.

## 7. Lamp and project identification

Each test project shall support the following metadata:

- Batch ID.
- Manufacturer.
- Lamp model.
- Physical lamp serial number.
- Reactor ID.
- Reactor channel ID.
- Rated electrical power.
- Rated voltage and current, if available.
- Operator.
- Test date.
- Initial lamp age, if known.
- Installation or replacement events.
- Calibration information.
- Maintenance events.
- Test notes.

Provide reusable lamp-type and reactor profiles.

Lamp-Id in the source file is a local reactor channel identifier, not a globally unique physical lamp identifier.

Do not automatically assume that Lamp-Id 1 in two different files represents the same physical lamp.

Support one, two or more lamps per project.

Allow multiple files to represent continuous recording of the same test, but require confirmation when physical lamp identity is ambiguous.

## 8. Reconstruction of actual operating time

Maintain separate time coordinates:

1. Calendar time.
2. Elapsed recording time.
3. Accumulated actual lamp operating time.
4. Accumulated full-power operating time.
5. Physical lamp age, when known.
6. Service operating time after burn-in.

Lamp-Age shall be treated as supplementary evidence, not as an authoritative time coordinate.

Determine lamp operating state primarily from individual electrical power, current and voltage.

Do not rely exclusively on the common reactor Power setpoint or Lamp-Status.

Implement detection of:

- Lamp ignition.
- Lamp shutdown.
- Warm-up.
- Restart.
- Power transition.
- Counter reset.
- Logging interruption.
- Potential lamp replacement.

Calculate operating hours using timestamp-based integration.

Use a documented convention for intervals containing on/off transitions.

Do not automatically count long logging gaps as operating time.

Where operation during a gap cannot be established, report operating-time uncertainty.

Use age-counter changes as supporting evidence.

Provide three initial-age interpretation modes:

### Mode A — New lamp

The operator confirms that the lamp is new, even if the recorded age counter is nonzero.

Reconstruct operating age from confirmed test start or ignition.

### Mode B — Previously operated lamp

Use a confirmed initial physical lamp age.

### Mode C — Unknown lamp age

Analyze relative recorded operating time without claiming that physical lamp age is known.

Never infer that a lamp is new merely because a counter was reset.

Never infer that the physical lamp age equals zero at the first recorded row.

When ignition is absent from the recording, flag the missing initial operating history.

For burn-in qualification, distinguish actual lamp operating time from time spent at the required full-power operating condition.

Do not automatically convert reduced-power operation into equivalent full-power aging hours without a validated aging model.

The default QA workflow shall assume that the intended test condition is continuous operation at rated electrical power, but deviations must be measured and reported.

## 9. Operating-condition validation

Determine whether each lamp is operating close to its rated electrical power.

Use lamp-type-specific rated power when available.

If rated power is unavailable, estimate a provisional nominal operating level from the dominant stable full-setpoint electrical regime.

Clearly label this estimate as inferred and not manufacturer-verified.

A 100% reactor setpoint does not prove that a lamp is operating at its rated power.

Detect and report:

- Electrical power variation.
- Electrical power drift.
- Voltage drift.
- Current drift.
- Unstable operating conditions.
- Shutdowns and restarts.
- Time outside the rated-power tolerance.
- Missing or inconsistent electrical readings.

Use configurable electrical tolerances.

An initial full-power tolerance of ±3% may be provided as a provisional engineering default.

Do not present provisional tolerances as approved manufacturer acceptance limits.

Exclude warm-up and power-transition intervals from steady-state degradation fitting.

Preserve these intervals for diagnostic analysis.

## 10. UV optical measurement model

Each lamp has a primary UVIS sensor.

UVIS observes plasma emission near the end of the lamp, slightly beyond the electrode, through a mirror or optical waveguide.

It provides a local relative optical measurement, normally expressed as a 4–20 mA signal.

The UVIS signal may depend on:

- Actual lamp optical output.
- Spatial plasma emission distribution.
- Lamp glass transmission.
- Mirror reflectivity.
- Waveguide transmission.
- Sensor gain and offset.
- Sensor alignment.
- Sensor calibration.
- Measurement-system drift.
- Saturation and nonlinearity.

Use the following conceptual measurement model:

```
I_UVIS(t) =
    offset
    + sensor_gain(t)
    * lamp_UV_output(t)
    * local_emission_factor(t)
    * optical_path_transmission(t)
    + measurement_noise(t)
```

Do not claim that UVIS directly measures total lamp UV power.

Do not claim to uniquely distinguish lamp degradation from optical-path degradation using UVIS alone.

Rare unexpected optical-path degradation events, such as mirror damage or quartz waveguide solarization, must be considered as alternative explanations.

## 11. Sensor calibration, range and usability

Technical personnel may fail to calibrate optical sensors before the test.

A sensor may still be usable for relative trend analysis if its response is approximately linear, its gain is stable and it is operating within an informative range.

Distinguish:

- Sensor availability.
- Signal validity.
- Relative trend usability.
- Absolute calibration validity.
- Long-term sensor stability.

Support configurable:

- Nominal sensor range.
- Zero offset.
- Gain.
- Linear operating range.
- Upper warning region.
- Saturation limits.
- Known error codes.
- Measurement resolution.
- Calibration uncertainty.
- Long-term drift.

Initial provisional configuration:

```
Nominal lower limit:       4.0 mA
Nominal upper limit:      20.0 mA
Provisional zero offset:   4.0 mA
Upper warning region:     18.0–20.0 mA
```

The upper warning region is a configurable engineering precaution, not a verified universal sensor characteristic.

Replace provisional limits with actual sensor specifications when available.

Classify readings as:

- Valid.
- Valid with warnings.
- Near saturation.
- Saturated or outside calibrated range.
- Below measurement range.
- Disconnected or inactive.
- Noninformative.
- Unknown or requiring review.

Signals such as 27.4 mA shall be flagged as outside the nominal range unless a validated sensor configuration explicitly permits them.

Do not treat 0 mA as a physically meaningful optical intensity measurement.

Values near 4 mA may represent a legitimate zero optical signal, an inactive channel or insufficient optical sensitivity.

Use operating state and other evidence to distinguish these situations.

Do not automatically invalidate every constant signal.

A constant signal inside a verified linear range may represent a highly stable lamp or a signal that changes below the measurement resolution.

Conversely, a constant signal near the upper measurement limit may conceal real optical degradation.

Investigate saturation using:

- Signal level.
- Repeated maximum values.
- Quantization patterns.
- Response to ignition and shutdown.
- Response to power changes.
- Signal variability.
- Comparison with complementary sensors.

Do not reconstruct saturated optical values using arbitrary interpolation.

Treat saturated measurements as censored observations only if a validated clipping model is available.

Otherwise exclude them from quantitative trend fitting and clearly document the limitation.

## 12. Optical signal normalization

For a verified linear sensor:

```
S(t) = I(t) - I_zero

R(t) = S(t) / S_reference
```

Use the provisional 4 mA offset unless a verified configuration specifies a different value.

Clearly record whether the offset and linear response assumptions are verified.

Use valid lamp-off measurements as supplementary evidence for the dark-signal offset.

Do not infer sensor zero offset from disconnected channels reporting 0 mA.

Perform sensitivity analysis when the sensor offset is uncertain.

Do not calculate ratios using nonpositive or invalid corrected signals.

Always preserve and display original mA readings.

Provide different reference definitions for different analytical purposes:

- Initial informative burn-in reference.
- Nominal 100-hour reference.
- Confirmed stabilized reference.
- Post-calibration service reference.
- Latest valid measurement.

Use a robust reference estimate based on a configurable valid time window rather than a single noisy sample.

Do not use the latest measurement as a moving lifetime reference.

Do not redefine the baseline to conceal continuing degradation.

If the initial optical signal is saturated or otherwise invalid, report total burn-in loss as unknown or bounded rather than inventing a valid starting point.

## 13. Calibration epoch detection

Sensors may be recalibrated during or after the burn-in test.

Recalibration may change measured current without any change in physical lamp output.

Introduce the concept of a Calibration Epoch.

A Calibration Epoch is a continuous measurement period with reasonably consistent sensor response characteristics.

Detect potential epoch boundaries using:

- Persistent optical step changes.
- Changes in signal scale.
- Optical discontinuities without corresponding electrical changes.
- Sensor replacement or maintenance events.
- Operator-provided calibration records.
- Complementary optical measurements.

Calibration-event detection shall produce a hypothesis, not an automatically established fact.

Distinguish:

- Confirmed calibration event.
- Suspected calibration event.
- Suspected optical-path degradation.
- Possible physical lamp event.
- Unexplained signal discontinuity.

Analyze relative optical trends within individual calibration epochs.

Do not automatically stitch independent epochs into one continuous physical intensity curve.

Combine epochs quantitatively only if a defensible calibration transformation, independent reference or validated overlapping measurement is available.

When the relationship between epochs is unknown:

- Display separate normalized trends.
- Report the discontinuity.
- Preserve the uncertainty.
- Avoid unsupported estimates of optical loss across the boundary.

The application must also support tests where recalibration has not yet occurred or is not included in the uploaded data.

In such cases, distinguish an estimated stabilized physical reference from an actually measured post-calibration service reference.

## 14. Optional UVTS sensor analysis

UVTS is a complementary optical sensor observing the central lamp plasma region through a quartz sleeve and water.

UVTS may be:

- Available for both lamps.
- Available for only one lamp.
- Completely unavailable.
- Incorrectly calibrated.
- Saturated.
- Disconnected or noninformative.

Absence of UVTS shall not prevent analysis of valid UVIS data.

UVTS readings depend on:

- Lamp optical output.
- Central plasma emission.
- Quartz sleeve transmission.
- Water UV transmission.
- Sensor response.
- Optical geometry.

When UVTS is valid, use it as complementary evidence.

Analyze:

- Normalized UVIS and UVTS trends.
- Relative trend agreement.
- Signal divergence.
- UVIS/UVTS ratios.
- Correlated optical events.
- UVT stability.
- Common changes affecting both lamps.

Interpretation examples:

- UVIS and UVTS decrease similarly under stable operating conditions: consistent with general optical degradation.
- UVIS decreases while UVTS remains stable: possible UVIS optical-path degradation or local plasma emission changes.
- UVTS decreases while UVIS remains stable: possible water transmission changes, sleeve fouling or UVTS-related degradation.
- Both lamps show synchronized optical changes: possible common reactor-related or environmental disturbance.
- One lamp shows an abrupt isolated optical change: investigate lamp-specific or sensor-specific causes.

Do not treat these diagnostic patterns as unique proof of a physical failure mechanism.

Do not automatically average UVIS and UVTS.

Do not use the UVTS signal of one lamp as a replacement for the missing UVTS signal of another lamp.

If independent water UVT measurements and the effective optical path length are available, support approximate Beer–Lambert correction.

Do not correct UVTS using UVT calculated from the same UVIS and UVTS measurements.

Account for the broadband spectrum of MP lamps and label single-wavelength corrections as approximations.

When independent UVT measurements are unavailable, allow the operator to confirm whether water conditions were reasonably stable.

Unknown water transmission shall reduce confidence in UVTS-based conclusions.

## 15. Temperature, flow and other auxiliary parameters

Lamp-Temperature is reactor housing temperature, not the physical temperature of the lamp plasma, electrode or quartz bulb.

Do not use this parameter as a primary predictor of lamp aging.

Use it only for abnormal operating-condition diagnostics.

Suggested provisional thresholds:

```
Housing temperature warning:  50°C
Housing temperature alarm:    60°C
```

Keep these thresholds configurable.

Constant readings such as 151°C may represent invalid measurements, disconnected channels or controller-specific sentinel values.

Flag such values as suspicious and investigate them before classifying actual overheating.

Do not silently discard genuine high-temperature events.

Water temperature and flow are supplementary environmental parameters.

Use them to identify significant changes in operating or cooling conditions.

Do not automatically include them in the lifetime model.

Exclude Dose and redundant derived variables from the main analysis.

## 16. Data preprocessing and anomaly detection

Implement robust preprocessing suitable for noisy and imperfect experimental data.

Detect:

- Missing values.
- Invalid readings.
- Isolated spikes.
- Repeated maximum or minimum readings.
- Flatlined channels.
- Persistent step changes.
- Electrical regime transitions.
- Ignition and shutdown transients.
- Logging gaps.
- Potential sensor faults.
- Unexpected operating-condition changes.

Use robust rolling statistics, median absolute deviation and explainable change-point detection.

Handle zero MAD and strongly quantized signals explicitly.

Do not remove persistent degradation as an outlier.

Do not smooth away relevant physical events.

Do not automatically exclude a significant optical change merely because it reduces the goodness of fit.

Preserve:

- Original raw data.
- Flagged data.
- Analysis-eligible data.
- Excluded data and exclusion reasons.
- Aggregated data.
- Detected events.

Default modeling representation: hourly medians calculated from valid steady-state measurements.

Keep raw five-minute records for detailed visualization.

Track the actual operating-time coverage of every aggregation window.

Do not interpolate across major gaps for model fitting.

Allow configurable aggregation intervals and evaluate sensitivity to the aggregation choice.

## 17. Electrical analysis

Analyze each lamp independently.

Calculate:

- Mean and median electrical power.
- Mean and median current.
- Mean and median voltage.
- Standard deviation.
- Robust variability.
- Minimum and maximum.
- Percentiles.
- Relative variation.
- Rolling electrical statistics.
- Electrical drift rates.
- Number of ignitions.
- Shutdown duration.
- Valid full-power operating duration.

Investigate consistency between electrical power, voltage and current.

Do not assume that P = V × I is an exact identity for every AC lamp and ballast measurement convention.

Calculate an optional relative optical efficiency proxy:

```
Relative optical efficiency =
    (S / P) / (S_reference / P_reference)
```

This is not absolute electrical-to-UV conversion efficiency.

Use it as supplementary evidence.

Do not assume a universally linear relationship between UV output and electrical input power.

Only perform quantitative power compensation when a validated lamp-specific power-response characteristic exists.

## 18. Burn-in behavior classification

Classify observed optical behavior into interpretable categories.

Suggested classes:

- Stable from the beginning.
- Normal decreasing burn-in.
- Slow stabilization.
- Initial increase followed by stabilization.
- Nonmonotonic burn-in.
- Persistent degradation.
- Abrupt optical change.
- Apparent stability with possible sensor saturation.
- Measurement-system anomaly.
- Insufficient information.

Use classifications as engineering descriptions rather than automatically assigning quality judgments.

Do not require measurable initial optical degradation.

A lamp with no measurable initial degradation can be considered favorable if:

- The sensor is informative.
- Electrical operation is stable.
- The observed duration is sufficient.
- There is no evidence of saturation.
- There is no unresolved measurement anomaly.

However, distinguish measured stability from proof of negligible degradation.

Do not introduce a universal maximum allowed optical loss during burn-in unless such a requirement is provided in the lamp profile.

Report the measured initial loss and stabilized signal separately.

Do not infer that the absolute stabilized UV output is acceptable solely from a stable relative trend.

Absolute output qualification requires a suitable calibrated reference or lamp-specific acceptance criterion.

## 19. Mathematical stabilization and degradation models

Implement a modular candidate-model interface.

Each model shall provide:

- Parameter definitions.
- Initialization.
- Parameter bounds.
- Fitting.
- Prediction.
- Residual diagnostics.
- Parameter uncertainty.
- Physical validity checks.
- Identifiability diagnostics.

Implement at least the following models.

### Model 0 — Constant optical signal

```
S(t) = C
```

Required for lamps that exhibit practically no measurable burn-in degradation.

Use this as a legitimate candidate model.

A constant fitted signal must not imply infinite verified lamp lifetime.

### Model 1 — Single exponential burn-in

```
S(t) = S_inf + A * exp(-t / tau)
```

Suitable for characterization of the initial transient.

Allow positive or negative transient amplitude where physically meaningful.

Do not use the plateau of this model alone as evidence of negligible long-term aging.

### Model 2 — Burn-in with long-term exponential degradation

```
S(t) =
    S0
    * [1 + a * exp(-t / tau)]
    * exp(-k * t)
```

Parameters:

- S0: underlying optical scale.
- a: relative transient amplitude.
- tau: transient time constant.
- k: long-term degradation coefficient.

Separate the initial transient from slow aging.

### Model 3 — Multiple transient components

```
S(t) =
    S0
    * [1
       + a1 * exp(-t / tau1)
       + a2 * exp(-t / tau2)]
    * exp(-k * t)
```

Allow transient amplitudes with different signs to describe nonmonotonic behavior.

Use ordered time constants and physically meaningful constraints.

Do not use this model when the available data cannot identify its parameters.

### Model 4 — Local post-stabilization trend

```
log(S(t)) = c - k * t
```

Use robust regression over valid post-stabilization windows.

This model provides an independent estimate of the observed slow trend.

### Model 5 — Linear degradation

```
S(t) = C - b * t
```

Use as a local trend model and as a physically limited alternative forecasting scenario.

Do not permit negative physical UV output.

### Fitting requirements

Use:

- Robust nonlinear least squares.
- Robust linear regression.
- Multi-start initialization.
- Configurable physical bounds.
- Residual diagnostics.
- Parameter uncertainty estimation.

Detect:

- Nonconvergence.
- Poor parameter identifiability.
- Strong parameter correlation.
- Bound-constrained solutions.
- Ill-conditioned optimization.
- Physically invalid predictions.
- Excessive sensitivity to fitting windows.

Allow signed diagnostic slopes to identify increasing signals.

Do not interpret increasing optical signals as evidence of unlimited service life.

Do not use high-order polynomial extrapolation.

Do not extrapolate generic neural networks, random forests, boosting models or smoothing splines thousands of hours beyond the measurement interval.

## 20. Model evaluation

Compare candidate models using:

- MAE and RMSE.
- Robust residual metrics.
- Residual structure.
- Residual autocorrelation.
- Parameter uncertainty.
- Parameter identifiability.
- AICc/BIC where appropriate to the statistical assumptions.
- Time-ordered validation.
- Rolling-origin validation where sufficient data exist.
- Prediction of withheld end-of-test measurements.
- Sensitivity to the selected time window.
- Sensitivity to sensor calibration and data exclusions.

Do not select models solely by R².

Do not use random train/test splitting for time-series forecasting.

Prefer simpler identifiable models over unnecessary complexity.

Retain alternative plausible models to evaluate model-form uncertainty.

Explicitly evaluate whether the transient time constants and long-term degradation coefficient can be identified independently.

If the data cannot distinguish continued burn-in from slow aging, report this limitation.

Short-term validation does not establish the validity of extrapolation to 4,000 hours.

## 21. Stabilization assessment

Define stabilization as sufficient completion of the initial transient process under stable operating conditions.

Do not define stabilization as exactly zero optical degradation.

A stabilized lamp may still exhibit slow long-term aging.

Use configurable engineering defaults:

```
Nominal burn-in duration:          100 h
Short analysis window:              12 h
Primary analysis window:            24 h
Long trend analysis window:         48 h
Maximum residual burn-in:            1%
Maximum detrended optical
robust variability:                0.5%
Maximum electrical power
robust variability:                  1%
Minimum stability confirmation:     24 h
Minimum valid window coverage:      90%
```

These values are provisional engineering settings requiring historical validation.

Evaluate:

- Remaining transient amplitude.
- Transient-rate contribution.
- Long-term-rate contribution.
- Rolling optical variability.
- Local trend consistency.
- Electrical operating stability.
- Sensor informativeness.
- Recent unresolved change points.
- Parameter uncertainty.
- Available operating duration.

For multiple-transient models, evaluate individual remaining transient contributions as well as their combined effect.

Do not assume that cancellation between two transient components proves stabilization.

For a stable-from-start lamp, do not require successful identification of a nonzero burn-in time constant.

Return one of:

```
STABLE FROM START
STABILIZED
STABILIZING
NOT STABILIZED
INDETERMINATE
```

Report separately:

- Estimated onset of stabilization.
- Time at which stabilization was confirmed.
- Whether stabilization occurred by the nominal 100-hour target.
- Uncertainty of the stabilization time.
- Remaining estimated burn-in contribution.
- Stabilized optical reference.
- Measured burn-in loss, when identifiable.
- Predicted additional stabilization time, when estimable.

If the recording begins after the initial transient, current stable behavior may be identified, but the original stabilization time may remain unknown.

If physical lamp age is unknown, do not claim compliance with an absolute 100-hour requirement.

If confirmation requires measurements beyond 100 hours, distinguish the estimated stabilization onset from its later confirmation.

## 22. Lifetime prediction

The target is 4,000 hours of continuous service at rated electrical power after the nominal burn-in reference.

For exponential post-burn-in degradation:

```
R(u) = exp(-k * u)
```

Where:

- u is service operating time after the reference.
- k is the long-term degradation coefficient.

The nominal requirement is:

```
R(4000) >= 0.80
```

Therefore:

```
k_limit = -ln(0.80) / 4000

k_limit = 5.5785888e-5 1/h
```

Equivalent initial relative degradation rate:

```
Approximately 0.005579% per hour
```

Calculate:

- Predicted UV retention at 500 service hours.
- Predicted UV retention at 1,000 service hours.
- Predicted UV retention at 2,000 service hours.
- Predicted UV retention at 4,000 service hours.
- L90 service lifetime.
- L80 service lifetime.
- Corresponding total physical lamp age, when known.
- Remaining optical lifetime.
- Model-based uncertainty intervals.
- Forecast sensitivity to model and reference selection.

For an exponential degradation model:

```
L80_service = -ln(0.8) / k
```

For general models, determine threshold crossing numerically relative to the selected valid reference.

If the predicted threshold crossing is not identifiable, report an appropriate bounded, censored or indeterminate result.

Do not present infinity as a verified lifetime.

### Forecast modes

Implement three distinct forecast modes.

#### Mode A — Burn-in-only forecast

Available data primarily cover the initial 100 hours.

Estimate possible long-term behavior using candidate physical models.

Clearly label the results as conditional, unvalidated engineering extrapolations.

Do not claim that slow aging has been directly observed.

#### Mode B — Extended-test forecast

The dataset includes informative measurements after the burn-in period.

Estimate post-stabilization degradation directly, when the signal quality and observation duration permit.

#### Mode C — Historically informed forecast

For future use when representative long-term lamp-history data become available.

Combine early burn-in measurements with historically validated lamp-family degradation distributions.

Do not implement artificial historical priors or claim historical validation using only the four supplied files.

### Required interpretation

If the burn-in process is not complete, report that the lifetime prediction is confounded by continued stabilization.

If the data are insufficient to estimate the slow aging rate, return NOT ESTIMABLE or INCONCLUSIVE.

Do not force a numerical lifetime estimate for every lamp.

## 23. Measurement resolution and detectability

Explicitly address the possibility that the required long-term degradation rate is too small to be measured reliably during a short test.

For example:

```
UVIS reference:       16.0 mA
Sensor zero:           4.0 mA
Recorded resolution:   0.1 mA

Relative signal step:
0.1 / (16.0 - 4.0) = 0.833%
```

The maximum acceptable exponential degradation over 100 service hours is approximately 0.556%.

This is smaller than one recorded signal increment in the example.

Implement a measurement-detectability assessment considering:

- Recorded signal resolution.
- Sensor noise.
- Effective number of independent observations.
- Temporal autocorrelation.
- Sensor accuracy.
- Offset uncertainty.
- Long-term sensor drift.
- Calibration uncertainty.
- Observation duration.
- Possible saturation.

Do not assume that repeated measurements automatically overcome quantization or systematic drift.

Do not assume quantization noise is independent Gaussian noise.

Estimate, when justified:

- Minimum detectable optical change.
- Minimum detectable degradation rate.
- Uncertainty of the measured degradation coefficient.
- Approximate additional measurement duration required.
- Sensitivity of the forecast to plausible systematic errors.

If sensor accuracy or long-term drift characteristics are unknown, clearly identify the resulting uncertainty.

A flat curve shall not automatically produce an artificially precise zero-degradation estimate.

## 24. Statistical uncertainty

Use time-series-aware uncertainty estimation.

Implement moving-block bootstrap or an equivalent statistically justified method.

Preserve relevant temporal dependence and data-gap structure.

Use deterministic random seeds.

Do not treat all five-minute measurements as independent observations.

Account for:

- Measurement noise.
- Parameter uncertainty.
- Reference-level uncertainty.
- Calibration uncertainty.
- Model-form uncertainty.
- Data-selection sensitivity.
- Time-reconstruction uncertainty.
- Plausible systematic sensor drift.

Distinguish:

- Confidence intervals for estimated parameters.
- Uncertainty in the mean modeled curve.
- Model-dependent forecast intervals.
- Sensitivity envelopes across plausible models.
- Unquantified future physical degradation mechanisms.

Do not present model-dependent intervals as validated field-reliability confidence intervals.

Default confidence level: 95%.

Allow alternative confidence levels in expert settings.

Provide forecast-confidence classifications:

```
HIGH
MEDIUM
LOW
NOT ESTIMABLE
```

Confidence shall depend on:

- Data quality.
- Available observation duration.
- Post-stabilization observation duration.
- Signal resolution.
- Sensor calibration and usability.
- Parameter identifiability.
- Agreement between plausible models.
- Forecast extrapolation distance.
- Availability of historical validation.

Do not assign HIGH confidence to a 4,000-hour forecast based solely on a successful fit to approximately 100 hours of data.

## 25. Lamp QA assessment

Maintain independent assessment dimensions.

### A. Data quality

- GOOD
- ACCEPTABLE WITH WARNINGS
- POOR
- INSUFFICIENT

### B. Electrical stability

- STABLE
- UNSTABLE
- INDETERMINATE

### C. Optical stabilization

Use the stabilization classifications defined above.

### D. Optical measurement reliability

- RELIABLE
- USABLE FOR RELATIVE ANALYSIS
- SUSPECTED SENSOR ISSUE
- UNRELIABLE
- INDETERMINATE

### E. Lifetime projection

- FAVORABLE MODEL-BASED PROJECTION
- UNFAVORABLE MODEL-BASED PROJECTION
- INCONCLUSIVE
- NOT ESTIMABLE

### F. Overall QA screening result

```
PASS
CONDITIONAL PASS
HOLD / EXTEND TEST
FAIL
INSUFFICIENT DATA
```

Distinguish routine burn-in screening from formal long-term lifetime qualification.

A lamp may pass the validated burn-in screening criteria while its long-term lifetime remains unverified.

Do not make every routine QA result depend on obtaining a statistically conclusive 4,000-hour forecast from 100 hours of measurements.

Nevertheless, do not present a burn-in screening PASS as proof of L80 or MTBF compliance.

A favorable lifetime point estimate alone shall not justify a verified lifetime PASS.

If alternative plausible forecasts fall on both sides of the 80% requirement, report an inconclusive lifetime projection.

If the data indicate excessive degradation, report an unfavorable result, subject to sensor validity.

Suspected sensor faults shall trigger measurement-system review rather than automatic rejection of the physical lamp.

An absent optional UVTS channel shall not automatically cause FAIL.

Require explicit documentation of any manual override.

All acceptance rules must be configurable and versioned.

## 26. Batch analysis

Typically, two lamps are tested from each manufacturing batch.

Compare:

- Actual operating duration.
- Full-power operating duration.
- Electrical power, current and voltage.
- Electrical stability.
- Initial informative UVIS.
- Measured burn-in loss.
- Stabilized optical signal.
- Stabilization time.
- Remaining transient contribution.
- Estimated long-term degradation rate.
- Predicted L80.
- Predicted 4,000-hour optical retention.
- Sensor usability.
- Detected anomalies.
- Individual lamp QA screening result.

Compare normalized optical trends rather than uncalibrated absolute mA values.

Detect synchronized events and common reactor-related disturbances.

Do not assume that two lamps necessarily have identical burn-in behavior.

Do not reject an otherwise acceptable lamp merely because the other lamp stabilizes differently.

Use conservative batch aggregation rules.

Do not average a failing lamp and a passing lamp into a passing batch.

Unresolved critical data-quality or measurement-system issues shall normally produce a batch HOLD or request for retesting.

Do not claim that two tested lamps establish statistical reliability of the entire manufacturing batch.

## 27. Automated diagnostic recommendations

Generate concise, actionable recommendations based on the analysis.

Examples:

- Confirm initial physical lamp age.
- Verify whether the operating-hour counter was reset.
- Verify rated electrical power.
- Recalibrate UVIS.
- Investigate possible sensor saturation.
- Verify sensor linear operating range.
- Inspect UVIS mirror or waveguide.
- Inspect quartz sleeve and UVTS optical path.
- Verify stability of water UV transmission.
- Investigate abnormal reactor housing temperature.
- Continue burn-in testing.
- Extend post-stabilization monitoring.
- Repeat testing with a verified optical measurement system.
- Review unexpected electrical instability.
- Compare results with historical lamp-family performance.

Recommendations shall identify their supporting evidence.

Distinguish confirmed problems from suspected problems.

Where additional test duration is estimable, calculate it from measurement detectability and stabilization uncertainty.

Do not invent a precise required duration when the available information cannot support one.

## 28. User interface

Develop a professional, clean, desktop-oriented engineering web application in English.

The primary workflow must be simple.

### Step 1 — Upload

Upload one or multiple CSV files.

Support XLSX as a secondary input format.

### Step 2 — Test information

Request only essential project information.

Allow unknown values.

Provide optional reusable lamp and reactor profiles.

Important questions may include:

- Are these new lamps?
- Is their initial physical age known?
- What is their rated electrical power?
- Were optical sensors calibrated?
- Was recalibration performed during the recording?
- Are there known maintenance or replacement events?

Do not require unnecessary form completion.

### Step 3 — Automatic inspection

Automatically identify lamps, operating periods, invalid channels, calibration anomalies and other data-quality issues.

### Step 4 — Review

Present only meaningful ambiguities and critical warnings.

Allow analysis to continue under explicitly documented assumptions when appropriate.

### Step 5 — Analysis

Provide a primary button:

Analyze & Generate Report

### Step 6 — Results

Display an executive dashboard with individual lamp and batch assessments.

Provide the following detailed analysis pages:

- Projects and batches.
- Import and configuration.
- Data quality.
- Electrical behavior.
- Optical behavior.
- Stabilization analysis.
- Lifetime prediction.
- Batch comparison.
- Historical comparison.
- Reports.
- Advanced settings.

Keep technical configuration hidden from routine operators by default.

Provide expert controls for authorized engineering users.

## 29. Graphical presentation

Use interactive Plotly charts.

Required plots include:

1. Raw UVIS versus calendar time.
2. UVIS versus reconstructed operating time.
3. Offset-corrected and normalized UVIS.
4. UVTS trends, where applicable.
5. UVIS and UVTS comparison.
6. Electrical power, voltage and current.
7. Lamp operating-state timeline.
8. Detected shutdowns and restarts.
9. Calibration epochs and unexplained optical events.
10. Burn-in model fits.
11. Remaining transient contribution.
12. Rolling optical and electrical stability.
13. Local degradation-rate estimates.
14. Long-term lifetime forecast.
15. Uncertainty intervals and alternative model predictions.
16. Comparison of all tested lamps.

Clearly distinguish:

- Raw data.
- Excluded data.
- Valid analysis data.
- Fitted model.
- Extrapolated prediction.
- Uncertainty interval.
- Nominal 100-hour burn-in boundary.
- Actual stabilization estimate.
- Calibration-event markers.
- Service-life reference.
- L80 threshold.

Use separate short-term and long-term plots so that the first 100 hours remain readable.

Forecasts shall be displayed using dashed lines or equivalent visual styling.

Support zoom, pan, synchronized time axes, lamp selection and chart export.

Do not draw misleading continuous curves across unknown calibration discontinuities or major logging gaps.

## 30. Engineering reports

Generate professional editable Word and PDF reports.

Support an Atlantium corporate DOCX template, including logos, headers, footers and document identification.

Do not fabricate corporate logos or official document numbering.

Use concise, neutral and technically correct English.

Highlight important numerical values and conclusions.

The default report shall include:

### Executive summary

- Batch identification.
- Number of tested lamps.
- Actual burn-in duration.
- Electrical performance.
- Stabilization assessment.
- Optical lifetime projection.
- Measurement reliability.
- Overall QA screening result.
- Recommended actions.

### Test configuration

- Lamp information.
- Reactor information.
- Nominal power.
- Measurement channels.
- Test assumptions.
- Available calibration information.

### Data integrity and operating history

- Reconstructed operating time.
- Initial-age uncertainty.
- Shutdowns and restarts.
- Invalid channels.
- Calibration events.
- Excluded measurements.

### Electrical results

- Power, voltage and current statistics.
- Relevant plots.
- Electrical stability conclusions.

### Optical results

- UVIS and optional UVTS.
- Raw and normalized trends.
- Burn-in characteristics.
- Sensor-related observations.

### Stabilization results

- Estimated stabilization time.
- Model fits.
- Remaining transient.
- Nominal 100-hour requirement assessment.

### Lifetime projection

- Expected post-burn-in degradation.
- Predicted optical retention at 4,000 service hours.
- L80 estimate, when identifiable.
- Model-based uncertainty.
- Forecast assumptions and limitations.

### Batch comparison

A clear comparison table for all tested lamps.

### Conclusions and recommendations

Provide concise engineering conclusions.

Clearly distinguish measured facts, inferred results, model predictions, assumptions and unresolved issues.

Generate narrative conclusions using deterministic rules based on actual analysis results.

Do not fabricate causes, numerical results or confidence levels.

If a parameter cannot be determined, display Not Estimable or Not Available rather than an invented value.

Automatically omit irrelevant sections, such as detailed UVTS analysis when all UVTS channels are unavailable.

Include a technical appendix containing analysis configuration, model parameters and event logs when requested.

Provide a concise standard QA report and an optional detailed engineering report.

Export structured results in JSON and CSV.

## 31. Historical database and future machine learning

Design the database to support future predictive QA.

Maintain records of:

- Manufacturers.
- Lamp families.
- Batches.
- Physical lamp identities.
- Reactor channels.
- Sensor configurations.
- Burn-in tests.
- Calibration events.
- Maintenance events.
- Long-term operating history.
- Optical measurements during service.
- Actual failure events.
- Failure mechanisms.
- Right-censored observations.
- Final lamp lifetime.

Store lamp-level features, including:

- Burn-in behavior class.
- Initial optical signal quality.
- Burn-in amplitude.
- Transient time constants.
- Stabilization time.
- Optical loss during burn-in.
- Estimated residual transient.
- Post-stabilization degradation rate.
- Electrical stability.
- Voltage and current drift.
- UVIS/UVTS agreement.
- Calibration anomalies.
- Ignition history.
- Measurement quality.
- Model identifiability.

The future scientific objective is to establish which characteristics observed during the first 100 operating hours predict subsequent lamp performance.

Prepare interfaces for future:

- Hierarchical statistical models.
- Mixed-effects regression.
- Bayesian lamp-family degradation models.
- Survival analysis.
- Failure-mode-specific reliability models.
- Batch-level anomaly detection.
- Historically calibrated probabilistic forecasting.
- Adaptive burn-in duration recommendations.

Account for variability between manually assembled lamps, manufacturers, lamp families and batches.

Do not train a production ML lifetime predictor using only the four supplied short-duration datasets.

Prevent data leakage between measurements of the same physical lamp or batch.

Use grouped and time-based historical validation.

Keep actual catastrophic failure reliability separate from optical L80 degradation.

## 32. Software architecture

Use a modular repository structure similar to:

```
uv-lamp-qa/
    backend/
        app/
            api/
            schemas/
            services/
            database/
        analysis/
            ingestion/
            validation/
            time_reconstruction/
            operating_conditions/
            sensor_quality/
            calibration/
            preprocessing/
            electrical/
            optical/
            diagnostics/
            stabilization/
            models/
            uncertainty/
            lifetime/
            assessment/
            reporting/
        tests/
    frontend/
        src/
            components/
            pages/
            charts/
            services/
            types/
        tests/
    config/
        default_settings.yaml
        lamp_profiles/
        reactor_profiles/
        sensor_profiles/
    examples/
    docs/
        methodology.md
        user_manual.md
        configuration.md
        validation.md
    docker-compose.yml
    README.md
```

Keep acceptance criteria, physical models, numerical algorithms and UI logic separated.

Use typed input/output schemas.

Implement configurable and versioned analysis settings.

Store:

- Original file checksum.
- Analysis-engine version.
- Configuration version.
- Analysis date.
- Random seed.
- User overrides.
- Data exclusions.
- Calibration assumptions.

Ensure reproducibility.

Store proprietary experimental data locally by default.

Do not send experimental data to external services.

Validate uploads and enforce reasonable file-size limits.

Do not execute spreadsheet macros or uploaded content.

Use structured logging, meaningful errors and portable file paths.

## 33. Verification and validation

Implement comprehensive automated tests.

### Synthetic datasets

Generate realistic synthetic cases with known physical ground truth:

- Perfectly stable lamp.
- Stable lamp with nonzero slow degradation.
- Single-exponential burn-in.
- Nonmonotonic burn-in.
- Multiple transient components.
- Slow stabilization beyond 100 hours.
- Excessive post-burn-in degradation.
- Late-onset degradation.
- Sensor saturation concealing actual degradation.
- Constant informative optical signal.
- Constant noninformative optical signal.
- Incorrect sensor gain.
- Incorrect sensor offset.
- Mid-test sensor recalibration.
- Abrupt mirror or waveguide degradation.
- Sensor drift.
- Quartz sleeve fouling.
- Variable water UVT.
- Missing UVTS.
- Invalid UVTS.
- UVTS available for only one lamp.
- Quantized optical measurements.
- Electrical power changes.
- Nonzero initial age counter.
- Counter reset without lamp replacement.
- Counter reset with lamp replacement.
- Missing initial ignition.
- Asynchronous lamp ignition.
- Shutdown and restart.
- Long logging gaps.
- Duplicate records.
- Conflicting data.
- Invalid constant temperature readings.
- Genuine abnormal reactor temperature.
- Statistically insufficient observation duration.

Verify parameter recovery where the parameters are theoretically identifiable.

Verify that ambiguous cases produce uncertainty or inconclusive results rather than artificially precise conclusions.

Validate numerical threshold calculations and operating-time reconstruction.

Check uncertainty-interval coverage under explicitly defined synthetic assumptions.

Test cases in which future degradation cannot be inferred from the initial burn-in data.

### Real experimental datasets

Process all four supplied files.

Verify successful:

- Data import.
- Lamp identification.
- Operating-state reconstruction.
- Counter-anomaly detection.
- Optical channel validation.
- Electrical analysis.
- Burn-in characterization.
- Sensor diagnostics.
- Model fitting.
- Stabilization assessment.
- Conditional lifetime prediction.
- Batch comparison.
- Report generation.

Do not require all four datasets to produce a reliable lifetime estimate.

Correct rejection of an unsupported forecast is a successful application behavior.

## 34. Development sequence

### Phase 1 — Data integrity and operating-time reconstruction

Implement CSV/XLSX import, lamp identification, validation, metadata, operating-time reconstruction and operator-error detection.

### Phase 2 — Measurement-system analysis

Implement sensor-range checks, saturation detection, relative normalization, calibration epochs, optional UVTS diagnostics and electrical analysis.

### Phase 3 — Scientific modeling

Implement burn-in classification, candidate physical models, robust fitting, model evaluation and stabilization assessment.

### Phase 4 — Lifetime prediction

Implement degradation-rate estimation, detectability assessment, uncertainty analysis, conditional forecasting and QA decision rules.

### Phase 5 — Web application

Implement the operator workflow, interactive charts, expert settings, project history and batch comparison.

### Phase 6 — Reports and validation

Implement Word/PDF generation, regression testing, synthetic verification and technical documentation.

### Phase 7 — Historical extensibility

Implement historical feature storage and future reliability-model interfaces.

Deliver working functionality incrementally.

Do not prioritize elaborate UI features over the correctness of the scientific analysis engine.

## 35. Definition of done

The application is complete when:

- It can be installed and launched using documented commands.
- CSV ingestion works reliably.
- XLSX compatibility is available.
- All four provided datasets can be processed.
- Operator errors are detected and documented.
- Incorrect age counters do not corrupt operating-time analysis.
- Missing or inaccurate sensor calibration is handled appropriately.
- Sensor saturation does not produce a false stability conclusion.
- Calibration changes do not produce false optical degradation or recovery.
- Valid UVIS-only analysis works.
- Optional UVTS analysis works.
- Electrical and optical analyses are operational.
- Stable-from-start lamps are handled correctly.
- Burn-in models and stabilization assessment are operational.
- Lifetime prediction explicitly distinguishes burn-in from service life.
- Unsupported lifetime predictions are identified as inconclusive.
- Measurement uncertainty and detectability are evaluated.
- Batch screening follows documented configurable rules.
- Interactive plots work.
- Word and PDF reports are generated successfully.
- Historical results can be stored and retrieved.
- Automated tests pass.
- Analysis results are reproducible.
- Routine operation requires no external paid service.

Deliver:

1. Complete source code.
2. Docker Compose deployment.
3. Native installation instructions.
4. User manual.
5. Mathematical methodology document.
6. Configurable QA and sensor profiles.
7. Automated test suite.
8. Verification report for the four supplied datasets.
9. Example engineering reports.
10. Documented limitations and future development recommendations.

## 36. Fundamental implementation principles

Before completing the application, critically review the physical and statistical validity of the implementation.

Follow these principles throughout development:

- Real measurements are not necessarily correct measurements.
- Recorded lamp age is not necessarily actual lamp age.
- A calibrated sensor is not necessarily an informative sensor.
- An uncalibrated sensor may still provide useful relative trends.
- A flat optical signal is not necessarily a stable physical lamp.
- An optical step change is not necessarily lamp degradation.
- Initial burn-in degradation is not necessarily a quality defect.
- Similar lamps may legitimately exhibit different stabilization behavior.
- A good short-term fit is not necessarily a reliable long-term forecast.
- Successful burn-in screening does not demonstrate MTBF.
- Missing optional data must not prevent all useful analysis.
- Uncertainty must be reported rather than hidden.
- Unsupported numerical precision must be avoided.

The application must act as a trustworthy engineering QA assistant capable of identifying favorable behavior, unfavorable behavior, measurement problems and fundamentally inconclusive situations.

Do not design the system to automatically produce a favorable qualification result.

Design it to produce the most scientifically defensible conclusion supported by the available measurements.