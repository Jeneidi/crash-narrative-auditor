"""Call the logged-in Claude CLI in batches, save every answer, and add up the listed cost."""
from __future__ import annotations

import json
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

WORKERS = 4


def parse_envelope(stdout: str) -> tuple[object, float]:
    envelope = json.loads(stdout)
    if envelope.get("is_error"):
        raise RuntimeError(f"Claude CLI returned an error: {str(envelope.get('result'))[:200]}")
    text = str(envelope.get("result", "")).strip()
    start, end = text.find("["), text.rfind("]")
    if start < 0 or end < start:
        raise ValueError("no JSON array in the answer")
    return json.loads(text[start:end + 1]), float(envelope.get("total_cost_usd", 0))


def ask(prompt: str, system: str | None, model: str, cache: Path, expected: list, key: str = "n") -> tuple[list, float]:
    """One call. Every answer item must carry its row's id, each expected id exactly once."""
    path = cache / f"{sha256('|'.join((model, system or '', prompt)).encode()).hexdigest()[:24]}.json"
    if path.exists():
        saved = json.loads(path.read_text())
        return saved["items"], saved["cost_usd"]
    command = ["claude", "-p", "--model", model, "--output-format", "json", "--setting-sources", "",
               "--strict-mcp-config", "--tools", ""] + (["--system-prompt", system] if system else [])
    spent, problem = 0.0, None
    for _ in range(3):
        with tempfile.TemporaryDirectory() as empty:
            done = subprocess.run(command, cwd=empty, input=prompt, capture_output=True, text=True, timeout=600)
        try:
            if done.returncode != 0:
                raise RuntimeError(f"Claude CLI failed: {(done.stderr or done.stdout)[-300:]}")
            items, cost = parse_envelope(done.stdout)
            spent += cost
            if sorted(item[key] for item in items) != sorted(expected):
                raise ValueError("the answer does not cover every row exactly once")
        except (ValueError, KeyError, TypeError, RuntimeError) as error:
            problem = error
            continue
        cache.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"items": items, "cost_usd": spent}, ensure_ascii=False))
        return items, spent
    raise RuntimeError(f"three failed attempts: {problem}")


def ask_all(jobs: list[tuple[str, list]], system: str | None, model: str, cache: Path, key: str = "n") -> tuple[list[list], float]:
    """jobs are (prompt, ids of the rows in it). Answers come back in job order."""
    with ThreadPoolExecutor(WORKERS) as pool:
        done = list(pool.map(lambda job: ask(job[0], system, model, cache, job[1], key), jobs))
    return [items for items, _ in done], sum(cost for _, cost in done)
