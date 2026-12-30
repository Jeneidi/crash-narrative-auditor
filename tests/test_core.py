import csv
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.evaluate import average_precision, interval
from scripts import audit_file, fresh_reading
from scripts.prepare_data import split
from src import claude_cli, first_version, judge, pipeline, predict, reader
from src.data import COLUMNS, clean_text, filed_value, review_test

STORY = "A passenger car changed lanes into the AV. No injuries were reported."


def claim(**fields):
    base = {field: ["Unknown", "silent", ""] for field in reader.FIELDS}
    return reader.check({**base, **fields}, STORY)


def test_reader_keeps_only_allowed_answers_with_exact_quotes():
    good = claim(crash_partner=["Passenger Car", "stated", "A passenger car"])["crash_partner"]
    assert good == {"answer": "Passenger Car", "support": "stated", "quote": "A passenger car"}
    for bad in (["Passenger Car", "stated", "a red car"], ["Passenger Car", "stated", ""], ["Truck", "stated", "A passenger car"], "junk"):
        assert claim(crash_partner=bad)["crash_partner"]["support"] == "silent"


def test_every_definite_answer_is_checked():
    filed = {field: "Street" for field in judge.QUESTION} | {"crash_partner": "Unknown", "other_party_movement": "Other, see Narrative"}
    assert judge.to_check(filed) == ["roadway_type", "injury_severity", "av_movement", "towed", "engagement"]


def test_audit_scores_only_contradicted_answers_and_lists_by_score(monkeypatch):
    rows = [{"key": key, "narrative": STORY, "filed": {field: "x" for field in judge.QUESTION}} for key in "ab"]
    verdict = {"verdict": "contradicted", "should_be": "y", "quote": "A passenger car", "why": "z"}
    seen = []
    monkeypatch.setattr(judge, "judge", lambda work, *a: (seen.extend(work), ([[{**verdict, "field": "towed", "confidence": 70}],
                        [{**verdict, "field": "towed", "confidence": 90}, {**verdict, "field": "engagement", "confidence": 99, "verdict": "arguable"}]], 1.0))[1])
    monkeypatch.setattr(judge, "defend", lambda claims, *a: ([{"defence": "none", "holds": 40}, {"defence": "none", "holds": 10}], 0.5))
    doubted, cost = pipeline.audit(rows, Path("."))
    assert all(fields == list(judge.QUESTION) for _, _, fields in seen)
    assert [(d["key"], d.get("score")) for d in doubted] == [("b", 81.0), ("a", 42.0), ("b", None)] and cost == 1.5
    assert [d["key"] for d in pipeline.listed(doubted)] == ["b"]


def test_average_precision_counts_missed_errors_and_repeated_crashes():
    incident = {"a": "1", "b": "2", "c": "3"}
    ranked, errors = [("a", "f"), ("b", "f")], {("a", "f"), ("c", "f")}
    draws = np.array([[1, 1, 1], [1, 0, 0], [0, 1, 1]])
    assert average_precision(ranked, errors, incident, draws).tolist() == [0.5, 1.0, 0.0]


def test_review_test_reports_are_early_unique_and_apart():
    row = lambda report, version, incident, submitted, split="past": {"report_id": report, "version": version, "incident_id": incident, "submitted": submitted, "split": split}
    rows = [row("a", "1", "1", "JAN-2026"), row("a", "2", "1", "FEB-2026"), row("b", "1", "2", "MAR-2026"), row("c", "1", "2", "APR-2026"),
            row("d", "1", "3", "DEC-2026", "new"), row("e", "1", "4", "MAR-2026")]
    assert [(r["report_id"], r["version"]) for r in review_test(rows)] == [("a", "2"), ("e", "1")]


def test_audit_file_checks_only_the_last_version_of_a_report(monkeypatch, tmp_path):
    base = {"Same Incident ID": "", "Reporting Entity": "X", "Narrative": STORY, **{column: "" for column in COLUMNS.values()}}
    with (tmp_path / "in.csv").open("w", newline="") as output:
        writer = csv.DictWriter(output, ["Report ID", "Report Version", "Report Submission Date", *base])
        writer.writeheader()
        for report, version, month in (("a", "2", "DEC-2026"), ("a", "1", "NOV-2026"), ("a", "10", "DEC-2026"), ("b", "1", "NOV-2026")):
            writer.writerow({"Report ID": report, "Report Version": version, "Report Submission Date": month, **base})
    checked = []
    monkeypatch.setattr(pipeline, "audit", lambda rows, cache: (checked.append([row["key"] for row in rows]), ([], 0.0))[1])
    for extra in ([], ["--month", "nov-2026"]):
        monkeypatch.setattr(sys, "argv", ["audit_file.py", str(tmp_path / "in.csv"), str(tmp_path / "out.csv"), *extra])
        audit_file.main()
    assert checked == [["av10", "bv1"], ["bv1"]]


