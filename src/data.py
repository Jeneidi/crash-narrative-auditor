"""Load NHTSA incident files, clean the narratives and put the filed answers on one scale."""
from __future__ import annotations

import csv
import gzip
import json
import re
from datetime import datetime
from pathlib import Path

COLUMNS = {
    "crash_partner": "Crash With",
    "roadway_type": "Roadway Type",
    "other_party_movement": "CP Pre-Crash Movement",
    "injury_severity": "Highest Injury Severity Alleged",
    "av_movement": "SV Pre-Crash Movement",
    "towed": "Was Any Vehicle Towed?",
    "engagement": "Engagement Status",
}
CORE = ("crash_partner", "roadway_type", "other_party_movement", "injury_severity")
TOWED = {
    "No Subject Vehicle, No Crash Partner": "Neither",
    "Yes Subject Vehicle, No Crash Partner": "AV only",
    "Yes Subject Vehicle, Unknown Crash Partner": "AV only",
    "Yes Subject Vehicle, Yes Crash Partner": "Both",
    "Yes Crash Partner, No Subject Vehicle": "Other party only",
    "Yes Crash Partner, Unknown Subject Vehicle": "Other party only",
}
ENGAGED = {"Verified Engaged": "Engaged", "Alleged Engaged": "Engaged", "Verified Not Engaged": "Not engaged"}


def month(value: str) -> datetime:
    return datetime.strptime(value.strip().title(), "%b-%Y")


def clean_text(text: str) -> str:
    """Undo text that was saved as UTF-8 and read as Latin-1, up to three times over."""
    for _ in range(3):
        repaired = re.sub(r"[\x80-\xff]{2,}", _repair, text)
        if repaired == text:
            break
        text = repaired
    return " ".join(text.split())


def _repair(match: re.Match) -> str:
    try:
        return match.group().encode("latin-1").decode("utf-8")
    except UnicodeDecodeError:
        return match.group()


def filed_value(field: str, raw: str) -> str:
    raw = raw.strip()
    if field == "towed":
        return TOWED.get(raw, "Unknown")
    if field == "engagement":
        return ENGAGED.get(raw, "Unknown")
    if field == "other_party_movement" and not raw:
        return "No other party"
    return raw or "Unknown"


def load(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as source:
        rows = [row for row in csv.DictReader(source) if row["Narrative"].strip()]
    return [{
        "key": f"{row['Report ID']}v{row['Report Version']}",
        "report_id": row["Report ID"],
        "version": row["Report Version"],
        "incident_id": row["Same Incident ID"].strip() or row["Report ID"],
        "entity": row["Reporting Entity"],
        "submitted": row["Report Submission Date"],
        "narrative": clean_text(row["Narrative"]),
        "filed": {field: filed_value(field, row.get(column) or "") for field, column in COLUMNS.items()},
    } for row in rows]


def write_rows(path: Path, rows: list[dict]) -> None:
    """Gzipped JSON lines with a fixed timestamp, so the same rows give the same bytes."""
    text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    path.write_bytes(gzip.compress(text.encode(), mtime=0))


def read_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in gzip.decompress(path.read_bytes()).decode().splitlines()]


def latest(rows: list[dict]) -> list[dict]:
    """Only the last version of each report. An older version can hold answers the company has corrected since."""
    last: dict[str, dict] = {}
    for row in rows:
        if row["report_id"] not in last or float(row["version"]) > float(last[row["report_id"]]["version"]):
            last[row["report_id"]] = row
    return list(last.values())


def review_test(rows: list[dict]) -> list[dict]:
    """The reports that test the review list: received by March 2026, the last version of each, no crash shared with later rows.

    The audit's rules and cut-off were worked out on reports from April 2026 onward, so none of these shaped them.
    """
    early = lambda row: row["split"] == "past" and month(row["submitted"]) < datetime(2026, 4, 1)
    later = {row["incident_id"] for row in rows if not early(row)}
    return latest([row for row in rows if early(row) and row["incident_id"] not in later])
