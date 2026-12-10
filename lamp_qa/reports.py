"""Self-contained engineering report exports (HTML, DOCX and PDF)."""

from __future__ import annotations

import html
import io
import textwrap
import zipfile
from typing import Any
from xml.sax.saxutils import escape


def _fmt(value: Any, suffix: str = "") -> str:
    if value is None:
        return "Not estimable"
    if isinstance(value, float):
        return f"{value:.4g}{suffix}"
    return f"{value}{suffix}"


def report_lines(analysis: dict[str, Any]) -> list[str]:
    source = analysis.get("source", {})
    summary = analysis.get("summary", {})
    metadata = analysis.get("metadata", {})
    lines = [
        "MP UV LAMP QUALITY ASSURANCE",
        f"Source file: {source.get('filename', 'Not provided')}",
        f"Batch: {metadata.get('batch_id', 'Not provided')} | Manufacturer: {metadata.get('manufacturer', 'Not provided')}",
        f"Analysis engine: {analysis.get('analysis_engine_version', 'unknown')} | SHA-256: {source.get('sha256', 'not recorded')}",
        "",
        "EXECUTIVE SUMMARY",
        f"Screening result: {summary.get('overall_screening', 'INSUFFICIENT DATA')}",
        f"Lamps analyzed: {summary.get('lamp_count', 0)}",
        summary.get("lifetime_statement", "Lifetime claims are not established by this analysis."),
    ]
    file_rel = summary.get("reliability")
    if file_rel:
        bounds = file_rel.get("statistical_mtbf", {}).get("lower_bounds", [])
        lines.append(
            f"Stabilized lamps: {file_rel.get('stabilized_lamps')}/{file_rel.get('lamps')}; "
            f"median optical life L80: {_fmt(file_rel.get('optical_life_l80_median_hours'), ' h')}; "
            f"lowest 95% lower bound: {_fmt(file_rel.get('optical_life_l80_min_lower95_hours'), ' h')}"
        )
        if bounds:
            lines.append(
                "Statistical MTBF (0 failures in "
                f"{_fmt(file_rel['statistical_mtbf'].get('lamp_hours'), ' lamp-h')}): "
                + "; ".join(f">= {b['mtbf_lower_bound_hours']:.0f} h at {100 * b['confidence']:.0f}% confidence" for b in bounds)
            )
        lines.append(file_rel.get("statement", ""))
    lines.extend(["", "LAMP RESULTS"])
    for lamp in analysis.get("lamps", []):
        lines.extend([
            f"Lamp {lamp.get('lamp_id')}: {lamp.get('qa_screening')}",
            f"  Recorded interval: {lamp.get('recorded_start')} to {lamp.get('recorded_end')}",
            f"  Reconstructed operating time: {_fmt(lamp.get('reconstructed_operating_hours'), ' h')}; "
            f"full-power time: {_fmt(lamp.get('full_power_hours'), ' h')}",
            f"  UVIS reliability: {lamp.get('optical', {}).get('uvis_status', 'unknown')}; "
            f"stabilization: {lamp.get('stabilization', {}).get('status', 'INDETERMINATE')}",
            f"  Data quality: {lamp.get('assessment', {}).get('data_quality', 'unknown')}; "
            f"electrical stability: {lamp.get('assessment', {}).get('electrical_stability', 'unknown')}; "
            f"optical behavior: {lamp.get('optical', {}).get('burn_in_behavior', 'unknown')}",
            f"  Recorded-window UVIS change: {_fmt(lamp.get('optical', {}).get('recorded_interval_uv_change_percent'), '%')}; "
            f"UVTS channel: {lamp.get('optical', {}).get('uvts_channel', 'unassigned')}",
            f"  Lifetime projection: {lamp.get('lifetime', {}).get('status', 'NOT ESTIMABLE')}",
            f"  Lifetime limitation: {lamp.get('lifetime', {}).get('reason', 'Not estimable')}",
        ])
        lines.extend(_stabilization_lines(lamp))
        lines.extend(_reliability_lines(lamp))
        for issue in lamp.get("issues", []):
            lines.append(f"  [{issue.get('severity', 'info').upper()}] {issue.get('message', '')}")
        lines.append("")
    for issue in analysis.get("global_issues", []):
        lines.append(f"[{issue.get('severity', 'info').upper()}] {issue.get('message', '')}")
    lines.extend([
        "",
        "METHOD AND LIMITATIONS",
        "Lamp age is reconstructed from timestamp intervals and individual electrical activity; the recorded age counter is supplementary.",
        "Full-power hours use a provisional dominant measured-power regime where rated power was not supplied.",
        "UVIS is a local relative optical measurement, not a direct measurement of total lamp UV output.",
        "Relative UVIS uses the configured 4 mA zero offset and only in-range measurements. Calibration and optical-path changes may confound trends.",
        "Stabilization is judged on the UVIS loss rate of the current stable regime: the record is segmented at statistically significant slope changes "
        "(continuous two-slope log fit, quantization-floored 95% intervals), and the regime after the last significant change is assessed (at least the configured window, ending at the latest data). "
        "A lamp is STABILIZED when that rate is within the configured limit, the regime is resolvable (95% half-width <= 2x limit), the latest window does not contradict it, "
        "no identifiable burn-in transient remains, and compliance has lasted for the window plus confirmation time. The operator may override the window start; overrides are recorded.",
        "Optical life L80 (the internal MTBF surrogate) extrapolates the stabilized loss rate at constant rate; it is conditional and of LOW confidence. "
        "Statistical MTBF for catastrophic failure uses the zero-failure exponential bound T/-ln(1-CL) and is only a weak lower bound.",
        "Results are reproducible from the source checksum, analysis engine version and recorded settings shown above.",
        "",
        f"Generated: {analysis.get('analysis_date_utc', 'unknown')}",
    ])
    return lines


