"""The audit: check every filed answer against the story, let a defence speak, rank what is left."""
from __future__ import annotations

from pathlib import Path

from src import judge, reader

READER = "claude-haiku-5-5"
JUDGE = "claude-sonnet-5-6"
LISTED = 55  # lowest score that goes on the review list, fixed on development reports, see PLAN.md


def audit(rows: list[dict], cache: Path) -> tuple[list[dict], float]:
    """Return every doubted answer, best first. Only contradicted ones get a score. The review list is score >= LISTED."""
    verdicts, judge_cost = judge.judge([(row["narrative"], row["filed"], judge.to_check(row["filed"])) for row in rows], JUDGE, cache)
    doubted = [{"key": row["key"], "filed": row["filed"][v["field"]], **{k: v.get(k) for k in ("field", "verdict", "confidence", "should_be", "quote", "why")}}
               for row, found in zip(rows, verdicts, strict=True) for v in found]
    stories = {row["key"]: row["narrative"] for row in rows}
    flags = [item for item in doubted if item["verdict"] == "contradicted"]
    defences, defence_cost = judge.defend([(stories[f["key"]], f["field"], f["filed"]) for f in flags], JUDGE, cache)
    for flag, defence in zip(flags, defences, strict=True):
        flag["defence"], flag["holds"] = str(defence["defence"]), float(defence["holds"])
        flag["score"] = round(flag["confidence"] * (100 - flag["holds"]) / 100, 1)
    return sorted(doubted, key=lambda item: (-item.get("score", -1), item["key"], item["field"])), judge_cost + defence_cost


def listed(doubted: list[dict]) -> list[dict]:
    return [item for item in doubted if item.get("score", -1) >= LISTED]


def read(rows: list[dict], cache: Path) -> tuple[list[dict], float]:
    """Answers from the story alone, for the prediction of what a company files. The audit does not use them."""
    return reader.read_all([row["narrative"] for row in rows], READER, cache)
