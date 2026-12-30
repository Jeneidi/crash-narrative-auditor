"""Every model call in the evaluation. Answers are cached, so a stopped run picks up where it left off."""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import first_version, judge, pipeline
from src.data import read_rows, write_rows

DATA, CACHE = ROOT / "data/processed", ROOT / "data/cache"
PLANTED = 150
PLANT_FIELDS = ("crash_partner", "other_party_movement", "injury_severity", "towed")


def plant(rows: list[dict], seed: int = 7) -> list[dict]:
    """Copies of new reports with one filed answer swapped for another real answer to the same question."""
    rng = random.Random(seed)
    out = []
    for row in rng.sample(rows, PLANTED):
        field = rng.choice(PLANT_FIELDS)
        old = row["filed"][field]
        same = judge.NO_INJURY if old in judge.NO_INJURY else {old}
        pool = [r["filed"][field] for r in rows if r["filed"][field] not in same | judge.VAGUE | {"No other party"}]
        out.append({**row, "planted": field, "true": old, "filed": {**row["filed"], field: rng.choice(pool)}})
    return out


def main() -> None:
    rows = read_rows(DATA / "reports.jsonl.gz")
    past, new = ([row for row in rows if row["split"] == name] for name in ("past", "new"))
    costs = {}
    readings, costs["read_past"] = pipeline.read(past, CACHE)
    write_rows(DATA / "readings_past.jsonl.gz", [{"key": r["key"], "reading": x} for r, x in zip(past, readings, strict=True)])
    if "--past-only" in sys.argv:
        print(costs)
        return
    fresh, costs["read_new"] = pipeline.read(new, CACHE)
    write_rows(DATA / "readings_new.jsonl.gz", [{"key": r["key"], "reading": x} for r, x in zip(new, fresh, strict=True)])
    checked, costs["audit_new"] = pipeline.audit(new, fresh, CACHE)
    (DATA / "audit_new.json").write_text(json.dumps(checked, indent=1, ensure_ascii=False) + "\n")
    labels = json.loads((DATA / "first_version_labels.json").read_text())["allowed"]
    old, costs["first_version_new"] = first_version.run([row["narrative"] for row in new], labels, CACHE)
    write_rows(DATA / "first_version_new.jsonl.gz", [{"key": r["key"], "answers": x} for r, x in zip(new, old, strict=True)])
    planted = plant(new)
    by_key = dict(zip((row["key"] for row in new), fresh, strict=True))
    found, costs["audit_planted"] = pipeline.audit(planted, [by_key[row["key"]] for row in planted], CACHE)
    flagged = {(f["key"], f["field"]) for f in found if f["verdict"] == "contradicted"}
    (DATA / "planted_new.json").write_text(json.dumps([
        {"key": r["key"], "field": r["planted"], "filed": r["true"], "planted": r["filed"][r["planted"]],
         "caught": (r["key"], r["planted"]) in flagged} for r in planted], indent=1) + "\n")
    (DATA / "costs.json").write_text(json.dumps({k: round(v, 4) for k, v in costs.items()}, indent=1) + "\n")
    print(json.dumps(costs))


if __name__ == "__main__":
    main()