def _reliability_lines(lamp: dict[str, Any]) -> list[str]:
    rel = lamp.get("reliability")
    if not rel:
        return []
    life = rel.get("optical_life", {})
    lines = [
        f"  Optical life L80 (internal MTBF): {life.get('l80_display', 'Not estimable')}; "
        f"meets service lifetime: {life.get('meets_service_lifetime', 'UNDETERMINED')}; confidence: {life.get('confidence', 'NOT ESTIMABLE')}",
    ]
    if life.get("retention"):
        lines.append("  Expected UV retention (expected / 95% worst case): " + "; ".join(
            f"{r['hours']} h {_fmt(r.get('expected_percent'), '%')} / {_fmt(r.get('lower95_percent'), '%')}" for r in life["retention"]
        ))
    mtbf = rel.get("statistical_mtbf", {})
    if mtbf.get("lower_bounds"):
        lines.append(
            f"  Statistical MTBF: {mtbf.get('observed_failures', 0)} failures in {_fmt(mtbf.get('test_hours'), ' h')}; "
            + "; ".join(f">= {b['mtbf_lower_bound_hours']:.0f} h ({100 * b['confidence']:.0f}%)" for b in mtbf["lower_bounds"])
        )
    return lines


def _signed(value: Any, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:+.{digits}f}"


def _stabilization_lines(lamp: dict[str, Any]) -> list[str]:
    stab = lamp.get("stabilization", {})
    criteria = stab.get("criteria", {})
    lines = [f"  Stabilization verdict: {stab.get('status', 'INDETERMINATE')}"]
    rate = stab.get("current_rate_percent_per_100h")
    if rate is not None:
        ci = stab.get("current_rate_ci95_percent_per_100h") or [None, None]
        window = stab.get("assessment_window") or {}
        if window.get("start_hours") is not None:
            lines.append(
                f"  Assessment window ({window.get('source', 'automatic')}): {window['start_hours']:.0f}-{window['end_hours']:.0f} h "
                f"({window.get('hours', 0):.0f} h)"
            )
        lines.append(
            f"  UVIS rate over assessment window: {_signed(rate)} %/100 h "
            f"(95% CI {_signed(ci[0])} to {_signed(ci[1])}; limit ±{_fmt(criteria.get('max_loss_rate_percent_per_100h'))}; "
            f"lifetime-compatible rate {_fmt(criteria.get('lifetime_rate_percent_per_100h'))} %/100 h)"
        )
    if stab.get("rate_vs_lifetime_limit") is not None and stab["rate_vs_lifetime_limit"] > 0:
        lines.append(f"  Current loss is {stab['rate_vs_lifetime_limit']:.1f}x the rate compatible with the L80 lifetime target.")
    if stab.get("hours_to_further_20pct_loss_at_current_rate") is not None:
        lines.append(f"  At the current rate a further 20% loss would occur in about {stab['hours_to_further_20pct_loss_at_current_rate']:.0f} h.")
    model = stab.get("model") or {}
    if model.get("label"):
        consistent = "consistent" if model.get("consistent_with_recent_window") else "NOT consistent"
        lines.append(f"  Trend model: {model['label']} ({consistent} with the latest window).")
    if stab.get("estimated_onset_hours") is not None:
        lines.append(f"  Estimated stabilization onset: {stab['estimated_onset_hours']:.0f} h; compliant for {_fmt(stab.get('compliant_hours'), ' h')}.")
    if stab.get("projected_stabilization_hours") is not None and stab.get("status") not in {"STABILIZED", "STABLE FROM START"}:
        lines.append(f"  Projected stabilization at about {stab['projected_stabilization_hours']:.0f} h of test time; additional test time {_fmt(stab.get('additional_test_hours'), ' h')}.")
    for reason in stab.get("reasons", []):
        lines.append(f"  - {reason}")
    for action in lamp.get("recommendations", []):
        lines.append(f"  Action: {action}")
    return lines