def test_fresh_labels_see_no_rule_or_answer_of_the_tool(monkeypatch):
    sent = []
    monkeypatch.setattr(fresh_reading, "ask_all", lambda jobs, system, *a: (sent.extend([system, *(text for text, _ in jobs)]), ([[{"n": 1, "reason": "x", "label": "fits"}]], 0.0))[1])
    claim = {"key": "a", "field": "engagement", "filed": "Not engaged", "sources": ["tool list"], "label": "ruled_out", "should_be": "Engaged all along"}
    out, _ = fresh_reading.read([claim], {"a": STORY}, Path("."))
    assert out == [{"key": "a", "field": "engagement", "label": "fits", "reason": "x"}]
    text = "\n".join(sent)
    assert STORY in text and "Not engaged" in text
    for hidden in (judge.RULES, reader.DEFINITIONS, "tool list", "Engaged all along"):
        assert hidden not in text


def test_judge_drops_verdicts_without_an_exact_quote(monkeypatch):
    verdict = {"field": "crash_partner", "verdict": "contradicted", "confidence": 95, "should_be": "Passenger Car", "why": "x"}
    answers = [{"n": 1, "verdicts": [{**verdict, "quote": "A passenger car"}, {**verdict, "quote": "not there"},
                                     {**verdict, "field": "towed", "quote": "A passenger car"}]}]
    monkeypatch.setattr(judge, "ask_all", lambda *a, **k: ([answers], 0.0))
    found, _ = judge.judge([(STORY, {"crash_partner": "SUV"}, ["crash_partner"])], "m", Path("."))
    assert [v["quote"] for v in found[0]] == ["A passenger car"]


def test_new_reports_share_nothing_with_past_files():
    row = lambda report, incident: {"report_id": report, "incident_id": incident}
    out = split([row("a", "1")], [row("b", "2")], [row("a", "9"), row("c", "1"), row("d", "2"), row("30610-17771", "7"), row("e", "5")])
    assert [(r["report_id"], r["split"]) for r in out] == [("a", "past"), ("e", "new")]


def item(text, answer, filed):
    return {"narrative": text, "reading": {"f": {"answer": answer, "support": "stated", "quote": "x"}}, "filed": {"f": filed}}


def test_prediction_never_uses_the_test_filing_and_can_name_an_unseen_answer():
    past = [item("one car hit", "Car", "Car"), item("one van hit", "Van", "Van")] * 20
    ask = [item("one car hit", "Car", "Car"), item("one bus hit", "Bus", "Bus")]
    answers, sure = predict.fit_predict(past, ask, "f", pool=0.9)
    hidden = [{**row, "filed": {"f": "wrong"}} for row in ask]
    assert (answers, sure) == predict.fit_predict(past, hidden, "f", pool=0.9)
    assert answers == ["Car", "Bus"]


def test_interval_draws_whole_incidents():
    same = interval(np.array([1.0, 0.0] * 50), ["one"] * 100)
    assert same == [0.5, 0.5]
    low, high = interval(np.array([1.0, 0.0] * 50), [str(i) for i in range(100)])
    assert low < 0.5 < high


def test_text_repair_and_filed_scale():
    assert clean_text("the AV\u00e2\u0080\u0099s  door\u00c2\u00a0shut") == "the AV\u2019s door shut"
    assert filed_value("other_party_movement", " ") == "No other party"
    assert filed_value("towed", "Yes Subject Vehicle, Yes Crash Partner") == "Both"


def test_cli_answers_must_cover_every_row(monkeypatch, tmp_path):
    reply = json.dumps({"result": '[{"n": 1}]', "total_cost_usd": 0.01})
    monkeypatch.setattr(claude_cli.subprocess, "run", lambda *a, **k: claude_cli.subprocess.CompletedProcess([], 0, reply, ""))
    assert claude_cli.ask("p", "s", "m", tmp_path, [1]) == ([{"n": 1}], 0.01)
    with pytest.raises(RuntimeError):
        claude_cli.ask("another prompt", "s", "m", tmp_path, [1, 2])
    with pytest.raises(RuntimeError):
        claude_cli.parse_envelope('{"is_error": true, "result": "[]"}')


def test_first_version_needs_label_and_quote():
    labels = {field: ["Passenger Car"] for field in first_version.FIELDS}
    out = first_version.accept({"crash_partner": "Passenger Car", "crash_partner_evidence": "A passenger car",
                                "roadway_type": "Passenger Car", "roadway_type_evidence": "missing"}, STORY, labels)
    assert out["crash_partner"]["answer"] == "Passenger Car" and out["roadway_type"]["answer"] == "not stated"


def test_spreadsheet_never_sees_a_formula():
    for bad in ("=1+1", "\t=1+1", "\n@x", "\u00a0+1"):
        assert audit_file.as_text(bad) == "'" + bad
    for fine in ("", "a=b", 3, None):
        assert audit_file.as_text(fine) == fine
