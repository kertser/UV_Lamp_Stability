"""Conservative, explainable analysis for imperfect MP UV lamp histories."""

from __future__ import annotations

import datetime as dt
import hashlib
import math
import statistics
from typing import Any

from . import __version__, stability
from .ingest import find_column, map_columns, parse_datetime, parse_number, read_table

DEFAULT_SETTINGS = {
    "nominal_burn_in_hours": 100.0,
    "service_lifetime_hours": 4000.0,
    "minimum_retention": 0.8,
    "sensor_zero_ma": 4.0,
    "sensor_min_ma": 4.0,
    "sensor_max_ma": 20.0,
    "sensor_warning_ma": 18.0,
    "full_power_tolerance": 0.03,
    "maximum_integrated_gap_minutes": 20.0,
    "stabilization_window_hours": 48.0,
    "stabilization_confirmation_hours": 24.0,
    "stabilization_max_loss_rate_percent_per_100h": 2.0,
    "stabilization_max_residual_transient_percent": 1.0,
}

_REQUIRED = {
    "date": ("Date", "Timestamp", "Date/Time", "Time"),
    "lamp_id": ("Lamp-Id", "Lamp ID", "Lamp", "Channel"),
    "uvis": ("Lamp-UVIS [mA]", "UVIS [mA]", "UVIS", "Lamp UVIS"),
}


def _median_abs_deviation(values: list[float]) -> float | None:
    if not values:
        return None
    median = statistics.median(values)
    return statistics.median(abs(value - median) for value in values)


def _robust_slope(x: list[float], y: list[float]) -> float | None:
    """Theil-Sen slope, which resists isolated spikes without hiding persistent trends."""
    if len(x) != len(y):
        raise ValueError("Slope inputs must have equal lengths.")
    if len(x) > 400:
        # Deterministic thinning bounds memory and runtime on multi-day 5-minute
        # recordings while preserving the full time span.
        indices = sorted({round(i * (len(x) - 1) / 399) for i in range(400)})
        x = [x[index] for index in indices]
        y = [y[index] for index in indices]
    pairs = [
        (y[j] - y[i]) / (x[j] - x[i])
        for i in range(len(x))
        for j in range(i + 1, len(x))
        if x[j] != x[i]
    ]
    return statistics.median(pairs) if pairs else None


def _json_number(value: float | None, digits: int = 5) -> float | None:
    return round(value, digits) if value is not None and math.isfinite(value) else None


def _row_value(row: dict[str, str], column: str | None) -> float | None:
    return parse_number(row.get(column)) if column else None


def _utc_datetime(value: dt.datetime) -> dt.datetime:
    return value.replace(tzinfo=None)


def _classify_sensor(
    values: list[float],
    off_values: list[float],
    sensor_min_ma: float,
    sensor_max_ma: float,
    sensor_warning_ma: float,
) -> tuple[str, list[str]]:
    issues: list[str] = []
    valid = [value for value in values if 0 < value <= 100]
    if not valid:
        return "UNRELIABLE", ["UVIS has no positive, finite readings."]
    if len(valid) < max(3, len(values) * 0.1):
        issues.append("Most UVIS readings are missing or nonpositive.")
        return "UNRELIABLE", issues
    low = sum(value < sensor_min_ma for value in valid)
    out_of_range = sum(value > sensor_max_ma for value in valid)
    near_high = sum(sensor_warning_ma <= value <= sensor_max_ma for value in valid)
    if out_of_range / len(valid) > 0.05:
        issues.append(f"UVIS contains values above the configured {sensor_max_ma:g} mA range.")
        return "SUSPECTED SENSOR ISSUE", issues
    if near_high / len(valid) > 0.1:
        issues.append(f"UVIS frequently operates in the configured {sensor_warning_ma:g}–{sensor_max_ma:g} mA warning region.")
    if low / len(valid) > 0.5:
        issues.append("Most UVIS readings are below the nominal 4 mA range.")
        return "UNRELIABLE", issues
    rounded = [round(value, 1) for value in valid]
    if len(set(rounded)) <= 2 and len(valid) >= 10:
        if statistics.median(valid) >= sensor_warning_ma:
            issues.append("Nearly constant high-level signal may conceal degradation.")
            return "SUSPECTED SENSOR ISSUE", issues
        issues.append("Signal is nearly constant at recorded resolution; stability is not proof of no change.")
    if off_values and statistics.median(abs(value) for value in off_values) <= 0.2:
        issues.append("Lamp-off readings provide supporting evidence for a near-zero dark signal.")
    return ("USABLE FOR RELATIVE ANALYSIS" if issues else "RELIABLE"), issues


def _operating_time(
    points: list[dict[str, Any]], maximum_gap_minutes: float
) -> tuple[float, float, list[dict[str, Any]]]:
    accumulated = 0.0
    full_power = 0.0
    transitions: list[dict[str, Any]] = []
    for index, point in enumerate(points):
        point["operating_hours"] = accumulated
        point["full_power_hours"] = full_power
        if index + 1 == len(points):
            continue
        nxt = points[index + 1]
        minutes = (nxt["timestamp"] - point["timestamp"]).total_seconds() / 60
        if minutes <= 0:
            continue
        active = point["is_on"]
        next_active = nxt["is_on"]
        if active != next_active:
            transitions.append({
                "at": nxt["timestamp"].isoformat(sep=" "),
                "event": "LAMP START" if next_active else "LAMP SHUTDOWN",
                "confidence": "inferred from individual electrical readings",
            })
        if minutes > maximum_gap_minutes:
            if minutes >= 60:
                transitions.append({
                    "at": nxt["timestamp"].isoformat(sep=" "),
                    "event": "LOGGING GAP",
                    "duration_minutes": round(minutes, 1),
                    "note": "Time in this gap was not counted as operating time.",
                })
            continue
        # Integrate only intervals bracketed by an active reading. Transitions
        # contribute half an interval to avoid over-counting uncertain edges.
        if active and next_active:
            accumulated += minutes / 60
            if point["full_power"] and next_active:
                full_power += minutes / 60
        elif active or next_active:
            accumulated += minutes / 120
            if point["full_power"] or nxt["full_power"]:
                full_power += minutes / 120
    return accumulated, full_power, transitions


