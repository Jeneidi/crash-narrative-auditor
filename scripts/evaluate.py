"""Score every method on the new reports from saved answers. No model calls, no network."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.data import CORE, read_rows
from src.predict import fit_predict

DATA = ROOT / "data/processed"
SURE = 0.90  # fixed on development months, see PLAN.md
ROUNDS = 10_000


def interval(values: np.ndarray, groups: list[str], weights: np.ndarray | None = None, seed: int = 0) -> list[float]:
    """95% range of sum(values)/sum(weights), drawing whole incidents with replacement."""
    names = {name: i for i, name in enumerate(dict.fromkeys(groups))}
    index = np.array([names[g] for g in groups])
    weights = np.ones(len(values)) if weights is None else weights
    top, bottom = np.bincount(index, values), np.bincount(index, weights)
    draws = np.random.default_rng(seed).integers(0, len(names), (ROUNDS, len(names)))
    return [round(float(x), 4) for x in np.quantile(top[draws].sum(1) / np.maximum(bottom[draws].sum(1), 1e-9), [0.025, 0.975])]


def right(answers: list[str], rows: list[dict], field: str) -> np.ndarray:
    return np.array([a == row["filed"][field] for a, row in zip(answers, rows, strict=True)], float)


def methods(train: list[dict], test: list[dict], old: list[dict]) -> tuple[dict, dict]:
    """Per method, one right/wrong mark per report and field. Also the full method's probabilities."""
    marks: dict[str, dict[str, np.ndarray]] = {}
    sure = {}
    variants = {
        "words only": dict(use_reading=False, pool=0),
        "without the story's words": dict(use_words=False),
        "without the track record": dict(pool=0),
    }
    for field in CORE:
        common = Counter(row["filed"][field] for row in train).most_common(1)[0][0]
        answers = {"most common answer": [common] * len(test)}
        # A blank filing counts as right for the first version when it skipped the field.
        answers["first version"] = ["No other party" if field == "other_party_movement" and item[field]["answer"] == "not stated"
                                    else item[field]["answer"] for item in old]
        answers["reader alone"] = [row["reading"][field]["answer"] for row in test]
        for name, options in variants.items():
            answers[name] = fit_predict(train, test, field, **options)[0]
        answers["full method"], sure[field] = fit_predict(train, test, field)
        for name, given in answers.items():
            marks.setdefault(name, {})[field] = right(given, test, field)
    return marks, sure


def report(marks: dict, sure: dict, test: list[dict]) -> dict:
    groups = [row["incident_id"] for row in test]
    each = {name: np.mean([fields[f] for f in CORE], axis=0) for name, fields in marks.items()}
    full = each["full method"]
    out = {"reports": len(test), "incidents": len(set(groups)), "fields": len(test) * len(CORE), "methods": {}, "gain_of_full_method_over": {}}
    for name, score in each.items():
        out["methods"][name] = {"all": round(float(score.mean()), 4), "range": interval(score, groups),
                                **{f: round(float(marks[name][f].mean()), 4) for f in CORE}}
        if name != "full method":
            out["gain_of_full_method_over"][name] = {"points": round(float((full - score).mean()), 4), "range": interval(full - score, groups)}
    waymo = np.array([row["entity"].startswith("Waymo") for row in test])
    out["by_company"] = {label: {"reports": int(mask.sum()), **{name: round(float(each[name][mask].mean()), 4) for name in each}}
                         for label, mask in (("Waymo", waymo), ("all others", ~waymo)) if mask.any()}
    p = np.array([sure[f] for f in CORE]).T
    hit = np.array([marks["full method"][f] for f in CORE]).T
    kept = p >= SURE
    out["sure_answers"] = {"cutoff": SURE, "share_of_fields": round(float(kept.mean()), 4), "right": round(float(hit[kept].mean()), 4),
                           "range": interval((hit * kept).sum(1), groups, kept.sum(1).astype(float))}
    bins = np.minimum((p * 10).astype(int), 9)
    table = [{"from": b / 10, "fields": int((bins == b).sum()), "said": round(float(p[bins == b].mean()), 3), "was": round(float(hit[bins == b].mean()), 3)}
             for b in range(10) if (bins == b).any()]
    out["calibration"] = {"bins": table, "average_gap": round(sum(r["fields"] * abs(r["said"] - r["was"]) for r in table) / p.size, 4)}
    return out


