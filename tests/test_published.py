"""The saved results, the README and the site must say the same thing."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import evaluate
from scripts.second_reading import CORRECTED
from src.data import CORE, read_rows, review_test
from src.judge import QUESTION

DATA = ROOT / "data/processed"
README, SITE = (ROOT / "README.md").read_text(), (ROOT / "site/index.html").read_text()


def test_scores_rebuild_from_saved_answers(monkeypatch):
    saved = json.loads((DATA / "metrics.json").read_text())
    written = {}
    monkeypatch.setattr(Path, "write_text", lambda path, text: written.update({path.name: json.loads(text)}))
    evaluate.main()
    near = lambda a, b: all(near(a[k], b[k]) for k in a.keys() | b.keys()) if isinstance(a, dict) else (
        len(a) == len(b) and all(map(near, a, b)) if isinstance(a, list) else abs(a - b) < 0.003 if isinstance(a, float) else a == b)
    # Calibration bins can move by a field between processors, so they are left out.
    for result in (saved, written["metrics.json"]):
        result["filing_match"].pop("calibration")
    assert near(saved, written["metrics.json"])


def test_split_and_quotes():
    rows = read_rows(DATA / "reports.jsonl.gz")
    past, new = ([r for r in rows if r["split"] == name] for name in ("past", "new"))
    for key in ("report_id", "incident_id"):
        assert not {r[key] for r in past} & {r[key] for r in new}
    stories = {r["key"]: r["narrative"] for r in review_test(rows)}
    for flag in json.loads((DATA / "review_tool.json").read_text()):
        assert flag["quote"] in stories[flag["key"]]


def test_both_readings_cover_the_same_claims():
    first, fresh = (json.loads((DATA / f"{name}_reading.json").read_text())["claims"] for name in ("second", "fresh"))
    ids = lambda claims: {(c["key"], c["field"]) for c in claims}
    assert ids(first) == ids(fresh) and len(first) == len(fresh) == len(ids(first))
    corrected = [c for c in first if "first_label" in c]
    assert {c["key"] for c in corrected} == CORRECTED and all((c["first_label"], c["label"]) == ("ruled_out", "arguable") for c in corrected)


def test_published_numbers():
    metrics = json.loads((DATA / "metrics.json").read_text())
    match, flags, planted = metrics["filing_match"], metrics["review_list"], metrics["planted_errors"]
    for name in ("full method", "words only", "reader alone", "first version", "most common answer"):
        row = [f"{match['methods'][name][f]:.1%}" for f in ("all", *CORE)]
        line = next(l for l in README.splitlines() if l.startswith("|") and l.split("|")[2].strip(" *") == row[0])
        assert [cell.strip(" *") for cell in line.split("|")[2:-1]] == row
    one = lambda x: f"{x * 100:.1f}"
    fresh, score = metrics["review_list_fresh_labels"], "average_precision"
    whole, cut = planted["plain prompt, whole list"], planted["plain prompt, same list length"]
    gain = match["gain_of_full_method_over"]["words only"]
    for text in (README, SITE):
        for part in (f"{flags['reports']} test reports", f"{flags['list_size']} flags", str(cut["caught"]), str(whole["caught"]), str(planted["tool"]["caught"]),
                     str(flags["plain_prompt_whole_list"]["flags"]), f"{flags['claims_read']} shuffled", f"{metrics['label_agreement']['same']:.1%}",
                     f"{metrics['repeat_run']['in_both']} of the same {metrics['repeat_run']['first_run']} flags",
                     f"{one(gain['points'])} points", f"{one(gain['range'][0])} to {one(gain['range'][1])}",
                     f"{match['sure_answers']['right']:.1%}", f"{match['sure_answers']['share_of_fields']:.1%}"):
            assert part in text, part
        for reading in (flags, fresh):
            lead, others = reading["more_errors_than_plain_prompt"], reading["by_company"]["all others"]
            for part in (f"{lead['range'][0]:.0f} to {lead['range'][1]:.0f}", f"{others['ruled_out']} of {others['flags']} flags", f"in {reading['filed_not_engaged']['ruled_out']} ",
                         *(f"{reading[score][name]['value']:.3f}" for name in ("tool", "plain prompt"))):
                assert part in text, part
            for name in ("tool", "plain_prompt_same_length"):
                assert f"{reading[name]['ruled_out']} of {reading[name]['flags']}" in SITE
    span = lambda x: f"{x['range'][0]:.3f} to {x['range'][1]:.3f}"
    table = {l.split("|")[1].strip(" *"): [c.strip(" *") for c in l.split("|")[2:4]] for l in README.splitlines() if l.startswith("|")}
    both = lambda cell: [cell(flags), cell(fresh)]
    assert table["This tool, 79 flags"] == both(lambda r: f"{r['tool']['ruled_out']} ({r['tool']['precision']:.1%})")
    assert table["One plain prompt, same model, first 79 flags"] == both(lambda r: f"{r['plain_prompt_same_length']['ruled_out']} ({r['plain_prompt_same_length']['precision']:.1%})")
    assert table["Lead of the tool (95% range)"] == both(lambda r: "+{count} ({range[0]:.0f} to {range[1]:.0f})".format(**r["more_errors_than_plain_prompt"]))
    for row, name in (("This tool, top 25", "tool_top_25"), ("Plain prompt, top 25", "plain_prompt_top_25"), ("Plain prompt, whole list of 169 flags", "plain_prompt_whole_list"),
                      ("First version of this tool, 40 random flags", "first version list")):
        assert table[row] == both(lambda r: str(r[name]["ruled_out"]))
    for row, name in (("Ranking score, this tool", "tool"), ("Ranking score, plain prompt", "plain prompt")):
        assert table[row] == both(lambda r: f"{r[score][name]['value']:.3f}")
    loss = lambda name: both(lambda r: f"{r['gain_in_average_precision_over'][name]['value']:.3f} ({span(r['gain_in_average_precision_over'][name])})")
    assert table["Gain in ranking score (95% range)"] == loss("plain prompt")
    for name in ("without the defence step", "only where the small reader differs"):
        assert all(part in README for part in loss(name))
    shown = json.loads((ROOT / "site/data/site.json").read_text())["flags"]
    held = [(f["builder_reading"], f["fresh_reading"]).count("ruled_out") for f in shown]
    assert f"{held.count(2)} held up in both AI readings, {held.count(1)} in only one and {held.count(0)} in neither" in SITE
    rows = [[int(c) for c in l.split("|")[2:4]] for l in README.split("**Planted errors.**")[1].splitlines() if l.startswith("|") and l.split("|")[2].strip().isdigit() and len(l.split("|")) == 5]
    assert rows == [[planted["tool"]["by_question"][f][0], whole["by_question"][f][0]] for f in QUESTION]
