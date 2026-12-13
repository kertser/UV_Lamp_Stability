"""Command-line entry point for Lamp QA."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .analysis import analyze_bytes


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze MP UV lamp operating-history files locally.")
    parser.add_argument("files", nargs="+", help="Input CSV or XLSX file(s)")
    parser.add_argument("--out-dir", default="lamp-qa-results", help="Output directory (default: lamp-qa-results)")
    parser.add_argument("--metadata-json", help="Optional JSON object applied to each file")
    parser.add_argument("--settings-json", help="Optional JSON object overriding provisional analysis settings")
    parser.add_argument("--initial-age-hours", type=float, help="Confirmed physical age at the first recorded timestamp")
    parser.add_argument("--rated-power-kw", type=float, help="Manufacturer-confirmed rated electrical power")
    parser.add_argument("--formats", nargs="+", choices=("json", "html", "docx", "pdf"), default=("json", "html", "docx", "pdf"))
    args = parser.parse_args()
    metadata: dict[str, object] = {}
    if args.initial_age_hours is not None:
        metadata["initial_physical_age_hours"] = args.initial_age_hours
    if args.rated_power_kw is not None:
        metadata["rated_power_kw"] = args.rated_power_kw
    if args.metadata_json:
        try:
            loaded = json.loads(Path(args.metadata_json).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            parser.error(f"Cannot read metadata JSON: {exc}")
        if not isinstance(loaded, dict):
            parser.error("Metadata JSON must contain an object.")
        metadata.update(loaded)
    settings = None
    if args.settings_json:
        try:
            settings = json.loads(Path(args.settings_json).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            parser.error(f"Cannot read settings JSON: {exc}")
        if not isinstance(settings, dict):
            parser.error("Settings JSON must contain an object.")

    output = Path(args.out_dir)
    output.mkdir(parents=True, exist_ok=True)
    report_formats = [name for name in args.formats if name != "json"]
    if report_formats:
        from .reports import build_report, render_docx, render_html, render_pdf

        renderers = {"html": render_html, "docx": render_docx, "pdf": render_pdf}
    failed = False
    for input_name in args.files:
        source = Path(input_name)
        try:
            result = analyze_bytes(source.name, source.read_bytes(), metadata=metadata, settings=settings)
            stem = source.stem
            if "json" in args.formats:
                (output / f"{stem}.json").write_text(
                    json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
            if report_formats:
                report = build_report(result)
                for format_name in report_formats:
                    (output / f"{stem}.{format_name}").write_bytes(renderers[format_name](report))
            print(f"{source.name}: {result['summary']['overall_screening']} ({result['summary']['lamp_count']} lamp(s))")
        except (OSError, ValueError) as exc:
            print(f"{source.name}: ERROR: {exc}", file=sys.stderr)
            failed = True
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
