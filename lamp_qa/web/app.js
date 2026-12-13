const $ = (selector) => document.querySelector(selector);
const fileInput = $("#files");
const analyzeButton = $("#analyze");
const statusLine = $("#status");
const fileList = $("#file-list");
const resultsSection = $("#results");
const emptyState = $("#empty-state");
const tabs = $("#file-tabs");
const dashboard = $("#dashboard");

let selectedFiles = [];
let analyses = [];
let requests = [];
let activeIndex = 0;
let activeLamp = 0;
let selection = null;

const LAMP_COLORS = ["#0e7c86", "#6d4bd8", "#d9822b", "#c2416b", "#2f6fd6", "#5b8c2a"];
const STATUS_META = {
  "STABLE FROM START": { tone: "good", icon: "✓", text: "Optical output was steady from the start of the record." },
  STABILIZED: { tone: "good", icon: "✓", text: "Burn-in transient has decayed and the loss rate is demonstrably within the limit." },
  STABILIZING: { tone: "warn", icon: "◔", text: "Output is converging, but the stabilization criteria are not yet met." },
  "NOT STABILIZED": { tone: "bad", icon: "✕", text: "Optical output is still changing faster than the stabilization criterion." },
  INDETERMINATE: { tone: "muted", icon: "?", text: "The data cannot resolve whether the lamp is stabilized." },
};
const QA_TONE = { PASS: "good", "CONDITIONAL PASS": "good", "HOLD / EXTEND TEST": "bad", "INSUFFICIENT DATA": "muted" };

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
function num(value, digits = 2, fallback = "—") {
  return value == null || !Number.isFinite(Number(value)) ? fallback : Number(value).toFixed(digits);
}
function signed(value, digits = 2) {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  const v = Number(value);
  return `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(digits)}`;
}
function hours(value) {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  const v = Number(value);
  return v >= 1000 ? `${(v / 1000).toFixed(1)} kh` : `${Math.round(v)} h`;
}
function toneOfStatus(status) { return (STATUS_META[status] || STATUS_META.INDETERMINATE).tone; }

// ---------- File selection ----------
function setFiles(files) {
  selectedFiles = files.filter((file) => /\.(csv|xlsx)$/i.test(file.name));
  fileList.innerHTML = selectedFiles.map((file) => `<span class="file-chip"><b>${esc(file.name)}</b>${(file.size / 1024).toFixed(0)} KB</span>`).join("");
  analyzeButton.disabled = selectedFiles.length === 0;
  statusLine.textContent = selectedFiles.length ? `${selectedFiles.length} file${selectedFiles.length === 1 ? "" : "s"} ready.` : "Select at least one CSV or XLSX file.";
}
fileInput.addEventListener("change", () => setFiles(Array.from(fileInput.files || [])));
const dropZone = $("#drop-zone");
["dragenter", "dragover"].forEach((name) => dropZone.addEventListener(name, (event) => { event.preventDefault(); dropZone.classList.add("drag"); }));
["dragleave", "drop"].forEach((name) => dropZone.addEventListener(name, (event) => { event.preventDefault(); dropZone.classList.remove("drag"); }));
dropZone.addEventListener("drop", (event) => setFiles(Array.from(event.dataTransfer?.files || [])));

function readSettings() {
  const settings = {};
  document.querySelectorAll("[data-setting]").forEach((input) => {
    if (input.value !== "") settings[input.dataset.setting] = Number(input.value);
  });
  return settings;
}
function updateLifetimeHint() {
  const s = readSettings();
  const k = -Math.log(s.minimum_retention) / s.service_lifetime_hours * 1e4;
  $("#lifetime-rate-hint").innerHTML = Number.isFinite(k)
    ? `Reference: ${Math.round(s.minimum_retention * 100)}% retention at ${s.service_lifetime_hours} h corresponds to a constant loss rate of <b>${k.toFixed(2)} %/100 h</b>.`
    : "";
}
document.querySelectorAll("[data-setting]").forEach((input) => input.addEventListener("input", updateLifetimeHint));
updateLifetimeHint();

function bytesToBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let offset = 0; offset < bytes.length; offset += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(offset, Math.min(offset + 0x8000, bytes.length)));
  }
  return btoa(binary);
}

