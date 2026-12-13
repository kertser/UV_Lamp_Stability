"""Atlantium report branding: colors, logos and fixed credit text."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"

NAVY = "#202657"
TEAL = "#34C0CD"
TEAL_DARK = "#0E7C86"
OCEAN = "#005689"
LIGHT = "#DDE5E9"
PALE = "#F3F7F9"
TEXT = "#1F2937"
MUTED = "#5B6B7A"

CREDIT = "Mike Kertser, Atlantium Technologies 2026"
REPORT_TITLE = "MP UV Lamp Quality Assurance"
REPORT_SUBTITLE = "Burn-in stabilization and optical-life screening report"

LAMP_COLORS = ("#0e7c86", "#6d4bd8", "#d9822b", "#c2416b", "#2f6fd6", "#5b8c2a")

# (text color, fill color) per semantic tone.
TONES = {
    "good": ("#166534", "#DCFCE7"),
    "warn": ("#92400E", "#FEF3C7"),
    "bad": ("#991B1B", "#FEE2E2"),
    "muted": ("#475569", "#EEF2F6"),
    "info": (OCEAN, "#E3F4F6"),
}

STATUS_TONE = {
    "STABLE FROM START": "good",
    "STABILIZED": "good",
    "STABILIZING": "warn",
    "NOT STABILIZED": "bad",
    "INDETERMINATE": "muted",
}
QA_TONE = {"PASS": "good", "CONDITIONAL PASS": "good", "HOLD / EXTEND TEST": "bad", "INSUFFICIENT DATA": "muted"}
SEVERITY_TONE = {"critical": "bad", "warning": "warn", "info": "info"}


def lamp_color(index: int) -> str:
    return LAMP_COLORS[index % len(LAMP_COLORS)]


@lru_cache(maxsize=None)
def asset_bytes(name: str) -> bytes:
    return (ASSETS / name).read_bytes()


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)
