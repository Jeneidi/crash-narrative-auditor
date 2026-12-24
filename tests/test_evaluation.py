import csv
import json
import sys
from collections import Counter
from datetime import datetime
from io import StringIO
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import build_site_data, evaluate, run_baseline, run_llm_eval
from src.core import FIELD_NAMES, majority_values

DATA = ROOT / "data/processed"


def read(name):
    return json.loads((DATA / f"{name}.json").read_text())


def test_earlier_majority():
    with (DATA / "majority.csv").open() as source:
        earlier = list(csv.DictReader(source))
    rows = read("eval_rows")
    assert len(earlier) == 1010
    assert {r["report_id"] for r in earlier}.isdisjoint(r["report_id"] for r in rows)
    assert max(datetime.strptime(r["submission_date"], "%b-%Y") for r in earlier) < min(
        datetime.strptime(r["submission_date"], "%b-%Y") for r in rows)
    assert majority_values(earlier) == {f: v["majority_value"] for f, v in read("metrics")["fields"].items()}


@pytest.mark.parametrize("file", ["model_results", "baseline_results"])
@pytest.mark.parametrize("duplicate", [False, True])
def test_incomplete_run_fails(monkeypatch, file, duplicate):
    results = read(file)
    if duplicate:
        results.append(results[0])
    else:
        results.pop()
    original = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda path: json.dumps(results) if path.stem == file else original(path))
    monkeypatch.setattr(Path, "write_text", lambda *args: pytest.fail("published incomplete results"))
    monkeypatch.setattr(evaluate, "bootstrap_ci", lambda *args: (0, 1))
    with pytest.raises(ValueError, match="IDs"):
        evaluate.main()


def test_cli_error_envelope():
    with pytest.raises(RuntimeError):
        run_llm_eval.parse_result('{"is_error": true, "result": "[]"}')


def test_failed_batch_preserves_run(monkeypatch):
    rows = read("eval_rows")[:21]
    payload = [{"id": item["id"], **item["prediction"]} for item in read("model_results")[:20]]
    original = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda path: json.dumps(rows) if path.stem == "eval_rows" else original(path))
    monkeypatch.setattr(Path, "mkdir", lambda *args, **kwargs: None)
    monkeypatch.setattr(Path, "exists", lambda path: False)
    writes = []
    monkeypatch.setattr(Path, "write_text", lambda path, text: writes.append(path.name))
    calls = iter([run_llm_eval.subprocess.CompletedProcess([], 0, json.dumps({"result": payload})),
                  run_llm_eval.subprocess.CompletedProcess([], 1, stderr="failed")])
    monkeypatch.setattr(run_llm_eval.subprocess, "run", lambda *args, **kwargs: next(calls))
    with pytest.raises(RuntimeError):
        run_llm_eval.main()
    assert "model_results.json" not in writes


def test_published_scores(monkeypatch):
    outputs = {}
    monkeypatch.setattr(Path, "write_text", lambda path, text: outputs.update({path: json.loads(text)}))
    run_baseline.main()
    evaluate.main()
    build_site_data.main()
    assert len(outputs) == 5
    for path, data in outputs.items():
        assert data == json.loads(path.read_text())
    metrics = read("metrics")
    assert "cash_cost_per_1000" not in metrics
    assert "measured_seconds" not in outputs[ROOT / "site/data/metrics.json"]
    rows = read("eval_rows")
    majority = {f: metrics["fields"][f]["majority_value"] for f in FIELD_NAMES}
    hits = Counter()
    attempts = accepted = 0
    for row, item, baseline in zip(rows, read("model_results"), read("baseline_results"), strict=True):
        assert row["id"] == item["id"] == baseline["id"]
        for field in FIELD_NAMES:
            answer = item["prediction"][field]
            if answer == "not stated":
                continue
            attempts += 1
            quote = item["prediction"][field + "_evidence"]
            if not quote.strip() or quote not in row["narrative"]:
                continue
            accepted += 1
            for name, value in (("model", answer), ("majority", majority[field]), ("keyword", baseline["prediction"][field])):
                hits[name] += value != "not stated" and value == row[field]
    assert (attempts, accepted) == (1196, 1188)
    assert hits == {"model": 968, "majority": 481, "keyword": 501}
    assert metrics["evidence_exact_rate"] == accepted / attempts
    assert metrics["answered_slot_count"] == accepted
    assert metrics["answered_slot_accuracy"] == pytest.approx({k: v / accepted for k, v in hits.items()})
    assert metrics["macro_accuracy"] == pytest.approx(hits["model"] / (4 * len(rows)))


def test_majority_uses_earlier_labels(monkeypatch):
    # Both real splits have the same modes. Change only the earlier filings.
    source = (DATA / "majority.csv").read_text().replace("Passenger Car", "SUV")
    original = Path.open
    monkeypatch.setattr(Path, "open", lambda path, *a, **kw: StringIO(source) if path.name == "majority.csv" else original(path, *a, **kw))
    monkeypatch.setattr(evaluate, "bootstrap_ci", lambda *args: (0, 1))
    outputs = {}
    monkeypatch.setattr(Path, "write_text", lambda path, text: outputs.update(json.loads(text)))
    evaluate.main()
    assert outputs["fields"]["crash_partner"]["majority_value"] == "SUV"


def test_published_copy():
    metrics = read("metrics")
    readme = (ROOT / "README.md").read_text()
    site = (ROOT / "site/index.html").read_text()
    for score in (metrics["answered_slot_accuracy"]["model"], metrics["answered_slot_accuracy"]["majority"],
                  metrics["macro_accuracy"], metrics["majority_macro_accuracy"], metrics["coverage"], metrics["evidence_exact_rate"]):
        assert f"{score:.1%}" in readme and f"{score:.1%}" in site
    for field in metrics["fields"].values():
        scores = (field["coverage"]["model"], *field["answered_slot_accuracy"].values(), *field["all_rows_accuracy"].values())
        assert " | ".join(f"{score:.1%}" for score in scores) in readme
    demo = json.loads((ROOT / "site/data/demo.json").read_text())
    example = next(row for row in demo["runs"] if row["report_id"] == "35021-16268")
    assert f'“{example["fields"][0]["evidence"]}”' in site
    for field in example["fields"]:
        assert f'>{field["predicted"]}</dd>' in site