def _detect_optical_steps(points: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flag persistent large local UVIS steps without assigning a physical cause."""
    events: list[dict[str, Any]] = []
    window = 6
    index = window
    while index + window <= len(points):
        before = points[index - window:index]
        after = points[index:index + window]
        before_signal = statistics.median(point["corrected_uvis"] for point in before)
        after_signal = statistics.median(point["corrected_uvis"] for point in after)
        change = (after_signal - before_signal) / before_signal if before_signal > 0 else 0
        if abs(change) >= 0.15:
            before_power = [point["kw"] for point in before if point["kw"] is not None and point["kw"] > 0]
            after_power = [point["kw"] for point in after if point["kw"] is not None and point["kw"] > 0]
            power_change = None
            if before_power and after_power:
                base_power = statistics.median(before_power)
                power_change = (
                    (statistics.median(after_power) - base_power) / base_power
                    if base_power > 0 else None
                )
            events.append({
                "at": points[index]["timestamp"].isoformat(sep=" "),
                "event": "UNEXPLAINED OPTICAL DISCONTINUITY",
                "relative_change_percent": round(change * 100, 2),
                "electrical_power_change_percent": round(power_change * 100, 2) if power_change is not None else None,
                "interpretation": (
                    "Optical step coincides with a material electrical-power change."
                    if power_change is not None and abs(power_change) >= 0.03
                    else "UVIS step is not uniquely attributable; calibration, optical path, local emission, or lamp behavior may contribute."
                ),
                "status": "hypothesis; operator review required",
            })
            index += window
        else:
            index += 1
    return events


def _analyze_lamp(
    lamp_id: str,
    rows: list[dict[str, Any]],
    settings: dict[str, float],
    initial_physical_age_hours: float | None,
    rated_power_kw: float | None,
    calibration_verified: bool,
    manual_start_hours: float | None = None,
) -> dict[str, Any]:
    rows.sort(key=lambda point: point["timestamp"])
    issues: list[dict[str, str]] = []
    normalized_lamp_id = lamp_id.strip().lower()
    if normalized_lamp_id in {"1", "a", "lamp 1", "lamp a"}:
        uvts_channel = "uvts_a"
    elif normalized_lamp_id in {"2", "b", "lamp 2", "lamp b"}:
        uvts_channel = "uvts_b"
    else:
        uvts_channel = None
        if any(point.get("uvts_a") is not None or point.get("uvts_b") is not None for point in rows):
            issues.append({"severity": "warning", "message": "UVTS-A/B channels are present but Lamp-Id does not identify which channel belongs to this lamp; UVTS was not assigned."})
    for point in rows:
        point["uvts"] = point.get(uvts_channel) if uvts_channel else None
    timestamps = [point["timestamp"] for point in rows]
    ages = [point["age"] for point in rows if point["age"] is not None]
    age_resets = [
        (rows[i]["timestamp"], ages[i] if i < len(ages) else None)
        for i in range(1, len(rows))
        if rows[i]["age"] is not None and rows[i - 1]["age"] is not None
        and rows[i]["age"] < rows[i - 1]["age"] - 0.25
    ]
    if age_resets:
        issues.append({"severity": "warning", "message": f"Recorded Lamp-Age decreases {len(age_resets)} time(s); it is treated as supplementary evidence, not true age."})

    on_points = [point for point in rows if point["is_on"]]
    measured_power = [point["kw"] for point in on_points if point["kw"] is not None and point["kw"] > 0]
    measured_power_median = statistics.median(measured_power) if measured_power else None
    measured_power_mad = _median_abs_deviation(measured_power)
    robust_power_variability_pct = (
        100 * 1.4826 * measured_power_mad / measured_power_median
        if measured_power_median and measured_power_mad is not None else None
    )
    electrical_stability = (
        "INDETERMINATE" if robust_power_variability_pct is None
        else "STABLE" if robust_power_variability_pct <= 1
        else "UNSTABLE"
    )
    power_values = [point["kw"] for point in on_points if point["kw"] is not None and point["kw"] > 0]
    inferred_kw = rated_power_kw if rated_power_kw is not None and rated_power_kw > 0 else (
        statistics.median(power_values) if power_values else None
    )
    if inferred_kw is None:
        issues.append({"severity": "critical", "message": "No usable positive lamp electrical-power readings; operating time and rated-power behavior are indeterminate."})
        inferred_kw = 0.0
    for point in rows:
        point["full_power"] = bool(
            point["is_on"] and point["kw"] is not None and inferred_kw > 0
            and abs(point["kw"] - inferred_kw) <= inferred_kw * settings["full_power_tolerance"]
        )
    op_hours, full_hours, events = _operating_time(rows, settings["maximum_integrated_gap_minutes"])
    if events:
        for event in events:
            if event["event"] == "LOGGING GAP":
                issues.append({"severity": "warning", "message": f"Logging gap of {event['duration_minutes']} min was excluded from reconstructed operating time."})
    for point in rows:
        point["uvis_valid"] = bool(
            point["uvis"] is not None
            and settings["sensor_min_ma"] <= point["uvis"] <= settings["sensor_max_ma"]
        )
        point["corrected_uvis"] = (
            point["uvis"] - settings["sensor_zero_ma"]
            if point["uvis_valid"] and point["uvis"] > settings["sensor_zero_ma"]
            else None
        )

    raw_uvis = [point["uvis"] for point in rows if point["uvis"] is not None]
    off_values = [point["uvis"] for point in rows if not point["is_on"] and point["uvis"] is not None]
    sensor_status, sensor_issues = _classify_sensor(
        raw_uvis,
        off_values,
        settings["sensor_min_ma"],
        settings["sensor_max_ma"],
        settings["sensor_warning_ma"],
    )
    for issue in sensor_issues:
        issues.append({"severity": "warning", "message": issue})
    excluded = sum(1 for point in rows if point["uvis"] is not None and not point["uvis_valid"])
    if excluded:
        issues.append({"severity": "warning", "message": f"{excluded} UVIS readings fall outside the configured nominal 4–20 mA range and were excluded from quantitative trend analysis."})
    active_low = sum(
        1 for point in rows
        if point["is_on"] and point["uvis"] is not None and point["uvis"] < settings["sensor_min_ma"]
    )
    active_count = sum(1 for point in rows if point["is_on"])
    if active_count and active_low / active_count > 0.05:
        issues.append({"severity": "warning", "message": f"{active_low} of {active_count} operating readings are below the configured UVIS lower range; inactive/disconnected channel and insufficient sensitivity are possible."})

    informative = [
        point for point in rows
        if point["is_on"] and point["full_power"] and point["uvis_valid"] and point["corrected_uvis"] is not None
    ]
    optical_events = _detect_optical_steps(informative)
    events.extend(optical_events)
    for event in optical_events:
        issues.append({"severity": "warning", "message": f"Persistent UVIS discontinuity of {event['relative_change_percent']:+.1f}% at {event['at']}; cause is not identifiable from UVIS alone."})
    if not informative:
        issues.append({"severity": "critical", "message": "No informative, in-range UVIS data were collected during full-power operation."})
    first_time = timestamps[0]
    test_hours = (timestamps[-1] - first_time).total_seconds() / 3600 if len(timestamps) > 1 else 0
    x = [point["operating_hours"] for point in informative]
    y = [point["corrected_uvis"] for point in informative]
    origin = min(x) if x else 0.0
    rel_x = [value - origin for value in x]
    log_slope = _robust_slope(rel_x, [math.log(value) for value in y]) if len(y) >= 3 else None
    if log_slope is not None:
        rate_pct_per_hour = 100 * (math.exp(log_slope) - 1)
    else:
        rate_pct_per_hour = None

    window = settings["stabilization_window_hours"]
    duration = max(rel_x) - min(rel_x) if rel_x else 0
    resolution_ma = _estimate_resolution(raw_uvis)
    if resolution_ma is None and raw_uvis:
        resolution_ma = 0.1
        issues.append({"severity": "warning", "message": "UVIS logging resolution could not be inferred (constant signal); 0.1 mA is assumed. A constant reading is not evidence of zero optical change."})
    discontinuity_times = {
        event["at"] for event in optical_events
        if event["event"] == "UNEXPLAINED OPTICAL DISCONTINUITY"
    }
    segment_ids = []
    segment = 0
    for point in informative:
        if point["timestamp"].isoformat(sep=" ") in discontinuity_times:
            segment += 1
        segment_ids.append(segment)
    bins = stability.hourly_bins(rel_x, y, segment_ids)
    bin_lookup = {(b["segment"], int(b["t"])): b["median"] for b in bins}
    dither_deviations = [
        value - bin_lookup[(seg_id, int(time))]
        for time, value, seg_id in zip(rel_x, y, segment_ids)
        if (seg_id, int(time)) in bin_lookup and rel_x[-1] - time <= window
    ]
    dither_mad = _median_abs_deviation(dither_deviations)
    dither_sd = 1.4826 * dither_mad if dither_mad is not None else None
    if dither_sd is not None and dither_sd == 0 and dither_deviations:
        dither_sd = statistics.pstdev(dither_deviations)
    max_rate_per_hour = settings["stabilization_max_loss_rate_percent_per_100h"] / 100 / 100
    stab = stability.assess(
        bins,
        window_hours=window,
        confirmation_hours=settings["stabilization_confirmation_hours"],
        max_rate_per_hour=max_rate_per_hour,
        max_residual_transient=settings["stabilization_max_residual_transient_percent"] / 100,
        resolution=resolution_ma,
        dither_sd=dither_sd,
        sensor_ok=sensor_status in {"RELIABLE", "USABLE FOR RELATIVE ANALYSIS"} and len(informative) >= 3,
        recent_discontinuity=False,
        nominal_burn_in_hours=settings["nominal_burn_in_hours"],
        manual_start_hours=manual_start_hours,
    )
    if optical_events and stab["segment_start_hours"] and stab["status"] == "INDETERMINATE":
        stab["reasons"].append(
            f"Assessment is restricted to data after the last optical discontinuity (from {stab['segment_start_hours']:.0f} h)."
        )
    stabilization = stab["status"]
    final_window = stab["final_window"]
    recent_rate_pct = 100 * final_window["rate"] if final_window else None
    model_info = stab["model"]

    if sensor_status in {"SUSPECTED SENSOR ISSUE", "UNRELIABLE"}:
        behavior = "MEASUREMENT-SYSTEM ANOMALY"
    elif len(bins) < 8 or model_info is None:
        behavior = "INSUFFICIENT OPTICAL INFORMATION"
    elif stabilization in {"STABILIZED", "STABLE FROM START"}:
        behavior = (
            "STABLE OVER OBSERVED INTERVAL" if stabilization == "STABLE FROM START"
            else "BURN-IN TRANSIENT FOLLOWED BY PLATEAU"
        )
    else:
        kind = model_info["kind"]
        aging_loss = -model_info["aging_rate_per_hour"]
        rates = [w["rate"] for w in stab["rolling_rates"]]
        sign_flips = (
            max(rates) > 2 * max_rate_per_hour and min(rates) < -2 * max_rate_per_hour
            if rates else False
        )
        if sign_flips and kind not in {"transient", "transient_aging"}:
            behavior = "NONMONOTONIC OPTICAL BEHAVIOR"
        elif recent_rate_pct is not None and recent_rate_pct / 100 > max_rate_per_hour:
            behavior = "OPTICAL INCREASE OBSERVED"
        elif kind == "transient_aging" and aging_loss > max_rate_per_hour:
            behavior = "BURN-IN TRANSIENT + PERSISTENT DEGRADATION"
        elif kind == "linear" and aging_loss > max_rate_per_hour:
            behavior = "PERSISTENT OPTICAL DEGRADATION"
        elif kind in {"transient", "transient_aging"} and stabilization in {"STABILIZED", "STABLE FROM START"}:
            behavior = "BURN-IN TRANSIENT FOLLOWED BY PLATEAU"
        elif kind in {"transient", "transient_aging"}:
            behavior = "DECAYING BURN-IN TRANSIENT"
        elif stabilization in {"STABILIZED", "STABLE FROM START"}:
            behavior = "STABLE OVER OBSERVED INTERVAL"
        else:
            behavior = "INCONCLUSIVE OPTICAL BEHAVIOR"
    threshold_k = -math.log(settings["minimum_retention"]) / settings["service_lifetime_hours"]
    physical_ages = [
        initial_physical_age_hours + point["operating_hours"]
        if initial_physical_age_hours is not None else time
        for time, point in zip(rel_x, informative)
    ]
    postburn = [
        (age, value) for age, value in zip(physical_ages, y)
        if age >= settings["nominal_burn_in_hours"]
    ]
    # A short early-life curve is not evidence that a 4,000 h slope is measurable.
    forecast_status = "NOT ESTIMABLE"
    forecast_reason = "A forecast requires a STABILIZED verdict, known physical age, verified UVIS calibration, and at least 48 h of informative post-burn-in observations."
    estimated_rate = None
    retention_4000 = None
    l80 = None
    median_postburn_signal = statistics.median(value for _, value in postburn) if postburn else None
    postburn_duration = max((x for x, _ in postburn), default=0) - min((x for x, _ in postburn), default=0) if postburn else 0
    minimum_detectable_rate = (
        resolution_ma / (median_postburn_signal * postburn_duration)
        if resolution_ma is not None and median_postburn_signal and postburn_duration > 0
        else None
    )
    if (
        len(postburn) >= 10
        and postburn_duration >= 48
        and sensor_status in {"RELIABLE", "USABLE FOR RELATIVE ANALYSIS"}
        and initial_physical_age_hours is not None
        and calibration_verified
        and not optical_events
        and electrical_stability == "STABLE"
        and stabilization in {"STABILIZED", "STABLE FROM START"}
    ):
        px = [point[0] for point in postburn]
        py = [math.log(point[1]) for point in postburn]
        slope = _robust_slope(px, py)
        if slope is not None and math.isfinite(slope):
            if slope >= 0:
                forecast_reason = "No post-burn-in decrease was resolved; zero or increasing observed slope is not treated as infinite lifetime."
            elif minimum_detectable_rate is None:
                forecast_reason = "Recorded optical resolution is unknown, so the post-burn-in degradation rate is not identifiable."
            elif -slope <= minimum_detectable_rate:
                forecast_reason = "Observed post-burn-in change is below one recorded UVIS increment over the available duration; degradation is not identifiable."
            else:
                estimated_rate = -slope
                retention_4000 = math.exp(-estimated_rate * settings["service_lifetime_hours"])
                l80 = -math.log(settings["minimum_retention"]) / estimated_rate
                forecast_status = "FAVORABLE MODEL-BASED PROJECTION" if retention_4000 >= settings["minimum_retention"] else "UNFAVORABLE MODEL-BASED PROJECTION"
                forecast_reason = "Conditional exponential extrapolation from at least 48 h of resolvable post-burn-in decline with verified calibration and stable measured power; not field-validated."

    if initial_physical_age_hours is None:
        issues.append({"severity": "warning", "message": "Initial physical lamp age is unknown; elapsed test time is not treated as physical age."})
    if duration < settings["nominal_burn_in_hours"]:
        issues.append({"severity": "warning", "message": f"Informative full-power UVIS observations span only {duration:.1f} h in this record; this is shorter than the nominal 100 h burn-in target."})
    if ages:
        issues.append({"severity": "info", "message": f"Recorded Lamp-Age spans {min(ages):g}–{max(ages):g} h, but is not used as the reconstructed time coordinate."})
    if initial_physical_age_hours is not None:
        issues.append({"severity": "info", "message": f"Operator-confirmed initial physical age of {initial_physical_age_hours:g} h is applied at the first recorded timestamp."})
    if initial_physical_age_hours is not None and not calibration_verified:
        forecast_reason = "UVIS calibration is not confirmed, so a service-life projection is withheld."

    if sensor_status in {"SUSPECTED SENSOR ISSUE", "UNRELIABLE"}:
        qa_result = "HOLD / EXTEND TEST"
    elif full_hours < settings["nominal_burn_in_hours"]:
        qa_result = "HOLD / EXTEND TEST"
    elif stabilization in {"STABILIZING", "NOT STABILIZED"}:
        qa_result = "HOLD / EXTEND TEST"
    elif stabilization == "INDETERMINATE":
        qa_result = "INSUFFICIENT DATA"
    elif initial_physical_age_hours is not None and initial_physical_age_hours > 0:
        qa_result = "INSUFFICIENT DATA"
    else:
        qa_result = "CONDITIONAL PASS"

    power = [point["kw"] for point in on_points if point["kw"] is not None]
    currents = [point["current"] for point in on_points if point["current"] is not None and point["current"] > 0]
    voltages = [point["voltage"] for point in on_points if point["voltage"] is not None and point["voltage"] > 0]
    uvts = [point["uvts"] for point in informative if point["uvts"] is not None and 4 <= point["uvts"] <= 20]
    uvts_raw = [point["uvts"] for point in rows if point["uvts"] is not None]
    issue_severities = {issue["severity"] for issue in issues}
    if "critical" in issue_severities or sensor_status == "UNRELIABLE":
        data_quality = "POOR"
    elif "warning" in issue_severities:
        data_quality = "ACCEPTABLE WITH WARNINGS"
    elif not informative:
        data_quality = "INSUFFICIENT"
    else:
        data_quality = "GOOD"
    base_signal = bins[0]["median"] if bins else None
    zero = settings["sensor_zero_ma"]
    optical_series = [
        {
            "t": round(b["t"], 2),
            "rel": _json_number(b["median"] / base_signal, 5),
            "lo": _json_number(b["p10"] / base_signal, 5),
            "hi": _json_number(b["p90"] / base_signal, 5),
            "ma": _json_number(b["median"] + zero, 3),
            "seg": b["segment"],
        }
        for b in bins
    ] if base_signal else []
    electrical_groups: dict[int, list[dict[str, Any]]] = {}
    for point in on_points:
        electrical_groups.setdefault(int(point["operating_hours"] - origin), []).append(point)

    def _median_of(items: list[dict[str, Any]], key: str, positive: bool = True) -> float | None:
        values = [item[key] for item in items if item.get(key) is not None and (not positive or item[key] > 0)]
        return statistics.median(values) if values else None

    electrical_series = [
        {
            "t": round(hour + 0.5, 2),
            "kw": _json_number(_median_of(items, "kw"), 3),
            "a": _json_number(_median_of(items, "current"), 3),
            "v": _json_number(_median_of(items, "voltage"), 1),
            "uvts": _json_number(_median_of(items, "uvts"), 2),
            "uvis": _json_number(_median_of(items, "uvis"), 2),
        }
        for hour, items in sorted(electrical_groups.items())
        if len(items) >= 2
    ]
    rate_series = [
        {
            "t": round(w["t_end"], 2),
            "rate": _json_number(100 * 100 * w["rate"], 3),
            "low": _json_number(100 * 100 * w["low"], 3),
            "high": _json_number(100 * 100 * w["high"], 3),
            "seg": w["segment"],
        }
        for w in stab["rolling_rates"]
    ]
    discontinuity_hours = sorted({
        round(time, 2) for time, point in zip(rel_x, informative)
        if point["timestamp"].isoformat(sep=" ") in discontinuity_times
    })
    burn_in_marker = (
        settings["nominal_burn_in_hours"] - initial_physical_age_hours
        if initial_physical_age_hours is not None else settings["nominal_burn_in_hours"]
    )
    current_loss_rate = -final_window["rate"] if final_window else None
    hours_to_further_20pct = (
        math.log(1 / settings["minimum_retention"]) / current_loss_rate
        if current_loss_rate and current_loss_rate > 0 else None
    )
    limit_pct100 = settings["stabilization_max_loss_rate_percent_per_100h"]
    reliability = _reliability_estimate(
        final_window, stabilization, full_hours, settings, initial_physical_age_hours,
        stab["onset_hours"], rel_x[-1] if rel_x else None, calibration_verified,
    )
    recommendations: list[str] = []
    if stabilization == "NOT STABILIZED" and current_loss_rate and current_loss_rate > 0:
        recommendations.append(
            f"Do not release. UVIS is still falling at {100 * 100 * current_loss_rate:.2f} %/100 h "
            f"({100 * 100 * current_loss_rate / limit_pct100:.0f}× the {limit_pct100:g} %/100 h criterion); "
            f"if sustained, a further 20% loss would occur within ≈{hours_to_further_20pct:.0f} operating hours."
        )
        recommendations.append("Review the lamp, power supply settings, quartz sleeve / optical path fouling and UVIS sensor before continuing burn-in.")
    elif stabilization == "NOT STABILIZED":
        recommendations.append("Do not release; optical output is still changing. Investigate the cause and repeat the burn-in assessment.")
    elif stabilization == "STABILIZING":
        if stab["additional_test_hours"] is not None:
            interval = stab["projected_stabilization_interval_hours"]
            extra = (
                f" (80% bootstrap range {max(0, interval[0] - rel_x[-1]):.0f}–{max(0, interval[1] - rel_x[-1]):.0f} h + confirmation)"
                if interval and rel_x else ""
            )
            recommendations.append(
                f"Continue burn-in ≈{stab['additional_test_hours']:.0f} more full-power hours{extra}, then re-assess. Projection is conditional on the fitted trend model."
            )
        else:
            recommendations.append("Continue burn-in and re-assess; the decline is slowing but the remaining duration cannot be projected reliably.")
    elif stabilization == "INDETERMINATE":
        recommendations.append("Stabilization cannot be decided from this record; extend data collection with stable full-power operation.")
    if resolution_ma and y and resolution_ma / statistics.median(y) > 0.005:
        recommendations.append(
            f"UVIS is recorded at {resolution_ma:g} mA steps (≈{100 * resolution_ma / statistics.median(y):.1f}% of signal); finer logging resolution would allow earlier, tighter stabilization decisions."
        )
    if initial_physical_age_hours is None:
        recommendations.append("Record the lamp's physical age (operating hours before this log) to anchor the nominal 100 h burn-in and lifetime projections.")
    if not calibration_verified:
        recommendations.append("Verify UVIS sensor calibration (zero and span) before using absolute values or service-life projections.")
    if optical_events:
        recommendations.append("Inspect the unexplained optical discontinuities (sensor/window cleaning, re-mounting, power events) and annotate them in the log.")
    if stabilization in {"STABILIZED", "STABLE FROM START"}:
        life = reliability["optical_life"]
        recommendations.append(
            f"Burn-in stabilization criterion met. Indicative optical life (L80) from the stable-regime rate: {life['l80_display']}; "
            f"4,000 h compliance: {life['meets_service_lifetime']}. Confirm with long-term monitoring; burn-in data cannot demonstrate 4,000 h retention."
        )
    return {
        "lamp_id": lamp_id,
        "rows": len(rows),
        "recorded_start": timestamps[0].isoformat(sep=" "),
        "recorded_end": timestamps[-1].isoformat(sep=" "),
        "recorded_elapsed_hours": round(test_hours, 2),
        "reconstructed_operating_hours": round(op_hours, 2),
        "full_power_hours": round(full_hours, 2),
        "physical_age": "KNOWN" if initial_physical_age_hours is not None else "UNKNOWN",
        "physical_age_at_first_record_hours": _json_number(initial_physical_age_hours, 2),
        "recorded_age_range_hours": [min(ages), max(ages)] if ages else None,
        "age_counter_resets": len(age_resets),
        "inferred_nominal_power_kw": _json_number(inferred_kw, 3),
        "nominal_power_source": "operator-supplied rated kW" if rated_power_kw else "dominant positive measured kW regime; provisional",
        "electrical": {
            "power_kw_median": _json_number(measured_power_median, 4),
            "power_kw_mad": _json_number(measured_power_mad, 4),
            "robust_power_variability_percent": _json_number(robust_power_variability_pct, 3),
            "current_a_median": _json_number(statistics.median(currents) if currents else None, 4),
            "voltage_v_median": _json_number(statistics.median(voltages) if voltages else None, 3),
            "full_power_fraction": _json_number(full_hours / op_hours if op_hours else None, 4),
            "stability": electrical_stability,
        },
        "optical": {
            "uvis_status": sensor_status,
            "burn_in_behavior": behavior,
            "uvis_raw_ma_median": _json_number(statistics.median(raw_uvis) if raw_uvis else None, 3),
            "uvis_corrected_signal_median_ma": _json_number(statistics.median(y) if y else None, 3),
            "uvis_valid_readings": len(informative),
            "uvis_excluded_out_of_range": excluded,
            "uvis_resolution_ma": _json_number(resolution_ma, 3),
            "uvts_informative_readings": len(uvts),
            "uvts_channel": "UVTS-A" if uvts_channel == "uvts_a" else "UVTS-B" if uvts_channel == "uvts_b" else "unassigned",
            "uvts_raw_ma_median": _json_number(statistics.median(uvts_raw) if uvts_raw else None, 3),
            "recorded_interval_uv_change_percent": _json_number((y[-1] / y[0] - 1) * 100 if len(y) >= 2 and y[0] > 0 else None, 3),
            "robust_trend_percent_per_hour": _json_number(rate_pct_per_hour, 5),
            "recent_trend_percent_per_hour": _json_number(recent_rate_pct, 5),
            "recent_window_hours": window,
            "dither_sd_ma": _json_number(dither_sd, 4),
        },
        "stabilization": {
            "status": stabilization,
            "reasons": stab["reasons"],
            "criteria": {
                "window_hours": window,
                "confirmation_hours": settings["stabilization_confirmation_hours"],
                "max_loss_rate_percent_per_100h": limit_pct100,
                "max_residual_transient_percent": settings["stabilization_max_residual_transient_percent"],
                "lifetime_rate_percent_per_100h": round(100 * 100 * threshold_k, 4),
            },
            "current_rate_percent_per_100h": _json_number(100 * 100 * final_window["rate"], 3) if final_window else None,
            "current_rate_ci95_percent_per_100h": (
                [_json_number(100 * 100 * final_window["low"], 3), _json_number(100 * 100 * final_window["high"], 3)]
                if final_window else None
            ),
            "current_rate_quantization_limited": final_window["quantization_limited"] if final_window else None,
            "rate_vs_lifetime_limit": _json_number(current_loss_rate / threshold_k, 2) if current_loss_rate is not None else None,
            "hours_to_further_20pct_loss_at_current_rate": _json_number(hours_to_further_20pct, 0),
            "decelerating": stab["decelerating"],
            "estimated_onset_hours": _json_number(stab["onset_hours"], 2),
            "assessment_window": {
                "source": stab["window_source"],
                "start_hours": _json_number(final_window["t_start"], 2),
                "end_hours": _json_number(final_window["t_end"], 2),
                "hours": _json_number(stab["regime_hours"], 1),
                "requested_start_hours": _json_number(manual_start_hours, 2),
            } if final_window else {"source": stab["window_source"], "requested_start_hours": _json_number(manual_start_hours, 2)},
            "latest_window_rate_percent_per_100h": _json_number(100 * 100 * stab["latest_window"]["rate"], 3) if stab["latest_window"] else None,
            "latest_window_rate_ci95_percent_per_100h": (
                [_json_number(100 * 100 * stab["latest_window"]["low"], 3), _json_number(100 * 100 * stab["latest_window"]["high"], 3)]
                if stab["latest_window"] else None
            ),
            "compliant_hours": _json_number(stab["compliant_hours"], 2),
            "confirmation_time_hours": (
                _json_number(stab["onset_hours"] + window + settings["stabilization_confirmation_hours"], 2)
                if stabilization in {"STABILIZED", "STABLE FROM START"} and stab["onset_hours"] is not None else None
            ),
            "assessed_segment_hours": (
                [_json_number(stab["segment_start_hours"], 2), _json_number(stab["segment_end_hours"], 2)]
                if stab["segment_start_hours"] is not None else None
            ),
            "projected_stabilization_hours": _json_number(stab["projected_stabilization_hours"], 1),
            "projected_stabilization_interval_hours": (
                [_json_number(v, 1) for v in stab["projected_stabilization_interval_hours"]]
                if stab["projected_stabilization_interval_hours"] else None
            ),
            "additional_test_hours": _json_number(stab["additional_test_hours"], 0),
            "projected_further_loss_percent": _json_number(stab["projected_further_loss_percent"], 2),
            "model": {
                "kind": model_info["kind"],
                "label": model_info["label"],
                "tau_hours": _json_number(model_info["tau_hours"], 1),
                "tau_identifiable": model_info["tau_identifiable"],
                "consistent_with_recent_window": model_info.get("consistent_with_recent_window"),
                "rmse_percent": _json_number(model_info["rmse_percent"], 3),
                "current_rate_percent_per_100h": _json_number(100 * 100 * model_info["current_rate_per_hour"], 3) if model_info["current_rate_per_hour"] is not None else None,
                "aging_rate_percent_per_100h": _json_number(100 * 100 * model_info["aging_rate_per_hour"], 3),
                "aging_rate_ci90_percent_per_100h": (
                    [_json_number(100 * 100 * v, 3) for v in model_info["aging_rate_interval_per_hour"]]
                    if model_info["aging_rate_interval_per_hour"] else None
                ),
                "remaining_transient_percent": _json_number(100 * model_info["remaining_transient_fraction"], 3) if model_info["remaining_transient_fraction"] is not None else None,
                "aicc": {k: _json_number(v, 2) for k, v in model_info["aicc"].items()},
                "bootstrap_samples": model_info["bootstrap_samples"],
                "bootstrap_never_stabilizes_fraction": _json_number(model_info["bootstrap_never_stabilizes_fraction"], 3),
            } if model_info else None,
            "nominal_100h_assessment": (
                "INDETERMINATE: initial physical age is unknown"
                if initial_physical_age_hours is None
                else "INDETERMINATE: recording begins after the confirmed initial physical age; earlier burn-in behavior was not observed"
                if initial_physical_age_hours > 0
                else "NOT ASSESSED: fewer than the nominal 100 full-power hours are recorded"
                if full_hours < settings["nominal_burn_in_hours"]
                else "MET"
                if stabilization in {"STABLE FROM START", "STABILIZED"}
                and stab["onset_hours"] is not None
                and stab["onset_hours"] <= settings["nominal_burn_in_hours"]
                else "NOT MET / NOT CONFIRMED"
            ),
            "method": (
                "Hourly medians of informative full-power UVIS; OLS log-rate with autocorrelation- and quantization-aware "
                f"95% interval over the stable-regime window (longest trailing window ≥ {window:g} h whose halves show the same "
                "rate, or the operator-selected window). Stabilized when the loss rate is within "
                f"±{limit_pct100:g} %/100 h, its 95% interval is not entirely beyond the limit and is resolvable "
                f"(half-width ≤ {2 * limit_pct100:g} %/100 h), the latest {window:g} h agree, any fitted residual transient is ≤ "
                f"{settings['stabilization_max_residual_transient_percent']:g} %, and the regime has lasted ≥ "
                f"{window + settings['stabilization_confirmation_hours']:g} h. AICc-selected trend models with block bootstrap "
                "are used for projections of not-yet-stabilized lamps."
            ),
        },
        "lifetime": {
            "status": forecast_status,
            "reason": forecast_reason,
            "post_burn_in_observation_hours": round(postburn_duration, 2),
            "degradation_rate_per_hour": _json_number(estimated_rate, 8),
            "minimum_detectable_rate_per_hour": _json_number(minimum_detectable_rate, 8),
            "maximum_rate_for_80_percent_at_4000h": round(threshold_k, 9),
            "retention_at_4000h": _json_number(retention_4000, 4),
            "l80_service_hours": _json_number(l80, 1),
            "confidence": "NOT ESTIMABLE" if forecast_status == "NOT ESTIMABLE" else "LOW",
        },
        "reliability": reliability,
        "qa_screening": qa_result,
        "assessment": {
            "data_quality": data_quality,
            "electrical_stability": electrical_stability,
            "optical_measurement_reliability": sensor_status,
            "stabilization": stabilization,
            "lifetime_projection": forecast_status,
        },
        "events": events,
        "issues": issues,
        "recommendations": recommendations,
        "series": {
            "optical": optical_series,
            "electrical": electrical_series,
            "rate": rate_series,
            "model": [{"t": round(p["t"], 2), "rel": _json_number(p["rel"], 5)} for p in stab["model_curve"]],
            "projection": [{"t": round(p["t"], 2), "rel": _json_number(p["rel"], 5)} for p in stab["projection_curve"]],
            "markers": {
                "discontinuities": discontinuity_hours,
                "burn_in_hours": _json_number(burn_in_marker, 2),
                "onset_hours": _json_number(stab["onset_hours"], 2),
                "projected_stabilization_hours": _json_number(stab["projected_stabilization_hours"], 1),
                "segment_start_hours": _json_number(stab["segment_start_hours"], 2),
                "assessment_start_hours": _json_number(final_window["t_start"], 2) if final_window else None,
                "assessment_end_hours": _json_number(final_window["t_end"], 2) if final_window else None,
            },
        },
    }


def _estimate_resolution(values: list[float]) -> float | None:
    differences = sorted({
        round(abs(values[i] - values[j]), 6)
        for i in range(len(values))
        for j in range(max(0, i - 40), i)
        if abs(values[i] - values[j]) > 1e-8
    })
    return min(differences) if differences else None


def analyze_bytes(
    filename: str,
    content: bytes,
    *,
    metadata: dict[str, Any] | None = None,
    settings: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Ingest and analyze one operating-history file."""
    metadata = metadata or {}
    configured = dict(DEFAULT_SETTINGS)
    if settings:
        unknown = set(settings) - set(configured)
        if unknown:
            raise ValueError(f"Unknown analysis setting(s): {', '.join(sorted(unknown))}.")
        for key in configured:
            if key in settings:
                try:
                    configured[key] = float(settings[key])
                except (TypeError, ValueError):
                    raise ValueError(f"Analysis setting {key!r} must be numeric.")
    _validate_settings(configured)
    initial_age = parse_number(metadata.get("initial_physical_age_hours"))
    if metadata.get("initial_physical_age_hours") not in (None, "") and initial_age is None:
        raise ValueError("Initial physical lamp age must be a finite number of hours.")
    if metadata.get("physical_age_known") and initial_age is None:
        raise ValueError("Enter the confirmed physical lamp age at the first recorded timestamp.")
    if initial_age is not None and initial_age < 0:
        raise ValueError("Initial physical lamp age cannot be negative.")
    rated_power = parse_number(metadata.get("rated_power_kw"))
    if metadata.get("rated_power_kw") not in (None, "") and rated_power is None:
        raise ValueError("Rated electrical power must be a finite number of kW.")
    if rated_power is not None and rated_power <= 0:
        raise ValueError("Rated electrical power must be positive.")
    calibration_verified = bool(metadata.get("calibration_verified", False))
    manual_starts = _parse_assessment_starts(metadata.get("assessment_start_hours"))
    headers, source_rows = read_table(filename, content)
    columns = map_columns(headers)
    for key, aliases in _REQUIRED.items():
        if columns.get(key) is None:
            column = find_column(headers, aliases)
            columns[key] = column
        if columns.get(key) is None:
            raise ValueError(f"Required column not found: {key.replace('_', ' ')}.")

    groups: dict[str, list[dict[str, Any]]] = {}
    skipped_timestamps = 0
    duplicates = 0
    seen: set[tuple[str, dt.datetime]] = set()
    for index, source in enumerate(source_rows):
        timestamp = parse_datetime(source.get(columns["date"]))
        lamp_value = source.get(columns["lamp_id"], "").strip()
        if timestamp is None or not lamp_value:
            skipped_timestamps += 1
            continue
        timestamp = _utc_datetime(timestamp)
        key = (lamp_value, timestamp)
        if key in seen:
            duplicates += 1
        seen.add(key)
        kw = _row_value(source, columns["kw"])
        current = _row_value(source, columns["current"])
        voltage = _row_value(source, columns["voltage"])
        status = _row_value(source, columns["lamp_status"])
        is_on = bool(
            (kw is not None and kw > 0.1)
            or ((current is not None and current > 0.1) and (voltage is not None and voltage > 1))
            or (status is not None and status > 0 and kw is None and current is None)
        )
        groups.setdefault(lamp_value, []).append({
            "timestamp": timestamp,
            "uvis": _row_value(source, columns["uvis"]),
            "uvts_a": _row_value(source, columns["uvtsa"]),
            "uvts_b": _row_value(source, columns["uvtsb"]),
            "age": _row_value(source, columns["age"]),
            "kw": kw,
            "current": current,
            "voltage": voltage,
            "is_on": is_on,
            "full_power": False,
            "source_row": int(source.get("_row_number", index + 2)),
        })

    if not groups:
        raise ValueError("No rows have both a valid timestamp and lamp identifier.")
    lamps = [
        _analyze_lamp(
            lamp_id,
            points,
            configured,
            initial_age,
            rated_power,
            calibration_verified,
            manual_starts.get(lamp_id),
        )
        for lamp_id, points in sorted(groups.items(), key=lambda item: item[0])
    ]
    global_issues = []
    if skipped_timestamps:
        global_issues.append({"severity": "warning", "message": f"{skipped_timestamps} row(s) with missing/invalid timestamps or lamp IDs were skipped."})
    if duplicates:
        global_issues.append({"severity": "warning", "message": f"{duplicates} duplicate lamp/timestamp record(s) were retained; investigate source conflicts."})
    if not columns.get("kw") and not columns.get("current"):
        global_issues.append({"severity": "critical", "message": "No electrical power/current channel was mapped; operating-time reconstruction is limited."})
    digest = hashlib.sha256(content).hexdigest()
    return {
        "schema_version": 1,
        "analysis_engine_version": __version__,
        "analysis_date_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "source": {
            "filename": filename,
            "sha256": digest,
            "row_count": len(source_rows),
            "columns": headers,
            "column_mapping": columns,
            "duplicate_lamp_timestamps": duplicates,
            "skipped_rows": skipped_timestamps,
        },
        "metadata": {
            "batch_id": metadata.get("batch_id") or "Not provided",
            "manufacturer": metadata.get("manufacturer") or "Not provided",
            "lamp_model": metadata.get("lamp_model") or "Not provided",
            "physical_age_known": initial_age is not None,
            "initial_physical_age_hours": initial_age,
            "rated_power_kw": rated_power,
            "calibration_verified": calibration_verified,
            "assessment_start_hours": manual_starts,
        },
        "settings": configured,
        "summary": {
            "lamp_count": len(lamps),
            "overall_screening": _overall_screening(lamps),
            "lifetime_statement": "Burn-in screening and short-test trends do not demonstrate 4,000-hour optical lifetime or MTBF.",
            "reliability": _file_reliability(lamps, configured),
        },
        "global_issues": global_issues,
        "lamps": lamps,
    }


