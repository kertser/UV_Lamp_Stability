# MP UV Lamp QA

A local-first, dependency-free engineering tool for inspecting medium-pressure UV lamp operating histories. It reads CSV/XLSX files, reconstructs operating time from timestamped electrical evidence, diagnoses UVIS data quality, screens stabilization, and exports reproducible reports. Analysis is performed locally; uploads are held in memory and are not sent to external services.

## Run locally

Python 3.11 or later is required; no third-party packages are needed.

```powershell
python -m lamp_qa.server
```

Open <http://127.0.0.1:8765/>. The server binds to loopback by default. Keep it on loopback unless you have deliberately configured a trusted, protected network deployment.

Docker is optional:

```powershell
docker compose up --build
```

Compose publishes only on `127.0.0.1:8765` and runs the container read-only as a non-root user.

## Analyze files from the command line

```powershell
python -m lamp_qa "Lamps Operating History Examples\1.csv" "Lamps Operating History Examples\4.xlsx"
```

Reports are written to `lamp-qa-results` as JSON, HTML, Word (`.docx`), and PDF. Choose formats and an output directory as needed:

```powershell
python -m lamp_qa "Lamps Operating History Examples\1.csv" --formats json html --out-dir results
python -m lamp_qa "Lamps Operating History Examples\1.csv" --initial-age-hours 128 --rated-power-kw 3.0
python -m lamp_qa "Lamps Operating History Examples\1.csv" --metadata-json test-metadata.json
python -m lamp_qa "Lamps Operating History Examples\1.csv" --settings-json config\default_settings.json
```

`--initial-age-hours` is the operator-confirmed physical age at the first timestamp in that file. `--rated-power-kw` should be provided only when verified. A JSON metadata object may also contain `batch_id`, `manufacturer`, `lamp_model`, `initial_physical_age_hours`, `rated_power_kw`, and `calibration_verified`.

## Validation

Run the dependency-free automated tests:

```powershell
python -m unittest discover -s tests -v
```

Analyze all supplied reference files (results are in `analysis-results/`):

```powershell
python -m lamp_qa (Get-ChildItem "Lamps Operating History Examples" -File).FullName --out-dir analysis-results
```

## Scientific interpretation

The application separates reconstructed elapsed operating time from the recorded lamp-age counter and never treats the counter as authoritative. The provisional default sensor correction is `UVIS - 4 mA`; values outside 4–20 mA are excluded from quantitative trends. UVIS is a local relative optical sensor, not a direct measurement of total lamp UV output. A stable trend does not prove absolute output acceptability or lifetime compliance.

Stabilization is decided from the UVIS loss rate of the *current stable regime* — the data after the last statistically significant slope change (at least 48 h, ending at the latest data) — with an autocorrelation- and quantization-aware 95 % interval. A lamp is `STABILIZED` when that rate is within ±2 %/100 h (≈1 % per 48 h), the interval is resolvable (half-width ≤ 4 %/100 h), the latest 48 h do not contradict it, no burn-in transient remains, and this has held for 72 h. Decelerating lamps are `STABILIZING` with projected additional burn-in; continuing loss is `NOT STABILIZED`; unresolvable data is `INDETERMINATE`. The assessment window can be chosen interactively on the optical chart. Criteria are configurable engineering defaults calibrated on the supplied files, not a validated manufacturer acceptance rule (see [methodology](docs/methodology.md) and [validation](docs/validation.md)).

For each lamp the app also reports **optical life L80** (the internal MTBF surrogate: hours to 80 % of the stabilized output at the regime rate, with 95 % range, retention table and a 4,000 h YES/NO/UNDETERMINED verdict) and a **statistical MTBF** zero-failure lower bound (`T/−ln(1−CL)`, 60 %/90 %). Both are low-confidence by nature and labelled as such.

See [the methodology notes](docs/methodology.md), [operator guide](docs/user-manual.md), and [reference verification results](docs/validation.md) for assumptions, limitations, and dataset outcomes.

## Project layout

- `lamp_qa/ingest.py` — CSV/XLSX parsing and channel recognition.
- `lamp_qa/analysis.py` — operating time, electrical/optical diagnostics, stabilization integration and conservative lifetime eligibility.
- `lamp_qa/stability.py` — rate-based stabilization engine (window rates, trend models, bootstrap projections, verdicts).
- `lamp_qa/server.py`, `lamp_qa/web/` — local web interface and API.
- `lamp_qa/reports.py` — HTML, DOCX and PDF exports.
- `tests/` — synthetic checks and reference-file regression tests.
- `config/default_settings.json` — provisional engineering defaults.

The current implementation is a transparent QA screening foundation, not a validated lifetime predictor or a complete project-history database. Its limitations are documented rather than hidden.
