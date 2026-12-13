# MP UV Lamp QA

**Atlantium Technologies** engineering tool for inspecting medium-pressure UV lamp operating histories. It reads CSV/XLSX files, reconstructs operating time from timestamped electrical evidence, diagnoses UVIS data quality, screens stabilization, and exports branded, reproducible reports (PDF, Word, HTML, JSON). Uploads are processed in memory on the server, never stored, and never sent to external services.

## Run locally

Python 3.11 or later is required. Runtime dependencies (`matplotlib` for report charts, `python-docx` for Word and `reportlab` for PDF) are pinned in `uv.lock`:

```powershell
uv sync
uv run python -m lamp_qa.server
```

Open <http://127.0.0.1:8765/>. The server binds to loopback by default; for network access use the Docker/Caddy deployment below.

## Deploy with Docker and Caddy (lampqa.atlantium.com)

Choose either a dedicated Caddy on a new host or the existing-Caddy setup below. The application has **no user authentication**. Anyone who can reach the proxy can use the application unless access controls are configured. Restrict access to a trusted network/VPN or add access control to the active proxy configuration.

### Dedicated Caddy

The default compose stack runs two containers: `lamp-qa` (the app, read-only, non-root, not published on the host) and `caddy` (HTTPS reverse proxy on ports 80/443, HTTP/3 on 443/udp, gzip/zstd, HSTS, 60 MB upload limit, upstream health checks). Do not use this mode if another proxy already occupies those ports.

```bash
cp .env.example .env          # set LAMPQA_DOMAIN and the TLS mode
docker compose up -d --build
docker compose logs -f caddy  # watch certificate issuance
```

1. Point the DNS record `lampqa.atlantium.com` at the Docker host and allow inbound 80/tcp, 443/tcp and 443/udp.
2. Choose the TLS mode with `LAMPQA_TLS` in `.env`:
   - *empty* — automatic Let's Encrypt/ZeroSSL certificate. Requires the host to be reachable from the internet on ports 80/443. To register an ACME e-mail, use `LAMPQA_TLS=tls it@atlantium.com`.
   - `tls /etc/caddy/certs/lampqa.crt /etc/caddy/certs/lampqa.key` — corporate or wildcard certificate. Place the PEM files in `deploy/certs/` (git-ignored).
   - `tls internal` — Caddy's private CA for internal/VPN-only hosts. Distribute the root certificate to clients: `docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ./lampqa-root.crt`.
3. Update after `git pull` with `docker compose up -d --build`. Certificates persist in the `caddy_data` volume.

### Existing Caddy on the same Docker host

Use the existing reverse proxy for both sites. The app joins its Docker network with the alias `lampqa-app`; its port is not published on the host, but other containers on that network can access it directly. Use a trusted network. The dedicated Caddy service is disabled by a Compose profile in this mode. `deploy/Caddyfile` is not used by the existing proxy.

1. Make sure the existing proxy's Docker network is a user-defined network and find its name:

   ```bash
   docker inspect caddy-proxy --format '{{range $name, $config := .NetworkSettings.Networks}}{{println $name}}{{end}}'
   ```

   Replace `caddy-proxy` with the actual container name. If it has several networks, choose the one to which the app should connect. Copy `.env.example` to `.env` if needed and set, for example:

   ```dotenv
   CADDY_NETWORK=atl_web_calculator_calculator-network
   ```

2. Start the app using both files. Use the same `-f` arguments for future `config`, `up`, `ps` and other Compose commands in this mode:

   ```bash
   docker compose -f docker-compose.yml -f deploy/compose.existing-caddy.yml config --quiet
   docker compose -f docker-compose.yml -f deploy/compose.existing-caddy.yml up -d --build lamp-qa
   docker compose -f docker-compose.yml -f deploy/compose.existing-caddy.yml ps
   ```

   Do not enable the `standalone` profile here: it starts another Caddy and attempts to bind ports 80/443. If migrating from the local `docker-compose.override.yml` described in earlier deployment instructions, keep it as a backup; explicitly specifying both `-f` files does not load it automatically. Do not mix the two configurations.