def _parse_assessment_starts(value: Any) -> dict[str, float]:
    if value in (None, "", {}):
        return {}
    if not isinstance(value, dict):
        raise ValueError("assessment_start_hours must map lamp IDs to start hours.")
    parsed: dict[str, float] = {}
    for lamp_id, hours in value.items():
        if hours in (None, ""):
            continue
        number = parse_number(hours)
        if number is None or number < 0:
            raise ValueError(f"Assessment start for lamp {lamp_id!r} must be a nonnegative number of hours.")
        parsed[str(lamp_id)] = number
    return parsed


MTBF_CONFIDENCE_LEVELS = (0.6, 0.9)


def _reliability_estimate(
    window: dict[str, Any] | None,
    stabilization: str,
    full_hours: float,
    settings: dict[str, float],
    initial_age: float | None,
    onset_hours: float | None,
    end_hours: float | None,
    calibration_verified: bool,
) -> dict[str, Any]:
    """Optical life (L80, the internal 'MTBF' surrogate) and zero-failure statistical MTBF bounds."""
    retention = settings["minimum_retention"]
    service = settings["service_lifetime_hours"]
    ln_r = -math.log(retention)
    stabilized = stabilization in {"STABILIZED", "STABLE FROM START"}
    life: dict[str, Any] = {
        "definition": f"Operating hours until UV output falls to {100 * retention:g}% of the stabilized level (L{100 * retention:g}).",
        "basis": None,
        "l80_hours": None,
        "l80_lower95_hours": None,
        "l80_upper95_hours": None,
        "l80_display": "Not estimable",
        "meets_service_lifetime": "UNDETERMINED",
        "retention": [],
        "total_physical_hours_at_l80": None,
        "confidence": "NOT ESTIMABLE",
        "caveats": [],
    }
    if window is not None and stabilization != "INDETERMINATE":
        loss, loss_high, loss_low = -window["rate"], -window["low"], -window["high"]
        life["basis"] = (
            "stable-regime loss rate after stabilization (conditional constant-rate extrapolation)"
            if stabilized else
            "current loss rate of a lamp that is NOT yet stabilized (pessimistic, informative only)"
        )
        l80 = ln_r / loss if loss > 0 else None
        lower = ln_r / loss_high if loss_high > 0 else None
        upper = ln_r / loss_low if loss_low > 0 else None
        life.update({
            "l80_hours": _json_number(l80, 0),
            "l80_lower95_hours": _json_number(lower, 0),
            "l80_upper95_hours": _json_number(upper, 0),
            "loss_rate_percent_per_100h": _json_number(100 * 100 * loss, 3),
            "loss_rate_ci95_percent_per_100h": [_json_number(100 * 100 * loss_low, 3), _json_number(100 * 100 * loss_high, 3)],
        })
        if l80 is None:
            life["l80_display"] = (
                f"≥ {lower:,.0f} h (95% lower bound; no loss resolved, upper bound open)" if lower
                else "No loss resolved; not bounded by this record"
            )
        else:
            span = f"{lower:,.0f}" if lower else "?"
            span += f"–{upper:,.0f} h" if upper else " h – open"
            life["l80_display"] = f"≈{l80:,.0f} h (95% range {span})"
        if lower is not None and lower >= service:
            life["meets_service_lifetime"] = "YES"
        elif upper is not None and upper < service:
            life["meets_service_lifetime"] = "NO"
        life["retention"] = [
            {
                "hours": h,
                "expected_percent": _json_number(100 * min(1.0, math.exp(-loss * h)), 1),
                "lower95_percent": _json_number(100 * min(1.0, math.exp(-max(loss_high, 0.0) * h)), 1),
            }
            for h in (500, 1000, 2000, int(service) if float(service).is_integer() else service)
        ]
        if initial_age is not None and l80 is not None and end_hours is not None:
            life["total_physical_hours_at_l80"] = _json_number(initial_age + end_hours + l80, 0)
        life["confidence"] = "LOW" if stabilized else "INFORMATIVE ONLY"
        life["caveats"] = [
            "Extrapolates a short-window rate far beyond the record; long-term aging is usually slower after burn-in but not demonstrated.",
            "UVIS calibration drift, sleeve fouling and sensor aging are indistinguishable from lamp aging in this signal.",
        ]
        if not calibration_verified:
            life["caveats"].append("UVIS calibration is not verified.")
    else:
        life["caveats"] = ["No resolvable stabilization-window rate is available."]
    bounds = [
        {"confidence": cl, "mtbf_lower_bound_hours": _json_number(full_hours / -math.log(1 - cl), 0)}
        for cl in MTBF_CONFIDENCE_LEVELS
    ]
    return {
        "optical_life": life,
        "statistical_mtbf": {
            "definition": "Mean time between catastrophic lamp failures (exponential model, time-terminated test).",
            "observed_failures": 0,
            "test_hours": round(full_hours, 2),
            "lower_bounds": bounds,
            "note": "Zero failures in a short burn-in demonstrate only a weak lower bound; MTBF must come from field/fleet data.",
        },
    }