async function postAnalysis(body) {
  const response = await fetch("/api/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(`${body.filename}: ${payload.error || `analysis failed (${response.status})`}`);
  return payload.analysis;
}

// Re-run the analysis of the active file with a manual assessment-window start for one lamp (null = automatic).
async function reassess(lampId, startHours) {
  const body = requests[activeIndex];
  if (!body) return;
  const starts = { ...(body.metadata.assessment_start_hours || {}) };
  if (startHours == null) delete starts[lampId]; else starts[lampId] = Number(startHours.toFixed(2));
  const next = { ...body, metadata: { ...body.metadata, assessment_start_hours: starts } };
  statusLine.textContent = `Re-assessing lamp ${lampId}…`;
  dashboard.classList.add("busy");
  try {
    analyses[activeIndex] = await postAnalysis(next);
    requests[activeIndex] = next;
    selection = null;
    renderTabs();
    renderActive();
    statusLine.textContent = startHours == null
      ? `Lamp ${lampId}: automatic assessment window restored.`
      : `Lamp ${lampId}: re-assessed from ${startHours.toFixed(0)} h to end of record.`;
  } catch (error) {
    statusLine.textContent = error instanceof Error ? error.message : "Re-assessment failed.";
  } finally {
    dashboard.classList.remove("busy");
  }
}

analyzeButton.addEventListener("click", async () => {
  if (!selectedFiles.length) return;
  const results = [];
  const bodies = [];
  analyzeButton.disabled = true;
  analyzeButton.classList.add("busy");
  try {
    for (let index = 0; index < selectedFiles.length; index += 1) {
      const file = selectedFiles[index];
      statusLine.textContent = `Analyzing ${file.name} (${index + 1}/${selectedFiles.length})…`;
      const body = {
          filename: file.name,
          content_base64: bytesToBase64(await file.arrayBuffer()),
          metadata: {
            batch_id: $("#batch-id").value.trim(),
            manufacturer: $("#manufacturer").value.trim(),
            initial_physical_age_hours: $("#initial-age").value || null,
            rated_power_kw: $("#rated-power").value || null,
            calibration_verified: $("#calibration-verified").checked,
          },
          settings: readSettings(),
      };
      results.push(await postAnalysis(body));
      bodies.push(body);
    }
    analyses = results;
    requests = bodies;
    activeIndex = 0;
    activeLamp = 0;
    selection = null;
    emptyState.hidden = true;
    resultsSection.hidden = false;
    renderTabs();
    renderActive();
    statusLine.textContent = `${analyses.length} file${analyses.length === 1 ? "" : "s"} analyzed.`;
    $("#engine-version").textContent = analyses[0]?.analysis_engine_version || "–";
  } catch (error) {
    statusLine.textContent = error instanceof Error ? error.message : "Analysis failed.";
  } finally {
    analyzeButton.disabled = selectedFiles.length === 0;
    analyzeButton.classList.remove("busy");
  }
});

// ---------- Rendering ----------
function renderTabs() {
  tabs.innerHTML = "";
  analyses.forEach((analysis, index) => {
    const button = document.createElement("button");
    const tone = QA_TONE[analysis.summary.overall_screening] || "muted";
    button.className = `file-tab${index === activeIndex ? " active" : ""}`;
    button.setAttribute("role", "tab");
    button.setAttribute("aria-selected", String(index === activeIndex));
    button.innerHTML = `<i class="dot ${tone}"></i>${esc(analysis.source.filename)}`;
    button.addEventListener("click", () => { activeIndex = index; activeLamp = 0; selection = null; renderTabs(); renderActive(); });
    tabs.appendChild(button);
  });
}

function lossNow(lamp) {
  const r = lamp.stabilization.current_rate_percent_per_100h;
  return r == null ? null : -r;
}

function gauge(lamp) {
  // Log-scale position of |current rate| between 0.1 and 100 %/100 h.
  const crit = lamp.stabilization.criteria;
  const loss = lossNow(lamp);
  const pos = (v) => Math.min(100, Math.max(0, ((Math.log10(Math.max(v, 0.1)) + 1) / 3) * 100));
  const ci = lamp.stabilization.current_rate_ci95_percent_per_100h;
  let ciBar = "";
  if (ci) {
    const a = Math.abs(ci[0]); const b = Math.abs(ci[1]);
    const lo = ci[0] <= 0 && ci[1] >= 0 ? 0.1 : Math.min(a, b);
    const hi = Math.max(a, b);
    ciBar = `<span class="gauge-ci" style="left:${pos(lo)}%;width:${Math.max(1, pos(hi) - pos(lo))}%"></span>`;
  }
  return `<div class="gauge" title="Current |rate| on a log scale">
    <div class="gauge-track"><span class="gauge-ok" style="width:${pos(crit.max_loss_rate_percent_per_100h)}%"></span>${ciBar}
      ${loss == null ? "" : `<span class="gauge-needle" style="left:${pos(Math.abs(loss))}%"></span>`}
      <span class="gauge-tick life" style="left:${pos(crit.lifetime_rate_percent_per_100h)}%" title="Lifetime-equivalent rate"></span>
    </div>
    <div class="gauge-scale"><span>0.1</span><span>1</span><span>10</span><span>100 %/100 h</span></div>
  </div>`;
}

function tQuantile(df) {
  const z = 1.959964;
  df = Math.max(df, 1);
  return z + (z ** 3 + z) / (4 * df) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * df ** 2);
}

// Browser port of stability.window_rate (OLS on log hourly medians, lag-1 inflation, quantization-step floor).
function windowRate(lamp, x0, x1, zero) {
  const seg = lamp.series.optical.filter((p) => p.t >= x0 && p.t <= x1 && p.rel > 0);
  const segIds = new Set(seg.map((p) => p.seg));
  if (segIds.size > 1) return { error: "Selection spans a discontinuity or counter reset; select within one segment." };
  if (seg.length < 6) return { error: "Select at least 6 hours of data." };
  const x = seg.map((p) => p.t);
  const y = seg.map((p) => Math.log(p.rel));
  const n = x.length;
  const mx = x.reduce((a, b) => a + b, 0) / n;
  const my = y.reduce((a, b) => a + b, 0) / n;
  let sxx = 0; let sxy = 0;
  for (let i = 0; i < n; i += 1) { sxx += (x[i] - mx) ** 2; sxy += (x[i] - mx) * (y[i] - my); }
  const slope = sxy / sxx;
  const res = y.map((v, i) => v - (my + slope * (x[i] - mx)));
  const ss = res.reduce((a, r) => a + r * r, 0);
  let r1 = 0;
  for (let i = 1; i < n; i += 1) r1 += res[i] * res[i - 1];
  r1 = ss > 0 ? Math.min(Math.max(r1 / ss, 0), 0.9) : 0;
  let se = Math.sqrt((ss / Math.max(n - 2, 1)) / sxx * ((1 + r1) / (1 - r1)));
  const span = x[n - 1] - x[0];
  const signal = seg.map((p) => p.ma - zero).sort((a, b) => a - b)[Math.floor(n / 2)];
  const resolution = lamp.optical.uvis_resolution_ma;
  if (resolution && signal > 0) se = Math.sqrt(se ** 2 + ((resolution / signal) / span) ** 2 / 3);
  const nEff = Math.max(n * (1 - r1) / (1 + r1), 3);
  const half = tQuantile(nEff - 2) * se;
  const k = 1e4;
  return { x0: x[0], x1: x[n - 1], n, rate: slope * k, low: (slope - half) * k, high: (slope + half) * k, half: half * k };
}

