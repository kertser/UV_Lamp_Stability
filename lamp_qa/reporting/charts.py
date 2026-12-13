"""Static report charts rendered with matplotlib's object-oriented API (no pyplot global state)."""

from __future__ import annotations

import io
import math
import threading
from dataclasses import dataclass
from typing import Any, Iterable

from .branding import NAVY, lamp_color

DPI = 180
WIDTH_IN = 7.0
_LOCK = threading.Lock()

GREEN = "#16a34a"
MARKER_GREY = "#64748b"
DISCONTINUITY = "#c2416b"
PROJECTION = "#b45309"
LIFETIME = "#7c3aed"
AXIS_TEXT = "#4a5568"


@dataclass(frozen=True)
class Chart:
    png: bytes
    width_in: float
    height_in: float


def _num(value: Any) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return math.nan
    return result if math.isfinite(result) else math.nan


def _finite(values: Iterable[float]) -> list[float]:
    return [v for v in values if math.isfinite(v)]


def _segmented(points: list[dict[str, Any]], keys: tuple[str, ...]) -> tuple[list[float], dict[str, list[float]]]:
    """Return x and value columns with NaN breaks between record segments (counter resets/discontinuities)."""
    xs: list[float] = []
    cols: dict[str, list[float]] = {key: [] for key in keys}
    last = None
    for point in points:
        seg = point.get("seg")
        if last is not None and seg != last:
            xs.append(math.nan)
            for key in keys:
                cols[key].append(math.nan)
        xs.append(_num(point.get("t")))
        for key in keys:
            cols[key].append(_num(point.get(key)))
        last = seg
    return xs, cols


def _figure(height: float, nrows: int = 1, ncols: int = 1, sharex: bool = False, height_ratios=None):
    from matplotlib.figure import Figure

    fig = Figure(figsize=(WIDTH_IN, height), dpi=DPI, facecolor="white", layout="constrained")
    gridspec = {"height_ratios": height_ratios} if height_ratios else None
    axes = fig.subplots(nrows, ncols, sharex=sharex, squeeze=False, gridspec_kw=gridspec)
    for ax in axes.flat:
        ax.set_facecolor("white")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color("#b8c4ce")
            ax.spines[side].set_linewidth(0.8)
        ax.tick_params(colors=AXIS_TEXT, labelsize=7.5, length=3, width=0.6)
        ax.grid(True, color="#e7edf1", linewidth=0.6)
        ax.set_axisbelow(True)
    return fig, axes


def _labels(ax, title: str | None = None, xlabel: str | None = None, ylabel: str | None = None) -> None:
    if title:
        ax.set_title(title, loc="left", fontsize=9.5, color=NAVY, fontweight="bold", pad=6)
    if xlabel:
        ax.set_xlabel(xlabel, fontsize=8, color=AXIS_TEXT)
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=8, color=AXIS_TEXT)


def _legend(fig, *axes, ncols: int = 4) -> None:
    """Place one legend below the plot area so it never hides data."""
    handles, labels = [], []
    for ax in axes:
        for handle, label in zip(*ax.get_legend_handles_labels()):
            if label not in labels:
                handles.append(handle)
                labels.append(label)
    if handles:
        fig.legend(handles, labels, loc="outside lower center", ncols=min(ncols, len(handles)), fontsize=7,
                   frameon=False, handlelength=2.2, columnspacing=1.6)


def _render(fig) -> Chart:
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    FigureCanvasAgg(fig)
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=DPI, facecolor="white")
    width, height = fig.get_size_inches()
    return Chart(buffer.getvalue(), float(width), float(height))


def _vmarker(ax, x: float, label: str | None, color: str, dashed: bool = False) -> None:
    from matplotlib.transforms import blended_transform_factory

    ax.axvline(x, color=color, linewidth=0.9, linestyle=(0, (2, 3)) if dashed else (0, (5, 3)), alpha=0.9)
    if label:
        transform = blended_transform_factory(ax.transData, ax.transAxes)
        ax.text(x, 0.97, f" {label}", transform=transform, rotation=90, va="top", ha="right",
                fontsize=6.5, color=color)