def _file_reliability(lamps: list[dict[str, Any]], settings: dict[str, float]) -> dict[str, Any]:
    total = sum(lamp["full_power_hours"] for lamp in lamps)
    lives = [
        lamp["reliability"]["optical_life"] for lamp in lamps
        if lamp["stabilization"]["status"] in {"STABILIZED", "STABLE FROM START"}
    ]
    points = [life["l80_hours"] for life in lives if life["l80_hours"]]
    lowers = [life["l80_lower95_hours"] for life in lives if life["l80_lower95_hours"]]
    return {
        "stabilized_lamps": len(lives),
        "lamps": len(lamps),
        "optical_life_l80_median_hours": _json_number(statistics.median(points), 0) if points else None,
        "optical_life_l80_min_lower95_hours": _json_number(min(lowers), 0) if lowers and len(lowers) == len(lives) else None,
        "statistical_mtbf": {
            "lamp_hours": round(total, 1),
            "observed_failures": 0,
            "lower_bounds": [
                {"confidence": cl, "mtbf_lower_bound_hours": _json_number(total / -math.log(1 - cl), 0)}
                for cl in MTBF_CONFIDENCE_LEVELS
            ],
        },
        "statement": (
            "Optical life (L80) is the internal MTBF surrogate: a conditional extrapolation of the stabilized loss rate. "
            "Statistical MTBF needs failure data; burn-in hours give only a zero-failure lower bound."
        ),
    }


