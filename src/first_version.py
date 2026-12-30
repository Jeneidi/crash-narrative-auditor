"""The method this project shipped in October 2026, kept unchanged so the new one can be scored against it."""
from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

from src.claude_cli import ask_all

FIELDS = ("crash_partner", "roadway_type", "other_party_movement", "injury_severity")
MODEL = "claude-haiku-5-5"


def prompt_for(batch: list[dict[str, object]], labels: dict[str, list[str]]) -> str:
    rows = json.dumps([{"id": row["id"], "narrative": row["narrative"]} for row in batch], ensure_ascii=False)
    allowed = json.dumps(labels, ensure_ascii=False)
    return f"""You extract four fields from NHTSA automated-driving crash narratives. Return only a JSON array, one object per input row, in the same order. No markdown. Each object must have id plus these exact keys: crash_partner, crash_partner_evidence, roadway_type, roadway_type_evidence, other_party_movement, other_party_movement_evidence, injury_severity, injury_severity_evidence. Choose answers only from the supplied enumerations, or exactly not stated when the narrative does not support a choice. Evidence must be a verbatim, case-sensitive substring of that row's narrative. Use an empty string for evidence when the answer is not stated. Do not infer from outside knowledge. The target is the other crash party, not the autonomous vehicle.\n\nAllowed values:\n{allowed}\n\nRows:\n{rows}"""


def accept(item: dict, narrative: str, labels: dict[str, list[str]]) -> dict[str, dict[str, str]]:
    """The first version's checks: an allowed label and an exact quote, or the field counts as skipped."""
    out = {}
    for field in FIELDS:
        value, quote = str(item.get(field) or "not stated"), str(item.get(f"{field}_evidence") or "")
        kept = value != "not stated" and value in labels[field] and bool(quote.strip()) and quote in narrative
        out[field] = {"answer": value if kept else "not stated", "quote": quote if kept else ""}
    return out


def run(narratives: list[str], labels: dict[str, list[str]], cache: Path, batch: int = 20) -> tuple[list[dict], float]:
    # Like the original run: hashed ids and the CLI's own system prompt.
    rows = [{"id": sha256(f"{n}|{text}".encode()).hexdigest()[:12], "narrative": text} for n, text in enumerate(narratives)]
    groups = [rows[i:i + batch] for i in range(0, len(rows), batch)]
    answers, cost = ask_all([(prompt_for(group, labels), [row["id"] for row in group]) for group in groups], None, MODEL, cache, key="id")
    by_id = {item["id"]: item for items in answers for item in items}
    return [accept(by_id[row["id"]], row["narrative"], labels) for row in rows], cost
