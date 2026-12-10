# MP UV Lamp Predictive Quality Assurance
## Research, Engineering and Web Application Development
### Atlantium Technologies

## 1. Objective

Design and develop a scientifically sound, intelligent web application for Medium Pressure (MP) UV lamp quality assurance, burn-in analysis, optical stabilization assessment and lifetime prediction.

The application will be used by engineers and technical personnel to analyze experimental reactor operating-history files, understand lamp behavior, identify measurement-system problems, assess lamp quality and generate professional engineering reports.

The ultimate scientific objective is to investigate how much information about long-term lamp performance can be extracted from the first approximately 100 operating hours.

Treat this as both a scientific investigation and a software engineering project, rather than simply a data visualization application.

You are encouraged to critically evaluate the assumptions in this specification, investigate alternative approaches and make independent scientific and architectural decisions.

The mathematical models, statistical methods and software architecture mentioned below are suggestions, not mandatory implementation constraints. Adopt better approaches wherever justified.

## 2. Physical and operational background

Atlantium uses Medium Pressure UV lamps in water treatment reactors.

Typically, two lamps from each manufacturing batch are selected for extended QA testing.

The lamps are operated at 100% rated electrical power for approximately 100 hours or longer, while their electrical and optical parameters are continuously monitored.

The lamps undergo substantial manual assembly during manufacturing. Consequently, meaningful variability between individual lamps, including lamps from the same batch, is expected.

The lamp lifecycle can be conceptually divided into two periods.

### Initial burn-in period

The first approximately 100 operating hours are considered a conditioning and stabilization period.

During this period, various physical processes may occur inside the lamp, resulting in changes in optical output and potentially electrical behavior.

Typical lamp behavior may include:

- Significant initial optical degradation followed by stabilization.
- Gradual optical degradation approaching a stable condition.
- Nonmonotonic optical behavior.
- Practically constant optical output from the beginning.
- Continued degradation beyond 100 hours.
- Abnormal or unexpected behavior.

Some particularly high-quality lamps exhibit little or no measurable optical degradation during burn-in.

Do not assume that a lamp must undergo measurable optical degradation to be considered normal.

There is currently no universal maximum allowable initial burn-in loss specified for this project. The primary concern is whether the lamp reaches an acceptable stabilized condition.

Absolute stabilized UV output may be an additional qualification criterion when appropriate calibrated measurements and lamp-specific specifications are available.

### Normal service life

After approximately 100 hours of burn-in, the lamps are expected to stabilize, the optical sensors are normally recalibrated, and the service-life reference is established.

The engineering target is:

**The lamp should retain at least 80% of its stabilized UV output after 4,000 additional operating hours at 100% rated electrical power.**

Thus, the nominal total physical lamp age at the target is approximately 4,100 hours.

The nominal burn-in duration, service lifetime and allowable degradation shall be configurable.

Distinguish between the nominal 100-hour burn-in target and the actual estimated stabilization time.

For internal engineering purposes, the 4,000-hour requirement is sometimes referred to as MTBF. Scientifically, however, optical lifetime (L80) and statistical failure reliability (MTBF/MTTF) are different quantities.

The application should preserve this distinction and avoid unsupported reliability claims.

## 3. Experimental datasets

Four representative experimental datasets are provided:

- `1.csv`
- `2.csv`
- `3.csv`
- `4.xlsx`

Start by carefully investigating these files.

Analyze their structure, measurement channels, sampling intervals, lamp identification, operating conditions, signal characteristics, anomalies and possible technical personnel errors.

Produce your own understanding of the datasets before deciding on the final analysis methodology.

CSV is the normal production format. The Excel file represents a similar CSV dataset that was accidentally saved as an Excel workbook. Supporting XLSX is desirable for convenience.

The data typically include:

