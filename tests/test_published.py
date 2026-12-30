"""The saved results, the README and the site must say the same thing."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import evaluate
from src.data import CORE, read_rows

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
    stories = {r["key"]: r["narrative"] for r in new}
    for flag in json.loads((DATA / "audit_new.json").read_text()):
        assert flag["quote"] in stories[flag["key"]]


def test_published_numbers():
    metrics = json.loads((DATA / "metrics.json").read_text())
    match, flags = metrics["filing_match"], metrics["flags"]
    full = match["methods"]["full method"]
    for name in ("full method", "words only", "reader alone", "first version", "most common answer"):
        row = [f"{match['methods'][name][f]:.1%}" for f in ("all", *CORE)]
        line = next(l for l in README.splitlines() if l.startswith("|") and l.split("|")[2].strip(" *") == row[0])
        assert [cell.strip(" *") for cell in line.split("|")[2:-1]] == row
    for text in (README, SITE):
        assert f"{flags['top_25']['ruled_out']} of the top 25" in text
        assert f"{flags['all_flags']['precision']:.1%}" in text
        assert f"{flags['flags']} flags" in text
        for rival in ("first version", "words only"):
            gain = match["gain_of_full_method_over"][rival]
            assert f"{gain['points'] * 100:.1f} points" in text
            assert all(f"{x * 100:.1f}" in text for x in gain["range"])
        assert f"{match['sure_answers']['right']:.1%}" in text and f"{match['sure_answers']['share_of_fields']:.1%}" in text
        assert f"{metrics['first_version_accepted']['right']:.1%}" in text
        assert f"caught {metrics['planted_errors']['caught']}" in text
    assert full["all"] > match["methods"]["words only"]["all"]
