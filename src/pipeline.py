"""The audit: read each story blind, compare with the form, judge the differences, let a defence speak, rank."""
from __future__ import annotations

from pathlib import Path

from src import judge, reader

READER = "claude-haiku-5-5"
JUDGE = "claude-sonnet-5-6"


def audit(rows: list[dict], readings: list[dict], cache: Path) -> tuple[list[dict], float]:
    """Return every checked difference. A flag is one the judge calls contradicted; score ranks the flags."""
    work = [(row, judge.candidates(row["filed"], reading)) for row, reading in zip(rows, readings, strict=True)]
    work = [(row, fields) for row, fields in work if fields]
    verdicts, judge_cost = judge.judge([(row["narrative"], row["filed"], fields) for row, fields in work], JUDGE, cache)
    checked = [{"key": row["key"], "filed": row["filed"][v["field"]], **{k: v[k] for k in ("field", "verdict", "confidence", "should_be", "quote", "why")}}
               for (row, _), found in zip(work, verdicts, strict=True) for v in found]
    stories = {row["key"]: row["narrative"] for row in rows}
    flags = [item for item in checked if item["verdict"] == "contradicted"]
    defences, defence_cost = judge.defend([(stories[f["key"]], f["field"], f["filed"]) for f in flags], JUDGE, cache)
    for flag, defence in zip(flags, defences, strict=True):
        flag["defence"], flag["holds"] = str(defence["defence"]), float(defence["holds"])
        flag["score"] = round(flag["confidence"] * (100 - flag["holds"]) / 100, 1)
    return sorted(checked, key=lambda item: (-item.get("score", -1), item["key"], item["field"])), judge_cost + defence_cost


def read(rows: list[dict], cache: Path) -> tuple[list[dict], float]:
    return reader.read_all([row["narrative"] for row in rows], READER, cache)
