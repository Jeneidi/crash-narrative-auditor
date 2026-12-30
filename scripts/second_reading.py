"""Make the shuffled sheet for the blind second reading, or attach the labels to their sources afterwards.

make:  writes a sheet with the story, the question and the filed answer. No source, no tool answer.
merge: reads a file with one label per line, in sheet order, and writes data/processed/second_reading.json.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.data import CORE, read_rows
from src.judge import QUESTION

DATA = ROOT / "data/processed"
LABELS = ("ruled_out", "arguable", "fits")


def draw(rows: dict[str, dict], checked: list[dict], old: list[dict], seed: int = 23) -> list[dict]:
    rng = random.Random(seed)
    flags = [(f["key"], f["field"]) for f in checked if f["verdict"] == "contradicted"][:100]
    passed = sorted((f["key"], f["field"]) for f in checked if f["verdict"] != "contradicted")
    listed = sorted((x["key"], f) for x in old for f in CORE
                    if x["answers"][f]["answer"] not in ("not stated", rows[x["key"]]["filed"][f]))
    sources: dict[tuple[str, str], list[str]] = {}
    for name, items in (("new flag", flags), ("first version list", rng.sample(listed, min(50, len(listed)))),
                        ("not flagged", rng.sample(passed, min(30, len(passed))))):
        for item in items:
            sources.setdefault(item, []).append(name)
    claims = [{"key": key, "field": field, "filed": rows[key]["filed"][field], "sources": names} for (key, field), names in sources.items()]
    rng.shuffle(claims)
    return claims


def main() -> None:
    rows = {row["key"]: row for row in read_rows(DATA / "reports.jsonl.gz") if row["split"] == "new"}
    claims = draw(rows, json.loads((DATA / "audit_new.json").read_text()), read_rows(DATA / "first_version_new.jsonl.gz"))
    if sys.argv[1] == "make":
        Path(sys.argv[2]).write_text("".join(
            f"[{i}] {QUESTION[c['field']]}: {c['filed']}\n{rows[c['key']]['narrative']}\n\n" for i, c in enumerate(claims)))
        print(f"claims={len(claims)}")
        return
    labels = Path(sys.argv[2]).read_text().split()
    if len(labels) != len(claims) or set(labels) - set(LABELS):
        raise SystemExit(f"expected {len(claims)} labels from {LABELS}")
    (DATA / "second_reading.json").write_text(json.dumps({
        "reader": "Claude Opus 5.6, blind to the source and the tool's answer. No person has checked these labels.",
        "claims": [{**c, "label": label} for c, label in zip(claims, labels)]}, indent=1) + "\n")


if __name__ == "__main__":
    main()
