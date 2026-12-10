// Dependency-free interactive SVG charts for the Lamp QA dashboard.
(function () {
  const NS = "http://www.w3.org/2000/svg";

  function niceStep(range, target) {
    const raw = range / Math.max(target, 1);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const norm = raw / mag;
    const step = norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10;
    return step * mag;
  }

  function ticks(min, max, target) {
    if (!(max > min)) return [min];
    const step = niceStep(max - min, target);
    const out = [];
    for (let v = Math.ceil(min / step) * step; v <= max + step * 1e-6; v += step) out.push(Number(v.toPrecision(12)));
    return out;
  }

  function el(name, attrs = {}, parent) {
    const node = document.createElementNS(NS, name);
    for (const [key, value] of Object.entries(attrs)) if (value != null) node.setAttribute(key, value);
    if (parent) parent.appendChild(node);
    return node;
  }

  function pathFrom(points, x, y) {
    let d = "";
    let pen = false;
    for (const p of points) {
      if (p == null || p.y == null || !Number.isFinite(p.y)) { pen = false; continue; }
      d += `${pen ? "L" : "M"}${x(p.x).toFixed(1)},${y(p.y).toFixed(1)}`;
      pen = true;
    }
    return d;
  }

  function bandPath(points, x, y) {
    // Draw each contiguous run separately so gaps stay open.
    const runs = [];
    let run = [];
    for (const p of points) {
      if (p == null || p.lo == null || p.hi == null) { if (run.length) runs.push(run); run = []; continue; }
      run.push(p);
    }
    if (run.length) runs.push(run);
    return runs.filter((r) => r.length > 1).map((r) => {
      const top = r.map((p, i) => `${i ? "L" : "M"}${x(p.x).toFixed(1)},${y(p.hi).toFixed(1)}`).join("");
      const bottom = r.slice().reverse().map((p) => `L${x(p.x).toFixed(1)},${y(p.lo).toFixed(1)}`).join("");
      return `${top}${bottom}Z`;
    }).join("");
  }

  /**
   * Render a chart into `host`.
   * config: { height, xLabel, yLabel, yFormat, xFormat, yMin, yMax, includeZero,
   *   series: [{ name, type: 'line'|'band'|'dots', data:[{x,y}|{x,lo,hi}|null], color, width, dash, opacity, tooltip }],
   *   vMarkers: [{ x, label, color, dash }], hLines: [{ y, label, color, dash }],
   *   hBands: [{ y0, y1, color, label }], vBands: [{ x0, x1, color, label }],
   *   brush: { onSelect(x0, x1), selection: {x0, x1}|null, minSpan } }
   * With `brush`, dragging horizontally across the plot selects a time interval.
   */
  function render(host, config) {
    host.innerHTML = "";
    host.classList.add("chart-host");
    const width = Math.max(host.clientWidth || 640, 320);
    const height = config.height || 300;
    const m = { top: 18, right: 22, bottom: 42, left: 62 };
    const iw = width - m.left - m.right;
    const ih = height - m.top - m.bottom;
    const series = config.series.filter((s) => s.data && s.data.length);
    const xs = [];
    const ys = [];
    for (const s of series) for (const p of s.data) {
      if (!p) continue;
      xs.push(p.x);
      if (s.type === "band") { if (p.lo != null) ys.push(p.lo); if (p.hi != null) ys.push(p.hi); }
      else if (p.y != null && Number.isFinite(p.y)) ys.push(p.y);
    }
    for (const mk of config.vMarkers || []) if (mk.x != null) xs.push(mk.x);
    for (const hl of config.hLines || []) if (hl.y != null && hl.fit !== false) ys.push(hl.y);
    if (!xs.length || !ys.length) {
      host.innerHTML = '<div class="chart-empty">No data available for this chart.</div>';
      return;
    }
    let xMin = config.xMin ?? Math.min(...xs);
    let xMax = config.xMax ?? Math.max(...xs);
    if (xMax <= xMin) xMax = xMin + 1;
    let yMin = config.yMin ?? Math.min(...ys);
    let yMax = config.yMax ?? Math.max(...ys);
    if (config.includeZero) { yMin = Math.min(yMin, 0); yMax = Math.max(yMax, 0); }
    if (yMax - yMin < (config.minYRange || 1e-9)) {
      const mid = (yMax + yMin) / 2;
      const half = (config.minYRange || 1) / 2;
      yMin = mid - half; yMax = mid + half;
    }
    const pad = (yMax - yMin) * 0.08;
    if (config.yMin == null) yMin -= pad;
    if (config.yMax == null) yMax += pad;
    const x = (v) => m.left + ((v - xMin) / (xMax - xMin)) * iw;
    const y = (v) => m.top + ((yMax - v) / (yMax - yMin)) * ih;
    const yFormat = config.yFormat || ((v) => v.toFixed(2));
    const xFormat = config.xFormat || ((v) => `${Math.round(v)} h`);

    const svg = el("svg", { viewBox: `0 0 ${width} ${height}`, width, height, class: "chart-svg", role: "img", "aria-label": config.ariaLabel || config.yLabel || "chart" }, host);
    const clipId = `clip-${Math.random().toString(36).slice(2)}`;
    const defs = el("defs", {}, svg);
    const clip = el("clipPath", { id: clipId }, defs);
    el("rect", { x: m.left, y: m.top, width: iw, height: ih }, clip);

    // Grid and axes
    const grid = el("g", { class: "grid" }, svg);
    for (const t of ticks(yMin, yMax, Math.max(3, Math.round(ih / 55)))) {
      el("line", { x1: m.left, x2: m.left + iw, y1: y(t), y2: y(t) }, grid);
      el("text", { x: m.left - 8, y: y(t) + 4, "text-anchor": "end", class: "tick" }, grid).textContent = yFormat(t);
    }
    for (const t of ticks(xMin, xMax, Math.max(3, Math.round(iw / 90)))) {
      el("line", { x1: x(t), x2: x(t), y1: m.top, y2: m.top + ih, class: "vgrid" }, grid);
      el("text", { x: x(t), y: m.top + ih + 18, "text-anchor": "middle", class: "tick" }, grid).textContent = xFormat(t);
    }
    el("rect", { x: m.left, y: m.top, width: iw, height: ih, class: "frame" }, svg);
    if (config.xLabel) el("text", { x: m.left + iw / 2, y: height - 6, "text-anchor": "middle", class: "axis-label" }, svg).textContent = config.xLabel;
    if (config.yLabel) el("text", { x: 14, y: m.top + ih / 2, transform: `rotate(-90 14 ${m.top + ih / 2})`, "text-anchor": "middle", class: "axis-label" }, svg).textContent = config.yLabel;

    const plot = el("g", { "clip-path": `url(#${clipId})` }, svg);
    for (const band of config.hBands || []) {
      const y0 = y(Math.min(Math.max(band.y1, yMin), yMax));
      const y1 = y(Math.max(Math.min(band.y0, yMax), yMin));
      el("rect", { x: m.left, y: y0, width: iw, height: Math.max(0, y1 - y0), fill: band.color, class: "hband" }, plot);
      if (band.label) el("text", { x: m.left + iw - 6, y: y0 + 13, "text-anchor": "end", class: "band-label", fill: band.textColor || "#4b6b5b" }, plot).textContent = band.label;
    }
    for (const band of config.vBands || []) {
      el("rect", { x: x(band.x0), y: m.top, width: Math.max(0, x(band.x1) - x(band.x0)), height: ih, fill: band.color, class: "vband" }, plot);
      if (band.label) el("text", { x: x(band.x0) + 6, y: m.top + 14, class: "band-label", fill: band.textColor || "#475569" }, plot).textContent = band.label;
    }
    for (const line of config.hLines || []) {
      if (line.y == null || line.y < yMin || line.y > yMax) continue;
      el("line", { x1: m.left, x2: m.left + iw, y1: y(line.y), y2: y(line.y), stroke: line.color || "#94a3b8", "stroke-dasharray": line.dash || "4 4", "stroke-width": 1.2 }, plot);
      if (line.label) el("text", { x: m.left + 6, y: y(line.y) - 5, class: "marker-label", fill: line.color || "#64748b" }, plot).textContent = line.label;
    }
    for (const s of series) {
      if (s.type === "band") {
        el("path", { d: bandPath(s.data, x, y), fill: s.color, opacity: s.opacity ?? 0.18, stroke: "none" }, plot);
      } else if (s.type === "dots") {
        const g = el("g", { fill: s.color, opacity: s.opacity ?? 0.6 }, plot);
        for (const p of s.data) if (p && p.y != null) el("circle", { cx: x(p.x).toFixed(1), cy: y(p.y).toFixed(1), r: s.radius || 2 }, g);
      } else {
        el("path", { d: pathFrom(s.data, x, y), fill: "none", stroke: s.color, "stroke-width": s.width || 2, "stroke-dasharray": s.dash, "stroke-linejoin": "round", "stroke-linecap": "round", opacity: s.opacity ?? 1 }, plot);
      }
    }
    let labelRow = 0;
    for (const mk of config.vMarkers || []) {
      if (mk.x == null || mk.x < xMin || mk.x > xMax) continue;
      el("line", { x1: x(mk.x), x2: x(mk.x), y1: m.top, y2: m.top + ih, stroke: mk.color || "#64748b", "stroke-dasharray": mk.dash || "3 4", "stroke-width": 1.3 }, svg);
      if (mk.label) {
        const right = x(mk.x) > m.left + iw * 0.8;
        el("text", { x: x(mk.x) + (right ? -5 : 5), y: m.top + 13 + 14 * (labelRow % 3), "text-anchor": right ? "end" : "start", class: "marker-label", fill: mk.color || "#475569" }, svg).textContent = mk.label;
        labelRow += 1;
      }
    }

    // Interaction: crosshair + tooltip with nearest values of each tooltip series.
    const cross = el("line", { y1: m.top, y2: m.top + ih, class: "crosshair", visibility: "hidden" }, svg);
    const dotLayer = el("g", { visibility: "hidden" }, svg);
    const tip = document.createElement("div");
    tip.className = "chart-tip";
    tip.hidden = true;
    host.appendChild(tip);
    const tipSeries = series.filter((s) => s.tooltip !== false && s.type !== "band" && s.name);
    const brush = config.brush;
    const brushRect = brush ? el("rect", { y: m.top, height: ih, class: "brush", visibility: "hidden" }, svg) : null;
    const brushLabel = brush ? el("text", { y: m.top + ih - 8, "text-anchor": "middle", class: "brush-label", visibility: "hidden" }, svg) : null;
    function drawBrush(x0, x1) {
      if (!brushRect) return;
      const a = Math.max(xMin, Math.min(x0, x1));
      const b = Math.min(xMax, Math.max(x0, x1));
      if (!(b > a)) { brushRect.setAttribute("visibility", "hidden"); brushLabel.setAttribute("visibility", "hidden"); return; }
      brushRect.setAttribute("x", x(a)); brushRect.setAttribute("width", x(b) - x(a));
      brushRect.setAttribute("visibility", "visible");
      brushLabel.setAttribute("x", (x(a) + x(b)) / 2);
      brushLabel.textContent = `${a.toFixed(0)}–${b.toFixed(0)} h (${(b - a).toFixed(0)} h)`;
      brushLabel.setAttribute("visibility", "visible");
    }
    if (brush?.selection) drawBrush(brush.selection.x0, brush.selection.x1);
    const overlay = el("rect", { x: m.left, y: m.top, width: iw, height: ih, fill: "transparent", class: brush ? "brushable" : null }, svg);
    const toX = (event) => {
      const rect = svg.getBoundingClientRect();
      const px = (event.clientX - rect.left) * (width / rect.width);
      return { px, xv: xMin + ((px - m.left) / iw) * (xMax - xMin) };
    };
    let dragStart = null;
    if (brush) {
      overlay.addEventListener("pointerdown", (event) => {
        if (event.button !== 0) return;
        dragStart = toX(event).xv;
        overlay.setPointerCapture(event.pointerId);
        event.preventDefault();
      });
      overlay.addEventListener("pointerup", (event) => {
        if (dragStart == null) return;
        const end = toX(event).xv;
        const a = Math.max(xMin, Math.min(dragStart, end));
        const b = Math.min(xMax, Math.max(dragStart, end));
        dragStart = null;
        if (b - a >= (brush.minSpan || 2)) {
          brush.selection = { x0: a, x1: b };
          drawBrush(a, b);
          brush.onSelect?.(a, b);
        } else if (brush.selection) {
          drawBrush(brush.selection.x0, brush.selection.x1);
        } else {
          drawBrush(0, 0);
        }
      });
    }
    function nearest(data, xv) {
      let best = null; let bestD = Infinity;
      for (const p of data) {
        if (!p || p.y == null) continue;
        const d = Math.abs(p.x - xv);
        if (d < bestD) { bestD = d; best = p; }
      }
      return best;
    }
    overlay.addEventListener("pointermove", (event) => {
      const rect = svg.getBoundingClientRect();
      const { px, xv } = toX(event);
      if (dragStart != null) drawBrush(dragStart, xv);
      const rows = [];
      dotLayer.innerHTML = "";
      let snapX = null;
      for (const s of tipSeries) {
        const p = nearest(s.data, xv);
        if (!p || Math.abs(x(p.x) - px) > Math.max(30, iw / 20)) continue;
        snapX = snapX ?? p.x;
        el("circle", { cx: x(p.x), cy: y(p.y), r: 4, fill: "#fff", stroke: s.color, "stroke-width": 2 }, dotLayer);
        rows.push(`<div><i style="background:${s.color}"></i>${s.name}<b>${s.tipValue ? s.tipValue(p) : (s.format || yFormat)(p.y)}</b></div>`);
      }
      if (!rows.length) { tip.hidden = true; cross.setAttribute("visibility", "hidden"); dotLayer.setAttribute("visibility", "hidden"); return; }
      const cx = x(snapX);
      cross.setAttribute("x1", cx); cross.setAttribute("x2", cx);
      cross.setAttribute("visibility", "visible");
      dotLayer.setAttribute("visibility", "visible");
      tip.innerHTML = `<div class="tip-title">${(config.tipXFormat || xFormat)(snapX)}</div>${rows.join("")}`;
      tip.hidden = false;
      const scale = rect.width / width;
      const left = cx * scale;
      tip.style.left = `${left + (left > rect.width * 0.6 ? -tip.offsetWidth - 14 : 14)}px`;
      tip.style.top = `${m.top * scale + 6}px`;
    });
    overlay.addEventListener("pointerleave", () => {
      tip.hidden = true; cross.setAttribute("visibility", "hidden"); dotLayer.setAttribute("visibility", "hidden");
    });

    if (config.legend !== false) {
      const legend = document.createElement("div");
      legend.className = "chart-legend";
      const items = [...series.filter((s) => s.name && s.legend !== false).map((s) => ({ name: s.name, color: s.color, type: s.type, dash: s.dash })), ...(config.legendExtra || [])];
      legend.innerHTML = items.map((it) => `<span><i class="${it.type === "band" ? "band" : it.dash ? "dash" : "line"}" style="--c:${it.color}"></i>${it.name}</span>`).join("");
      host.appendChild(legend);
    }
  }

  const registry = new Set();
  function mount(host, config) {
    const entry = { host, config };
    registry.add(entry);
    render(host, config);
    return entry;
  }
  let resizeTimer = null;
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      for (const entry of registry) {
        if (!entry.host.isConnected) { registry.delete(entry); continue; }
        render(entry.host, entry.config);
      }
    }, 150);
  });

  window.LampCharts = { mount, render };
})();
