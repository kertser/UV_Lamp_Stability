"""Dependency-free ingestion for reactor CSV and XLSX operating histories."""

from __future__ import annotations

import csv
import datetime as dt
import io
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import PurePosixPath
from typing import Any


class ImportError(ValueError):
    """Raised when an input file cannot be interpreted as a supported table."""


MAX_INPUT_BYTES = 25 * 1024 * 1024
MAX_XLSX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024


def _column_index(reference: str) -> int:
    letters = re.match(r"[A-Z]+", reference.upper())
    if not letters:
        raise ImportError(f"Invalid spreadsheet cell reference: {reference}")
    result = 0
    for char in letters.group(0):
        result = result * 26 + ord(char) - ord("A") + 1
    return result - 1


def _xlsx_rows(content: bytes) -> list[list[str]]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except (zipfile.BadZipFile, OSError) as exc:
        raise ImportError("The uploaded file is not a readable XLSX workbook.") from exc

    with archive:
        names = set(archive.namelist())
        if sum(item.file_size for item in archive.infolist()) > MAX_XLSX_UNCOMPRESSED_BYTES:
            raise ImportError("The XLSX expands beyond the 100 MB safety limit.")
        try:
            workbook = ET.fromstring(archive.read("xl/workbook.xml"))
            relationships = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        except (KeyError, ET.ParseError) as exc:
            raise ImportError("The XLSX workbook is missing its workbook metadata.") from exc

        main_ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        rel_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        package_rel_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
        rel_by_id = {
            rel.attrib["Id"]: rel.attrib["Target"]
            for rel in relationships.findall(f"{{{package_rel_ns}}}Relationship")
        }
        sheets = workbook.findall(f".//{{{main_ns}}}sheet")
        if not sheets:
            raise ImportError("The XLSX workbook does not contain a worksheet.")

        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in names:
            try:
                root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
                shared_strings = [
                    "".join(node.text or "" for node in item.findall(f".//{{{main_ns}}}t"))
                    for item in root.findall(f"{{{main_ns}}}si")
                ]
            except ET.ParseError as exc:
                raise ImportError("The XLSX shared-string table is invalid.") from exc

        sheet_id = sheets[0].attrib.get(f"{{{rel_ns}}}id")
        target = rel_by_id.get(sheet_id or "")
        if not target:
            raise ImportError("The first worksheet reference is invalid.")
        sheet_path = str(PurePosixPath("xl") / target)
        if target.startswith("/"):
            sheet_path = target.lstrip("/")
        elif target.startswith("xl/"):
            sheet_path = target
        try:
            sheet = ET.fromstring(archive.read(sheet_path))
        except (KeyError, ET.ParseError) as exc:
            raise ImportError("The first worksheet is missing or invalid.") from exc

        output: list[list[str]] = []
        for row in sheet.findall(f".//{{{main_ns}}}sheetData/{{{main_ns}}}row"):
            cells: dict[int, str] = {}
            for cell in row.findall(f"{{{main_ns}}}c"):
                index = _column_index(cell.attrib.get("r", ""))
                kind = cell.attrib.get("t", "")
                value_node = cell.find(f"{{{main_ns}}}v")
                value = value_node.text if value_node is not None else ""
                if kind == "s" and value:
                    try:
                        value = shared_strings[int(value)]
                    except (ValueError, IndexError) as exc:
                        raise ImportError("The XLSX contains an invalid shared-string index.") from exc
                elif kind == "inlineStr":
                    inline = cell.find(f"{{{main_ns}}}is")
                    value = "".join(node.text or "" for node in inline.findall(f".//{{{main_ns}}}t")) if inline is not None else ""
                cells[index] = value or ""
            if cells:
                row_values = [""] * (max(cells) + 1)
                for index, value in cells.items():
                    row_values[index] = value
                output.append(row_values)

        if not output:
            raise ImportError("The first worksheet is empty.")

        # Excel date cells are serial numbers. The Date column is known to be a
        # date in this application, so convert numeric values in that column.
        headers = [value.strip() for value in output[0]]
        date_columns = [i for i, value in enumerate(headers) if _canonical(value) == "date"]
        for row in output[1:]:
            for index in date_columns:
                if index >= len(row):
                    continue
                try:
                    serial = float(row[index])
                except (TypeError, ValueError):
                    continue
                if 1 <= serial <= 100000:
                    instant = dt.datetime(1899, 12, 30) + dt.timedelta(days=serial)
                    row[index] = instant.isoformat(sep=" ")
        return output