function selectionPanel(analysis, lamp) {
  const s = lamp.stabilization;
  const w = s.assessment_window || {};
  const limit = s.criteria.max_loss_rate_percent_per_100h;
  const manual = w.source === "manual";
  const current = `<div class="sel-current"><span class="pill ${manual ? "warn" : "muted"} small">${esc(w.source || "automatic")} window</span>
    <span>${w.start_hours == null ? "no resolvable window" : `${hours(w.start_hours)} → ${hours(w.end_hours)} (${hours(w.hours)})`}</span>
    ${manual || w.requested_start_hours != null ? `<button class="ghost-button" data-reset-window>↺ Automatic window</button>` : ""}</div>`;
  if (!selection) {
    return `${current}<p class="sel-hint">Drag across the optical chart to measure the loss rate of any interval. The engine judges stabilization on a window ending at the latest data; you can apply the start of your selection as the assessment window.</p>`;
  }
  const r = windowRate(lamp, selection.x0, selection.x1, analysis.settings.sensor_zero_ma);
  if (r.error) return `${current}<p class="sel-hint bad">${esc(r.error)}</p>`;
  const loss = -r.rate;
  let verdict; let tone;
  if (r.half > 2 * limit) { verdict = `Not resolvable — 95% half-width ${num(r.half, 2)} exceeds ${num(2 * limit, 1)} %/100 h`; tone = "muted"; }
  else if (Math.abs(r.rate) <= limit) { verdict = `Within ±${limit} %/100 h stabilization limit`; tone = "good"; }
  else if (-r.high > limit || r.low > limit) { verdict = `Clearly outside ±${limit} %/100 h`; tone = "bad"; }
  else { verdict = `Exceeds ±${limit} %/100 h (not conclusively)`; tone = "warn"; }
  const ln = -Math.log(analysis.settings.minimum_retention);
  const l80 = loss > 0 ? ln / (loss / 1e4) : null;
  const end = lamp.series.optical.length ? lamp.series.optical[lamp.series.optical.length - 1].t : r.x1;
  const toEnd = end - r.x1 > 2;
  return `${current}
    <div class="sel-result tone-${tone}">
      <div><label>Selection</label><strong>${num(r.x0, 0)}–${num(r.x1, 0)} h</strong><small>${num(r.x1 - r.x0, 0)} h · ${r.n} hourly points</small></div>
      <div><label>Loss rate</label><strong>${signed(loss)} <em>%/100 h</em></strong><small>95% CI ${signed(-r.high)} … ${signed(-r.low)}</small></div>
      <div><label>Assessment</label><strong class="pill ${tone}">${esc(verdict)}</strong><small>${l80 ? `L${Math.round(analysis.settings.minimum_retention * 100)} at this rate ≈ ${hours(l80)}` : "no loss resolved in this interval"}</small></div>
      <div class="sel-actions">
        <button class="primary-button small" data-apply-window>Assess from ${num(r.x0, 0)} h → end</button>
        <button class="ghost-button" data-clear-selection>Clear</button>
        ${toEnd ? `<small>Applying uses ${num(r.x0, 0)} h to the end of the record (${num(end, 0)} h): stabilization concerns the current state.</small>` : ""}
      </div>
    </div>`;
}

function reliabilityCard(analysis, lamp) {
  const rel = lamp.reliability;
  if (!rel) return "";
  const life = rel.optical_life;
  const svc = analysis.settings.service_lifetime_hours;
  const meets = life.meets_service_lifetime;
  const meetsTone = meets === "YES" ? "good" : meets === "NO" ? "bad" : "warn";
  const retention = (life.retention || []).map((r) => `<tr><td>${r.hours.toLocaleString()} h</td><td>${num(r.expected_percent, 1)}%</td><td>${num(r.lower95_percent, 1)}%</td></tr>`).join("");
  const mtbf = rel.statistical_mtbf;
  const bounds = mtbf.lower_bounds.map((b) => `<div><label>MTBF ≥ (${Math.round(b.confidence * 100)}% conf.)</label><strong>${hours(b.mtbf_lower_bound_hours)}</strong></div>`).join("");
  const caveats = (life.caveats || []).map((c) => `<li>${esc(c)}</li>`).join("");
  return `<div class="card reliability">
    <div class="card-head"><div><h4>Optical life &amp; MTBF estimate</h4><p>${esc(life.definition)} ${life.basis ? `Basis: ${esc(life.basis)}.` : ""}</p></div>
      <span class="pill ${life.confidence === "LOW" ? "warn" : "muted"} small">confidence: ${esc(life.confidence)}</span></div>
    <div class="rel-grid">
      <div class="rel-main">
        <label>Optical life L${Math.round(analysis.settings.minimum_retention * 100)} (internal MTBF)</label>
        <strong>${esc(life.l80_display)}</strong>
        <span class="pill ${meetsTone}">${meets === "YES" ? "✓" : meets === "NO" ? "✕" : "?"} ${svc.toLocaleString()} h service life: ${esc(meets)}</span>
        ${life.total_physical_hours_at_l80 ? `<small>≈ ${hours(life.total_physical_hours_at_l80)} total physical hours at L80</small>` : ""}
      </div>
      ${retention ? `<table class="rel-table"><thead><tr><th>After</th><th>Expected UV</th><th>95% worst case</th></tr></thead><tbody>${retention}</tbody></table>` : ""}
      <div class="rel-mtbf">
        <h5>Statistical MTBF (catastrophic failures)</h5>
        <p>${mtbf.observed_failures} failures in ${hours(mtbf.test_hours)} of test.</p>
        <div class="rel-bounds">${bounds}</div>
        <small>${esc(mtbf.note)}</small>
      </div>
    </div>
    ${caveats ? `<ul class="caveats">${caveats}</ul>` : ""}
  </div>`;
}

