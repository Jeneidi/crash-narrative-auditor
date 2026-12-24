from __future__ import annotations

import json
import subprocess
import sys
import time
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.core import Extraction, validate_extraction


def parse_result(stdout: str) -> tuple[object, dict[str, object]]:
    envelope = json.loads(stdout)
    if envelope.get("is_error"):
        raise RuntimeError("Claude CLI returned an error")
    result = envelope.get("result", envelope)
    if isinstance(result, str):
        result = result.strip()
        if result.startswith("```"):
            result = result.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        payload = json.loads(result)
    else:
        payload = result
    usage = envelope.get("modelUsage", {})
    return payload, usage


def prompt_for(batch: list[dict[str, object]], labels: dict[str, list[str]]) -> str:
    rows = json.dumps([{"id": row["id"], "narrative": row["narrative"]} for row in batch], ensure_ascii=False)
    allowed = json.dumps(labels, ensure_ascii=False)
    return f"""You extract four fields from NHTSA automated-driving crash narratives. Return only a JSON array, one object per input row, in the same order. No markdown. Each object must have id plus these exact keys: crash_partner, crash_partner_evidence, roadway_type, roadway_type_evidence, other_party_movement, other_party_movement_evidence, injury_severity, injury_severity_evidence. Choose answers only from the supplied enumerations, or exactly not stated when the narrative does not support a choice. Evidence must be a verbatim, case-sensitive substring of that row's narrative. Use an empty string for evidence when the answer is not stated. Do not infer from outside knowledge. The target is the other crash party, not the autonomous vehicle.\n\nAllowed values:\n{allowed}\n\nRows:\n{rows}"""


def main() -> None:
    processed = ROOT / "data/processed"
    cache_dir = ROOT / "data/cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    rows = json.loads((processed / "eval_rows.json").read_text())
    labels = json.loads((processed / "labels.json").read_text())["allowed"]
    result_path = processed / "model_results.json"
    results = []
    allowed_sets = {field: set(values) for field, values in labels.items()}
    batch_size = 20
    total_seconds = 0.0
    if not rows:
        raise ValueError("No evaluation rows")
    for batch_start in range(0, len(rows), batch_size):
        batch = rows[batch_start:batch_start + batch_size]
        prompt = prompt_for(batch, labels)
        cache = cache_dir / f"batch-{sha256(prompt.encode()).hexdigest()}.json"
        if cache.exists():
            cached = json.loads(cache.read_text())
            payload, usage = cached["payload"], cached.get("usage", {})
        else:
            started = time.perf_counter()
            command = ["claude", "-p", "--model", "claude-haiku-5-5", "--output-format", "json", "--tools", "", prompt]
            completed = subprocess.run(command, cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False, timeout=300)
            total_seconds += time.perf_counter() - started
            if completed.returncode != 0:
                raise RuntimeError(f"Claude CLI failed for batch {batch_start}: {completed.stderr[-1000:]}")
            payload, usage = parse_result(completed.stdout)
        if not isinstance(payload, list) or len(payload) != len(batch):
            raise ValueError(f"batch {batch_start} returned {type(payload).__name__} with wrong length")
        for row, item in zip(batch, payload):
            if item.get("id") != row["id"]:
                raise ValueError(f"batch {batch_start} returned rows out of order")
            extraction = Extraction.model_validate({key: value for key, value in item.items() if key != "id"})
            validation = validate_extraction(extraction, row["narrative"], allowed_sets)
            results.append({"id": row["id"], "prediction": extraction.model_dump(), "valid": validation.valid, "errors": list(validation.errors)})
        if not cache.exists():
            cache.write_text(json.dumps({"payload": payload, "usage": usage}, indent=2, ensure_ascii=False) + "\n")
        print(f"batch_start={batch_start} rows_done={min(batch_start + batch_size, len(rows))} seconds={total_seconds:.3f}")
    result_path.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n")
    print(f"model_rows={len(results)}")
    print(f"uncached_cli_seconds={total_seconds:.3f}")


if __name__ == "__main__":
    main()
