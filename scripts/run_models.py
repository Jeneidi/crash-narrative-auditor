"""Every model call in the evaluation. Answers are cached, so a stopped run picks up where it left off."""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import first_version, judge, pipeline, plain_prompt
from src.data import read_rows, review_test, write_rows

DATA, CACHE = ROOT / "data/processed", ROOT / "data/cache"
PER_QUESTION = 30


def plant(rows: list[dict], seed: int = 7) -> list[dict]:
    """Copies of real reports with one filed answer swapped for another real answer, 30 for each question."""
    rng = random.Random(seed)
    left, out = rng.sample(rows, len(rows)), []
    for field in judge.QUESTION:
        picked = [row for row in left if row["filed"][field] not in judge.VAGUE][:PER_QUESTION]
        for row in picked:
            left.remove(row)
            old = row["filed"][field]
            same = judge.NO_INJURY if old in judge.NO_INJURY else {old}
            pool = [r["filed"][field] for r in rows if r["filed"][field] not in same | judge.VAGUE | {"No other party"}]
            out.append({**row, "planted": field, "true": old, "filed": {**row["filed"], field: rng.choice(pool)}})
    rng.shuffle(out)
    return out


def predictions(past: list[dict], new: list[dict], labels: dict, costs: dict) -> None:
    for name, rows in (("past", past), ("new", new)):
        readings, costs[f"read_{name}"] = pipeline.read(rows, CACHE)
        write_rows(DATA / f"readings_{name}.jsonl.gz", [{"key": r["key"], "reading": x} for r, x in zip(rows, readings, strict=True)])
    old, costs["first_version_new"] = first_version.run([row["narrative"] for row in new], labels, CACHE)
    write_rows(DATA / "first_version_new.jsonl.gz", [{"key": r["key"], "answers": x} for r, x in zip(new, old, strict=True)])


def review_list(rows: list[dict], labels: dict, costs: dict) -> None:
    def save(name: str, items: list | dict) -> None:
        (DATA / name).write_text(json.dumps(items, indent=1, ensure_ascii=False) + "\n")

    doubted, costs["review_tool"] = pipeline.audit(rows, CACHE)
    save("review_tool.json", doubted)
    plain, costs["review_plain_prompt"] = plain_prompt.audit(rows, pipeline.JUDGE, CACHE)
    save("review_plain_prompt.json", plain)
    old, costs["review_first_version"] = first_version.run([row["narrative"] for row in rows], labels, CACHE)
    write_rows(DATA / "review_first_version.jsonl.gz", [{"key": r["key"], "answers": x} for r, x in zip(rows, old, strict=True)])
    # Does a second run raise the same flags? 40 flagged and 20 unflagged reports, in new batches.
    flagged, rng = {f["key"] for f in pipeline.listed(doubted)}, random.Random(3)
    sample = rng.sample([r for r in rows if r["key"] in flagged], 40) + rng.sample([r for r in rows if r["key"] not in flagged], 20)
    rng.shuffle(sample)
    again, costs["repeat_tool"] = pipeline.audit(sample, CACHE)
    keys = {r["key"] for r in sample}
    first, second = ({(f["key"], f["field"]) for f in pipeline.listed(items) if f["key"] in keys} for items in (doubted, again))
    save("repeat.json", {"reports": len(sample), "first_run": len(first), "second_run": len(second), "in_both": len(first & second),
                         "only_first": sorted(first - second), "only_second": sorted(second - first)})
    planted = plant(rows)
    ours, costs["planted_tool"] = pipeline.audit(planted, CACHE)
    theirs, costs["planted_plain_prompt"] = plain_prompt.audit(planted, pipeline.JUDGE, CACHE)
    score, sure = {(f["key"], f["field"]): f.get("score") for f in ours}, {(f["key"], f["field"]): f["confidence"] for f in theirs}
    save("planted.json", [{"key": r["key"], "field": r["planted"], "filed": r["true"], "planted": r["filed"][r["planted"]],
                           "tool_score": score.get((r["key"], r["planted"])), "plain_prompt_confidence": sure.get((r["key"], r["planted"]))} for r in planted])


def main() -> None:
    rows = read_rows(DATA / "reports.jsonl.gz")
    labels = json.loads((DATA / "first_version_labels.json").read_text())["allowed"]
    costs: dict[str, float] = {}
    predictions(*([row for row in rows if row["split"] == name] for name in ("past", "new")), labels, costs)
    review_list(review_test(rows), labels, costs)
    (DATA / "costs.json").write_text(json.dumps({k: round(v, 4) for k, v in costs.items()}, indent=1) + "\n")
    print(json.dumps(costs))


if __name__ == "__main__":
    main()
