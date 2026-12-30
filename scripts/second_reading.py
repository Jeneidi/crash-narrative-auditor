"""Make the shuffled sheet for the blind second reading, or attach the labels to their sources afterwards.

make:  writes a sheet with each story, the questions and the filed answers. No source, no tool answer.
merge: reads a file with one label per line, in sheet order, and writes data/processed/second_reading.json.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import judge, pipeline
from src.data import CORE, read_rows, review_test

DATA = ROOT / "data/processed"
LABELS = {"r": "ruled_out", "a": "arguable", "f": "fits"}
# First labelled ruled_out against the plan's own rule: other events lie between the takeover and the contact. See PLAN.md, third round.
CORRECTED = {"30270-13551v1", "30270-13397v1", "30410-11857v1", "30270-13854v1"}


def plain_list(items: list[dict]) -> list[dict]:
    """The plain prompt's list without the entries the tool never asks about. This only helps the plain prompt."""
    same = lambda w: w["field"] == "injury_severity" and w["filed"] in judge.NO_INJURY and w["should_be"] in judge.NO_INJURY
    return [w for w in items if w["filed"] not in judge.VAGUE and not same(w)]


def draw(rows: dict[str, dict], doubted: list[dict], plain: list[dict], old: list[dict], seed: int = 23) -> list[dict]:
    rng = random.Random(seed)
    first = sorted((x["key"], f) for x in old for f in CORE if x["answers"][f]["answer"] not in ("not stated", rows[x["key"]]["filed"][f]))
    ids = lambda items: [(f["key"], f["field"]) for f in items]
    weak = sorted(ids(f for f in doubted if f["verdict"] == "arguable"))
    sources: dict[tuple[str, str], list[str]] = {}
    for name, items in (("tool list", ids(pipeline.listed(doubted))),
                        ("tool, below the cut", ids(f for f in doubted if f.get("score", pipeline.LISTED) < pipeline.LISTED)),
                        ("plain prompt list", ids(plain_list(plain))),
                        ("first version list", rng.sample(first, min(40, len(first)))),
                        ("tool, only arguable", rng.sample(weak, min(30, len(weak))))):
        for item in items:
            sources.setdefault(item, []).append(name)
    keys = sorted({key for key, _ in sources})
    rng.shuffle(keys)
    return [{"key": key, "field": field, "filed": rows[key]["filed"][field], "sources": sources[key, field]}
            for key in keys for field in judge.QUESTION if (key, field) in sources]


def main() -> None:
    rows = {row["key"]: row for row in review_test(read_rows(DATA / "reports.jsonl.gz"))}
    claims = draw(rows, *(json.loads((DATA / f"review_{name}.json").read_text()) for name in ("tool", "plain_prompt")),
                  read_rows(DATA / "review_first_version.jsonl.gz"))
    if sys.argv[1] == "make":
        text, last = "", None
        for i, c in enumerate(claims):
            text += ("" if c["key"] == last else f"\n{rows[c['key']]['narrative']}\n") + f"[{i}] {judge.QUESTION[c['field']]}: {c['filed']}\n"
            last = c["key"]
        Path(sys.argv[2]).write_text(text)
        print(f"claims={len(claims)} stories={len({c['key'] for c in claims})}")
        return
    labels = Path(sys.argv[2]).read_text().split()
    if len(labels) != len(claims) or set(labels) - set(LABELS):
        raise SystemExit(f"expected {len(claims)} labels from {sorted(LABELS)}, got {len(labels)}")
    (DATA / "second_reading.json").write_text(json.dumps({
        "reader": "Claude Opus 5.6, the AI that built this tool, by rules it wrote. Blind to the source and the tool's answer. No person has checked these labels.",
        "claims": [{**c, "label": "arguable", "first_label": LABELS[label]} if c["field"] == "engagement" and c["key"] in CORRECTED
                   else {**c, "label": LABELS[label]} for c, label in zip(claims, labels)]}, indent=1) + "\n")


if __name__ == "__main__":
    main()