function lampCard(lamp, index) {
  const s = lamp.stabilization;
  const meta = STATUS_META[s.status] || STATUS_META.INDETERMINATE;
  const loss = lossNow(lamp);
  const rateLabel = loss == null ? "rate not resolved" : loss >= 0 ? "loss rate now" : "rising now";
  return `<button class="lamp-card ${index === activeLamp ? "active" : ""}" data-lamp="${index}" style="--lamp:${LAMP_COLORS[index % LAMP_COLORS.length]}">
    <div class="lamp-card-head"><span class="lamp-name"><i></i>Lamp ${esc(lamp.lamp_id)}</span><span class="pill ${meta.tone}">${meta.icon} ${esc(s.status)}</span></div>
    <div class="lamp-card-rate"><strong>${loss == null ? "—" : num(Math.abs(loss), 2)}</strong><span>%/100 h<br><small>${rateLabel}</small></span></div>
    ${gauge(lamp)}
    <div class="lamp-card-foot">
      <span><b>${signed(lamp.optical.recorded_interval_uv_change_percent, 1)}%</b> UVIS over record</span>
      <span><b>${s.rate_vs_lifetime_limit == null ? "—" : `${num(Math.abs(s.rate_vs_lifetime_limit), Math.abs(s.rate_vs_lifetime_limit) < 10 ? 1 : 0)}×`}</b> lifetime rate</span>
      <span><b>${lamp.reliability?.optical_life?.l80_hours ? `≈${hours(lamp.reliability.optical_life.l80_hours)}` : lamp.reliability?.optical_life?.l80_lower95_hours ? `≥${hours(lamp.reliability.optical_life.l80_lower95_hours)}` : "—"}</b> L80 life</span>
    </div>
  </button>`;
}

function fileHeader(analysis) {
  const counts = {};
  analysis.lamps.forEach((lamp) => { counts[lamp.stabilization.status] = (counts[lamp.stabilization.status] || 0) + 1; });
  const tone = QA_TONE[analysis.summary.overall_screening] || "muted";
  const summary = Object.entries(counts).map(([k, v]) => `<span class="pill ${toneOfStatus(k)} small">${v} × ${esc(k)}</span>`).join("");
  const first = analysis.lamps[0];
  return `<section class="file-header tone-${tone}">
    <div>
      <p class="eyebrow">${esc(analysis.source.filename)} · ${analysis.source.row_count.toLocaleString()} rows · ${esc(first?.recorded_start?.slice(0, 16))} → ${esc(first?.recorded_end?.slice(0, 16))}</p>
      <h2>${esc(analysis.summary.overall_screening)}</h2>
      <div class="pill-row">${summary}</div>
    </div>
    <p class="file-header-note">${fileReliability(analysis)}${esc(analysis.summary.lifetime_statement)}<br><span class="mono">SHA-256 ${esc(analysis.source.sha256.slice(0, 16))}…</span></p>
  </section>`;
}

function fileReliability(analysis) {
  const r = analysis.summary.reliability;
  if (!r) return "";
  const b = r.statistical_mtbf.lower_bounds;
  const life = r.optical_life_l80_median_hours ? `median L80 ≈ ${hours(r.optical_life_l80_median_hours)}${r.optical_life_l80_min_lower95_hours ? ` (worst 95% bound ${hours(r.optical_life_l80_min_lower95_hours)})` : ""}` : "L80 not estimable";
  return `<b>${r.stabilized_lamps}/${r.lamps} stabilized · ${life}</b><br>Statistical MTBF ≥ ${hours(b[0].mtbf_lower_bound_hours)} (60%) / ≥ ${hours(b[1].mtbf_lower_bound_hours)} (90%) from ${hours(r.statistical_mtbf.lamp_hours)} lamp-hours, 0 failures.<br>`;
}

function kpi(label, value, sub, tone = "") {
  return `<div class="kpi ${tone}"><label>${label}</label><strong>${value}</strong>${sub ? `<small>${sub}</small>` : ""}</div>`;
}