def _overall_screening(lamps: list[dict[str, Any]]) -> str:
    outcomes = [lamp["qa_screening"] for lamp in lamps]
    if any(value == "HOLD / EXTEND TEST" for value in outcomes):
        return "HOLD / EXTEND TEST"
    if any(value == "INSUFFICIENT DATA" for value in outcomes):
        return "INSUFFICIENT DATA"
    if all(value == "PASS" for value in outcomes):
        return "PASS"
    return "CONDITIONAL PASS"


def _validate_settings(settings: dict[str, float]) -> None:
    if any(not math.isfinite(value) for value in settings.values()):
        raise ValueError("Analysis settings must be finite numbers.")
    if settings["nominal_burn_in_hours"] <= 0 or settings["service_lifetime_hours"] <= 0:
        raise ValueError("Burn-in and service-lifetime durations must be positive.")
    if not 0 < settings["minimum_retention"] < 1:
        raise ValueError("Minimum retention must be between 0 and 1.")
    if settings["sensor_min_ma"] >= settings["sensor_max_ma"]:
        raise ValueError("Sensor minimum must be lower than its maximum.")
    if not settings["sensor_min_ma"] <= settings["sensor_warning_ma"] <= settings["sensor_max_ma"]:
        raise ValueError("Sensor warning threshold must be within its configured range.")
    if settings["maximum_integrated_gap_minutes"] <= 0:
        raise ValueError("Maximum integrated logging gap must be positive.")
    if settings["full_power_tolerance"] < 0 or settings["stabilization_window_hours"] < 6:
        raise ValueError("Power tolerance must be nonnegative and the stabilization window must be at least 6 h.")
    if settings["stabilization_confirmation_hours"] < 0:
        raise ValueError("Stabilization confirmation period cannot be negative.")
    if settings["stabilization_max_loss_rate_percent_per_100h"] <= 0 or settings["stabilization_max_residual_transient_percent"] <= 0:
        raise ValueError("Stabilization rate and residual-transient limits must be positive.")
