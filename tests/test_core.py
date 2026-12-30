import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.evaluate import interval
from scripts.prepare_data import split
from src import claude_cli, first_version, judge, predict, reader
from src.data import clean_text, filed_value

STORY = "A passenger car changed lanes into the AV. No injuries were reported."


def claim(**fields):
    base = {field: ["Unknown", "silent", ""] for field in reader.FIELDS}
    return reader.check({**base, **fields}, STORY)


def test_reader_keeps_only_allowed_answers_with_exact_quotes():
    good = claim(crash_partner=["Passenger Car", "stated", "A passenger car"])["crash_partner"]
    assert good == {"answer": "Passenger Car", "support": "stated", "quote": "A passenger car"}
    for bad in (["Passenger Car", "stated", "a red car"], ["Passenger Car", "stated", ""], ["Truck", "stated", "A passenger car"], "junk"):
        assert claim(crash_partner=bad)["crash_partner"]["support"] == "silent"


def test_candidates_skip_vague_and_equal_answers():
    reading = claim(crash_partner=["Passenger Car", "stated", "A passenger car"],
                    injury_severity=["No Injured Reported", "stated", "No injuries were reported"],
                    other_party_movement=["Changing Lanes", "stated", "changed lanes"],
                    towed=["Yes, unclear which", "stated", "changed lanes"])
    filed = {field: "Unknown" for field in reader.FIELDS}
    assert judge.candidates(filed, reading) == []
    filed.update(crash_partner="SUV", injury_severity="Property Damage. No Injured Reported",
                 other_party_movement="Other, see Narrative", towed="AV only")
    assert judge.candidates(filed, reading) == ["crash_partner"]
    assert judge.candidates({**filed, "towed": "Neither"}, reading) == ["crash_partner", "towed"]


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