function lampDetail(analysis, lamp, index) {
  const s = lamp.stabilization;
  const meta = STATUS_META[s.status] || STATUS_META.INDETERMINATE;
  const model = s.model;
  const loss = lossNow(lamp);
  const ci = s.current_rate_ci95_percent_per_100h;
  const crit = s.criteria;
  const ciText = ci ? `95% CI ${signed(-ci[1])} … ${signed(-ci[0])} (loss +)` : "";
  const proj = s.projected_stabilization_hours;
  const issues = [...analysis.global_issues, ...lamp.issues];
  const kpis = [
    kpi("Current loss rate", loss == null ? "—" : `${signed(loss)} <em>%/100 h</em>`, `${ciText}${s.current_rate_quantization_limited ? " · quantization-limited" : ""}`, loss != null && Math.abs(loss) > crit.max_loss_rate_percent_per_100h ? "bad" : "good"),
    kpi("vs. lifetime rate", s.rate_vs_lifetime_limit == null ? "—" : `${num(s.rate_vs_lifetime_limit, 1)}×`, `limit ${num(crit.lifetime_rate_percent_per_100h, 2)} %/100 h for ${Math.round(analysis.settings.minimum_retention * 100)}% @ ${analysis.settings.service_lifetime_hours} h`, s.rate_vs_lifetime_limit > 2 ? "bad" : ""),
    kpi("Assessment window", s.assessment_window?.start_hours == null ? "—" : `${hours(s.assessment_window.start_hours)} → ${hours(s.assessment_window.end_hours)}`, `${esc(s.assessment_window?.source || "")} · latest ${crit.window_hours} h: ${signed(s.latest_window_rate_percent_per_100h == null ? null : -s.latest_window_rate_percent_per_100h)} %/100 h loss`, s.assessment_window?.source === "manual" ? "warn" : ""),
    kpi("UVIS change over record", `${signed(lamp.optical.recorded_interval_uv_change_percent, 1)}%`, `${hours(lamp.full_power_hours)} full-power · ${hours(lamp.reconstructed_operating_hours)} operating`),
    kpi("Additional burn-in needed", s.additional_test_hours == null ? (s.status === "STABILIZED" || s.status === "STABLE FROM START" ? "none" : "not projectable") : `≈ ${hours(s.additional_test_hours)}`, proj != null && !["STABILIZED", "STABLE FROM START"].includes(s.status) ? `criterion reached ≈ ${hours(proj)}${s.projected_stabilization_interval_hours ? ` (80%: ${hours(s.projected_stabilization_interval_hours[0])}–${hours(s.projected_stabilization_interval_hours[1])})` : ""}` : "incl. confirmation period", s.additional_test_hours != null ? "warn" : ""),
    kpi("Trend model", model ? esc(model.label) : "—", model ? `τ ${model.tau_hours == null ? "—" : `${num(model.tau_hours, 0)} h`}${model.tau_identifiable === false ? " (weak)" : ""} · aging ${signed(model.aging_rate_percent_per_100h == null ? null : -model.aging_rate_percent_per_100h)} %/100 h · residual transient ${num(model.remaining_transient_percent, 1)}%` : ""),
    kpi("Electrical", esc(lamp.electrical.stability), `${num(lamp.electrical.power_kw_median, 2)} kW median · ±${num(lamp.electrical.robust_power_variability_percent, 2)}% robust variation`, lamp.electrical.stability === "STABLE" ? "good" : "warn"),
    kpi("UVIS measurement", esc(lamp.optical.uvis_status), `${lamp.optical.uvis_valid_readings.toLocaleString()} informative readings · resolution ${num(lamp.optical.uvis_resolution_ma, 2)} mA`, lamp.optical.uvis_status === "RELIABLE" ? "good" : "warn"),
  ].join("");

  const reasonList = (s.reasons || []).map((r) => `<li>${esc(r)}</li>`).join("");
  const recos = (lamp.recommendations || []).map((r) => `<li>${esc(r)}</li>`).join("");
  const issueList = issues.length ? issues.map((issue) => `<li class="sev-${esc(issue.severity)}"><span>${esc(issue.severity)}</span>${esc(issue.message)}</li>`).join("") : '<li class="sev-info"><span>info</span>No data-quality warnings.</li>';
  const events = lamp.events.slice(0, 60).map((e) => `<tr><td class="mono">${esc(e.at)}</td><td>${esc(e.event)}</td><td>${esc(e.duration_minutes != null ? `${e.duration_minutes} min` : e.relative_change_percent != null ? `${signed(e.relative_change_percent, 1)}% UVIS` : e.confidence || "")}</td></tr>`).join("");
  const aicc = model?.aicc ? Object.entries(model.aicc).map(([k, v]) => `<tr class="${k === model.kind ? "sel" : ""}"><td>${esc(k.replace("_", " + "))}</td><td>${num(v, 1)}</td><td>${num(v - Math.min(...Object.values(model.aicc).filter(Number.isFinite)), 1)}</td></tr>`).join("") : "";

  return `<section class="lamp-detail" style="--lamp:${LAMP_COLORS[index % LAMP_COLORS.length]}">
    <div class="card chart-card optical-card">
      <div class="card-head"><div><h4>Optical output (UVIS) · Lamp ${esc(lamp.lamp_id)}</h4><p>Hourly median of corrected UVIS (I − ${analysis.settings.sensor_zero_ma} mA), normalized to the first hour; band = 10–90% of readings within the hour. Green shading = assessment window. <b>Drag on the chart to select an interval.</b></p></div></div>
      <div class="chart" id="chart-optical"></div>
      <div class="selection-panel" id="selection-panel">${selectionPanel(analysis, lamp)}</div>
    </div>

    <div class="verdict tone-${meta.tone}">
      <div class="verdict-badge">${meta.icon}</div>
      <div class="verdict-body">
        <p class="eyebrow">Lamp ${esc(lamp.lamp_id)} · stabilization verdict</p>
        <h3>${esc(s.status)} <span class="behavior">${esc(lamp.optical.burn_in_behavior)}</span></h3>
        <p class="verdict-text">${meta.text}</p>
        <ul class="reasons">${reasonList}</ul>
      </div>
      <div class="verdict-side">
        <div><label>QA screening</label><span class="pill ${QA_TONE[lamp.qa_screening] || "muted"}">${esc(lamp.qa_screening)}</span></div>
        <div><label>Nominal ${analysis.settings.nominal_burn_in_hours} h burn-in</label><small>${esc(s.nominal_100h_assessment)}</small></div>
        <div><label>Lifetime projection</label><small>${esc(lamp.lifetime.status)}</small></div>
      </div>
    </div>

    <div class="kpi-grid">${kpis}</div>

    ${reliabilityCard(analysis, lamp)}

    ${recos ? `<div class="card reco"><h4>Recommended actions</h4><ul>${recos}</ul></div>` : ""}

    <div class="chart-row">
      <div class="card chart-card">
        <div class="card-head"><div><h4>Local loss rate</h4><p>${crit.window_hours} h rolling window, positive = UV loss. Green zone = ±${crit.max_loss_rate_percent_per_100h} %/100 h stabilization criterion; shaded = 95% interval.</p></div></div>
        <div class="chart" id="chart-rate"></div>
      </div>
      <div class="card chart-card">
        <div class="card-head"><div><h4>Electrical operation</h4><p>Hourly medians while lamp is on. Optical changes at constant power indicate lamp/optics behavior; power changes confound UVIS.</p></div></div>
        <div class="chart" id="chart-power"></div>
        <div class="mini-charts"><div class="chart" id="chart-current"></div><div class="chart" id="chart-voltage"></div></div>
      </div>
    </div>

    <div class="chart-row">
      <div class="card">
        <h4>Data quality &amp; observations</h4>
        <ul class="issue-list">${issueList}</ul>
      </div>
      <div class="card">
        <h4>Events <small>(${lamp.events.length})</small></h4>
        ${events ? `<div class="table-scroll"><table><thead><tr><th>Time</th><th>Event</th><th>Detail</th></tr></thead><tbody>${events}</tbody></table></div>` : "<p class=\"muted\">No starts, shutdowns, gaps or discontinuities detected.</p>"}
      </div>
    </div>

    <details class="card tech">
      <summary><h4>Technical details &amp; method</h4></summary>
      <div class="tech-grid">
        <div>
          <h5>Criteria applied</h5>
          <table><tbody>
            <tr><td>Assessment window</td><td>${crit.window_hours} h</td></tr>
            <tr><td>Confirmation period</td><td>${crit.confirmation_hours} h</td></tr>
            <tr><td>Max. |rate| (95% interval)</td><td>${crit.max_loss_rate_percent_per_100h} %/100 h</td></tr>
            <tr><td>Max. residual transient</td><td>${crit.max_residual_transient_percent}%</td></tr>
            <tr><td>Lifetime-equivalent rate</td><td>${num(crit.lifetime_rate_percent_per_100h, 3)} %/100 h</td></tr>
            <tr><td>Estimated onset of compliance</td><td>${hours(s.estimated_onset_hours)}</td></tr>
            <tr><td>Compliant duration</td><td>${hours(s.compliant_hours)}</td></tr>
            <tr><td>Assessed segment</td><td>${s.assessed_segment_hours ? `${hours(s.assessed_segment_hours[0])} – ${hours(s.assessed_segment_hours[1])}` : "—"}</td></tr>
          </tbody></table>
        </div>
        <div>
          <h5>Trend-model comparison (AICc)</h5>
          ${aicc ? `<table><thead><tr><th>Model</th><th>AICc</th><th>Δ</th></tr></thead><tbody>${aicc}</tbody></table>` : "<p class=\"muted\">Not fitted.</p>"}
          ${model ? `<p class="muted">RMSE ${num(model.rmse_percent, 2)}% · bootstrap ${model.bootstrap_samples} · ${model.bootstrap_never_stabilizes_fraction == null ? "" : `${Math.round(model.bootstrap_never_stabilizes_fraction * 100)}% of resamples never reach the criterion`}${model.consistent_with_recent_window === false ? " · inconsistent with recent window" : ""}</p>` : ""}
        </div>
        <div>
          <h5>Lifetime</h5>
          <p>${esc(lamp.lifetime.reason)}</p>
          <p class="muted">Post-burn-in observation ${hours(lamp.lifetime.post_burn_in_observation_hours)} · physical age ${esc(lamp.physical_age)}</p>
        </div>
      </div>
      <p class="method">${esc(s.method)}</p>
    </details>
  </section>`;
}

