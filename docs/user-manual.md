# Operator guide

## 1. Prepare test information

Upload CSV files (preferred) or XLSX workbooks. The first worksheet is read. Files may contain multiple reactor lamp channels; each channel is analyzed separately. If a lamp's initial physical age at the first timestamp is documented, enter that value. Do not infer it from an unverified age counter. Supply rated kW only from a reliable lamp/reactor record. Confirm UVIS calibration only when the sensor's calibration and applicable measurement range are actually verified.

## 2. Review the results

Select a file tab, then a lamp card. Each card shows the verdict, the loss rate of the assessed regime on a logarithmic gauge (green = stabilization zone, tick = lifetime-compatible rate) and the optical life L80. The lamp panel contains:

- **Optical output chart** (top, full width): normalized UVIS with hourly 10–90 % band, fitted model, conditional extrapolation and the green-shaded **assessment window**.
- **Interactive window selection**: drag across the optical chart to select any interval. The panel below shows its loss rate, 95 % interval, verdict against the limit and the implied L80. *Assess from … → end* re-runs the analysis for that lamp with the selection start as the assessment window (the window always ends at the latest data, because stabilization concerns the current state). The window is then marked *manual*; *↺ Automatic window* restores the engine's choice. Manual windows are recorded in exports.
- **Verdict** with reasons, QA screening, nominal 100 h assessment.
- **Key figures**: regime loss rate with 95 % interval, multiple of the lifetime-compatible rate, assessment window and latest-48 h rate, additional burn-in needed, trend model, electrical and sensor quality.
- **Optical life & MTBF**: L80 (internal MTBF surrogate) with 95 % range and 4,000 h verdict, expected UV retention at 500–4,000 h, and the zero-failure statistical MTBF lower bounds (60 %/90 %). The file header summarizes these for all lamps.
- **Recommended actions**, local loss-rate chart, electrical charts, data-quality notes, events, technical details, and a comparison of all lamps in the file.

The UVIS curve is normalized to the first informative measurement and is not a calibrated total-output plot. Out-of-range readings do not enter the trend. A curve that looks flat at full scale may still be degrading; rely on the rate verdict. The stabilization criteria (window, confirmation, max. loss rate, residual transient) can be changed in the sidebar; longer windows resolve coarsely quantized signals at the cost of later decisions.

The original age counter is shown as a range and any age decreases are flagged. Long data gaps do not count as operating time. If the file starts after ignition or contains restarts, check the event notes and confirm the timeline independently where possible.

## 3. Interpret lifetime carefully

`NOT ESTIMABLE` is an expected result for short tests or unverified sensors. Optical life L80 is a constant-rate extrapolation of the stabilized regime with LOW confidence; use the 95 % lower bound for decisions and confirm with long-term monitoring. The statistical MTBF from a burn-in with zero failures is only a weak lower bound. The separate *lifetime projection* (age-anchored) remains `NOT ESTIMABLE` unless physical age and calibration are confirmed.

## 4. Export

Use the buttons above the results: **⬇ PDF report**, **⬇ Word**, **⬇ HTML** (self-contained, printable) or **⬇ JSON** (full analysis data). PDF, Word and HTML reports carry the Atlantium branding and contain the executive summary, per-lamp verdicts, all charts (optical output, loss rate, electrical), key-figure and comparison tables, optical life/MTBF, recommended actions, settings and the source checksum, engine version, assumptions, warnings and scientific limitations. Manual assessment windows are included. The CLI exports the same formats in batch.

## Data handling and access

Files are processed in memory and are not stored by the application; browser downloads follow the browser's normal download settings. A local run (`python -m lamp_qa.server`) listens only on `127.0.0.1`. The hosted instance (`https://lampqa.atlantium.com`) is served through a Caddy HTTPS proxy, but the application has no user authentication; access must be restricted by the proxy or network configuration. If the site works externally but a corporate computer reports `NXDOMAIN`, contact IT to configure internal DNS for the hostname.
