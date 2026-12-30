"""The saved results, the README and the site must say the same thing."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import evaluate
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


def test_published_numbers():
    metrics = json.loads((DATA / "metrics.json").read_text())
    match, flags, planted = metrics["filing_match"], metrics["review_list"], metrics["planted_errors"]
    for name in ("full method", "words only", "reader alone", "first version", "most common answer"):
        row = [f"{match['methods'][name][f]:.1%}" for f in ("all", *CORE)]
        line = next(l for l in README.splitlines() if l.startswith("|") and l.split("|")[2].strip(" *") == row[0])
        assert [cell.strip(" *") for cell in line.split("|")[2:-1]] == row
    one = lambda x: f"{x * 100:.1f}"
    tool, plain, more = flags["tool"], flags["plain_prompt_same_length"], flags["more_errors_than_plain_prompt"]
    whole, cut = planted["plain prompt, whole list"], planted["plain prompt, same list length"]
    gain = match["gain_of_full_method_over"]["words only"]
    for text in (README, SITE):
        for part in (f"{flags['reports']} test reports", f"{flags['list_size']} flags", f"{tool['ruled_out']} held up", "all of the top 25", f"{tool['precision']:.1%}",
                     f"{more['count']} more confirmed errors", f"{more['range'][0]:.0f} to {more['range'][1]:.0f}", str(cut["caught"]), str(whole["caught"]),
                     str(planted["tool"]["caught"]), str(flags["errors_found_by_any"]), str(flags["plain_prompt_whole_list"]["flags"]), f"{flags['claims_read']} shuffled",
                     f"{flags['by_company']['all others']['ruled_out']} of {flags['by_company']['all others']['flags']} flags",
                     f"{metrics['repeat_run']['in_both']} of the same {metrics['repeat_run']['first_run']} flags",
                     f"{one(gain['points'])} points", f"{one(gain['range'][0])} to {one(gain['range'][1])}",
                     f"{match['sure_answers']['right']:.1%}", f"{match['sure_answers']['share_of_fields']:.1%}"):
            assert part in text, part
    assert flags["tool_top_25"]["ruled_out"] == 25
    assert f"{tool['ruled_out']} of {tool['flags']}" in SITE and f"{plain['ruled_out']} of {plain['flags']}" in SITE
    score = flags["average_precision"]
    assert f"{score['tool']['value']:.3f}" in README and f"{score['plain prompt']['value']:.3f}" in README
    for loss in flags["gain_in_average_precision_over"].values():
        assert f"{loss['value']:.3f}" in README and f"{loss['range'][0]:.3f} to {loss['range'][1]:.3f}" in README
    rows = [[int(c) for c in l.split("|")[2:4]] for l in README.splitlines() if l.startswith("|") and l.split("|")[2].strip().isdigit() and len(l.split("|")) == 5]
    assert rows == [[planted["tool"]["by_question"][f][0], whole["by_question"][f][0]] for f in QUESTION]