function comparisonSection(analysis) {
  if (analysis.lamps.length < 2) return "";
  const rows = analysis.lamps.map((lamp, i) => {
    const s = lamp.stabilization;
    return `<tr><td><i class="swatch" style="background:${LAMP_COLORS[i % LAMP_COLORS.length]}"></i>Lamp ${esc(lamp.lamp_id)}</td><td><span class="pill ${toneOfStatus(s.status)} small">${esc(s.status)}</span></td><td>${signed(lossNow(lamp))}</td><td>${s.rate_vs_lifetime_limit == null ? "—" : `${num(s.rate_vs_lifetime_limit, 1)}×`}</td><td>${signed(lamp.optical.recorded_interval_uv_change_percent, 1)}%</td><td>${hours(lamp.full_power_hours)}</td><td>${esc(lamp.reliability?.optical_life?.l80_display || "—")}</td><td>${esc(lamp.optical.burn_in_behavior)}</td><td>${esc(lamp.qa_screening)}</td></tr>`;
  }).join("");
  return `<section class="card compare">
    <div class="card-head"><div><h4>Lamp comparison</h4><p>Normalized UVIS of all lamps in this file. Different trajectories within one test indicate lamp-to-lamp variation; two lamps do not characterize a batch.</p></div></div>
    <div class="chart-row tight"><div class="chart" id="chart-compare"></div><div class="chart" id="chart-compare-rate"></div></div>
    <div class="table-scroll"><table><thead><tr><th>Lamp</th><th>Stabilization</th><th>Loss %/100 h</th><th>vs lifetime</th><th>Record change</th><th>Full power</th><th>Optical life L80</th><th>Behavior</th><th>Screening</th></tr></thead><tbody>${rows}</tbody></table></div>
  </section>`;
}