3. Add a **separate** site block to the existing proxy's Caddyfile, without replacing its other sites. For example:

   ```caddyfile
   lampqa.atlantium.com {
       encode zstd gzip
       request_body {
           max_size 60MB
       }
       header {
           Strict-Transport-Security "max-age=31536000"
           -Server
       }
       reverse_proxy lampqa-app:8765 {
           health_uri /health
           health_interval 10s
           health_timeout 5s
           lb_try_duration 10s
       }
   }
   ```

   Ensure the DNS record points to this server's public origin address and choose TLS appropriate to the deployment. If Cloudflare proxying is enabled, public DNS lookups normally return Cloudflare addresses rather than the origin address; that is expected. The example uses Caddy's automatic public certificate, which requires public DNS and externally reachable ACME challenge ports; for a private deployment use a corporate certificate or `tls internal` and distribute the issuing CA certificate to clients. `LAMPQA_DOMAIN` and `LAMPQA_TLS` in this repository's `.env` configure only the dedicated Caddy, not an existing proxy.

4. Validate and reload the existing proxy using its actual container name and configuration path, then check the service:

   ```bash
   docker exec caddy-proxy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile &&
   docker exec caddy-proxy caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
   curl -fsS https://lampqa.atlantium.com/health
   ```

   For an internal CA, configure client trust before using `curl`. For later app updates, pull the changes and repeat the two-file `up -d --build lamp-qa` command above. Manage the existing Caddy and its certificates separately.

   If the site works externally but a computer on the corporate network gets `NXDOMAIN`, the internal DNS resolver may not know the public hostname (for example, because it serves its own `atlantium.com` zone). Ask IT to add/forward the hostname in internal DNS; changing the app's Docker configuration or Caddy routing will not fix an internal DNS lookup failure. Since the app has no login, do not expose it publicly unless access controls are configured on the active proxy (and, where appropriate, restrict direct origin access).

## Analyze files from the command line

```powershell
uv run python -m lamp_qa "Lamps Operating History Examples\1.csv" "Lamps Operating History Examples\4.xlsx"
```

Reports are written to `lamp-qa-results` as JSON, HTML, Word (`.docx`), and PDF. Choose formats and an output directory as needed:

```powershell
uv run python -m lamp_qa "Lamps Operating History Examples\1.csv" --formats pdf docx --out-dir results
uv run python -m lamp_qa "Lamps Operating History Examples\1.csv" --initial-age-hours 128 --rated-power-kw 3.0
uv run python -m lamp_qa "Lamps Operating History Examples\1.csv" --metadata-json test-metadata.json
uv run python -m lamp_qa "Lamps Operating History Examples\1.csv" --settings-json config\default_settings.json
```

`--initial-age-hours` is the operator-confirmed physical age at the first timestamp in that file. `--rated-power-kw` should be provided only when verified. A JSON metadata object may also contain `batch_id`, `manufacturer`, `lamp_model`, `initial_physical_age_hours`, `rated_power_kw`, and `calibration_verified`.

## Reports

PDF, Word and HTML reports share one layout with Atlantium branding (logo header, page numbers, *Mike Kertser, Atlantium Technologies 2026* footer): cover page, executive summary with per-lamp verdicts, test configuration and data integrity, batch comparison, optical life and reliability (L80, retention, MTBF), detailed per-lamp results with optical, loss-rate and electrical charts, conclusions and recommended actions, method and limitations, and appendices (settings, trend-model selection, event log, source columns and checksum). HTML reports are self-contained (embedded images, no scripts) and print cleanly to PDF. JSON contains the full analysis for reproducibility.

## Validation

Run the automated tests:

```powershell
uv run python -m unittest discover -s tests -v
```

Analyze all supplied reference files (results are in `analysis-results/`):

```powershell
uv run python -m lamp_qa (Get-ChildItem "Lamps Operating History Examples" -File).FullName --out-dir analysis-results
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
- `lamp_qa/server.py`, `lamp_qa/web/` — web interface and API.
- `lamp_qa/reports.py`, `lamp_qa/reporting/` — report model, matplotlib charts and the PDF/DOCX/HTML renderers.
- `lamp_qa/assets/` — Atlantium and Alpha-Numerical logos, banner and icons.
- `Dockerfile`, `docker-compose.yml`, `deploy/compose.existing-caddy.yml`, `deploy/Caddyfile`, `.env.example` — container deployment behind a dedicated or existing Caddy.
- `tests/` — synthetic checks, reference-file regression tests, report and server tests.
- `config/default_settings.json` — provisional engineering defaults.

The current implementation is a transparent QA screening foundation, not a validated lifetime predictor or a complete project-history database. Its limitations are documented rather than hidden.

---

Mike Kertser, Atlantium Technologies 2026
