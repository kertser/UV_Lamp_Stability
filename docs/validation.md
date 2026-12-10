# Reference dataset verification

The following results were generated locally with the default provisional settings. They are descriptive screening outputs, not approved manufacturer acceptance results. The workbook was treated as the same measurement-table format as the CSV files.

Rates are the UVIS change of the assessed regime (negative = loss) with 95 % interval; stabilization limit ±2 %/100 h, lifetime-compatible rate 0.558 %/100 h. `history_04152026-04282026_1777453366.xlsx` is byte-identical to `4.xlsx` and gives identical results.

| File | Lamp | Verdict | Assessed regime | Rate, %/100 h (95 % CI) | Optical life L80 |
|---|---|---|---|---|---|
| `1.csv` | 1 | NOT STABILIZED | 64–177 h | −6.55 (−7.07, −6.04) | — |
| | 2 | NOT STABILIZED | 123–177 h | −9.71 (−15.1, −4.31) | — |
| `2.csv` | 1 | NOT STABILIZED | 117–176 h | −11.4 (−14.5, −8.28) | — |
| | 2 | NOT STABILIZED | 0–164 h | −25.4 (−27.1, −23.7) | — |
| `3.csv` | 1 | NOT STABILIZED | 57–105 h | −19.2 (−22.4, −16.1) | — |
| | 2 | NOT STABILIZED | 57–105 h | −26.7 (−30.5, −23.0) | — |
| `4.xlsx` | 1 | **STABILIZED** | 69–320 h | −1.37 (−2.10, −0.64) | ≈1,626 h (1,061–3,477 h) — 4,000 h: NO |
| | 2 | **STABILIZED** | 240–320 h | −0.22 (−0.95, +0.50) | ≈10,016 h (≥2,349 h) — 4,000 h: UNDETERMINED |
| `155 mm.csv` | 1 | NOT STABILIZED | 8–119 h | −3.21 (−4.26, −2.16) | — |
| | 2 | NOT STABILIZED | 8–119 h | −5.82 (−6.66, −4.99) | — |
| `95mm.csv` | 1 | NOT STABILIZED | 1–119 h | −8.35 (−9.68, −7.01) | — |
| | 2 | NOT STABILIZED | 30–119 h | −28.2 (−28.7, −27.7) | — |
| `OPE000400.xlsx` | 1 | NOT STABILIZED | 1–181 h | −6.31 (−6.79, −5.83) | — |
| | 2 | **STABILIZED** | 106–181 h | −0.59 (−2.14, +0.95) | ≈3,758 h (≥1,043 h) — UNDETERMINED |
| `OPF000420.xlsx` | 1 | NOT STABILIZED | 22–69 h | −15.1 (−18.1, −12.1) | — |
| | 2 | STABILIZING | 22–69 h | −21.5 (−35.4, −7.5) | — |
| `history_0922…csv` | 1 | NOT STABILIZED | 14–89 h | −3.06 (−4.35, −1.77) | — |
| | 2 | STABILIZING | 1–89 h | −1.73 (−3.25, −0.21); latest 48 h −4.5 | — |

**Calibration rationale.** Across the ten files the assessed-regime rates split into two groups: lamps whose output visibly settles (4.xlsx both lamps, OPE000400 lamp 2) at |rate| ≤ 1.4 %/100 h, and lamps that keep declining at ≥ 3 %/100 h. The 2 %/100 h limit sits in that gap; with 0.1 mA logging steps an 80 h regime resolves rates to about ±0.7–1.5 %/100 h, so the limit is decidable. A 1 %/100 h limit could not be demonstrated for any lamp at this logging resolution (every lamp became indeterminate or failing), which is a property of the instrument, not of the lamps.

**Degradation is still reported.** Passing does not hide aging: 4.xlsx lamp 1 is stabilized (transient over at ≈69 h) but its regime rate of 1.37 %/100 h is 2.5× the lifetime-compatible rate, so its optical life L80 ≈1,600 h and the 4,000 h verdict is NO. The screening result is therefore `CONDITIONAL PASS`, not an unconditional pass.

Statistical MTBF: every file has zero catastrophic failures; e.g. 4.xlsx (641 lamp-h) gives MTBF ≥ 699 h (60 %) / ≥ 278 h (90 %) — a weak bound by construction.

Detailed per-lamp results, checksums and reports are in [`analysis-results/`](../analysis-results/).

## What these checks establish

- CSV and XLSX ingestion, two-lamp grouping, and report generation work on all ten supplied files (CSV and XLSX, up to ≈11 MB).
- Operating hours come from timestamp/electrical integration, not the age counter.
- Age counter changes, signals outside the nominal range, and persistent optical discontinuities are surfaced.
- Results do not infer a physical cause for UVIS changes or claim long-term lifetime qualification.

## What they do not establish

The datasets contain no independent ground truth for physical lamp age, calibrated total UV output, sensor drift, optical-path degradation, or subsequent lifetime. They cannot validate the stabilization thresholds or demonstrate general predictive performance. The unit tests include synthetic checks for counter resets, UVIS saturation, a persistent optical step, UVTS channel association, quantization-limited flat trends, synthetic stabilization scenarios (plateau, converging transient, transient + persistent aging), and deliberate lifetime withholding; these check implementation behavior rather than field accuracy.
