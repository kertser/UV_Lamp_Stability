"""Burn-in stabilization assessment on hourly-aggregated UVIS trends.

The assessment is deliberately conservative. A lamp is only called stabilized
when the *current* relative loss rate is demonstrably small (upper confidence
bound below a lifetime-relevant limit), the compliance persists over a
confirmation period, and any fitted burn-in transient has essentially decayed.
A flat, coarsely quantized signal is never treated as proof of stability.
"""

from __future__ import annotations

import math
import random
import statistics
from typing import Any

_MIN_BIN_COUNT = 3


def hourly_bins(
    times: list[float],
    values: list[float],
    segments: list[int],
    bin_hours: float = 1.0,
) -> list[dict[str, Any]]:
    """Aggregate readings into robust per-bin medians, never mixing segments."""
    groups: dict[tuple[int, int], list[tuple[float, float]]] = {}
    for time, value, segment in zip(times, values, segments):
        groups.setdefault((segment, int(time // bin_hours)), []).append((time, value))
    bins = []
    for (segment, _), items in sorted(groups.items(), key=lambda item: (item[0][0], item[0][1])):
        if len(items) < _MIN_BIN_COUNT:
            continue
        vals = sorted(value for _, value in items)
        bins.append({
            "t": statistics.fmean(time for time, _ in items),
            "median": statistics.median(vals),
            "p10": vals[int(0.1 * (len(vals) - 1))],
            "p90": vals[math.ceil(0.9 * (len(vals) - 1))],
            "n": len(vals),
            "segment": segment,
        })
    return bins


def _t_quantile(df: float) -> float:
    """Two-sided 95% Student-t quantile (Cornish-Fisher style approximation)."""
    z = 1.959964
    df = max(df, 1.0)
    return z + (z**3 + z) / (4 * df) + (5 * z**5 + 16 * z**3 + 3 * z) / (96 * df**2)


def window_rate(
    bins: list[dict[str, Any]],
    t_end: float,
    width: float,
    resolution: float | None,
    dither_sd: float | None,
    step_floor: bool = False,
) -> dict[str, Any] | None:
    """Relative rate (fraction/h) over a window, with an honest 95% interval.

    OLS on log hourly medians; the standard error is inflated for lag-1
    autocorrelation of residuals and, when the raw signal does not dither
    across quantization steps, by a quantization floor.
    """
    pts = [b for b in bins if t_end - width - 1e-9 <= b["t"] <= t_end + 1e-9]
    if len(pts) < max(6, int(0.4 * width)):
        return None
    span = pts[-1]["t"] - pts[0]["t"]
    if span < 0.6 * width:
        return None
    x = [b["t"] for b in pts]
    y = [math.log(b["median"]) for b in pts]
    mx = statistics.fmean(x)
    my = statistics.fmean(y)
    sxx = sum((v - mx) ** 2 for v in x)
    slope = sum((a - mx) * (b - my) for a, b in zip(x, y)) / sxx
    residuals = [b - (my + slope * (a - mx)) for a, b in zip(x, y)]
    n = len(pts)
    s2 = sum(r * r for r in residuals) / max(n - 2, 1)
    denom = sum(r * r for r in residuals)
    r1 = (
        sum(residuals[i] * residuals[i - 1] for i in range(1, n)) / denom
        if denom > 0 else 0.0
    )
    r1 = min(max(r1, 0.0), 0.9)
    inflation = (1 + r1) / (1 - r1)
    se = math.sqrt(s2 / sxx * inflation)
    signal = statistics.median(b["median"] for b in pts)
    quantization_limited = bool(
        resolution and (dither_sd is None or dither_sd < 0.4 * resolution)
    )
    if (quantization_limited or (step_floor and resolution)) and signal > 0:
        # One unresolved recorded step over the window cannot be excluded.
        se = math.sqrt(se**2 + ((resolution / signal) / span) ** 2 / 3)
    n_eff = max(n * (1 - r1) / (1 + r1), 3.0)
    half = _t_quantile(n_eff - 2) * se
    return {
        "t_end": t_end,
        "t_start": pts[0]["t"],
        "rate": slope,
        "low": slope - half,
        "high": slope + half,
        "half_width": half,
        "points": n,
        "lag1_autocorrelation": r1,
        "quantization_limited": quantization_limited,
    }


def _solve(matrix: list[list[float]], vector: list[float]) -> list[float] | None:
    size = len(vector)
    a = [row[:] + [vector[i]] for i, row in enumerate(matrix)]
    for col in range(size):
        pivot = max(range(col, size), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-14:
            return None
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(size):
            if r != col:
                factor = a[r][col] / a[col][col]
                for c in range(col, size + 1):
                    a[r][c] -= factor * a[col][c]
    return [a[i][size] / a[i][i] for i in range(size)]


class _Design:
    """Precomputed least-squares design for fast refits (bootstrap)."""

    def __init__(self, columns: list[list[float]]):
        self.columns = columns
        k = len(columns)
        self.gram = [[sum(p * q for p, q in zip(columns[i], columns[j])) for j in range(k)] for i in range(k)]

    def fit(self, z: list[float], zz: float) -> tuple[list[float], float] | None:
        xtz = [sum(p * q for p, q in zip(col, z)) for col in self.columns]
        coef = _solve(self.gram, xtz)
        if coef is None:
            return None
        rss = max(zz - sum(c * v for c, v in zip(coef, xtz)), 1e-18)
        return coef, rss


MODEL_LABELS = {
    "constant": "Constant level (no resolved change)",
    "linear": "Linear trend (persistent drift)",
    "transient": "Burn-in transient decaying to a plateau",
    "transient_aging": "Burn-in transient plus persistent aging",
}


class TrendModel:
    def __init__(self, kind: str, coef: list[float], tau: float | None, rss: float, n: int, k: int):
        self.kind = kind
        self.coef = coef
        self.tau = tau
        self.rss = rss
        self.n = n
        self.k = k  # fitted parameters incl. tau and noise variance

    @property
    def aicc(self) -> float:
        n, k = self.n, self.k
        if n - k - 1 <= 0:
            return math.inf
        return n * math.log(self.rss / n) + 2 * k + 2 * k * (k + 1) / (n - k - 1)

    def parts(self, t: float) -> tuple[float, float, float]:
        """Return (value, derivative, transient-part) at time t."""
        c = self.coef
        if self.kind == "constant":
            return c[0], 0.0, 0.0
        if self.kind == "linear":
            return c[0] + c[1] * t, c[1], 0.0
        e = math.exp(-t / self.tau)
        transient = c[1] * e
        if self.kind == "transient":
            return c[0] + transient, -transient / self.tau, transient
        return c[0] + transient + c[2] * t, -transient / self.tau + c[2], transient

    def relative_rate(self, t: float) -> float | None:
        value, derivative, _ = self.parts(t)
        return derivative / value if value > 0 else None

    def aging_rate(self, t: float) -> float:
        value, _, _ = self.parts(t)
        if self.kind == "linear":
            return self.coef[1] / value if value > 0 else 0.0
        if self.kind == "transient_aging":
            return self.coef[2] / value if value > 0 else 0.0
        return 0.0


def _tau_grid(span: float) -> list[float]:
    # A time constant longer than the observed span is not identifiable and
    # trades off freely against the aging term, so it is not searched.
    low, high = 1.0, max(span, 4.0)
    count = 40
    return [low * (high / low) ** (i / (count - 1)) for i in range(count)]


def _designs(t: list[float], span: float) -> dict[str, list[tuple[float | None, _Design]]]:
    ones = [1.0] * len(t)
    result: dict[str, list[tuple[float | None, _Design]]] = {
        "constant": [(None, _Design([ones]))],
        "linear": [(None, _Design([ones, t]))],
        "transient": [],
        "transient_aging": [],
    }
    for tau in _tau_grid(span):
        e = [math.exp(-v / tau) for v in t]
        result["transient"].append((tau, _Design([ones, e])))
        result["transient_aging"].append((tau, _Design([ones, e, t])))
    return result


_PARAMS = {"constant": 2, "linear": 3, "transient": 4, "transient_aging": 5}


def _best_of_family(kind: str, family: list[tuple[float | None, _Design]], z: list[float], zz: float) -> TrendModel | None:
    best = None
    for tau, design in family:
        fit = design.fit(z, zz)
        if fit is None:
            continue
        coef, rss = fit
        if tau is not None and coef[1] <= 0:
            continue  # burn-in transients are losses decaying from above
        if best is None or rss < best.rss:
            best = TrendModel(kind, coef, tau, rss, len(z), _PARAMS[kind])
    return best


def _select(models: dict[str, TrendModel]) -> TrendModel:
    """Parsimonious AICc selection: simplest model within 2 units of the minimum."""
    order = ["constant", "linear", "transient", "transient_aging"]
    available = [models[k] for k in order if k in models]
    best = min(m.aicc for m in available)
    for model in available:
        if model.aicc <= best + 2:
            return model
    return available[-1]


def _time_to_compliance(model: TrendModel, t_now: float, max_rate: float, max_transient: float, horizon: float) -> float | None:
    """Earliest t >= t_now with |relative rate| and remaining transient within limits."""
    def ok(t: float) -> bool:
        value, derivative, transient = model.parts(t)
        if value <= 0:
            return False
        return abs(derivative / value) <= max_rate and abs(transient / value) <= max_transient
    if ok(t_now):
        return t_now
    step = 1.0
    t = t_now
    while t < t_now + horizon:
        t += step
        if ok(t):
            # refine
            lo = t - step
            for _ in range(20):
                mid = (lo + t) / 2
                if ok(mid):
                    t = mid
                else:
                    lo = mid
            return t
        step = min(step * 1.15, 50.0)
    return None


def _percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    pos = q * (len(ordered) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def assess(
    bins: list[dict[str, Any]],
    *,
    window_hours: float,
    confirmation_hours: float,
    max_rate_per_hour: float,
    max_residual_transient: float,
    resolution: float | None,
    dither_sd: float | None,
    sensor_ok: bool,
    recent_discontinuity: bool,
    nominal_burn_in_hours: float,
    manual_start_hours: float | None = None,
    bootstrap_samples: int = 120,
) -> dict[str, Any]:
    """Assess stabilization of the final continuous segment of hourly medians."""
    result: dict[str, Any] = {
        "status": "INDETERMINATE",
        "reasons": [],
        "model": None,
        "rolling_rates": [],
        "final_window": None,
        "latest_window": None,
        "regime_hours": None,
        "window_source": "automatic",
        "onset_hours": None,
        "compliant_hours": 0.0,
        "projected_stabilization_hours": None,
        "projected_stabilization_interval_hours": None,
        "additional_test_hours": None,
        "projected_further_loss_percent": None,
        "decelerating": None,
        "previous_window": None,
        "projection_method": "trend-model extrapolation with block bootstrap",
        "segment_start_hours": None,
        "segment_end_hours": None,
        "model_curve": [],
        "projection_curve": [],
    }
    if not bins:
        result["reasons"].append("No hourly UVIS medians could be formed from informative full-power data.")
        return result
    final_segment = bins[-1]["segment"]
    seg = [b for b in bins if b["segment"] == final_segment]
    t0, t_end = seg[0]["t"], seg[-1]["t"]
    span = t_end - t0
    result["segment_start_hours"] = t0
    result["segment_end_hours"] = t_end

    # Rolling local rates across the full record (for charts and history).
    rolling = []
    for segment_id in sorted({b["segment"] for b in bins}):
        sbins = [b for b in bins if b["segment"] == segment_id]
        if not sbins:
            continue
        start = sbins[0]["t"]
        step_end = start + window_hours
        while step_end <= sbins[-1]["t"] + 1e-9:
            w = window_rate(sbins, step_end, window_hours, resolution, dither_sd)
            if w:
                w["segment"] = segment_id
                rolling.append(w)
            step_end += 2.0
        last = window_rate(sbins, sbins[-1]["t"], window_hours, resolution, dither_sd)
        if last and (not rolling or abs(rolling[-1]["t_end"] - last["t_end"]) > 1e-6):
            last["segment"] = segment_id
            rolling.append(last)
    result["rolling_rates"] = rolling
    seg_rates = [w for w in rolling if w["segment"] == final_segment]

    # Trend models on the final segment (normalized to its first hours).
    ref = statistics.median(b["median"] for b in seg[: max(1, min(3, len(seg)))])
    t = [b["t"] - t0 for b in seg]
    z = [b["median"] / ref for b in seg]
    model = None
    if len(seg) >= 8 and span >= 6:
        designs = _designs(t, span)
        zz = sum(v * v for v in z)
        fitted = {
            kind: m for kind, family in designs.items()
            if (m := _best_of_family(kind, family, z, zz)) is not None
        }
        model = _select(fitted)
        tau_edge = model.tau is not None and (model.tau <= _tau_grid(span)[0] * 1.01 or model.tau >= _tau_grid(span)[-1] * 0.99)
        tau_identifiable = model.tau is not None and not tau_edge and model.tau <= span
        local_t = span
        value_now, _, transient_now = model.parts(local_t)
        rate_now = model.relative_rate(local_t)
        aging = model.aging_rate(local_t)
        horizon = max(20000.0, 10 * span)
        t_stab = _time_to_compliance(model, local_t, max_rate_per_hour, max_residual_transient, horizon)

        # Moving-block residual bootstrap for projection uncertainty.
        fitted_values = [model.parts(v)[0] for v in t]
        residuals = [a - b for a, b in zip(z, fitted_values)]
        rng = random.Random(20240601 + len(seg))
        block = max(3, min(12, len(seg) // 6))
        family = designs[model.kind]
        boot_times: list[float] = []
        boot_never = 0
        boot_rates: list[float] = []
        boot_aging: list[float] = []
        if bootstrap_samples and len(seg) >= 24:
            for _ in range(bootstrap_samples):
                sample: list[float] = []
                while len(sample) < len(residuals):
                    start = rng.randrange(0, len(residuals) - block + 1)
                    sample.extend(residuals[start:start + block])
                zb = [f + r for f, r in zip(fitted_values, sample[: len(residuals)])]
                bm = _best_of_family(model.kind, family, zb, sum(v * v for v in zb))
                if bm is None:
                    continue
                rb = bm.relative_rate(local_t)
                if rb is not None:
                    boot_rates.append(rb)
                boot_aging.append(bm.aging_rate(local_t))
                tb = _time_to_compliance(bm, local_t, max_rate_per_hour, max_residual_transient, horizon)
                if tb is None:
                    boot_never += 1
                else:
                    boot_times.append(tb)
        boot_total = len(boot_times) + boot_never
        interval = None
        if boot_total and len(boot_times) >= 0.8 * boot_total:
            interval = [t0 + _percentile(boot_times, 0.1), t0 + _percentile(boot_times, 0.9)]
        result["model"] = {
            "kind": model.kind,
            "label": MODEL_LABELS[model.kind],
            "tau_hours": model.tau,
            "tau_identifiable": tau_identifiable,
            "aicc": {k: m.aicc for k, m in fitted.items()},
            "rmse_percent": 100 * math.sqrt(model.rss / len(z)),
            "current_rate_per_hour": rate_now,
            "current_rate_interval_per_hour": (
                [_percentile(boot_rates, 0.05), _percentile(boot_rates, 0.95)] if len(boot_rates) >= 20 else None
            ),
            "aging_rate_per_hour": aging,
            "aging_rate_interval_per_hour": (
                [_percentile(boot_aging, 0.05), _percentile(boot_aging, 0.95)] if len(boot_aging) >= 20 else None
            ),
            "remaining_transient_fraction": transient_now / value_now if value_now > 0 else None,
            "bootstrap_samples": boot_total,
            "bootstrap_never_stabilizes_fraction": boot_never / boot_total if boot_total else None,
        }
        if t_stab is not None:
            result["projected_stabilization_hours"] = t0 + t_stab
            value_stab = model.parts(t_stab)[0]
            result["projected_further_loss_percent"] = 100 * (value_stab / value_now - 1) if value_now > 0 else None
        result["projected_stabilization_interval_hours"] = interval
        scale = ref / bins[0]["median"]
        result["model_curve"] = [
            {"t": t0 + v, "rel": model.parts(v)[0] * scale}
            for v in _curve_grid(0.0, span, 90)
        ]
        projection_end = span + max(48.0, min(span, (t_stab - span + 48.0) if t_stab else span))
        result["projection_curve"] = [
            {"t": t0 + v, "rel": model.parts(v)[0] * scale}
            for v in _curve_grid(span, projection_end, 60)
            if model.parts(v)[0] > 0
        ]

    # Assessment window: operator-selected start, or the longest trailing
    # regime whose two halves show the same rate (no transient inside it).
    latest = window_rate(seg, t_end, window_hours, resolution, dither_sd)
    result["latest_window"] = latest
    reasons = result["reasons"]
    regime, regime_hours = None, None
    if manual_start_hours is not None:
        result["window_source"] = "manual"
        width = t_end - max(manual_start_hours, t0)
        regime = window_rate(seg, t_end, width, resolution, dither_sd) if width >= 12 else None
        if regime is None:
            reasons.append(
                f"The selected assessment start ({manual_start_hours:.0f} h) leaves too little data in the final segment; the automatic window is used."
            )
            result["window_source"] = "automatic (manual selection rejected)"
        else:
            regime_hours = t_end - regime["t_start"]
    if regime is None and latest is not None:
        regime, regime_hours = _stable_regime(seg, t_end, window_hours, max_rate_per_hour, resolution, dither_sd, latest)
    result["final_window"] = regime
    result["regime_hours"] = regime_hours
    final_window = regime

    previous_window = None
    if latest:
        candidates = [w for w in seg_rates if w["t_end"] <= latest["t_end"] - window_hours + 1e-6]
        previous_window = candidates[-1] if candidates else None
    if latest and previous_window:
        loss_now, loss_prev = -latest["rate"], -previous_window["rate"]
        combined = math.hypot(latest["half_width"], previous_window["half_width"])
        result["previous_window"] = previous_window
        result["decelerating"] = bool(
            loss_prev > 0 and loss_now < 0.75 * loss_prev and (loss_prev - loss_now) > 0.5 * combined
        )

    required = window_hours + confirmation_hours
    if not sensor_ok:
        reasons.append("UVIS measurement reliability is insufficient for a stabilization decision.")
        return _clear_projection(result)
    if recent_discontinuity:
        reasons.append("An unexplained optical discontinuity occurs inside the latest assessment window.")
        return _clear_projection(result)
    if final_window is None or model is None:
        reasons.append(f"The final continuous UVIS segment ({span:.0f} h) is shorter than the {window_hours:g} h minimum assessment window.")
        return _clear_projection(result)

    pct = 100 * 100
    limit = max_rate_per_hour
    resolvable_limit = 2 * limit
    rate, low, high = final_window["rate"], final_window["low"], final_window["high"]
    half = final_window["half_width"]
    clearly_losing = -high > limit
    clearly_rising = low > limit
    point_ok = abs(rate) <= limit
    resolvable = half <= resolvable_limit
    recent_ok = latest is None or (
        -latest["high"] <= limit and latest["low"] <= limit
        and (abs(latest["rate"]) <= limit or latest["half_width"] > resolvable_limit)
    )

    model_info = result["model"]
    tolerance = max(half, 0.5 * limit)
    model_rate = model_info["current_rate_per_hour"]
    model_consistent = model_rate is not None and (low - tolerance) <= model_rate <= (high + tolerance)
    model_info["consistent_with_recent_window"] = model_consistent
    aging_loss = -model_info["aging_rate_per_hour"]
    transient_left = model_info["remaining_transient_fraction"] or 0.0
    aging_ci = model_info["aging_rate_interval_per_hour"]
    transient_ok = (
        not (model_consistent and model_info["tau_identifiable"])
        or model.kind in {"constant", "linear"}
        or transient_left <= max_residual_transient
    )
    persistent_aging = model_consistent and aging_loss > limit and (aging_ci is None or -aging_ci[1] > limit)
    compliant = point_ok and resolvable and recent_ok
    onset = final_window["t_start"] if compliant else None
    result["onset_hours"] = onset
    result["compliant_hours"] = (t_end - onset) if onset is not None else 0.0
    confirmed = result["compliant_hours"] >= required - 1.0
    if not model_consistent:
        _clear_projection(result)
        result["projection_curve"] = []

    where = f"{final_window['t_start']:.0f}–{t_end:.0f} h ({regime_hours:.0f} h{', operator-selected' if result['window_source'] == 'manual' else ''})"
    window_text = (
        f"{-rate * pct:.2f} %/100 h loss over {where} (95% CI {-high * pct:.2f} to {-low * pct:.2f})"
        if rate <= 0 else
        f"{rate * pct:.2f} %/100 h increase over {where} (95% CI {low * pct:.2f} to {high * pct:.2f})"
    )
    if compliant and transient_ok and confirmed:
        from_start = onset <= t0 + 12.0 and final_segment == bins[0]["segment"]
        result["status"] = "STABLE FROM START" if from_start else "STABILIZED"
        reasons.insert(0,
            f"{window_text[0].upper()}{window_text[1:]} is within the {limit * pct:g} %/100 h criterion; the stable regime has lasted "
            f"{result['compliant_hours']:.0f} h (≥ {required:g} h required)."
        )
        if final_window["quantization_limited"]:
            reasons.append(
                f"Rate uncertainty includes the {resolution:g} mA logging step; slower aging (e.g. the "
                f"{0.5579:.2f} %/100 h lifetime-compatible rate) cannot be excluded or confirmed from burn-in data."
            )
        if not model_consistent:
            reasons.append("The whole-segment trend model does not match the stable-regime rate; it is shown for context only.")
        return result
    if clearly_rising:
        result["status"] = "NOT STABILIZED"
        reasons.insert(0, f"UVIS is still rising: {window_text}; optical output is not steady.")
        return _clear_projection(result)
    if clearly_losing or not recent_ok:
        if clearly_losing:
            reasons.insert(0, f"Still degrading: {window_text} — {(-rate) / limit:.1f}× the {limit * pct:g} %/100 h stabilization criterion.")
        else:
            reasons.insert(0,
                f"Recent loss is accelerating: {-latest['rate'] * pct:.2f} %/100 h over the last {window_hours:g} h "
                f"(95% CI {-latest['high'] * pct:.2f} to {-latest['low'] * pct:.2f}), above the criterion, although {window_text}."
            )
        if not model_consistent:
            reasons.append(
                f"The whole-segment trend model ({model_rate * pct if model_rate is not None else float('nan'):+.2f} %/100 h now) does not reproduce the measured rate; "
                "model-based projections are withheld."
            )
        if persistent_aging:
            result["status"] = "NOT STABILIZED"
            reasons.append(f"Fitted persistent aging component of {aging_loss * pct:.2f} %/100 h exceeds the criterion; no plateau is expected.")
            return _clear_projection(result)
        if result["decelerating"]:
            result["status"] = "STABILIZING"
            reasons.append(
                f"Loss rate is falling (previous {window_hours:g} h window: {-previous_window['rate'] * pct:.2f} %/100 h; latest: {-latest['rate'] * pct:.2f} %/100 h)."
            )
            loss_now, loss_prev = -latest["rate"], -previous_window["rate"]
            if result["projected_stabilization_hours"] is None and loss_now > limit:
                rate_tau = (latest["t_end"] - previous_window["t_end"]) / math.log(loss_prev / loss_now)
                result["projected_stabilization_hours"] = t_end + rate_tau * math.log(loss_now / limit)
                result["projection_method"] = "empirical decay of the windowed loss rate"
                reasons.append(
                    f"If the loss rate keeps halving every {rate_tau * math.log(2):.0f} h, it would reach the criterion after ≈{rate_tau * math.log(loss_now / limit):.0f} h more."
                )
        elif model_consistent and result["projected_stabilization_hours"] is not None and (model_info["bootstrap_never_stabilizes_fraction"] or 0) < 0.5:
            result["status"] = "STABILIZING"
            reasons.append("Fitted burn-in transient is still decaying toward a plateau.")
        else:
            result["status"] = "NOT STABILIZED"
            prev = f" (previous {window_hours:g} h window: {-previous_window['rate'] * pct:.2f} %/100 h)" if previous_window else ""
            reasons.append(f"No significant deceleration of the loss rate{prev}; degradation is persisting.")
            return _clear_projection(result)
        _finish_projection(result, t_end, confirmation_hours)
        return result
    if not resolvable:
        result["status"] = "INDETERMINATE"
        reasons.insert(0,
            f"Rate not resolvable: {window_text}; the ±{half * pct:.2f} %/100 h uncertainty exceeds the "
            f"{resolvable_limit * pct:g} %/100 h resolvability limit (2× criterion)."
        )
        return _clear_projection(result)
    result["status"] = "STABILIZING"
    if point_ok:
        reasons.insert(0, f"Within the criterion: {window_text}.")
    else:
        reasons.insert(0, f"Near the criterion: {window_text}; loss is above {limit * pct:g} %/100 h but not significantly.")
    if not transient_ok:
        reasons.append(f"Fitted burn-in transient still holds {100 * transient_left:.1f}% of signal (limit {100 * max_residual_transient:g}%).")
    if point_ok and transient_ok and not confirmed:
        reasons.append(f"Stable regime has lasted {result['compliant_hours']:.0f} h; {required:g} h is required for confirmation.")
    _finish_projection(result, t_end, confirmation_hours)
    if point_ok and transient_ok and not confirmed:
        result["additional_test_hours"] = required - result["compliant_hours"]
    elif result["additional_test_hours"] is None:
        result["additional_test_hours"] = confirmation_hours if point_ok else None
    return result


def _stable_regime(
    seg: list[dict[str, Any]],
    t_end: float,
    min_window: float,
    limit: float,
    resolution: float | None,
    dither_sd: float | None,
    latest: dict[str, Any],
    step: float = 2.0,
    min_left: float = 12.0,
    min_right: float = 24.0,
) -> tuple[dict[str, Any], float]:
    """Trailing regime after the last significant change of loss rate.

    Recursive segmented regression: on the remaining record, candidate knees
    are scored by the residual sum of squares of a continuous two-slope fit
    of log UVIS (all points used jointly, which locates staircase-quantized
    knees robustly).  A knee is significant when the log-rates on its two
    sides, each with an autocorrelation- and quantization-aware 95% interval,
    differ by more than their combined uncertainty plus half the
    stabilization criterion.  The best significant knee starts a new regime
    and the search repeats on the data after it.
    """
    start = previous = seg[0]["t"]
    min_right = max(min_right, min_window)
    while t_end - start >= min_left + min_right:
        pts = [b for b in seg if b["t"] >= start - 1e-9]
        knees = []
        k = start + min_left
        while k <= t_end - min_right + 1e-9:
            rss = _broken_stick_rss(pts, k)
            if rss is not None:
                knees.append((rss, k))
            k += step
        chosen = None
        for _, k in sorted(knees):
            left = window_rate(seg, k, k - start, resolution, dither_sd, step_floor=True)
            right = window_rate(seg, t_end, t_end - k, resolution, dither_sd, step_floor=True)
            if not (left and right):
                continue
            gap = abs(left["rate"] - right["rate"]) - 0.5 * limit
            if gap > math.hypot(left["half_width"], right["half_width"]):
                chosen = k
                break
        if chosen is None:
            break
        previous, start = start, chosen
    if start > previous:
        start = _extend_back(seg, start, max(previous, start - min_right), t_end, resolution, dither_sd)
    if t_end - start < min_window - 1e-9:
        return latest, t_end - latest["t_start"]
    regime = window_rate(seg, t_end, t_end - start, resolution, dither_sd)
    # A longer window less precise than the latest one indicates unmodelled curvature.
    if regime is None or regime["half_width"] > latest["half_width"]:
        return latest, t_end - latest["t_start"]
    return regime, t_end - regime["t_start"]


def _extend_back(
    seg: list[dict[str, Any]],
    start: float,
    earliest: float,
    t_end: float,
    resolution: float | None,
    dither_sd: float | None,
    block: float = 6.0,
) -> float:
    """Move a regime start earlier while earlier data already lie on the regime line.

    A rounded corner biases the fitted knee late.  Preceding 6 h blocks are
    accepted while their median is within half a logging step (or two dither
    SDs) of the regime's log-linear fit extrapolated backwards.
    """
    pts = [b for b in seg if start - 1e-9 <= b["t"] <= t_end + 1e-9]
    if len(pts) < 6:
        return start
    x = [b["t"] for b in pts]
    y = [math.log(b["median"]) for b in pts]
    mx, my = statistics.fmean(x), statistics.fmean(y)
    sxx = sum((v - mx) ** 2 for v in x)
    if sxx <= 0:
        return start
    slope = sum((a - mx) * (b - my) for a, b in zip(x, y)) / sxx
    tolerance = max(0.5 * (resolution or 0.0), 2 * (dither_sd or 0.0))
    if tolerance <= 0:
        return start
    while start - block >= earliest - 1e-9:
        chunk = [b for b in seg if start - block - 1e-9 <= b["t"] < start - 1e-9]
        if len(chunk) < 3:
            break
        mid = statistics.fmean(b["t"] for b in chunk)
        expected = math.exp(my + slope * (mid - mx))
        if abs(statistics.median(b["median"] for b in chunk) - expected) > tolerance + 1e-9:
            break
        start = min(b["t"] for b in chunk)
    return start


def _broken_stick_rss(pts: list[dict[str, Any]], knee: float) -> float | None:
    """RSS of log(median) ~ a + b1*min(t-knee, 0) + b2*max(t-knee, 0)."""
    rows = [(1.0, min(b["t"] - knee, 0.0), max(b["t"] - knee, 0.0), math.log(b["median"])) for b in pts]
    if len(rows) < 6:
        return None
    ata = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]
    aty = [sum(r[i] * r[3] for r in rows) for i in range(3)]
    try:
        beta = _solve3(ata, aty)
    except ZeroDivisionError:
        return None
    return sum((r[3] - beta[0] - beta[1] * r[1] - beta[2] * r[2]) ** 2 for r in rows)


def _solve3(a: list[list[float]], b: list[float]) -> list[float]:
    m = [row[:] + [v] for row, v in zip(a, b)]
    for col in range(3):
        pivot = max(range(col, 3), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-15:
            raise ZeroDivisionError
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(3):
            if r != col:
                f = m[r][col] / m[col][col]
                for cc in range(col, 4):
                    m[r][cc] -= f * m[col][cc]
    return [m[i][3] / m[i][i] for i in range(3)]


def _clear_projection(result: dict[str, Any]) -> dict[str, Any]:
    result["projected_stabilization_hours"] = None
    result["projected_stabilization_interval_hours"] = None
    result["projected_further_loss_percent"] = None
    result["additional_test_hours"] = None
    return result


def _finish_projection(result: dict[str, Any], t_end: float, confirmation_hours: float) -> None:
    projected = result["projected_stabilization_hours"]
    if projected is not None:
        result["additional_test_hours"] = max(0.0, projected - t_end) + confirmation_hours


def _curve_grid(start: float, end: float, count: int) -> list[float]:
    if end <= start:
        return [start]
    return [start + (end - start) * i / (count - 1) for i in range(count)]