def _window_band(ax, mk: dict[str, Any], stab: dict[str, Any], end: float | None, label: bool = True) -> None:
    from matplotlib.transforms import blended_transform_factory

    start, stop = mk.get("assessment_start_hours"), mk.get("assessment_end_hours")
    transform = blended_transform_factory(ax.transData, ax.transAxes)
    if start is not None and stop is not None:
        ax.axvspan(start, stop, color=GREEN, alpha=0.09, linewidth=0)
        if label:
            source = "manual" if (stab.get("assessment_window") or {}).get("source") == "manual" else "assessment"
            ax.text(start, 0.03, f" {source} window", transform=transform, fontsize=6.5, color="#15803d", va="bottom")
    elif end is not None:
        window = (stab.get("criteria") or {}).get("window_hours") or 48
        ax.axvspan(end - window, end, color="#0e7c86", alpha=0.07, linewidth=0)
        if label:
            ax.text(end - window, 0.03, f" latest {window:g} h window", transform=transform, fontsize=6.5,
                    color="#0e7c86", va="bottom")


def optical_chart(analysis: dict[str, Any], lamp: dict[str, Any], index: int) -> Chart | None:
    from matplotlib.ticker import FuncFormatter

    series = lamp.get("series") or {}
    optical = series.get("optical") or []
    if not optical:
        return None
    color = lamp_color(index)
    stab = lamp.get("stabilization") or {}
    mk = series.get("markers") or {}
    settings = analysis.get("settings") or {}
    end = _num(optical[-1].get("t"))
    fig, axes = _figure(3.7)
    ax = axes[0][0]
    _window_band(ax, mk, stab, end)
    xs, cols = _segmented(optical, ("rel", "lo", "hi"))
    pct = lambda values: [v * 100 for v in values]  # noqa: E731
    ax.fill_between(xs, pct(cols["lo"]), pct(cols["hi"]), color=color, alpha=0.16, linewidth=0, label="10–90% within hour")
    ax.plot(xs, pct(cols["rel"]), color=color, linewidth=1.6, label="Hourly median")
    model = series.get("model") or []
    if model:
        ax.plot([_num(p.get("t")) for p in model], [_num(p.get("rel")) * 100 for p in model], color="#0f172a",
                linewidth=1.1, linestyle=(0, (6, 4)), alpha=0.75, label="Fitted trend model")
    projection = series.get("projection") or []
    if projection:
        ax.plot([_num(p.get("t")) for p in projection], [_num(p.get("rel")) * 100 for p in projection], color=PROJECTION,
                linewidth=1.4, linestyle=(0, (2, 3)), label="Conditional extrapolation")
    ax.axhline(100, color="#cbd5e1", linewidth=0.8, linestyle=(0, (2, 4)))
    if mk.get("burn_in_hours") is not None:
        _vmarker(ax, mk["burn_in_hours"], f"{settings.get('nominal_burn_in_hours', 100):g} h burn-in", MARKER_GREY)
    for t in mk.get("discontinuities") or []:
        _vmarker(ax, t, "discontinuity", DISCONTINUITY, dashed=True)
    onset, start = mk.get("onset_hours"), mk.get("assessment_start_hours")
    if onset is not None and not (start is not None and abs(onset - start) < 2):
        _vmarker(ax, onset, "compliance onset", "#15803d")
    projected = mk.get("projected_stabilization_hours")
    settled = stab.get("status") in {"STABILIZED", "STABLE FROM START"}
    if projected is not None and math.isfinite(end) and projected > end + 0.5 and not settled:
        _vmarker(ax, projected, "projected stabilization", PROJECTION)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.set_xlim(left=0)
    _labels(ax, f"Optical output (UVIS) · Lamp {lamp.get('lamp_id')}",
            "Reconstructed full-power operating time in this record (h)", "UVIS relative to first hour")
    _legend(fig, ax)
    return _render(fig)