```text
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

Not all recorded parameters are relevant to the problem.

Identify which measurements are physically meaningful, which are supplementary, which are derived, and which should be excluded from the main analysis.

Do not design the application around assumptions that are specific only to the four supplied files. They should serve as representative development and validation datasets.

## 4. Measurement system

### UVIS — primary optical sensor

Each lamp has an associated UVIS optical sensor.

The sensor observes plasma emission near the end of the lamp bulb, slightly beyond the electrode, through a dedicated mirror or optical waveguide.

The nominal sensor output is 4–20 mA.

UVIS is primarily a relative optical measurement and does not directly measure the total optical power emitted by the lamp.

Its signal may depend on:

- Actual lamp UV output.
- Local plasma emission characteristics.
- Changes in lamp bulb transmission.
- Mirror reflectivity.
- Quartz waveguide transmission.
- Sensor calibration and gain.
- Sensor drift and nonlinearity.
- Optical alignment.
- Measurement noise.

Occasionally, unexpected degradation of the optical measurement path occurs, including mirror degradation or solarization of the quartz waveguide.

These events are relatively uncommon, but the analysis should consider them as possible alternative explanations for observed optical degradation.

### Sensor limitations and calibration

Technical personnel sometimes forget to calibrate optical sensors before starting a test.

Furthermore, the sensor may produce unreliable readings at relatively high signal levels, particularly near or beyond its upper nominal measurement range.

The actual linear operating range and saturation behavior may not be fully documented.

The application should intelligently investigate:

- Saturation and clipping.
- Unreliable high-level readings.
- Disconnected or inactive channels.
- Signals near the lower measurement limit.
- Measurement quantization.
- Constant or nearly constant readings.
- Calibration errors.
- Possible gain or offset changes.
- Sensor drift.
- Abrupt optical discontinuities.

A flat optical signal may indicate a genuinely stable lamp, insufficient measurement resolution, or sensor saturation.

An uncalibrated sensor may nevertheless provide useful relative trends if its gain remains stable and its response is sufficiently linear.

Consider the implications of the 4–20 mA signal conversion. For a verified linear sensor with a 4 mA zero offset, relative optical changes should normally be calculated after subtracting the zero offset.

Do not assume that this conversion is universally correct without considering available calibration information and the actual data.

The sensors are normally recalibrated after burn-in.

Recalibration can produce a discontinuity in measured current without any physical change in lamp output.

Investigate possible calibration events and consider dividing the measurement history into separate calibration periods where appropriate.

Do not automatically interpret every optical discontinuity as either lamp degradation or recalibration.

### UVTS — optional complementary optical sensor

UVTS uses a similar optical sensor but observes the central region of the lamp through the quartz sleeve and water.

Its primary operational purpose is related to water UV transmission measurement.

However, during a lamp QA test, if water transparency remains approximately constant, UVTS may provide valuable complementary information about lamp optical degradation.

UVTS may be available:

- For both lamps.
- For only one lamp.
- For neither lamp.

It may also be incorrectly calibrated, disconnected, saturated or otherwise unreliable.

Consider comparing UVIS and UVTS behavior to investigate whether observed optical changes are more consistent with:

- General lamp degradation.
- Local changes in plasma emission.
- UVIS optical-path degradation.
- UVTS optical-path degradation.
- Quartz sleeve fouling.
- Changes in water UV transmission.
- Common reactor-related disturbances.

Recognize the fundamental limitations of distinguishing these mechanisms from the available measurements.

If UVT is calculated from UVIS and UVTS by the reactor controller, it must not be treated as an independent measurement without justification.

The absence of UVTS should not prevent meaningful UVIS-based analysis.

### Electrical parameters

The primary electrical parameters are:

- Actual lamp electrical power.
- Lamp voltage.
- Lamp current.

These parameters are important for identifying actual operating conditions, electrical stability, ignition events, shutdowns, power transitions and possible abnormal lamp behavior.

Consider the relationship between electrical input and optical output, without automatically assuming a linear optical response across different electrical operating points.

### Temperature and environmental parameters

Despite its name, `Lamp-Temperature` represents reactor housing temperature, not actual lamp plasma, electrode or quartz bulb temperature.

It is generally irrelevant to the main lamp degradation model.

Use it primarily for detecting credible abnormal housing temperatures, approximately above 50–60°C.

Some recorded temperatures may be invalid controller readings or sentinel values.

Water temperature, flow and UVT may be used as supplementary diagnostic information when relevant.

Dose and other redundant operational parameters are generally not required for the main analysis.

## 5. Real-world technical personnel errors

The application must be designed for imperfect experimental procedures.

Technical personnel sometimes:

- Forget to reset the lamp operating-hour counter when installing new lamps.
- Start recording before or after lamp ignition.
- Forget to calibrate optical sensors.
- Perform calibration during the test.
- Record invalid or irrelevant sensor channels.
- Interrupt and restart data logging.
- Shut down or restart individual lamps.
- Omit relevant test metadata.

The recorded Lamp Age should not automatically be considered the true physical lamp age.

Develop an intelligent approach to reconstructing the actual operating history from timestamps, electrical measurements, counter changes and other available evidence.

Distinguish, where possible:

- Calendar time.
- Recorded test duration.
- Actual accumulated lamp operating time.
- Time at the intended full-power operating condition.
- Physical lamp age.
- Post-burn-in service time.

Allow the user to resolve important ambiguities when the data alone are insufficient.

Do not require unnecessary manual intervention.

The application should automatically handle ordinary data-quality problems and clearly document consequential assumptions, exclusions and corrections.

## 6. Scientific and mathematical investigation

Develop a scientifically defensible methodology for analyzing the measurements and predicting lamp behavior.

Before implementing the final methodology, investigate the physical and statistical structure of the problem.

Consider relevant scientific literature, reliability engineering methods, degradation models, time-series analysis and measurement uncertainty.

Potential approaches may include:

- Robust regression.
- Change-point detection.
- Exponential or multi-exponential stabilization models.
- Separation of initial transient behavior from long-term aging.
- Piecewise physical models.
- State-space models.
- Bayesian inference.
- Hierarchical statistical models.
- Time-series-aware uncertainty estimation.
- Model averaging.
- Historical learning when sufficient representative data become available.

These are possible approaches, not a required list of algorithms.

You are free to select, combine, modify or reject them.

A possible starting conceptual model is:

```text
Measured optical signal =
    sensor offset
    + lamp optical output
      × local emission characteristics
      × optical path transmission
      × sensor response
    + measurement noise
