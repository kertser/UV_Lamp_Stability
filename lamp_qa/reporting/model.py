"""Engineering report content model shared by the DOCX, PDF and HTML renderers.

The analysis result is turned into a flat list of simple blocks (headings, paragraphs, tables, figures, ...),
so that every export format carries identical content and wording.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from .branding import QA_TONE, REPORT_SUBTITLE, REPORT_TITLE, SEVERITY_TONE, STATUS_TONE
from .charts import Chart

SETTLED = {"STABILIZED", "STABLE FROM START"}
STATUS_TEXT = {
    "STABLE FROM START": "Optical output was steady from the start of the record.",
    "STABILIZED": "The burn-in transient has decayed and the loss rate is demonstrably within the stabilization limit.",
    "STABILIZING": "Optical output is converging, but the stabilization criteria are not yet met.",
    "NOT STABILIZED": "Optical output is still changing faster than the stabilization criterion.",
    "INDETERMINATE": "The data cannot resolve whether the lamp is stabilized.",
}
QA_TEXT = {
    "PASS": "All lamps met the burn-in stabilization criterion and the supporting data requirements.",
    "CONDITIONAL PASS": "All lamps met the burn-in stabilization criterion, subject to the conditions and limitations listed in this report.",
    "HOLD / EXTEND TEST": "At least one lamp has not met the burn-in stabilization criterion or a data requirement. "
                          "Continue the burn-in or investigate before release.",
    "INSUFFICIENT DATA": "The record does not contain enough valid data to reach a screening decision.",
}
SETTING_LABELS = {
    "nominal_burn_in_hours": ("Nominal burn-in duration", "h"),
    "service_lifetime_hours": ("Service lifetime target", "h"),
    "minimum_retention": ("Minimum UV retention at service life", ""),
    "sensor_zero_ma": ("UVIS zero offset", "mA"),
    "sensor_min_ma": ("UVIS valid range – minimum", "mA"),
    "sensor_max_ma": ("UVIS valid range – maximum", "mA"),
    "sensor_warning_ma": ("UVIS high-signal warning level", "mA"),
    "full_power_tolerance": ("Full-power tolerance", ""),
    "maximum_integrated_gap_minutes": ("Maximum integrated logging gap", "min"),
    "stabilization_window_hours": ("Stabilization assessment window", "h"),
    "stabilization_confirmation_hours": ("Stabilization confirmation period", "h"),
    "stabilization_max_loss_rate_percent_per_100h": ("Maximum stabilized loss rate", "%/100 h"),
    "stabilization_max_residual_transient_percent": ("Maximum residual burn-in transient", "%"),
}
COLUMN_ROLES = {
    "date": "Timestamp", "lamp_id": "Lamp identifier", "age": "Lamp age counter", "power_setpoint": "Power set-point",
    "uvis": "UVIS (lamp UV intensity sensor)", "uvtsa": "UVTS-A (transmittance sensor A)",
    "uvtsb": "UVTS-B (transmittance sensor B)", "kw": "Lamp power", "current": "Lamp current", "voltage": "Lamp voltage",
    "lamp_status": "Lamp status", "housing_temperature": "Lamp housing temperature",
}
METHOD_NOTES = (
    "Lamp age is reconstructed from timestamp intervals and individual electrical activity; the recorded age counter is supplementary.",
    "Full-power hours use a provisional dominant measured-power regime where the rated power was not supplied.",
    "UVIS is a local relative optical measurement, not a direct measurement of total lamp UV output. Relative UVIS uses the "
    "configured zero offset and only in-range measurements; calibration and optical-path changes may confound trends.",
    "Stabilization is judged on the UVIS loss rate of the current stable regime: the record is segmented at statistically "
    "significant slope changes, and the regime after the last significant change is assessed (at least the configured window, "
    "ending at the latest data). The operator may override the window start; overrides are recorded.",
    "A lamp is STABILIZED when that rate is within the configured limit, the regime is resolvable, the latest window does not "
    "contradict it, no identifiable burn-in transient remains, and compliance has lasted for the window plus the confirmation time.",
    "Optical life L80 (the internal MTBF surrogate) extrapolates the stabilized loss rate at a constant rate; it is conditional "
    "and of LOW confidence. Statistical MTBF for catastrophic failure uses the zero-failure exponential bound T/−ln(1−CL) "
    "and is only a weak lower bound.",
    "Burn-in screening does not demonstrate 4,000-hour optical lifetime or MTBF; long-term monitoring is required for that.",
)


# ---------------------------------------------------------------- blocks
@dataclass
class Cell:
    text: str
    tone: str | None = None
    bold: bool = False


@dataclass
class Heading:
    text: str
    level: int = 1
    page_break: bool = False


@dataclass
class Para:
    text: str
    style: str = "body"  # body | small | note
    lead: str | None = None


@dataclass
class Bullets:
    items: list[str]
    style: str = "body"


@dataclass
class Table:
    header: list[str]
    rows: list[list[Cell]]
    widths: list[float] | None = None
    caption: str | None = None


@dataclass
class KeyValues:
    rows: list[tuple[str, Cell]]
    columns: int = 1


@dataclass
class Figure:
    chart: Chart
    caption: str


@dataclass
class Callout:
    title: str
    text: str
    tone: str = "info"


@dataclass
class Metric:
    label: str
    value: str
    note: str = ""
    tone: str | None = None


@dataclass
class Metrics:
    items: list[Metric]


@dataclass
class Cover:
    title: str
    subtitle: str
    result: str
    result_tone: str
    result_text: str
    info: list[tuple[str, str]]
    statement: str


@dataclass
class Report:
    title: str
    source_name: str
    generated: str
    cover: Cover
    blocks: list[Any] = field(default_factory=list)


# ---------------------------------------------------------------- formatting
MINUS = "−"
DASH = "—"


def _f(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def num(value: Any, digits: int = 2, fallback: str = DASH) -> str:
    v = _f(value)
    return fallback if v is None else f"{v:,.{digits}f}"


def signed(value: Any, digits: int = 2) -> str:
    v = _f(value)
    if v is None:
        return DASH
    sign = "+" if v > 0 else MINUS if v < 0 else ""
    return f"{sign}{abs(v):,.{digits}f}"


def hours(value: Any, digits: int = 0) -> str:
    v = _f(value)
    return DASH if v is None else f"{v:,.{digits}f} h"


def pct(value: Any, digits: int = 1) -> str:
    v = _f(value)
    return DASH if v is None else f"{v:,.{digits}f}%"


def text(value: Any, fallback: str = "Not provided") -> str:
    if value is None or value == "" or value == {}:
        return fallback
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def timestamp(value: Any, fallback: str = "unknown") -> str:
    """ISO-8601 UTC timestamp → 'YYYY-MM-DD HH:MM UTC'."""
    from datetime import datetime, timezone

    try:
        moment = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return text(value, fallback)
    if moment.tzinfo is not None:
        moment = moment.astimezone(timezone.utc)
    return moment.strftime("%Y-%m-%d %H:%M UTC")


def _neg(value: Any) -> float | None:
    v = _f(value)
    return None if v is None else -v


def _loss(lamp: dict[str, Any]) -> float | None:
    return _neg((lamp.get("stabilization") or {}).get("current_rate_percent_per_100h"))


def _loss_ci(stab: dict[str, Any]) -> str:
    ci = stab.get("current_rate_ci95_percent_per_100h")
    if not ci or len(ci) != 2:
        return ""
    return f"95% CI {signed(_neg(ci[1]))} to {signed(_neg(ci[0]))}"


def _quality_tone(value: str) -> str:
    if value == "POOR":
        return "bad"
    if "WARNING" in value:
        return "warn"
    return "good"


def _uvis_tone(value: str) -> str:
    if value == "RELIABLE":
        return "good"
    if value in {"UNRELIABLE", "SUSPECTED SENSOR ISSUE"}:
        return "bad"
    return "warn"


def _meets_tone(value: str) -> str:
    return {"YES": "good", "NO": "bad"}.get(value, "warn")


def _lamp_name(lamp: dict[str, Any]) -> str:
    return f"Lamp {lamp.get('lamp_id')}"


# ---------------------------------------------------------------- content
def lamp_conclusion(lamp: dict[str, Any]) -> str:
    stab = lamp.get("stabilization") or {}
    status = stab.get("status", "INDETERMINATE")
    crit = stab.get("criteria") or {}
    limit = num(crit.get("max_loss_rate_percent_per_100h"), 1)
    loss = _loss(lamp)
    life = ((lamp.get("reliability") or {}).get("optical_life") or {})
    if status in SETTLED:
        onset = stab.get("estimated_onset_hours")
        parts = ["Stabilized" + (f" from ≈{hours(onset)}" if onset is not None else "") + "."]
        if loss is not None:
            parts.append(f"Current loss {num(loss)} %/100 h is within the ±{limit} %/100 h criterion.")
        if life.get("l80_display") and life.get("l80_display") != "Not estimable":
            parts.append(f"Indicative optical life L80 {life['l80_display']}.")
        return " ".join(parts)
    if status == "INDETERMINATE":
        reasons = stab.get("reasons") or []
        return "Stabilization cannot be resolved from the data." + (f" {reasons[0]}" if reasons else "")
    parts = []
    if loss is not None:
        ratio = stab.get("rate_vs_lifetime_limit")
        verb = "Converging; current loss" if status == "STABILIZING" else "Still degrading; current loss"
        parts.append(f"{verb} {num(loss)} %/100 h vs. the ±{limit} %/100 h criterion"
                     + (f" ({num(ratio, 1)}× the lifetime-compatible rate)." if _f(ratio) and _f(ratio) > 0 else "."))
    else:
        parts.append(f"{status.capitalize()}.")
    if stab.get("additional_test_hours") is not None:
        parts.append(f"Projected to meet the criterion after ≈{hours(stab['additional_test_hours'])} of additional burn-in "
                     f"(≈{hours(stab.get('projected_stabilization_hours'))} total).")
    elif stab.get("projected_stabilization_hours") is None:
        parts.append("Stabilization cannot be projected from the current trend.")
    return " ".join(parts)


def _cover(analysis: dict[str, Any]) -> Cover:
    source = analysis.get("source") or {}
    meta = analysis.get("metadata") or {}
    summary = analysis.get("summary") or {}
    lamps = analysis.get("lamps") or []
    starts = sorted(str(l.get("recorded_start")) for l in lamps if l.get("recorded_start"))
    ends = sorted(str(l.get("recorded_end")) for l in lamps if l.get("recorded_end"))
    period = f"{starts[0][:16]} → {ends[-1][:16]}" if starts and ends else DASH
    result = summary.get("overall_screening", "INSUFFICIENT DATA")
    info = [
        ("Source file", text(source.get("filename"))),
        ("Batch / manufacturer", f"{text(meta.get('batch_id'))} / {text(meta.get('manufacturer'))}"),
        ("Lamp model", text(meta.get("lamp_model"))),
        ("Lamps analysed", f"{summary.get('lamp_count', len(lamps))} ({', '.join(_lamp_name(l) for l in lamps) or DASH})"),
        ("Recorded period", period),
        ("Records", f"{int(source.get('row_count') or 0):,}"),
        ("Analysis date", timestamp(analysis.get("analysis_date_utc"))),
        ("Analysis engine", text(analysis.get("analysis_engine_version"), "unknown")),
        ("Source SHA-256", text(source.get("sha256"), "not recorded")),
    ]
    return Cover(
        title=REPORT_TITLE,
        subtitle=REPORT_SUBTITLE,
        result=result,
        result_tone=QA_TONE.get(result, "muted"),
        result_text=QA_TEXT.get(result, ""),
        info=info,
        statement=summary.get("lifetime_statement")
        or "Burn-in screening and short-test trends do not demonstrate 4,000-hour optical lifetime or MTBF.",
    )


def _executive_summary(analysis: dict[str, Any]) -> list[Any]:
    summary = analysis.get("summary") or {}
    settings = analysis.get("settings") or {}
    lamps = analysis.get("lamps") or []
    service = _f(settings.get("service_lifetime_hours")) or 4000.0
    result = summary.get("overall_screening", "INSUFFICIENT DATA")
    rel = summary.get("reliability") or {}
    stabilized = sum(1 for l in lamps if (l.get("stabilization") or {}).get("status") in SETTLED)
    n = len(lamps)
    longest = max((_f(l.get("full_power_hours")) or 0.0 for l in lamps), default=0.0)
    median_l80 = _f(rel.get("optical_life_l80_median_hours"))
    worst_l80 = _f(rel.get("optical_life_l80_min_lower95_hours"))
    mtbf = rel.get("statistical_mtbf") or {}
    bounds = mtbf.get("lower_bounds") or []
    blocks: list[Any] = [
        Heading("1. Executive summary", 1, page_break=True),
        Callout(f"Overall screening result: {result}", QA_TEXT.get(result, ""), QA_TONE.get(result, "muted")),
        Metrics([
            Metric("Lamps analysed", str(n), f"{int((analysis.get('source') or {}).get('row_count') or 0):,} records"),
            Metric("Stabilized", f"{stabilized} / {n}", "burn-in criterion met",
                   "good" if n and stabilized == n else "bad" if stabilized == 0 else "warn"),
            Metric("Full-power test time", hours(longest), "longest lamp record"),
            Metric("Median optical life L80", f"≈{hours(median_l80)}" if median_l80 else "Not estimable",
                   f"lowest 95% bound {hours(worst_l80)}" if worst_l80 else "stabilized lamps only",
                   None if median_l80 is None else "good" if median_l80 >= service else "warn"),
            Metric("Statistical MTBF", f"≥ {hours(bounds[0].get('mtbf_lower_bound_hours'))}" if bounds else DASH,
                   f"{100 * (_f(bounds[0].get('confidence')) or 0):.0f}% confidence, {mtbf.get('observed_failures', 0)} failures"
                   if bounds else "no data"),
        ]),
        Heading("Lamp results at a glance", 2),
        Table(
            ["Lamp", "QA screening", "Stabilization", "Loss rate now (%/100 h)", "Optical life L80",
             f"{service:,.0f} h life", "Electrical"],
            [[
                Cell(_lamp_name(l), bold=True),
                Cell(l.get("qa_screening", DASH), QA_TONE.get(l.get("qa_screening"), "muted")),
                Cell((l.get("stabilization") or {}).get("status", "INDETERMINATE"),
                     STATUS_TONE.get((l.get("stabilization") or {}).get("status"), "muted")),
                Cell(signed(_loss(l))),
                Cell(((l.get("reliability") or {}).get("optical_life") or {}).get("l80_display", "Not estimable")),
                Cell(((l.get("reliability") or {}).get("optical_life") or {}).get("meets_service_lifetime", "UNDETERMINED"),
                     _meets_tone(((l.get("reliability") or {}).get("optical_life") or {}).get("meets_service_lifetime", ""))),
                Cell((l.get("electrical") or {}).get("stability", DASH),
                     "good" if (l.get("electrical") or {}).get("stability") == "STABLE" else "warn"),
            ] for l in lamps],
            [0.7, 1.15, 1.3, 0.85, 1.21, 1.3, 1.3],
        ),
        Heading("Conclusions per lamp", 2),
        Table(["Lamp", "Conclusion"], [[Cell(_lamp_name(l), bold=True), Cell(lamp_conclusion(l))] for l in lamps], [0.7, 6.0]),
        Para(summary.get("lifetime_statement", ""), "note"),
    ]
    if rel.get("statement"):
        blocks.append(Para(rel["statement"], "note"))
    return blocks


def _configuration(analysis: dict[str, Any]) -> list[Any]:
    source = analysis.get("source") or {}
    meta = analysis.get("metadata") or {}
    settings = analysis.get("settings") or {}
    lamps = analysis.get("lamps") or []
    crit = ((lamps[0].get("stabilization") or {}).get("criteria") or {}) if lamps else {}
    retention = _f(settings.get("minimum_retention")) or 0.8
    blocks: list[Any] = [
        Heading("2. Test configuration and data integrity", 1, page_break=True),
        Heading("Test and source information", 2),
        KeyValues([
            ("Source file", Cell(text(source.get("filename")))),
            ("Records / columns", Cell(f"{int(source.get('row_count') or 0):,} / {len(source.get('columns') or [])}")),
            ("Batch ID", Cell(text(meta.get("batch_id")))),
            ("Manufacturer", Cell(text(meta.get("manufacturer")))),
            ("Lamp model", Cell(text(meta.get("lamp_model")))),
            ("Rated power", Cell(f"{num(meta.get('rated_power_kw'))} kW" if meta.get("rated_power_kw") else "Not provided (inferred)")),
            ("Physical age known", Cell(text(meta.get("physical_age_known"), "No"),
                                        "good" if meta.get("physical_age_known") else "warn")),
            ("Initial physical age", Cell(hours(meta.get("initial_physical_age_hours")) if meta.get("initial_physical_age_hours") is not None else "Unknown")),
            ("UVIS calibration verified", Cell(text(meta.get("calibration_verified"), "No"),
                                               "good" if meta.get("calibration_verified") else "warn")),
            ("Skipped / duplicate rows", Cell(f"{source.get('skipped_rows', 0)} / {source.get('duplicate_lamp_timestamps', 0)}")),
        ], columns=2),
        Heading("Acceptance criteria and assumptions", 2),
        KeyValues([
            ("Nominal burn-in", Cell(hours(settings.get("nominal_burn_in_hours")))),
            ("Lifetime target", Cell(f"≥{retention * 100:.0f}% UV at {hours(settings.get('service_lifetime_hours'))}")),
            ("Stabilization window", Cell(hours(settings.get("stabilization_window_hours")))),
            ("Confirmation period", Cell(hours(settings.get("stabilization_confirmation_hours")))),
            ("Max. stabilized loss rate", Cell(f"±{num(settings.get('stabilization_max_loss_rate_percent_per_100h'), 1)} %/100 h")),
            ("Lifetime-compatible rate", Cell(f"{num(crit.get('lifetime_rate_percent_per_100h'), 3)} %/100 h")),
            ("Max. residual transient", Cell(pct(settings.get("stabilization_max_residual_transient_percent")))),
            ("UVIS zero / valid range", Cell(f"{num(settings.get('sensor_zero_ma'), 1)} mA / "
                                             f"{num(settings.get('sensor_min_ma'), 1)}–{num(settings.get('sensor_max_ma'), 1)} mA")),
            ("Full-power tolerance", Cell(f"±{num((_f(settings.get('full_power_tolerance')) or 0) * 100, 1)}%")),
            ("Max. integrated gap", Cell(f"{num(settings.get('maximum_integrated_gap_minutes'), 0)} min")),
        ], columns=2),
    ]
    manual = meta.get("assessment_start_hours") or {}
    if isinstance(manual, dict) and manual:
        blocks.append(Para("; ".join(f"Lamp {k} from {hours(v)}" for k, v in manual.items()), "note",
                           lead="Operator-selected assessment windows: "))
    blocks += [
        Heading("Recorded data per lamp", 2),
        Table(
            ["Lamp", "Recorded interval", "Records", "Operating", "Full power", "UVIS valid / excluded", "Counter resets",
             "Data quality"],
            [[
                Cell(_lamp_name(l), bold=True),
                Cell(f"{str(l.get('recorded_start', ''))[:16]} → {str(l.get('recorded_end', ''))[:16]}"),
                Cell(f"{int(l.get('rows') or 0):,}"),
                Cell(hours(l.get("reconstructed_operating_hours"), 1)),
                Cell(hours(l.get("full_power_hours"), 1)),
                Cell(f"{int((l.get('optical') or {}).get('uvis_valid_readings') or 0):,} / "
                     f"{int((l.get('optical') or {}).get('uvis_excluded_out_of_range') or 0):,}"),
                Cell(str(l.get("age_counter_resets", 0))),
                Cell(text((l.get("assessment") or {}).get("data_quality"), DASH),
                     _quality_tone(str((l.get("assessment") or {}).get("data_quality", "")))),
            ] for l in lamps],
            [0.65, 1.35, 0.7, 0.85, 0.75, 0.85, 0.7, 1.2],
        ),
    ]
    issues = analysis.get("global_issues") or []
    if issues:
        blocks.append(Heading("File-level observations", 2))
        blocks.append(_issue_table(issues))
    return blocks


def _issue_table(issues: list[dict[str, Any]]) -> Table:
    return Table(
        ["Severity", "Observation"],
        [[Cell(str(i.get("severity", "info")).upper(), SEVERITY_TONE.get(i.get("severity"), "muted")),
          Cell(text(i.get("message"), ""))] for i in issues],
        [0.9, 5.8],
    )


def _comparison(analysis: dict[str, Any], charts: dict[str, Chart | None]) -> list[Any]:
    lamps = analysis.get("lamps") or []
    if len(lamps) < 2:
        return []
    blocks: list[Any] = [Heading("3. Batch comparison", 1, page_break=True)]
    if charts.get("comparison"):
        blocks.append(Figure(charts["comparison"], "Relative UVIS (left) and local loss rate (right) of all lamps in the file. "
                                                   "Green band = stabilization zone."))
    blocks.append(Table(
        ["Lamp", "Stabilization", "Loss now (%/100 h)", "× lifetime rate", "UVIS change over record", "Full-power time",
         "Burn-in behaviour", "QA screening"],
        [[
            Cell(_lamp_name(l), bold=True),
            Cell((l.get("stabilization") or {}).get("status", "INDETERMINATE"),
                 STATUS_TONE.get((l.get("stabilization") or {}).get("status"), "muted")),
            Cell(signed(_loss(l))),
            Cell(f"{num((l.get('stabilization') or {}).get('rate_vs_lifetime_limit'), 1)}×"
                 if (l.get("stabilization") or {}).get("rate_vs_lifetime_limit") is not None else DASH),
            Cell(f"{signed((l.get('optical') or {}).get('recorded_interval_uv_change_percent'), 1)}%"),
            Cell(hours(l.get("full_power_hours"))),
            Cell(text((l.get("optical") or {}).get("burn_in_behavior"), DASH)),
            Cell(l.get("qa_screening", DASH), QA_TONE.get(l.get("qa_screening"), "muted")),
        ] for l in lamps],
        [0.65, 1.27, 0.8, 0.75, 0.85, 0.9, 1.3, 1.15],
    ))
    return blocks


def _retention_cell(retention: list[dict[str, Any]], target: float) -> Cell:
    for r in retention:
        if _f(r.get("hours")) == target:
            expected, lower = _f(r.get("expected_percent")), _f(r.get("lower95_percent"))
            tone = None if expected is None else "good" if expected >= 80 else "bad"
            return Cell(f"{pct(expected)} (≥{pct(lower)})", tone)
    return Cell(DASH)


def _reliability(analysis: dict[str, Any], charts: dict[str, Chart | None], number: int) -> list[Any]:
    summary = analysis.get("summary") or {}
    settings = analysis.get("settings") or {}
    lamps = analysis.get("lamps") or []
    service = _f(settings.get("service_lifetime_hours")) or 4000.0
    rel = summary.get("reliability") or {}
    lives = [((l.get("reliability") or {}).get("optical_life") or {}) for l in lamps]
    definition = next((life.get("definition") for life in lives if life.get("definition")), "")
    blocks: list[Any] = [Heading(f"{number}. Optical life and reliability", 1, page_break=True)]
    if definition:
        blocks.append(Para(f"{definition} Optical life L80 is used as the internal MTBF surrogate; it is a conditional "
                           "constant-rate extrapolation of the stabilized loss rate and carries LOW confidence.", lead="Definition. "))
    if charts.get("retention"):
        blocks.append(Figure(charts["retention"], "Expected UV output vs. operating hours from the stabilized level "
                                                  "(solid) with the 95% worst case (dashed). Red line = L80 threshold."))
    marks = (500.0, 1000.0, 2000.0, service)
    blocks.append(Table(
        ["Lamp", "Optical life L80 (95% range) · confidence", *[f"{m:,.0f} h" for m in marks], f"Meets {service:,.0f} h"],
        [[
            Cell(_lamp_name(l), bold=True),
            Cell(f"{life.get('l80_display', 'Not estimable')} · {text(life.get('confidence'), DASH)}"),
            *[_retention_cell(life.get("retention") or [], m) for m in marks],
            Cell(text(life.get("meets_service_lifetime"), "UNDETERMINED"), _meets_tone(str(life.get("meets_service_lifetime")))),
        ] for l, life in zip(lamps, lives)],
        [0.6, 1.75, 0.8, 0.8, 0.8, 0.8, 1.15],
        caption="Retention cells: expected UV output (95% worst case) after the stated operating hours.",
    ))
    mtbf = rel.get("statistical_mtbf") or {}
    if mtbf:
        rows = [
            ("Accumulated lamp-hours", Cell(hours(mtbf.get("lamp_hours")))),
            ("Observed catastrophic failures", Cell(str(mtbf.get("observed_failures", 0)))),
        ]
        for b in mtbf.get("lower_bounds") or []:
            rows.append((f"MTBF lower bound ({100 * (_f(b.get('confidence')) or 0):.0f}% confidence)",
                         Cell(f"≥ {hours(b.get('mtbf_lower_bound_hours'))}", bold=True)))
        blocks += [Heading("Statistical MTBF (catastrophic failures)", 2), KeyValues(rows, columns=2),
                   Para("Zero failures in a short burn-in demonstrate only a weak lower bound; MTBF must come from field or "
                        "fleet data.", "note")]
    return blocks


def _lamp_section(analysis: dict[str, Any], lamp: dict[str, Any], charts: dict[str, Chart | None], number: int) -> list[Any]:
    settings = analysis.get("settings") or {}
    stab = lamp.get("stabilization") or {}
    crit = stab.get("criteria") or {}
    optical = lamp.get("optical") or {}
    electrical = lamp.get("electrical") or {}
    status = stab.get("status", "INDETERMINATE")
    model = stab.get("model") or {}
    window = stab.get("assessment_window") or {}
    loss = _loss(lamp)
    limit = _f(crit.get("max_loss_rate_percent_per_100h")) or 2.0
    rel = lamp.get("reliability") or {}
    life = rel.get("optical_life") or {}
    service = _f(settings.get("service_lifetime_hours")) or 4000.0
    name = _lamp_name(lamp)
    ratio = _f(stab.get("rate_vs_lifetime_limit"))

    blocks: list[Any] = [
        Heading(f"{number}. {name} — detailed results", 1, page_break=True),
        Callout(f"{status} · {text(optical.get('burn_in_behavior'), '')}".rstrip(" ·"),
                f"{STATUS_TEXT.get(status, '')} QA screening: {lamp.get('qa_screening', DASH)}.",
                STATUS_TONE.get(status, "muted")),
        Metrics([
            Metric("Loss rate now", f"{signed(loss)} %/100 h", _loss_ci(stab),
                   None if loss is None else "good" if abs(loss) <= limit else "bad"),
            Metric("vs. lifetime rate", f"{num(ratio, 1)}×" if ratio is not None else DASH,
                   f"limit {num(crit.get('lifetime_rate_percent_per_100h'), 2)} %/100 h",
                   None if ratio is None else "good" if ratio <= 1 else "warn" if ratio <= 2 else "bad"),
            Metric("UVIS change over record", f"{signed(optical.get('recorded_interval_uv_change_percent'), 1)}%",
                   "first hour → last hour"),
            Metric("Full-power time", hours(lamp.get("full_power_hours")), f"{hours(lamp.get('reconstructed_operating_hours'))} operating"),
            Metric("Optical life L80", f"≈{hours(life.get('l80_hours'))}" if life.get("l80_hours") else
                   f"≥{hours(life.get('l80_lower95_hours'))}" if life.get("l80_lower95_hours") else "Not estimable",
                   f"{service:,.0f} h life: {life.get('meets_service_lifetime', 'UNDETERMINED')}",
                   _meets_tone(str(life.get("meets_service_lifetime"))) if life.get("l80_hours") else None),
        ]),
        Heading("Optical output and stabilization", 2),
    ]
    if charts.get("optical"):
        blocks.append(Figure(charts["optical"],
                             f"Hourly median of corrected UVIS (I − {num(settings.get('sensor_zero_ma'), 0)} mA), normalized to the "
                             "first hour; band = 10–90% of readings within each hour. Green shading = assessment window; "
                             "dashed = fitted trend model; dotted = conditional extrapolation."))
    ci_text = _loss_ci(stab)
    latest = _neg(stab.get("latest_window_rate_percent_per_100h"))
    proj = stab.get("projected_stabilization_hours")
    blocks.append(KeyValues([
        ("Verdict", Cell(status, STATUS_TONE.get(status, "muted"), bold=True)),
        ("Assessment window", Cell(f"{hours(window.get('start_hours'))} → {hours(window.get('end_hours'))} "
                                   f"({hours(window.get('hours'))}, {window.get('source', 'automatic')})"
                                   if window.get("start_hours") is not None else "No resolvable window")),
        ("Loss rate (assessment window)", Cell(f"{signed(loss)} %/100 h" + (f" ({ci_text})" if ci_text else ""), bold=True)),
        (f"Loss rate (latest {num(crit.get('window_hours'), 0)} h)", Cell(f"{signed(latest)} %/100 h")),
        ("Stabilization criterion", Cell(f"±{num(limit, 1)} %/100 h")),
        ("Lifetime-compatible rate", Cell(f"{num(crit.get('lifetime_rate_percent_per_100h'), 3)} %/100 h")),
        ("Further 20% loss at current rate", Cell(f"≈{hours(stab.get('hours_to_further_20pct_loss_at_current_rate'))}"
                                                  if stab.get("hours_to_further_20pct_loss_at_current_rate") else DASH)),
        ("Compliance onset / duration", Cell(f"{hours(stab.get('estimated_onset_hours'))} / {hours(stab.get('compliant_hours'))}")),
        ("Projected stabilization", Cell(hours(proj) if proj is not None and status not in SETTLED else
                                         "reached" if status in SETTLED else "not projectable")),
        ("Additional test time", Cell(f"≈{hours(stab.get('additional_test_hours'))}" if stab.get("additional_test_hours") is not None
                                      else "none" if status in SETTLED else DASH)),
        ("Trend model", Cell(text(model.get("label"), DASH))),
        ("Model consistency", Cell(DASH if not model else "consistent with latest window"
                                   if model.get("consistent_with_recent_window") else "NOT consistent with latest window")),
        ("Transient time constant τ", Cell(hours(model.get("tau_hours"), 1) + ("" if model.get("tau_identifiable", True) else " (weak)")
                                           if model.get("tau_hours") is not None else DASH)),
        ("Persistent aging component", Cell(f"{signed(_neg(model.get('aging_rate_percent_per_100h')))} %/100 h")),
        ("Residual transient / fit RMSE", Cell(f"{pct(model.get('remaining_transient_percent'))} / {pct(model.get('rmse_percent'), 2)}")),
        (f"Nominal {num(settings.get('nominal_burn_in_hours'), 0)} h burn-in", Cell(text(stab.get("nominal_100h_assessment"), DASH))),
    ], columns=2))
    if stab.get("reasons"):
        blocks += [Para("", lead="Basis of the verdict"), Bullets(list(stab["reasons"]))]
    if charts.get("rate"):
        blocks.append(Figure(charts["rate"],
                             f"Local UVIS loss rate over a {num(crit.get('window_hours'), 0)} h rolling window (positive = loss) "
                             f"with 95% interval. Green zone = ±{num(limit, 1)} %/100 h criterion; purple = lifetime-compatible rate."))

    blocks.append(Heading("Electrical operation", 2))
    if charts.get("electrical"):
        blocks.append(Figure(charts["electrical"], "Hourly medians while the lamp is on. Optical changes at constant power indicate "
                                                   "lamp/optics behaviour; power changes confound UVIS."))
    blocks.append(KeyValues([
        ("Electrical stability", Cell(text(electrical.get("stability"), DASH),
                                      "good" if electrical.get("stability") == "STABLE" else "warn", bold=True)),
        ("Median power", Cell(f"{num(electrical.get('power_kw_median'), 2)} kW (MAD {num(electrical.get('power_kw_mad'), 3)})")),
        ("Robust power variability", Cell(f"±{num(electrical.get('robust_power_variability_percent'), 2)}%")),
        ("Full-power fraction", Cell(pct((_f(electrical.get("full_power_fraction")) or 0) * 100))),
        ("Median current", Cell(f"{num(electrical.get('current_a_median'), 2)} A")),
        ("Median voltage", Cell(f"{num(electrical.get('voltage_v_median'), 1)} V")),
        ("Nominal power", Cell(f"{num(lamp.get('inferred_nominal_power_kw'), 2)} kW")),
        ("Nominal power source", Cell(text(lamp.get("nominal_power_source"), DASH))),
    ], columns=2))

    blocks += [
        Heading("Optical measurement (UVIS)", 2),
        KeyValues([
            ("UVIS reliability", Cell(text(optical.get("uvis_status"), DASH), _uvis_tone(str(optical.get("uvis_status"))), bold=True)),
            ("Burn-in behaviour", Cell(text(optical.get("burn_in_behavior"), DASH))),
            ("Median raw UVIS", Cell(f"{num(optical.get('uvis_raw_ma_median'), 2)} mA")),
            ("Median corrected signal", Cell(f"{num(optical.get('uvis_corrected_signal_median_ma'), 2)} mA")),
            ("Logging resolution", Cell(f"{num(optical.get('uvis_resolution_ma'), 2)} mA")),
            ("Dither (SD)", Cell(f"{num(optical.get('dither_sd_ma'), 3)} mA")),
            ("Valid / excluded readings", Cell(f"{int(optical.get('uvis_valid_readings') or 0):,} / "
                                               f"{int(optical.get('uvis_excluded_out_of_range') or 0):,}")),
            ("UVTS channel", Cell(text(optical.get("uvts_channel"), "unassigned"))),
        ], columns=2),
    ]

    if life:
        rows = [
            (f"Optical life L{round((_f(settings.get('minimum_retention')) or 0.8) * 100)}",
             Cell(text(life.get("l80_display"), "Not estimable"), bold=True)),
            (f"Meets {service:,.0f} h service life", Cell(text(life.get("meets_service_lifetime"), "UNDETERMINED"),
                                                          _meets_tone(str(life.get("meets_service_lifetime"))))),
            ("Confidence", Cell(text(life.get("confidence"), DASH))),
            ("Basis", Cell(text(life.get("basis"), DASH))),
        ]
        if life.get("total_physical_hours_at_l80"):
            rows.append(("Total physical hours at L80", Cell(f"≈{hours(life['total_physical_hours_at_l80'])}")))
        mtbf = rel.get("statistical_mtbf") or {}
        if mtbf.get("lower_bounds"):
            rows.append(("Statistical MTBF", Cell("; ".join(
                f"≥ {hours(b.get('mtbf_lower_bound_hours'))} ({100 * (_f(b.get('confidence')) or 0):.0f}%)"
                for b in mtbf["lower_bounds"]) + f" — {mtbf.get('observed_failures', 0)} failures in {hours(mtbf.get('test_hours'))}")))
        blocks += [Heading("Optical life and MTBF", 2), KeyValues(rows, columns=1)]
        if life.get("retention"):
            blocks.append(Table(
                ["After (h of operation)", "Expected UV output", "95% worst case"],
                [[Cell(hours(r.get("hours"))), Cell(pct(r.get("expected_percent")),
                                                     "good" if (_f(r.get("expected_percent")) or 0) >= 80 else "bad"),
                  Cell(pct(r.get("lower95_percent")))] for r in life["retention"]],
                [2.0, 2.0, 2.0],
            ))
        if life.get("caveats"):
            blocks += [Para("", lead="Caveats"), Bullets(list(life["caveats"]), "small")]

    issues = lamp.get("issues") or []
    recommendations = lamp.get("recommendations") or []
    if issues or recommendations:
        blocks.append(Heading("Observations and actions", 2))
        if issues:
            blocks.append(_issue_table(issues))
        if recommendations:
            blocks += [Para("", lead="Recommended actions"), Bullets(list(recommendations))]
    return blocks


def _conclusions(analysis: dict[str, Any], number: int) -> list[Any]:
    summary = analysis.get("summary") or {}
    lamps = analysis.get("lamps") or []
    result = summary.get("overall_screening", "INSUFFICIENT DATA")
    actions: dict[str, list[str]] = {}
    for lamp in lamps:
        for item in lamp.get("recommendations") or []:
            actions.setdefault(item, []).append(str(lamp.get("lamp_id")))
    items = []
    for item, ids in actions.items():
        prefix = "All lamps" if len(ids) == len(lamps) and len(lamps) > 1 else ("Lamps " if len(ids) > 1 else "Lamp ") + ", ".join(ids)
        items.append(f"{prefix}: {item}")
    blocks: list[Any] = [
        Heading(f"{number}. Conclusions and recommendations", 1, page_break=True),
        Callout(f"Screening result: {result}", QA_TEXT.get(result, ""), QA_TONE.get(result, "muted")),
        Bullets([f"{_lamp_name(l)} — {(l.get('stabilization') or {}).get('status', 'INDETERMINATE')}: {lamp_conclusion(l)}"
                 for l in lamps]),
    ]
    if items:
        blocks += [Heading("Recommended actions", 2), Bullets(items)]
    return blocks


def _method(analysis: dict[str, Any], number: int) -> list[Any]:
    lamps = analysis.get("lamps") or []
    method = next(((l.get("stabilization") or {}).get("method") for l in lamps if (l.get("stabilization") or {}).get("method")), None)
    blocks: list[Any] = [Heading(f"{number}. Method and limitations", 1), Bullets(list(METHOD_NOTES))]
    if method:
        blocks.append(Para(method, "small", lead="Stabilization algorithm. "))
    return blocks


def _appendix(analysis: dict[str, Any]) -> list[Any]:
    source = analysis.get("source") or {}
    settings = analysis.get("settings") or {}
    lamps = analysis.get("lamps") or []
    rows = []
    for key, value in settings.items():
        label, unit = SETTING_LABELS.get(key, (key.replace("_", " ").capitalize(), ""))
        rows.append([Cell(label), Cell(f"{value:g} {unit}".strip() if isinstance(value, (int, float)) and not isinstance(value, bool)
                                       else text(value)), Cell(key)])
    blocks: list[Any] = [
        Heading("Appendix A. Analysis settings", 1, page_break=True),
        Table(["Setting", "Value", "Key"], rows, [2.6, 1.4, 2.7]),
    ]
    model_rows = []
    for lamp in lamps:
        model = (lamp.get("stabilization") or {}).get("model") or {}
        aicc = model.get("aicc") or {}
        finite = [v for v in (_f(x) for x in aicc.values()) if v is not None]
        best = min(finite) if finite else None
        cells = []
        for key in ("constant", "linear", "transient", "transient_aging"):
            value = _f(aicc.get(key))
            cells.append(Cell(DASH if value is None or best is None else num(value - best, 1),
                              "good" if key == model.get("kind") else None, bold=key == model.get("kind")))
        model_rows.append([Cell(_lamp_name(lamp), bold=True), Cell(text(model.get("label"), DASH)), *cells,
                           Cell(pct(model.get("rmse_percent"), 2))])
    if model_rows:
        blocks += [
            Heading("Appendix B. Trend-model selection", 1),
            Para("Corrected Akaike information criterion relative to the best model (ΔAICc; 0 = preferred, > 2 = "
                 "noticeably weaker support). The selected model is highlighted.", "small"),
            Table(["Lamp", "Selected model", "Constant", "Linear", "Transient", "Transient + aging", "RMSE"], model_rows,
                  [0.65, 2.0, 0.7, 0.7, 0.75, 0.95, 0.7]),
        ]
    events = []
    for lamp in lamps:
        for event in lamp.get("events") or []:
            if event.get("duration_minutes") is not None:
                detail = f"{num(event['duration_minutes'], 0)} min"
            elif event.get("relative_change_percent") is not None:
                detail = f"{signed(event['relative_change_percent'], 1)}% UVIS"
                if event.get("electrical_power_change_percent") is not None:
                    detail += f" at {signed(event['electrical_power_change_percent'], 1)}% power"
                if event.get("status"):
                    detail += f" — {event['status']}"
            else:
                detail = text(event.get("confidence"), "")
            events.append([Cell(_lamp_name(lamp)), Cell(text(event.get("at"), DASH)), Cell(text(event.get("event"), DASH)),
                           Cell(detail)])
    blocks.append(Heading("Appendix C. Event log", 1))
    limit = 150
    if events:
        blocks.append(Table(["Lamp", "Time", "Event", "Detail"], events[:limit], [0.65, 1.45, 2.1, 2.5]))
        if len(events) > limit:
            blocks.append(Para(f"{len(events) - limit} further events are available in the JSON result.", "small"))
    else:
        blocks.append(Para("No starts, shutdowns, gaps or optical discontinuities were detected.", "small"))
    mapping = source.get("column_mapping") or {}
    blocks.append(Heading("Appendix D. Source columns and reproducibility" if mapping else "Appendix D. Reproducibility", 1))
    blocks.append(Para(
        f"Results are reproducible from the source checksum (SHA-256 {text(source.get('sha256'), 'not recorded')}), the analysis "
        f"engine version ({text(analysis.get('analysis_engine_version'), 'unknown')}) and the recorded settings above. "
        f"Generated {timestamp(analysis.get('analysis_date_utc'))}.", "small"))
    if mapping:
        blocks.append(Table(["Signal", "Source column"],
                            [[Cell(COLUMN_ROLES.get(k, k)), Cell(str(v))] for k, v in mapping.items()], [3.0, 3.7]))
    return blocks


def build_report(analysis: dict[str, Any], *, include_charts: bool = True) -> Report:
    lamps = analysis.get("lamps") or []
    lamp_charts: list[dict[str, Chart | None]] = [{} for _ in lamps]
    batch: dict[str, Chart | None] = {}
    charts_missing = False
    if include_charts:
        try:
            from . import charts as chart_module

            batch = chart_module.batch_charts(analysis)
            lamp_charts = [chart_module.lamp_charts(analysis, lamp, index) for index, lamp in enumerate(lamps)]
        except ImportError:
            charts_missing = True

    blocks: list[Any] = []
    blocks += _executive_summary(analysis)
    if charts_missing:
        blocks.append(Para("Charts are unavailable because matplotlib is not installed (run `uv sync`).", "note"))
    blocks += _configuration(analysis)
    blocks += _comparison(analysis, batch)
    number = 4 if len(lamps) > 1 else 3
    blocks += _reliability(analysis, batch, number)
    for index, lamp in enumerate(lamps):
        number += 1
        blocks += _lamp_section(analysis, lamp, lamp_charts[index], number)
    blocks += _conclusions(analysis, number + 1)
    blocks += _method(analysis, number + 2)
    blocks += _appendix(analysis)
    return Report(
        title=REPORT_TITLE,
        source_name=str((analysis.get("source") or {}).get("filename") or "lamp data"),
        generated=timestamp(analysis.get("analysis_date_utc"), ""),
        cover=_cover(analysis),
        blocks=blocks,
    )