def report_html(analysis: dict[str, Any]) -> bytes:
    rows = []
    for lamp in analysis.get("lamps", []):
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(lamp.get('lamp_id')))}</td>"
            f"<td>{html.escape(str(lamp.get('qa_screening')))}</td>"
            f"<td>{lamp.get('reconstructed_operating_hours', 0):.2f}</td>"
            f"<td>{html.escape(str(lamp.get('optical', {}).get('uvis_status', 'unknown')))}</td>"
            f"<td>{html.escape(str(lamp.get('stabilization', {}).get('status', 'INDETERMINATE')))}</td>"
            f"<td>{html.escape(str(lamp.get('lifetime', {}).get('status', 'NOT ESTIMABLE')))}</td>"
            "</tr>"
        )
    paragraphs = "\n".join(f"<p>{html.escape(line)}</p>" for line in report_lines(analysis) if line)
    document = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>MP UV Lamp QA Report</title>
<style>body{{font:15px/1.5 Arial,sans-serif;max-width:980px;margin:40px auto;padding:0 24px;color:#17233b}}
h1{{color:#102a43}}table{{border-collapse:collapse;width:100%;margin:24px 0}}th,td{{border:1px solid #ccd5df;padding:9px;text-align:left}}
th{{background:#edf3f8}}.note{{background:#fff8e6;padding:14px;border-left:4px solid #d59b00}}
@media print{{body{{margin:15mm;max-width:none}}}}</style></head>
<body><h1>MP UV Lamp Quality Assurance</h1>
<div class="note"><strong>Screening result: {html.escape(str(analysis.get('summary', {}).get('overall_screening', 'INSUFFICIENT DATA')))}</strong><br>
Burn-in screening is not proof of optical L80 compliance or MTBF.</div>
<table><thead><tr><th>Lamp</th><th>Screening</th><th>Operating hours</th><th>UVIS</th><th>Stabilization</th><th>Lifetime</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<h2>Engineering notes and limitations</h2>{paragraphs}
<p>For a PDF copy, use the browser's Print command and select Save as PDF.</p></body></html>"""
    return document.encode("utf-8")


def _docx_paragraph(text: str, style: str = "Normal") -> str:
    return (
        f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr><w:r><w:t xml:space="preserve">'
        f"{escape(text)}</w:t></w:r></w:p>"
    )


def _docx_table(analysis: dict[str, Any]) -> str:
    columns = ("Lamp", "Screening", "Op. h", "UVIS reliability", "Stabilization", "Lifetime")
    values = [columns]
    for lamp in analysis.get("lamps", []):
        values.append((
            str(lamp.get("lamp_id")),
            str(lamp.get("qa_screening")),
            _fmt(lamp.get("reconstructed_operating_hours")),
            str(lamp.get("optical", {}).get("uvis_status", "unknown")),
            str(lamp.get("stabilization", {}).get("status", "INDETERMINATE")),
            str(lamp.get("lifetime", {}).get("status", "NOT ESTIMABLE")),
        ))
    table_rows = []
    for row_index, row in enumerate(values):
        cells = "".join(
            "<w:tc><w:tcPr><w:tcW w:w=\"1600\" w:type=\"dxa\"/></w:tcPr>"
            f"<w:p><w:r><w:rPr>{'<w:b/>' if row_index == 0 else ''}</w:rPr><w:t>{escape(value)}</w:t></w:r></w:p></w:tc>"
            for value in row
        )
        table_rows.append(f"<w:tr>{cells}</w:tr>")
    return (
        '<w:tbl><w:tblPr><w:tblBorders><w:top w:val="single" w:sz="4"/>'
        '<w:left w:val="single" w:sz="4"/><w:bottom w:val="single" w:sz="4"/>'
        '<w:right w:val="single" w:sz="4"/><w:insideH w:val="single" w:sz="4"/>'
        '<w:insideV w:val="single" w:sz="4"/></w:tblBorders></w:tblPr>'
        f"{''.join(table_rows)}</w:tbl>"
    )


def report_docx(analysis: dict[str, Any]) -> bytes:
    body = [
        _docx_paragraph("MP UV Lamp Quality Assurance", "Title"),
        _docx_paragraph(f"Screening result: {analysis.get('summary', {}).get('overall_screening', 'INSUFFICIENT DATA')}", "Subtitle"),
        _docx_paragraph("Burn-in screening does not demonstrate 4,000-hour optical lifetime or MTBF.", "Normal"),
        _docx_table(analysis),
        _docx_paragraph("Engineering findings", "Heading1"),
    ]
    for line in report_lines(analysis):
        if line in {"MP UV LAMP QUALITY ASSURANCE", "LAMP RESULTS", "EXECUTIVE SUMMARY"}:
            continue
        if line in {"METHOD AND LIMITATIONS"}:
            body.append(_docx_paragraph(line.title(), "Heading1"))
        elif line and not line.startswith("  "):
            body.append(_docx_paragraph(line))
        elif line:
            body.append(_docx_paragraph(line.strip()))
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body>{"".join(body)}<w:sectPr><w:pgSz w:w="12240" w:h="15840"/>'
        '<w:pgMar w:top="1080" w:right="1080" w:bottom="1080" w:left="1080"/></w:sectPr></w:body></w:document>'
    )
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/>'
        '<w:rPr><w:rFonts w:ascii="Aptos" w:hAnsi="Aptos"/><w:sz w:val="20"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/>'
        '<w:rPr><w:b/><w:sz w:val="36"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Subtitle"><w:name w:val="Subtitle"/>'
        '<w:rPr><w:b/><w:sz w:val="24"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/>'
        '<w:rPr><w:b/><w:sz w:val="26"/></w:rPr></w:style></w:styles>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        '</Types>'
    )
    package_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>'
    )
    document_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '</Relationships>'
    )
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", package_rels)
        archive.writestr("word/document.xml", document)
        archive.writestr("word/styles.xml", styles)
        archive.writestr("word/_rels/document.xml.rels", document_rels)
    return stream.getvalue()


def _pdf_safe(text: str) -> str:
    text = text.replace("–", "-").replace("—", "-").replace("’", "'").replace("≥", ">=")
    text = text.replace("≤", "<=").replace("×", "x").replace("°", " deg ")
    text = text.replace("≈", "~").replace("±", "+/-").replace("τ", "tau").replace("−", "-").replace("·", "-")
    return text.encode("ascii", "replace").decode("ascii")


def report_pdf(analysis: dict[str, Any]) -> bytes:
    lines: list[str] = []
    for line in report_lines(analysis):
        if not line:
            lines.append("")
            continue
        lines.extend(textwrap.wrap(_pdf_safe(line), width=92, subsequent_indent="  ") or [""])
    pages = [lines[index:index + 48] for index in range(0, len(lines), 48)] or [[]]
    objects: list[bytes] = []
    page_ids = [5 + 2 * index for index in range(len(pages))]
    content_ids = [page_id + 1 for page_id in page_ids]
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode("ascii"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects.append(b"<< /Producer (Lamp QA local report generator) >>")
    for page_id, content_id, page_lines in zip(page_ids, content_ids, pages):
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>".encode("ascii")
        )
        commands = ["BT", "/F1 9 Tf", "48 752 Td", "13 TL"]
        for index, line in enumerate(page_lines):
            if index:
                commands.append("T*")
            escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            commands.append(f"({escaped}) Tj")
        commands.append("ET")
        content = "\n".join(commands).encode("ascii", "replace")
        objects.append(f"<< /Length {len(content)} >>\nstream\n".encode("ascii") + content + b"\nendstream")

    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode("ascii"))
        output.extend(obj)
        output.extend(b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R /Info 4 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(output)