def rate_chart(analysis: dict[str, Any], lamp: dict[str, Any], index: int) -> Chart | None:
    series = lamp.get("series") or {}
    rate = series.get("rate") or []
    if not rate:
        return None
    color = lamp_color(index)
    stab = lamp.get("stabilization") or {}
    crit = stab.get("criteria") or {}
    mk = series.get("markers") or {}
    limit = float(crit.get("max_loss_rate_percent_per_100h") or 2.0)
    lifetime = crit.get("lifetime_rate_percent_per_100h")
    xs, cols = _segmented(rate, ("rate", "low", "high"))
    loss = [-v for v in cols["rate"]]
    lower = [-v for v in cols["high"]]
    upper = [-v for v in cols["low"]]
    fig, axes = _figure(3.1)
    ax = axes[0][0]
    _window_band(ax, mk, stab, None, label=False)
    ax.axhspan(-limit, limit, color=GREEN, alpha=0.13, linewidth=0, label=f"±{limit:g} %/100 h stabilization zone")
    if lifetime is not None:
        ax.axhline(lifetime, color=LIFETIME, linewidth=1.0, linestyle=(0, (5, 4)),
                   label=f"Lifetime-compatible rate {lifetime:.2f} %/100 h")
    ax.axhline(0, color="#94a3b8", linewidth=0.8)
    ax.fill_between(xs, lower, upper, color=color, alpha=0.2, linewidth=0, label="95% interval")
    ax.plot(xs, loss, color=color, linewidth=1.6, label="Loss rate")
    for t in mk.get("discontinuities") or []:
        _vmarker(ax, t, None, DISCONTINUITY, dashed=True)
    finite = _finite(loss)
    low = min(-limit * 2, (min(finite) if finite else -limit) - 1)
    high = max(limit * 3, (max(finite) if finite else limit * 4) * 1.1)
    ax.set_ylim(low, high)
    _labels(ax, f"Local loss rate ({crit.get('window_hours', 48):g} h rolling window) · Lamp {lamp.get('lamp_id')}",
            "Window end (h)", "Loss rate (%/100 h, + = loss)")
    _legend(fig, ax)
    return _render(fig)