def first_version_accepts(old: list[dict], test: list[dict]) -> dict:
    kept = [(item[f]["answer"], row["filed"][f]) for item, row in zip(old, test, strict=True) for f in CORE if item[f]["answer"] != "not stated"]
    return {"share_of_fields": round(len(kept) / (4 * len(test)), 4), "right": round(sum(a == b for a, b in kept) / len(kept), 4),
            "differences_listed": sum(a != b for a, b in kept)}


def precision(labels: list[dict], checked: list[dict], incident: dict[str, str]) -> dict:
    """labels: blind second reading of single claims. ruled_out means the story cannot fit the filed answer."""
    verdict = {(x["key"], x["field"]): x["label"] for x in labels}
    flags = [f for f in checked if f["verdict"] == "contradicted"]

    def share(items: list[tuple[str, str]]) -> dict:
        got = [(key, verdict[key, field]) for key, field in items if (key, field) in verdict]
        hits = np.array([label == "ruled_out" for _, label in got], float)
        return {"read": len(got), "ruled_out": int(hits.sum()), "arguable": sum(l == "arguable" for _, l in got),
                "fits": sum(l == "fits" for _, l in got), "precision": round(float(hits.mean()), 4),
                "range": interval(hits, [incident[key] for key, _ in got])}

    ranked = [(f["key"], f["field"]) for f in flags]
    out = {"flags": len(flags), "reports_flagged": len({k for k, _ in ranked}), "all_flags": share(ranked)}
    for n in (25, 50):
        out[f"top_{n}"] = share(ranked[:n])
    for source in ("first version list", "not flagged"):
        out[source] = share([(x["key"], x["field"]) for x in labels if source in x["sources"]])
    out["gain_over_first_version_list"] = difference(ranked, [(x["key"], x["field"]) for x in labels if "first version list" in x["sources"]], verdict, incident)
    return out


def difference(ours: list, theirs: list, verdict: dict, incident: dict[str, str], seed: int = 0) -> dict:
    """Precision of our list minus theirs. Both lists are redrawn together by whole incident."""
    names = sorted({incident[key] for key, _ in ours + theirs})
    table = np.zeros((len(names), 4))
    for column, items in ((0, ours), (2, theirs)):
        for key, field in items:
            if (key, field) in verdict:
                table[names.index(incident[key]), column:column + 2] += (verdict[key, field] == "ruled_out", 1)
    draws = table[np.random.default_rng(seed).integers(0, len(names), (ROUNDS, len(names)))].sum(1)
    gap = draws[:, 0] / draws[:, 1] - draws[:, 2] / draws[:, 3]
    total = table.sum(0)
    return {"points": round(float(total[0] / total[1] - total[2] / total[3]), 4), "range": [round(float(x), 4) for x in np.quantile(gap, [0.025, 0.975])]}


def main() -> None:
    rows = read_rows(DATA / "reports.jsonl.gz")
    reading = {x["key"]: x["reading"] for name in ("past", "new") for x in read_rows(DATA / f"readings_{name}.jsonl.gz")}
    rows = [{**row, "reading": reading[row["key"]]} for row in rows]
    train, test = ([row for row in rows if row["split"] == name] for name in ("past", "new"))
    old = [x["answers"] for x in read_rows(DATA / "first_version_new.jsonl.gz")]
    metrics = {"filing_match": report(*methods(train, test, old), test), "first_version_accepted": first_version_accepts(old, test)}
    claims = [c for row in test for c in row["reading"].values()]
    quoted = [c for c in claims if c["support"] != "silent"]
    metrics["reader"] = {"answers": len(claims), "with_exact_quote": len(quoted)}
    checked = json.loads((DATA / "audit_new.json").read_text())
    if (DATA / "second_reading.json").exists():
        labels = json.loads((DATA / "second_reading.json").read_text())["claims"]
        metrics["flags"] = precision(labels, checked, {row["key"]: row["incident_id"] for row in test})
    planted = json.loads((DATA / "planted_new.json").read_text())
    by_field = {f: [p["caught"] for p in planted if p["field"] == f] for f in sorted({p["field"] for p in planted})}
    metrics["planted_errors"] = {"planted": len(planted), "caught": sum(p["caught"] for p in planted),
                                 "by_field": {f: [sum(v), len(v)] for f, v in by_field.items()}}
    metrics["listed_cost_usd"] = json.loads((DATA / "costs.json").read_text())
    (DATA / "metrics.json").write_text(json.dumps(metrics, indent=1) + "\n")
    print(json.dumps(metrics, indent=1))


if __name__ == "__main__":
    main()
