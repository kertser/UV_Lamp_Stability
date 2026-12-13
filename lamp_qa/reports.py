"""Branded engineering reports (HTML, Word and PDF) generated from an analysis result.

All formats are rendered from one shared content model (`lamp_qa.reporting.model`), so they carry identical text,
tables and charts. Build the model once with `build_report` and pass it to the `render_*` functions to avoid
re-drawing the charts for every format.
"""

from __future__ import annotations

from typing import Any

from .reporting.model import Report, build_report

__all__ = ["Report", "build_report", "render_docx", "render_html", "render_pdf", "report_docx", "report_html", "report_pdf"]


def render_html(report: Report) -> bytes:
    from .reporting.html_renderer import render_html as render

    return render(report).encode("utf-8")


def render_docx(report: Report) -> bytes:
    from .reporting.docx_renderer import render_docx as render

    return render(report)


def render_pdf(report: Report) -> bytes:
    from .reporting.pdf_renderer import render_pdf as render

    return render(report)


def report_html(analysis: dict[str, Any]) -> bytes:
    return render_html(build_report(analysis))


def report_docx(analysis: dict[str, Any]) -> bytes:
    return render_docx(build_report(analysis))


def report_pdf(analysis: dict[str, Any]) -> bytes:
    return render_pdf(build_report(analysis))
