"""Build data/processed/reports.jsonl.gz: past reports to learn from and new reports to test on.

The past file is the NHTSA release this project first used (downloaded 12 October 2026, reports received
through 17 August 2026). The new file is a later release. A report is new only when neither its report ID
nor its incident ID appears in any past file.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.data import load, write_rows

# Shown on screen while the new file was first downloaded, so they cannot be test cases.
SEEN_EARLY = {"30610-17771", "30610-17770", "30610-17774"}


def split(past: list[dict], older: list[dict], new: list[dict]) -> list[dict]:
    reports = {row["report_id"] for row in past + older} | SEEN_EARLY
    incidents = {row["incident_id"] for row in past + older}
    fresh = [row for row in new if row["report_id"] not in reports and row["incident_id"] not in incidents]
    return [{**row, "split": "past"} for row in past] + [{**row, "split": "new"} for row in fresh]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--past", type=Path, default=ROOT / "data/raw/SGO-2021-01_Incident_Reports_ADS.csv")
    parser.add_argument("--older", type=Path, required=True, help="NHTSA archive file, 2021 to June 2025 (IDs only)")
    parser.add_argument("--new", type=Path, required=True, help="a later NHTSA release")
    args = parser.parse_args()
    rows = split(load(args.past), load(args.older), load(args.new))
    write_rows(ROOT / "data/processed/reports.jsonl.gz", rows)
    for name in ("past", "new"):
        part = [row for row in rows if row["split"] == name]
        print(f"{name}_rows={len(part)} reports={len({r['report_id'] for r in part})} incidents={len({r['incident_id'] for r in part})}")


if __name__ == "__main__":
    main()
