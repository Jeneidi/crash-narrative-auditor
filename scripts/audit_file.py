"""Audit an NHTSA incident file and write a ranked list of filed answers the company's own story contradicts.

python scripts/audit_file.py reports.csv review.csv --month DEC-2026
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import pipeline
from src.data import latest, load

COLUMNS = ("score", "key", "entity", "field", "filed", "should_be", "quote", "why", "defence", "narrative")


def as_text(value):
    """A leading = + - @, also after blanks, would run as a formula in a spreadsheet."""
    return "'" + value if isinstance(value, str) and value.strip().startswith(tuple("=+-@")) else value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("reports", type=Path)
    parser.add_argument("review", type=Path)
    parser.add_argument("--month", help="only reports submitted in this month, such as DEC-2026")
    args = parser.parse_args()
    # Drop older versions before the month filter, so a report corrected later is not checked in its old form.
    rows = [row for row in latest(load(args.reports)) if not args.month or row["submitted"] == args.month.upper()]
    cache = ROOT / "data/cache"
    doubted, cost = pipeline.audit(rows, cache)
    source = {row["key"]: row for row in rows}
    flags = [{**source[item["key"]], **item} for item in pipeline.listed(doubted)]
    with args.review.open("w", newline="") as output:
        writer = csv.DictWriter(output, COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows({k: as_text(v) for k, v in row.items() if k in COLUMNS} for row in flags)
    print(f"reports={len(rows)} flags={len(flags)} listed_cost_usd={cost:.2f}")


if __name__ == "__main__":
    main()