function opticalPoints(lamp) {
  const out = [];
  let lastSeg = null;
  for (const p of lamp.series.optical) {
    if (lastSeg != null && p.seg !== lastSeg) out.push(null);
    out.push(p);
    lastSeg = p.seg;
  }
  return out;
}

function ratePoints(lamp) {
  const out = [];
  let lastSeg = null;
  for (const p of lamp.series.rate) {
    if (lastSeg != null && p.seg !== lastSeg) out.push(null);
    out.push({ x: p.t, y: -p.rate, lo: -p.high, hi: -p.low });
    lastSeg = p.seg;
  }
  return out;
}

function mountCharts(analysis, lamp, index) {
  const C = window.LampCharts;
  const color = LAMP_COLORS[index % LAMP_COLORS.length];
  const s = lamp.stabilization;
  const crit = s.criteria;
  const mk = lamp.series.markers;
  const pts = opticalPoints(lamp);
  const pct = (v) => `${(v * 100).toFixed(v * 100 >= 99.95 || Math.abs(v * 100) < 10 ? 1 : 0)}%`;
  const end = lamp.series.optical.length ? lamp.series.optical[lamp.series.optical.length - 1].t : null;
  const vMarkers = [];
  if (mk.burn_in_hours != null) vMarkers.push({ x: mk.burn_in_hours, label: `${analysis.settings.nominal_burn_in_hours} h burn-in`, color: "#64748b" });
  (mk.discontinuities || []).forEach((t) => vMarkers.push({ x: t, label: "discontinuity", color: "#c2416b", dash: "2 3" }));
  if (mk.onset_hours != null && !(mk.assessment_start_hours != null && Math.abs(mk.onset_hours - mk.assessment_start_hours) < 2)) vMarkers.push({ x: mk.onset_hours, label: "compliance onset", color: "#15803d" });
  if (mk.projected_stabilization_hours != null && end != null && mk.projected_stabilization_hours > end + 0.5
    && !["STABILIZED", "STABLE FROM START"].includes(s.status)) vMarkers.push({ x: mk.projected_stabilization_hours, label: "projected stabilization", color: "#b45309" });
  const aw = mk.assessment_start_hours != null && mk.assessment_end_hours != null
    ? [{ x0: mk.assessment_start_hours, x1: mk.assessment_end_hours, color: "rgba(22,163,74,0.09)", label: `${s.assessment_window?.source === "manual" ? "manual" : "assessment"} window`, textColor: "#15803d" }]
    : [];
  const vBands = aw.length ? aw : end != null ? [{ x0: end - crit.window_hours, x1: end, color: "rgba(14,124,134,0.07)", label: `latest ${crit.window_hours} h window` }] : [];
  C.mount($("#chart-optical"), {
    height: 440,
    brush: {
      selection,
      onSelect: (x0, x1) => {
        selection = { x0, x1 };
        updateSelectionPanel(analysis, lamp);
      },
    },
    xLabel: "Reconstructed full-power operating time in this record (h)",
    yLabel: "UVIS relative to first hour",
    yFormat: pct,
    tipXFormat: (v) => `t = ${v.toFixed(1)} h`,
    vMarkers, vBands,
    hLines: [{ y: 1, color: "#cbd5e1", dash: "2 4", fit: false }],
    series: [
      { name: "10–90% within hour", type: "band", data: pts.map((p) => p && { x: p.t, lo: p.lo, hi: p.hi }), color, opacity: 0.16 },
      { name: "Hourly median", type: "line", data: pts.map((p) => p && { x: p.t, y: p.rel, ma: p.ma }), color, width: 2.4, tipValue: (p) => `${(p.y * 100).toFixed(1)}% · ${p.ma?.toFixed(2)} mA` },
      { name: "Fitted trend model", type: "line", data: lamp.series.model.map((p) => ({ x: p.t, y: p.rel })), color: "#0f172a", width: 1.6, dash: "6 4", opacity: 0.75 },
      { name: "Conditional extrapolation", type: "line", data: lamp.series.projection.map((p) => ({ x: p.t, y: p.rel })), color: "#b45309", width: 1.8, dash: "2 4" },
    ],
  });
  const ratePts = ratePoints(lamp);
  const limit = crit.max_loss_rate_percent_per_100h;
  const rates = ratePts.filter(Boolean).map((p) => p.y);
  const maxRate = rates.length ? Math.max(...rates) : limit * 4;
  const minRate = rates.length ? Math.min(...rates) : -limit;
  C.mount($("#chart-rate"), {
    height: 300,
    xLabel: "Window end (h)",
    yLabel: "Loss rate (%/100 h)",
    yFormat: (v) => v.toFixed(Math.abs(v) < 10 ? 1 : 0),
    yMin: Math.min(-limit * 2, minRate - 1),
    yMax: Math.max(limit * 3, maxRate * 1.1),
    hBands: [{ y0: -limit, y1: limit, color: "rgba(22,163,74,0.13)", label: "stabilization zone", textColor: "#15803d" }],
    hLines: [
      { y: crit.lifetime_rate_percent_per_100h, color: "#7c3aed", label: `lifetime rate ${crit.lifetime_rate_percent_per_100h.toFixed(2)}`, dash: "5 4" },
      { y: 0, color: "#94a3b8", dash: "1 0" },
    ],
    vMarkers: (mk.discontinuities || []).map((t) => ({ x: t, color: "#c2416b", dash: "2 3" })),
    vBands: aw.map((b) => ({ ...b, label: null })),
    series: [
      { name: "95% interval", type: "band", data: ratePts.map((p) => p && { x: p.x, lo: p.lo, hi: p.hi }), color, opacity: 0.2 },
      { name: "Loss rate", type: "line", data: ratePts, color, width: 2.2, format: (v) => `${v.toFixed(2)} %/100 h` },
    ],
  });
  const el = lamp.series.electrical;
  const small = (id, key, name, unit, c) => C.mount($(id), {
    height: 150, yLabel: unit, legend: false,
    yFormat: (v) => v.toFixed(Math.abs(v) < 10 ? 2 : 0), minYRange: 0.02,
    series: [{ name, type: "line", data: el.map((p) => ({ x: p.t, y: p[key] })), color: c, width: 1.6, format: (v) => `${v.toFixed(2)} ${unit}` }],
  });
  C.mount($("#chart-power"), {
    height: 190, yLabel: "kW", legend: false, minYRange: 0.05,
    yFormat: (v) => v.toFixed(2),
    series: [{ name: "Power", type: "line", data: el.map((p) => ({ x: p.t, y: p.kw })), color: "#2f6fd6", width: 1.8, format: (v) => `${v.toFixed(3)} kW` }],
  });
  small("#chart-current", "a", "Current", "A", "#0e7c86");
  small("#chart-voltage", "v", "Voltage", "V", "#d9822b");

  if (analysis.lamps.length > 1) {
    C.mount($("#chart-compare"), {
      height: 260, yLabel: "UVIS relative", yFormat: pct, xLabel: "Operating time (h)",
      series: analysis.lamps.map((l, i) => ({ name: `Lamp ${l.lamp_id}`, type: "line", data: opticalPoints(l).map((p) => p && { x: p.t, y: p.rel }), color: LAMP_COLORS[i % LAMP_COLORS.length], width: i === index ? 2.6 : 1.6 })),
      hLines: [{ y: 1, color: "#cbd5e1", dash: "2 4", fit: false }],
    });
    C.mount($("#chart-compare-rate"), {
      height: 260, yLabel: "Loss rate (%/100 h)", xLabel: "Window end (h)", yFormat: (v) => v.toFixed(0),
      hBands: [{ y0: -limit, y1: limit, color: "rgba(22,163,74,0.13)" }],
      hLines: [{ y: 0, color: "#94a3b8", dash: "1 0" }],
      series: analysis.lamps.map((l, i) => ({ name: `Lamp ${l.lamp_id}`, type: "line", data: ratePoints(l), color: LAMP_COLORS[i % LAMP_COLORS.length], width: 1.9, format: (v) => `${v.toFixed(2)} %/100 h` })),
    });
  }
}