```

The underlying lamp optical output may contain both an initial burn-in transient and a slower aging component.

For example:

```text
S(t) = S0 × [1 + a × exp(-t / tau)] × exp(-k × t)
```

This model is only an illustration of the desired physical separation. It is not a prescribed model.

Investigate whether the available measurements can actually identify such components independently.

Consider simpler and more complex models, including models appropriate for lamps with no measurable initial transient.

The analysis should be capable of distinguishing:

- A genuinely stable lamp.
- A lamp approaching stabilization.
- A lamp with persistent degradation.
- A lamp with abnormal electrical behavior.
- An apparently stable lamp with unreliable optical measurements.
- An inconclusive measurement history.

Investigate how stabilization should be defined quantitatively.

Consider remaining transient amplitude, transient rate, observed optical trends, electrical stability, measurement resolution, uncertainty and persistence of the stable condition.

Distinguish the estimated onset of stabilization from the time at which sufficient evidence exists to confirm stabilization.

Avoid arbitrary thresholds when more meaningful data-driven or physically justified criteria are available.

Nevertheless, support configurable engineering acceptance criteria for routine QA.

Clearly document which criteria are physically justified, empirically validated or provisional engineering defaults.

## 7. Lifetime prediction and scientific limitations

The intended service-life target is 4,000 hours after burn-in, with no more than 20% reduction in stabilized UV output.

For illustration, under constant exponential aging:

```text
R(t) = exp(-k × t)

R(4000) >= 0.8

k_limit = -ln(0.8) / 4000
        ≈ 5.58 × 10^-5 1/h