def _canonical(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _csv_rows(content: bytes) -> list[list[str]]:
    decoded: str | None = None
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            decoded = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if decoded is None:
        raise ImportError("The CSV encoding is not supported.")
    sample = decoded[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = [row for row in csv.reader(io.StringIO(decoded), dialect) if any(value.strip() for value in row)]
    if len(rows) < 2:
        raise ImportError("The CSV must contain a header and at least one data row.")
    return rows


def read_table(filename: str, content: bytes) -> tuple[list[str], list[dict[str, str]]]:
    """Read CSV or XLSX bytes and return normalized header/value dictionaries."""
    if len(content) > MAX_INPUT_BYTES:
        raise ImportError("Input files must be 25 MB or smaller.")
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix in {"xlsx", "xlsm"}:
        rows = _xlsx_rows(content)
    elif suffix == "csv":
        rows = _csv_rows(content)
    else:
        raise ImportError("Supported file types are CSV and XLSX.")

    headers = [str(value).strip().lstrip("\ufeff") for value in rows[0]]
    while headers and not headers[-1]:
        headers.pop()
    if (
        not headers
        or any(not header for header in headers)
        or len({_canonical(header) for header in headers}) != len(headers)
    ):
        raise ImportError("The file has missing or duplicate column names.")
    records: list[dict[str, str]] = []
    for row_number, row in enumerate(rows[1:], start=2):
        values = row[: len(headers)] + [""] * max(0, len(headers) - len(row))
        record = dict(zip(headers, (str(value).strip() for value in values)))
        if any(record.values()):
            record["_row_number"] = str(row_number)
            records.append(record)
    if not records:
        raise ImportError("The file contains no data rows.")
    return headers, records


def parse_datetime(value: Any) -> dt.datetime | None:
    """Parse common controller timestamps, preferring day-first for ambiguous dates."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=None)
    except ValueError:
        pass
    formats = (
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M",
    )
    for format_string in formats:
        try:
            return dt.datetime.strptime(text, format_string)
        except ValueError:
            continue
    try:
        # Excel values not converted by a date-style worksheet still retain
        # enough information to parse ISO timestamps, but serials are invalid.
        numeric = float(text)
        if 1 <= numeric <= 100000:
            return dt.datetime(1899, 12, 30) + dt.timedelta(days=numeric)
    except ValueError:
        pass
    return None


def parse_number(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip().replace("\u00a0", "").replace(" ", "")
    if not text:
        return None
    if "," in text and "." not in text:
        text = text.replace(",", ".")
    elif "," in text and "." in text:
        # The rightmost separator is decimal; the other is a thousands mark.
        decimal = "," if text.rfind(",") > text.rfind(".") else "."
        thousands = "." if decimal == "," else ","
        text = text.replace(thousands, "").replace(decimal, ".")
    try:
        result = float(text)
    except ValueError:
        return None
    return result if result == result and abs(result) != float("inf") else None


def find_column(headers: list[str], aliases: tuple[str, ...]) -> str | None:
    by_canonical = {_canonical(header): header for header in headers}
    for alias in aliases:
        if _canonical(alias) in by_canonical:
            return by_canonical[_canonical(alias)]
    return None


def map_columns(headers: list[str]) -> dict[str, str | None]:
    """Recognize common source-column aliases without discarding raw fields."""
    aliases: dict[str, tuple[str, ...]] = {
        "date": ("Date", "Timestamp", "Date/Time", "Time"),
        "lamp_id": ("Lamp-Id", "Lamp ID", "Lamp", "Channel", "Channel ID"),
        "age": ("Lamp-Age [Hr]", "Lamp Age [Hr]", "Lamp Age", "Age [h]", "Age"),
        "power_setpoint": ("Power [%]", "Power", "Power Setpoint [%]", "Setpoint [%]"),
        "uvis": ("Lamp-UVIS [mA]", "UVIS [mA]", "UVIS", "Lamp UVIS"),
        "uvtsa": ("Lamp-UVTSA [mA]", "UVTSA [mA]", "UVTSA"),
        "uvtsb": ("Lamp-UVTSB [mA]", "UVTSB [mA]", "UVTSB"),
        "kw": ("Lamp-kW [kW]", "Lamp kW [kW]", "Power [kW]", "kW"),
        "current": ("Lamp-Current [A]", "Lamp Current [A]", "Current [A]", "Current"),
        "voltage": ("Lamp-Voltage [Volt]", "Lamp Voltage [Volt]", "Voltage [V]", "Voltage"),
        "lamp_status": ("Lamp-Status [%]", "Lamp Status [%]"),
        "housing_temperature": ("Lamp-Temperature [C]", "Lamp Temperature [C]"),
    }
    return {key: find_column(headers, options) for key, options in aliases.items()}