function updateSelectionPanel(analysis, lamp) {
  const panel = $("#selection-panel");
  if (!panel) return;
  panel.innerHTML = selectionPanel(analysis, lamp);
  panel.querySelector("[data-apply-window]")?.addEventListener("click", () => reassess(lamp.lamp_id, selection.x0));
  panel.querySelector("[data-reset-window]")?.addEventListener("click", () => reassess(lamp.lamp_id, null));
  panel.querySelector("[data-clear-selection]")?.addEventListener("click", () => {
    selection = null;
    renderActive();
  });
}

function renderActive() {
  const analysis = analyses[activeIndex];
  if (!analysis) return;
  const lamp = analysis.lamps[activeLamp] || analysis.lamps[0];
  dashboard.innerHTML = `${fileHeader(analysis)}
    <div class="lamp-cards">${analysis.lamps.map(lampCard).join("")}</div>
    ${lampDetail(analysis, lamp, activeLamp)}
    ${comparisonSection(analysis)}`;
  dashboard.querySelectorAll("[data-lamp]").forEach((card) => card.addEventListener("click", () => {
    activeLamp = Number(card.dataset.lamp);
    selection = null;
    renderActive();
  }));
  mountCharts(analysis, lamp, activeLamp);
  updateSelectionPanel(analysis, lamp);
}

// ---------- Exports ----------
function download(blob, name) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
const baseName = (analysis) => `lamp-qa-${analysis.source.filename.replace(/\.[^.]+$/, "")}`;
document.querySelectorAll("[data-report]").forEach((button) => {
  button.addEventListener("click", async () => {
    const analysis = analyses[activeIndex];
    if (!analysis) return;
    button.disabled = true;
    try {
      const response = await fetch("/api/report", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ analysis, format: button.dataset.report }),
      });
      if (!response.ok) throw new Error((await response.json()).error || "Report export failed.");
      download(await response.blob(), `${baseName(analysis)}.${button.dataset.report}`);
    } catch (error) {
      statusLine.textContent = error instanceof Error ? error.message : "Report export failed.";
    } finally {
      button.disabled = false;
    }
  });
});
$("#download-json").addEventListener("click", () => {
  const analysis = analyses[activeIndex];
  if (analysis) download(new Blob([JSON.stringify(analysis, null, 2)], { type: "application/json" }), `${baseName(analysis)}.json`);
});