```

This corresponds to approximately 0.00558% initial relative optical degradation per hour.

However, the available optical measurements may be quantized to approximately 0.1 mA.

For a 16 mA reading with a 4 mA zero offset, one recorded increment represents approximately 0.83% of the corrected signal.

The expected acceptable degradation over 100 service hours is only approximately 0.56%.

This illustrates a potentially important measurement-identifiability problem.

Investigate:

- Whether the long-term degradation rate is measurable with the available data.
- How measurement quantization affects trend estimation.
- The implications of temporal autocorrelation.
- Sensor calibration and systematic drift.
- Uncertainty in the stabilized reference.
- The ability to distinguish continued burn-in from slow aging.
- Sensitivity to alternative degradation models.
- The reliability of extrapolation from 100–300 hours to approximately 4,100 hours.

Provide meaningful uncertainty estimates and explain their assumptions.

Where scientifically justified, estimate:

- Stabilization time.
- Remaining burn-in contribution.
- Long-term optical degradation rate.
- Predicted optical retention.
- Expected L80 lifetime.
- Remaining optical service life.
- Additional test duration required to improve the assessment.

Do not force a numerical prediction when the problem is not identifiable.

A good fit to the initial burn-in curve does not necessarily establish reliable long-term predictive performance.

Consider the possibility that two lamps may exhibit essentially identical behavior during the initial 100 hours but significantly different degradation during subsequent operation.

The application should communicate such limitations clearly and distinguish:

- Directly observed behavior.
- Model-dependent estimates.
- Conditional engineering forecasts.
- Historically validated predictions, when available.
- Quantities that cannot currently be estimated.

A lamp may successfully pass burn-in QA even when its long-term optical lifetime cannot be predicted with high confidence.

Do not confuse successful burn-in screening with demonstrated lifetime compliance or statistical MTBF qualification.

## 8. Lamp and batch quality assessment

Develop an interpretable QA assessment methodology for individual lamps and manufacturing batches.

The assessment should consider several independent aspects, such as:

- Data quality.
- Measurement-system reliability.
- Electrical stability.
- Optical burn-in behavior.
- Stabilization performance.
- Long-term degradation projection.
- Compliance with applicable engineering criteria.

The application should provide meaningful conclusions rather than merely displaying statistical metrics.

Examples of possible conclusions include:

- Lamp stabilized successfully.
- Lamp appears stable from the beginning of operation.
- Lamp has not yet reached stabilization.
- Persistent optical degradation was detected.
- Apparent stability may be caused by sensor saturation.
- Optical measurement-path degradation is suspected.
- Additional testing is recommended.
- Long-term lifetime projection is favorable but unvalidated.
- Available measurements are insufficient for a reliable lifetime estimate.

Develop appropriate assessment categories and decision logic independently.

Consider the significance and limitations of testing only two lamps from each manufacturing batch.

Compare the individual lamps without assuming they must exhibit identical burn-in behavior.

Investigate synchronized changes and differences that may help identify common reactor-related problems or lamp-specific behavior.

Avoid combining fundamentally different assessment dimensions into an arbitrary single quality score unless there is a scientifically meaningful justification.

## 9. Application functionality and user experience

Develop a complete web application suitable for routine industrial laboratory use.

The interface should be professional, clean, intuitive and primarily desktop-oriented.

The normal operator workflow should be simple:

1. Upload one or more experimental files.
2. Provide essential lamp and batch information, where available.
3. Review important automatically detected issues.
4. Run automatic analysis.
5. Review the results and generate a report.

Technical personnel should not need to understand mathematical modeling or statistical analysis to use the application.

Provide advanced engineering controls where useful, but keep them separate from the ordinary workflow.

The application should provide appropriate functionality for:

- Project and batch management.
- Automatic data import and column recognition.
- Lamp and operating-history reconstruction.
- Data-quality inspection.
- Electrical behavior analysis.
- Optical behavior analysis.
- Sensor diagnostics.
- Burn-in and stabilization analysis.
- Lifetime prediction.
- Comparison of multiple lamps.
- Historical comparison.
- Engineering report generation.
- Configurable lamp, reactor and sensor profiles.

Develop interactive visualizations that make the analysis transparent.

The engineer should be able to inspect raw measurements, detected events, excluded data, model fits, stabilization estimates, calibration discontinuities, predictions and associated uncertainties.

Clearly distinguish measured and predicted data.

Present short-term and long-term behavior in appropriate visual scales.

The interface should explain important conclusions in understandable engineering language and suggest practical next actions.

## 10. Engineering reports

Generate professional engineering reports in English.

Reports should be available as editable Word documents and PDF files.

Support the use of an Atlantium corporate document template, including existing logos, headers, footers and document formatting when supplied.

The report should be concise, clear, neutral and technically accurate.

Include relevant information such as:

- Executive summary.
- Lamp and batch identification.
- Test objectives and operating conditions.
- Data-quality assessment.
- Electrical performance.
- Optical performance.
- Burn-in behavior.
- Stabilization assessment.
- Sensor diagnostics.
- Lifetime projection.
- Uncertainty and limitations.
- Comparison of tested lamps.
- QA conclusions.
- Recommended actions.

Include appropriate plots and tables.

Automatically adapt the report to the available data.

Avoid unnecessary sections and excessive academic detail.

Important numerical values and engineering conclusions should be emphasized.

The conclusions must be based on the actual analysis rather than generic statements.

Clearly distinguish measured facts, inferred behavior, assumptions and predictions.

Provide sufficient traceability for an engineer to understand and reproduce the analysis.

## 11. Historical data and future predictive intelligence

The application is intended to evolve into a predictive QA system.

Design the data architecture with this long-term objective in mind.

Eventually, historical information may include:

- Lamp manufacturer.
- Lamp model and manufacturing batch.
- Individual lamp identity.
- Burn-in measurements.
- Electrical and optical features.
- Reactor and sensor configurations.
- Calibration and maintenance history.
- Long-term optical degradation.
- Actual failure events.
- Failure mechanisms.
- Operational lifetime.
- Censored lifetime observations.

The future objective is to determine which early-life characteristics are statistically predictive of subsequent lamp performance.

Consider how historical data could support:

- Manufacturer-specific and lamp-family-specific behavior models.
- Statistical distributions of burn-in characteristics.
- Batch-level anomaly detection.
- Hierarchical degradation modeling.
- Bayesian lifetime estimation.
- Machine learning.
- Survival analysis.
- Adaptive QA testing duration.

Do not assume that the four supplied datasets are sufficient to train or validate a general-purpose lifetime prediction model.

Design the initial implementation so that future historical learning can be incorporated naturally.

Consider whether the system should progressively improve its predictions as representative long-term data become available.

## 12. Software engineering

Choose an appropriate modern software architecture and technology stack.

Python-based scientific computing combined with a modern web frontend is a reasonable starting point, but you are free to select a better architecture.

Consider:

- Scientific computing capabilities.
- Maintainability.
- Reliability.
- Testability.
- Modularity.
- Computational performance.
- Reproducibility.
- Deployment simplicity.
- Local data security.
- Future extensibility.

The application should be capable of running locally on a standard engineering workstation or laboratory server.

Routine analysis should not depend on paid external services.

Experimental data are proprietary and should remain local by default.

A GPU should not be necessary for ordinary analysis unless a particular justified future modeling approach benefits from it.

Provide straightforward installation and deployment instructions.

Docker-based deployment is desirable.

Keep the scientific analysis methodology sufficiently independent from the user interface to facilitate automated testing, future improvements and alternative workflows.

## 13. Validation and verification

Develop an appropriate verification and validation strategy.

Use all four supplied experimental datasets.

Additionally, generate synthetic datasets with known underlying physical behavior to investigate the correctness and limitations of the analysis.

Include challenging situations representative of the actual measurement system:

- Stable lamps.
- Normal and nonmonotonic burn-in.
- Continued degradation.
- Sensor saturation concealing optical changes.
- Incorrect calibration.
- Calibration discontinuities.
- Optical-path degradation.
- Missing UVTS channels.
- Quantized measurements.
- Incorrect operating-hour counters.
- Shutdowns and restarts.
- Incomplete recordings.
- Variable operating conditions.
- Fundamentally ambiguous lifetime predictions.

These examples are not an exhaustive test specification. Develop additional tests based on your investigation.

Evaluate whether the chosen algorithms recover meaningful physical parameters when the parameters are identifiable.

Equally importantly, verify that the system recognizes situations in which a confident conclusion is scientifically unjustified.

A correctly reported inconclusive result is a successful outcome when the measurements do not contain sufficient information.

Critically evaluate the methodology against both synthetic ground truth and the real experimental datasets.

Do not claim long-term predictive validation unless suitable long-term reference data are actually available.

## 14. Development approach and autonomy

You are acting as an experienced interdisciplinary team consisting of:

- A physicist.
- A reliability engineer.
- A measurement-system specialist.
- A statistician.
- A data scientist.
- A scientific software engineer.
- A full-stack web developer.

Exercise independent judgment throughout the project.

Begin by investigating the experimental files and critically reviewing the physical and statistical assumptions.

Develop your own proposed methodology and architecture.

Consider multiple possible solutions before committing to an implementation.

Where important assumptions are uncertain, use reasonable configurable defaults and explain their consequences.

Challenge any requirement that appears scientifically unjustified or technically counterproductive.

Do not follow illustrative mathematical models or suggested technologies merely because they are mentioned in this document.

Use your own reasoning to improve the specification where appropriate.

Make reasonable and reversible engineering decisions independently. Do not interrupt development for routine technical choices.

Request clarification only when a genuinely important domain-specific ambiguity cannot be resolved from the available evidence and materially affects the results.

Maintain a record of important scientific and architectural decisions.

Proceed beyond the investigation and planning stages to implement, test and deliver a complete working application.

Iteratively evaluate the results and improve the methodology when shortcomings are discovered.

## 15. Expected deliverables

Deliver:

- A complete working web application.
- Source code.
- Installation and deployment instructions.
- User documentation.
- Scientific and mathematical methodology documentation.
- Automated tests and validation datasets.
- Analysis results for the supplied experimental files.
- Example Word and PDF engineering reports.
- Documentation of assumptions, limitations and important implementation decisions.
- Recommendations for improving the experimental QA procedure.
- Recommendations for future historical learning and lifetime prediction.

The final system should be useful in routine industrial QA while remaining scientifically trustworthy.

**The objective is not to produce the most sophisticated mathematical model, the most favorable QA result, or the most impressive numerical prediction.**

**The objective is to extract as much reliable and practically useful information as possible from imperfect experimental measurements, understand the limitations of that information, and develop a system that can improve as additional evidence becomes available.**