def electrical_chart(lamp: dict[str, Any], index: int) -> Chart | None:
    electrical = (lamp.get("series") or {}).get("electrical") or []
    rows = []
    for key, label, unit, color in (("kw", "Power", "kW", "#2f6fd6"), ("a", "Current", "A", "#0e7c86"),
                                    ("v", "Voltage", "V", "#d9822b")):
        values = [_num(p.get(key)) for p in electrical]
        if _finite(values):
            rows.append((key, label, unit, color, values))
    if not rows:
        return None
    xs = [_num(p.get("t")) for p in electrical]
    fig, axes = _figure(1.0 + 1.05 * len(rows), nrows=len(rows), sharex=True)
    for ax, (_key, label, unit, color, values) in zip(axes[:, 0], rows):
        finite = sorted(_finite(values))
        median = finite[len(finite) // 2]
        ax.plot(xs, values, color=color, linewidth=1.2)
        ax.axhline(median, color="#94a3b8", linewidth=0.7, linestyle=(0, (1, 2)))
        span = finite[-1] - finite[0]
        minimum_span = max(abs(median) * 0.005, 0.02)
        if span < minimum_span:
            middle = (finite[-1] + finite[0]) / 2
            ax.set_ylim(middle - minimum_span / 2, middle + minimum_span / 2)
        ax.set_ylabel(f"{label} ({unit})", fontsize=7.5, color=AXIS_TEXT)
        ax.text(1.0, 1.01, f"median {median:.4g} {unit}", transform=ax.transAxes, ha="right", va="bottom", fontsize=6.5,
                color=AXIS_TEXT)
    axes[0][0].set_title(f"Electrical operation (hourly medians, lamp on) · Lamp {lamp.get('lamp_id')}", loc="left",
                         fontsize=9.5, color=NAVY, fontweight="bold", pad=6)
    axes[-1][0].set_xlabel("Operating time (h)", fontsize=8, color=AXIS_TEXT)
    axes[-1][0].set_xlim(left=0)
    return _render(fig)


def comparison_chart(analysis: dict[str, Any]) -> Chart | None:
    from matplotlib.ticker import FuncFormatter

    lamps = analysis.get("lamps") or []
    if len(lamps) < 2:
        return None
    fig, axes = _figure(3.2, ncols=2)
    left, right = axes[0]
    limit = 2.0
    for index, lamp in enumerate(lamps):
        series = lamp.get("series") or {}
        color = lamp_color(index)
        limit = float(((lamp.get("stabilization") or {}).get("criteria") or {}).get("max_loss_rate_percent_per_100h") or limit)
        xs, cols = _segmented(series.get("optical") or [], ("rel",))
        left.plot(xs, [v * 100 for v in cols["rel"]], color=color, linewidth=1.5, label=f"Lamp {lamp.get('lamp_id')}")
        xs, cols = _segmented(series.get("rate") or [], ("rate",))
        right.plot(xs, [-v for v in cols["rate"]], color=color, linewidth=1.5, label=f"Lamp {lamp.get('lamp_id')}")
    left.axhline(100, color="#cbd5e1", linewidth=0.8, linestyle=(0, (2, 4)))
    left.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%"))
    left.set_xlim(left=0)
    right.axhspan(-limit, limit, color=GREEN, alpha=0.13, linewidth=0)
    right.axhline(0, color="#94a3b8", linewidth=0.8)
    _labels(left, "Relative UVIS (all lamps)", "Operating time (h)", "UVIS relative to first hour")
    _labels(right, "Loss rate (all lamps)", "Window end (h)", "%/100 h, + = loss")
    _legend(fig, left, ncols=6)
    return _render(fig)


def retention_chart(analysis: dict[str, Any]) -> Chart | None:
    from matplotlib.ticker import FuncFormatter

    settings = analysis.get("settings") or {}
    lamps = [(i, lamp) for i, lamp in enumerate(analysis.get("lamps") or [])
             if (((lamp.get("reliability") or {}).get("optical_life") or {}).get("retention"))]
    if not lamps:
        return None
    service = float(settings.get("service_lifetime_hours") or 4000)
    threshold = 100 * float(settings.get("minimum_retention") or 0.8)
    fig, axes = _figure(3.2)
    ax = axes[0][0]
    for index, lamp in lamps:
        retention = lamp["reliability"]["optical_life"]["retention"]
        color = lamp_color(index)
        xs = [0.0] + [_num(r.get("hours")) for r in retention]
        expected = [100.0] + [_num(r.get("expected_percent")) for r in retention]
        lower = [100.0] + [_num(r.get("lower95_percent")) for r in retention]
        ax.fill_between(xs, lower, expected, color=color, alpha=0.08, linewidth=0)
        ax.plot(xs, expected, color=color, linewidth=1.6, marker="o", markersize=3, label=f"Lamp {lamp.get('lamp_id')} expected")
        ax.plot(xs, lower, color=color, linewidth=1.0, linestyle=(0, (4, 3)), label=f"Lamp {lamp.get('lamp_id')} 95% worst case")
    ax.axhline(threshold, color="#dc2626", linewidth=1.0, linestyle=(0, (4, 3)), label=f"L{threshold:.0f} threshold")
    ax.axvline(service, color=NAVY, linewidth=0.9, linestyle=(0, (1, 2)))
    ax.text(service, 0.97, f" {service:,.0f} h service life", transform=ax.get_xaxis_transform(), rotation=90,
            va="top", ha="right", fontsize=6.5, color=NAVY)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.set_xlim(0, service * 1.04)
    _labels(ax, "Projected UV retention (conditional constant-rate extrapolation)",
            "Operating hours from the stabilized level (h)", "Expected UV output")
    _legend(fig, ax)
    return _render(fig)


def lamp_charts(analysis: dict[str, Any], lamp: dict[str, Any], index: int) -> dict[str, Chart | None]:
    with _LOCK:
        return {
            "optical": optical_chart(analysis, lamp, index),
            "rate": rate_chart(analysis, lamp, index),
            "electrical": electrical_chart(lamp, index),
        }


def batch_charts(analysis: dict[str, Any]) -> dict[str, Chart | None]:
    with _LOCK:
        return {"comparison": comparison_chart(analysis), "retention": retention_chart(analysis)}
